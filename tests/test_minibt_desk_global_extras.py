# -*- coding: utf-8 -*-
"""全球化的三件小事（P-G）：币种汇率 / 日历扩 JP·UK·EU / 前端「延迟」徽标 ✓
"""
from __future__ import annotations

import datetime as dt
import json
import pathlib

import pytest

from minibt.desk import currency as cur
from minibt.desk import data_policy as dp
from minibt.desk import market_calendar as mc
from minibt.desk import market_sessions as ms

ROOT = pathlib.Path(__file__).resolve().parents[1]
JSLIB = ROOT / 'jslib' / 'src' / 'desk'


# =============================================================== 1) 币种 / 汇率
def test_more_currencies_are_supported():
    for code in ('SGD', 'KRW', 'INR', 'TWD', 'BRL', 'MXN', 'AUD', 'NZD',
                 'CAD', 'CHF', 'SEK', 'NOK', 'ZAR', 'MYR', 'IDR'):
        assert code in cur.DEFAULT_CURRENCIES, code
    assert cur.DEFAULT_CURRENCIES['KRW']['decimals'] == 0      # 韩元无小数 ✓
    assert cur.DEFAULT_CURRENCIES['INR']['symbol'] == '₹'


def test_global_symbols_map_to_their_currency():
    cases = {'GLOBAL.SPX': 'USD', 'GLOBAL.DAX': 'EUR', 'GLOBAL.FTSE': 'GBP',
             'GLOBAL.N225': 'JPY', 'GLOBAL.HSI': 'HKD', 'GLOBAL.SSEC': 'CNY',
             'GLOBAL.KS11': 'KRW', 'GLOBAL.TWII': 'TWD',
             'GLOBAL.NSEI': 'INR', 'GLOBAL.BVSP': 'BRL',
             'GLOBAL.GSPTSE': 'CAD', 'GLOBAL.AXJO': 'AUD',
             'GLOBAL.STI': 'SGD', 'GLOBAL.SSMI': 'CHF'}
    for symbol, want in cases.items():
        assert cur.currency_for_symbol(symbol) == want, symbol
    # 原有行为不变
    assert cur.currency_for_symbol('SHFE.rb2610') == 'CNY'
    assert cur.currency_for_symbol('HK.00700') == 'HKD'
    assert cur.currency_for_symbol('US.AAPL') == 'USD'


def test_rates_for_base_math():
    usd = {'USD': 1.0, 'CNY': 7.0, 'JPY': 140.0, 'EUR': 0.9}
    table = cur.rates_for_base('CNY', usd)
    assert abs(table['CNY'] - 1.0) < 1e-9
    assert abs(table['USD'] - 1 / 7.0) < 1e-9
    assert abs(table['JPY'] - 20.0) < 1e-9
    # 未知基准 → 空表（不炸 ✓）
    assert cur.rates_for_base('XYZ', usd) == {}


def test_fx_rates_cache_and_auto_rates(tmp_path, monkeypatch):
    cache = tmp_path / 'fx_rates.json'
    monkeypatch.setattr(cur, 'FX_CACHE_FILE', str(cache))
    cur._FX_MEMO.update({'at': 0.0, 'rates': {}})
    assert cur.fx_rates() == {}                 # 没缓存 / 没联网 → 空 ✓
    # 造一份磁盘缓存（模拟上次刷新过）
    import time as _time
    cache.write_text(json.dumps({'at': _time.time(),
                                 'rates': {'USD': 1.0, 'CNY': 7.0,
                                           'JPY': 140.0}}), encoding='utf-8')
    cur._FX_MEMO.update({'at': 0.0, 'rates': {}})
    got = cur.fx_rates()
    assert got['CNY'] == 7.0                    # 读盘命中 ✓（不联网）
    # `config_from_settings` 的 auto_rates 会自动把汇率填上
    cfg = cur.config_from_settings({})
    assert cfg['rates'].get('USD') == pytest.approx(1 / 7.0)
    # 显式关掉 auto_rates → 不填
    cfg2 = cur.config_from_settings({'currency_display': {'auto_rates': False}})
    assert cfg2['rates'] == {}


def test_format_symbol_price_uses_symbol_currency():
    text = cur.format_symbol_price('GLOBAL.DAX', 26305.6)
    assert '€' in text and '26,305.60' in text
    jpy = cur.format_symbol_price('GLOBAL.N225', 60266.77)
    assert '¥' in jpy and '.' not in jpy.split('¥')[-1]     # 日元 0 位小数 ✓


