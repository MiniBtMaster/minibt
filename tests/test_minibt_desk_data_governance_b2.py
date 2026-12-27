"""数据治理二期 B2：市场配置 / 本地优先 resolve / 缺口补齐 / 付费保护 ✓"""
from __future__ import annotations

import csv
import json
import time

import pandas as pd
import pytest

from minibt.desk import user_prefs
from minibt.desk.data_policy import (
    DataGovernance, coverage_report, day_cut, guarded_fetch, is_trading_day,
    market_config, normalize_market, set_auto_update, set_market_config,
    to_market_time, trading_days_between,
)
from minibt.desk.datahub import DataCatalog


@pytest.fixture()
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv('MINIBT_DESK_DATAS', str(tmp_path))
    monkeypatch.setenv('MINIBT_DESK_GOVERNANCE', str(tmp_path / '.gov.json'))
    monkeypatch.setattr(user_prefs, 'PREFS_FILE',
                        str(tmp_path / 'prefs.json'))
    user_prefs._SETTINGS_CACHE['sig'] = None
    user_prefs._SETTINGS_CACHE['values'] = None
    yield tmp_path
    user_prefs._SETTINGS_CACHE['sig'] = None
    user_prefs._SETTINGS_CACHE['values'] = None


def _write_csv(path, times, *, close=1.5):
    frame = pd.DataFrame({
        'datetime': times,
        'open': 1.0, 'high': 2.0, 'low': 0.5,
        'close': close, 'volume': 10,
    })
    frame.to_csv(path, index=False)
    return frame


# ------------------------------------------------------------ 市场 / 交易日历
def test_market_profiles_and_normalize(isolated):
    assert normalize_market('') == 'cn'
    assert normalize_market('A') == 'cn'
    assert normalize_market('SHFE') == 'cn_futures'
    assert normalize_market('nasdaq') == 'us'
    assert normalize_market('binance') == 'crypto'

    cfg = market_config('cn_futures')
    assert cfg['market'] == 'cn_futures'
    assert cfg['timezone'] == 'Asia/Shanghai'
    assert cfg['day_start_hour'] == 20
    assert cfg['weekdays'] == [0, 1, 2, 3, 4]

    crypto = market_config('crypto')
    assert crypto['timezone'] == 'UTC'
    assert crypto['weekdays'] == [0, 1, 2, 3, 4, 5, 6]
    assert crypto['day_start_hour'] == 0


def test_market_config_persistence_and_overrides(isolated):
    cfg = market_config()
    assert cfg['market'] == 'cn'
    assert cfg['timezone'] == 'Asia/Shanghai'

    updated = set_market_config(
        'cn_futures', timezone='Asia/Shanghai', day_start_hour=21,
        holidays=['2024-01-01', '2024-02-10'])
    assert updated['market'] == 'cn_futures'
    assert updated['day_start_hour'] == 21
    assert updated['holidays'] == ['2024-01-01', '2024-02-10']
    assert user_prefs.settings().get('data_market') == 'cn_futures'
    assert user_prefs.settings().get('data_day_start_hour') == 21
    assert user_prefs.settings().get('data_holidays') == [
        '2024-01-01', '2024-02-10']

    effective = market_config()
    assert effective['market'] == 'cn_futures'
    assert effective['timezone'] == 'Asia/Shanghai'
    assert effective['day_start_hour'] == 21
    assert effective['holidays'] == ['2024-01-01', '2024-02-10']

    override = market_config('us', timezone='UTC', day_start_hour=23,
                             holidays=['2024-07-04'])
    assert override['market'] == 'us'
    assert override['timezone'] == 'UTC'
    assert override['day_start_hour'] == 23
    assert override['holidays'] == ['2024-07-04']


