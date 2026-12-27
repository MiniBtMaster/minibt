"""第 8 项：统一请求门（web 抓取）+ worker 只读重试 + 后台健康巡检。"""
from __future__ import annotations

import time

import pytest


# ---------------------------------------------------------------- web 请求门
class _FakeResponse:
    def __init__(self, body: bytes, url: str = 'https://x.test/'):
        self._body = body
        self._url = url
        self.status = 200

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, limit: int = -1) -> bytes:
        return self._body if limit is None or limit < 0 else self._body[:limit]

    def geturl(self) -> str:
        return self._url

    class headers:                                         # noqa: N801
        @staticmethod
        def get_content_charset():
            return 'utf-8'

        @staticmethod
        def get(name, default=''):
            return default


def test_web_fetch_failure_opens_gate_and_skips_without_calling_network(
        monkeypatch):
    import urllib.request

    from minibt.desk import web

    web.reset_web_gates()
    calls = {'n': 0}

    def boom(*args, **kwargs):
        calls['n'] += 1
        raise OSError('network down')

    monkeypatch.setattr(urllib.request, 'urlopen', boom)
    first = web.fetch_page('https://gate.test/a', timeout=1)
    assert first['ok'] is False
    assert calls['n'] == 1
    state = web.web_gate_state().get('gate.test')
    assert state and state['failures'] == 1 and state['cooling_down']
    # 冷却期内直接跳过，不再打网络
    second = web.fetch_page('https://gate.test/b', timeout=1)
    assert second['ok'] is False
    assert '冷却' in second['error']
    assert calls['n'] == 1
    assert web.web_gate_state()['gate.test']['skipped'] >= 1

    # 成功后清空失败状态
    web.reset_web_gates()
    monkeypatch.setattr(urllib.request, 'urlopen',
                        lambda *a, **k: _FakeResponse(b'<html>ok</html>'))
    ok = web.fetch_page('https://gate.test/ok', timeout=1)
    assert ok['ok'] is True and '<html>' in ok['html']
    state = web.web_gate_state()['gate.test']
    assert state['failures'] == 0 and state['cooling_down'] is False


def test_web_fetch_http_429_gets_longer_cooldown(monkeypatch):
    import urllib.error
    import urllib.request

    from minibt.desk import web

    web.reset_web_gates()

    def too_many(*args, **kwargs):
        raise urllib.error.HTTPError(
            'https://limit.test/x', 429, 'Too Many Requests', {}, None)

    monkeypatch.setattr(urllib.request, 'urlopen', too_many)
    result = web.fetch_page('https://limit.test/x', timeout=1)
    assert result['ok'] is False and '429' in result['error']
    state = web.web_gate_state()['limit.test']
    assert state['failures'] == 1
    assert state['cooldown_ms'] >= 4000.0
    assert state['cooling_down'] is True


# ---------------------------------------------------------------- worker 重试
def test_call_readonly_retries_once_for_compute_but_not_strategy():
    from minibt.desk.worker import WorkerClient, WorkerError

    client = WorkerClient('fake')
    started = {'n': 0}
    calls = {'n': 0}

    def fake_ensure():
        started['n'] += 1
        return client

    def flaky_call(op, args=None, *, timeout=60.0, on_event=None):
        calls['n'] += 1
        if calls['n'] == 1:
            raise WorkerError('worker 已退出')
        return {'ok': True, 'op': op, 'args': args}

    client.ensure = fake_ensure
    client.call = flaky_call
    result = client.call_readonly('catalog_compute', {'x': 1}, timeout=5)
    assert result == {'ok': True, 'op': 'catalog_compute', 'args': {'x': 1}}
    assert calls['n'] == 2 and started['n'] == 1

    calls['n'] = 0
    started['n'] = 0
    with pytest.raises(WorkerError):
        client.call_readonly('strategy_run', {'payload': {}}, timeout=5)
    # 策略回测有会话副作用 → 绝不自动重放
    assert calls['n'] == 1 and started['n'] == 0


def test_call_readonly_second_failure_is_not_swallowed():
    from minibt.desk.worker import WorkerClient, WorkerError

    client = WorkerClient('fake')
    calls = {'n': 0}

    def always_fail(op, args=None, *, timeout=60.0, on_event=None):
        calls['n'] += 1
        raise WorkerError('still down')

    client.ensure = lambda: client
    client.call = always_fail
    with pytest.raises(WorkerError):
        client.call_readonly('personal_compute', {}, timeout=5)
    assert calls['n'] == 2


