"""第 57 轮：第 2 页独有格合约的指标恢复归属（不再建幽灵 tab / 落错格）✓"""
from __future__ import annotations

import time

import pandas as pd


def _frame(symbol='DCE.pp2702', rows=160):
    close = [7000.0 + index * 0.05 for index in range(rows)]
    now_ns = int(time.time() * 1_000_000_000)
    start_ns = now_ns - rows * 60 * 1_000_000_000
    return pd.DataFrame({
        'datetime': [start_ns + index * 60 * 1_000_000_000
                     for index in range(rows)],
        'open': close, 'high': [value + 0.5 for value in close],
        'low': [value - 0.5 for value in close], 'close': close,
        'volume': [10.0] * rows, 'symbol': [symbol] * rows,
        'duration': [60] * rows, 'price_tick': [0.1] * rows,
        'volume_multiple': [15.0] * rows,
    })


def _desk(tmp_path, monkeypatch):
    from minibt.desk import app as appmod, local_data, user_prefs

    monkeypatch.setenv('MINIBT_DESK_INPROCESS', '1')
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    monkeypatch.setattr(local_data, 'STATE_FILE', str(tmp_path / 'state.json'))
    monkeypatch.setattr(local_data, 'FOLDERS_FILE',
                        str(tmp_path / 'folders.json'))
    desk = appmod.Desk(offline=True)
    desk.sent = []
    desk.sender = desk.sent.append
    desk.patch_sender = desk.sent.append
    desk._booted = True
    desk.log_to_stdout = False
    desk.log_to_ui = False
    return desk


class _Feed:
    kind = 'futures'
    api = None

    def available(self):
        return True

    def quotes(self, keys):
        return []

    def spec(self, symbol):
        return None

    def klines(self, symbol, cycle, length=500):
        return _frame(str(symbol))


def test_page2_cell_symbol_add_indicator_resolves_owner_tab(
        tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    try:
        tab = 'DCE.pp2701'
        cell1 = 'DCE.pp2702'
        page2 = f'chart:{tab}~2'
        feed = _Feed()
        desk.futures = feed
        desk.feeds = [feed]
        desk.offline = False
        desk.tabs[tab] = {
            'feed': feed, 'cycle': 60, 'indicators': [],
            'layout': {
                'cols': 1, 'rows': 1, 'symbols': [tab],
                'cells': [{'symbol': tab, 'indicators': []}],
            },
        }
        page_info = desk._page_info(page2, tab)
        page_info['layout'] = {
            'cols': 2, 'rows': 1, 'symbols': [tab, cell1],
            'cells': [
                {'symbol': tab, 'indicators': []},
                {'symbol': cell1, 'indicators': []},
            ],
        }
        desk.sent.clear()

        # `_resolve_tab_symbol` 要能扫到第 2 页布局里的独有格合约 ✓
        assert desk._resolve_tab_symbol(cell1) == tab
        assert cell1 not in desk.tabs

        # 第 2 页 cell1 恢复 MACD（前端传的是格子合约 + pageId）✓
        assert desk._on_add_indicator({
            'symbol': cell1, 'key': 'MACD', 'params': {},
            'cell': 1, 'page': page2, 'restore': True,
        }) is True
        # 不能建幽灵 tab；规范页布局不动；第 2 页 cell1 写入 MACD ✓
        assert cell1 not in desk.tabs, list(desk.tabs)
        cells = page_info['layout']['cells']
        assert [item['key'] for item in cells[1]['indicators']] == ['MACD']
        assert desk.tabs[tab]['layout']['cells'][0]['indicators'] == []
        patches = [p for p in desk.sent
                   if isinstance(p, dict) and p.get('type') == 'indicator']
        assert patches and patches[-1].get('page') == page2
        assert patches[-1].get('cell') == 1
    finally:
        desk.close()


def test_strategy_cells_skips_empty_cell_and_clears_once(tmp_path, monkeypatch):
    """第 57 轮：策略只在 cell0 时，cell1 不再每拍重复推一份完整指标补丁 ✓"""
    desk = _desk(tmp_path, monkeypatch)
    try:
        tab = 'DCE.pp2701'
        cell1 = 'DCE.pp2702'
        page2 = f'chart:{tab}~2'
        info = desk._page_info(page2, tab)
        info['layout'] = {
            'cols': 2, 'rows': 1, 'symbols': [tab, cell1],
            'cells': [
                {'symbol': tab, 'indicators': []},
                {'symbol': cell1, 'indicators': [{'key': 'MACD'}]},
            ],
        }
        info['strategy'] = {'name': 'Demo'}
        info['strategy_contracts'] = [tab]
        info['_cell_items'] = {1: [{'key': 'MACD_HIST', 'data': [[1, 2]]}]}
        desk.sent.clear()
        desk._push_strategy_cells(tab, info, groups={tab: []}, page=page2)
        assert not [p for p in desk.sent if isinstance(p, dict)]
        assert not info.get('_cell_strategy', {}).get(1)

        # 曾经有策略线（prev=True）→ 必须推一次空组清掉图例，然后恢复跳过 ✓
        info['_cell_strategy'][1] = True
        desk._push_strategy_cells(tab, info, groups={tab: []}, page=page2)
        patches = [p for p in desk.sent
                   if isinstance(p, dict) and p.get('type') == 'indicator']
        assert len(patches) == 1
        assert patches[0].get('cell') == 1
        assert patches[0].get('page') == page2
        assert not info['_cell_strategy'].get(1)
        desk.sent.clear()
        desk._push_strategy_cells(tab, info, groups={tab: []}, page=page2)
        assert not [p for p in desk.sent if isinstance(p, dict)]
    finally:
        desk.close()