def test_day_cut_market_time_and_trading_calendar(isolated):
    assert day_cut('2024-01-02 21:00', 'cn_futures') == \
        pd.Timestamp('2024-01-03')
    assert day_cut('2024-01-02 14:59', 'cn_futures') == \
        pd.Timestamp('2024-01-02')
    assert day_cut('2024-01-02 09:00', 'cn') == pd.Timestamp('2024-01-02')

    converted = to_market_time(pd.Timestamp('2024-01-01 16:00+00:00'), 'cn')
    assert converted == pd.Timestamp('2024-01-02 00:00:00')

    assert is_trading_day('2024-01-06', 'cn') is False   # Saturday
    assert is_trading_day('2024-01-05', 'cn') is True
    assert is_trading_day('2024-01-05', 'cn',
                          holidays=['2024-01-05']) is False

    days = trading_days_between('2024-01-04', '2024-01-09', 'cn')
    assert [day.date().isoformat() for day in days] == [
        '2024-01-04', '2024-01-05', '2024-01-08', '2024-01-09']
    assert len(trading_days_between('2024-01-06', '2024-01-07',
                                    'crypto')) == 2


def test_coverage_report_market_timezone_and_holidays():
    days = pd.to_datetime(['2024-01-04', '2024-01-05', '2024-01-08'])
    frame = pd.DataFrame({'datetime': days, 'close': [1, 2, 3]})
    report = coverage_report(frame, period_seconds=86400, market='us')
    assert report['market'] == 'us'
    assert report['timezone'] == 'America/New_York'
    assert report['complete'] is True

    # 节假日不计入缺口；去掉 01-08 后必须报 01-08 缺失 ✓
    frame2 = pd.DataFrame({
        'datetime': pd.to_datetime(['2024-01-04', '2024-01-09']),
        'close': [1, 2]})
    report = coverage_report(frame2, period_seconds=86400, market='us',
                             holidays=['2024-01-05'])
    assert report['missing'] == 1
    assert report['gaps'][0]['first_missing'].startswith('2024-01-08')

    stamps = pd.to_datetime(['2024-01-02 23:30:00+00:00',
                             '2024-01-03 00:30:00+00:00'])
    frame3 = pd.DataFrame({'datetime': stamps, 'close': [1, 2]})
    report = coverage_report(frame3, period_seconds=3600, market='us')
    assert report['from'].startswith('2024-01-02 18:30')
    assert report['to'].startswith('2024-01-02 19:30')


# ------------------------------------------------------------ Catalog resolve
def test_catalog_load_gap_hint(isolated):
    times = pd.date_range('2024-01-01 09:00', periods=6, freq='1min')
    _write_csv(isolated / 'gap.csv', times.delete(2))
    catalog = DataCatalog([str(isolated)])
    assert catalog.load_hint('gap') is None
    frame = catalog.load('gap', gap_hint=True, period_seconds=60)
    assert len(frame) == 5
    hint = catalog.load_hint('gap')
    assert hint is not None
    assert hint['missing'] == 1
    assert hint['complete'] is False


def test_catalog_resolve_local_first_and_gap_hint(isolated):
    times = pd.date_range('2024-01-01 09:00', periods=6, freq='1min')
    _write_csv(isolated / 'full.csv', times)
    _write_csv(isolated / 'gap.csv', times.delete(2))
    catalog = DataCatalog([str(isolated)])
    calls = []

    def fetcher(plan):
        calls.append(plan)
        return _write_csv(isolated / '_fetched.csv', times)

    result = catalog.resolve('full', period_seconds=60, fetcher=fetcher,
                             fetch_plan={'source': 'sina', 'bars': 10})
    assert result['ok'] is True
    assert result['local_hit'] is True
    assert result['needs_fill'] is False
    assert result['fetched'] is False
    assert result['fetch_status'] == 'local_complete'
    assert calls == []

    result = catalog.resolve('gap', period_seconds=60, fetcher=fetcher,
                             fetch_plan={'source': 'sina', 'bars': 10})
    assert result['ok'] is True
    assert result['local_hit'] is True
    assert result['needs_fill'] is True
    assert result['missing'] == 1
    assert result['fetched'] is False
    assert result['fetch_status'] == 'gap_hint'
    assert '缺口' in result['hint']
    assert calls == []


