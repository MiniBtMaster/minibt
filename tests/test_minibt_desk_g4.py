# coding: utf-8
"""G4：交易时段 / 时区可配置 + 货币展示配置 + 适配器模板校验。"""
from __future__ import annotations

import datetime as dt
import json

import pytest

from minibt.desk import adapter_template as at
from minibt.desk import currency as cur
from minibt.desk import market_sessions as ms
from minibt.desk import user_prefs


def test_market_timezone_defaults_and_override():
    assert ms.market_timezone('us_stock') == 'America/New_York'
    assert ms.market_timezone('HK.00700') == 'Asia/Hong_Kong'
    assert ms.market_timezone('DCE.v2701') == 'Asia/Shanghai'
    try:
        ms.register_session_override('US.AAPL', {
            'timezone': 'Asia/Tokyo',
            'intervals': ['09:00-10:00'],
            'weekdays': [0],
        })
        assert ms.market_timezone('US.AAPL') == 'Asia/Tokyo'
        # 2026-12-21 周一 09:30 Tokyo = 00:30 UTC → open
        monday_open = dt.datetime(2026, 12, 21, 0, 30,
                                  tzinfo=dt.timezone.utc).timestamp()
        state = ms.session_state('US.AAPL', monday_open)
        assert state['open'] is True and state['market'] == 'us_stock'
        # 周一 10:30 Tokyo → closed（override 只有 09:00-10:00）
        after = dt.datetime(2026, 12, 21, 1, 30,
                            tzinfo=dt.timezone.utc).timestamp()
        assert ms.session_state('US.AAPL', after)['open'] is False
        # 周二同一时间 → 不在 weekdays [0] → closed
        tuesday = dt.datetime(2026, 12, 22, 0, 30,
                              tzinfo=dt.timezone.utc).timestamp()
        assert ms.session_state('US.AAPL', tuesday)['open'] is False
    finally:
        ms.clear_session_overrides()


def test_load_session_overrides_from_file_and_unknown(tmp_path):
    path = tmp_path / 'sessions.json'
    path.write_text(json.dumps({
        'overrides': {
            'TESTX.ABC': {
                'timezone': 'UTC',
                'intervals': [['10:00', '11:00']],
                'weekdays': [0, 1, 2, 3, 4],
                'market': 'global_futures',
            },
            'SHFE.au': {'unknown': True},
        },
    }), encoding='utf-8')
    try:
        loaded = ms.load_session_overrides(str(path))
        assert 'TESTX.ABC' in loaded
        # 原 COMEX 仍是保守 unknown；自定义 TESTX 覆盖后按时段判定 open
        comex = ms.session_state('COMEX.GC', dt.datetime(
            2026, 12, 23, 3, 0, tzinfo=dt.timezone.utc).timestamp())
        assert comex['open'] is None
        open_ts = dt.datetime(2026, 12, 23, 10, 30,
                              tzinfo=dt.timezone.utc).timestamp()
        state = ms.session_state('TESTX.ABC', open_ts)
        assert state['known'] is True and state['open'] is True
        assert state['market'] == 'global_futures'
        # 覆盖为 unknown → 即使原本可识别也保守不判休市
        unknown = ms.session_state('SHFE.au', open_ts)
        assert unknown['known'] is False and unknown['open'] is None
        assert ms.session_overrides()['TESTX.ABC']['intervals'] == [
            (600, 660)]
    finally:
        ms.clear_session_overrides()


def test_session_override_validation():
    with pytest.raises(ValueError):
        ms.register_session_override('', {'timezone': 'UTC'})
    with pytest.raises(ValueError):
        ms.register_session_override('BAD', {'timezone': 'Not/AZone'})
    with pytest.raises(ValueError):
        ms.register_session_override('BAD', {'intervals': ['oops']})
    with pytest.raises(ValueError):
        ms.register_session_override('BAD', {'weekdays': [7]})
    # 不合法加载项会被忽略而不是炸掉
    assert ms.load_session_overrides('/nonexistent/never.json') == {}


