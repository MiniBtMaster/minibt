"""A4：图表窗口默认 3k/6k + 指标结果跨页共享 ✓"""
from __future__ import annotations

import pandas as pd
from desk_source import legacy_settings_source


def _frame(rows: int = 80):
    stamps = pd.date_range('2026-12-01 09:00', periods=rows, freq='min',
                           tz='UTC')
    close = [100.0 + index * 0.1 for index in range(rows)]
    return pd.DataFrame({
        'datetime': stamps,
        'open': close, 'high': [v + 1 for v in close],
        'low': [v - 1 for v in close], 'close': close,
        'volume': [10.0] * rows,
        'duration': [60] * rows,
        'symbol': ['SHFE.rb2610'] * rows,
    })


def test_default_chart_lengths_are_3k_and_6k(tmp_path, monkeypatch):
    from minibt.desk import user_prefs as up
    from minibt.desk.app import Desk

    monkeypatch.setattr(up, 'PREFS_FILE', str(tmp_path / 'prefs.json'))
    up._SETTINGS_CACHE['sig'] = None
    up._SETTINGS_CACHE['values'] = None
    desk = Desk(offline=True, allow_trading=False)
    assert desk.chart_lengths() == (6000, 3000)
    assert desk.data_length() == 3000
    assert desk.candles_length() == 6000


def test_indicator_cache_shares_results_across_cells(tmp_path, monkeypatch):
    from minibt.desk import personal as pi
    from minibt.desk import user_prefs as up
    from minibt.desk.app import Desk

    monkeypatch.setattr(up, 'PREFS_FILE', str(tmp_path / 'prefs.json'))
    up._SETTINGS_CACHE['sig'] = None
    up._SETTINGS_CACHE['values'] = None

    calls = []

    def fake_compute(frame, key, params=None, **kwargs):
        calls.append((key, dict(params or {})))
        return [{'key': f'{key}:line', 'label': key,
                 'data': [[1, 100.0]], 'kind': 'line'}]

    monkeypatch.setattr(pi, 'compute', fake_compute)
    desk = Desk(offline=True, allow_trading=False)
    desk._can_offload = lambda name: True
    desk._compute_worker_client = lambda: None
    desk._ind_result_cache = {}

    frame = _frame()
    first = desk._compute_personal(
        frame, [{'key': 'pi:demo/x', 'params': {'length': 5}}],
        frame_key='chart:a#0', symbol='SHFE.rb2610', cycle=60)
    second = desk._compute_personal(
        frame.copy(), [{'key': 'pi:demo/x', 'params': {'length': 5}}],
        frame_key='chart:b#0', symbol='SHFE.rb2610', cycle=60)
    assert first == second
    assert len(calls) == 1
    # 同参数缓存命中；不同参数仍是独立实例 ✓
    desk._compute_personal(
        frame, [{'key': 'pi:demo/x', 'params': {'length': 20}}],
        frame_key='chart:c#0', symbol='SHFE.rb2610', cycle=60)
    assert len(calls) == 2


def test_local_online_uses_shared_window_source():
    from pathlib import Path
    from desk_source import legacy_app_source
    app = legacy_app_source()
    block = app.split('def _on_local_load_symbol(', 1)[1]
    block = block.split('def _on_local_', 1)[0]
    assert "window='local-online'" in block
    assert 'local-online' in block
    assert 'min(30000' in block
    rail = Path('jslib/src/desk/chart-side-rail.ts').read_text(
        encoding='utf-8')
    assert "length.max = '30000';" in rail
    store = Path('jslib/src/desk/watch-store.ts').read_text(encoding='utf-8')
    assert 'Math.min(30000, length)' in store
    settings = legacy_settings_source()
    assert "{ value: 3000, label: '3000（默认）' }" in settings
    assert "{ value: 6000, label: '6000（默认）' }" in settings
