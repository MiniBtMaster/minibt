# coding: utf-8
"""第 76 轮回归：第 2 页左右多格各自只读叠加在策略刷新 / 窗口滑动中不被裁剪 ✓"""
from __future__ import annotations

import pytest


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


def _line(key, *, overlay=True, source='editor:ov', data=None, **extra):
    return {
        'key': key, 'label': key, 'kind': 'line',
        'overlay': overlay, 'source': source,
        'color': '#2196f3',
        'data': list(data if data is not None else [[1_700_000_000, 100.0]]),
        **extra,
    }


def _overlay_record(name='ov0', symbol='DCE.pp2701', key=None):
    line = {
        'key': f'editor:{name}:line:0', 'label': f'{name}.ma',
        'kind': 'line', 'overlay': True, 'color': '#ff9800',
        'data': [[1_700_000_000, 101.0], [1_700_000_060, 102.0]],
    }
    return {
        'name': name, 'key': key or f'C:/tmp/{name}.py|Ov{name}',
        'path': f'C:/tmp/{name}.py', 'symbol': symbol,
        'groups': {symbol: [line]}, 'items': [line],
        'params': {}, 'paramMeta': {},
    }


def _setup_page2(desk):
    tab = 'DCE.pp2701'
    cell1 = 'DCE.pp2702'
    page = f'chart:{tab}~2'
    info = desk.tabs[tab] = {
        'symbol': tab, 'cycle': 60, 'indicators': [],
        'layout': {'cols': 2, 'rows': 1,
                   'symbols': [tab, cell1],
                   'cells': [{'symbol': tab, 'indicators': []},
                             {'symbol': cell1, 'indicators': []}]},
        'strategy': {'name': 'strat'},
        'strategy_contracts': [tab, cell1],
        'strategy_groups': {},
    }
    page_info = desk._page_info(page, tab)
    page_info['cycle'] = 60
    page_info['layout'] = dict(info['layout'])
    page_info['indicators'] = []
    page_info['strategy'] = {'name': 'strat'}
    page_info['strategy_contracts'] = [tab, cell1]
    desk._realtime_overlays = {page: [
        _overlay_record('ov0', tab),
        _overlay_record('ov1', cell1),
    ]}
    return tab, cell1, page, info, page_info


def _patches(desk):
    return [row for row in desk.pushes if isinstance(row, dict)]


