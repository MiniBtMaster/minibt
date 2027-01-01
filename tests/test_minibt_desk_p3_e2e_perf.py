"""P3：worker 预热 / source-to-screen 指标 / SSE 异步编码 / 主线程序列化优化。"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_worker_startup_is_light_and_prewarm_op_works():
    from minibt.desk.worker import shared_worker

    started = time.perf_counter()
    worker = shared_worker('t_prewarm_check')
    elapsed = time.perf_counter() - started
    # 以前 serve() 无条件 import quantstats/scipy → ~3.8s；现在应该很快 ✓
    assert elapsed < 2.5, f'worker 启动仍太慢：{elapsed:.2f}s'
    result = worker.call('prewarm', {'modules': ['json']}, timeout=10)
    assert result and result.get('ok') is True
    assert 'json' in (result.get('loaded') or [])
    result0 = worker.call('prewarm', {'modules': []}, timeout=10)
    assert result0 and result0.get('ok') is True
    worker.close()


def test_start_worker_warmup_prewarms_compute_and_strategy(monkeypatch):
    from minibt.desk.app import Desk
    import minibt.desk.worker as worker_mod

    calls = []
    done = threading.Event()

    class _FakeClient:
        def __init__(self, name):
            self.name = name

        def call(self, op, args, timeout=60.0, **_kwargs):
            calls.append((self.name, op, list((args or {}).get('modules') or [])))
            if len(calls) >= 2:
                done.set()
            return {'ok': True}

    monkeypatch.setattr(worker_mod, 'shared_worker',
                        lambda name='compute', **kw: _FakeClient(name))
    monkeypatch.setenv('MINIBT_DESK_STRATEGY_WARM_DELAY', '0')
    monkeypatch.setenv('MINIBT_DESK_NO_PATROL', '1')
    desk = Desk(offline=True, allow_trading=False, log_to_stdout=False)
    try:
        desk.start_worker_warmup()
        assert done.wait(3.0), calls
        by_name = {name: modules for name, _op, modules in calls}
        assert 'compute' in by_name and 'strategy' in by_name
        assert 'pandas' in by_name['compute']
        assert 'minibt.desk.indicators' in by_name['compute']
        # ★ Windows 线程池首次 import scipy.linalg 会卡 20~60s（pta_ha / numba）
        assert 'scipy.linalg' in by_name['compute']
        assert 'numba' in by_name['compute']
        assert 'pandas_ta' in by_name['compute']
        assert 'quantstats' in by_name['strategy']
        assert all(op == 'prewarm' for _name, op, _mods in calls)
    finally:
        desk.close()


def test_start_worker_warmup_warms_indicator_compute(monkeypatch):
    from minibt.desk.app import Desk
    import minibt.desk.worker as worker_mod

    calls = []
    done = threading.Event()

    class _FakeClient:
        def __init__(self, name):
            self.name = name

        def call(self, op, args, timeout=60.0, **_kwargs):
            calls.append((self.name, op, args))
            return {'ok': True}

        def call_readonly(self, op, args, timeout=60.0, **_kwargs):
            calls.append((self.name, op, args))
            if self.name == 'compute' and op == 'indicator_compute':
                done.set()
            return {'ok': True, 'payload': {'items': []}, 'errors': {}}

    monkeypatch.setattr(worker_mod, 'shared_worker',
                        lambda name='compute', **kw: _FakeClient(name))
    monkeypatch.setenv('MINIBT_DESK_STRATEGY_WARM_DELAY', '0')
    monkeypatch.setenv('MINIBT_DESK_NO_PATROL', '1')
    desk = Desk(offline=True, allow_trading=False, log_to_stdout=False)
    try:
        desk.start_worker_warmup()
        assert done.wait(3.0), calls
        warm = [args for name, op, args in calls
                if name == 'compute' and op == 'indicator_compute']
        assert warm
        assert warm[0]['frame']['columns'] == ['datetime', 'close']
        assert warm[0]['symbol'] == '__desk_warmup__'
    finally:
        desk.close()


def test_ws_flush_attaches_source_timestamp_to_text_and_binary():
    from minibt.desk.binary import decode_binary_header, decode_binary_patch
    from minibt.desk.ws import DeskSocketHub

    class _Client:
        id = 1
        alive = True
        scope = None

        def __init__(self):
            self.texts = []
            self.binaries = []

        def send_text(self, text):
            self.texts.append(text)

        def send_binary(self, data):
            self.binaries.append(data)

    hub = DeskSocketHub(object(), batch_interval=0.01)
    client = _Client()
    hub._clients[1] = client                              # noqa: SLF001

    before = time.time() * 1000.0
    hub.publish({'type': 'toast', 'text': 'hi'})
    assert hub.flush() == 1
    assert client.texts
    text_msg = json.loads(client.texts[-1])
    assert text_msg['type'] == 'patch'
    assert isinstance(text_msg.get('t'), (int, float))
    assert text_msg['t'] >= before - 5.0

    bars = [{'time': 1_700_000_000 + i * 60, 'open': 1.0, 'high': 2.0,
             'low': 0.5, 'close': 1.5, 'volume': 10.0}
            for i in range(200)]
    before2 = time.time() * 1000.0
    hub.publish({'type': 'kline', 'symbol': 'X', 'replace': True,
                 'bars': bars})
    assert hub.flush() == 1
    assert client.binaries
    frame = client.binaries[-1]
    header = decode_binary_header(frame)
    assert header and header.get('t', 0) >= before2 - 5.0
    decoded = decode_binary_patch(frame)
    assert decoded and len(decoded['bars']) == 200


def test_client_perf_command_merges_into_perf_report():
    from minibt.desk.app import Desk

    desk = Desk(offline=True, allow_trading=False, log_to_stdout=False)
    try:
        payload = {
            'cmd': 'client_perf',
            'payload': {
                'longtask': {'count': 2, 'p99_ms': 120.0},
                'raf': {'count': 100, 'p99_ms': 18.0},
                'patch': {'transport': {'p99_ms': 4.0},
                          'paint': {'p99_ms': 22.0}},
                'window_s': 5.0,
            },
        }
        desk.handle('desk_~_' + json.dumps(payload))
        report = desk.perf_report()
        client = report['client']
        assert client['longtask']['p99_ms'] == 120.0
        assert client['patch']['paint']['p99_ms'] == 22.0
        assert client['window_s'] == 5.0
    finally:
        desk.close()


def test_sse_hub_publish_patch_encodes_in_background_thread():
    from minibt.desk.web import _Hub

    hub = _Hub()
    channel = hub.add()
    hub.publish_patch({'type': 'toast', 'text': '后台编码'})
    script = channel.get(timeout=2.0)
    assert script.startswith('window.__desk.applyPatch(')
    assert '后台编码' in script
    assert '__desk_src=' in script
