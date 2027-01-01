"""第 55 轮：同合约第 2 页多格（cell 1..N）逐拍刷新 + 页标签/尾增量回归 ✓"""
from __future__ import annotations

import json
import time

import pandas as pd


def _frame(rows=120, base=100.0, symbol='SHFE.ag2612'):
    close = [float(base) + index * 0.05 for index in range(rows)]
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


def _patches(desk):
    out = []
    for item in desk.sent:
        if isinstance(item, dict):
            out.append(item)
            continue
        text = str(item)
        if text.startswith('window.__desk.applyPatch('):
            out.append(json.loads(text[len('window.__desk.applyPatch('):-2]))
    return out


class _Feed:
    kind = 'futures'
    api = None

    def __init__(self, frames):
        self.frames = dict(frames)

    def available(self):
        return True

    def quotes(self, keys):
        return []

    def spec(self, symbol):
        return None

    def klines(self, symbol, cycle, length=500):
        return self.frames.get(str(symbol))


def _layout(cell1_symbol):
    return {
        'cols': 2, 'rows': 1,
        'symbols': ['SHFE.ag2612', cell1_symbol],
        'cycles': [60, 60],
        'cells': [
            {'symbol': 'SHFE.ag2612', 'indicators': []},
            {'symbol': cell1_symbol,
             'indicators': [{'key': 'MA', 'params': {}}]},
        ],
    }


def test_page2_multi_cell_bars_and_indicators_fanout(tmp_path, monkeypatch):
    """`_push_cell_bars_pages` 把第 2 页多格的 K 线 + 指标按本页 `page` 推送，
    并且第 2 页同根 K 线尾增量也带 `chart:X~2`，不污染规范页缓存 ✓"""
    desk = _desk(tmp_path, monkeypatch)
    try:
        tab = 'SHFE.ag2612'
        f_au = _frame(base=200.0, symbol='SHFE.au2612')
        f_ag2 = _frame(base=300.0, symbol='SHFE.ag2706')
        feed = _Feed({'SHFE.au2612': f_au, 'SHFE.ag2706': f_ag2})
        desk.futures = feed
        desk.feeds = [feed]
        desk.offline = False

        canonical = desk.tabs.setdefault(tab, {})
        canonical.update({
            'cycle': 60, 'feed': feed, 'indicators': [],
            'layout': _layout('SHFE.au2612'),
        })
        page_key = f'chart:{tab}~2'
        page2 = desk._page_info(page_key, tab)
        page2.update({
            'cycle': 60, 'feed': feed, 'indicators': [],
            'layout': _layout('SHFE.ag2706'),
        })

        desk._push_cell_bars_pages(tab, canonical, {})
        first = _patches(desk)
        for page in (f'chart:{tab}', page_key):
            kline = [p for p in first
                     if p.get('page') == page and p.get('type') == 'kline'
                     and p.get('cell') == 1]
            indicator = [p for p in first
                         if p.get('page') == page
                         and p.get('type') == 'indicator'
                         and p.get('cell') == 1]
            assert kline, f'缺少 {page} cell1 K 线补丁'
            assert indicator, f'缺少 {page} cell1 指标补丁'
            assert kline[-1].get('symbol') == tab
        # 两页的格级缓存是独立 dict，cell1 的 symbol 各自不同 ✓
        assert page2['_cell_state'] is not canonical['_cell_state']
        assert page2['_cell_items'] is not canonical['_cell_items']
        assert page2['_cell_state'][1] != canonical['_cell_state'][1]
        assert str(page2['_cell_items'][1][0]['key']).startswith('MA')

        # 只让第 2 页格 2 的同一根 K 线尾价变化 → 只推第 2 页尾增量 ✓
        changed = f_ag2.copy()
        changed.loc[changed.index[-1], 'close'] += 0.5
        changed.loc[changed.index[-1], 'high'] += 0.5
        feed.frames['SHFE.ag2706'] = changed
        page2.setdefault('_cell_ind_at', {})[1] = 0.0
        desk.sent.clear()
        desk._push_cell_bars_pages(tab, canonical, {})
        second = _patches(desk)
        p2_ind = [p for p in second
                  if p.get('page') == page_key
                  and p.get('type') == 'indicator'
                  and p.get('cell') == 1]
        assert p2_ind, second
        tail = p2_ind[-1]
        assert tail.get('mode') == 'last', tail
        assert tail.get('symbol') == tab and tail.get('cycle') == 60
        assert all(len(item.get('data') or []) == 1
                   for item in tail.get('items') or [])
        # 规范页格 2 数据没变 → 不该收到 kline 补丁，也不收到指标补丁 ✓
        assert not any(p.get('page') == f'chart:{tab}'
                       and p.get('type') == 'kline' for p in second)
    finally:
        desk.close()


def test_page2_single_cell_skipped_by_cell_fanout(tmp_path, monkeypatch):
    """第 2 页只有 1 格时不需要 cell 1..N 扇出（cell0 走 _refresh_indicators）✓"""
    desk = _desk(tmp_path, monkeypatch)
    try:
        tab = 'SHFE.ag2612'
        feed = _Feed({'SHFE.au2612': _frame(base=200.0,
                                           symbol='SHFE.au2612')})
        desk.futures = feed
        desk.feeds = [feed]
        canonical = desk.tabs.setdefault(tab, {})
        canonical.update({'cycle': 60, 'feed': feed, 'indicators': [],
                          'layout': _layout('SHFE.au2612')})
        page2 = desk._page_info(f'chart:{tab}~2', tab)
        page2.update({'cycle': 60, 'feed': feed, 'indicators': [],
                      'layout': {'cols': 1, 'rows': 1,
                                 'symbols': [tab],
                                 'cells': [{'symbol': tab,
                                            'indicators': []}]}})
        calls = []
        original = desk._push_cell_bars

        def spy(symbol, info, frame_cache=None, page=''):
            calls.append(str(page or f'chart:{symbol}'))
            return original(symbol, info, frame_cache, page=page)

        monkeypatch.setattr(desk, '_push_cell_bars', spy)
        desk._push_cell_bars_pages(tab, canonical, {})
        assert calls == [f'chart:{tab}'], calls
    finally:
        desk.close()