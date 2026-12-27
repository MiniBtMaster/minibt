# -*- coding: utf-8 -*-
"""付费 / 需密钥深度源（`minibt/desk/deep_sources.py`）测试 ✓

全部离线：解析器用合成 payload；HTTP 用 monkeypatch 拦掉。
"""
from __future__ import annotations

import json

import pytest

from minibt.desk import deep_sources as deep

ENV_KEYS = (
    'ALPACA_API_KEY', 'ALPACA_API_SECRET', 'APCA_API_KEY_ID',
    'APCA_API_SECRET_KEY', 'DATABENTO_API_KEY', 'NASDAQ_DATA_LINK_API_KEY',
    'SHARADAR_API_KEY', 'TARDIS_API_KEY', 'FUGLE_API_KEY',
)


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for key in ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    yield


def test_status_lists_five_sources_and_hides_keys(monkeypatch):
    rows = deep.status()
    ids = [row['id'] for row in rows]
    assert ids == ['alpaca', 'databento', 'sharadar', 'tardis', 'fugle']
    assert all(row['configured'] is False for row in rows)
    assert all(row['key_length'] == 0 for row in rows)
    monkeypatch.setenv('ALPACA_API_KEY', 'PKTEST123456')
    monkeypatch.setenv('ALPACA_API_SECRET', 'SKTEST')
    row = [item for item in deep.status() if item['id'] == 'alpaca'][0]
    assert row['configured'] is True
    assert row['key_length'] == len('PKTEST123456')
    # **不回显密钥**：status 里不能出现 key 的值
    assert 'PKTEST123456' not in json.dumps(deep.status(), ensure_ascii=False)


def test_configured_needs_secret_for_alpaca(monkeypatch):
    monkeypatch.setenv('ALPACA_API_KEY', 'k')
    assert deep.configured('alpaca') is False      # 还缺 secret ✓
    monkeypatch.setenv('ALPACA_API_SECRET', 's')
    assert deep.configured('alpaca') is True
    monkeypatch.setenv('DATABENTO_API_KEY', 'db')
    assert deep.configured('databento') is True
    assert deep.configured('nope') is False


def test_estimate_requires_confirmation_for_paid():
    plan = deep.plan('databento', 'GLOBAL.NVDA', cycle=86400, limit=1000)
    est = deep.estimate(plan)
    assert est['billing'] == 'paid'
    assert est['requires_confirmation'] is True
    assert est['can_fetch'] is False and est['status'] == 'confirm_required'
    # 确认后才允许取
    plan2 = deep.plan('databento', 'GLOBAL.NVDA', cycle=86400, limit=1000,
                      confirm_paid=True)
    est2 = deep.estimate(plan2)
    assert est2['can_fetch'] is True and est2['confirmed'] is True


def test_fetch_without_credentials_does_not_raise(monkeypatch):
    def boom(*args, **kwargs):
        raise AssertionError('没 key 不该发请求')

    monkeypatch.setattr(deep, '_request', boom)
    out = deep.fetch_bars('alpaca', 'GLOBAL.NVDA', confirm_paid=True)
    assert out['ok'] is False and out['status'] == 'no_credentials'
    assert 'ALPACA_API_KEY' in out['error']
    assert out.get('doc')


def test_fetch_unknown_source():
    out = deep.fetch_bars('nope', 'X', confirm_paid=True)
    assert out['status'] == 'unknown_source'


def test_paid_source_not_called_without_confirm(monkeypatch):
    monkeypatch.setenv('DATABENTO_API_KEY', 'db-key')
    called = []

    def fake_request(*args, **kwargs):
        called.append(1)
        return b''

    monkeypatch.setattr(deep, '_request', fake_request)
    out = deep.fetch_bars('databento', 'GLOBAL.NVDA', cycle=86400)
    assert out['ok'] is False and out['status'] == 'confirm_required'
    assert called == [], '未确认就发了请求 ✗'


