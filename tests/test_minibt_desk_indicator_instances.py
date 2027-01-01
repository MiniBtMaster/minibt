"""Wave 7：指标实例共享 + 慢指标进度 / 取消 ✓"""
from __future__ import annotations

import pathlib
import time

import pandas as pd

from minibt.desk.indicator_instances import (
    IndicatorInstanceRegistry,
    IndicatorJobRegistry,
)
from desk_source import legacy_app_source

ROOT = pathlib.Path(__file__).resolve().parents[1]
DESK_TS = ROOT / 'jslib' / 'src' / 'desk'


def _frame(close=100.0, start=0, n=6, cycle=60):
    base = int(pd.Timestamp('2026-01-01 09:00:00').value)
    stamps = [base + (start + index * cycle) * 10 ** 9
              for index in range(n)]
    return pd.DataFrame({
        'datetime': stamps,
        'open': [close] * n,
        'high': [close + 1] * n,
        'low': [close - 1] * n,
        'close': [close + index for index in range(n)],
        'volume': [1.0] * n,
        'duration': [cycle] * n,
    })


def test_instance_registry_shares_and_releases_by_owner():
    clock = [0.0]
    registry = IndicatorInstanceRegistry(
        release_delay=5.0, clock=lambda: clock[0])
    calls = []
    key = registry.make_key('personal', 'SHFE.rb2610', 60, 'digest-a',
                            {'length': 20}, 'window-1')
    value, info = registry.acquire('chart:SHFE.rb2610', key,
                                   lambda: calls.append('load') or ['line'])
    assert info['shared'] is False and value == ['line'] and calls == ['load']
    value2, info2 = registry.acquire('chart:SHFE.rb2610~2', key,
                                      lambda: calls.append('load2') or ['x'])
    assert info2['shared'] is True and info2['cache_hit'] is True
    assert value2 == ['line'] and calls == ['load']
    stats = registry.stats()
    assert len(stats) == 1 and stats[0]['refs'] == 2
    assert stats[0]['kind'] == 'personal' and stats[0]['digest'] == 'digest-a'
    # 解除一个页面引用 → 仍保留（另一个页面还在用）
    registry.release_owner('chart:SHFE.rb2610')
    assert registry.stats()[0]['refs'] == 1
    # 解除全部引用 → 延迟释放
    registry.release_owner('chart:SHFE.rb2610~2')
    assert registry.stats()[0]['refs'] == 0
    assert registry.stats()[0]['release_in'] is not None
    clock[0] = 6.0
    assert registry.sweep() == 1
    assert registry.stats() == []
    # 前缀释放
    key2 = registry.make_key('personal', 'DCE.m2609', 60, 'd', {}, 'w')
    registry.store('chart:DCE.m2609~3', key2, ['x'])
    assert registry.release_owner_prefix('chart:DCE.m2609') == 1
    assert registry.stats()[0]['refs'] == 0


def test_instance_registry_supersedes_old_windows_and_caps_entries():
    registry = IndicatorInstanceRegistry(release_delay=5.0)
    k1 = registry.make_key('builtin', 'BINANCE.BTCUSDC', 60,
                           'MA|tail=0|limit=600', {'length': 10}, 'w1')
    k2 = registry.make_key('builtin', 'BINANCE.BTCUSDC', 60,
                           'MA|tail=0|limit=600', {'length': 10}, 'w2')
    registry.store('chart:A', k1, ['old'])
    registry.store('chart:B', k1, ['old'])
    # A 切到新行情窗口：旧窗口还有 B 在用 → 保留，但 A 的引用已摘掉
    registry.store('chart:A', k2, ['new'])
    rows = {tuple(row['key']): row for row in registry.stats()}
    assert len(rows) == 2
    assert set(rows[k1]['owners']) == {'chart:B'}
    # B 也切到新窗口：旧窗口无人引用 → 立即回收，不再保留
    registry.acquire('chart:B', k2, lambda: ['new'])
    rows = {tuple(row['key']): row for row in registry.stats()}
    assert len(rows) == 1 and tuple(k2) in rows
    assert set(rows[tuple(k2)]['owners']) == {'chart:A', 'chart:B'}
    assert registry.summary()['max_entries'] == 128

    # 硬上限：超出 max_entries 时淘汰最久没用的条目
    capped = IndicatorInstanceRegistry(release_delay=5.0, max_entries=3)
    for index in range(8):
        key = capped.make_key('catalog', 'X', 60, f'd{index}', {}, 'w')
        capped.store(f'owner{index}', key, [index])
    kept = [row['digest'] for row in capped.stats()]
    assert len(kept) == 3 and sorted(kept) == ['d5', 'd6', 'd7']


