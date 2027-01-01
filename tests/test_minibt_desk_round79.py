# coding: utf-8
"""第 79 轮回归：删除策略 / 叠加时清掉延迟补丁，以及策略格延迟兜底边界 ✓"""
from __future__ import annotations


def _desk(tmp_path, monkeypatch):
    from minibt.desk import app as appmod, user_prefs

    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    desk = appmod.Desk(offline=True)
    desk._booted = True
    desk.log_to_stdout = False
    desk.log_to_ui = False
    desk.pushes = []
    desk.push = desk.pushes.append
    desk.push_log = lambda *args, **kwargs: None
    return desk


def _line(key, data, source='editor:strat'):
    return {
        'key': key, 'label': key, 'kind': 'line', 'overlay': True,
        'source': source, 'color': '#2196f3', 'data': list(data),
    }


def _page2(desk):
    tab = 'DCE.pp2701'
    cell1 = 'DCE.pp2702'
    page = f'chart:{tab}~2'
    desk.tabs[tab] = {'symbol': tab, 'cycle': 60, 'indicators': []}
    info = desk._page_info(page, tab)
    info['cycle'] = 60
    info['layout'] = {
        'cols': 2, 'rows': 1,
        'symbols': [tab, cell1],
        'cells': [{'symbol': tab, 'indicators': []},
                  {'symbol': cell1, 'indicators': []}],
    }
    info['strategy'] = {'name': 'strat'}
    info['strategy_contracts'] = [tab, cell1]
    info['strategy_groups'] = {
        cell1: [_line('editor:strat:line:0', [[1, 2.0]])],
    }
    return tab, cell1, page, info


def _indicator_pushes(desk):
    return [p for p in desk.pushes
            if isinstance(p, dict) and p.get('type') == 'indicator']


def test_remove_strategy_clears_deferred_cell_payloads(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    try:
        tab, _cell1, page, info = _page2(desk)
        desk._push_strategy_cells(tab, info, page=page, defer_push=True)
        info['_pending_strategy_payload'] = {
            'type': 'indicator', 'symbol': tab, 'page': page,
            'items': [_line('editor:strat:line:0', [[1, 2.0]])],
        }
        assert info.get('_cell_strategy_pending')
        desk.pushes.clear()
        assert desk._remove_strategy_of(tab, page=page) is True
        # 末尾兜底不能把已删除的策略线再推回去 ✓
        desk._flush_deferred_indicator_pushes()
        desk._flush_deferred_strategy_cells()
        keys = [str(item.get('key') or '')
                for p in _indicator_pushes(desk)
                for item in (p.get('items') or []) if isinstance(item, dict)]
        assert not any(key.startswith('editor:strat:') for key in keys), keys
        assert not info.get('_pending_strategy_payload')
        assert not info.get('_cell_strategy_pending')
    finally:
        desk.close()


def test_deferred_strategy_only_cell_flushes_with_strategy_only(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    try:
        tab, _cell1, page, info = _page2(desk)
        desk._push_strategy_cells(tab, info, page=page, defer_push=True)
        assert not [p for p in _indicator_pushes(desk) if p.get('cell') == 1]
        desk._flush_deferred_strategy_cells()
        patches = [p for p in _indicator_pushes(desk) if p.get('cell') == 1]
        assert len(patches) == 1, patches
        patch = patches[0]
        assert patch.get('strategyOnly') is True, patch
        keys = [str(item.get('key') or '') for item in patch.get('items') or []]
        assert keys == ['editor:strat:line:0'], keys
        assert not info.get('_cell_strategy_pending')
        # 再跑一次兜底不应重复推送 ✓
        desk._flush_deferred_strategy_cells()
        assert len([p for p in _indicator_pushes(desk)
                    if p.get('cell') == 1]) == 1
    finally:
        desk.close()


def test_deferred_strategy_cell_latest_result_wins(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    try:
        tab, cell1, page, info = _page2(desk)
        desk._push_strategy_cells(tab, info, page=page, defer_push=True)
        info['strategy_groups'] = {
            cell1: [_line('editor:strat:line:0', [[1, 9.0]])],
        }
        desk._push_strategy_cells(tab, info, page=page, defer_push=True)
        desk._flush_deferred_strategy_cells()
        patches = [p for p in _indicator_pushes(desk) if p.get('cell') == 1]
        assert len(patches) == 1, patches
        line = [item for item in patches[0].get('items') or []
                if str(item.get('key') or '') == 'editor:strat:line:0'][0]
        assert line.get('data') == [[1, 9.0]], line
    finally:
        desk.close()


def test_remove_overlay_clears_deferred_overlay_pending(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    try:
        tab = 'DCE.pp2701'
        page = f'chart:{tab}'
        info = desk.tabs[tab] = {
            'symbol': tab, 'cycle': 60, 'indicators': [],
            'layout': {'cols': 1, 'rows': 1,
                       'symbols': [tab],
                       'cells': [{'symbol': tab, 'indicators': []}]},
        }
        line = _line('editor:ov:line:0', [[1, 7.0]], source='editor:ov')
        record = {
            'name': 'ov', 'key': 'C:/tmp/ov.py|Ov',
            'path': 'C:/tmp/ov.py', 'symbol': tab, 'page_symbol': tab,
            'page': page, 'cycle': 60, 'items': [line],
            'groups': {tab: [line]}, 'params': {}, 'paramMeta': {},
        }
        desk._realtime_overlays = {page: [record]}
        info['_overlay_pending_push'] = True
        desk._overlay_deferred_pages = {page: (tab, info)}
        desk.pushes.clear()
        assert desk._remove_realtime_overlay(name=record['key']) is True
        assert not info.get('_overlay_pending_push')
        before = len(_indicator_pushes(desk))
        desk._flush_deferred_overlay_pushes()
        assert len(_indicator_pushes(desk)) == before
        keys = [str(item.get('key') or '')
                for p in _indicator_pushes(desk)
                for item in (p.get('items') or []) if isinstance(item, dict)]
        assert 'editor:ov:line:0' not in keys, keys
    finally:
        desk.close()