def test_alpaca_fetch_builds_frame(monkeypatch):
    monkeypatch.setenv('ALPACA_API_KEY', 'k')
    monkeypatch.setenv('ALPACA_API_SECRET', 's')
    payload = {'bars': {'NVDA': [
        {'t': '2024-01-02T05:00:00Z', 'o': 480.0, 'h': 485.0, 'l': 478.0,
         'c': 481.0, 'v': 1000},
        {'t': '2024-01-03T05:00:00Z', 'o': 481.0, 'h': 490.0, 'l': 480.0,
         'c': 489.0, 'v': 1200},
    ]}, 'next_page_token': None}
    monkeypatch.setattr(deep, '_request',
                        lambda *a, **k: payload)
    out = deep.fetch_bars('alpaca', 'GLOBAL.NVDA', cycle=86400,
                          start='2024-01-01', confirm_paid=True)
    assert out['ok'] is True and out['status'] == 'done'
    frame = out['frame']
    assert out['rows'] == 2
    assert list(frame.columns)[:6] == ['datetime', 'open', 'high', 'low',
                                       'close', 'volume']
    assert frame['symbol'].iloc[0] == 'GLOBAL.NVDA'
    assert int(frame['duration'].iloc[0]) == 86400
    assert abs(float(frame['close'].iloc[-1]) - 489.0) < 1e-9
    # datetime 是纳秒 int64 ✓
    assert int(frame['datetime'].iloc[0]) == 1704171600 * 10 ** 9


def test_parsers_all_five():
    # Alpaca
    f1 = deep.parse_alpaca_bars({'bars': {'AAPL': [
        {'t': '2024-01-02T05:00:00Z', 'o': 1, 'h': 2, 'l': 0.5, 'c': 1.5,
         'v': 10}]}}, 'GLOBAL.AAPL', 86400)
    assert len(f1) == 1 and f1['close'].iloc[0] == 1.5
    # Databento（jsonl）
    body = (b'{"hd": {"ts_event": "2024-01-02T00:00:00Z"}, "open": "10.0", '
            b'"high": "11.0", "low": "9.0", "close": "10.5", "volume": "100"}\n')
    f2 = deep.parse_databento_jsonl(body, 'GLOBAL.AAPL', 86400)
    assert len(f2) == 1 and f2['close'].iloc[0] == 10.5
    # Sharadar
    payload3 = {'datatable': {
        'columns': [{'name': n} for n in
                    ('ticker', 'date', 'open', 'high', 'low', 'close',
                     'volume')],
        'data': [['AAPL', '2024-01-02', 10.0, 11.0, 9.0, 10.5, 1000]]}}
    f3 = deep.parse_sharadar(payload3, 'GLOBAL.AAPL', 86400)
    assert len(f3) == 1 and f3['close'].iloc[0] == 10.5
    # Fugle
    f4 = deep.parse_fugle_candles({'candles': [
        {'date': '2024-01-02', 'open': 593.0, 'high': 600.0, 'low': 590.0,
         'close': 598.0, 'volume': 1000}]}, 'GLOBAL.2330', 86400)
    assert len(f4) == 1 and f4['close'].iloc[0] == 598.0
    # Tardis 逐笔 → 聚合成 K 线（同一分钟两笔 → 1 根，量相加 ✓）
    csv_text = ('exchange,symbol,id,localTimestamp,Timestamp,Price,Amount,Side\n'
                'binance,BTCUSDT,1,0,1704171610000000000,100.0,2.0,buy\n'
                'binance,BTCUSDT,2,0,1704171620000000000,105.0,3.0,sell\n'
                'binance,BTCUSDT,3,0,1704171690000000000,99.0,1.0,buy\n')
    f5 = deep.parse_tardis_trades(csv_text, 'BINANCE.BTCUSDT', 60)
    assert len(f5) == 2
    first = f5.iloc[0]
    assert float(first['open']) == 100.0
    assert float(first['high']) == 105.0
    assert float(first['low']) == 100.0
    assert float(first['close']) == 105.0
    assert float(first['volume']) == 5.0


def test_ticker_helper():
    assert deep._ticker('GLOBAL.NVDA') == 'NVDA'
    assert deep._ticker('US.AAPL') == 'AAPL'
    assert deep._ticker('TWSE.2330') == '2330'
    assert deep._ticker('2330') == '2330'
