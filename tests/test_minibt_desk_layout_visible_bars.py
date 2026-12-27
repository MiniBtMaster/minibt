# -*- coding: utf-8 -*-
"""布局里保存 / 下发「每格可视 K 线根数」✓

用户 2026-12-17 要求：
  「desk 保存布局中，请连布局中图表的可视范围也保存下来，是按 K 线根数，
   不是按时间…… 这个可视范围来决定下次打开图表时，加载的也是这个可视范围
   内 K 线的根数」
"""
from __future__ import annotations

import json

import pytest

from minibt.desk import user_prefs
from minibt.desk.app import Desk


def test_save_layout_keeps_visible_bars(tmp_path, monkeypatch):
    """save_layout：`visibleBars` 按根数落盘；0 / 空不写 ✓"""
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    record = user_prefs.save_layout(
        '布局T', 2, 1, 60,
        [{'symbol': 'DCE.pp2701', 'indicators': [], 'visibleBars': 300},
         {'symbol': 'DCE.l2701', 'indicators': [], 'visibleBars': 0}],
        key='kT', scope='realtime')
    cells = record['cells']
    assert cells[0]['visibleBars'] == 300
    assert 'visibleBars' not in cells[1]
    # 重新读盘也在（重启后还能恢复 ✓）
    again = user_prefs.find_layout('kT', scope='realtime')
    assert again['cells'][0]['visibleBars'] == 300


def test_save_layout_ignores_bad_visible_bars(tmp_path, monkeypatch):
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    record = user_prefs.save_layout(
        '布局T2', 1, 1, 60,
        [{'symbol': 'DCE.pp2701', 'indicators': [],
          'visibleBars': 'abc'}], key='kT2', scope='realtime')
    assert 'visibleBars' not in record['cells'][0]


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
    pd = pytest.importorskip('pandas')
    times = pd.date_range('2026-12-17 09:00', periods=n, freq='1min',
                          tz='UTC')
    return pd.DataFrame({
        'datetime': times, 'open': [base] * n, 'high': [base + 1] * n,
        'low': [base - 1] * n, 'close': [base] * n, 'volume': [1] * n,
    })


def _desk(frame):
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


def _layout_patch(desk):
    for patch in reversed(desk.pushed):
        if patch.get('type') == 'layout':
            return patch
    raise AssertionError('没有 layout 补丁：%r' % (desk.pushed,))


def test_layout_apply_pushes_visible_bars(monkeypatch):
    """应用布局 → layout 补丁带每格 visibleBars（前端按根数还原视窗 ✓）"""
    desk = _desk(_frame())
    desk.tabs['DCE.pp2701'] = {'cycle': 60}
    desk._push_cell0_bars = lambda symbol, info: True
    desk._push_cell_bars = lambda symbol, info: None
    desk._push_cell_indicators = lambda symbol, info: None
    desk.indicator_payload = lambda symbol: {'type': 'indicator'}
    monkeypatch.setattr(
        'minibt.desk.user_prefs.find_layout',
        lambda key, scope='realtime': {
            'key': 'k1', 'name': '布局1', 'cols': 2, 'rows': 1, 'cycle': 60,
            'cells': [
                {'symbol': 'DCE.pp2701', 'indicators': [],
                 'visibleBars': 300},
                {'symbol': 'DCE.l2701', 'indicators': [],
                 'visibleBars': 120},
            ]})
    desk._on_layout_apply({'key': 'k1', 'symbol': 'DCE.pp2701'})
    patch = _layout_patch(desk)
    assert patch.get('visibleBars') == [300, 120]
    # 也记进 tab 的每格信息里（再保存 / 切换时不丢 ✓）
    cells = desk.tabs['DCE.pp2701']['layout']['cells']
    assert cells[0].get('visibleBars') == 300
    assert cells[1].get('visibleBars') == 120
    json.dumps(patch, ensure_ascii=False)      # 必须能序列化 ✓


def test_layout_apply_without_visible_bars_pushes_zeros(monkeypatch):
    """老布局（没存 visibleBars）→ 全 0，前端不动视窗 ✓"""
    desk = _desk(_frame())
    desk.tabs['DCE.pp2701'] = {'cycle': 60}
    desk._push_cell0_bars = lambda symbol, info: True
    desk._push_cell_bars = lambda symbol, info: None
    desk._push_cell_indicators = lambda symbol, info: None
    desk.indicator_payload = lambda symbol: {'type': 'indicator'}
    monkeypatch.setattr(
        'minibt.desk.user_prefs.find_layout',
        lambda key, scope='realtime': {
            'key': 'k2', 'name': '老布局', 'cols': 1, 'rows': 1,
            'cycle': 60,
            'cells': [{'symbol': 'DCE.pp2701', 'indicators': []}]})
    desk._on_layout_apply({'key': 'k2', 'symbol': 'DCE.pp2701'})
    assert _layout_patch(desk).get('visibleBars') == [0]