def test_push_strategy_cells_includes_cell_overlay_without_cell0_overlay(
        tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    try:
        tab, cell1, page, _info, page_info = _setup_page2(desk)
        page_info['strategy_groups'] = {
            cell1: [_line('editor:strat:line:0', source='editor:strat',
                          data=[[1_700_000_000, 100.0]])],
        }
        page_info['_cell_items'] = {1: [_line('MA:ma', source='MA')]}
        desk._push_strategy_cells(tab, page_info, page=page)
        patch = [row for row in _patches(desk)
                 if row.get('cell') == 1][-1]
        keys = [str(item.get('key')) for item in patch.get('items') or []]
        assert 'editor:ov1:line:0' in keys, \
            f'cell1 策略刷新不能丢掉本格只读叠加: {keys}'
        assert 'editor:ov0:line:0' not in keys, \
            f'cell1 不应混入 cell0 的只读叠加: {keys}'
        assert any(key.startswith('editor:strat:') for key in keys)
        assert any('ma' in key.lower() for key in keys)
        names = [str(item.get('name') or '')
                 for item in patch.get('overlays') or []]
        assert names == ['ov0', 'ov1']
    finally:
        desk.close()


def test_cell_overlay_not_duplicated_by_strategy_refresh_after_cached_indicators(
        tmp_path, monkeypatch):
    """同合约重复格：格指标缓存路径不能把叠加写进 `_cell_items` 再次拼出重复项。"""
    pd = pytest.importorskip('pandas')
    np = pytest.importorskip('numpy')
    desk = _desk(tmp_path, monkeypatch)
    try:
        tab = 'DCE.pp2701'
        cell = 'DCE.pp2702'
        page = f'chart:{tab}~2'
        rows = 40
        close = 100 + np.sin(np.arange(rows) / 7) * 2
        frame = pd.DataFrame({
            'datetime': [(1_700_000_000 + i * 60) * 10 ** 9
                         for i in range(rows)],
            'open': close, 'high': close + 1, 'low': close - 1,
            'close': close, 'volume': np.ones(rows), 'symbol': cell,
            'duration': 60, 'price_tick': 1.0, 'volume_multiple': 10,
        })

        class Feed:
            kind = 'futures'
            api = None

            def available(self):
                return True

            def quotes(self, keys):
                return []

            def spec(self, symbol):
                return None

            def klines(self, symbol, cycle, length=500):
                return frame

        feed = Feed()
        desk.feeds = [feed]
        desk.futures = feed
        layout = {'cols': 3, 'rows': 1,
                  'symbols': [tab, cell, cell],
                  'cells': [{'symbol': tab, 'indicators': []},
                            {'symbol': cell,
                             'indicators': [{'key': 'MA', 'params': {'length': 5}}]},
                            {'symbol': cell,
                             'indicators': [{'key': 'MA', 'params': {'length': 5}}]}]}
        desk.tabs[tab] = {'symbol': tab, 'cycle': 60, 'layout': layout}
        page_info = desk._page_info(page, tab)
        page_info['cycle'] = 60
        page_info['layout'] = layout
        page_info['indicators'] = []
        page_info['strategy'] = {}
        page_info['strategy_contracts'] = []
        desk._realtime_overlays = {page: [_overlay_record('ov1', cell)]}

        desk._push_cell_indicators(tab, page_info, page=page)
        patches = [p for p in _patches(desk) if p.get('cell') in (1, 2)]
        assert len(patches) == 2
        for patch in patches:
            keys = [str(item.get('key')) for item in patch.get('items') or []]
            assert keys.count('editor:ov1:line:0') == 1, \
                f'每个格的叠加只应出现一次: cell={patch.get("cell")} keys={keys}'
            assert any('ma' in key.lower() for key in keys)
        # 缓存基线只存指标线，策略刷新时再动态拼本格叠加，避免重复 ✓
        for index in (1, 2):
            cached = page_info.get('_cell_items', {}).get(index) or []
            assert not any(str(item.get('key') or '').startswith('editor:')
                           for item in cached), cached

        page_info['strategy'] = {'name': 'strat'}
        page_info['strategy_contracts'] = [tab, cell, cell]
        page_info['strategy_groups'] = {
            cell: [_line('editor:strat:line:0', source='editor:strat')],
        }
        desk.pushes.clear()
        desk._push_strategy_cells(tab, page_info, page=page)
        cell2_patch = [p for p in _patches(desk)
                       if p.get('cell') == 2][-1]
        keys = [str(item.get('key')) for item in cell2_patch.get('items') or []]
        assert keys.count('editor:ov1:line:0') == 1, keys
        assert any(key.startswith('editor:strat:') for key in keys)
    finally:
        desk.close()


def test_ind_last_patch_window_slide_keeps_cell0_strategy_and_overlay_keys(
        tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    try:
        def item(key, data, source):
            return {'key': key, 'label': key, 'kind': 'line', 'overlay': True,
                    'source': source, 'color': '#2196f3', 'data': data}

        old = [
            item('editor:strat:line:0',
                 [[100, 1.0], [160, 2.0], [220, 3.0]], 'editor:strat'),
            item('editor:ov0:line:0',
                 [[100, 1.0], [160, 2.0], [220, 3.0]], 'editor:ov0'),
            item('MA:ma',
                 [[100, 1.0], [160, 2.0], [220, 3.0]], 'MA'),
        ]
        new = [
            item('editor:strat:line:0',
                 [[160, 2.0], [220, 3.0], [280, 4.0]], 'editor:strat'),
            item('editor:ov0:line:0',
                 [[160, 2.0], [220, 3.0], [280, 4.0]], 'editor:ov0'),
            item('MA:ma',
                 [[160, 2.01], [220, 3.01], [280, 4.01]], 'MA'),
        ]
        patch = desk._ind_last_patch(old, {
            'type': 'indicator', 'symbol': 'DCE.pp2701', 'page': 'chart:DCE.pp2701~2',
            'strategy': 'strat', 'items': new,
        })
        assert patch is not None and patch.get('mode') == 'last'
        rows = {row['key']: row for row in patch.get('items') or []}
        assert 'editor:strat:line:0' in rows
        assert 'editor:ov0:line:0' in rows
        assert 'MA:ma' in rows
        assert rows['editor:strat:line:0'].get('dropBefore') == 160
        assert rows['editor:ov0:line:0'].get('dropBefore') == 160
    finally:
        desk.close()