def test_realtime_tick_does_not_accumulate_indicator_instances(monkeypatch):
    from minibt.desk.app import Desk
    from minibt.desk import indicators as _ind

    calls = []

    def fake_compute(symbol, frame, selected, limit=600, errors=None):
        calls.append(len(frame))
        return {
            'type': 'indicator', 'symbol': symbol,
            'items': [{
                'key': 'MA5', 'source': 'MA', 'label': 'MA',
                'data': [[1, float(frame['close'].iloc[-1])]],
            } for _entry in selected],
        }

    monkeypatch.setattr(_ind, 'compute', fake_compute)
    desk = Desk.__new__(Desk)
    desk._can_offload = lambda name, func_name='compute': False
    entries = [{'key': 'MA', 'params': {'length': 5}}]
    for tick in range(40):
        frame = _frame(close=100.0 + tick)
        payload = desk._compute_builtin(
            'BINANCE.BTCUSDC', frame, entries, limit=6,
            frame_key='chart:BINANCE.BTCUSDC:BINANCE.BTCUSDC:60',
            owner='chart:BINANCE.BTCUSDC', cycle=60)
        assert payload['items'][0]['data'][0][1] == 105.0 + tick
    # 每个 tick close 都变 → 每次都要重算，但注册表只保留当前窗口这一条
    assert len(calls) == 40
    stats = desk.indicator_instances().stats()
    assert len(stats) == 1
    assert stats[0]['refs'] == 1
    assert stats[0]['owners'] == ['chart:BINANCE.BTCUSDC']


def test_realtime_tick_keeps_personal_and_catalog_instances_bounded(monkeypatch):
    from minibt.desk.app import Desk
    from minibt.desk import personal as pi
    from minibt.desk import indicator_catalog as cat

    personal_calls = []
    catalog_calls = []

    def fake_personal(frame, key, params=None, **kwargs):
        personal_calls.append(key)
        return [{'key': f'{key}:line', 'label': key,
                 'data': [[1, float(frame['close'].iloc[-1])]], 'kind': 'line'}]

    def fake_catalog(frame, keys, params=None, limit=600, errors=None):
        catalog_calls.append(tuple(keys))
        return [{'key': f'{key}:line', 'source': key, 'label': key,
                 'data': [[1, float(frame['close'].iloc[-1])]]}
                for key in keys]

    monkeypatch.setattr(pi, 'compute', fake_personal)
    monkeypatch.setattr(pi, 'digest_for', lambda key: 'digest-fixed')
    monkeypatch.setattr(cat, 'compute', fake_catalog)

    desk = Desk.__new__(Desk)
    desk._can_offload = lambda name, func_name='compute': False
    desk._security_provider = lambda: (lambda *a, **k: None)
    for tick in range(12):
        frame = _frame(close=100.0 + tick)
        personal = desk._compute_personal(
            frame, [{'key': 'pi:demo/ma', 'params': {'length': 5}}],
            symbol='BINANCE.BTCUSDC', cycle=60, owner='chart:BINANCE.BTCUSDC')
        catalog = desk._catalog_compute_shared(
            frame, [{'key': 'pta_ebsw', 'params': {'length': 40}}],
            symbol='BINANCE.BTCUSDC', cycle=60,
            owner='chart:BINANCE.BTCUSDC', limit=6)
        assert personal and catalog
    assert len(personal_calls) == 12 and len(catalog_calls) == 12
    stats = desk.indicator_instances().stats()
    assert len(stats) == 2
    assert sorted(row['kind'] for row in stats) == ['catalog', 'personal']
    assert all(row['refs'] == 1 for row in stats)


