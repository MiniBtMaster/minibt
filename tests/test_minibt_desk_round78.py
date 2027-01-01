# coding: utf-8
"""第 78 轮回归：策略 + 只读叠加同页同拍合并推送（不再各推一条 / 重复整推）✓"""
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


def _line(key, data, source='editor:ov'):
    return {
        'key': key, 'label': key, 'kind': 'line', 'overlay': True,
        'source': source, 'color': '#2196f3', 'data': list(data),
    }


def _patch(desk, **kwargs):
    return {**kwargs}


def test_deferred_overlay_update_waits_for_main_push_and_flushes_once(
        tmp_path, monkeypatch):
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
        runner = object()
        new_line = _line('editor:ov:line:0',
                         [[1_700_000_000, 11.0], [1_700_000_060, 12.0]])
        record = {
            'name': 'ov', 'key': 'C:/tmp/ov.py|Ov',
            'path': 'C:/tmp/ov.py', 'symbol': tab, 'page_symbol': tab,
            'page': page, 'cycle': 60, 'items': [new_line],
            'groups': {tab: [new_line]}, 'params': {}, 'paramMeta': {},
            'runner': runner, '_gen': 1, '_seq': 0,
            '_bar_key': None, '_at': 0.0,
        }
        desk._realtime_overlays = {page: [record]}
        desk._overlay_results = [{
            'kind': 'realtime_update', 'page': page, 'key': record['key'],
            'runner': runner, 'gen': 1, 'symbol': tab,
            'outcome': {'ok': True, 'result': {
                'items': [new_line], 'groups': {tab: [new_line]}}},
        }]
        desk._drain_strategy_results(_defer=True)
        assert info.get('_overlay_pending_push') is True, info
        assert not [p for p in desk.pushes
                    if isinstance(p, dict) and p.get('type') == 'indicator']
        desk._flush_deferred_overlay_pushes()
        assert not info.get('_overlay_pending_push')
        patches = [p for p in desk.pushes
                   if isinstance(p, dict) and p.get('type') == 'indicator']
        assert len(patches) == 1, patches
        keys = [str(item.get('key') or '')
                for item in patches[0].get('items') or []]
        assert 'editor:ov:line:0' in keys, keys
    finally:
        desk.close()


def test_deferred_strategy_cells_consumed_by_full_cell_push(
        tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    try:
        tab = 'DCE.pp2701'
        cell1 = 'DCE.pp2702'
        page = f'chart:{tab}~2'
        desk.tabs[tab] = {'symbol': tab, 'cycle': 60, 'indicators': []}
        page_info = desk._page_info(page, tab)
        page_info['cycle'] = 60
        page_info['layout'] = {
            'cols': 2, 'rows': 1,
            'symbols': [tab, cell1],
            'cells': [{'symbol': tab, 'indicators': []},
                      {'symbol': cell1, 'indicators': []}],
        }
        page_info['strategy'] = {'name': 'strat'}
        page_info['strategy_contracts'] = [tab, cell1]
        page_info['strategy_groups'] = {
            cell1: [_line('editor:strat:line:0', [[1, 2.0]],
                          source='editor:strat')],
        }
        desk._push_strategy_cells(tab, page_info, page=page, defer_push=True)
        assert not [p for p in desk.pushes
                    if isinstance(p, dict) and p.get('cell') == 1]
        assert 1 in (page_info.get('_cell_strategy_pending') or {})
        payload = _patch(
            desk, type='indicator', symbol=tab, page=page, cell=1,
            strategy='strat', overlays=[],
            items=[_line('editor:strat:line:0', [[1, 2.0]],
                         source='editor:strat')])
        desk._push_cell_indicator(page_info, 1, payload)
        desk._flush_deferred_strategy_cells()
        cell_patches = [p for p in desk.pushes
                        if isinstance(p, dict) and p.get('cell') == 1]
        assert len(cell_patches) == 1, cell_patches
        assert not (page_info.get('_cell_strategy_pending') or {})
    finally:
        desk.close()


def test_strategy_refresh_payload_uses_fresh_overlay_records(
        tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    try:
        tab = 'DCE.pp2701'
        page = f'chart:{tab}'
        info = desk._page_info(page, tab)
        info.update({
            'symbol': tab, 'cycle': 60, 'indicators': [],
            'layout': {'cols': 1, 'rows': 1,
                       'symbols': [tab],
                       'cells': [{'symbol': tab, 'indicators': []}]},
            'strategy': {'name': 'strat'},
            'strategy_contracts': [tab],
        })
        old_line = _line('editor:ov:line:0', [[1_700_000_000, 1.0]])
        new_line = _line('editor:ov:line:0',
                         [[1_700_000_000, 1.0], [1_700_000_060, 9.0]])
        macd_line = _line('MACD_DIF', [[1_700_000_000, 0.5]],
                          source='MACD')
        info['_ind_full_items'] = [old_line, macd_line]
        info['_ind_full_symbol'] = tab
        desk._realtime_overlays = {page: [{
            'name': 'ov', 'key': 'C:/tmp/ov.py|Ov',
            'path': 'C:/tmp/ov.py', 'symbol': tab, 'page_symbol': tab,
            'page': page, 'cycle': 60, 'items': [new_line],
            'groups': {tab: [new_line]}, 'params': {}, 'paramMeta': {},
        }]}
        strat_line = _line('editor:strat:line:0', [[1, 3.0]],
                           source='editor:strat')
        payload = desk._strategy_refresh_payload(
            tab, info, [strat_line], page=page)
        assert isinstance(payload, dict), payload
        fresh = [item for item in payload.get('items') or []
                 if str(item.get('key') or '') == 'editor:ov:line:0']
        assert fresh, payload.get('items')
        assert fresh[0].get('data') == new_line['data'], fresh[0]
    finally:
        desk.close()
