# coding: utf-8
"""外盘数据接口复查 · P1 / P2 修复的回归测试（用户 2026-12-25）✓

* P1-7：海外宏观序列（+ 期间排序修正，别把 2008 年当「最新」）、台股 / 费半 目录
* P1-8：延迟源的预警文案要带「延迟数据」
* P1-9：各源声明支持周期；IB 15 分钟不再静默拿到日线
* P2-10：节假日「内置 / 覆盖」分开给出
* P2-11：代理提示统一（`proxy_hint()`）+ 自检里一张网络表
"""
from __future__ import annotations

import datetime as dt

import pytest

from minibt.desk import feeds, global_market as gm, ib_feed, market_calendar
from minibt.desk import market_sessions, mt5_feed, selfcheck
from minibt.desk.info import providers


# ---------------------------------------------------------------- P1-7 宏观
def test_overseas_macro_series_registered():
    names = providers.macro_names()
    for key in ('us_cpi', 'jp_cpi', 'uk_cpi', 'de_cpi', 'jp_rate', 'uk_rate'):
        assert key in names, key
        spec = providers.MACRO_SERIES[key]
        assert spec['api'].startswith('macro_')
        assert spec['period'] == '时间' and spec['value'] == '现值'


def test_macro_sorted_by_period_not_position(monkeypatch):
    """`macro_usa_cpi_yoy` 是**旧在前** → 以前会把 2008 年当最新 ✗"""
    import pandas as pd

    frame = pd.DataFrame({                       # 旧在前（和真实接口一致）
        '时间': ['2008-01-01', '2026-10-01', '2026-11-01', '2026-12-01'],
        '现值': [4.3, 3.5, 3.7, float('nan')],
    })
    monkeypatch.setattr(providers, '_call', lambda name, *a, **k: frame)
    out = providers.fetch_macro(['us_cpi'], limit=2)
    item = out[0]
    assert [row[0] for row in item['points']] == ['2026-10-01', '2026-11-01']
    assert item['latest'] == ['2026-11-01', 3.7]


def test_period_key_formats():
    assert providers._period_key('2026-12-01') == (2026, 12)
    assert providers._period_key('2026年11月') == (2026, 11)
    assert providers._period_key('2026-11') == (2026, 11)
    assert providers._period_key('坏数据') is None


# ---------------------------------------------------------------- P1-7 台股
def test_global_catalog_has_tw_and_sox():
    assert gm.INSTRUMENTS['GLOBAL.TWII']['yahoo'] == '^TWII'
    assert gm.INSTRUMENTS['GLOBAL.SOX']['yahoo'] == '^SOX'
    assert gm.INSTRUMENTS['GLOBAL.TWII']['type'] == 'GLOBAL_INDEX'
    assert 'GLOBAL.TWII' in [row['symbol'] for row in gm.catalog_rows()]


def test_tw_stock_session_and_yahoo_mapping():
    assert gm.yahoo_symbol('TW.2330') == '2330.TW'
    assert market_sessions.market_of('TW.2330') == 'tw_stock'
    # 台北 10:00（= UTC 02:00）→ 开市
    stamp = dt.datetime(2026, 12, 24, 2, 0, tzinfo=dt.timezone.utc).timestamp()
    assert market_sessions.session_state('TW.2330', stamp)['open'] is True
    # 台北 15:00（= UTC 07:00）→ 已收盘
    stamp = dt.datetime(2026, 12, 24, 7, 0, tzinfo=dt.timezone.utc).timestamp()
    assert market_sessions.session_state('TW.2330', stamp)['open'] is False


# ---------------------------------------------------------------- P1-8 延迟提示
def test_alert_delay_note_mentions_delay():
    from minibt.desk.app import Desk

    desk = Desk(offline=True)
    glob = next((item for item in desk.feeds
                 if getattr(item, 'channel', '') == 'global'), None)
    assert glob is not None
    glob._offline = False                     # 假装在线（不联网）
    try:
        note = desk._alert_delay_note('GLOBAL.SPX')
        assert '延迟数据' in note
        assert 'PT30M' in note and 'Yahoo' in note
    finally:
        glob._offline = True
    # 期货符号（没有可用源）→ 不瞎标
    assert desk._alert_delay_note('SHFE.rb2610') == ''


# ---------------------------------------------------------------- P1-9 周期
def test_capabilities_expose_cycles():
    gcap = gm.GlobalFeed(offline=True).capabilities()
    assert 900 in gcap['cycles'] and 60 in gcap['cycles']
    mcap = mt5_feed.Mt5Feed(offline=True).capabilities()
    assert mcap['cycles'] == [60, 300, 900, 1800, 3600, 14400, 86400,
                              604800, 2592000]
    icap = ib_feed.IbFeed(offline=True).capabilities()
    assert 900 in icap['cycles'] and 1 in icap['cycles']


def test_ib_cycle_never_silently_downgrades():
    """请求 15 分钟 → 必须真的取 15 分钟（以前会拿到日线 ✗）"""
    assert ib_feed.base_cycle(900) == 900
    assert ib_feed.base_cycle(15) == 60          # 15 秒 → 取 1 分钟再重采样
    assert ib_feed.base_cycle(777) == 0          # 不支持 → 明说
    assert '1 min' not in ib_feed.BAR_SIZES[900]
    assert ib_feed.BAR_SIZES[900][0] == '15 mins'


def test_base_feed_declares_cycles():
    feed = feeds.BaseFeed(None, 'demo')
    assert feed.supported_cycles() == []
    assert feed.capabilities()['cycles'] == []


# ---------------------------------------------------------------- P2-10 节假日
def test_snapshot_splits_builtin_and_custom(tmp_path, monkeypatch):
    monkeypatch.setattr(market_calendar, '_override_path',
                        lambda: str(tmp_path / 'override.json'))
    snap = market_calendar.snapshot()
    assert set(snap) >= {'holidays', 'builtin', 'custom', 'override'}
    # 内置有 US 节假日；没导入覆盖时 custom 是空的 ✓
    assert len(snap['builtin']['US']) > 0
    assert snap['custom']['US'] == []
    assert snap['holidays']['US'] == snap['builtin']['US']
    # 导入一条新的 → 出现在 custom 里，并且 added 能看出来 ✓
    market_calendar.import_holiday_days('US', ['2026-12-31'])
    snap2 = market_calendar.snapshot()
    assert '2026-12-31' in snap2['custom']['US']
    assert '2026-12-31' in snap2['override']['added']['US']
    assert '2026-12-31' in snap2['holidays']['US']


# ---------------------------------------------------------------- P2-11 代理提示
def test_proxy_hint_and_net_summary(monkeypatch):
    monkeypatch.delenv('MINIBT_DESK_GLOBAL_PROXY', raising=False)
    monkeypatch.delenv('HTTPS_PROXY', raising=False)
    monkeypatch.delenv('https_proxy', raising=False)
    monkeypatch.delenv('HTTP_PROXY', raising=False)
    monkeypatch.delenv('http_proxy', raising=False)
    monkeypatch.delenv('MINIBT_DESK_CRYPTO_PROXY', raising=False)
    assert 'MINIBT_DESK_GLOBAL_PROXY' in gm.proxy_hint()
    monkeypatch.setenv('MINIBT_DESK_GLOBAL_PROXY', 'http://127.0.0.1:7890')
    assert '127.0.0.1:7890' in gm.proxy_hint()
    net = selfcheck.net_summary(None)
    assert net['proxy'] == 'http://127.0.0.1:7890'
    assert set(net['sources']) >= {'dukascopy', 'global', 'fx', 'mt5', 'ib'}
    assert net['sources']['global']['available'] is False