def test_personal_compute_shares_instance_across_pages(monkeypatch):
    from minibt.desk.app import Desk
    from minibt.desk import personal as pi

    calls = []

    def fake_compute(frame, key, params=None, **kwargs):
        calls.append((key, dict(params or {})))
        return [{'key': f'{key}:line', 'label': key,
                 'data': [[1, 100.0]], 'kind': 'line'}]

    monkeypatch.setattr(pi, 'compute', fake_compute)
    monkeypatch.setattr(pi, 'digest_for', lambda key: 'digest-fixed')
    desk = Desk.__new__(Desk)
    desk._can_offload = lambda name, func_name='compute': False
    desk._security_provider = lambda: (lambda *a, **k: None)
    frame = _frame()
    entries = [{'key': 'pi:demo/ma', 'params': {'length': 5}}]
    first = desk._compute_personal(
        frame, entries, symbol='SHFE.rb2610', cycle=60,
        owner='chart:SHFE.rb2610')
    second = desk._compute_personal(
        frame, entries, symbol='SHFE.rb2610', cycle=60,
        owner='chart:SHFE.rb2610~2')
    assert len(first) == 1 and len(second) == 1
    assert calls == [('pi:demo/ma', {'length': 5})]
    # 参数不同 → 重新计算
    changed = desk._compute_personal(
        frame, [{'key': 'pi:demo/ma', 'params': {'length': 10}}],
        symbol='SHFE.rb2610', cycle=60, owner='chart:SHFE.rb2610~2')
    assert changed and len(calls) == 2
    # 行情窗口变化 → 重新计算
    desk._compute_personal(
        _frame(close=101.0), entries, symbol='SHFE.rb2610', cycle=60,
        owner='chart:SHFE.rb2610~2')
    assert len(calls) == 3
    stats = desk.indicator_instances().stats()
    assert len(stats) == 3
    assert any('chart:SHFE.rb2610~2' in row['owners'] for row in stats)
    # 关页释放该 owner 的引用
    released = desk.indicator_instances().release_owner_prefix(
        'chart:SHFE.rb2610~2')
    assert released >= 1


def test_builtin_compute_shares_instance_across_pages(monkeypatch):
    from minibt.desk.app import Desk
    from minibt.desk import indicators as _ind

    calls = []

    def fake_compute(symbol, frame, selected, limit=600, errors=None):
        calls.append((symbol, [str(entry.get('key')) for entry in selected],
                      limit))
        return {
            'type': 'indicator', 'symbol': symbol,
            'items': [{
                'key': f"{str(entry.get('key') or '').upper()}5",
                'source': str(entry.get('key') or '').upper(),
                'label': 'MA', 'data': [[1, 100.0]],
            } for entry in selected],
        }

    monkeypatch.setattr(_ind, 'compute', fake_compute)
    desk = Desk.__new__(Desk)
    desk._can_offload = lambda name, func_name='compute': False
    frame = _frame()
    entries = [{'key': 'MA', 'params': {'length': 5}}]
    first = desk._compute_builtin(
        'SHFE.rb2610', frame, entries, limit=6,
        frame_key='chart:p1:SHFE.rb2610:60', owner='chart:p1', cycle=60)
    second = desk._compute_builtin(
        'SHFE.rb2610', frame, entries, limit=6,
        frame_key='chart:p2:SHFE.rb2610:60', owner='chart:p2', cycle=60)
    assert len(calls) == 1
    assert [item['key'] for item in first['items']] == ['MA5']
    assert [item['key'] for item in second['items']] == ['MA5']
    stats = desk.indicator_instances().stats()
    assert len(stats) == 1 and stats[0]['kind'] == 'builtin'
    assert stats[0]['refs'] == 2
    # 参数变化 → 重新计算
    desk._compute_builtin(
        'SHFE.rb2610', frame, [{'key': 'MA', 'params': {'length': 10}}],
        limit=6, owner='chart:p2', cycle=60)
    assert len(calls) == 2
    # 行情窗口变化 → 重新计算
    desk._compute_builtin(
        'SHFE.rb2610', _frame(close=101.0), entries, limit=6,
        owner='chart:p2', cycle=60)
    assert len(calls) == 3
    assert desk.indicator_instances().release_owner_prefix('chart:p1') == 1


