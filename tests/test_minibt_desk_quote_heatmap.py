# -*- coding: utf-8 -*-
"""行情报价热力图：分组 / 权重 / 命令行为测试（不联网）✓"""
from __future__ import annotations

import pytest

from minibt.desk import quote_heatmap
from minibt.desk.app import Desk


@pytest.fixture(autouse=True)
def _isolate_em_market_cooldown(monkeypatch):
    monkeypatch.setattr(quote_heatmap, '_EM_BLOCKED_UNTIL_BY_MARKET', {})


def test_build_groups_by_exchange_for_futures():
    rows = [
        {'symbol': 'CFFEX.IF2606', 'name': '沪深300', 'last': 3800,
         'chg_pct': 1.2, 'volume': 1000},
        {'symbol': 'CFFEX.T2606', 'name': '十债', 'last': 108,
         'chg_pct': -0.1, 'volume': 200},
        {'symbol': 'SHFE.rb2610', 'name': '螺纹钢', 'last': 3600,
         'chg_pct': 0.5, 'volume': 5000},
    ]
    groups = quote_heatmap.build_groups(
        rows, market='futures', ins_type='CONT_MAIN',
        group_mode='exchange', metric='volume')
    assert [group['name'] for group in groups] == ['上期所', '中金所']
    assert groups[0]['items'][0]['symbol'] == 'SHFE.rb2610'
    assert groups[1]['items'][0]['symbol'] == 'CFFEX.IF2606'


def test_build_groups_stocks_use_industry_or_exchange_fallback():
    rows = [
        {'symbol': 'SSE.600519', 'name': '贵州茅台', 'last': 1500,
         'chg_pct': 1.0, 'amount': 1e9, 'industry': '酿酒行业'},
        {'symbol': 'SSE.601398', 'name': '工商银行', 'last': 5,
         'chg_pct': -0.5, 'amount': 5e8, 'industry': '银行'},
        {'symbol': 'SZSE.000001', 'name': '平安银行', 'last': 11,
         'chg_pct': 0.2, 'amount': 2e8, 'industry': ''},
    ]
    groups = quote_heatmap.build_groups(
        rows, market='stocks', ins_type='STOCK',
        group_mode='auto', metric='amount')
    names = [group['name'] for group in groups]
    assert '酿酒行业' in names and '银行' in names and '深交所' in names


def test_build_groups_limits_items_and_groups():
    rows = [
        {'symbol': f'SSE.{600000 + i}', 'name': f'S{i}', 'last': 10,
         'chg_pct': 0.1, 'amount': i + 1}
        for i in range(40)
    ]
    groups = quote_heatmap.build_groups(
        rows, market='stocks', ins_type='STOCK',
        group_mode='none', metric='amount')
    assert len(groups) == 1
    assert len(groups[0]['items']) == quote_heatmap.MAX_ITEMS_PER_GROUP
    assert groups[0]['count'] == 40
    assert groups[0]['items'][0]['symbol'].endswith(str(600039))


def test_abnormal_rows_are_filtered():
    assert quote_heatmap._is_abnormal(
        {'name': '贵州茅台', 'last': 1500, 'volume': 1, 'amount': 1}, 'CN') is False
    assert quote_heatmap._is_abnormal(
        {'name': 'ST某某', 'last': 5, 'volume': 1, 'amount': 1}, 'CN') is True
    assert quote_heatmap._is_abnormal(
        {'name': '某退市', 'last': 1, 'volume': 1, 'amount': 1}, 'CN') is True
    assert quote_heatmap._is_abnormal(
        {'name': '停牌股', 'last': 10, 'volume': 0, 'amount': 0}, 'CN') is True
    assert quote_heatmap._is_abnormal(
        {'name': '无价', 'last': None, 'volume': 1, 'amount': 1}, 'CN') is True


def test_stock_cache_backoff_on_failure(monkeypatch):
    calls = []

    def fake_fetch(market, prefer='auto'):
        calls.append(market)
        return [], 'boom'

    monkeypatch.setattr(quote_heatmap, 'fetch_stock_rows', fake_fetch)
    desk = Desk.__new__(Desk)
    rows, source, info = quote_heatmap.stock_rows_cached(desk, 'CN', ttl=10)
    assert rows == [] and source == 'boom'
    assert info['backoff'] == quote_heatmap._BACKOFF_BASE
    rows, source, info = quote_heatmap.stock_rows_cached(desk, 'CN', ttl=10)
    # 退避期间不再发请求（只调用了一次）
    assert len(calls) == 1
    assert info['stale'] is True and info['backoff'] > 0


def test_build_groups_merges_tail_into_other():
    rows = [
        {'symbol': f'EX{i:02d}.S{i}', 'name': f'S{i}', 'last': 10,
         'chg_pct': 1.0, 'amount': 100 - i}
        for i in range(30)
    ]
    groups = quote_heatmap.build_groups(
        rows, market='futures', group_mode='exchange', metric='amount')
    assert len(groups) == quote_heatmap.MAX_GROUPS
    assert groups[-1]['name'] == '其他'
    assert groups[-1]['value'] > 0


def test_build_groups_drill_into_industry_and_cap():
    rows = [
        {'symbol': 'SSE.600519', 'name': '贵州茅台', 'last': 1500,
         'chg_pct': 1.0, 'amount': 1e9, 'industry': '酿酒行业',
         'cap': 2e12, 'concepts': ['白酒概念']},
        {'symbol': 'SZSE.000001', 'name': '平安银行', 'last': 11,
         'chg_pct': 0.2, 'amount': 2e8, 'industry': '银行',
         'cap': 2e11, 'concepts': ['银行概念']},
        {'symbol': 'SSE.601398', 'name': '工商银行', 'last': 5,
         'chg_pct': -0.5, 'amount': 5e8, 'industry': '银行',
         'cap': 1.5e12, 'concepts': ['银行概念', '中特估']},
    ]
    root = quote_heatmap.build_groups(
        rows, market='stocks', ins_type='STOCK',
        group_mode='auto', metric='amount')
    assert {group['name'] for group in root} == {'酿酒行业', '银行'}
    by_concept = quote_heatmap.build_groups(
        rows, market='stocks', ins_type='STOCK',
        group_mode='auto', metric='amount', drill=['银行'])
    assert {group['name'] for group in by_concept} == {'银行概念', '中特估'}
    drilled = quote_heatmap.build_groups(
        rows, market='stocks', ins_type='STOCK',
        group_mode='auto', metric='amount', drill=['银行', '银行概念'])
    assert {group['name'] for group in drilled} == {'超大盘', '大盘'}


def test_build_groups_variety_and_drill():
    rows = [
        {'symbol': 'SHFE.rb2610', 'name': '螺纹钢', 'last': 3600,
         'chg_pct': 0.5, 'volume': 5000},
        {'symbol': 'SHFE.rb2605', 'name': '螺纹钢', 'last': 3550,
         'chg_pct': 0.2, 'volume': 3000},
        {'symbol': 'CFFEX.IF2606', 'name': '沪深300', 'last': 3800,
         'chg_pct': 1.2, 'volume': 1000},
    ]
    by_variety = quote_heatmap.build_groups(
        rows, market='futures', ins_type='CONT_MAIN',
        group_mode='variety', metric='volume')
    assert {group['name'] for group in by_variety} == {'RB', 'IF'}
    drilled = quote_heatmap.build_groups(
        rows, market='futures', ins_type='CONT_MAIN',
        group_mode='auto', metric='volume', drill=['上期所'])
    assert [group['name'] for group in drilled] == ['RB']


def test_market_is_open_weekend_and_trading_hours():
    from datetime import datetime, timezone
    # 2026-01-03 周六 02:00 UTC = 上海 10:00 → 休市
    assert quote_heatmap.market_is_open(
        'CN', datetime(2026, 1, 3, 2, 0, tzinfo=timezone.utc)) is False
    # 2026-01-05 周一 02:00 UTC = 上海 10:00 → 开市
    assert quote_heatmap.market_is_open(
        'CN', datetime(2026, 1, 5, 2, 0, tzinfo=timezone.utc)) is True
    # 周一 18:00 上海 → 收盘
    assert quote_heatmap.market_is_open(
        'CN', datetime(2026, 1, 5, 10, 0, tzinfo=timezone.utc)) is False
    # A 股午休：周一 12:00 上海 → 休市；13:30 → 开市
    assert quote_heatmap.market_is_open(
        'CN', datetime(2026, 1, 5, 4, 0, tzinfo=timezone.utc)) is False
    assert quote_heatmap.market_is_open(
        'CN', datetime(2026, 1, 5, 5, 30, tzinfo=timezone.utc)) is True
    # 国庆节假日
    assert quote_heatmap.market_is_open(
        'CN', datetime(2025, 10, 1, 2, 0, tzinfo=timezone.utc)) is False


def test_stock_meta_persist_and_apply(tmp_path, monkeypatch):
    path = tmp_path / 'meta.json'
    monkeypatch.setenv('MINIBT_HEATMAP_META', str(path))
    quote_heatmap._META_CACHE.clear()
    quote_heatmap._save_stock_meta('CN', [{
        'symbol': 'SSE.600519', 'industry': '酿酒行业',
        'region': '贵州板块', 'concepts': ['白酒概念'],
        'cap': 2e12, 'float_cap': 1.9e12,
    }])
    assert path.exists()
    quote_heatmap._META_CACHE.clear()
    meta = quote_heatmap._load_stock_meta('CN')
    assert meta['SSE.600519']['industry'] == '酿酒行业'
    fallback = [{'symbol': 'SSE.600519', 'industry': '', 'concepts': [],
                 'cap': None}]
    quote_heatmap._apply_stock_meta(fallback, 'CN')
    assert fallback[0]['industry'] == '酿酒行业'
    assert fallback[0]['concepts'] == ['白酒概念']


def test_tencent_extra_quote_parser():
    line = ('v_sh600519="1~贵州茅台~600519~1521.05~1535.84~1529.57~'
            '12133~5566~6564~1521.02~3~1521.01~1~1521.00~35~1520.99~1~'
            '1520.98~2~1521.60~10~1521.67~1~1521.69~2~1521.78~1~1522.02~'
            '1~~20261224131831~-14.79~-0.96~1538.00~1519.00~'
            '1521.05/12133/1855123695~12133~185512~0.10~23.14~~1538.00~'
            '1519.00~1.24~19014.37~19014.37~7.95~1689.42~1382.26~0.68~27~'
            '1529.04~22.12~23.10~~~-0.11~185512.3695~0.0000~0~   A~GP-A~'
            '14.92~2.33~3.53~30.29~26.74~1539.75~1125.41~1.41~5.38~24.10~'
            '1250081601~1250081601~47.37~8.20~1250081601~~~12.90~-0.14~~CNY~'
            '0~___D__F__N~1520.88~8~";')
    row = quote_heatmap._parse_tencent_quote_line(line, 'SSE.600519')
    assert row is not None
    assert row['name'] == '贵州茅台'
    assert row['last'] == 1521.05
    assert row['chg_pct'] == -0.96
    assert row['amount'] == 1855120000.0
    assert quote_heatmap._tencent_code('SSE.600519') == 'sh600519'
    assert quote_heatmap._tencent_code('HK.00700') == 'hk00700'
    assert quote_heatmap._tencent_code('US.AAPL') == 'usAAPL'