# =============================================================== 2) 日历 JP/UK/EU
def test_market_calendar_has_jp_uk_de_fr():
    for key in ('JP', 'UK', 'DE', 'FR'):
        assert key in mc._MARKETS, key
        assert len(mc.holiday_dates(key)) >= 8, key
    assert mc.is_holiday('JP', dt.date(2026, 1, 1)) is True
    assert mc.is_holiday('JP', dt.date(2026, 9, 22)) is True     # 国民の休日
    assert mc.is_holiday('UK', dt.date(2026, 4, 3)) is True      # Good Friday
    assert mc.is_holiday('DE', dt.date(2026, 5, 1)) is True
    assert mc.is_holiday('FR', dt.date(2026, 12, 25)) is True
    assert mc.is_holiday('JP', dt.date(2026, 3, 18)) is False    # 普通工作日
    assert mc.is_half_day('UK', dt.date(2026, 12, 24)) is True   # 半日市 ✓


def test_data_policy_market_profiles_de_fr():
    assert dp.normalize_market('germany') == 'de'
    assert dp.normalize_market('france') == 'fr'
    assert dp.normalize_market('xetra') == 'de'
    assert dp.normalize_market('tse') == 'jp'
    assert dp.market_config('de')['timezone'] == 'Europe/Berlin'
    assert dp.market_config('fr')['timezone'] == 'Europe/Paris'


def test_market_sessions_jp_uk_eu():
    assert ms.market_of('GLOBAL.DAX') == 'eu_stock'
    assert ms.market_of('GLOBAL.FTSE') == 'uk_stock'
    assert ms.market_of('GLOBAL.N225') == 'jp_stock'
    assert ms.market_of('GLOBAL.SPX') == 'us_stock'
    assert ms.market_of('GLOBAL.HSI') == 'hk_stock'
    assert ms.market_of('GLOBAL.SSEC') == 'cn_stock'
    assert ms.market_of('GLOBAL.BTC') == 'crypto'
    # 商品 / 美债收益率**不硬猜**（保守 unknown ✓）
    assert ms.market_of('GLOBAL.CL') == 'unknown'
    assert ms.market_of('GLOBAL.US10Y') == 'unknown'
    # 本地前缀也能认
    assert ms.market_of('TSE.7203') == 'jp_stock'
    assert ms.market_of('LSE.VOD') == 'uk_stock'
    assert ms.market_of('XETRA.SAP') == 'eu_stock'
    assert ms.market_timezone('GLOBAL.DAX') == 'Europe/Berlin'
    assert ms.market_timezone('GLOBAL.N225') == 'Asia/Tokyo'
    assert ms.market_timezone('GLOBAL.FTSE') == 'Europe/London'


def test_session_state_jp_open_and_lunch():
    jst = dt.timezone(dt.timedelta(hours=9))
    open_at = dt.datetime(2026, 12, 22, 10, 0, tzinfo=jst)     # 周二 10:00
    state = ms.session_state('GLOBAL.N225', now=open_at)
    assert state['open'] is True and state['market'] == 'jp_stock'
    lunch = dt.datetime(2026, 12, 22, 12, 0, tzinfo=jst)       # 午休
    state2 = ms.session_state('GLOBAL.N225', now=lunch)
    assert state2['open'] is False
    cet = dt.timezone(dt.timedelta(hours=1))
    eu = ms.session_state('GLOBAL.DAX', now=dt.datetime(2026, 12, 22, 10, 0,
                                                        tzinfo=cet))
    assert eu['open'] is True and eu['market'] == 'eu_stock'
    uk = ms.session_state('GLOBAL.FTSE', now=dt.datetime(2026, 12, 22, 9, 0,
                                                         tzinfo=dt.timezone.utc))
    assert uk['open'] is True and uk['market'] == 'uk_stock'


# =============================================================== 3) 延迟徽标
def test_frontend_delay_badge_wiring():
    grid = (ROOT / 'jslib' / 'src' / 'panels' / 'data-grid.ts').read_text(
        encoding='utf-8')
    assert 'badge?: (row: RowData) => string;' in grid
    assert "span.className = 'pylc-dg-badge';" in grid
    quote = (JSLIB / 'quote-page.ts').read_text(encoding='utf-8')
    assert 'export function quoteDelayBadge(' in quote
    assert 'badge: quoteDelayBadge' in quote
    home = (JSLIB / 'home-page.ts').read_text(encoding='utf-8')
    assert 'desk-home-delay-tag' in home
    assert '_delayTitle(' in home
    css = (JSLIB / 'desk.css').read_text(encoding='utf-8')
    assert '.pylc-dg-badge' in css and '.desk-home-delay-tag' in css


def test_quote_delay_badge_only_for_delayed_rows():
    """延迟徽标只对带 `delay` 的行显示（实时行没有）✓"""
    quote = (JSLIB / 'quote-page.ts').read_text(encoding='utf-8')
    block = quote.split('export function quoteDelayBadge(', 1)[1].split(
        'export function quoteDelayTitle(', 1)[0]
    assert 'delay' in block and "'延迟'" in block
