# coding: utf-8
"""外盘数据接口复查 · P0 修复的回归测试（用户 2026-12-25）✓

| # | 修的东西 | 这里的用例 |
|---|---|---|
| 1 | `feed_health.LABELS` 缺 global/fx/mt5/ib | `test_feed_health_labels_cover_overseas` |
| 2 | FX / MT5 时段 unknown → 24×5 | `test_fx_session_24x5` / `test_mt5_session` |
| 3 | Yahoo 没 cookie+crumb 就 403 | `test_crumb_retry_on_403` / `test_with_crumb_url` |
| 3b | 复权口径写清（只拆股、不含分红） | `test_price_adjust_is_split_only` |
| 4 | `export_dataset` 提到 BaseFeed | `test_export_dataset_available_for_fx_and_mt5` |
| 5 | 富途没连 → 美股/港股由 Yahoo 兜底 | `test_stock_symbols_fall_back_to_yahoo` |
"""
from __future__ import annotations

import datetime as dt

import pytest

from minibt.desk import feeds, fx_feed, global_market as gm, market_sessions
from minibt.desk import mt5_feed, symbols as sym

UTC = dt.timezone.utc


# ---------------------------------------------------------------- P0-1 标签
def test_feed_health_labels_cover_overseas():
    from minibt.desk.feed_health import FeedHealthManager
    labels = FeedHealthManager.LABELS
    for kind in ('global', 'fx', 'mt5', 'ib'):
        assert kind in labels, kind
        assert labels[kind] and labels[kind] != kind


# ------------------------------------------------------------ P0-2 FX / MT5 时段
def _at(text: str) -> float:
    return dt.datetime.fromisoformat(text).replace(tzinfo=UTC).timestamp()


def test_fx_session_24x5():
    assert market_sessions.market_of('FX.EURUSD') == 'fx'
    assert market_sessions.market_of('FX.XAUUSD') == 'fx'
    # 周四中午 / 周五中午 → 开市
    assert market_sessions.session_state(
        'FX.EURUSD', _at('2026-12-24 12:00'))['open'] is True
    assert market_sessions.session_state(
        'FX.EURUSD', _at('2026-12-25 12:00'))['open'] is True
    # 周五 22:00 UTC 之后 → 已收盘
    assert market_sessions.session_state(
        'FX.EURUSD', _at('2026-12-25 23:00'))['open'] is False
    # 周六 → 休市
    assert market_sessions.session_state(
        'FX.EURUSD', _at('2026-12-26 12:00'))['phase'] == 'weekend'
    # 周日 22:00 UTC 之前还没开，之后开了 ✓
    assert market_sessions.session_state(
        'FX.EURUSD', _at('2026-12-27 12:00'))['open'] is False
    assert market_sessions.session_state(
        'FX.EURUSD', _at('2026-12-27 23:00'))['open'] is True


def test_mt5_session():
    assert market_sessions.market_of('MT5.EURUSD') == 'mt5'
    # 外汇类符号 → 24×5
    assert market_sessions.session_state(
        'MT5.EURUSD', _at('2026-12-24 12:00'))['open'] is True
    assert market_sessions.session_state(
        'MT5.XAUUSD', _at('2026-12-24 03:00'))['open'] is True
    # 指数 CFD 各家时段不同 → 保持 unknown（不硬猜 ✓）
    assert market_sessions.session_state(
        'MT5.US500', _at('2026-12-24 12:00'))['open'] is None


# ------------------------------------------------------------- P0-3 Yahoo crumb
def test_with_crumb_url():
    url = 'https://query1.finance.yahoo.com/v8/finance/chart/AAPL?range=1d'
    assert gm._with_crumb(url, 'abc').endswith('&crumb=abc')
    assert 'crumb' not in gm._with_crumb(url, '')


def test_crumb_retry_on_403(monkeypatch):
    """403 → 换一次 crumb 重试；第二次成功就返回数据 ✓"""
    calls = []

    class _Resp:
        def __init__(self, payload):
            self._payload = payload

        def read(self):
            return self._payload

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    class _Opener:
        def open(self, request, timeout=None):
            calls.append(request.full_url)
            if len(calls) == 1:
                error = gm.urllib.error.HTTPError(
                    request.full_url, 403, 'Forbidden', {}, None)
                raise error
            return _Resp(b'{"chart": {"result": []}}')

    crumbs = iter(['first', 'second'])

    def fake_session(proxy='', force=False):
        return next(crumbs), _Opener()

    monkeypatch.setattr(gm, '_crumb_session', fake_session)
    data = gm._http_json(
        'https://query1.finance.yahoo.com/v8/finance/chart/AAPL?range=1d')
    assert data == {'chart': {'result': []}}
    assert len(calls) == 2
    assert 'crumb=first' in calls[0] and 'crumb=second' in calls[1]