def test_heatmap_filter_rows_by_exchange():
    desk = Desk.__new__(Desk)
    desk.filter = {'market': 'futures', 'type': 'CONT_MAIN',
                   'exchange': 'SHFE', 'text': ''}
    desk._heatmap_config = {'scope': 'all'}
    rows = [
        {'symbol': 'SHFE.rb2610', 'name': '螺纹钢', 'last': 3600},
        {'symbol': 'CFFEX.IF2606', 'name': '沪深300', 'last': 3800},
    ]
    out = desk._heatmap_filter_rows(rows)
    assert [row['symbol'] for row in out] == ['SHFE.rb2610']


def test_concept_and_region_grouping():
    rows = [
        {'symbol': 'SSE.600519', 'name': '贵州茅台', 'last': 1500,
         'chg_pct': 1.0, 'amount': 1e9, 'industry': '酿酒行业',
         'region': '贵州板块', 'concepts': ['白酒概念', '消费概念']},
        {'symbol': 'SSE.601398', 'name': '工商银行', 'last': 5,
         'chg_pct': -0.5, 'amount': 5e8, 'industry': '银行',
         'region': '北京板块', 'concepts': ['银行概念', '中特估']},
    ]
    by_concept = quote_heatmap.build_groups(
        rows, market='stocks', ins_type='STOCK',
        group_mode='concept', metric='amount')
    names = {group['name'] for group in by_concept}
    assert names == {'白酒概念', '消费概念', '银行概念', '中特估'}
    by_region = quote_heatmap.build_groups(
        rows, market='stocks', ins_type='STOCK',
        group_mode='region', metric='amount')
    assert {group['name'] for group in by_region} == {'贵州板块', '北京板块'}


def test_build_groups_attaches_position_overlay():
    rows = [
        {'symbol': 'SSE.600519', 'name': '贵州茅台', 'last': 1500,
         'chg_pct': 1.0, 'amount': 1e9},
    ]
    groups = quote_heatmap.build_groups(
        rows, market='stocks', ins_type='STOCK',
        group_mode='none', metric='amount',
        positions={'SSE.600519': {'qty': 100, 'cost': 1400, 'side': '多'}})
    item = groups[0]['items'][0]
    assert item['pos']['qty'] == 100
    assert item['pos']['cost'] == 1400
    assert item['pos']['pnl_pct'] == 7.14


def test_heatmap_positions_parse():
    desk = Desk.__new__(Desk)
    desk._positions_for = lambda symbol='': [{
        'instrument_id': 'rb2610', 'exchange_id': 'SHFE',
        'pos_long': 2, 'position_price_long': 3500,
        'float_profit_long': 100,
    }]
    positions = desk._heatmap_positions()
    assert 'SHFE.rb2610' in positions
    entry = positions['SHFE.rb2610']
    assert entry['qty'] == 2
    assert entry['cost'] == 3500


def test_heatmap_alert_notifications_dedupe():
    desk = Desk.__new__(Desk)
    desk.pushed = []
    logs = []
    desk.push = lambda patch: desk.pushed.append(patch)
    desk.push_log = lambda *args, **kwargs: logs.append(args)
    desk._heatmap_config = {'market': 'stocks', 'type': 'STOCK'}
    rows = [{'symbol': 'SSE.600000', 'name': '浦发银行',
             'chg_pct': 10.0, 'flags': ['limit_up']}]
    desk._heatmap_notify_rows(rows, 'stocks', 'STOCK')
    assert len(desk.pushed) == 2
    assert '涨停' in str(desk.pushed[0].get('text'))
    alert_patch = desk.pushed[1]
    assert alert_patch['type'] == 'heatmap_alerts'
    assert alert_patch['items'][0]['symbol'] == 'SSE.600000'
    desk._heatmap_notify_rows(rows, 'stocks', 'STOCK')
    assert len(desk.pushed) == 2
    assert logs
    # 关闭自动提醒（阈值 = 0）
    rows2 = [{'symbol': 'SSE.600001', 'name': '邯郸钢铁',
              'chg_pct': 10.0, 'flags': ['limit_up']}]
    desk._heatmap_notify_rows(rows2, 'stocks', 'STOCK', move_pct=0)
    assert len(desk.pushed) == 2


def test_heatmap_state_setting_key():
    from minibt.desk import user_prefs
    assert 'quote_heatmap_state' in user_prefs.SETTING_KEYS
    assert 'quote_heatmap_views' in user_prefs.SETTING_KEYS
    assert 'quote_heatmap_snapshot_policy' in user_prefs.SETTING_KEYS
    assert 'quote_heatmap_snapshot_templates' in user_prefs.SETTING_KEYS
    assert 'quote_heatmap_import_strategy' in user_prefs.SETTING_KEYS
    assert 'quote_heatmap_import_prefs' in user_prefs.SETTING_KEYS
    assert 'quote_heatmap_template_undo' in user_prefs.SETTING_KEYS
    assert 'quote_heatmap_probe_notify' in user_prefs.SETTING_KEYS
    assert 'quote_heatmap_probe_notify_mode' in user_prefs.SETTING_KEYS
    assert 'quote_heatmap_probe_notify_foreground_only' \
        in user_prefs.SETTING_KEYS
    assert 'quote_heatmap_template_undo_limit' in user_prefs.SETTING_KEYS
    assert 'quote_heatmap_conflict_presets' in user_prefs.SETTING_KEYS
    assert 'quote_heatmap_notify_dnd' in user_prefs.SETTING_KEYS


def test_cn_symbol_and_tencent_parser():
    assert quote_heatmap._cn_symbol('sh600519') == 'SSE.600519'
    assert quote_heatmap._cn_symbol('sz000001') == 'SZSE.000001'
    assert quote_heatmap._cn_symbol('bj920000') == 'BSE.920000'
    assert quote_heatmap._cn_symbol('300308') == 'SZSE.300308'

    class _Frame:
        empty = False

        def to_dict(self, orient='records'):
            assert orient == 'records'
            return [{
                'code': 'sh600519', 'name': '贵州茅台', 'zxj': '1535.84',
                'zdf': '0.38', 'volume': '30461.00',
                'turnover': '466753', 'zsz': '19199.25',
                'ltsz': '19199.25',
            }]

    rows = quote_heatmap._parse_tencent_cn(_Frame())
    assert len(rows) == 1
    row = rows[0]
    assert row['symbol'] == 'SSE.600519'
    assert row['last'] == 1535.84
    assert row['amount'] == 4667530000.0
    assert row['cap'] == 1919925000000.0


def test_akshare_fallback_uses_non_eastmoney_source(monkeypatch):
    calls = {'em': 0, 'fallback': 0}

    def fake_em(market):
        calls['em'] += 1
        raise RuntimeError('push2 blocked')

    def fake_fallback(market, prefer='auto'):
        calls['fallback'] += 1
        return ([{'symbol': 'SSE.600000', 'name': '浦发银行',
                  'last': 10.0, 'chg_pct': 1.0, 'volume': 100,
                  'amount': 1000.0}], 'tencent-CN')

    monkeypatch.setattr(quote_heatmap, '_fetch_em_rows', fake_em)
    monkeypatch.setattr(quote_heatmap, '_fetch_akshare_rows', fake_fallback)
    monkeypatch.setattr(quote_heatmap, '_EM_BLOCKED_UNTIL', 0.0)
    rows, source = quote_heatmap.fetch_stock_rows('CN')
    assert rows and source == 'tencent-CN'
    assert calls == {'em': 1, 'fallback': 1}
    # 东财冷却期间不再撞东财
    rows, source = quote_heatmap.fetch_stock_rows('CN')
    assert rows and source == 'tencent-CN'
    assert calls == {'em': 1, 'fallback': 2}


def test_scope_extra_fills_missing_symbols(monkeypatch):
    desk = Desk.__new__(Desk)
    desk._heatmap_config = {'scope': 'favorites'}
    desk._quote_cache = {}
    desk._last_rows = {}
    monkeypatch.setattr(desk, '_heatmap_scope_symbols',
                        lambda scope: {'SSE.600519', 'SSE.600000'})
    extra_calls = {}

    def fake_extra(symbols):
        extra_calls['symbols'] = list(symbols)
        return [{'symbol': 'SSE.600000', 'name': '浦发银行',
                 'last': 10.0, 'chg_pct': 1.0, 'volume': 100,
                 'amount': 1000.0}]

    monkeypatch.setattr(quote_heatmap, 'fetch_extra_rows', fake_extra)
    rows = [{'symbol': 'SSE.600519', 'name': '贵州茅台',
             'last': 1500.0, 'chg_pct': 1.0, 'volume': 10,
             'amount': 1e6}]
    out = desk._heatmap_with_scope_extra(rows)
    assert {row['symbol'] for row in out} == {'SSE.600519', 'SSE.600000'}
    assert extra_calls['symbols'] == ['SSE.600000']


def test_source_health_reports_cooldown(monkeypatch):
    import time as _time
    monkeypatch.setattr(quote_heatmap, '_EM_BLOCKED_UNTIL',
                        _time.monotonic() + 30)
    health = quote_heatmap.source_health()
    assert health['eastmoney']['status'] == 'cooldown'
    assert health['eastmoney']['cooldown'] > 0


def test_heatmap_alert_enters_alert_center():
    desk = Desk.__new__(Desk)
    desk.alerts = []
    desk.alert_log = []
    desk._alert_seq = 0
    desk._save_alerts = lambda: None
    desk._push_alerts = lambda symbol='': None
    desk.push = lambda patch: None
    desk.push_log = lambda *args, **kwargs: None
    desk._heatmap_config = {'market': 'stocks', 'type': 'STOCK'}
    desk._heatmap_record_alert('SSE.600000', '浦发银行', '涨停', 10.0)
    assert len(desk.alerts) == 1
    item = desk.alerts[0]
    assert item['kind'] == 'heatmap'
    assert item['symbol'] == 'SSE.600000'
    assert item['tag'] == '涨停'
    # 同一天重复不重复写入
    desk._heatmap_record_alert('SSE.600000', '浦发银行', '涨停', 10.0)
    assert len(desk.alerts) == 1


def test_intraday_delta_uses_snapshot(monkeypatch):
    import time as _time
    monkeypatch.setattr(quote_heatmap, '_SNAPSHOTS', {})
    monkeypatch.setattr(quote_heatmap, '_SNAPSHOTS_LOADED', True)
    now = _time.time()
    quote_heatmap._SNAPSHOTS['CN'] = [
        (now - 6 * 60, {
            'SSE.600000': {'last': 10.0, 'amount': 1000.0},
        }),
    ]
    rows = [{'symbol': 'SSE.600000', 'name': '浦发银行',
             'last': 11.0, 'chg_pct': 1.0, 'amount': 2500.0,
             'flags': ['limit_up']}]
    out = quote_heatmap.apply_intraday_delta('CN', rows, 5)
    assert abs(out[0]['chg_pct'] - 10.0) < 0.01
    assert out[0]['interval_amount'] == 1500.0
    assert 'flags' not in out[0]
    assert out[0]['delta_minutes'] == 5


