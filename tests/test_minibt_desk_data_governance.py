"""数据源治理第一期：coverage/gap、单序列单源、付费源确认、auto_update ✓"""
from __future__ import annotations

import csv
import json
import time

import numpy as np
import pandas as pd
import pytest

from minibt.desk import data_policy, user_prefs
from minibt.desk.data_policy import (DataGovernance, auto_update_enabled,
                                     coverage_report, estimate_fetch,
                                     guarded_fetch, set_auto_update)
from minibt.desk.datahub import DataCatalog


@pytest.fixture()
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv('MINIBT_DESK_DATAS', str(tmp_path))
    monkeypatch.setenv('MINIBT_DESK_GOVERNANCE', str(tmp_path / '.gov.json'))
    monkeypatch.setattr(user_prefs, 'PREFS_FILE',
                        str(tmp_path / 'prefs.json'))
    user_prefs._SETTINGS_CACHE['sig'] = None
    user_prefs._SETTINGS_CACHE['values'] = None
    return tmp_path


def test_coverage_report_period_gaps_and_expected_times():
    times = pd.date_range('2024-01-01 09:00', periods=8, freq='1min')
    times = times.delete([3, 4])
    frame = pd.DataFrame({'datetime': times, 'close': range(len(times))})
    report = coverage_report(frame, period_seconds=60)
    assert report['rows'] == 6
    assert report['missing'] == 2
    assert report['complete'] is False
    assert len(report['gaps']) == 1
    gap = report['gaps'][0]
    assert gap['after'] == str(pd.Timestamp('2024-01-01 09:02:00'))
    assert gap['before'] == str(pd.Timestamp('2024-01-01 09:05:00'))
    assert gap['missing'] == 2
    assert gap['seconds'] == 180.0

    expected = pd.date_range('2024-01-01 09:00', periods=5, freq='1min')
    tail = pd.DataFrame({'datetime': times[:3], 'close': [1, 2, 3]})
    report = coverage_report(tail, expected_times=expected)
    assert report['method'] == 'expected_times'
    assert report['missing'] == 2
    assert report['complete'] is False
    assert report['gaps'][0]['after'] == str(
        pd.Timestamp('2024-01-01 09:02:00'))
    assert report['gaps'][0]['before'] == ''

    empty = coverage_report(pd.DataFrame())
    assert empty['rows'] == 0
    assert empty['complete'] is True


def test_coverage_report_daily_skips_weekends():
    # 2024-01-04 周四 / 01-05 周五 / 01-08 周一 → 周末不算缺口 ✓
    days = pd.to_datetime(['2024-01-04', '2024-01-05', '2024-01-08'])
    frame = pd.DataFrame({'datetime': days, 'close': [1, 2, 3]})
    report = coverage_report(frame, period_seconds=86400)
    assert report['method'] == 'calendar'
    assert report['complete'] is True
    assert report['missing'] == 0

    # 缺 01-08 周一 → 必须报 1 个缺口 ✓
    frame = pd.DataFrame({
        'datetime': pd.to_datetime(['2024-01-04', '2024-01-05', '2024-01-09']),
        'close': [1, 2, 3]})
    report = coverage_report(frame, period_seconds=86400)
    assert report['method'] == 'calendar'
    assert report['missing'] == 1
    assert report['complete'] is False
    assert report['gaps'][0]['first_missing'].startswith('2024-01-08')


def test_governance_single_source_and_mix(isolated):
    gov = DataGovernance(str(isolated / 'gov.json'))
    info = gov.register_dataset('rb', 'tdx', revision='2024a',
                                price_basis='settle')
    assert info['source'] == 'tdx'
    assert info['mixed'] is False
    assert info['price_basis'] == 'settle'
    info2 = gov.register_dataset('rb', 'tdx', revision='2024b')
    assert info2['revision'] == '2024b'
    assert info2['price_basis'] == 'settle'

    with pytest.raises(ValueError):
        gov.register_dataset('rb', 'tushare')
    with pytest.raises(ValueError):
        gov.verify_read('rb', 'tushare')
    assert gov.verify_read('rb', 'tdx')['source'] == 'tdx'
    assert gov.check_source('rb', 'tushare')['ok'] is False

    mixed = gov.register_dataset('rb', 'tushare', allow_mix=True)
    assert mixed['mixed'] is True
    assert mixed['source'] == 'tdx'
    assert set(mixed['sources']) == {'tdx', 'tushare'}

    gov.register_source('paidx', billing='paid', cost_per_row=0.01,
                        currency='CNY')
    assert gov.source_info('paidx')['billing'] == 'paid'
    assert gov.source_info('paidx')['cost_per_row'] == 0.01
    unknown = gov.source_info('never-registered')
    assert unknown['billing'] == 'paid'
    assert unknown['unregistered'] is True


