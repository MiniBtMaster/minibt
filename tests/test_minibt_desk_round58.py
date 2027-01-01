"""第 58 轮：按格判断策略线 → 第 2 页无策略格恢复 tail 增量 ✓"""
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


def _setup(tmp_path, monkeypatch):
    tab = 'SHFE.ag2612'
    f_au = _frame(base=200.0, symbol='SHFE.au2612')
    f_ag2 = _frame(base=300.0, symbol='SHFE.ag2706')
    feed = _Feed({'SHFE.au2612': f_au, 'SHFE.ag2706': f_ag2})
    desk = _desk(tmp_path, monkeypatch)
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
        # 第 2 页有策略，但策略合约数只有 1（只跑 cell0 主合约）
        'strategy': {'name': 'ProbePage2'},
        'strategy_contracts': [tab],
        'strategy_groups': {tab: [
            {'key': 'editor:p2_demo', 'kind': 'line',
             'data': [[1, 10], [2, 20]]}]},
    })
    return desk, tab, feed, f_ag2, canonical, page2, page_key


def test_page2_cell_without_strategy_uses_tail_increment(tmp_path, monkeypatch):
    desk, tab, feed, f_ag2, canonical, page2, page_key = _setup(
        tmp_path, monkeypatch)
    try:
        # 页面有策略，但 cell1 是另一合约且 strategy_contracts 只有 1 个 →
        # 该格没有策略线 ✓
        assert desk._cell_has_strategy(
            page2, 1, 'SHFE.ag2706', tab) is False
        # 同一合约重复格保持旧行为（有策略页面时仍整推）✓
        assert desk._cell_has_strategy(
            page2, 1, tab, tab) is True

        desk._push_cell_bars_pages(tab, canonical, {})
        first = [p for p in _patches(desk)
                 if p.get('page') == page_key
                 and p.get('type') == 'indicator' and p.get('cell') == 1]
        assert first and first[-1].get('mode') != 'last', first[-1]

        # 同一根 K 线尾价变化 → 第 58 轮后 cell1 应走 tail 增量（mode=last）✓
        changed = f_ag2.copy()
        changed.loc[changed.index[-1], 'close'] += 0.5
        changed.loc[changed.index[-1], 'high'] += 0.5
        feed.frames['SHFE.ag2706'] = changed
        page2.setdefault('_cell_ind_at', {})[1] = 0.0
        desk.sent.clear()
        desk._push_cell_bars_pages(tab, canonical, {})
        second = [p for p in _patches(desk)
                  if p.get('page') == page_key
                  and p.get('type') == 'indicator' and p.get('cell') == 1]
        assert second, desk.sent
        tail = second[-1]
        assert tail.get('mode') == 'last', tail
        assert tail.get('strategy') == ''
        assert all(len(item.get('data') or []) == 1
                   for item in tail.get('items') or [])
    finally:
        desk.close()


def test_page2_cell_with_strategy_lines_keeps_full_push(tmp_path, monkeypatch):
    desk, tab, feed, f_ag2, canonical, page2, page_key = _setup(
        tmp_path, monkeypatch)
    try:
        # 策略扩展到 cell1 合约 → 该格真有策略线 → 不允许 tail 压缩 ✓
        page2['strategy_contracts'] = [tab, 'SHFE.ag2706']
        page2['strategy_groups'] = {
            'SHFE.ag2706': [
                {'key': 'editor:p2_cell1', 'kind': 'line',
                 'data': [[1, 10], [2, 20]]}],
        }
        assert desk._cell_has_strategy(
            page2, 1, 'SHFE.ag2706', tab) is True

        desk._push_cell_bars_pages(tab, canonical, {})
        changed = f_ag2.copy()
        changed.loc[changed.index[-1], 'close'] += 0.5
        changed.loc[changed.index[-1], 'high'] += 0.5
        feed.frames['SHFE.ag2706'] = changed
        page2.setdefault('_cell_ind_at', {})[1] = 0.0
        desk.sent.clear()
        desk._push_cell_bars_pages(tab, canonical, {})
        second = [p for p in _patches(desk)
                  if p.get('page') == page_key
                  and p.get('type') == 'indicator' and p.get('cell') == 1]
        assert second, desk.sent
        full = second[-1]
        assert full.get('mode') != 'last', full
        keys = [str(item.get('key') or '') for item in full.get('items') or []]
        assert any(key.startswith('editor:') for key in keys), keys
        assert full.get('strategy') == 'ProbePage2'
    finally:
        desk.close()