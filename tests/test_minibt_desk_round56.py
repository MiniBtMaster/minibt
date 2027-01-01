"""第 56 轮：同合约第 2 页换周期按页隔离 + `_cycle_wait` 看门狗页级化 ✓"""
from __future__ import annotations

import json
import time

import pandas as pd


def _frame(rows=120, base=100.0, symbol='SHFE.ag2612', placeholder=False):
    close = [float(base) + index * 0.05 for index in range(rows)]
    now_ns = int(time.time() * 1_000_000_000)
    start_ns = now_ns - rows * 60 * 1_000_000_000
    if placeholder:
        close = [float('nan')] * rows
        stamps = [0] * rows
    else:
        stamps = [start_ns + index * 60 * 1_000_000_000
                  for index in range(rows)]
    return pd.DataFrame({
        'datetime': stamps,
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

    def __init__(self, frames_by_key):
        self.frames_by_key = dict(frames_by_key)
        self.requests = []

    def available(self):
        return True

    def quotes(self, keys):
        return []

    def spec(self, symbol):
        return None

    def klines(self, symbol, cycle, length=500):
        self.requests.append((str(symbol), int(cycle)))
        frame = self.frames_by_key.get((str(symbol), int(cycle)))
        if callable(frame):
            return frame()
        return frame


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


def _prepare_two_pages(tmp_path, monkeypatch, frames_by_key):
    desk = _desk(tmp_path, monkeypatch)
    tab = 'SHFE.ag2612'
    feed = _Feed(frames_by_key)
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
    return desk, tab, feed, canonical, page2, page_key


def test_page2_cell_cycle_switch_does_not_touch_canonical(tmp_path, monkeypatch):
    """第 2 页格 2 切周期 → 只改第 2 页 layout，补丁带 `chart:X~2` ✓"""
    frames = {
        ('SHFE.au2612', 60): _frame(symbol='SHFE.au2612'),
        ('SHFE.ag2706', 60): _frame(symbol='SHFE.ag2706'),
        ('SHFE.ag2706', 300): _frame(symbol='SHFE.ag2706'),
    }
    desk, tab, feed, canonical, page2, page_key = _prepare_two_pages(
        tmp_path, monkeypatch, frames)
    try:
        ok = desk._on_set_cycle({
            'symbol': 'SHFE.ag2706', 'cycle': 300, 'cell': 1,
            'page': page_key,
        })
        assert ok is True
        # 第 2 页 layout 切到 300；规范页保持 60（以前会被写回规范页 ✗）
        assert (page2.get('layout') or {}).get('cycles') == [60, 300]
        assert (canonical.get('layout') or {}).get('cycles') == [60, 60]
        assert canonical.get('cycle') == 60
        patches = _patches(desk)
        klines = [p for p in patches
                  if p.get('type') == 'kline' and p.get('cell') == 1]
        assert klines and klines[-1].get('page') == page_key
        assert klines[-1].get('cycle') == 300
        # 不推广播 cycle 补丁（格 2 周期靠 kline.cycle + page 同步）
        cycles = [p for p in patches if p.get('type') == 'cycle']
        assert not cycles
        assert ('SHFE.ag2706', 300) in feed.requests
    finally:
        desk.close()


def test_page2_cycle_wait_watchdog_reverts_only_page2(tmp_path, monkeypatch):
    """第 2 页格 2 切周期等待超时 → 只退回第 2 页原周期，不碰规范页等待 ✓"""
    placeholder = _frame(symbol='SHFE.ag2706', placeholder=True)
    frames = {
        ('SHFE.au2612', 60): _frame(symbol='SHFE.au2612'),
        ('SHFE.ag2706', 60): _frame(symbol='SHFE.ag2706'),
        ('SHFE.ag2706', 300): placeholder,
    }
    desk, tab, feed, canonical, page2, page_key = _prepare_two_pages(
        tmp_path, monkeypatch, frames)
    try:
        ok = desk._on_set_cycle({
            'symbol': 'SHFE.ag2706', 'cycle': 300, 'cell': 1,
            'page': page_key,
        })
        assert ok is True
        assert (page2.get('layout') or {}).get('cycles') == [60, 300]
        assert isinstance(page2.get('_cycle_wait'), dict)
        # 规范页不能借到第 2 页的等待标记（`_cycle_wait` 已进 PAGE_KEYS）
        assert '_cycle_wait' not in canonical
        wait = page2.get('_cycle_wait')
        wait['at'] -= float(desk.CYCLE_WARMUP_SECONDS) + 1.0
        desk.sent.clear()
        # `_push_cell_bars_pages` 每拍会自动跑第 2 页看门狗 → 超时退回
        desk._push_cell_bars_pages(tab, canonical, {})
        assert (page2.get('layout') or {}).get('cycles') == [60, 60]
        assert '_cycle_wait' not in page2
        assert (canonical.get('layout') or {}).get('cycles') == [60, 60]
        reverts = [p for p in _patches(desk) if p.get('type') == 'cycle']
        assert reverts and reverts[-1].get('page') == page_key
        assert reverts[-1].get('cycle') == 60
        assert reverts[-1].get('cell') == 1
    finally:
        desk.close()


def test_frontend_cycle_patches_carry_and_honor_page():
    """前端：`set_cycle` 请求带 pageId；`cycle` 补丁按 page 只改目标页 ✓"""
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    app = (root / 'jslib' / 'src' / 'desk' / 'app.ts').read_text(
        encoding='utf-8')
    assert "this.send('set_cycle', {" in app
    send_block = app.split("this.send('set_cycle', {", 1)[1].split('}),', 1)[0]
    assert 'page: id' in send_block
    case_block = app.split("case 'cycle': {", 1)[1].split("case 'chart_type'", 1)[0]
    assert 'patch.page' in case_block
    assert 'page.adoptCellCycle(cell, cycle)' in case_block