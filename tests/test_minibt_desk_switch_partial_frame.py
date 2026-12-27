"""切换合约时天勤首拍占位表（只有 2 根有效 K 线）不能当全量推给前端 ✓

用户 2026-12-16 实测：多布局格 4 用键盘精灵切到 I2701，先正常全图 →
瞬间变成只有 2 根 K 线 → 过一会才恢复。原因：
1. `_switch_layout_cell` 没清该格旧 `_cell_state` / `_cell_frames`，下一拍
   `_push_cell_bars` 拿旧合约指纹比较可能只推最后 2 根或错位；
2. 天勤新合约 `get_kline_serial` 首拍是定长占位表（有效行只有 2 根），
   直接 `bars_from_frame` + full replace 会推 2 根清掉正常图；
3. 多布局格周期用了页面周期而不是该格 `layout.cycles[cell]`。
"""
from __future__ import annotations

import os

import pandas as pd
import pytest

os.environ.setdefault('MINIBT_DESK_NO_INDEX', '1')


def _complete_frame(rows: int = 100, start_ts: int = 1_700_000_000,
                    cycle: int = 120) -> pd.DataFrame:
    stamps = [start_ts + i * cycle for i in range(rows)]
    close = [100.0 + i * 0.1 for i in range(rows)]
    return pd.DataFrame({
        'datetime': pd.to_datetime(stamps, unit='s'),
        'open': close, 'high': [v + 1 for v in close],
        'low': [v - 1 for v in close], 'close': close,
        'volume': [10.0] * rows,
        'volume_multiple': [10.0] * rows,
    })


def _incomplete_frame(rows: int = 1000) -> pd.DataFrame:
    """天勤占位表：固定长度，只有尾部 2 根有效 K 线，其余 datetime=0/NaN ✓"""
    stamps = [0] * (rows - 2) + [1_700_500_000, 1_700_500_120]
    close = [None] * (rows - 2) + [655.5, 656.0]
    return pd.DataFrame({
        'datetime': pd.to_datetime(stamps, unit='s'),
        'open': close, 'high': close, 'low': close, 'close': close,
        'volume': [None] * (rows - 2) + [14.0, 1.0],
        'volume_multiple': [60.0] * rows,
    })


class _Feed:
    kind = 'futures'
    api = None

    def __init__(self, frames):
        self.frames = frames
        self.calls: list[tuple[str, int, int]] = []
        self.i = 0

    def available(self):
        return True

    def klines(self, symbol, cycle, length=500):
        self.calls.append((symbol, int(cycle), int(length)))
        frame = self.frames[min(self.i, len(self.frames) - 1)]
        self.i += 1
        return frame

    def spec(self, symbol):
        return None


def _desk(feed):
    from minibt.desk.app import Desk

    desk = Desk.__new__(Desk)
    desk.feeds = [feed]
    desk.tabs = {}
    desk.pushed = []
    desk.push = lambda patch: desk.pushed.append(patch)
    desk.push_log = lambda *a, **k: None
    desk.data_length = lambda: 1000
    desk.tab_length = lambda info=None: 1000
    desk._cell_trade_at = 1e18
    desk._chart_update_interval_ms = lambda: 1000
    desk._name_of = lambda symbol: symbol.split('.')[-1]
    desk.position_payload = lambda symbol, feed=None: {
        'type': 'position', 'symbol': symbol}
    desk.orders_payload = lambda symbol: {'type': 'orders', 'symbol': symbol}
    desk._cell_indicator_payload = lambda *a, **k: {
        'type': 'indicator', 'items': []}
    return desk


def test_frame_looks_incomplete_detects_tqsdk_placeholder():
    from minibt.desk.kline_utils import frame_looks_incomplete

    assert frame_looks_incomplete(_incomplete_frame()) is True
    assert frame_looks_incomplete(_complete_frame()) is False
    assert frame_looks_incomplete(None) is False


def test_switch_layout_cell_ignores_partial_frame_then_pushes_full():
    feed = _Feed([_incomplete_frame(), _complete_frame()])
    desk = _desk(feed)
    tab = 'SHFE.rb2610'
    desk.tabs[tab] = {
        'cycle': 60,
        'layout': {
            'cols': 2, 'rows': 1,
            'symbols': [tab, 'SHFE.pvc2701'],
            'cycles': [60, 300],
            'cells': [
                {'symbol': tab, 'indicators': []},
                {'symbol': 'SHFE.pvc2701', 'indicators': []},
            ],
        },
        '_cell_state': {1: (1000, 1, 2, 1.0, 2.0, 0.5)},
        '_cell_frames': {1: ('SHFE.pvc2701', 300, _complete_frame())},
    }
    desk._switch_layout_cell(
        tab, 'SHFE.i2701', 1, 'I2701',
        symbols=[tab, 'SHFE.pvc2701'], cols=2)

    # 用格 2 自己的周期 300（不是页面周期 60）
    assert feed.calls[0][1] == 300
    # 占位表只有 2 根有效 → 不推 K 线（不闪 2 根）
    assert not [p for p in desk.pushed
                if p.get('type') == 'kline' and p.get('cell') == 1]
    info = desk.tabs[tab]
    # 旧格指纹 / 缓存已清掉，并记录占位等待时间
    assert 1 not in (info.get('_cell_state') or {})
    assert 1 not in (info.get('_cell_frames') or {})

    # 下一拍历史下载完成（100 根有效）→ `_push_cell_bars` 全量推
    desk._push_cell_bars(tab, info)
    klines = [p for p in desk.pushed
              if p.get('type') == 'kline' and p.get('cell') == 1]
    assert klines and klines[-1]['replace'] is True
    assert len(klines[-1]['bars']) == 100
    # 指纹已按新合约记录；下一拍相同数据不重复推（不会切回 2 根）
    desk.pushed.clear()
    desk._push_cell_bars(tab, info)
    assert not [p for p in desk.pushed
                if p.get('type') == 'kline' and p.get('cell') == 1]