def test_catalog_compute_shares_instance_across_pages(monkeypatch):
    from minibt.desk.app import Desk
    from minibt.desk import indicator_catalog as cat

    calls = []

    def fake_compute(frame, keys, params=None, limit=600, errors=None):
        calls.append((tuple(keys), {
            key: dict((params or {}).get(key) or {}) for key in keys}))
        return [{
            'key': f'{key}:line', 'source': key,
            'label': key, 'data': [[1, 100.0]],
        } for key in keys]

    monkeypatch.setattr(cat, 'compute', fake_compute)
    desk = Desk.__new__(Desk)
    frame = _frame()
    entries = [{'key': 'pta_sma#2', 'params': {'length': 5}},
               {'key': 'pta_rsi', 'params': {'length': 14}}]
    first = desk._catalog_compute_shared(
        frame, entries, symbol='SHFE.rb2610', cycle=60,
        owner='chart:p1', limit=6)
    second = desk._catalog_compute_shared(
        frame, entries, symbol='SHFE.rb2610', cycle=60,
        owner='chart:p2', limit=6)
    assert len(calls) == 1
    assert [item['key'] for item in first] == [
        'pta_sma:line#2', 'pta_rsi:line']
    assert [item['key'] for item in second] == [
        'pta_sma:line#2', 'pta_rsi:line']
    stats = desk.indicator_instances().stats()
    assert len(stats) == 2
    assert all(row['kind'] == 'catalog' for row in stats)
    # 只新增一个指标 → 只算缺失的那一个，结果保持原顺序
    third = desk._catalog_compute_shared(
        frame, entries + [{'key': 'pta_macd', 'params': {}}],
        symbol='SHFE.rb2610', cycle=60, owner='chart:p2', limit=6)
    assert len(calls) == 2
    assert calls[1][0] == ('pta_macd',)
    assert [item['key'] for item in third] == [
        'pta_sma:line#2', 'pta_rsi:line', 'pta_macd:line']
    # 同一 base 多个实例（不同 uid / 参数）→ 逐个算，不串结果
    dup = desk._catalog_compute_shared(
        frame, [{'key': 'pta_sma#a', 'params': {'length': 5}},
                {'key': 'pta_sma#b', 'params': {'length': 10}}],
        symbol='DCE.m2609', cycle=60, owner='chart:p3', limit=6)
    assert len(calls) == 4
    assert [item['key'] for item in dup] == [
        'pta_sma:line#a', 'pta_sma:line#b']