def test_snapshot_persist_roundtrip(tmp_path, monkeypatch):
    import time as _time
    path = tmp_path / 'snap.json'
    monkeypatch.setenv('MINIBT_HEATMAP_SNAPSHOTS', str(path))
    monkeypatch.setattr(quote_heatmap, '_SNAPSHOTS', {
        'CN': [(_time.time(), {'SSE.600000': {
            'last': 10.0, 'amount': 1000.0}})],
    })
    monkeypatch.setattr(quote_heatmap, '_SNAPSHOTS_LOADED', True)
    monkeypatch.setattr(quote_heatmap, '_SNAP_SAVE_AT', 0.0)
    quote_heatmap._save_snapshots(force=True)
    assert path.exists()
    monkeypatch.setattr(quote_heatmap, '_SNAPSHOTS', {})
    monkeypatch.setattr(quote_heatmap, '_SNAPSHOTS_LOADED', False)
    quote_heatmap._load_snapshots()
    assert 'SSE.600000' in quote_heatmap._SNAPSHOTS['CN'][0][1]


def test_trade_calendar_file_overrides_holidays(tmp_path, monkeypatch):
    path = tmp_path / 'cal.json'
    path.write_text('{"CN": ["2026-01-05", "2026-01-07"]}',
                    encoding='utf-8')
    monkeypatch.setenv('MINIBT_TRADE_CALENDAR', str(path))
    monkeypatch.setattr(quote_heatmap, '_CAL_CACHE', {
        'mtime': -1.0, 'dates': None, 'first': '', 'last': '',
    })
    from datetime import datetime, timezone
    # 2026-01-05 周一 10:00 上海 → 在交易日历里 → 开市
    assert quote_heatmap.market_is_open(
        'CN', datetime(2026, 1, 5, 2, 0, tzinfo=timezone.utc)) is True
    # 2026-01-06 周二 10:00 上海 → 不在交易日历里 → 休市
    assert quote_heatmap.market_is_open(
        'CN', datetime(2026, 1, 6, 2, 0, tzinfo=timezone.utc)) is False


def test_manual_source_pref_skips_eastmoney(monkeypatch):
    calls = {'em': 0, 'fb': []}

    def fake_em(market):
        calls['em'] += 1
        return [{'symbol': 'SSE.600000', 'name': '浦发银行',
                 'last': 10.0, 'chg_pct': 1.0, 'volume': 100,
                 'amount': 1000.0}]

    def fake_fb(market, prefer='auto'):
        calls['fb'].append(prefer)
        return ([{'symbol': 'SSE.600000', 'name': '浦发银行',
                  'last': 10.0, 'chg_pct': 1.0, 'volume': 100,
                  'amount': 1000.0}], 'tencent-CN')

    monkeypatch.setattr(quote_heatmap, '_fetch_em_rows', fake_em)
    monkeypatch.setattr(quote_heatmap, '_fetch_akshare_rows', fake_fb)
    rows, source = quote_heatmap.fetch_stock_rows('CN', prefer='tencent')
    assert rows and source == 'tencent-CN'
    assert calls['em'] == 0
    assert calls['fb'] == ['tencent']


def test_quote_heatmap_command_pushes_groups_from_cached_rows():
    desk = Desk.__new__(Desk)
    desk.filter = {'market': 'futures', 'type': 'CONT_MAIN',
                   'exchange': 'CFFEX'}
    desk._last_rows = {
        'CFFEX.IF2606': {'symbol': 'CFFEX.IF2606', 'name': '沪深300',
                         'last': 3800.0, 'chg_pct': 1.2, 'volume': 1000},
        'SHFE.rb2610': {'symbol': 'SHFE.rb2610', 'name': '螺纹钢',
                        'last': 3600.0, 'chg_pct': 0.5, 'volume': 5000},
    }
    desk._quote_cache = {}
    desk.pushed = []
    desk.push = lambda patch: desk.pushed.append(patch)
    desk._on_quote_heatmap({'enabled': True, 'metric': 'volume',
                            'group': 'exchange'})
    patch = desk.pushed[-1]
    assert patch['type'] == 'heatmap'
    assert len(patch['groups']) == 1
    assert patch['groups'][0]['name'] == '中金所'
    assert patch['groups'][0]['items'][0]['symbol'] == 'CFFEX.IF2606'
    assert patch['meta']['metric'] == 'volume'


def _fresh_health():
    return {
        name: {'status': 'idle', 'last_ok': '', 'last_error': '',
               'latency_ms': None, 'msg': '',
               'ok_count': 0, 'fail_count': 0, 'avg_latency_ms': None}
        for name in ('eastmoney', 'tencent', 'sina')
    }


def test_recommended_source_uses_health_and_backup(monkeypatch):
    import time as _time
    monkeypatch.setattr(quote_heatmap, '_SOURCE_HEALTH', _fresh_health())
    monkeypatch.setattr(quote_heatmap, '_EM_BLOCKED_UNTIL', 0.0)
    assert quote_heatmap.recommended_source('CN') == 'eastmoney'
    monkeypatch.setattr(quote_heatmap, '_EM_BLOCKED_UNTIL',
                        _time.monotonic() + 60)
    assert quote_heatmap.recommended_source('CN') == 'tencent'
    assert quote_heatmap.recommended_source('HK') == 'sina'
    assert quote_heatmap.recommended_source('US') == 'eastmoney'
    # 东财恢复且腾讯失败 → 仍优先东财
    health = _fresh_health()
    health['tencent'].update({'status': 'error', 'fail_count': 3})
    monkeypatch.setattr(quote_heatmap, '_SOURCE_HEALTH', health)
    monkeypatch.setattr(quote_heatmap, '_EM_BLOCKED_UNTIL', 0.0)
    assert quote_heatmap.recommended_source('CN') == 'eastmoney'


def test_source_health_tracks_counts_and_reset(monkeypatch):
    import time as _time
    monkeypatch.setattr(quote_heatmap, '_SOURCE_HEALTH', _fresh_health())
    quote_heatmap._mark_source('eastmoney', True, _time.monotonic() - 0.05)
    entry = quote_heatmap.source_health()['eastmoney']
    assert entry['ok_count'] == 1
    assert entry['fail_count'] == 0
    assert entry['avg_latency_ms'] is not None
    quote_heatmap._mark_source('eastmoney', False, _time.monotonic(), 'boom')
    entry = quote_heatmap.source_health()['eastmoney']
    assert entry['fail_count'] == 1 and entry['status'] == 'error'
    quote_heatmap.reset_source_cooldown()
    entry = quote_heatmap.source_health()['eastmoney']
    assert entry['status'] == 'idle' and entry['fail_count'] == 0
    assert entry['last_error'] == '' and entry['msg'] == ''


def test_interval_delta_alerts_and_dedupe():
    desk = Desk.__new__(Desk)
    desk.alerts = []
    desk.alert_log = []
    desk._alert_seq = 0
    desk._heatmap_alert_seen = {}
    desk._heatmap_alert_day = ''
    desk._save_alerts = lambda: None
    desk._push_alerts = lambda symbol='': None
    desk.pushed = []
    desk.push = lambda patch: desk.pushed.append(patch)
    desk.push_log = lambda *args, **kwargs: None
    rows = [{'symbol': 'SSE.600000', 'name': '浦发银行',
             'chg_pct': 2.5, 'interval_amount_ratio': 3.5}]
    desk._heatmap_notify_rows(
        [], 'stocks', 'STOCK', move_pct=0, delta_rows=rows,
        delta_minutes=5, delta_alert_pct=2.0, delta_amount_ratio=3.0)
    patch = desk.pushed[-1]
    assert patch['type'] == 'heatmap_alerts'
    tags = {item['tag'] for item in patch['items']}
    assert tags == {'5分异动', '区间放量'}
    assert len(desk.alerts) == 2
    # 同一天同一标的同一标签不重复提醒
    desk._heatmap_notify_rows(
        [], 'stocks', 'STOCK', move_pct=0, delta_rows=rows,
        delta_minutes=5, delta_alert_pct=2.0, delta_amount_ratio=3.0)
    assert len(desk.alerts) == 2


def test_apply_intraday_delta_amount_ratio(monkeypatch):
    import time as _time
    monkeypatch.setattr(quote_heatmap, '_SNAPSHOTS', {})
    monkeypatch.setattr(quote_heatmap, '_SNAPSHOTS_LOADED', True)
    now = _time.time()
    quote_heatmap._SNAPSHOTS['CN'] = [
        (now - 11 * 60, {'SSE.600000': {'last': 10.0, 'amount': 1000.0}}),
        (now - 6 * 60, {'SSE.600000': {'last': 10.0, 'amount': 2000.0}}),
    ]
    rows = [{'symbol': 'SSE.600000', 'name': '浦发银行',
             'last': 11.0, 'chg_pct': 1.0, 'amount': 3500.0}]
    out = quote_heatmap.apply_intraday_delta('CN', rows, 5)
    assert abs(out[0]['chg_pct'] - 10.0) < 0.01
    assert out[0]['interval_amount'] == 1500.0
    assert abs(out[0]['interval_amount_ratio'] - 1.5) < 0.01


def test_snapshot_per_market_files_and_compression(tmp_path, monkeypatch):
    import json as _json
    import time as _time
    monkeypatch.delenv('MINIBT_HEATMAP_SNAPSHOTS', raising=False)
    monkeypatch.setattr(quote_heatmap, '_snapshot_dir', lambda: str(tmp_path))
    monkeypatch.setattr(quote_heatmap, '_SNAPSHOTS', {
        'CN': [(_time.time(), {'SSE.600000': {
            'last': 10.0, 'amount': 1000.0}})],
        'HK': [(_time.time(), {'HK.00700': {
            'last': 300.0, 'amount': 5000.0}})],
    })
    monkeypatch.setattr(quote_heatmap, '_SNAPSHOTS_LOADED', True)
    monkeypatch.setattr(quote_heatmap, '_SNAP_SAVE_AT', {})
    quote_heatmap._save_snapshots(force=True, market='CN')
    cn_path = tmp_path / 'heatmap_snapshots.CN.json'
    hk_path = tmp_path / 'heatmap_snapshots.HK.json'
    assert cn_path.exists() and not hk_path.exists()
    assert set(_json.loads(cn_path.read_text(encoding='utf-8'))) == {'CN'}
    quote_heatmap._save_snapshots(force=True, market='HK')
    assert hk_path.exists()
    assert set(_json.loads(hk_path.read_text(encoding='utf-8'))) == {'HK'}
    monkeypatch.setattr(quote_heatmap, '_SNAPSHOTS', {})
    monkeypatch.setattr(quote_heatmap, '_SNAPSHOTS_LOADED', False)
    quote_heatmap._load_snapshots()
    assert 'SSE.600000' in quote_heatmap._SNAPSHOTS['CN'][0][1]
    assert 'HK.00700' in quote_heatmap._SNAPSHOTS['HK'][0][1]
    # 旧快照压缩：10 分钟前对齐到 1 分钟、超过 40 分钟丢弃
    now = 1_700_000_000.0
    history = [(now - 50 * 60, {'S': {'last': 1}})]
    history += [(now - 35 * 60 + i * 20 + 7, {'S': {'last': i}})
                for i in range(60)]
    history += [(now - 5 * 60 + i * 20 + 7, {'S': {'last': i}})
                for i in range(30)]
    out = quote_heatmap._compress_history(history, now)
    assert all(ts >= now - 40 * 60 for ts, _snap in out)
    old = [ts for ts, _snap in out if ts < now - 10 * 60]
    assert old and all(ts % 60 == 0 for ts in old)
    assert len(out) <= quote_heatmap._SNAP_MAX