def test_catalog_resolve_fill_gaps_merges(isolated):
    times = pd.date_range('2024-01-01 09:00', periods=6, freq='1min')
    _write_csv(isolated / 'gap.csv', times.delete(2))
    catalog = DataCatalog([str(isolated)])
    full = pd.DataFrame({
        'datetime': times, 'open': 1.0, 'high': 2.0, 'low': 0.5,
        'close': 3.0, 'volume': 20})
    calls = []

    def fetcher(plan):
        calls.append(plan)
        return full

    result = catalog.resolve('gap', period_seconds=60,
                             fetch_plan={'source': 'sina', 'bars': 10},
                             fetcher=fetcher, fill_gaps=True)
    assert len(calls) == 1
    assert result['fetched'] is True
    assert result['fetch_status'] == 'done'
    assert result['missing'] == 0
    assert len(result['frame']) == 6
    assert float(result['frame']['close'].iloc[0]) == 3.0
    assert catalog.dataset('gap')['source'] == 'sina'


def test_catalog_resolve_auto_update_triggers_fetch(isolated):
    times = pd.date_range('2024-01-01 09:00', periods=6, freq='1min')
    _write_csv(isolated / 'gap.csv', times.delete(2))
    catalog = DataCatalog([str(isolated)])
    full = pd.DataFrame({
        'datetime': times, 'open': 1.0, 'high': 2.0, 'low': 0.5,
        'close': 2.0, 'volume': 20})
    calls = []

    def fetcher(plan):
        calls.append(plan)
        return full

    # autoUpdate 默认关闭时不会自动抓取 ✓
    assert set_auto_update(False) is False
    result = catalog.resolve('gap', period_seconds=60,
                             fetch_plan={'source': 'sina'},
                             fetcher=fetcher, fill_gaps=False)
    assert result['fetched'] is False
    assert calls == []

    # 显式 auto_update=True（或全局开关打开）才会联网补齐 ✓
    result = catalog.resolve('gap', period_seconds=60,
                             fetch_plan={'source': 'sina'},
                             fetcher=fetcher, fill_gaps=False,
                             auto_update=True)
    assert result['fetched'] is True
    assert len(calls) == 1


def test_catalog_resolve_paid_source_guard(isolated):
    times = pd.date_range('2024-01-01 09:00', periods=6, freq='1min')
    _write_csv(isolated / 'gap.csv', times.delete(2))
    catalog = DataCatalog([str(isolated)])
    full = pd.DataFrame({
        'datetime': times, 'open': 1.0, 'high': 2.0, 'low': 0.5,
        'close': 2.0, 'volume': 20})
    calls = []

    def fetcher(plan):
        calls.append(plan)
        return full

    result = catalog.resolve('gap', period_seconds=60,
                             fetch_plan={'source': 'tushare', 'bars': 10},
                             fetcher=fetcher, fill_gaps=True)
    assert result['ok'] is True          # 本地数据照常返回 ✓
    assert result['fetched'] is False
    assert result['fetch_status'] == 'confirm_required'
    assert result['fetch_result']['called'] is False
    assert calls == []

    result = catalog.resolve('gap', period_seconds=60,
                             fetch_plan={'source': 'tushare', 'bars': 10,
                                         'confirm_paid': True},
                             fetcher=fetcher, fill_gaps=True)
    assert result['fetched'] is True
    assert result['fetch_status'] == 'done'
    assert len(calls) == 1