def test_instance_and_job_summary_in_diagnostics_and_ops():
    from minibt.desk import diagnostics
    from minibt.desk.app import Desk

    registry = IndicatorInstanceRegistry(release_delay=5.0)
    key = registry.make_key('builtin', 'X', 60, 'MA', {'length': 5}, 'w')
    registry.acquire('chart:X', key, lambda: ['a'])
    registry.acquire('chart:X~2', key, lambda: ['b'])
    key2 = registry.make_key('catalog', 'X', 60, 'rsi', {}, 'w2')
    registry.store('chart:X', key2, [{
        'key': 'rsi:line', 'data': [[1, 100.0], [2, 101.0]],
    }])
    summary = registry.summary()
    assert summary['entries'] == 2
    assert summary['refs'] == 3
    assert summary['hits'] == 1 and summary['misses'] == 2
    assert summary['hit_rate'] == 0.333
    assert summary['by_kind']['builtin']['hit_rate'] == 0.5
    assert summary['by_kind']['catalog']['entries'] == 1
    assert summary['approx_bytes'] >= 128
    assert len(summary['top']) == 2
    assert summary['top'][0]['kind'] == 'catalog'
    assert summary['top'][0]['approx_bytes'] > summary['top'][1]['approx_bytes']

    jobs = IndicatorJobRegistry()
    first = jobs.begin('catalog', owner='chart:X', keys=['a', 'b'], total=2)
    second = jobs.begin('catalog', owner='chart:X~2', keys=['c'], total=1)
    jobs.start(first)
    jobs.progress(first, 1, 2, 'a')
    jobs.cancel(second)
    job_summary = jobs.summary()
    assert job_summary['total'] == 2
    assert job_summary['running'] == 1
    assert job_summary['cancelled'] == 1
    assert job_summary['active'] == 1
    assert len(job_summary['recent']) == 2

    perf_summary = diagnostics.summarize_perf({
        'indicator_instances': summary,
        'indicator_jobs': job_summary,
    })
    assert perf_summary['indicator_instances']['entries'] == 2
    assert perf_summary['indicator_jobs']['total'] == 2
    text = diagnostics.format_perf_summary(perf_summary)
    assert '指标实例' in text and '指标任务' in text

    desk = Desk.__new__(Desk)
    desk._indicator_instance_registry = registry
    desk._indicator_job_registry = jobs
    from minibt.desk.ops import OpsService
    service = OpsService.__new__(OpsService)
    service.desk = desk
    indicators_snap = service._indicators_snapshot()
    assert indicators_snap['instances']['entries'] == 2
    assert indicators_snap['jobs']['total'] == 2
    assert indicators_snap['instances']['top']
    # 重置统计：保留实例与运行中任务
    assert registry.reset_stats() == 2
    reset_summary = registry.summary()
    assert reset_summary['entries'] == 2
    assert reset_summary['hits'] == 0 and reset_summary['misses'] == 0
    assert jobs.reset_stats() == 1
    after_reset = jobs.summary()
    assert after_reset['total'] == 1 and after_reset['running'] == 1
    registry.clear()
    assert registry.summary()['entries'] == 0
    app = legacy_app_source()
    assert "report['indicator_instances']" in app
    assert "report['indicator_jobs']" in app
    ops = (ROOT / 'minibt' / 'desk' / 'ops.py').read_text(encoding='utf-8')
    assert "'indicators': self._indicators_snapshot()" in ops
    suite = (ROOT / 'jslib' / 'src' / 'desk' / 'suite-pages.ts').read_text(
        encoding='utf-8')
    assert 'op-indicators' in suite
    assert 'renderIndicators(): void' in suite
    assert 'data-op-indicators-refresh' in suite
    assert 'data-op-indicators-clear' in suite
    assert 'data-op-indicators-reset' in suite
    assert 'data-op-indicators-kind' in suite
    assert 'data-op-indicators-symbol' in suite
    assert 'data-op-indicators-filter' in suite
    assert 'data-op-indicators-invalidate' in suite
    assert 'indicatorKindFilter' in suite
    assert 'indicatorSymbolFilter' in suite
    assert '估算内存' in suite


def test_job_registry_progress_queue_cancel_and_finish():
    clock = [0.0]
    jobs = IndicatorJobRegistry(clock=lambda: clock[0])
    first = jobs.begin('catalog', owner='chart:SHFE.rb2610',
                       symbol='SHFE.rb2610', keys=['a', 'b'], total=2)
    second = jobs.begin('catalog', owner='chart:SHFE.rb2610~2',
                        symbol='DCE.m2609', keys=['c'], total=1)
    snap = {row['id']: row for row in jobs.snapshot()}
    assert snap[first]['status'] == 'queued'
    assert snap[first]['queue_position'] == 1
    assert snap[second]['queue_position'] == 2
    clock[0] = 1.0
    assert jobs.start(first) is True
    assert jobs.progress(first, 1, 2, 'a') is True
    snap = {row['id']: row for row in jobs.snapshot()}
    assert snap[first]['status'] == 'running'
    assert snap[first]['progress_current'] == 1
    assert snap[first]['progress_total'] == 2
    assert snap[first]['progress_label'] == 'a'
    assert snap[second]['queue_position'] == 1
    # 取消正在运行任务 → 标志位 + 状态 cancelled
    assert jobs.cancel(first) is True
    assert jobs.is_cancelled(first) is True
    assert jobs.finish(first, 'done') is True
    assert {row['id']: row for row in jobs.snapshot()}[first]['status'] \
        == 'cancelled'
    # 某 owner 前缀取消
    assert jobs.cancel_owner_prefix('chart:SHFE.rb2610') == 1
    assert jobs.is_cancelled(second) is True
    # 正常完成
    third = jobs.begin('catalog', owner='x', keys=['k'], total=1)
    jobs.start(third)
    jobs.progress(third, 1, 1, 'k')
    jobs.finish(third)
    done = {row['id']: row for row in jobs.snapshot()}[third]
    assert done['status'] == 'done' and done['progress_current'] == 1