def test_market_quiet_reason_windows():
    from datetime import datetime as _dt, timezone as _tz
    # 2026-01-05 周一：上海 09:32 / 14:57 / 12:00
    assert quote_heatmap.market_quiet_reason(
        'CN', 5, _dt(2026, 1, 5, 1, 32, tzinfo=_tz.utc)) == '开盘 5 分钟内'
    assert quote_heatmap.market_quiet_reason(
        'CN', 5, _dt(2026, 1, 5, 6, 57, tzinfo=_tz.utc)) == '收盘前 5 分钟'
    assert quote_heatmap.market_quiet_reason(
        'CN', 5, _dt(2026, 1, 5, 4, 0, tzinfo=_tz.utc)) == ''
    assert quote_heatmap.market_quiet_reason(
        'CN', 0, _dt(2026, 1, 5, 1, 32, tzinfo=_tz.utc)) == ''
    # 周六不静默（休市由 session=closed 处理）
    assert quote_heatmap.market_quiet_reason(
        'CN', 5, _dt(2026, 1, 3, 1, 32, tzinfo=_tz.utc)) == ''


def test_interval_alerts_skip_when_quiet(monkeypatch):
    desk = Desk.__new__(Desk)
    desk.alerts = []
    desk.alert_log = []
    desk._alert_seq = 0
    desk._heatmap_alert_seen = {}
    desk._heatmap_alert_day = ''
    desk._save_alerts = lambda: None
    desk._push_alerts = lambda symbol='': None
    desk.pushed = []
    desk.push = lambda patch: desk.pushed.append(patch)
    desk.push_log = lambda *args, **kwargs: None
    rows = [{'symbol': 'SSE.600000', 'name': '浦发银行',
             'chg_pct': 2.5, 'interval_amount_ratio': 3.5}]
    monkeypatch.setattr(quote_heatmap, 'market_quiet_reason',
                        lambda market, minutes, now=None: '开盘 5 分钟内')
    desk._heatmap_notify_rows(
        [], 'stocks', 'STOCK', move_pct=0, delta_rows=rows,
        delta_minutes=5, delta_alert_pct=2.0, delta_amount_ratio=3.0,
        source_market='CN', quiet_minutes=5)
    assert desk.pushed == [] and not desk.alerts
    monkeypatch.setattr(quote_heatmap, 'market_quiet_reason',
                        lambda market, minutes, now=None: '')
    desk._heatmap_notify_rows(
        [], 'stocks', 'STOCK', move_pct=0, delta_rows=rows,
        delta_minutes=5, delta_alert_pct=2.0, delta_amount_ratio=3.0,
        source_market='CN', quiet_minutes=5)
    assert len(desk.alerts) == 2


def test_source_history_and_hysteresis(monkeypatch):
    import time as _time
    health = _fresh_health()
    for name in health:
        health[name]['history'] = []
    health['tencent']['history'] = (
        [{'at': 1.0, 'ok': True, 'ms': 90}] * 9
        + [{'at': 2.0, 'ok': False, 'ms': 80}])
    health['sina']['history'] = [{'at': 1.0, 'ok': True, 'ms': 95}] * 10
    monkeypatch.setattr(quote_heatmap, '_SOURCE_HEALTH', health)
    monkeypatch.setattr(quote_heatmap, '_EM_BLOCKED_UNTIL',
                        _time.monotonic() + 60)
    # 腾讯 9/10 成功 vs 新浪 10/10：单次失败不足以切源（滞后阈值）
    assert quote_heatmap.recommended_source('CN') == 'tencent'
    health['tencent']['history'] = (
        [{'at': 1.0, 'ok': True, 'ms': 90}] * 7
        + [{'at': 2.0, 'ok': False, 'ms': 80}] * 3)
    assert quote_heatmap.recommended_source('CN') == 'sina'


def test_snapshot_stats_prune_and_clear(tmp_path, monkeypatch):
    import time as _time
    monkeypatch.delenv('MINIBT_HEATMAP_SNAPSHOTS', raising=False)
    monkeypatch.setattr(quote_heatmap, '_snapshot_dir', lambda: str(tmp_path))
    now = _time.time()
    monkeypatch.setattr(quote_heatmap, '_SNAPSHOTS', {
        'CN': [
            (now - 20 * 60, {'SSE.600000': {'last': 9.0}}),
            (now, {'SSE.600000': {'last': 10.0}}),
        ],
        'HK': [(now - 20 * 60, {'HK.00700': {'last': 300.0}})],
    })
    monkeypatch.setattr(quote_heatmap, '_SNAPSHOTS_LOADED', True)
    monkeypatch.setattr(quote_heatmap, '_SNAP_SAVE_AT', {})
    quote_heatmap._save_snapshots(force=True)
    stats = quote_heatmap.snapshot_stats()
    assert stats['total_bytes'] > 0
    assert stats['entries']['CN'] == 2
    assert {item['market'] for item in stats['files']} == {'CN', 'HK'}
    result = quote_heatmap.prune_snapshots(keep_minutes=10)
    assert result['removed'] == 2
    assert 'HK' not in quote_heatmap._SNAPSHOTS
    assert len(quote_heatmap._SNAPSHOTS['CN']) == 1
    assert not (tmp_path / 'heatmap_snapshots.HK.json').exists()
    cleared = quote_heatmap.clear_snapshots()
    assert cleared['total_bytes'] == 0
    assert not quote_heatmap._SNAPSHOTS
    assert not (tmp_path / 'heatmap_snapshots.CN.json').exists()


def test_drop_alerts_by_ids():
    desk = Desk.__new__(Desk)
    desk.alerts = [{'id': 1}, {'id': 2}, {'id': 3}]
    desk.alert_log = []
    desk._prune_alert_series_cache = lambda: None
    desk._save_alerts = lambda: None
    desk._push_alerts = lambda symbol='': None
    logs = []
    desk.push_log = lambda *args, **kwargs: logs.append(args)
    desk._on_drop_alert({'ids': [1, 3]})
    assert [item['id'] for item in desk.alerts] == [2]
    assert logs


def test_edit_alert_updates_price_and_cross():
    desk = Desk.__new__(Desk)
    desk.alerts = [{
        'id': 1, 'symbol': 'SSE.600000', 'kind': 'price',
        'price': 10.0, 'cross': '上穿', 'action': 'none', 'qty': 1,
        'message': '旧消息', 'fired': True, 'paused': False,
        'expired': False, 'created_at': 1.0,
    }]
    desk._alert_seq = 1
    desk._alert_account_label = lambda *args, **kwargs: ''
    desk._prune_alert_series_cache = lambda: None
    desk._save_alerts = lambda: None
    desk._push_alerts = lambda symbol='': None
    desk.push = lambda patch: None
    desk.push_log = lambda *args, **kwargs: None
    desk._on_add_alert({
        'id': 1, 'symbol': 'SSE.600000', 'price': 11.5,
        'cross': '下穿', 'action': 'none', 'qty': 1,
        'message': '新消息',
    })
    alert = desk.alerts[0]
    assert alert['price'] == 11.5
    assert alert['cross'] == '下穿'
    assert alert['message'] == '新消息'
    assert alert['fired'] is False


def test_em_cooldown_is_per_market_and_auto_switch(monkeypatch):
    import time as _time
    monkeypatch.setattr(quote_heatmap, '_EM_BLOCKED_UNTIL', 0.0)
    monkeypatch.setattr(quote_heatmap, '_EM_BLOCKED_UNTIL_BY_MARKET', {})
    monkeypatch.setattr(quote_heatmap, '_SOURCE_HEALTH', _fresh_health())
    em_calls = []

    def fake_em(market):
        em_calls.append(market)
        if market == 'CN':
            raise RuntimeError('push2 limited')
        return [{'symbol': 'HK.00700', 'name': '腾讯控股',
                 'last': 300.0, 'chg_pct': 1.0, 'volume': 100,
                 'amount': 1000.0}]

    monkeypatch.setattr(quote_heatmap, '_fetch_em_rows', fake_em)
    rows, source = quote_heatmap.fetch_stock_rows('CN', prefer='eastmoney')
    assert not rows and source
    rows, source = quote_heatmap.fetch_stock_rows('HK', prefer='eastmoney')
    assert rows and source == 'eastmoney-HK'
    assert em_calls == ['CN', 'HK']
    health = quote_heatmap.source_health()
    assert health['eastmoney']['cooldown_by_market']['CN'] > 0
    assert health['eastmoney']['cooldown_by_market']['HK'] == 0
    # 自动切换推荐源：腾讯近期失败、新浪正常 → 优先新浪，且不再先撞东财
    health = _fresh_health()
    for name in health:
        health[name]['history'] = []
    health['tencent']['history'] = [
        {'at': 1.0, 'ok': False, 'ms': 80}] * 3
    health['sina']['history'] = [{'at': 1.0, 'ok': True, 'ms': 90}] * 5
    monkeypatch.setattr(quote_heatmap, '_SOURCE_HEALTH', health)
    monkeypatch.setattr(quote_heatmap, '_EM_BLOCKED_UNTIL_BY_MARKET', {
        'CN': _time.monotonic() + 60,
    })
    calls = {'em': 0, 'fb': []}

    def fake_em2(market):
        calls['em'] += 1
        return [{'symbol': 'SSE.600000', 'name': '浦发银行',
                 'last': 10.0, 'chg_pct': 1.0, 'volume': 100,
                 'amount': 1000.0}]

    def fake_fb(market, prefer='auto'):
        calls['fb'].append(prefer)
        if prefer == 'sina':
            return ([{'symbol': 'SSE.600000', 'name': '浦发银行',
                      'last': 10.0, 'chg_pct': 1.0, 'volume': 100,
                      'amount': 1000.0}], 'sina-CN')
        raise RuntimeError('tencent down')

    monkeypatch.setattr(quote_heatmap, '_fetch_em_rows', fake_em2)
    monkeypatch.setattr(quote_heatmap, '_fetch_akshare_rows', fake_fb)
    rows, source = quote_heatmap.fetch_stock_rows(
        'CN', prefer='auto', auto_switch=True)
    assert rows and source == 'sina-CN'
    assert calls['em'] == 0
    assert calls['fb'] and calls['fb'][0] == 'sina'


def test_per_market_delta_alerts_choose_current_market(monkeypatch):
    desk = Desk.__new__(Desk)
    desk._heatmap_config = {
        'market': 'stocks', 'type': 'STOCK', 'exchange': 'HK',
        'metric': 'amount', 'group': 'auto', 'scope': 'all',
        'delta_minutes': 5, 'alert_move': 0, 'alert_quiet': 0,
        'delta_alerts': {
            'CN': {'pct': 2.0, 'ratio': 3.0},
            'HK': {'pct': 5.0, 'ratio': 8.0},
            'US': {'pct': 1.0, 'ratio': 2.0},
        },
    }
    desk._quote_cache = {}
    desk._last_rows = {
        'HK.00700': {'symbol': 'HK.00700', 'name': '腾讯控股',
                     'last': 300.0, 'chg_pct': 2.0, 'amount': 1e6},
    }
    desk.pushed = []
    desk.push = lambda patch: desk.pushed.append(patch)
    captured = {}

    def fake_notify(rows, market, ins_type, **kwargs):
        captured.update(kwargs)

    monkeypatch.setattr(desk, '_heatmap_notify_rows', fake_notify)
    desk._push_heatmap_patch(list(desk._last_rows.values()),
                             session='open', source='tencent-HK')
    assert captured['delta_alert_pct'] == 5.0
    assert captured['delta_amount_ratio'] == 8.0
    patch = desk.pushed[-1]
    assert patch['type'] == 'heatmap'
    assert patch['meta']['delta_alert_pct'] == 5.0
    assert patch['meta']['delta_alerts']['HK']['ratio'] == 8.0


