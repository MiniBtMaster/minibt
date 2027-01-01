"""右侧栏「对象 / 数据」策略对象：后端策略行带 page / 开关，操作与策略管理联动 ✓"""
from __future__ import annotations


def _desk(tmp_path, monkeypatch):
    from minibt.desk import app as appmod, local_data, user_prefs
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    monkeypatch.setattr(local_data, 'STATE_FILE', str(tmp_path / 'state.json'))
    monkeypatch.setattr(local_data, 'FOLDERS_FILE',
                        str(tmp_path / 'folders.json'))
    desk = appmod.Desk(offline=True)
    desk.patches = []
    desk.push = lambda patch: desk.patches.append(patch)
    desk.log_to_stdout = False
    desk.log_to_ui = False
    return desk


def test_strategy_rows_carry_page_and_silent_open_flag(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    desk.tabs['SHFE.rb2610'] = {
        'strategy': {'name': 'S', 'path': 's.py'},
        'strategy_items': [{}, {}],
        'strategy_config': {'run_next': False},
    }
    rows = desk._strategy_manage_rows()
    row = next(r for r in rows if r['name'] == 'S')
    assert row['page'] == 'chart:SHFE.rb2610'
    assert row['run_next'] is False
    assert row['next_on_new_bar'] is True

    # 非规范页（同合约第二页）的页级策略也必须在列表里
    info2 = desk._page_info('chart:SHFE.rb2610~2', 'SHFE.rb2610')
    info2['strategy'] = {'name': 'Second', 'path': 'second.py'}
    info2['strategy_items'] = [{}]
    rows2 = desk._strategy_manage_rows()
    second = next(r for r in rows2 if r['name'] == 'Second')
    assert second['page'] == 'chart:SHFE.rb2610~2'

    # 静默同步（侧栏对象页）不弹策略管理窗；显式打开才弹
    desk._on_strategy_manage({'open': False})
    patch = desk.patches[-1]
    assert patch['type'] == 'strategy_manage'
    assert patch['open'] is False
    assert any(r['name'] == 'Second' for r in patch['rows'])
    desk._on_strategy_manage({})
    assert desk.patches[-1]['open'] is True


def test_sidebar_toggle_local_strategy_updates_record_and_runner(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)

    class _Runner:
        override = {}

    runner = _Runner()
    desk._local_strategies['local:1'] = {
        'name': 'test', 'path': 'test.py', 'symbol': 'l2609_60',
        'page': 'local:1', 'items': [{}], 'groups': {},
    }
    desk._local_runners = {'test': {'runner': runner, 'name': 'l2609_60'}}

    row = next(r for r in desk._strategy_manage_rows()
               if r.get('local') and r['name'] == 'test')
    assert row['page'] == 'local:1'
    assert row['key'] == 'local:1'
    assert row['next_on_new_bar'] is True and row['run_next'] is True

    desk._on_strategy_manage_update({
        'action': 'toggle', 'local': True, 'key': 'run_next',
        'row_key': row['key'], 'page': 'local:1', 'symbol': 'l2609_60',
        'cell': 0, 'value': False,
    })
    assert desk._local_strategies['local:1']['strategy_config']['run_next'] is False
    assert runner.override == {'run_next': False}
    updated = next(r for r in desk._strategy_manage_rows()
                   if r.get('local') and r['name'] == 'test')
    assert updated['run_next'] is False
    assert updated['next_on_new_bar'] is True
    # 静默回推 rows（不自动弹策略管理）
    last = desk.patches[-1]
    assert last['type'] == 'strategy_manage' and last['open'] is False

    # 侧栏删除 → 本地策略记录清空
    desk._on_strategy_manage_update({
        'action': 'delete', 'local': True, 'key': row['key'],
        'row_key': row['key'], 'page': 'local:1', 'symbol': 'l2609_60',
        'cell': 0,
    })
    assert 'local:1' not in desk._local_strategies


def test_sidebar_toggle_realtime_page_and_cell_strategy(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)

    class _Runner:
        override = {}

    runner = _Runner()
    desk.tabs['SHFE.ag2612'] = {
        'strategy': {'name': 'Pair', 'path': 'pair.py'},
        'strategy_items': [{}],
        'strategy_runner': runner,
        'layout': {
            'symbols': ['SHFE.ag2612', 'SHFE.au2612'],
            'cells': [
                {'symbol': 'SHFE.ag2612', 'indicators': []},
                {'symbol': 'SHFE.au2612', 'indicators': [],
                 'strategy': {'name': 'Cell2'}, 'strategy_items': [{}]},
            ],
        },
    }
    row = next(r for r in desk._strategy_manage_rows()
               if r['name'] == 'Pair')
    assert row['page'] == 'chart:SHFE.ag2612'
    desk._on_strategy_manage_update({
        'action': 'toggle', 'symbol': 'SHFE.ag2612', 'page': row['page'],
        'cell': 0, 'key': 'next_on_new_bar', 'value': False,
    })
    assert desk.tabs['SHFE.ag2612']['strategy_config']['next_on_new_bar'] is False
    assert runner.override == {'next_on_new_bar': False}

    cell2 = next(r for r in desk._strategy_manage_rows()
                 if r['name'] == 'Cell2')
    assert cell2['page'] == 'chart:SHFE.ag2612' and cell2['cell'] == 1
    desk._on_strategy_manage_update({
        'action': 'toggle', 'symbol': 'SHFE.au2612', 'page': row['page'],
        'cell': 1, 'key': 'run_next', 'value': False,
    })
    cell_info = desk.tabs['SHFE.ag2612']['layout']['cells'][1]
    assert cell_info['strategy_config']['run_next'] is False
    assert next(r for r in desk._strategy_manage_rows()
                if r['name'] == 'Cell2')['run_next'] is False

    # 按页删除第 1 格主策略（指标 / 布局保留）
    desk._on_strategy_manage_update({
        'action': 'delete', 'symbol': 'SHFE.ag2612', 'page': row['page'],
        'cell': 0, 'key': 'Pair', 'row_key': 'SHFE.ag2612',
    })
    assert not desk.tabs['SHFE.ag2612'].get('strategy')
    assert not [r for r in desk._strategy_manage_rows()
                if r['name'] == 'Pair']
