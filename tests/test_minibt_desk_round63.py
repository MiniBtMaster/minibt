# coding: utf-8
"""第 63 轮回归：
1. 非规范页（`chart:X~2`）单格（cell0）也要做页级 K 线 / 指标刷新，
   不能因为 `layout.symbols` 只有 1 个就跳过 → 第 2 页停在打开时快照。
2. 页级 `_kline_*` / `_last_frame` 状态写入第 2 页，不污染规范页。
3. 指标缓存绑定 cell0 实际合约（data_symbol），切格后旧合约缓存不复用。
"""
from __future__ import annotations

import json
import pytest


def _patches(desk):
    out = []
    for item in desk.sent:
        if isinstance(item, dict):
            out.append(item)
            continue
        text = str(item or '')
        prefix = 'window.__desk.applyPatch('
        if text.startswith(prefix) and text.endswith(');'):
            try:
                out.append(json.loads(text[len(prefix):-2]))
            except ValueError:
                continue
    return out


def _desk(tmp_path, monkeypatch):
    from minibt.desk import app as appmod, user_prefs

    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    desk = appmod.Desk(offline=True)
    desk.sent = []
    desk.sender = desk.sent.append
    desk._booted = True
    desk.log_to_stdout = False
    desk.log_to_ui = False
    return desk


def _frame(symbol: str, close: float, rows: int = 30):
    pd = pytest.importorskip('pandas')
    import numpy as np
    values = np.full(rows, close, dtype=float)
    return pd.DataFrame({
        'datetime': [(1_700_000_000 + i * 60) * 1_000_000_000
                     for i in range(rows)],
        'open': values, 'high': values + 1, 'low': values - 1,
        'close': values, 'volume': np.ones(rows),
        'symbol': symbol, 'duration': 60,
        'price_tick': 1.0, 'volume_multiple': 5,
    })


class _Feed:
    def __init__(self):
        self.close = {'DCE.l2701': 8000.0, 'DCE.l2705': 7893.0}
        self.calls: list[tuple[str, int, int]] = []

    def klines(self, symbol, cycle, length):
        self.calls.append((str(symbol), int(cycle), int(length)))
        return _frame(str(symbol), self.close.get(str(symbol), 7000.0))


def test_page2_single_cell0_refreshes_own_kline_and_state(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    tab = 'DCE.l2701'
    page = f'chart:{tab}~2'
    cell0 = 'DCE.l2705'
    feed = _Feed()
    info = {
        'cycle': 60,
        'feed': feed,
        'layout': {
            'cols': 1, 'rows': 1,
            'symbols': [tab], 'cells': [{'symbol': tab}],
        },
    }
    desk.tabs[tab] = info
    page_info = desk._page_info(page, tab)
    page_info['cycle'] = 300
    page_info['layout'] = {
        'cols': 1, 'rows': 1,
        'symbols': [cell0], 'cells': [{'symbol': cell0}],
    }
    desk.sent.clear()
    monkeypatch.setattr(
        desk, '_window_klines',
        lambda feed, sym, cyc, length, **kw: feed.klines(sym, cyc, length))

    desk._push_cell_bars_pages(tab, info, {})

    kline_patches = [p for p in _patches(desk)
                     if p.get('type') == 'kline']
    assert len(kline_patches) == 1
    patch = kline_patches[0]
    assert patch.get('page') == page
    assert patch.get('cell') == 0
    assert patch.get('replace') is True
    assert patch.get('cycle') == 300
    assert float(patch['bars'][-1]['close']) == 7893.0
    assert feed.calls == [(cell0, 300, desk.tab_length(page_info))]
    # 页级状态写在 page_info，不写到规范页
    assert int(page_info.get('_kline_bars_len')) == 30
    assert info.get('_kline_bars_len') is None
    assert desk._pages_of(tab) == [f'chart:{tab}', page]

    # 增量：价格变了但条数不变 → replace=False，仍只推本页 cell0
    feed.close[cell0] = 7900.0
    page_info['_kline_at'] = 0.0
    page_info['_kline_checked_at'] = 0.0
    desk.sent.clear()
    desk._push_cell_bars_pages(tab, info, {})
    kline_patches = [p for p in _patches(desk)
                     if p.get('type') == 'kline']
    assert len(kline_patches) == 1
    assert kline_patches[0].get('page') == page
    assert kline_patches[0].get('cell') == 0
    assert kline_patches[0].get('replace') is False
    assert float(kline_patches[0]['bars'][-1]['close']) == 7900.0


def test_page2_cell0_refresh_uses_page_frame_cycle_for_indicators(
        tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    tab = 'DCE.l2701'
    page = f'chart:{tab}~2'
    cell0 = 'DCE.l2705'
    feed = _Feed()
    info = {
        'cycle': 60,
        'feed': feed,
        'layout': {
            'cols': 1, 'rows': 1,
            'symbols': [tab], 'cells': [{'symbol': tab}],
        },
    }
    desk.tabs[tab] = info
    page_info = desk._page_info(page, tab)
    page_info['cycle'] = 300
    page_info['layout'] = {
        'cols': 1, 'rows': 1,
        'symbols': [cell0], 'cells': [{'symbol': cell0}],
    }
    page_info['indicators'] = [{'key': 'MACD', 'params': {}}]
    desk.sent.clear()
    seen: list[dict] = []

    def spy(symbol, pinfo, bars, frame, **kwargs):
        seen.append({
            'symbol': symbol, 'page': kwargs.get('_page'),
            'cycle': kwargs.get('frame_cycle'),
            'close': float(frame['close'].iloc[-1]),
        })

    monkeypatch.setattr(desk, '_refresh_indicators', spy)
    desk._push_cell_bars_pages(tab, info, {})
    assert seen == [{
        'symbol': tab, 'page': page, 'cycle': 300, 'close': 7893.0,
    }]