def test_snapshot_limit_prunes_oldest_market(tmp_path, monkeypatch):
    import time as _time
    monkeypatch.delenv('MINIBT_HEATMAP_SNAPSHOTS', raising=False)
    monkeypatch.setattr(quote_heatmap, '_SNAPSHOT_LAST_CLEANUP', {})
    monkeypatch.setattr(quote_heatmap, '_snapshot_dir', lambda: str(tmp_path))
    now = _time.time()
    monkeypatch.setattr(quote_heatmap, '_SNAPSHOTS', {
        'CN': [(now, {'SSE.600000': {'last': 10.0, 'amount': 1000.0}})],
        'HK': [(now - 30, {'HK.00700': {'last': 300.0, 'amount': 5000.0}})],
    })
    monkeypatch.setattr(quote_heatmap, '_SNAPSHOTS_LOADED', True)
    monkeypatch.setattr(quote_heatmap, '_SNAP_SAVE_AT', {})
    monkeypatch.setattr(quote_heatmap, 'snapshot_limit_bytes',
                        lambda: 10 ** 9)
    quote_heatmap._save_snapshots(force=True)
    stats = quote_heatmap.snapshot_stats()
    total = stats['total_bytes']
    assert total > 0
    monkeypatch.setattr(quote_heatmap, 'snapshot_limit_bytes',
                        lambda: total - 1)
    result = quote_heatmap.enforce_snapshot_limit(keep_market='CN')
    assert 'HK' in result['removed_markets']
    assert 'HK' not in quote_heatmap._SNAPSHOTS
    assert not (tmp_path / 'heatmap_snapshots.HK.json').exists()
    assert (tmp_path / 'heatmap_snapshots.CN.json').exists()
    assert result['total_bytes'] <= total - 1
    stats2 = quote_heatmap.snapshot_stats()
    assert 'HK' in stats2['last_cleanup']['markets']


def test_delta_rule_thresholds_override_market(monkeypatch):
    from minibt.desk import user_prefs
    desk = Desk.__new__(Desk)
    desk._heatmap_config = {
        'market': 'stocks', 'type': 'STOCK', 'exchange': 'SSE',
        'metric': 'amount', 'group': 'auto', 'scope': 'all',
        'delta_minutes': 5, 'alert_move': 0, 'alert_quiet': 0,
        'delta_alerts': {
            'CN': {'pct': 2.0, 'ratio': 3.0},
            'HK': {'pct': 0.0, 'ratio': 0.0},
            'US': {'pct': 0.0, 'ratio': 0.0},
        },
        'delta_rules': [
            {'scope': 'industry', 'key': '银行', 'pct': 1.0, 'ratio': 1.0},
            {'scope': 'group', 'key': 'g1', 'pct': 0.0, 'ratio': 0.0},
            {'scope': 'group', 'key': 'favorites', 'pct': 4.0, 'ratio': 4.0},
        ],
    }
    desk._quote_cache = {}
    desk._last_rows = {}
    desk.pushed = []
    desk.push = lambda patch: desk.pushed.append(patch)
    monkeypatch.setattr(user_prefs, 'watch', lambda: {
        'favorites': ['SSE.600000'],
        'groups': [{'id': 'g1', 'label': '银行股',
                    'symbols': ['SSE.600001']}],
    })
    captured = {}

    def fake_notify(rows, market, ins_type, **kwargs):
        captured.update(kwargs)

    monkeypatch.setattr(desk, '_heatmap_notify_rows', fake_notify)
    rows = [
        {'symbol': 'SSE.600000', 'name': '浦发银行', 'last': 10.0,
         'chg_pct': 2.5, 'amount': 2e6, 'industry': '银行'},
        {'symbol': 'SSE.600001', 'name': '工商银行', 'last': 5.0,
         'chg_pct': 2.5, 'amount': 2e6, 'industry': '银行'},
        {'symbol': 'SSE.600002', 'name': '某银行', 'last': 8.0,
         'chg_pct': 2.5, 'amount': 2e6, 'industry': '银行'},
    ]
    desk._push_heatmap_patch(rows, session='open', source='eastmoney-CN')
    thresholds = captured['rule_thresholds']
    assert thresholds['SSE.600000'] == (4.0, 4.0)
    assert thresholds['SSE.600001'] == (0.0, 0.0)
    assert thresholds['SSE.600002'] == (1.0, 1.0)
    patch = desk.pushed[-1]
    assert patch['meta']['delta_rules'][0]['key'] == '银行'


def test_interval_rule_thresholds_override():
    desk = Desk.__new__(Desk)
    desk.alerts = []
    desk.alert_log = []
    desk._alert_seq = 0
    desk._heatmap_alert_seen = {}
    desk._heatmap_alert_day = ''
    desk._save_alerts = lambda: None
    desk._push_alerts = lambda symbol='': None
    desk.pushed = []
    desk.push = lambda patch: desk.pushed.append(patch)
    desk.push_log = lambda *args, **kwargs: None
    rows = [
        {'symbol': 'SSE.600000', 'name': '浦发银行',
         'chg_pct': 2.5, 'interval_amount_ratio': 3.5},
        {'symbol': 'SSE.600002', 'name': '某银行',
         'chg_pct': 2.5, 'interval_amount_ratio': 3.5},
    ]
    desk._heatmap_notify_rows(
        [], 'stocks', 'STOCK', move_pct=0, delta_rows=rows,
        delta_minutes=5, delta_alert_pct=2.0, delta_amount_ratio=3.0,
        rule_thresholds={'SSE.600000': (0.0, 0.0),
                         'SSE.600002': (1.0, 1.0)})
    assert {item['symbol'] for item in desk.alerts} == {'SSE.600002'}


def test_bucket_rule_matches_current_group(monkeypatch):
    desk = Desk.__new__(Desk)
    desk._heatmap_config = {
        'market': 'stocks', 'type': 'STOCK', 'exchange': 'SSE',
        'metric': 'amount', 'group': 'industry', 'scope': 'all',
        'delta_minutes': 5, 'alert_move': 0, 'alert_quiet': 0,
        'delta_alerts': {
            'CN': {'pct': 2.0, 'ratio': 3.0},
            'HK': {'pct': 0.0, 'ratio': 0.0},
            'US': {'pct': 0.0, 'ratio': 0.0},
        },
        'delta_rules': [
            {'scope': 'bucket', 'key': '银行', 'pct': 5.0, 'ratio': 6.0},
        ],
    }
    desk._quote_cache = {}
    desk._last_rows = {}
    desk.pushed = []
    desk.push = lambda patch: desk.pushed.append(patch)
    captured = {}

    def fake_notify(rows, market, ins_type, **kwargs):
        captured.update(kwargs)

    monkeypatch.setattr(desk, '_heatmap_notify_rows', fake_notify)
    rows = [
        {'symbol': 'SSE.600000', 'name': '浦发银行', 'last': 10.0,
         'chg_pct': 2.5, 'amount': 2e6, 'industry': '银行'},
        {'symbol': 'SSE.600003', 'name': '医药股', 'last': 12.0,
         'chg_pct': 2.5, 'amount': 2e6, 'industry': '医药'},
    ]
    desk._push_heatmap_patch(rows, session='open', source='eastmoney-CN')
    thresholds = captured['rule_thresholds']
    assert thresholds['SSE.600000'] == (5.0, 6.0)
    assert thresholds['SSE.600003'] == (2.0, 3.0)


def test_em_probe_after_cooldown(monkeypatch):
    import time as _time
    monkeypatch.setattr(quote_heatmap, '_SOURCE_HEALTH', _fresh_health())
    monkeypatch.setattr(quote_heatmap, '_EM_BLOCKED_UNTIL', 0.0)
    monkeypatch.setattr(quote_heatmap, '_EM_BLOCKED_UNTIL_BY_MARKET',
                        {'CN': _time.monotonic() - 1})
    monkeypatch.setattr(quote_heatmap, '_EM_PROBE_MARK', {})
    calls = []

    def fake_em(market, pz=1):
        calls.append((market, pz))
        return [{'symbol': 'SSE.600000', 'name': '浦发银行',
                 'last': 10.0, 'chg_pct': 1.0, 'volume': 100,
                 'amount': 1000.0}]

    monkeypatch.setattr(quote_heatmap, '_fetch_em_rows', fake_em)
    assert quote_heatmap.probe_eastmoney('CN') is True
    assert calls == [('CN', 1)]
    assert quote_heatmap._em_cooldown_remaining('CN') == 0.0
    assert 'CN' not in quote_heatmap._EM_BLOCKED_UNTIL_BY_MARKET
    assert quote_heatmap.probe_eastmoney('CN') is False


def test_stock_cache_probe_recovers_eastmoney(monkeypatch):
    import time as _time
    monkeypatch.setattr(quote_heatmap, '_SOURCE_HEALTH', _fresh_health())
    monkeypatch.setattr(quote_heatmap, '_EM_BLOCKED_UNTIL', 0.0)
    monkeypatch.setattr(quote_heatmap, '_EM_BLOCKED_UNTIL_BY_MARKET',
                        {'CN': _time.monotonic() - 1})
    monkeypatch.setattr(quote_heatmap, '_EM_PROBE_MARK', {})
    desk = Desk.__new__(Desk)
    now = _time.monotonic()
    backup = [{'symbol': 'SSE.600000', 'name': '浦发银行',
               'last': 10.0, 'chg_pct': 1.0, 'volume': 100,
               'amount': 1000.0}]
    desk._heatmap_stock_cache = {'CN': {
        'at': now, 'rows': backup, 'source': 'tencent-CN',
        'fails': 0, 'retry_at': 0.0,
    }}
    monkeypatch.setattr(quote_heatmap, '_save_stock_meta',
                        lambda *args, **kwargs: None)
    monkeypatch.setattr(quote_heatmap, '_apply_stock_meta',
                        lambda *args, **kwargs: None)
    monkeypatch.setattr(quote_heatmap, '_record_snapshot',
                        lambda *args, **kwargs: None)
    calls = []

    def fake_em(market, pz=1000):
        calls.append((market, pz))
        return list(backup)

    monkeypatch.setattr(quote_heatmap, '_fetch_em_rows', fake_em)
    rows, source, info = quote_heatmap.stock_rows_cached(desk, 'CN', ttl=10.0)
    assert rows and source == 'eastmoney-CN'
    assert calls[0] == ('CN', 1)
    assert calls[1][0] == 'CN' and calls[1][1] != 1


