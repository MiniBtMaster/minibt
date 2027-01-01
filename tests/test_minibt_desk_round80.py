# coding: utf-8
"""第 80 轮回归：替换策略时清理旧延迟补丁，并清掉新策略不覆盖格的旧策略线 ✓"""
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


def _line(key, data, source='editor:new'):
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
    info['strategy'] = {'name': 'oldstrat'}
    info['strategy_contracts'] = [tab, cell1]
    info['strategy_groups'] = {
        cell1: [_line('editor:oldstrat:line:0', [[1, 1.0]],
                      source='editor:oldstrat')],
    }
    return tab, cell1, page, info


def _indicator_pushes(desk):
    return [p for p in desk.pushes
            if isinstance(p, dict) and p.get('type') == 'indicator']


def test_replace_strategy_clears_old_deferred_and_uncovered_cell_line(
        tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    try:
        tab, cell1, page, info = _page2(desk)
        old_cell_payload = {
            'type': 'indicator', 'symbol': tab, 'cell': 1, 'page': page,
            'strategy': 'oldstrat', 'strategyOnly': True,
            'items': [_line('editor:oldstrat:line:0', [[1, 1.0]],
                            source='editor:oldstrat')],
        }
        info['_cell_strategy'] = {1: True}
        info['_cell_strategy_pending'] = {1: old_cell_payload}
        info['_pending_strategy_payload'] = {
            'type': 'indicator', 'symbol': tab, 'page': page,
            'items': [_line('editor:oldstrat:line:0', [[1, 1.0]],
                            source='editor:oldstrat')],
        }

        class NewStrat:
            pass

        new_line = _line('editor:newstrat:line:0', [[1, 5.0]])
        item = {
            'symbol': tab, 'path': 'C:/tmp/newstrat.py', 'cls': NewStrat,
            'prepared': {'contracts': [tab]},
            'result': {
                'ok': True, 'name': 'newstrat',
                'items': [new_line], 'groups': {tab: [new_line]},
                'params': {}, 'paramMeta': {}, 'runner': None,
            },
            'payload': {'page': page}, 'live': False,
        }
        desk._apply_realtime_strategy_result(item)
        # 旧延迟载荷已清掉，末尾兜底不能把旧策略线推到 cell0 / cell1 ✓
        assert not info.get('_pending_strategy_payload')
        assert not info.get('_cell_strategy_pending')
        desk._flush_deferred_indicator_pushes()
        desk._flush_deferred_strategy_cells()
        all_keys = [str(it.get('key') or '')
                    for p in _indicator_pushes(desk)
                    for it in (p.get('items') or []) if isinstance(it, dict)]
        assert 'editor:oldstrat:line:0' not in all_keys, all_keys
        cell1_patches = [p for p in _indicator_pushes(desk)
                         if p.get('cell') == 1]
        assert cell1_patches, '新策略不覆盖 cell1 时必须推空策略补丁清线'
        last_c1 = cell1_patches[-1]
        assert last_c1.get('items') == [], last_c1
        assert last_c1.get('strategy') == 'newstrat', last_c1
        assert info.get('_cell_strategy', {}).get(1) is False
    finally:
        desk.close()


def test_replace_strategy_with_covering_cell_keeps_new_lines(
        tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    try:
        tab, cell1, page, info = _page2(desk)
        info['_cell_strategy'] = {1: True}
        info['_cell_strategy_pending'] = {1: {
            'type': 'indicator', 'symbol': tab, 'cell': 1, 'page': page,
            'strategy': 'oldstrat',
            'items': [_line('editor:oldstrat:line:0', [[1, 1.0]],
                            source='editor:oldstrat')],
        }}
        desk.pushes.clear()

        class NewStrat:
            pass

        c0_line = _line('editor:newstrat:line:0', [[1, 5.0]])
        c1_line = _line('editor:newstrat:line:1', [[1, 6.0]])
        item = {
            'symbol': tab, 'path': 'C:/tmp/newstrat.py', 'cls': NewStrat,
            'prepared': {'contracts': [tab, cell1]},
            'result': {
                'ok': True, 'name': 'newstrat',
                'items': [c0_line],
                'groups': {tab: [c0_line], cell1: [c1_line]},
                'params': {}, 'paramMeta': {}, 'runner': None,
            },
            'payload': {'page': page}, 'live': False,
        }
        desk._apply_realtime_strategy_result(item)
        desk._flush_deferred_indicator_pushes()
        desk._flush_deferred_strategy_cells()
        cell1_patches = [p for p in _indicator_pushes(desk)
                         if p.get('cell') == 1]
        assert cell1_patches, '新策略覆盖 cell1 时应推本格策略线'
        keys = [str(it.get('key') or '')
                for it in cell1_patches[-1].get('items') or []]
        assert 'editor:newstrat:line:1' in keys, keys
        assert 'editor:oldstrat:line:0' not in keys, keys
    finally:
        desk.close()