def test_catalog_resolve_source_conflict(isolated):
    times = pd.date_range('2024-01-01 09:00', periods=6, freq='1min')
    _write_csv(isolated / 'gap.csv', times.delete(2))
    catalog = DataCatalog([str(isolated)])
    catalog.register_dataset('gap', 'tdx')
    calls = []

    def fetcher(plan):
        calls.append(plan)
        return pd.DataFrame({
            'datetime': times, 'open': 1.0, 'high': 2.0, 'low': 0.5,
            'close': 2.0, 'volume': 20})

    result = catalog.resolve('gap', period_seconds=60,
                             fetch_plan={'source': 'sina', 'bars': 10},
                             fetcher=fetcher, fill_gaps=True)
    assert result['ok'] is False
    assert result['fetch_status'] == 'source_conflict'
    assert result['fetched'] is False
    assert result['frame'] is None
    assert calls == []
    assert '已绑定' in result['reason'] or '禁止跨源' in result['reason']


def test_catalog_resolve_persist_writes_file(isolated):
    times = pd.date_range('2024-01-01 09:00', periods=4, freq='1min')
    _write_csv(isolated / 'gap.csv', times.delete(1))
    catalog = DataCatalog([str(isolated)])
    full = pd.DataFrame({
        'datetime': times, 'open': 1.0, 'high': 2.0, 'low': 0.5,
        'close': 1.5, 'volume': 10})

    def fetcher(plan):
        return full

    result = catalog.resolve('gap', period_seconds=60,
                             fetch_plan={'source': 'sina'},
                             fetcher=fetcher, fill_gaps=True, persist=True)
    assert result['fetched'] is True
    assert result['persisted'] is True
    assert len(catalog.load('gap')) == 4
    assert len(DataCatalog([str(isolated)]).load('gap')) == 4

    created = catalog.resolve('brandnew', period_seconds=60,
                              fetch_plan={'source': 'sina'},
                              fetcher=fetcher, fill_gaps=True, persist=True)
    assert created['local_hit'] is False
    assert created['fetched'] is True
    assert created['persisted'] is True
    assert created['path'].endswith('brandnew.csv')


def test_guarded_fetch_source_conflict(isolated):
    gov = DataGovernance(str(isolated / 'gov.json'))
    gov.register_dataset('rb', 'tdx')
    calls = []

    def fetcher(plan):
        calls.append(plan)
        return {'rows': [1]}

    blocked = guarded_fetch({'name': 'rb', 'source': 'sina', 'rows': 10},
                            fetcher, governance=gov)
    assert blocked['ok'] is False
    assert blocked['status'] == 'source_conflict'
    assert blocked['called'] is False
    assert calls == []

    allowed = guarded_fetch({'name': 'rb', 'source': 'sina', 'rows': 10,
                             'allow_mix': True}, fetcher, governance=gov)
    assert allowed['ok'] is True
    assert len(calls) == 1


# ------------------------------------------------------------ Desk 命令
def _desk(tmp_path, monkeypatch):
    from minibt.desk.app import Desk
    monkeypatch.setenv('MINIBT_DESK_DATAS', str(tmp_path))
    monkeypatch.setenv('MINIBT_DESK_GOVERNANCE', str(tmp_path / '.gov.json'))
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


class _FakeFeed:
    kind = 'futures'
    channel = 'futures'

    def __init__(self, frame):
        self._frame = frame
        self.calls = []

    def available(self):
        return True

    def klines(self, symbol, cycle, length=500):
        self.calls.append((symbol, cycle, length))
        return self._frame.copy()


def test_desk_datahub_set_market_command(isolated, monkeypatch):
    desk = _desk(isolated, monkeypatch)
    try:
        desk._on_datahub_set_market({
            'market': 'cn_futures', 'timezone': 'Asia/Shanghai',
            'day_start_hour': 21,
            'holidays': ['2024-01-01', '2024-02-10']})
        patches = _patches(desk)
        market = [item for item in patches
                  if item.get('type') == 'datahub_market']
        assert market
        cfg = market[-1]['market']
        assert cfg['market'] == 'cn_futures'
        assert cfg['day_start_hour'] == 21
        assert cfg['holidays'] == ['2024-01-01', '2024-02-10']
        gov = [item for item in patches
               if item.get('type') == 'datahub_governance']
        assert gov and gov[-1]['snapshot']['market']['market'] == \
            'cn_futures'
        assert user_prefs.settings().get('data_market') == 'cn_futures'
        snapshot = desk.datahub_view().snapshot()
        assert snapshot['governance']['market']['market'] == 'cn_futures'
    finally:
        desk.close()