def test_delta_rule_meta_and_priority_map(monkeypatch):
    from minibt.desk import user_prefs
    desk = Desk.__new__(Desk)
    desk._heatmap_config = {
        'market': 'stocks', 'type': 'STOCK', 'exchange': 'SSE',
        'metric': 'amount', 'group': 'industry', 'scope': 'all',
        'delta_minutes': 5, 'alert_move': 0, 'alert_quiet': 0,
        'delta_alerts': {
            'CN': {'pct': 2.0, 'ratio': 3.0},
            'HK': {'pct': 0.0, 'ratio': 0.0},
            'US': {'pct': 0.0, 'ratio': 0.0},
        },
        'delta_rules': [
            {'scope': 'industry', 'key': '银行', 'pct': 1.0, 'ratio': 1.0},
            {'scope': 'bucket', 'key': '银行', 'pct': 5.0, 'ratio': 6.0},
            {'scope': 'group', 'key': 'favorites', 'pct': 4.0, 'ratio': 4.0},
        ],
    }
    desk._quote_cache = {}
    desk._last_rows = {}
    desk.pushed = []
    desk.push = lambda patch: desk.pushed.append(patch)
    monkeypatch.setattr(user_prefs, 'watch', lambda: {
        'favorites': ['SSE.600000'],
        'groups': [],
    })
    captured = {}

    def fake_notify(rows, market, ins_type, **kwargs):
        captured.update(kwargs)

    monkeypatch.setattr(desk, '_heatmap_notify_rows', fake_notify)
    rows = [
        {'symbol': 'SSE.600000', 'name': '浦发银行', 'last': 10.0,
         'chg_pct': 2.5, 'amount': 2e6, 'industry': '银行'},
        {'symbol': 'SSE.600001', 'name': '工商银行', 'last': 5.0,
         'chg_pct': 2.5, 'amount': 2e6, 'industry': '银行'},
        {'symbol': 'SSE.600003', 'name': '医药股', 'last': 12.0,
         'chg_pct': 2.5, 'amount': 2e6, 'industry': '医药'},
    ]
    desk._push_heatmap_patch(rows, session='open', source='eastmoney-CN')
    thresholds = captured['rule_thresholds']
    assert thresholds['SSE.600000'] == (4.0, 4.0)   # 自选分组最高
    assert thresholds['SSE.600001'] == (5.0, 6.0)   # 当前分组覆盖行业
    assert thresholds['SSE.600003'] == (2.0, 3.0)   # 市场默认
    meta = desk.pushed[-1]['meta']
    assert meta['delta_rule_meta']['counts']['group'] == 1
    assert meta['delta_rule_meta']['counts']['bucket'] == 1
    assert meta['delta_rule_meta']['counts']['market'] == 1
    assert meta['delta_rule_map']['SSE.600000']['source'] == 'group'
    assert meta['delta_rule_map']['SSE.600001']['source'] == 'bucket'
    bucket_rule = next(
        rule for rule in meta['delta_rule_meta']['rules']
        if rule['scope'] == 'bucket')
    assert bucket_rule['count'] == 1


def test_em_probe_failure_backoff_5_10_20(monkeypatch):
    import time as _time
    monkeypatch.setattr(quote_heatmap, '_SOURCE_HEALTH', _fresh_health())
    monkeypatch.setattr(quote_heatmap, '_EM_BLOCKED_UNTIL', 0.0)
    monkeypatch.setattr(quote_heatmap, '_EM_BLOCKED_UNTIL_BY_MARKET',
                        {'CN': _time.monotonic() - 1})
    monkeypatch.setattr(quote_heatmap, '_EM_PROBE_MARK', {})
    monkeypatch.setattr(quote_heatmap, '_EM_PROBE_LEVEL', {})

    def fail(market, pz=1):
        raise RuntimeError('still blocked')

    monkeypatch.setattr(quote_heatmap, '_fetch_em_rows', fail)
    for index, expected in enumerate((300, 600, 1200)):
        quote_heatmap._EM_BLOCKED_UNTIL_BY_MARKET['CN'] = (
            _time.monotonic() - 1)
        quote_heatmap._EM_PROBE_MARK.pop('CN', None)
        assert quote_heatmap.probe_eastmoney('CN') is False
        remain = quote_heatmap._em_cooldown_remaining('CN')
        assert expected - 5 <= remain <= expected
        assert quote_heatmap._EM_PROBE_LEVEL['CN'] == min(index + 1, 2)


def test_batch_edit_alerts(monkeypatch):
    import time as _time
    from minibt.desk import user_prefs
    monkeypatch.setattr(user_prefs, 'save_alert_undo',
                        lambda record: True)
    desk = Desk.__new__(Desk)
    desk.alerts = [
        {'id': 1, 'symbol': 'SSE.600000', 'action': 'none', 'qty': 1},
        {'id': 2, 'symbol': 'SSE.600001', 'action': 'none', 'qty': 1,
         'notify_channels': ['sound', 'desktop']},
        {'id': 3, 'symbol': 'SSE.600002', 'action': 'none', 'qty': 1},
    ]
    desk._prune_alert_series_cache = lambda: None
    desk._save_alerts = lambda: None
    desk._push_alerts = lambda symbol='': None
    logs = []
    desk.push_log = lambda *args, **kwargs: logs.append(args)
    now = _time.time()
    desk._on_alert_state({
        'action': 'batch_edit', 'ids': [1, 2],
        'edit': {
            'action': 'buy', 'qty': 3,
            'notify_channels': ['sound'],
            'expire_seconds': 3600,
            'repeat': True, 'repeat_interval': 300,
        },
    })
    assert desk.alerts[0]['action'] == 'buy'
    assert desk.alerts[0]['qty'] == 3
    assert desk.alerts[0]['notify_channels'] == ['sound']
    assert desk.alerts[0]['expires_at'] >= now + 3500
    assert desk.alerts[0]['repeat'] is True
    assert desk.alerts[0]['repeat_interval'] == 300
    assert desk.alerts[1]['action'] == 'buy'
    assert desk.alerts[1]['qty'] == 3
    assert desk.alerts[2]['action'] == 'none'
    assert desk.alerts[2]['qty'] == 1
    assert logs
    desk._on_alert_state({
        'action': 'batch_edit', 'ids': [1],
        'edit': {
            'expire_seconds': 0,
            'repeat': False, 'repeat_interval': 300,
        },
    })
    assert desk.alerts[0]['expires_at'] is None
    assert desk.alerts[0]['repeat'] is False
    assert desk.alerts[0]['repeat_interval'] == 0


def test_batch_edit_alerts_undo(monkeypatch):
    from minibt.desk import user_prefs
    saved = []
    monkeypatch.setattr(user_prefs, 'alert_templates', lambda: [])
    monkeypatch.setattr(user_prefs, 'save_alert_undo',
                        lambda record: saved.append(record) or True)
    desk = Desk.__new__(Desk)
    desk.alerts = [
        {'id': 1, 'symbol': 'SSE.600000', 'action': 'none', 'qty': 1},
        {'id': 2, 'symbol': 'SSE.600001', 'action': 'none', 'qty': 1,
         'notify_channels': ['sound', 'desktop']},
    ]
    desk.alert_log = []
    desk._alert_view = lambda item: dict(item)
    desk._prune_alert_series_cache = lambda: None
    desk._save_alerts = lambda: None
    desk._push_alerts = lambda symbol='': None
    logs = []
    desk.push_log = lambda *args, **kwargs: logs.append(args)
    desk._on_alert_state({
        'action': 'batch_edit', 'ids': [1, 2],
        'edit': {
            'action': 'buy', 'qty': 5,
            'notify_channels': ['ops'],
            'expire_seconds': 3600,
            'repeat': True, 'repeat_interval': 60,
        },
    })
    assert getattr(desk, '_alert_batch_undo', None)
    assert desk._alert_patch()['can_undo_batch'] is True
    assert desk._alert_patch()['undo_batch_count'] == 1
    assert desk.alerts[0]['action'] == 'buy'
    desk._on_alert_state({'action': 'batch_undo'})
    assert desk.alerts[0]['action'] == 'none'
    assert desk.alerts[0]['qty'] == 1
    assert 'notify_channels' not in desk.alerts[0]
    assert 'expires_at' not in desk.alerts[0]
    assert 'repeat' not in desk.alerts[0]
    assert desk.alerts[1]['notify_channels'] == ['sound', 'desktop']
    assert getattr(desk, '_alert_batch_undo', None) is None
    assert desk._alert_patch()['can_undo_batch'] is False
    assert desk._alert_patch()['can_redo_batch'] is True
    assert desk._alert_patch()['redo_batch_count'] == 1
    assert any('撤销' in str(item) for item in logs)
    # 重做恢复被撤销的批量修改
    desk._on_alert_state({'action': 'batch_redo'})
    assert desk.alerts[0]['action'] == 'buy'
    assert desk.alerts[0]['qty'] == 5
    assert desk.alerts[0]['notify_channels'] == ['ops']
    assert desk._alert_patch()['can_redo_batch'] is False
    assert desk._alert_patch()['can_undo_batch'] is True
    # 撤销只生效一次：再次撤销不会报错
    desk._on_alert_state({'action': 'batch_undo'})
    assert desk.alerts[0]['action'] == 'none'
    desk._on_alert_state({'action': 'batch_undo'})
    assert desk.alerts[0]['action'] == 'none'
    assert saved
    audits = [item for item in desk.alert_log if item.get('audit')]
    assert [item['kind'] for item in audits] == [
        'batch_edit', 'batch_undo', 'batch_redo', 'batch_undo']
    assert '→' in audits[0]['summary']
    assert '批量修改' in audits[0]['summary']
    assert '撤销批量修改' in audits[1]['summary']
    assert '重做批量修改' in audits[2]['summary']
    # 审计记录也随 _alert_patch 下发，便于侧栏日志回查
    assert any(item.get('kind') == 'batch_undo'
               for item in desk._alert_patch()['log'])


def test_batch_edit_alerts_undo_stack_max_five(monkeypatch):
    from minibt.desk import user_prefs
    monkeypatch.setattr(user_prefs, 'save_alert_undo',
                        lambda record: True)
    desk = Desk.__new__(Desk)
    desk.alerts = [
        {'id': 1, 'symbol': 'SSE.600000', 'action': 'none', 'qty': 1},
    ]
    desk.alert_log = []
    desk._alert_view = lambda item: dict(item)
    desk._prune_alert_series_cache = lambda: None
    desk._save_alerts = lambda: None
    desk._push_alerts = lambda symbol='': None
    desk.push_log = lambda *args, **kwargs: None
    monkeypatch.setattr(user_prefs, 'alert_templates', lambda: [])
    for qty in (2, 3, 4, 5, 6, 7):
        desk._on_alert_state({'action': 'batch_edit', 'ids': [1],
                              'edit': {'qty': qty}})
    assert desk._alert_patch()['undo_batch_count'] == 5
    assert desk._alert_patch()['redo_batch_count'] == 0
    for _ in range(5):
        desk._on_alert_state({'action': 'batch_undo'})
    assert desk.alerts[0]['qty'] == 2
    assert desk._alert_patch()['undo_batch_count'] == 0
    assert desk._alert_patch()['redo_batch_count'] == 5
    desk._on_alert_state({'action': 'batch_redo'})
    assert desk.alerts[0]['qty'] == 3
    assert desk._alert_patch()['undo_batch_count'] == 1
    assert desk._alert_patch()['redo_batch_count'] == 4


