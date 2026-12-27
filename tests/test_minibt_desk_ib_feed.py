# coding: utf-8
"""P1-6：IB（Interactive Brokers）行情源 —— 假客户端就能跑的单测 ✓

本机没有 IB Gateway → 真机路径不测；结构 / 路由 / 未连接行为全测 ✓
"""
from __future__ import annotations

import time

import pytest

from minibt.desk import feeds, ib_feed, market_sessions, symbols as sym


class _FakeClient:
    """假 RPC 客户端：只要有 `.call(action, **params)` ✓"""

    def __init__(self, connect_ok: bool = True):
        self.connect_ok = connect_ok
        self.calls: list[tuple] = []

    def call(self, action, **params):
        self.calls.append((action, params))
        if action == 'connect':
            if not self.connect_ok:
                return {'ok': False, 'error': '连不上 IB Gateway（127.0.0.1:7497）'}
            return {'ok': True, 'connected': True, 'accounts': ['DU123']}
        if action == 'quotes':
            return {'ok': True, 'quotes': {
                'IB.AAPL': {'last': 231.5, 'pre_close': 230.0,
                            'bid': 231.4, 'ask': 231.6, 'at': time.time()}}}
        if action == 'klines':
            bars = [{'datetime': 1766000000 + i * 60, 'open': 1.0 + i,
                     'high': 1.5 + i, 'low': 0.5 + i, 'close': 1.2 + i,
                     'volume': 10} for i in range(30)]
            return {'ok': True, 'bars': bars}
        return {'ok': False, 'error': action}


def _wait(predicate, timeout=3.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.05)
    return False


def test_symbol_parsing_and_valid_symbol():
    assert ib_feed.is_ib('IB.AAPL') is True
    assert ib_feed.is_ib('GLOBAL.SPX') is False
    assert ib_feed.bare_symbol('IB.AAPL') == 'AAPL'
    assert ib_feed.bare_symbol('IB.EUR.USD') == 'EUR.USD'
    assert ib_feed.contract_kind('IB.AAPL') == 'stock'
    assert ib_feed.contract_kind('IB.EUR.USD') == 'cash'
    assert ib_feed.contract_kind('IB.AAPL.USD') == ''      # 形态不支持
    assert ib_feed.contract_kind('IB.') == ''
    feed = ib_feed.IbFeed(offline=True)
    assert feed.valid_symbol('IB.AAPL') is True
    assert feed.valid_symbol('IB.EUR.USD') is True
    assert feed.valid_symbol('SHFE.rb2610') is False
    feed.close()


def test_offline_feed_is_unavailable_and_quiet():
    feed = ib_feed.IbFeed(offline=True)
    assert feed.available() is False
    assert feed.quotes(['IB.AAPL']) == []
    assert feed.klines('IB.AAPL', 60) is None
    assert feed.status().get('offline') is True
    feed.close()


def test_connect_failure_stays_unavailable():
    client = _FakeClient(connect_ok=False)
    feed = ib_feed.IbFeed(client=client, ttl=0.2)
    assert _wait(lambda: feed.status().get('rounds', 0) >= 1)
    assert feed.available() is False
    assert '连不上 IB Gateway' in str(feed.status().get('error'))
    feed.close()


def test_quotes_and_klines_from_background_thread():
    client = _FakeClient()
    feed = ib_feed.IbFeed(client=client, ttl=0.2)
    feed.set_visible(['IB.AAPL'])
    feed.set_charts(['IB.AAPL'])
    assert _wait(feed.available)
    assert feed.capabilities()['live'] == 'realtime'
    assert feed.capabilities()['delayed'] is False
    assert feed.capabilities()['has_book'] is False
    # 报价：后台线程按 `set_visible` 拉回来 ✓
    assert _wait(lambda: bool(feed.quotes(['IB.AAPL'])))
    row = feed.quotes(['IB.AAPL'])[0]
    assert row['symbol'] == 'IB.AAPL' and row['name'] == 'AAPL'
    assert row['last'] == 231.5 and row['source'] == 'ib'
    assert row['delay'] == ''                       # IB 是实时 → 不标延迟 ✓
    assert abs(row['chg_pct'] - 0.652) < 0.01
    # K 线：`ensure_klines` 会等后台线程 ✓
    frame = feed.ensure_klines('IB.AAPL', 60, 10, timeout=3.0)
    assert frame is not None and len(frame) == 10
    assert list(frame.columns)[:6] == ['datetime', 'open', 'high', 'low',
                                       'close', 'volume']
    assert frame['datetime'].iloc[-1] > frame['datetime'].iloc[0]
    feed.close()


def test_ib_registered_on_desk_and_routed():
    from minibt.desk.app import Desk

    desk = Desk(offline=True)
    assert desk.ib is not None
    channels = [getattr(item, 'channel', '?') for item in desk.feeds]
    assert channels == ['global', 'fx', 'mt5', 'ib']
    assert sym.owner_of('IB.AAPL') == 'ib'
    assert sym.owner_of_type('IB_MKT') == 'ib'
    # 离线 → 不可用 → 不假装有源（`pick_feed` 返回 None）✓
    assert feeds.pick_feed(desk.feeds, 'IB.AAPL') is None


def test_ib_fx_symbol_uses_24x5_session():
    assert market_sessions.market_of('IB.EUR.USD') == 'fx'
    # 股票不硬猜所属交易所 → unknown（IB 里美股 / 港股 / 欧股都有）
    assert market_sessions.market_of('IB.AAPL') == 'unknown'


def test_ib_summary_in_selfcheck():
    from minibt.desk import selfcheck

    out = selfcheck.ib_summary(None)
    assert out.get('source') == 'ib'
    assert out.get('connected') is False