def test_estimate_fetch_and_guarded_fetch(isolated):
    gov = DataGovernance(str(isolated / 'gov.json'))
    free = estimate_fetch({'source': 'local', 'rows': 1000,
                           'kind': 'bars'}, governance=gov)
    assert free['billing'] == 'free'
    assert free['status'] == 'free'
    assert free['can_fetch'] is True
    assert free['estimated_rows'] == 1000
    assert free['estimated_bytes'] == 48000
    assert free['estimated_cost'] == 0.0

    gov.register_source('paidx', billing='paid', cost_per_row=0.01,
                        currency='CNY')
    paid = estimate_fetch({'source': 'paidx', 'rows': 1000}, governance=gov)
    assert paid['status'] == 'confirm_required'
    assert paid['can_fetch'] is False
    assert paid['requires_confirmation'] is True
    assert paid['estimated_cost'] == 10.0
    assert paid['currency'] == 'CNY'

    confirmed = estimate_fetch({'source': 'paidx', 'rows': 1000,
                                'confirm_paid': True}, governance=gov)
    assert confirmed['status'] == 'confirmed'
    assert confirmed['can_fetch'] is True

    unknown = estimate_fetch({'source': 'mystery', 'rows': 10},
                             governance=gov)
    assert unknown['billing'] == 'paid'
    assert unknown['unregistered'] is True
    assert unknown['status'] == 'confirm_required'

    plan = {'source': 'local', 'start': '2024-01-01',
            'end': '2024-01-01 01:00', 'period': 60, 'symbols': 'a,b'}
    derived = estimate_fetch(plan, governance=gov)
    assert derived['estimated_rows'] == 61 * 2

    calls = []

    def fetcher(item):
        calls.append(item)
        return {'rows': [1]}

    blocked = guarded_fetch({'source': 'paidx', 'rows': 10}, fetcher,
                            governance=gov)
    assert blocked['ok'] is False
    assert blocked['status'] == 'confirm_required'
    assert blocked['called'] is False
    assert blocked['result'] is None
    assert calls == []

    done = guarded_fetch({'source': 'paidx', 'rows': 10,
                          'confirm_paid': True}, fetcher, governance=gov)
    assert done['ok'] is True
    assert done['called'] is True
    assert done['status'] == 'done'
    assert len(calls) == 1

    calls.clear()
    free_done = guarded_fetch({'source': 'local', 'rows': 10}, fetcher,
                              governance=gov)
    assert free_done['ok'] is True
    assert len(calls) == 1

    def boom(item):
        raise RuntimeError('boom')

    error = guarded_fetch({'source': 'local', 'rows': 1}, boom,
                          governance=gov)
    assert error['ok'] is False
    assert error['status'] == 'error'
    assert error['called'] is True


def test_auto_update_toggle(isolated):
    assert auto_update_enabled() is False
    assert set_auto_update(True) is True
    assert auto_update_enabled() is True
    assert user_prefs.settings().get('auto_update') is True
    set_auto_update(False)
    assert auto_update_enabled() is False


def test_catalog_governance_integration(isolated):
    times = pd.date_range('2026-12-01 09:00', periods=6,
                          freq='1min').delete([2])
    frame = pd.DataFrame({
        'datetime': times, 'open': 1.0, 'high': 2.0, 'low': 0.5,
        'close': 1.5, 'volume': 10,
    })
    frame.to_csv(isolated / 'gap_60.csv', index=False)
    catalog = DataCatalog([str(isolated)])

    report = catalog.coverage('gap_60')
    assert report['rows'] == 5
    assert report['missing'] == 1
    assert report['complete'] is False

    info = catalog.register_dataset('gap_60', 'local', revision='r1')
    assert info['source'] == 'local'
    assert len(catalog.load('gap_60', source='local')) == 5
    with pytest.raises(ValueError):
        catalog.load('gap_60', source='sina')
    assert catalog.dataset('gap_60')['revision'] == 'r1'
    assert catalog.check_source('gap_60', 'sina')['ok'] is False
    assert catalog.source_info('never')['billing'] == 'paid'
    covered = catalog.coverage('gap_60')
    assert covered['source'] == 'local'
    assert covered['revision'] == 'r1'

    catalog.register_source('paidx2', billing='paid', cost_per_row=0.02)
    estimate = catalog.estimate_fetch({'source': 'paidx2', 'rows': 100})
    assert estimate['status'] == 'confirm_required'
    assert estimate['estimated_cost'] == 2.0

    assert catalog.set_auto_update(True) is True
    snapshot = catalog.snapshot()
    assert snapshot['type'] == 'datahub'
    assert snapshot['auto_update'] is True
    assert snapshot['governance']['auto_update'] is True
    assert 'gap_60' in snapshot['governance']['series']
    catalog.set_auto_update(False)


# ---------------------------------------------------------------- Desk 命令
def _write_csv(path, *, rows=6, skip=()):
    with open(path, 'w', newline='', encoding='utf-8') as handle:
        writer = csv.writer(handle)
        writer.writerow(['datetime', 'open', 'high', 'low', 'close', 'volume'])
        for index in range(rows):
            if index in skip:
                continue
            writer.writerow([f'2026-12-01 09:{index:02d}:00',
                             1, 2, 0.5, 1.5, 10])