def test_alert_undo_persist_roundtrip(tmp_path, monkeypatch):
    from minibt.desk import user_prefs
    target = tmp_path / 'desk_alert_undo.json'
    monkeypatch.setattr(user_prefs, 'ALERT_UNDO_FILE', str(target))
    stack = [{'at': index, 'ids': [1], 'before': {}}
             for index in range(7)]
    assert user_prefs.save_alert_undo({'stack': stack, 'redo': []}) is True
    loaded = user_prefs.alert_undo()
    assert len(loaded['stack']) == 5
    assert loaded['stack'][0]['at'] == 2
    assert loaded['redo'] == []


def test_rule_business_name_and_threshold_text():
    from minibt.desk.commands_quote import QuoteCommands
    assert QuoteCommands._rule_business_name(
        'industry', '酿酒行业') == '酿酒行业'
    assert QuoteCommands._rule_business_name('bucket', 'SHFE') == '上期所'
    assert QuoteCommands._rule_business_name('group', 'favorites') == '自选'
    assert QuoteCommands._rule_threshold_text(2, 3) == '2% / 放量3倍'
    assert QuoteCommands._rule_threshold_text(0, 0) == '关闭'


def test_heatmap_sources_command_registered():
    from minibt.desk.commands_quote import QuoteCommands
    assert QuoteCommands.COMMANDS.get('heatmap_sources') \
        == '_on_heatmap_sources'
    assert QuoteCommands.COMMANDS.get('heatmap_audit') \
        == '_on_heatmap_audit'
    assert hasattr(QuoteCommands, '_on_heatmap_sources')
    assert hasattr(QuoteCommands, '_on_heatmap_audit')


def test_heatmap_audit_records_alert_log():
    desk = Desk.__new__(Desk)
    desk.alert_log = []
    desk._save_alerts = lambda: None
    desk._push_alerts = lambda symbol='': None
    desk._on_heatmap_audit({
        'kind': 'template_apply',
        'summary': '应用模板（策略 + 上下文）：均衡',
        'changes': ['配色 红涨绿跌→绿涨红跌'],
    })
    event = desk.alert_log[-1]
    assert event['audit'] is True
    assert event['kind'] == 'template_apply'
    assert event['label'] == '热力图'
    assert event['changes'] == ['配色 红涨绿跌→绿涨红跌']
    desk._on_heatmap_audit({
        'kind': 'rule_edit',
        'summary': '区间规则更新：共 1 条',
        'changes': ['修改 行业 酿酒行业（1% → 2%）'],
        'extra': {'rule_items': [{
            'action': 'modify', 'scope': 'industry',
            'key': '酿酒行业', 'name': '酿酒行业',
        }]},
    })
    rule_event = desk.alert_log[-1]
    assert rule_event['rule_items'][0]['name'] == '酿酒行业'
    # 空摘要不写审计
    before = len(desk.alert_log)
    desk._on_heatmap_audit({'kind': 'template_apply', 'summary': ''})
    assert len(desk.alert_log) == before


def test_force_probe_eastmoney_ignores_cooldown(monkeypatch):
    import time as _time
    monkeypatch.setattr(quote_heatmap, '_SOURCE_HEALTH', _fresh_health())
    monkeypatch.setattr(quote_heatmap, '_EM_BLOCKED_UNTIL', 0.0)
    monkeypatch.setattr(quote_heatmap, '_EM_BLOCKED_UNTIL_BY_MARKET', {
        'CN': _time.monotonic() + 300,
    })
    monkeypatch.setattr(quote_heatmap, '_EM_PROBE_MARK', {})
    monkeypatch.setattr(quote_heatmap, '_EM_PROBE_LEVEL', {'CN': 2})
    monkeypatch.setattr(quote_heatmap, '_fetch_em_rows',
                        lambda market, pz=1: [{'symbol': 'SSE.600000'}])
    assert quote_heatmap.force_probe_eastmoney('CN') is True
    assert quote_heatmap._em_cooldown_remaining('CN') == 0.0
    health = quote_heatmap.source_health()['eastmoney']
    assert health['history'][-1]['ok'] is True
    assert health['probe_states']['CN'] == 'idle'


def test_source_health_probe_states(monkeypatch):
    import time as _time
    monkeypatch.setattr(quote_heatmap, '_SOURCE_HEALTH', _fresh_health())
    monkeypatch.setattr(quote_heatmap, '_EM_BLOCKED_UNTIL', 0.0)
    monkeypatch.setattr(quote_heatmap, '_EM_BLOCKED_UNTIL_BY_MARKET', {
        'CN': _time.monotonic() + 30,
        'HK': _time.monotonic() - 1,
    })
    monkeypatch.setattr(quote_heatmap, '_EM_PROBE_MARK', {})
    monkeypatch.setattr(quote_heatmap, '_EM_PROBE_LEVEL', {})
    health = quote_heatmap.source_health()['eastmoney']
    assert health['probe_states']['CN'] == 'cooldown'
    assert health['next_probe_in']['CN'] > 0
    assert health['probe_states']['HK'] == 'due'
    assert health['next_probe_in']['HK'] == 0.0
    assert health['probe_states']['US'] == 'idle'
    assert health['probe_retry_left']['CN'] >= 1
    assert health['probe_next_delay']['CN'] == 300.0


def test_snapshot_policy_per_market_and_fit(monkeypatch):
    import json as _json
    import time as _time
    from minibt.desk import user_prefs
    monkeypatch.setattr(user_prefs, 'settings', lambda: {
        'quote_heatmap_snapshot_policy': {
            'CN': {'keep_minutes': 120, 'max_mb': 6},
            'HK': {'keep_minutes': 15, 'max_mb': 2},
            'US': {'keep_minutes': 15, 'max_mb': 1},
        },
    })
    assert quote_heatmap.snapshot_policy('CN')['keep_minutes'] == 120
    assert quote_heatmap.snapshot_policy('CN')['max_mb'] == 6
    assert quote_heatmap.snapshot_policy('HK')['keep_minutes'] == 15
    now = _time.time()
    history = [
        (now - 35 * 60, {'S': {'last': 1}}),
        (now - 2 * 60, {'S': {'last': 2}}),
    ]
    assert len(quote_heatmap._compress_history(history, now, market='CN')) == 2
    assert len(quote_heatmap._compress_history(history, now, market='HK')) == 1
    many = [(now - i * 60, {'SSE.600000': {'last': 10.0,
                                           'amount': float(i)}})
            for i in range(20)]
    fitted = quote_heatmap._fit_history_to_limit('CN', many, 300)
    assert fitted and len(fitted) < len(many)
    payload = {'CN': [[round(ts, 1), snap] for ts, snap in fitted]}
    assert len(_json.dumps(payload, ensure_ascii=False)
               .encode('utf-8')) <= 300


def test_price_alert_dnd_active(monkeypatch):
    import time as _time
    from minibt.desk import notify, user_prefs

    def set_cfg(cfg):
        monkeypatch.setattr(user_prefs, 'settings',
                            lambda: {'quote_heatmap_notify_dnd': cfg})

    def at(year, month, day, hour, minute=0):
        return _time.mktime((year, month, day, hour, minute, 0, 0, 0, -1))

    # 跨午夜自定义时段（22:00 - 08:00）
    set_cfg({'alertEnabled': True, 'mode': 'window',
             'start': '22:00', 'end': '08:00'})
    assert notify.price_alert_dnd_active(at(2026, 12, 23, 23)) is True
    assert notify.price_alert_dnd_active(at(2026, 12, 23, 7)) is True
    assert notify.price_alert_dnd_active(at(2026, 12, 23, 12)) is False
    # 仅交易时段（周中 09:15-11:30 / 13:00-15:00）
    set_cfg({'alertEnabled': True, 'mode': 'trading'})
    assert notify.price_alert_dnd_active(at(2026, 12, 23, 10)) is True
    assert notify.price_alert_dnd_active(at(2026, 12, 23, 12)) is False
    assert notify.price_alert_dnd_active(at(2026, 12, 26, 10)) is False
    # 全天模式 / 未开启预警免打扰
    # 按市场切换交易日历（美股按北京时间近似 + 夏令时）
    set_cfg({'alertEnabled': True, 'mode': 'trading', 'market': 'US'})
    assert notify.price_alert_dnd_active(at(2026, 12, 23, 23)) is True
    assert notify.price_alert_dnd_active(at(2026, 12, 23, 22)) is False
    assert notify.price_alert_dnd_active(at(2026, 7, 1, 22)) is True
    assert notify.price_alert_dnd_active(at(2026, 12, 23, 10)) is False
    # A股节假日（国庆）不触发交易时段
    set_cfg({'alertEnabled': True, 'mode': 'trading', 'market': 'CN'})
    assert notify.price_alert_dnd_active(at(2026, 10, 1, 10)) is False
    set_cfg({'alertEnabled': True, 'mode': 'trading', 'market': 'HK'})
    assert notify.price_alert_dnd_active(at(2026, 12, 23, 14)) is True
    assert notify.price_alert_dnd_active(at(2026, 12, 23, 16)) is False
    set_cfg({'alertEnabled': True, 'mode': 'all'})
    assert notify.price_alert_dnd_active(at(2026, 12, 23, 12)) is True
    set_cfg({'alertEnabled': False, 'mode': 'all'})
    assert notify.price_alert_dnd_active(at(2026, 12, 23, 12)) is False


def test_market_calendar_shared_json_and_half_days(monkeypatch):
    import time as _time
    from datetime import datetime, timezone
    from minibt.desk import market_calendar as cal
    from minibt.desk import notify, user_prefs

    def at(year, month, day, hour, minute=0):
        return _time.mktime((year, month, day, hour, minute, 0, 0, 0, -1))

    # 单一来源 JSON + 半日市
    assert '2026-10-01' in cal.holiday_dates('CN')
    assert cal.is_half_day('US', '2026-11-27')
    assert cal.is_half_day('HK', '2026-12-24')
    assert not cal.is_half_day('CN', '2026-12-24')
    # 缺年份 → 回退到最近年度同月日
    assert cal.is_holiday('CN', '2027-10-01')
    assert 2027 in cal.years('CN')
    # 缺失年份回退到最近年度同月日（2099 → 2027）
    assert cal.is_holiday('CN', '2099-10-01')
    assert sorted(cal.mmdd_for_year('CN', 2099)) == sorted(
        cal.mmdd_for_year('CN', 2027))

    # 美股半日市 2026-11-27：北京时间 11-28 01:30 仍交易，02:30 已收市
    monkeypatch.setattr(user_prefs, 'settings', lambda: {
        'quote_heatmap_notify_dnd': {
            'alertEnabled': True, 'mode': 'trading', 'market': 'US',
        },
    })
    assert notify.price_alert_dnd_active(at(2026, 11, 28, 1, 30)) is True
    assert notify.price_alert_dnd_active(at(2026, 11, 28, 2, 30)) is False

    # 港股半日市 2026-12-24：14:00 已收市；前一日 14:00 正常交易
    monkeypatch.setattr(user_prefs, 'settings', lambda: {
        'quote_heatmap_notify_dnd': {
            'alertEnabled': True, 'mode': 'trading', 'market': 'HK',
        },
    })
    assert notify.price_alert_dnd_active(at(2026, 12, 24, 14)) is False
    assert notify.price_alert_dnd_active(at(2026, 12, 23, 14)) is True

    # 报价热力图开市判断同样识别半日市（美股 2026-11-27 13:00 ET 收）
    assert quote_heatmap.market_is_open(
        'US', datetime(2026, 11, 27, 17, 0, tzinfo=timezone.utc)) is True
    assert quote_heatmap.market_is_open(
        'US', datetime(2026, 11, 27, 19, 0, tzinfo=timezone.utc)) is False