def test_desk_datahub_resolve_command_fill_gaps(isolated, monkeypatch):
    times = pd.date_range('2026-12-01 09:00', periods=6, freq='1min')
    _write_csv(isolated / 'r_60.csv', times.delete(2))
    full = pd.DataFrame({
        'datetime': times, 'open': 1.0, 'high': 2.0, 'low': 0.5,
        'close': 2.5, 'volume': 20})
    feed = _FakeFeed(full)
    desk = _desk(isolated, monkeypatch)
    desk.feeds = [feed]
    try:
        # 默认仅提示缺口，不联网 ✓
        desk._on_datahub_resolve({'name': 'r_60', 'period_seconds': 60})
        assert _wait(desk) is True
        patches = [item for item in _patches(desk)
                   if item.get('type') == 'datahub_resolve']
        assert patches
        first = patches[-1]
        assert first['needs_fill'] is True
        assert first['fetched'] is False
        assert first['fetch_status'] == 'gap_hint'
        assert first['missing'] == 1
        assert feed.calls == []

        # 显式 fill_gaps → 调用行情源并合并/登记 ✓
        desk._on_datahub_resolve({
            'name': 'r_60', 'period_seconds': 60, 'fill_gaps': True,
            'length': 50})
        assert _wait(desk) is True
        patches = [item for item in _patches(desk)
                   if item.get('type') == 'datahub_resolve']
        done = patches[-1]
        assert done['fetched'] is True
        assert done['fetch_status'] == 'done'
        assert done['rows'] == 6
        assert done['missing'] == 0
        assert feed.calls == [('r_60', 60, 50)]
        assert desk.datahub_view().dataset('r_60')['source'] == 'futures'
        coverages = [item for item in _patches(desk)
                     if item.get('type') == 'datahub_coverage']
        assert coverages and coverages[-1]['report']['missing'] == 0
    finally:
        desk.close()


def test_local_load_symbol_guarded_fetch_and_source_lock(isolated,
                                                        monkeypatch):
    times = pd.date_range('2026-12-01 09:00', periods=4, freq='1min')
    frame = pd.DataFrame({
        'datetime': times, 'open': 1.0, 'high': 2.0, 'low': 0.5,
        'close': 1.5, 'volume': 10})
    feed = _FakeFeed(frame)
    desk = _desk(isolated, monkeypatch)
    desk.feeds = [feed]
    try:
        desk._on_local_load_symbol({
            'symbol': 'SHFE.rb2610', 'page': 'p1', 'cell': 0,
            'cycle': 60, 'length': 120})
        patches = _patches(desk)
        kline = [item for item in patches
                 if item.get('type') == 'local_kline']
        assert kline
        assert kline[-1]['symbol'] == 'SHFE.rb2610'
        assert kline[-1]['online'] is True
        assert kline[-1]['static'] is True
        assert len(kline[-1]['bars']) == 4
        assert feed.calls == [('SHFE.rb2610', 60, 120)]
        assert desk.datahub_view().dataset(
            'SHFE.rb2610')['source'] == 'futures'
    finally:
        desk.close()