def test_currency_selection_and_formatting():
    assert cur.currency_for_symbol('DCE.v2701') == 'CNY'
    assert cur.currency_for_symbol('SSE.600000') == 'CNY'
    assert cur.currency_for_symbol('HK.00700') == 'HKD'
    assert cur.currency_for_symbol('US.AAPL') == 'USD'
    assert cur.currency_for_symbol('BINANCE.BTCUSDT') == 'USDT'
    assert cur.currency_for_symbol('COMEX.GC') == 'USD'
    assert cur.format_money(1234.5, 'USD') == '$1,234.50'
    assert cur.format_money(-1234.5, 'USD') == '-$1,234.50'
    assert cur.format_money(1234.5, 'JPY') == '¥1,235'
    assert cur.format_money(0, 'CNY') == '¥0.00'
    assert cur.format_money('bad', 'CNY') == '--'
    assert cur.format_symbol_price('HK.00700', 388.2) == 'HK$388.20'
    cfg = cur.normalize_currency_config({
        'symbols': {'CNY': 'RMB '},
        'decimals': {'USD': 4},
        'symbol_position': 'suffix',
        'thousands': False,
    })
    assert cur.format_money(1234.5, 'USD', cfg) == '1234.5000 $'
    assert cur.format_money(1234.5, 'CNY', cfg) == '1234.50 RMB'
    assert cur.format_money(12, 'ZZZ', cfg) == '12.00 ZZZ'
    assert cfg['decimals']['USD'] == 4


def test_currency_conversion_and_settings_config(tmp_path, monkeypatch):
    cfg = cur.normalize_currency_config({
        'base': 'CNY',
        'rates': {'CNY': 1, 'USD': 0.14},
    })
    assert cur.convert_amount(720, 'CNY', 'USD', cfg) == pytest.approx(100.8)
    assert cur.convert_amount(100, 'USD', 'CNY', cfg) == pytest.approx(
        100 / 0.14)
    assert cur.convert_amount(1, 'USD', 'USD', cfg) == 1
    assert cur.convert_amount(1, 'CNY', 'EUR', cfg) is None
    assert cur.convert_amount('bad', 'CNY', 'USD', cfg) is None
    assert cur.normalize_currency_config({
        'rates': {'USD': -1}})['rates'] == {}
    # settings 白名单持久化 + 从 settings 读取
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    assert 'currency_display' in user_prefs.SETTING_KEYS
    state = {'base': 'USD', 'symbols': {'USD': 'US$'}, 'decimals': {'USD': 2}}
    user_prefs.set_setting('currency_display', state)
    stored = user_prefs.settings()['currency_display']
    assert stored == state
    from_settings = cur.config_from_settings(user_prefs.settings())
    assert from_settings['base'] == 'USD'
    assert from_settings['symbols']['USD'] == 'US$'
    assert cur.format_money(10, 'USD', from_settings) == 'US$10.00'


def test_adapter_template_validation_and_session_registration():
    spec = at.adapter_spec_template()
    result = at.validate_adapter_spec(spec)
    assert result['ok'] is True
    assert result['normalized']['id'] == 'example_feed'
    assert result['normalized']['capabilities'] == [
        'quote', 'kline', 'history']
    bad = at.validate_adapter_spec({
        'id': 'Bad Name!', 'kind': 'unknown', 'markets': [],
        'timezone': 'Not/AZone', 'currency': '',
        'capabilities': ['teleport', 'quote'],
        'session_overrides': {'X': {'weekdays': [9]}},
    })
    assert bad['ok'] is False
    assert len(bad['errors']) >= 5
    custom = at.adapter_spec_template()
    custom.update({
        'id': 'my_feed',
        'markets': ['global_futures'],
        'session_overrides': {'MYX.TEST': {
            'timezone': 'UTC', 'intervals': ['10:00-11:00']}},
    })
    try:
        registered = at.register_adapter_sessions(custom)
        assert registered['ok'] is True
        assert ms.session_overrides()['MYX.TEST']['intervals'] == [(600, 660)]
        ts = dt.datetime(2026, 12, 23, 10, 30,
                         tzinfo=dt.timezone.utc).timestamp()
        state = ms.session_state('MYX.TEST', ts)
        assert state['known'] is True and state['open'] is True
    finally:
        ms.clear_session_overrides()
    assert at.format_money(12.3, 'USD') == '$12.30'
