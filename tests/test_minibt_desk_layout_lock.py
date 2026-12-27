"""A1：窗格锁定状态随布局 / 布局同步 / 布局应用持久化 ✓"""
from __future__ import annotations

import pandas as pd

from minibt.desk import user_prefs
from minibt.desk.app import Desk


class _Feed:
    kind = 'futures'
    api = None

    def __init__(self, frame):
        self._frame = frame

    def available(self):
        return True

    def klines(self, symbol, cycle, length):
        return self._frame


def _frame(n=30, base=9000.0):
    times = pd.date_range('2026-12-22 09:00', periods=n, freq='1min',
                          tz='UTC')
    return pd.DataFrame({
        'datetime': times, 'open': [base] * n, 'high': [base + 1] * n,
        'low': [base - 1] * n, 'close': [base] * n, 'volume': [1] * n,
    })


def _desk():
    frame = _frame()
    desk = Desk.__new__(Desk)
    desk.feeds = [_Feed(frame)]
    desk.tabs = {}
    desk.pushed = []
    desk.logs = []
    desk.push = lambda patch: desk.pushed.append(patch)
    desk.push_log = lambda text, level='info': desk.logs.append((level, text))
    desk.data_length = lambda: 500
    desk.futures = None
    return desk


def test_save_layout_persists_locked(tmp_path, monkeypatch):
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    record = user_prefs.save_layout(
        '锁定布局', 2, 1, 60,
        [{'symbol': 'DCE.pp2701', 'indicators': [], 'locked': True},
         {'symbol': 'DCE.l2701', 'indicators': [], 'locked': False}],
        key='kLock', scope='realtime')
    assert record['cells'][0]['locked'] is True
    assert 'locked' not in record['cells'][1]
    again = user_prefs.find_layout('kLock', scope='realtime')
    assert again['cells'][0]['locked'] is True
    assert not again['cells'][1].get('locked')


def test_layout_sync_stores_locked_per_cell(monkeypatch):
    monkeypatch.setattr('minibt.desk.user_prefs.find_layout',
                        lambda key, scope='realtime': None)
    desk = _desk()
    info = {'cycle': 60, 'layout': {'cols': 1, 'rows': 1,
                                    'symbols': ['DCE.pp2701'],
                                    'cells': [{'symbol': 'DCE.pp2701',
                                               'indicators': []}]}}
    desk.tabs['DCE.pp2701'] = info
    desk._resolve_tab_symbol = lambda symbol: symbol
    desk._page_info = lambda page, symbol: info
    desk._on_layout_sync({
        'symbol': 'DCE.pp2701', 'cols': 1, 'rows': 1,
        'symbols': ['DCE.pp2701'], 'cycles': [60], 'locked': [True],
    })
    layout = desk.tabs['DCE.pp2701']['layout']
    assert layout['cells'][0]['locked'] is True
    assert layout['locked'] == [True]


def test_layout_apply_pushes_cell_locked(monkeypatch):
    desk = _desk()
    info = {'cycle': 60, 'feed': desk.feeds[0],
            '_kline_bars_len': 30, '_kline_first_time': 111,
            '_ind_cache': {'sig': 'x'}, '_cell_state': {1: (1, 2, 3)},
            '_cell_ind_at': {1: 1.0}}
    desk.tabs['DCE.pp2701'] = info
    desk._push_cell_bars = lambda symbol, info: None
    desk._push_cell_indicators = lambda symbol, info: None
    desk._push_cell0_bars = lambda symbol, info: True
    desk.indicator_payload = lambda symbol: {'type': 'indicator'}
    monkeypatch.setattr('minibt.desk.user_prefs.find_layout',
                        lambda key, scope='realtime': {
                            'key': 'k1', 'name': '布局1', 'cols': 2,
                            'rows': 1, 'cycle': 60,
                            'cells': [
                                {'symbol': 'DCE.l2701', 'indicators': [],
                                 'locked': True},
                                {'symbol': 'DCE.pp2701', 'indicators': [],
                                 'locked': False},
                            ]})
    desk._on_layout_apply({'key': 'k1', 'symbol': 'DCE.pp2701'})
    layout_patch = next(patch for patch in desk.pushed
                        if patch.get('type') == 'layout')
    assert layout_patch['cellLocked'] == [True, False]
    cells = desk.tabs['DCE.pp2701']['layout']['cells']
    assert cells[0]['locked'] is True
    assert cells[1]['locked'] is False
