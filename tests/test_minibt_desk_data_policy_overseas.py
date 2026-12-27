# coding: utf-8
"""外盘接入后的数据治理补丁（用户 2026-12-25 复查）✓

两处实测到的漏洞：

1. `swissquote` / `mt5` / `dukascopy` / `ib` 没登记进 `DEFAULT_SOURCES`
   → `source_info()` 兜底成 `paid` + `unregistered`
   → `estimate_fetch` 要确认、`guarded_fetch` 直接拒绝取数 ✗
2. `MARKET_PROFILES[*]['holidays']` 全是空表 → `coverage_report(market='us')`
   把**感恩节**（2026-11-26）报成「缺 1 根 K 线」✗（`market_holidays.json`
   里其实有 US/JP/UK/DE/FR 的节假日）
"""
from __future__ import annotations

import pandas as pd
import pytest

from minibt.desk import data_policy, market_calendar, user_prefs


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'u.json'))
    yield


def test_overseas_sources_registered_free():
    gov = data_policy.DataGovernance()
    for name in ('swissquote', 'mt5', 'dukascopy', 'ib', 'global', 'fx'):
        info = gov.source_info(name)
        assert info.get('billing') == 'free', name
        assert not info.get('unregistered'), name
    # 真·付费源还是 paid（别把保护拆了 ✓）
    assert gov.source_info('databento').get('billing') == 'paid'
    assert gov.source_info('no_such_source').get('billing') == 'paid'


def test_market_config_merges_builtin_holidays():
    cfg = data_policy.market_config('us')
    holidays = set(cfg['holidays'])
    assert holidays, 'market_config(us) 应该并入 market_holidays.json'
    assert holidays == set(market_calendar.holiday_dates('US'))
    for market, key in (('cn', 'CN'), ('hk', 'HK'), ('jp', 'JP'),
                        ('uk', 'UK'), ('de', 'DE'), ('fr', 'FR')):
        assert set(data_policy.market_config(market)['holidays']) == set(
            market_calendar.holiday_dates(key)), market
    # 显式传入 / 用户设置仍然优先 ✓
    assert data_policy.market_config(
        'us', holidays=['2024-07-04'])['holidays'] == ['2024-07-04']
    # crypto 没有节假日表 → 空
    assert data_policy.market_config('crypto')['holidays'] == []


def test_coverage_report_no_false_gap_on_us_holiday():
    """按真实节假日剔除后，覆盖报告必须 complete（以前会把感恩节当缺口）✓"""
    holiday = '2026-11-26'                       # 感恩节（周四）
    assert holiday in market_calendar.holiday_dates('US')
    days = [day for day in pd.bdate_range('2026-11-23', '2026-12-04')
            if day.date().isoformat() != holiday]
    frame = pd.DataFrame({'datetime': days, 'close': [1.0] * len(days)})
    report = data_policy.coverage_report(frame, period_seconds=86400,
                                         market='us')
    assert report['complete'] is True
    assert report['missing'] == 0


def test_fx_and_global_futures_profiles():
    fx = data_policy.market_config('fx')
    assert fx['timezone'] == 'UTC'
    assert fx['day_start_hour'] == 22
    gfut = data_policy.market_config('global_futures')
    assert gfut['timezone'] == 'America/Chicago'
    assert gfut['day_start_hour'] == 17
    assert data_policy.normalize_market('forex') == 'fx'
    assert data_policy.normalize_market('COMEX') == 'global_futures'