def _desk(tmp_path, monkeypatch):
    from minibt.desk.app import Desk
    monkeypatch.setenv('MINIBT_DESK_DATAS', str(tmp_path))
    desk = Desk(offline=True, log_to_stdout=False)
    desk.log_to_ui = True
    desk._booted = True
    desk._sent = []
    desk.sender = desk._sent.append
    return desk


def _patches(desk):
    out = []
    for script in getattr(desk, '_sent', []):
        try:
            out.append(json.loads(script[script.index('(') + 1:
                                        script.rindex(')')]))
        except Exception:                                    # noqa: BLE001 S112
            continue
    return out


def _wait(desk, timeout=10.0):
    deadline = time.monotonic() + timeout
    stable = 0
    while time.monotonic() < deadline:
        desk._tick_at = 0.0
        desk.tick()
        desk._drain_datahub_results()
        if not desk._datahub_busy and not desk._datahub_results:
            stable += 1
            if stable >= 2:
                return True
        else:
            stable = 0
        time.sleep(0.02)
    return False


def test_desk_datahub_governance_commands(isolated, monkeypatch):
    _write_csv(isolated / 'g_60.csv', rows=6, skip=(3,))
    desk = _desk(isolated, monkeypatch)
    try:
        desk._on_datahub_coverage({'name': 'g_60'})
        assert _wait(desk) is True
        patches = [item for item in _patches(desk)
                   if item.get('type') == 'datahub_coverage']
        assert patches and patches[-1]['name'] == 'g_60'
        report = patches[-1]['report']
        assert report['rows'] == 5
        assert report['missing'] == 1
        assert report['complete'] is False

        desk._on_datahub_estimate_fetch({
            'source': 'tushare', 'rows': 100, 'cost_per_row': 0.01})
        estimates = [item for item in _patches(desk)
                     if item.get('type') == 'datahub_estimate']
        assert estimates
        assert estimates[-1]['estimate']['status'] == 'confirm_required'
        assert estimates[-1]['estimate']['can_fetch'] is False

        desk._on_datahub_estimate_fetch({
            'plan': {'source': 'tushare', 'rows': 100,
                     'confirm_paid': True}})
        estimates = [item for item in _patches(desk)
                     if item.get('type') == 'datahub_estimate']
        assert estimates[-1]['estimate']['status'] == 'confirmed'

        desk._on_datahub_register_source({
            'source': 'paidz', 'billing': 'paid', 'cost_per_row': 0.5})
        gov_patches = [item for item in _patches(desk)
                       if item.get('type') == 'datahub_governance']
        assert gov_patches
        assert 'paidz' in gov_patches[-1]['snapshot']['sources']

        desk._on_datahub_set_source({'name': 'g_60', 'source': 'local'})
        gov_patches = [item for item in _patches(desk)
                       if item.get('type') == 'datahub_governance']
        assert gov_patches[-1]['snapshot']['series']['g_60']['source'] == \
            'local'

        desk._on_datahub_set_source({'name': 'g_60', 'source': 'sina'})
        texts = [item.get('text', '') for item in _patches(desk)
                 if item.get('type') == 'toast']
        assert any('登记数据来源失败' in text for text in texts)
    finally:
        desk.close()


def test_desk_datahub_page_snapshot_state(isolated, monkeypatch):
    """B1：数据管理页快照带任务状态 / 上次估算 / 数据策略 ✓"""
    _write_csv(isolated / 'p_60.csv', rows=6)
    desk = _desk(isolated, monkeypatch)
    try:
        desk._on_datahub({})
        assert _wait(desk) is True
        patches = _patches(desk)
        snapshots = [item for item in patches if item.get('type') == 'datahub']
        assert snapshots
        snap = snapshots[-1]
        assert snap['busy'] is False
        assert 'progress' in snap and 'last_job' in snap
        assert 'last_estimate' in snap and 'governance' in snap
        assert snap['last_job']['ok'] is True
        assert snap['last_job']['kind'] == 'refresh'
        assert snap['auto_update'] in (True, False)

        desk._on_datahub_estimate_fetch({'source': 'local', 'rows': 100})
        desk._on_datahub({})
        assert _wait(desk) is True
        snapshots = [item for item in _patches(desk)
                     if item.get('type') == 'datahub']
        last = snapshots[-1]
        assert last['last_estimate']['estimate']['status'] == 'free'
        assert last['last_estimate']['plan']['source'] == 'local'
        assert any(item.get('type') == 'datahub_estimate'
                   for item in _patches(desk))

        desk._on_datahub_quality({'name': 'p_60'})
        assert _wait(desk) is True
        assert desk._datahub_last_job['kind'] == 'quality'
    finally:
        desk.close()
