# -*- coding: utf-8 -*-
"""布局里存的是「线条 key」→ 应用布局时要还原成目录 key ✓

用户 2026-12-17：加载 布局1（4×2，8 格）→ 每格都只有 K 线、没有指标。
原因：布局 cells 里存的是**逐线条**的 key（`tqta_BOLL:mid` / `KDJ_K`），
实时路径直接拿去算指标 → 未知 key → 一条线都算不出来。

修法：
* `_builtin_line_key`：内置 6 个的线 key（`KDJ_K` / `MA20` / `RSI14`…）
  → 目录 key（`KDJ` / `MA` / `RSI`），能带出 `length` 的带上；
* `_base_indicator_entries` 里用它（本地 / 实时两条路径共用）；
* `_on_layout_apply`（实时）每格指标先过一遍 `_base_indicator_entries`。
"""
from __future__ import annotations

import types

from minibt.desk import indicators as _ind
from minibt.desk.app import Desk

KNOWN = {entry['key'] for entry in _ind.CATALOG}


def test_builtin_line_key_maps_line_to_catalog():
    assert Desk._builtin_line_key('KDJ_K', KNOWN) == ('KDJ', {})
    assert Desk._builtin_line_key('KDJ_J', KNOWN) == ('KDJ', {})
    assert Desk._builtin_line_key('MACD_DIF', KNOWN) == ('MACD', {})
    assert Desk._builtin_line_key('MA20', KNOWN) == ('MA', {'length': 20})
    assert Desk._builtin_line_key('MA5', KNOWN) == ('MA', {'length': 5})
    assert Desk._builtin_line_key('RSI14', KNOWN) == ('RSI', {'length': 14})
    assert Desk._builtin_line_key('EMA12', KNOWN) == ('EMA', {'length': 12})
    assert Desk._builtin_line_key('BOLL20UP', KNOWN) == ('BOLL',
                                                         {'length': 20})
    assert Desk._builtin_line_key('BOLL20DN', KNOWN) == ('BOLL',
                                                         {'length': 20})


def test_builtin_line_key_keeps_other_keys():
    for raw in ('KDJ', 'MACD', 'BOLL', 'tqta_BOLL', 'pta_sma', 'KDJX',
                'MACross', 'tv:EnvelopeRSISignals', 'pi:cat/file'):
        assert Desk._builtin_line_key(raw, KNOWN) == ('', {}), raw


def test_base_indicator_entries_collapses_lines():
    entries = [
        {'key': 'tqta_BOLL:mid', 'params': {'n': 26, 'p': 2}},
        {'key': 'tqta_BOLL:top', 'params': {'n': 26, 'p': 2}},
        {'key': 'tqta_BOLL:bottom', 'params': {'n': 26, 'p': 2}},
        {'key': 'KDJ_K', 'params': {}},
        {'key': 'KDJ_D', 'params': {}},
        {'key': 'KDJ_J', 'params': {}},
        {'key': 'tv:EnvelopeRSISignals:basis', 'params': {'rsi_length': 8}},
        {'key': 'tv:EnvelopeRSISignals:upper', 'params': {'rsi_length': 8}},
        {'key': 'editor:MyStrat'},
    ]
    got = [row['key'] for row in Desk._base_indicator_entries(entries)]
    assert got == ['tqta_BOLL', 'KDJ', 'tv:EnvelopeRSISignals'], got
    first = Desk._base_indicator_entries(entries)[0]
    assert first['params'] == {'n': 26, 'p': 2}


def _desk():
    desk = Desk.__new__(Desk)
    desk.tabs = {}
    desk.pushed = []
    desk.logs = []
    desk.push = lambda patch: desk.pushed.append(patch)
    desk.push_log = lambda text, level='info': desk.logs.append((level, text))
    desk.data_length = lambda: 500
    desk.feeds = []
    desk.futures = None
    return desk


def test_layout_apply_normalizes_line_keys(monkeypatch):
    """应用布局 → 每格指标是目录 key，不再是 `tqta_BOLL:mid` / `KDJ_K` ✓"""
    desk = _desk()
    info = {'cycle': 60, 'layout': {'cols': 1, 'rows': 1,
                                    'symbols': ['DCE.v2701'],
                                    'cells': [{'symbol': 'DCE.v2701',
                                               'indicators': []}]}}
    desk.tabs['DCE.v2701'] = info
    desk._push_cell0_bars = lambda symbol, info: True
    desk._push_cell_bars = lambda symbol, info: None
    desk._push_cell_indicators = lambda symbol, info: None
    desk.indicator_payload = lambda symbol: {'type': 'indicator'}
    monkeypatch.setattr(
        'minibt.desk.user_prefs.find_layout',
        lambda key, scope='realtime': {
            'key': 'k1', 'name': '布局1', 'cols': 4, 'rows': 2, 'cycle': 120,
            'cells': [
                {'symbol': 'DCE.pp2701', 'indicators': []},
                {'symbol': 'DCE.v2701', 'indicators': [
                    {'key': 'tqta_BOLL:mid', 'params': {'n': 26, 'p': 2}},
                    {'key': 'tqta_BOLL:top', 'params': {'n': 26, 'p': 2}},
                    {'key': 'tqta_BOLL:bottom', 'params': {'n': 26, 'p': 2}},
                ]},
                {'symbol': 'DCE.v2701', 'indicators': [
                    {'key': 'KDJ_K'}, {'key': 'KDJ_D'}, {'key': 'KDJ_J'},
                ]},
            ]})
    desk._on_layout_apply({'key': 'k1', 'symbol': 'DCE.v2701'})
    cells = desk.tabs['DCE.v2701']['layout']['cells']
    assert [row['key'] for row in cells[1]['indicators']] == ['tqta_BOLL']
    assert cells[1]['indicators'][0]['params'] == {'n': 26, 'p': 2}
    assert [row['key'] for row in cells[2]['indicators']] == ['KDJ']