def test_local_online_symbol_shares_feed_window(isolated, monkeypatch):
    """A4：多页加载同一静态合约 / 周期 / 长度 → 共享同一份行情窗口 ✓"""
    times = pd.date_range('2026-12-01 09:00', periods=4, freq='1min')
    frame = pd.DataFrame({
        'datetime': times, 'open': 1.0, 'high': 2.0, 'low': 0.5,
        'close': 1.5, 'volume': 10})
    feed = _FakeFeed(frame)
    desk = _desk(isolated, monkeypatch)
    desk.feeds = [feed]
    try:
        desk._on_local_load_symbol({
            'symbol': 'SHFE.rb2610', 'page': 'p1', 'cell': 0,
            'cycle': 60, 'length': 120})
        desk._on_local_load_symbol({
            'symbol': 'SHFE.rb2610', 'page': 'p2', 'cell': 0,
            'cycle': 60, 'length': 120})
        assert feed.calls == [('SHFE.rb2610', 60, 120)]
        stats = desk.feed_windows().stats()
        row = next(item for item in stats
                   if item['symbol'] == 'SHFE.rb2610' and item['cycle'] == 60)
        assert row['owners'] == ['p1#0:local-online',
                                 'p2#0:local-online']
        assert row['refs'] == 2
        # 关闭一页只释放它自己的引用 ✓
        assert desk.feed_windows().release_owner_prefix('p1') == 1
        assert desk.feed_windows().stats()[0]['refs'] == 1
    finally:
        desk.close()


def test_local_load_symbol_source_conflict_blocks_fetch(isolated,
                                                        monkeypatch):
    times = pd.date_range('2026-12-01 09:00', periods=4, freq='1min')
    frame = pd.DataFrame({
        'datetime': times, 'open': 1.0, 'high': 2.0, 'low': 0.5,
        'close': 1.5, 'volume': 10})
    feed = _FakeFeed(frame)
    desk = _desk(isolated, monkeypatch)
    desk.feeds = [feed]
    try:
        desk.datahub_view().register_dataset('SHFE.rb2610', 'tdx')
        desk._on_local_load_symbol({
            'symbol': 'SHFE.rb2610', 'page': 'p1', 'cell': 0,
            'cycle': 60, 'length': 120})
        patches = _patches(desk)
        assert feed.calls == []
        assert not [item for item in patches
                    if item.get('type') == 'local_kline']
        status = [item for item in patches
                  if item.get('type') == 'market_status']
        assert status and status[-1]['status'] == 'failed'
        assert '换源被拒绝' in status[-1]['reason']
    finally:
        desk.close()


def test_desk_datahub_resolve_command_paid_and_conflict(isolated,
                                                        monkeypatch):
    times = pd.date_range('2026-12-01 09:00', periods=6, freq='1min')
    _write_csv(isolated / 'p_60.csv', times.delete(2))
    full = pd.DataFrame({
        'datetime': times, 'open': 1.0, 'high': 2.0, 'low': 0.5,
        'close': 2.5, 'volume': 20})
    feed = _FakeFeed(full)
    desk = _desk(isolated, monkeypatch)
    desk.feeds = [feed]
    try:
        desk._on_datahub_resolve({
            'name': 'p_60', 'period_seconds': 60, 'fill_gaps': True,
            'source': 'tushare'})
        assert _wait(desk) is True
        patches = [item for item in _patches(desk)
                   if item.get('type') == 'datahub_resolve']
        assert patches[-1]['fetch_status'] == 'confirm_required'
        assert patches[-1]['fetched'] is False
        assert feed.calls == []

        desk.datahub_view().register_dataset('p_60', 'tdx')
        desk._on_datahub_resolve({
            'name': 'p_60', 'period_seconds': 60, 'fill_gaps': True,
            'source': 'futures'})
        assert _wait(desk) is True
        patches = [item for item in _patches(desk)
                   if item.get('type') == 'datahub_resolve']
        conflict = patches[-1]
        assert conflict['ok'] is False
        assert conflict['fetch_status'] == 'source_conflict'
        assert conflict['fetched'] is False
        assert feed.calls == []
        assert '已绑定' in conflict['reason'] or '禁止跨源' in \
            conflict['reason']
    finally:
        desk.close()