# ---------------------------------------------------------------- worker 巡检
class _FakeWorker:
    def __init__(self, alive: bool, *, closed: bool = False):
        self._alive = alive
        self._closed = closed

    def alive(self) -> bool:
        return self._alive

    def close(self) -> None:
        self._closed = True

    def health(self) -> dict:
        return {'name': 'fake', 'pid': 1, 'alive': self._alive,
                'pending': 0, 'closed': self._closed, 'restarts': 0}


def test_patrol_restarts_dead_shared_worker_and_counts(monkeypatch):
    from minibt.desk import worker as w

    saved = (dict(w._SHARED_WORKERS), dict(w._SHARED_RESTARTS),
             dict(w._SHARED_KWARGS), dict(w._PATROL_STATS))
    try:
        w._SHARED_WORKERS.clear()
        w._SHARED_RESTARTS.clear()
        w._SHARED_KWARGS.clear()
        for key in w._PATROL_STATS:
            w._PATROL_STATS[key] = 0 if key != 'last_error' else ''
        w._SHARED_WORKERS['dead'] = _FakeWorker(False)
        w._SHARED_WORKERS['alive'] = _FakeWorker(True)
        w._SHARED_KWARGS['dead'] = {'startup_timeout': 1.0}
        restarted = []

        def fake_shared(name, **kwargs):
            restarted.append((name, dict(kwargs)))
            client = _FakeWorker(True)
            w._SHARED_WORKERS[name] = client
            w._SHARED_RESTARTS[name] = int(w._SHARED_RESTARTS.get(name, 0)) + 1
            return client

        monkeypatch.setattr(w, 'shared_worker', fake_shared)
        stats = w.patrol_shared_workers(restart=True)
        assert restarted == [('dead', {'startup_timeout': 1.0})]
        assert stats['checks'] == 1 and stats['dead'] == 1
        assert stats['restarted'] == 1 and stats['errors'] == 0
        health = w.worker_health()
        assert health['dead']['restarts'] == 1
        assert health['alive']['restarts'] == 0
        state = w.worker_patrol_state()
        assert state['running'] is False
        assert state['restarted'] == 1
    finally:
        w._SHARED_WORKERS.clear()
        w._SHARED_WORKERS.update(saved[0])
        w._SHARED_RESTARTS.clear()
        w._SHARED_RESTARTS.update(saved[1])
        w._SHARED_KWARGS.clear()
        w._SHARED_KWARGS.update(saved[2])
        w._PATROL_STATS.clear()
        w._PATROL_STATS.update(saved[3])


def test_worker_health_merges_inline_restarts():
    from minibt.desk import worker as w

    saved = (dict(w._SHARED_WORKERS), dict(w._SHARED_RESTARTS))
    try:
        w._SHARED_WORKERS.clear()
        w._SHARED_RESTARTS.clear()

        class _Client(_FakeWorker):
            def __init__(self):
                super().__init__(True, closed=False)
                self._restarts = 1

            def health(self):
                row = super().health()
                row['restarts'] = self._restarts
                return row

        w._SHARED_WORKERS['compute'] = _Client()
        w._SHARED_RESTARTS['compute'] = 2
        row = w.worker_health()['compute']
        assert row['restarts'] == 3
    finally:
        w._SHARED_WORKERS.clear()
        w._SHARED_WORKERS.update(saved[0])
        w._SHARED_RESTARTS.clear()
        w._SHARED_RESTARTS.update(saved[1])


def test_perf_report_includes_web_and_worker_patrol():
    from minibt.desk.app import Desk
    from minibt.desk import web

    web.reset_web_gates()
    desk = Desk(offline=True, allow_trading=False, log_to_stdout=False)
    try:
        report = desk.perf_report()
        assert isinstance(report.get('workers'), dict)
        assert isinstance(report.get('worker_patrol'), dict)
        assert 'checks' in report['worker_patrol']
        assert isinstance(report.get('web'), dict)
    finally:
        desk.close()


def test_patrol_thread_start_and_stop():
    from minibt.desk import worker as w

    thread = w.start_worker_patrol(interval=60.0)
    try:
        assert thread is not None and thread.is_alive()
        assert w.worker_patrol_state()['running'] is True
        same = w.start_worker_patrol(interval=60.0)
        assert same is thread
    finally:
        w.stop_worker_patrol()
    assert w.worker_patrol_state()['running'] is False
    # 停掉后可以再次启动（interval 最小 1s，这里不等待 tick）
    thread2 = w.start_worker_patrol(interval=60.0)
    try:
        assert thread2.is_alive()
    finally:
        w.stop_worker_patrol()
    time.sleep(0.01)
