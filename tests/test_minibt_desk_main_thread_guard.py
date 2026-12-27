# coding: utf-8
"""主线程禁阻塞审计：Talyx 式 non-blocking guard + 禁止裸无限锁 ✓"""
from __future__ import annotations

import pathlib
import time

from minibt.desk import accounts
from minibt.desk.feeds import api_lock, api_locked

ROOT = pathlib.Path(__file__).resolve().parents[1]
DESK = ROOT / 'minibt' / 'desk'


def test_no_unbounded_api_lock_outside_feeds():
    """除 feeds 内部实现外，任何 desk 模块不得再出现裸 `with api_lock(api):` ✓"""
    offenders = []
    for path in sorted(DESK.glob('*.py')):
        if path.name == 'feeds.py':
            continue
        text = path.read_text(encoding='utf-8')
        if 'with api_lock(' in text or 'api_lock(api)' in text:
            offenders.append(path.name)
    assert offenders == [], offenders
    # accounts / trading 统一走 api_locked
    assert 'from .feeds import api_locked' in (
        DESK / 'trading.py').read_text(encoding='utf-8')
    assert 'from .feeds import api_locked' in (
        DESK / 'accounts.py').read_text(encoding='utf-8')


class _LazyLoop:
    def __init__(self):
        self._running = False

    def is_running(self):
        return self._running


class _BlockingTqApi:
    """模拟 TqSdk 断线时 wait_update 会睡 30 秒 + get_position 内部等待。"""
    def __init__(self):
        self._loop = _LazyLoop()
        self.waited = 0
        self.raw_wait_calls = 0

    def wait_update(self, deadline=None, _task=None):
        self.raw_wait_calls += 1
        time.sleep(5.0)
        return False

    def get_position(self, symbol, **kwargs):
        if not self._loop.is_running():
            self.wait_update(deadline=time.time() + 30)
        return {'symbol': symbol, 'pos_long': 2, 'pos_short': 0}


def test_api_locked_blocks_tqsdk_internal_waits_and_restores():
    api = _BlockingTqApi()
    started = time.perf_counter()
    with api_locked(api, timeout=0.2):
        row = api.get_position('DCE.pp2701')
    spent = time.perf_counter() - started
    assert row['pos_long'] == 2
    assert spent < 0.5
    assert api.raw_wait_calls == 0
    # 离开 guard 后恢复原 bound method / loop 状态 ✓
    assert api._loop.is_running() is False
    assert getattr(api.wait_update, '__self__', None) is api


def test_api_locked_nested_guard_restores_only_outermost():
    api = _BlockingTqApi()
    with api_locked(api, timeout=0.2):
        assert api._loop.is_running() is True
        with api_locked(api, timeout=0.2):
            assert api._loop.is_running() is True
            assert api.get_position('DCE.pp2701')['pos_long'] == 2
        # 内层退出后，外层保护仍生效
        assert api._loop.is_running() is True
        assert api.get_position('DCE.pp2701')['pos_long'] == 2
    assert api._loop.is_running() is False
    assert api.raw_wait_calls == 0


def test_accounts_locked_api_uses_guard():
    api = _BlockingTqApi()
    with accounts._locked_api(api, timeout=0.2):
        assert api._loop.is_running() is True
        assert api.get_position('DCE.pp2701')['pos_long'] == 2
    assert api._loop.is_running() is False
    assert api.raw_wait_calls == 0
    # 锁已被外部线程占用时，超时而不是挂住 ✓
    import threading
    lock = api_lock(api)
    holding = threading.Event()
    release = threading.Event()

    def hold():
        with lock:
            holding.set()
            release.wait(2.0)

    thread = threading.Thread(target=hold, daemon=True)
    thread.start()
    try:
        assert holding.wait(1.0)
        try:
            with accounts._locked_api(api, timeout=0.02):
                raise AssertionError('should timeout')
        except TimeoutError:
            pass
    finally:
        release.set()
        thread.join(1.0)
