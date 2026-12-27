# -*- coding: utf-8 -*-
"""实时外汇 / 贵金属（Swissquote BBO）测试 ✓

全离线：BBO 解析用合成 payload；HTTP 用 monkeypatch 拦掉。
"""
from __future__ import annotations

import json

import pytest

from minibt.desk import feeds as feedsmod
from minibt.desk import fx_feed as fx
from minibt.desk import symbols as sym


def _payload(bid=1.07094, ask=1.0711, ts=1798149600073):
    return [{
        'topo': {'platform': 'SwissquoteCapitalMarkets', 'server': 'Live7'},
        'spreadProfilePrices': [
            {'spreadProfile': 'premium', 'bidSpread': 0.65, 'askSpread': 0.65,
             'bid': bid + 0.00001, 'ask': ask + 0.00001},
            {'spreadProfile': 'prime', 'bidSpread': 0.4, 'askSpread': 0.4,
             'bid': bid + 0.00002, 'ask': ask + 0.00002},
            {'spreadProfile': 'elite', 'bidSpread': 0.0, 'askSpread': 0.0,
             'bid': bid, 'ask': ask},
        ],
        'ts': ts,
    }]


def test_catalog_and_alias():
    assert len(fx.INSTRUMENTS) == 19
    assert 'FX.XAUUSD' in fx.INSTRUMENTS and 'FX.EURUSD' in fx.INSTRUMENTS
    for symbol, item in fx.INSTRUMENTS.items():
        assert item.get('instrument') and item.get('name')
        assert item.get('tick') and item.get('history')
        assert fx.CN_NAMES.get(symbol), symbol
    # 中文别名以最常用词开头（搜索评分靠它进第 3 档 ✓）
    assert fx.CN_NAMES['FX.XAUUSD'].startswith('黄金')
    assert fx.CN_NAMES['FX.XAGUSD'].startswith('白银')
    rows = fx.catalog_rows()
    assert len(rows) == len(fx.INSTRUMENTS)
    assert rows[0]['type'] == 'FX_SPOT' and rows[0]['exchange'] == 'SWISSQUOTE'


def test_pick_price_prefers_elite_profile():
    parsed = fx.pick_price(_payload())
    assert parsed is not None
    bid, ask, ts = parsed
    assert (bid, ask) == (1.07094, 1.0711)     # elite 档（点差 0）✓
    assert ts == 1798149600073
    # 只有一档 / 没有 elite 也要能用
    only = [{'spreadProfilePrices': [{'spreadProfile': 'premium',
                                      'bid': 1.5, 'ask': 1.6}], 'ts': 1}]
    assert fx.pick_price(only)[:2] == (1.5, 1.6)
    # 垃圾输入 → None（不炸）
    assert fx.pick_price(None) is None
    assert fx.pick_price([]) is None
    assert fx.pick_price([{'spreadProfilePrices': [{'bid': 0, 'ask': 0}]}]) \
        is None


def test_row_of_builds_realtime_row():
    feed = fx.FxFeed(offline=True)
    row = feed._row_of('FX.EURUSD', _payload())
    assert row['symbol'] == 'FX.EURUSD'
    assert row['bid_price1'] == 1.07094 and row['ask_price1'] == 1.0711
    assert row['last'] == pytest.approx((1.07094 + 1.0711) / 2)
    assert row['decimals'] == 4
    assert row['source'] == 'swissquote'
    assert row['delay'] == ''                 # ★ 实时 → 没有延迟徽标 ✓
    assert row['quote_time']                       # HH:MM:SS
    assert set(row) == set(sym.ROW_FIELDS)
    feed.close()


def test_capabilities_are_realtime():
    feed = fx.FxFeed(offline=True)
    caps = feed.capabilities()
    assert caps['source'] == 'swissquote'
    assert caps['live'] == 'realtime' and caps['delayed'] is False
    assert caps['publish_delay'] == ''
    assert caps['has_book'] is False
    assert caps['supports_trade'] is False
    assert feed.kind == 'fx' and feed.channel == 'fx'
    feed.close()


def test_routing_never_falls_back():
    feed = fx.FxFeed(offline=True)

    class Other(feedsmod.BaseFeed):
        kind = 'futures'

    other = Other(None, 'futures')
    # 离线 → available False → None（**不能**落到期货源）
    assert feedsmod.pick_feed([feed, other], 'FX.EURUSD') is None
    feed._offline = False
    assert feedsmod.pick_feed([feed, other], 'FX.EURUSD') is feed
    assert sym.owner_of('FX.XAUUSD') == 'fx'
    assert sym.TYPE_OWNER['FX_SPOT'] == 'fx'


def test_quotes_reads_cache_and_wakes(monkeypatch):
    feed = fx.FxFeed(offline=True)
    feed._offline = False
    feed._rows['FX.EURUSD'] = feed._row_of('FX.EURUSD', _payload())
    rows = feed.quotes(['FX.EURUSD', 'FX.XAUUSD'])
    assert len(rows) == 1 and rows[0]['symbol'] == 'FX.EURUSD'
    # 缺的排进后台队列（不立刻发请求）
    assert 'FX.XAUUSD' in feed._extra_at
    feed.close()


def test_refresh_quotes_parallel(monkeypatch):
    feed = fx.FxFeed(offline=True)
    feed._offline = False
    calls = []

    def fake_http(url, timeout=6.0, proxy=''):
        calls.append(url)
        return _payload(1.1, 1.2)

    monkeypatch.setattr(fx, '_http_json', fake_http)
    feed._refresh_quotes(['FX.EURUSD', 'FX.XAUUSD', 'FX.USDJPY'])
    assert len(calls) == 3
    assert all('public-quotes/bboquotes/instrument/' in url for url in calls)
    rows = feed.quotes(['FX.EURUSD', 'FX.XAUUSD', 'FX.USDJPY'])
    assert len(rows) == 3
    assert feed.status()['ok'] is True
    feed.close()


def test_klines_delegate_to_history(monkeypatch):
    feed = fx.FxFeed(offline=True)
    seen = []

    class FakeHistory:
        def klines(self, symbol, cycle, length=500):
            seen.append(('klines', symbol, cycle))
            return f'frame:{symbol}'

        def ensure_klines(self, symbol, cycle, length=500, timeout=6.0):
            seen.append(('ensure', symbol, cycle))
            return f'frame:{symbol}'

    feed.history = FakeHistory()
    # 外汇 → GLOBAL.<PAIR>；金属 → 期货（GC/SI/PL/PA）
    assert feed.klines('FX.EURUSD', 86400) == 'frame:GLOBAL.EURUSD'
    assert feed.ensure_klines('FX.XAUUSD', 86400) == 'frame:GLOBAL.GC'
    assert ('ensure', 'GLOBAL.GC', 86400) in seen
    # 没有 history → None（不炸）
    feed.history = None
    assert feed.klines('FX.EURUSD', 86400) is None
    feed.close()


def test_selfcheck_reports_fx():
    from minibt.desk import selfcheck as sc
    info = sc.fx_summary(None)
    assert info['source'] == 'swissquote'
    assert info['instruments'] == 19
    assert info['live'] == 'realtime' and info['delayed'] is False