def test_market_calendar_status_snapshot_and_reload():
    from minibt.desk import market_calendar as cal
    status = cal.status()
    assert status['ok'] is True
    assert status['missing'] == []
    for market in ('CN', 'HK', 'US'):
        assert 2027 in status['years'][market]
    snap = cal.snapshot()
    assert '2026-10-01' in snap['holidays']['CN']
    assert '2027-11-26' in snap['half_days']['US']
    cal.reload()
    assert cal.status()['ok'] is True


def test_push_market_calendar_check_action():
    from minibt.desk.commands_quote import QuoteCommands

    class Dummy(QuoteCommands):
        def __init__(self):
            self.pushed = []
            self.logs = []

        def push(self, payload):
            self.pushed.append(payload)

        def push_log(self, text, level='info'):
            self.logs.append((text, level))

    dummy = Dummy()
    dummy._push_market_calendar('calendar_check')
    patch = dummy.pushed[-1]
    assert patch['type'] == 'market_calendar'
    assert patch['action'] == 'calendar_check'
    assert patch['ok'] is True
    assert 'CN' in patch['holidays']
    assert '2027-11-26' in patch['half_days']['US']


def test_market_calendar_override_persists(tmp_path, monkeypatch):
    from datetime import date, timedelta as td
    from minibt.desk import market_calendar as cal

    override = tmp_path / 'market_calendar_overrides.json'
    monkeypatch.setenv('MINIBT_MARKET_CALENDAR_OVERRIDE', str(override))
    cal.reload()
    days = []
    cursor = date(2026, 1, 1)
    while cursor <= date(2026, 12, 31):
        if cursor.weekday() < 5 and cursor.isoformat() != '2026-03-02':
            days.append(cursor.isoformat())
        cursor += td(days=1)
    result = cal.import_trade_calendar(days)
    assert result['ok'] is True
    assert override.exists()
    assert cal.is_holiday('CN', '2026-03-02') is True
    cal.reload()
    assert cal.is_holiday('CN', '2026-03-02') is True
    info = cal.override_info()
    assert info['exists'] is True
    assert info['holidays']['CN'] >= 1
    cal.clear_override('CN')
    cal.reload()
    assert cal.is_holiday('CN', '2026-03-02') is False


def test_heatmap_rule_hit_counts_backfill():
    from minibt.desk.commands_quote import QuoteCommands

    class Dummy(QuoteCommands):
        def __init__(self):
            self._heatmap_config = {'market': 'stocks', 'type': 'STOCK'}
            self._heatmap_last_rows = {
                'SSE.1': {'symbol': 'SSE.1', 'industry': '银行'},
                'SSE.2': {'symbol': 'SSE.2', 'industry': '券商'},
                'SSE.3': {'symbol': 'SSE.3', 'industry': '银行'},
            }

    dummy = Dummy()
    counts = dummy._heatmap_rule_hit_counts([
        {'scope': 'industry', 'key': '银行', 'pct': 2, 'ratio': 2},
    ])
    assert counts.get('industry:银行') == 2


def test_open_export_resolves_filename_and_copies_path(tmp_path):
    from minibt.desk.commands_export import ExportCommands

    target = tmp_path / 'desk-audit-20261225-120000.csv'
    target.write_text('a\n1\n', encoding='utf-8')

    class Dummy(ExportCommands):
        def __init__(self):
            self.clips = []
            self.toasts = []
            self.logs = []

        def _export_items(self):
            return [{'name': target.name, 'path': str(target)}]

        def _on_clipboard_set(self, payload):
            self.clips.append(str((payload or {}).get('text') or ''))

        def push(self, payload):
            self.toasts.append(payload)

        def push_log(self, text, level='info'):
            self.logs.append((text, level))

    dummy = Dummy()
    dummy._on_open_export({'path': target.name, 'copy': True})
    assert dummy.clips and dummy.clips[-1] == str(target)


def test_calendar_override_import_clear_view_actions(tmp_path, monkeypatch):
    from minibt.desk import market_calendar as cal
    from minibt.desk.commands_quote import QuoteCommands

    override = tmp_path / 'market_calendar_overrides.json'
    monkeypatch.setenv('MINIBT_MARKET_CALENDAR_OVERRIDE', str(override))
    cal.reload()

    class Dummy(QuoteCommands):
        def __init__(self):
            self.pushed = []
            self.logs = []

        def push(self, payload):
            self.pushed.append(payload)

        def push_log(self, text, level='info'):
            self.logs.append((text, level))

    dummy = Dummy()
    dummy._push_market_calendar('calendar_override_import', {
        'market': 'HK',
        'days': ['2031-03-03', '2031-03-04'],
    })
    patch = dummy.pushed[-1]
    assert patch['action'] == 'calendar_override_import'
    assert patch['ok'] is True
    assert patch['override_result']['ok'] is True
    assert patch['override_result']['count'] == 2
    assert patch['override']['holidays']['HK'] == 2
    assert cal.is_holiday('HK', '2031-03-03') is True
    assert cal.is_holiday('HK', '2031-03-04') is True

    # 半日市 + 文本日期（空格 / 逗号分隔）也支持
    dummy._push_market_calendar('calendar_override_import', {
        'market': 'US', 'section': 'half_days',
        'days_text': '2031-03-06, 2031-03-07',
    })
    patch = dummy.pushed[-1]
    assert patch['ok'] is True
    assert patch['override_result']['section'] == 'half_days'
    assert patch['override']['half_days']['US'] == 2

    # 日期格式错误 → 拒绝且不改写覆盖
    dummy._push_market_calendar('calendar_override_import', {
        'market': 'CN', 'days': ['2027-13-40'],
    })
    patch = dummy.pushed[-1]
    assert patch['ok'] is False
    assert patch['override_result']['reason'] == 'bad-date'

    # 查看覆盖信息
    dummy._push_market_calendar('calendar_override_view')
    patch = dummy.pushed[-1]
    assert patch['action'] == 'calendar_override_view'
    assert patch['ok'] is True
    assert patch['override_result']['view']['exists'] is True

    # 清除指定市场
    dummy._push_market_calendar('calendar_override_clear', {'market': 'HK'})
    patch = dummy.pushed[-1]
    assert patch['action'] == 'calendar_override_clear'
    assert patch['ok'] is True
    assert cal.is_holiday('HK', '2031-03-03') is False
    assert cal.is_half_day('US', '2031-03-06') is True
    assert cal.override_info()['holidays']['HK'] == 0

    # 清除全部市场
    dummy._push_market_calendar('calendar_override_clear',
                                {'market': 'ALL'})
    patch = dummy.pushed[-1]
    assert patch['ok'] is True
    assert cal.override_info()['half_days']['US'] == 0
    cal.reload()


def test_quote_heatmap_routes_calendar_override_actions(tmp_path, monkeypatch):
    from minibt.desk import market_calendar as cal
    from minibt.desk.commands_quote import QuoteCommands

    override = tmp_path / 'market_calendar_overrides.json'
    monkeypatch.setenv('MINIBT_MARKET_CALENDAR_OVERRIDE', str(override))
    cal.reload()

    class Dummy(QuoteCommands):
        def __init__(self):
            self.pushed = []
            self.logs = []

        def push(self, payload):
            self.pushed.append(payload)

        def push_log(self, text, level='info'):
            self.logs.append((text, level))

    dummy = Dummy()
    dummy._on_quote_heatmap({'action': 'calendar_override_import',
                             'market': 'CN',
                             'days': ['2031-03-08']})
    assert dummy.pushed[-1]['type'] == 'market_calendar'
    assert dummy.pushed[-1]['action'] == 'calendar_override_import'
    assert dummy.pushed[-1]['ok'] is True
    dummy._on_quote_heatmap({'action': 'calendar_override_view'})
    assert dummy.pushed[-1]['action'] == 'calendar_override_view'
    dummy._on_quote_heatmap({'action': 'calendar_override_clear',
                             'market': 'CN'})
    assert dummy.pushed[-1]['action'] == 'calendar_override_clear'
    assert dummy.pushed[-1]['ok'] is True


def test_calendar_override_priority_and_builtin_restore(tmp_path, monkeypatch):
    from minibt.desk import market_calendar as cal

    override = tmp_path / 'market_calendar_overrides.json'
    monkeypatch.setenv('MINIBT_MARKET_CALENDAR_OVERRIDE', str(override))
    cal.reload()
    # 内置节假日优先可读
    assert cal.is_holiday('CN', '2026-10-01') is True
    # 手工覆盖与内置取并集（不会冲掉内置）
    result = cal.import_holiday_days('CN', ['2032-04-01'])
    assert result['ok'] is True
    assert cal.is_holiday('CN', '2032-04-01') is True
    assert cal.is_holiday('CN', '2026-10-01') is True
    # 半日市与节假日分节保存
    cal.import_holiday_days('CN', ['2032-04-02'], section='half_days')
    assert cal.is_half_day('CN', '2032-04-02') is True
    assert cal.is_holiday('CN', '2032-04-02') is False
    # 清除本地覆盖 → 恢复内置（新增日期消失，内置仍在）
    cal.clear_override('CN')
    cal.reload()
    assert cal.is_holiday('CN', '2026-10-01') is True
    assert cal.is_holiday('CN', '2032-04-01') is False
    assert cal.is_half_day('CN', '2032-04-02') is False
    info = cal.override_info()
    assert info['holidays']['CN'] == 0
    assert info['half_days']['CN'] == 0


def test_calendar_override_import_dry_run_preview(tmp_path, monkeypatch):
    from minibt.desk import market_calendar as cal
    from minibt.desk.commands_quote import QuoteCommands

    override = tmp_path / 'market_calendar_overrides.json'
    monkeypatch.setenv('MINIBT_MARKET_CALENDAR_OVERRIDE', str(override))
    cal.reload()

    class Dummy(QuoteCommands):
        def __init__(self):
            self.pushed = []
            self.logs = []

        def push(self, payload):
            self.pushed.append(payload)

        def push_log(self, text, level='info'):
            self.logs.append((text, level))

    dummy = Dummy()
    dummy._push_market_calendar('calendar_override_import', {
        'market': 'CN',
        'days': ['2026-10-01', '2032-04-01'],
        'dry_run': True,
    })
    patch = dummy.pushed[-1]
    result = patch['override_result']
    assert result['dry_run'] is True
    assert result['ok'] is True
    assert result['days'] == 2
    assert result['conflict_count'] == 1
    assert result['new_count'] == 1
    assert result['kept_count'] > 0
    assert result['years'] == [2026, 2032]
    assert patch['ok'] is True
    assert patch['message'].startswith('预览 ')
    assert override.exists() is False
    assert cal.is_holiday('CN', '2032-04-01') is False

    dummy._push_market_calendar('calendar_override_import', {
        'market': 'CN', 'days': ['bad-date'], 'dry_run': True,
    })
    patch = dummy.pushed[-1]
    assert patch['ok'] is False
    assert patch['override_result']['reason'] == 'bad-date'
