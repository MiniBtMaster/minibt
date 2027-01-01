# coding: utf-8
"""第 74 轮回归：第 2 页 cell0 早停 sidecar 的异步策略补丁与指标合并 ✓"""
from __future__ import annotations


def _desk(tmp_path, monkeypatch):
    from minibt.desk import app as appmod, user_prefs

    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    desk = appmod.Desk(offline=True)
    desk.sent = []
    desk.sender = desk.sent.append
    desk._booted = True
    desk.log_to_stdout = False
    desk.log_to_ui = False
    desk.push_log = lambda *args, **kwargs: None
    desk.push = desk.sent.append
    return desk


def _indicator_patches(desk):
    return [p for p in desk.sent
            if isinstance(p, dict) and p.get('type') == 'indicator']


def _setup_pages(desk):
    tab = 'DCE.pp2701'
    info = {'cycle': 60, 'indicators': [{'key': 'MACD', 'params': {}}],
            'layout': {'cols': 1, 'rows': 1, 'symbols': [tab],
                       'cells': [{'symbol': tab}]}}
    desk.tabs[tab] = info
    page = f'chart:{tab}~2'
    page_info = desk._page_info(page, tab)
    page_info['cycle'] = 60
    page_info['layout'] = {'cols': 1, 'rows': 1, 'symbols': [tab],
                           'cells': [{'symbol': tab}]}
    page_info['indicators'] = [{'key': 'MACD', 'params': {}}]
    page3 = f'chart:{tab}~3'
    page3_info = desk._page_info(page3, tab)
    page3_info['cycle'] = 300
    page3_info['indicators'] = [{'key': 'MACD', 'params': {}}]
    return tab, info, page, page_info, page3, page3_info


def test_hold_pending_strategy_pages_holds_noncanonical_until_merge(
        tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    try:
        tab, info, page, page_info, page3, page3_info = _setup_pages(desk)
        payload = {
            'type': 'indicator', 'page': page, 'symbol': tab,
            'strategy': 'ProbePage2',
            'items': [{'key': 'editor:p2_fast:line:0', 'data': [[1, 1.0]]}],
        }
        page_info['_pending_strategy_payload'] = dict(payload)
        # 没有 pending 的第 3 页不应被误 hold
        desk._hold_pending_strategy_pages(tab, info)
        assert page_info.get('_ind_defer_hold') is True
        assert not page3_info.get('_ind_defer_hold')
        # hold 期间：不能单独推策略补丁 ✓
        desk._flush_deferred_indicator_pushes()
        assert _indicator_patches(desk) == []
        assert isinstance(page_info.get('_pending_strategy_payload'), dict)
        # 解除 hold 后兜底补发 1 条 ✓
        page_info['_ind_defer_hold'] = False
        desk._flush_deferred_indicator_pushes()
        patches = _indicator_patches(desk)
        assert len(patches) == 1
        assert patches[0].get('page') == page
        assert '_pending_strategy_payload' not in page_info
    finally:
        desk.close()


def test_sidecar_clears_hold_for_indicator_refresh_and_reholds_if_pending_left(
        tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    try:
        tab, info, page, page_info, page3, page3_info = _setup_pages(desk)
        payload = {
            'type': 'indicator', 'page': page, 'symbol': tab,
            'strategy': 'ProbePage2',
            'items': [{'key': 'editor:p2_fast:line:0', 'data': [[1, 1.0]]}],
        }
        page_info['_pending_strategy_payload'] = dict(payload)
        page_info['_ind_defer_hold'] = True
        seen = []
        pop_pending = {'value': False}

        def fake_strategy(*args, **kwargs):
            pass

        def fake_overlay(*args, **kwargs):
            pass

        def fake_indicators(*args, **kwargs):
            seen.append(page_info.get('_ind_defer_hold'))
            if pop_pending['value']:
                page_info.pop('_pending_strategy_payload', None)

        monkeypatch.setattr(desk, '_update_strategy_items', fake_strategy)
        monkeypatch.setattr(desk, '_update_realtime_overlays', fake_overlay)
        monkeypatch.setattr(desk, '_refresh_indicators', fake_indicators)
        ctx = [{'page': page, 'info': page_info,
                'frame': {'dummy': True},
                'bars': [{'time': 1, 'close': 7000.0}],
                'cycle': 60, 'symbol': tab, 'tab': tab, 'full': False}]
        # 本拍未合并掉 pending（同根同价 / 节流）→ 重新 hold，防单独补发 ✓
        desk._refresh_page_cell0_sidecars(tab, ctx)
        assert seen == [False], f'sidecar 进入指标刷新前应先清 hold: {seen}'
        assert page_info.get('_ind_defer_hold') is True
        assert isinstance(page_info.get('_pending_strategy_payload'), dict)
        # 本拍成功合并 → pending 被消费，hold 保持 False ✓
        pop_pending['value'] = True
        desk._refresh_page_cell0_sidecars(tab, ctx)
        assert seen == [False, False]
        assert not page_info.get('_ind_defer_hold')
        assert '_pending_strategy_payload' not in page_info
    finally:
        desk.close()


def test_early_stop_branch_wires_page_hold_helper():
    from pathlib import Path
    source = Path('minibt/desk/commands_chart.py').read_text(encoding='utf-8')
    assert 'self._hold_pending_strategy_pages(symbol, info)' in source
    assert "page_info['_ind_defer_hold'] = False" in source
    assert "page_info['_ind_defer_hold'] = True" in source