# coding: utf-8
"""第 65 轮回归：
早停分支（规范页行情版本 / 廉价指纹未变）只给发生变化的非规范页
（第 2 页单格 / 独立周期 cell0）补跑策略与只读叠加，且只处理本页。
"""
from __future__ import annotations

import pytest


def _desk(tmp_path, monkeypatch):
    from minibt.desk import app as appmod, user_prefs

    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    desk = appmod.Desk(offline=True)
    desk.sent = []
    desk.sender = desk.sent.append
    desk._booted = True
    desk.log_to_stdout = False
    desk.log_to_ui = False
    return desk


def test_page2_cell0_changed_context_runs_page_sidecars_only(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    tab = 'DCE.l2701'
    page = f'chart:{tab}~2'
    cell0 = 'DCE.l2705'
    info = {
        'cycle': 60,
        'layout': {
            'cols': 1, 'rows': 1,
            'symbols': [tab], 'cells': [{'symbol': tab}],
        },
    }
    desk.tabs[tab] = info
    page_info = desk._page_info(page, tab)
    page_info['cycle'] = 300
    page_info['layout'] = {
        'cols': 1, 'rows': 1,
        'symbols': [cell0], 'cells': [{'symbol': cell0}],
    }
    page_info['strategy_runner'] = object()
    page_info['indicators'] = [{'key': 'MACD', 'params': {}}]
    frame = {'tag': 'page2-cell0'}
    bars = [{'time': 1_700_000_300, 'close': 7893.0}]
    contexts = [{
        'page': page, 'info': page_info, 'frame': frame,
        'bars': bars, 'cycle': 300, 'symbol': cell0,
        'tab': tab, 'full': True,
    }]
    strategy_calls = []
    overlay_calls = []
    indicator_calls = []

    def spy_strategy(*args, **kwargs):
        strategy_calls.append((args, kwargs))

    def spy_overlay(*args, **kwargs):
        overlay_calls.append((args, kwargs))

    def spy_indicators(*args, **kwargs):
        indicator_calls.append((args, kwargs))

    monkeypatch.setattr(desk, '_update_strategy_items', spy_strategy)
    monkeypatch.setattr(desk, '_update_realtime_overlays', spy_overlay)
    monkeypatch.setattr(desk, '_refresh_indicators', spy_indicators)

    desk._refresh_page_cell0_sidecars(tab, contexts)

    assert len(strategy_calls) == 1
    args, kwargs = strategy_calls[0]
    assert args[0] == tab and args[1] is page_info and args[2] is frame
    assert kwargs.get('main_symbol') == cell0
    assert kwargs.get('page') == page
    assert kwargs.get('defer_push') is True
    assert len(overlay_calls) == 1
    args, kwargs = overlay_calls[0]
    assert args[0] == tab and args[1] is page_info and args[2] is frame
    assert kwargs.get('main_symbol') == cell0
    assert kwargs.get('only_page') == page
    # 第 66 轮：sidecar 先策略 defer，再指标刷新（便于合并成一条补丁）✓
    assert len(indicator_calls) == 1
    args, kwargs = indicator_calls[0]
    assert args[0] == tab and args[1] is page_info
    assert args[2] is bars and args[3] is frame
    assert kwargs.get('_page') == page
    assert kwargs.get('frame_cycle') == 300


def test_refresh_page_cell0_reports_changed_context(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    tab = 'DCE.l2701'
    page = f'chart:{tab}~2'
    cell0 = 'DCE.l2705'
    pd = pytest.importorskip('pandas')
    import numpy as np

    values = np.full(30, 7893.0)
    frame = pd.DataFrame({
        'datetime': [(1_700_000_000 + i * 60) * 1_000_000_000
                     for i in range(30)],
        'open': values, 'high': values + 1, 'low': values - 1,
        'close': values, 'volume': np.ones(30),
        'symbol': cell0, 'duration': 300,
        'price_tick': 1.0, 'volume_multiple': 5,
    })

    class _Feed:
        pass

    feed = _Feed()
    info = {
        'cycle': 60,
        'feed': feed,
        'layout': {'cols': 1, 'rows': 1,
                   'symbols': [tab], 'cells': [{'symbol': tab}]},
    }
    desk.tabs[tab] = info
    page_info = desk._page_info(page, tab)
    page_info['cycle'] = 300
    page_info['layout'] = {'cols': 1, 'rows': 1,
                           'symbols': [cell0], 'cells': [{'symbol': cell0}]}
    page_info['_kline_time'] = 1_700_000_000
    page_info['_kline_bars_len'] = 30
    page_info['_kline_first_time'] = 1_700_000_000
    page_info['indicators'] = [{'key': 'MACD', 'params': {}}]
    direct_indicator_calls = []
    monkeypatch.setattr(
        desk, '_refresh_indicators',
        lambda *args, **kwargs: direct_indicator_calls.append(1))
    monkeypatch.setattr(
        desk, '_window_klines', lambda *args, **kwargs: frame)
    contexts = []
    desk._push_cell_bars_pages(
        tab, info, {}, changed_out=contexts)
    assert len(contexts) == 1
    # 早停模式指标不在 cell0 刷新里直接推，交给 sidecar 统一顺序 ✓
    assert direct_indicator_calls == []
    assert contexts[0]['page'] == page
    assert contexts[0]['symbol'] == cell0
    assert contexts[0]['cycle'] == 300
    assert contexts[0]['frame'] is frame
    assert contexts[0]['full'] is False   # 同根数同起点 → 增量补丁 ✓
    # 页级收盘标记已写入（供告警门控）
    assert int(page_info.get('_last_closed_time')) == 1_700_000_000
    assert int(page_info.get('_last_bar_change_from')) == 1_700_000_000
    assert float(page_info.get('_last_closed_at') or 0) > 0


def test_overlay_only_page_skips_other_pages(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    tab = 'DCE.l2701'
    canonical = f'chart:{tab}'
    page = f'chart:{tab}~2'
    cell0 = 'DCE.l2705'
    desk.tabs[tab] = {
        'cycle': 60,
        'layout': {'cols': 1, 'rows': 1,
                   'symbols': [tab], 'cells': [{'symbol': tab}]},
    }
    page_info = desk._page_info(page, tab)
    page_info['layout'] = {'cols': 1, 'rows': 1,
                           'symbols': [cell0], 'cells': [{'symbol': cell0}]}
    pd = pytest.importorskip('pandas')
    frame = pd.DataFrame({
        'datetime': [1_700_000_300_000_000_000],
        'close': [7893.0],
    })
    called = []

    class _Runner:
        _disposed = False

        def __init__(self, name):
            self.name = name

        def submit_live_update(self, frames, done):
            called.append(self.name)
            return 1

    desk._realtime_overlays = {
        canonical: [{
            'name': 'canon', 'key': 'canon', 'symbol': tab,
            'page_symbol': tab, 'page': canonical, 'cycle': 60,
            'runner': _Runner('canon'), '_at': 0.0,
        }],
        page: [{
            'name': 'page2', 'key': 'p2', 'symbol': cell0,
            'page_symbol': tab, 'page': page, 'cycle': 300,
            'runner': _Runner('page2'), '_at': 0.0,
        }],
    }
    monkeypatch.setattr(
        desk, '_strategy_update_frames',
        lambda runner, sym, pinfo, use_frame: use_frame)

    desk._update_realtime_overlays(
        tab, page_info, frame, main_symbol=cell0, only_page=page)

    assert called == ['page2']