def _single_desk(feed):
    desk = _desk(feed)
    desk.offline = False
    desk.book_payload = lambda symbol, feed=None: {
        'type': 'book', 'symbol': symbol}
    desk._account_patch = lambda symbol: {'type': 'account'}
    desk._auto_account_for_symbol = lambda symbol: None
    desk._on_alerts = lambda payload=None: None
    desk.indicator_payload = lambda symbol: {
        'type': 'indicator', 'symbol': symbol, 'items': []}
    desk._account_keys = {}
    desk.last_symbol = ''
    desk.replay_symbols = set()
    desk._book_focus = {}
    return desk


def test_single_chart_switch_skips_partial_frame():
    feed = _Feed([_incomplete_frame()])
    desk = _single_desk(feed)
    desk.tabs['SHFE.rb2610'] = {'cycle': 120, 'feed': feed, 'indicators': []}
    desk._on_switch_symbol({'from': 'SHFE.rb2610', 'to': 'SHFE.i2701'})
    klines = [p for p in desk.pushed if p.get('type') == 'kline']
    assert klines and klines[-1]['symbol'] == 'SHFE.i2701'
    assert klines[-1]['bars'] == []
    assert desk.tabs['SHFE.i2701'].get('_kline_bars_len') is None


def test_single_chart_switch_pushes_complete_frame():
    feed = _Feed([_complete_frame()])
    desk = _single_desk(feed)
    desk.tabs['SHFE.rb2610'] = {'cycle': 120, 'feed': feed, 'indicators': []}
    desk._on_switch_symbol({'from': 'SHFE.rb2610', 'to': 'SHFE.i2701'})
    klines = [p for p in desk.pushed if p.get('type') == 'kline']
    assert klines and len(klines[-1]['bars']) == 100


def test_layout_sync_pushes_each_cell_own_symbol_and_cycle():
    """重启恢复布局：layout_sync 每格按自己的合约 + 周期推 K 线（不能全 PP2701）✓"""
    class _BySymbolFeed(_Feed):
        def klines(self, symbol, cycle, length=500):
            self.calls.append((symbol, int(cycle), int(length)))
            base = {'SHFE.rb2610': 1000.0, 'DCE.pp2701': 7000.0,
                    'DCE.l2701': 8000.0, 'SHFE.ag2701': 9000.0}[symbol]
            frame = _complete_frame(rows=30, start_ts=1_700_000_000,
                                    cycle=int(cycle))
            frame['open'] = base
            frame['high'] = base + 1
            frame['low'] = base - 1
            frame['close'] = base
            return frame

    feed = _BySymbolFeed([])
    desk = _desk(feed)
    tab = 'SHFE.rb2610'
    desk.tabs[tab] = {'cycle': 120, 'feed': feed,
                      'layout': {'cols': 1, 'rows': 1, 'symbols': [tab],
                                 'cells': [{'symbol': tab, 'indicators': []}]}}
    desk._push_cell_indicators = lambda *a, **k: None
    symbols = [tab, 'DCE.pp2701', 'DCE.l2701', 'SHFE.ag2701']
    desk._on_layout_sync({
        'symbol': tab, 'cols': 4, 'rows': 1,
        'symbols': symbols,
        'cycles': [120, 60, 300, 1800],
    })
    assert desk.tabs[tab]['layout']['symbols'] == symbols
    called = {(sym, cyc) for sym, cyc, _len in feed.calls}
    assert ('DCE.pp2701', 60) in called
    assert ('DCE.l2701', 300) in called
    assert ('SHFE.ag2701', 1800) in called
    klines = {p['cell']: p for p in desk.pushed
              if p.get('type') == 'kline' and p.get('cell')}
    assert klines[1]['bars'][0]['close'] == 7000.0
    assert klines[2]['bars'][0]['close'] == 8000.0
    assert klines[3]['bars'][0]['close'] == 9000.0
    assert klines[2]['cycle'] == 300


def test_layout_sync_skips_incomplete_cell_frame():
    feed = _Feed([_incomplete_frame()])
    desk = _desk(feed)
    tab = 'SHFE.rb2610'
    desk.tabs[tab] = {'cycle': 120, 'feed': feed,
                      'layout': {'cols': 1, 'rows': 1, 'symbols': [tab],
                                 'cells': [{'symbol': tab, 'indicators': []}]}}
    desk._push_cell_indicators = lambda *a, **k: None
    desk._on_layout_sync({
        'symbol': tab, 'cols': 2, 'rows': 1,
        'symbols': [tab, 'SHFE.i2701'], 'cycles': [120, 120],
    })
    assert not [p for p in desk.pushed
                if p.get('type') == 'kline' and p.get('cell') == 1]


@pytest.fixture(autouse=True)
def _use_no_login_gate(no_login_gate):
    """offline 单测统一放行换合约登录体检闸（见 conftest.no_login_gate）。"""
    yield