def test_close_chart_releases_instances_and_cancels_jobs():
    from minibt.desk.app import Desk

    desk = Desk.__new__(Desk)
    desk.tabs = {'SHFE.rb2610': {}}
    desk._page_infos = {}
    desk.push = lambda patch: None
    desk._local_indicators = {}
    desk._local_overlays = {}
    desk._compare_watch = {}
    desk._compare_pending = {}
    registry = desk.indicator_instances()
    key = registry.make_key('personal', 'SHFE.rb2610', 60, 'd', {}, 'w')
    registry.store('chart:SHFE.rb2610', key, ['line'])
    job_id = desk.indicator_jobs().begin(
        'catalog', owner='chart:SHFE.rb2610', symbol='SHFE.rb2610',
        keys=['x'], total=1)
    desk._on_close_chart({'page': 'chart:SHFE.rb2610',
                          'symbol': 'SHFE.rb2610'})
    assert registry.stats()[0]['refs'] == 0
    job = {row['id']: row
           for row in desk.indicator_jobs().snapshot()}[job_id]
    assert job['status'] == 'cancelled'


def test_desk_indicator_job_command_and_frontend_wiring():
    from minibt.desk.app import Desk

    desk = Desk.__new__(Desk)
    pushed = []
    logs = []
    desk.push = lambda patch: pushed.append(patch)
    desk.push_log = lambda text, level='info': logs.append((level, text))
    job_id = desk.indicator_jobs().begin(
        'catalog', owner='chart:SHFE.rb2610', symbol='SHFE.rb2610',
        keys=['a'], total=1)
    desk._on_indicator_job({'action': 'cancel', 'id': job_id})
    patches = [patch for patch in pushed
               if patch.get('type') == 'indicator_jobs']
    assert patches and patches[-1]['jobs'][0]['status'] == 'cancelled'
    assert logs and '已取消指标计算' in logs[-1][1]
    registry = desk.indicator_instances()
    key = registry.make_key('builtin', 'SHFE.rb2610', 60, 'MA', {},
                            'window')
    registry.store('chart:SHFE.rb2610', key, ['line'])
    other = registry.make_key('builtin', 'DCE.m2609', 60, 'MA', {},
                              'window')
    registry.store('chart:DCE.m2609', other, ['line-d'])
    catalog = registry.make_key('catalog', 'SHFE.rb2610', 60, 'rsi', {},
                                'window')
    registry.store('chart:SHFE.rb2610', catalog, ['rsi'])
    desk._on_indicator_job({'action': 'invalidate',
                            'kind': 'builtin',
                            'symbol': 'SHFE.rb2610'})
    assert len(registry.stats()) == 2
    assert all(row['symbol'] != 'SHFE.rb2610'
               or row['kind'] != 'builtin'
               for row in registry.stats())
    assert '已失效指标实例' in logs[-1][1]
    desk._on_indicator_job({'action': 'invalidate'})
    assert any(row.get('type') == 'toast'
               and row.get('level') == 'warning'
               for row in pushed)
    desk._on_indicator_job({'action': 'reset_stats'})
    assert '指标统计已重置' in logs[-1][1]
    assert registry.summary()['hits'] == 0
    desk._on_indicator_job({'action': 'clear_cache'})
    assert registry.stats() == []
    assert '已清空指标实例缓存' in logs[-1][1]

    app = (DESK_TS / 'app.ts').read_text(encoding='utf-8')
    assert "case 'indicator_jobs':" in app
    assert 'private _applyIndicatorJobs(' in app
    assert "this.send('indicator_job'" in app
    assert 'desk-indicator-jobs' in app
    css = (DESK_TS / 'desk.css').read_text(encoding='utf-8')
    assert '.desk-indicator-jobs {' in css
    assert '.desk-indicator-job-cancel' in css
