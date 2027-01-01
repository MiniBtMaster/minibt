"""策略实盘：主线程不卡（异步 stop / 重启）+ 日志合批 + 计数/参数传递 ✓"""
from __future__ import annotations

import json
import threading
import time

import pytest


def _desk(tmp_path, monkeypatch):
    from minibt.desk import app as appmod, user_prefs

    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    desk = appmod.Desk(offline=True, allow_trading=True)
    desk.sent = []
    desk.sender = desk.sent.append
    desk._booted = True
    desk.log_to_stdout = False
    desk.log_to_ui = False
    return desk


def test_strategy_live_stop_is_nonblocking_and_reaps(tmp_path):
    from minibt.desk.strategy_live import StrategyLive

    class Desk:
        trading = True

        def push_log(self, *args, **kwargs):
            pass

    path = tmp_path / 's.py'
    path.write_text('from minibt import *\n', encoding='utf-8')
    live = StrategyLive(Desk(), str(path))
    done = threading.Event()

    class SlowProc:
        pid = 1234

        def poll(self):
            return 0 if done.is_set() else None

        def terminate(self):
            # 模拟子进程收到 terminate 后还要 0.25s 才退出
            threading.Timer(0.25, done.set).start()

        def wait(self, timeout=None):
            time.sleep(min(0.25, float(timeout or 0.25)))
            done.set()
            return 0

        def kill(self):
            done.set()

    notices = []
    live.on_change = lambda: notices.append(1)

    def worker():
        try:
            done.wait(2.0)
            time.sleep(0.05)
        finally:
            live.on_change()

    live._proc = SlowProc()
    live.thread = threading.Thread(target=worker, daemon=True)
    live.thread.start()
    started = time.perf_counter()
    status = live.stop()
    elapsed = time.perf_counter() - started
    assert elapsed < 0.1, elapsed             # 主线程只 terminate + 返回 ✓
    assert status['running'] is False
    deadline = time.monotonic() + 3.0
    while time.monotonic() < deadline and (
            live.thread is not None or live._proc is not None):
        time.sleep(0.02)
    assert live.thread is None and live._proc is None
    assert notices == [1]


def test_strategy_live_batches_child_output_and_parses_stats(
        tmp_path, monkeypatch):
    from minibt.desk import strategy_live as module

    logs = []

    class Desk:
        trading = True

        def push_log(self, text, level='info'):
            logs.append((text, level))

    path = tmp_path / 's.py'
    path.write_text('from minibt import *\n', encoding='utf-8')
    live = module.StrategyLive(Desk(), str(path))
    live.params = {'fast': 3, 'slow': 5}
    live._log = lambda text, level='info': logs.append((text, level))

    class FakeStdout:
        def __iter__(self):
            yield '@@MINIBT_LIVE_STATS@@ ' + json.dumps(
                {'calls': 7, 'executed': 3}) + '\n'
            for index in range(80):
                yield f'child output {index}\n'

    class FakeProc:
        pid = 4321
        stdout = FakeStdout()

        def poll(self):
            return 0

        def terminate(self):
            pass

        def wait(self, timeout=None):
            return 0

    captured_env = {}

    def fake_popen(cmd, **kwargs):
        captured_env.update(kwargs.get('env') or {})
        return FakeProc()

    monkeypatch.setattr(module.subprocess, 'Popen', fake_popen)
    live._run_once()
    assert json.loads(captured_env['MINIBT_LIVE_PARAMS']) == {
        'fast': 3, 'slow': 5}
    assert live._calls == 7 and live._bars == 3
    body = '\n'.join(text for text, _level in logs)
    assert 'child output 0' in body and 'child output 79' in body
    assert '已合并' in body
    # 80 行输出被合并成少量补丁（不是 80 次 push_log）✓
    assert len(logs) <= 8, len(logs)


def test_live_runner_params_env_and_stats_line(monkeypatch, tmp_path):
    from minibt.desk import live_runner

    monkeypatch.setenv('MINIBT_LIVE_PARAMS', '{"length": 20}')
    assert live_runner._params_from_env() == {'length': 20}
    monkeypatch.setenv('MINIBT_LIVE_PARAMS', '[]')
    assert live_runner._params_from_env() == {}

    state = {'calls': 0, 'executed': 0}
    live_runner._emit_stats(state)
    # 统计行格式可被父进程解析（不依赖 stdout 捕获）
    assert live_runner.STATS_PREFIX.startswith('@@MINIBT_LIVE_STATS@@')


def test_restart_strategy_live_all_does_not_block_main_thread(tmp_path,
                                                              monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    started = threading.Event()

    class SlowLive:
        running = True

        def stop_wait(self, timeout=3.0):
            time.sleep(0.2)
            self.running = False
            return {'running': False}

        def start(self):
            self.running = True
            started.set()
            return {'running': True}

    live = SlowLive()
    desk._strategy_lives = {'x': live}
    t0 = time.perf_counter()
    desk._restart_strategy_live_all()
    elapsed = time.perf_counter() - t0
    assert elapsed < 0.1, elapsed
    assert started.wait(2.0)


def test_start_strategy_live_python_api(tmp_path, monkeypatch):
    class FakeLive:
        def __init__(self, desk, file, params=None, config=None):
            self.desk = desk
            self.file = str(file)
            self.params = dict(params or {})
            self.running = False
            self.on_change = None

        def start(self):
            self.running = True
            return self.status()

        def stop(self):
            self.running = False
            return self.status()

        def status(self):
            return {'file': self.file, 'name': 's', 'running': self.running,
                    'pid': 1 if self.running else 0, 'error': ''}

    monkeypatch.setattr('minibt.desk.strategy_live.StrategyLive', FakeLive)
    monkeypatch.setattr('minibt.desk.user_prefs.settings', lambda: {})
    desk = _desk(tmp_path, monkeypatch)
    path = tmp_path / 's.py'
    path.write_text('from minibt import *\n', encoding='utf-8')
    status = desk.start_strategy_live(str(path), params={'fast': 3})
    assert status['running'] is True
    assert desk._live_map()
    live = next(iter(desk._live_map().values()))
    assert live.params == {'fast': 3}


def test_start_rejected_while_previous_process_is_stopping(tmp_path,
                                                           monkeypatch):
    from minibt.desk import live_control
    from types import SimpleNamespace

    desk = _desk(tmp_path, monkeypatch)
    monkeypatch.setattr('minibt.desk.user_prefs.settings', lambda: {})
    path = tmp_path / 's.py'
    path.write_text('from minibt import *\n', encoding='utf-8')
    desk.trading = True
    key = live_control.normalize(str(path))
    old = SimpleNamespace(stopping=True, running=False)
    desk._strategy_live_stopping = {key: old}
    assert desk._live_stopping()[key] is old
    desk._on_strategy_live_start({'file': str(path), 'confirm': True})
    assert desk._live_map() == {}                 # 没有起第二个进程 ✓
    assert any('正在停止' in str(item) for item in desk.sent)
    old.stopping = False
    assert key not in desk._live_stopping()       # 停干净后自动清理 ✓
