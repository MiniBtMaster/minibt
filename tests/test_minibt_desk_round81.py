# coding: utf-8
"""第 81 轮回归：策略替换 / 删除入口的代际校验与旧结果丢弃 ✓"""
from __future__ import annotations

import types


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


def _page2(desk, name='oldstrat'):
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
    info['strategy'] = {'name': name}
    info['strategy_contracts'] = [tab, cell1]
    info['strategy_groups'] = {
        cell1: [_line(f'editor:{name}:line:0', [[1, 1.0]],
                      source=f'editor:{name}')],
    }
    return tab, cell1, page, info


def _indicator_pushes(desk):
    return [p for p in desk.pushes
            if isinstance(p, dict) and p.get('type') == 'indicator']


def _item(tab, page, name, lines, groups=None, job=0):
    return {
        'job': job, 'symbol': tab, 'path': f'C:/tmp/{name}.py',
        'cls': type('Strat', (), {}),
        'prepared': {'contracts': list((groups or {tab: lines}).keys())},
        'result': {
            'ok': True, 'name': name, 'items': list(lines),
            'groups': dict(groups or {tab: lines}),
            'params': {}, 'paramMeta': {}, 'runner': None,
        },
        'payload': {'page': page}, 'live': False,
    }


def test_add_strategy_to_chart_bumps_job_and_drops_inflight_result(
        tmp_path, monkeypatch):
    from minibt.desk import personal as _pi
    from minibt.desk import strategy_overlay as _overlay

    desk = _desk(tmp_path, monkeypatch)
    try:
        tab, cell1, page, info = _page2(desk)
        info['_strat_job'] = 7
        info['_cell_strategy'] = {1: True}
        old_line = _line('editor:oldstrat:line:0', [[1, 1.0]],
                         source='editor:oldstrat')
        info['_cell_strategy_pending'] = {1: {
            'type': 'indicator', 'symbol': tab, 'cell': 1, 'page': page,
            'strategy': 'oldstrat', 'items': [old_line],
        }}
        info['_pending_strategy_payload'] = {
            'type': 'indicator', 'symbol': tab, 'page': page,
            'items': [old_line],
        }
        strategy_file = tmp_path / 'newstrat.py'
        strategy_file.write_text('# fake strategy\n', encoding='utf-8')

        class NewStrat:
            pass

        new_line = _line('editor:newstrat:line:0', [[1, 5.0]],
                         source='editor:newstrat')
        prepared = {
            'ok': True, 'frame': [], 'frames': [(tab, [])],
            'symbol': tab, 'contracts': [tab],
        }
        monkeypatch.setattr(_pi, '_import_file', lambda path: types.SimpleNamespace())
        monkeypatch.setattr(_overlay, 'classes_of',
                            lambda module: {'strategy': [NewStrat]})
        monkeypatch.setattr(desk, '_strategy_live_context',
                            lambda cls, sym='': (False, None, None))
        monkeypatch.setattr(desk, '_prepare_realtime_strategy',
                            lambda *a, **k: prepared)
        monkeypatch.setattr(_overlay, 'run_overlay', lambda *a, **k: {
            'ok': True, 'name': 'newstrat', 'items': [new_line],
            'groups': {tab: [new_line]}, 'params': {}, 'paramMeta': {},
            'runner': None,
        })
        monkeypatch.setattr(_overlay, 'strategy_params_dict',
                            lambda *a, **k: {})
        monkeypatch.setattr(_overlay, 'strategy_param_meta',
                            lambda *a, **k: {})
        desk.pushes.clear()
        assert desk._add_strategy_to_chart(
            tab, str(strategy_file), [], 60, page=page) is True
        assert info.get('strategy', {}).get('name') == 'newstrat'
        assert info['_strat_job'] == 8
        assert not info.get('_pending_strategy_payload')
        assert not info.get('_cell_strategy_pending')
        desk._flush_deferred_indicator_pushes()
        desk._flush_deferred_strategy_cells()
        keys = [str(item.get('key') or '')
                for p in _indicator_pushes(desk)
                for item in (p.get('items') or []) if isinstance(item, dict)]
        assert 'editor:oldstrat:line:0' not in keys, keys
        cell1_patches = [p for p in _indicator_pushes(desk)
                         if p.get('cell') == 1]
        assert cell1_patches and cell1_patches[-1].get('items') == [], cell1_patches

        # 旧 job 的初始结果即使迟到，也不能覆盖新策略 / 重新推旧线 ✓
        desk.pushes.clear()
        stale = _item(tab, page, 'oldstrat', [old_line], job=7)
        desk._apply_realtime_strategy_result(stale)
        desk._strategy_results.append(stale)
        desk._drain_strategy_results()
        assert info.get('strategy', {}).get('name') == 'newstrat'
        keys = [str(item.get('key') or '')
                for p in _indicator_pushes(desk)
                for item in (p.get('items') or []) if isinstance(item, dict)]
        assert 'editor:oldstrat:line:0' not in keys, keys
    finally:
        desk.close()


def test_remove_strategy_invalidates_inflight_job(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    try:
        tab, _cell1, page, info = _page2(desk)
        info['_strat_job'] = 3
        old_line = _line('editor:oldstrat:line:0', [[1, 1.0]],
                         source='editor:oldstrat')
        stale = _item(tab, page, 'oldstrat', [old_line], job=3)
        assert desk._remove_strategy_of(tab, page=page) is True
        assert info['_strat_job'] == 4
        assert 'strategy' not in info and 'strategy_groups' not in info
        desk.pushes.clear()
        desk._strategy_results.append(stale)
        desk._drain_strategy_results()
        desk._flush_deferred_indicator_pushes()
        desk._flush_deferred_strategy_cells()
        assert 'strategy' not in info and 'strategy_groups' not in info
        keys = [str(item.get('key') or '')
                for p in _indicator_pushes(desk)
                for item in (p.get('items') or []) if isinstance(item, dict)]
        assert 'editor:oldstrat:line:0' not in keys, keys
    finally:
        desk.close()


def test_same_name_strategy_replace_drops_old_deferred_payload(
        tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    try:
        tab, cell1, page, info = _page2(desk, name='same')
        info['_strat_job'] = 5
        info['_cell_strategy'] = {1: True}
        old_line = _line('editor:same:line:0', [[1, 1.0]],
                         source='editor:same')
        info['_cell_strategy_pending'] = {1: {
            'type': 'indicator', 'symbol': tab, 'cell': 1, 'page': page,
            'strategy': 'same', 'items': [old_line],
        }}
        info['_pending_strategy_payload'] = {
            'type': 'indicator', 'symbol': tab, 'page': page,
            'items': [old_line],
        }
        new_line = _line('editor:same:line:0', [[1, 99.0]],
                         source='editor:same')
        item = _item(tab, page, 'same', [new_line], job=5)
        desk.pushes.clear()
        desk._apply_realtime_strategy_result(item)
        desk._flush_deferred_indicator_pushes()
        desk._flush_deferred_strategy_cells()
        patches = _indicator_pushes(desk)
        lines = [item for p in patches for item in (p.get('items') or [])
                 if isinstance(item, dict)
                 and str(item.get('key') or '') == 'editor:same:line:0']
        assert lines, patches
        assert any(line.get('data') == [[1, 99.0]] for line in lines), lines
        assert not any(line.get('data') == [[1, 1.0]] for line in lines), lines
        assert not info.get('_pending_strategy_payload')
        assert not info.get('_cell_strategy_pending')
        assert info.get('_cell_strategy', {}).get(1) is False
    finally:
        desk.close()