def test_403_gets_human_message(monkeypatch):
    """403 的状态文案是人话，不是一整张 HTML 页 ✓"""
    feed = gm.GlobalFeed(offline=False)
    feed._offline = True                 # 别真的起后台线程
    feed._note_error('t', gm.GlobalHttpError(
        403, 'https://query1.finance.yahoo.com/x',
        '<!DOCTYPE html><html lang="zh">...'))
    state = feed.status()
    assert state['error_status'] == 403
    assert '拒绝' in state['error'] and 'DOCTYPE' not in state['error']
    feed.close()


# --------------------------------------------------------- P0-3b 复权口径声明
def test_price_adjust_is_split_only():
    feed = gm.GlobalFeed(offline=True)
    caps = feed.capabilities()
    assert caps['price_adjust'] == 'split'
    assert caps['price_basis'] == 'raw'
    assert caps['yahoo_fallback'] is True
    assert caps['live'] == 'delayed'
    feed.close()


# ------------------------------------------------------------- P0-4 导出数据集
def test_export_dataset_available_for_fx_and_mt5():
    """`export_dataset` 现在在 BaseFeed 上 → 每个源都有 ✓"""
    assert callable(getattr(feeds.BaseFeed, 'export_dataset'))
    assert callable(getattr(fx_feed.FxFeed, 'export_dataset'))
    assert callable(getattr(mt5_feed.Mt5Feed, 'export_dataset'))


# ------------------------------------------------- P0-5 股票代码 → Yahoo 兜底
def test_yahoo_symbol_maps_stock_prefixes():
    assert gm.yahoo_symbol('GLOBAL.SPX') == '^GSPC'
    assert gm.yahoo_symbol('US.AAPL') == 'AAPL'
    assert gm.yahoo_symbol('US.BRK.B') == 'BRK-B'
    assert gm.yahoo_symbol('HK.00700') == '0700.HK'
    assert gm.yahoo_symbol('HK.0005') == '0005.HK'
    assert gm.yahoo_symbol('TSE.7203') == '7203.T'
    assert gm.yahoo_symbol('LSE.VOD') == 'VOD.L'
    assert gm.yahoo_symbol('XETRA.SAP') == 'SAP.DE'
    assert gm.yahoo_symbol('TW.2330') == '2330.TW'


def test_is_yahoo_any_gates_futures():
    assert gm.is_yahoo_any('GLOBAL.SPX') is True
    assert gm.is_yahoo_any('US.AAPL') is True
    assert gm.is_yahoo_any('SHFE.rb2610') is False      # 期货 ≠ Yahoo
    assert gm.is_yahoo_any('') is False


def test_stock_symbols_fall_back_to_yahoo():
    """富途没连 → `US.AAPL` / `HK.00700` 由全球（Yahoo）兜底；期货不回落 ✓"""
    class _NoStock(feeds.BaseFeed):
        kind = channel = 'stocks'

        def available(self):
            return False

    glob = gm.GlobalFeed(offline=True)
    glob._offline = False                      # 假装在线（不发请求）
    try:
        assert feeds.pick_feed([_NoStock(), glob], 'US.AAPL') is glob
        assert feeds.pick_feed([_NoStock(), glob], 'HK.00700') is glob
        assert feeds.pick_feed([_NoStock(), glob], 'TSE.7203') is glob
        # 期货 / 国内股票代码**不能**被只读源顶掉 ✓
        assert feeds.pick_feed([_NoStock(), glob], 'SHFE.rb2610') is None
    finally:
        glob.close()


def test_global_symbol_routing_keeps_stocks_owner():
    # 前缀仍然归股票 → 优先走富途（有 OpenD 时用实时）
    assert sym.owner_of('US.AAPL') == 'stocks'
    assert sym.owner_of('GLOBAL.SPX') == 'global'
