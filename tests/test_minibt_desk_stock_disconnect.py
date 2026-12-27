# coding: utf-8
"""富途 OpenD 关闭 / 更新：不阻塞界面、断开提示、可重新登录恢复 ✓"""
from __future__ import annotations

import threading
import time

import pytest


def test_stock_api_wait_update_circuit_breaker_when_opend_down():
    from minibt.stock_api import StockApi

    api = object.__new__(StockApi)
    api._closed = False
    api._link_alive = True
    api._link_checked_at = 0.0
    api._link_error = ''
    api.host = '127.0.0.1'
    api.port = 1                       # 必然拒绝连接
    api.poll_interval = 0.02
    api._changed = set()
    calls = []
    api._refresh = lambda: calls.append('refresh')
    started = time.monotonic()
    api.wait_update(0.01)
    assert time.monotonic() - started < 0.5
    assert api.connected() is False
    assert calls == []                 # 熔断后不碰 futu 上下文 ✓

    # OpenD 恢复 → 探测成功后允许刷新 ✓
    api._probe_gateway = lambda timeout=0.25: True
    api._link_checked_at = 0.0
    api.wait_update(0.01)
    assert api.connected() is True
    assert calls == ['refresh']


def test_stock_feed_available_false_and_guard_skips_when_disconnected():
    from minibt.desk.feeds import StockFeed

    class _Api:
        def connected(self):
            return False

    feed = StockFeed(_Api(), 'stocks')
    assert feed.available() is False
    ran = []
    assert feed._guarded(lambda: ran.append(1) or 'X', 'D') == 'D'
    assert ran == []
    assert feed.klines('SSE.600000', 60, 100) is None


def test_desk_pushes_disconnect_notice_and_recovery_and_keeps_other_markets():
    from minibt.desk.app import Desk
    from minibt.desk.feeds import StockFeed

    class _Api:
        def __init__(self):
            self.ok = True
            self.host = '127.0.0.1'
            self.port = 11111

        def connected(self):
            return self.ok

        def link_status(self):
            return {'connected': self.ok, 'host': self.host,
                    'port': self.port, 'error': '' if self.ok else 'refused'}

    desk = Desk.__new__(Desk)
    desk.sent = []
    desk.push = lambda patch: desk.sent.append(patch)
    desk.push_log = lambda text, level='info': desk.sent.append(
        {'type': 'log', 'text': text, 'level': level})
    desk.tabs = {}
    desk._account_cache = {('SSE.600000', 'futu'): {'type': 'account'}}
    api = _Api()
    feed = StockFeed(api, 'stocks')
    desk.stocks = feed
    desk._watch_stock_link(feed)       # 初始 connected
    api.ok = False
    desk._watch_stock_link(feed)
    desk._drain_stock_link_state()
    kinds = [item.get('type') for item in desk.sent]
    assert 'toast' in kinds and 'login' in kinds and 'log' in kinds
    text = ' '.join(str(item.get('text') or '') for item in desk.sent)
    assert 'FutuOpenD' in text
    assert '期货 / 本地图表不受影响' in text or '期货' in text
    login = next(item for item in desk.sent if item.get('type') == 'login')
    assert login.get('state') == 'error' and login.get('ok') is False
    assert ('SSE.600000', 'futu') not in desk._account_cache
    # 再次断开同一状态不重复提醒 ✓
    desk.sent.clear()
    desk._watch_stock_link(feed)
    desk._drain_stock_link_state()
    assert desk.sent == []
    # OpenD 恢复 → 提示恢复 + 登录状态 ok ✓
    api.ok = True
    desk._watch_stock_link(feed)
    desk._drain_stock_link_state()
    login_ok = next(item for item in desk.sent
                    if item.get('type') == 'login')
    assert login_ok.get('state') == 'ok' and login_ok.get('ok') is True
    assert any('恢复' in str(item.get('text') or '')
               for item in desk.sent)


def test_account_lock_has_timeout_so_ui_not_blocked_by_market_pump():
    from minibt.desk import accounts
    from minibt.desk.feeds import api_lock

    api = object()
    lock = api_lock(api)
    entered = threading.Event()
    release = threading.Event()

    def holder():
        with lock:
            entered.set()
            release.wait(2.0)

    thread = threading.Thread(target=holder, daemon=True)
    thread.start()
    assert entered.wait(1.0)
    started = time.monotonic()
    try:
        with pytest.raises(TimeoutError):
            with accounts._locked_api(api, timeout=0.05):
                pass
        assert time.monotonic() - started < 0.4
    finally:
        release.set()
        thread.join(1.0)
