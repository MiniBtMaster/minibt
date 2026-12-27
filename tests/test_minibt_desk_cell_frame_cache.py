"""速度优化回归：偏好设置缓存 + 多格同合约帧复用 / 增量只转最后 2 根 ✓"""
from __future__ import annotations

import pandas as pd

from minibt.desk import protocol
from minibt.desk.app import Desk
from minibt.desk.kline_utils import kline_signature


def _frame(close_tail: float = 100.0, rows: int = 60) -> pd.DataFrame:
    close = [100.0 + i * 0.1 for i in range(rows)]
    close[-1] = close_tail
    return pd.DataFrame({
        'datetime': [(1_700_000_000 + i * 60) * 10 ** 9
                     for i in range(rows)],
        'open': close, 'high': [value + 1 for value in close],
        'low': [value - 1 for value in close], 'close': close,
        'volume': [10.0] * rows,
        'volume_multiple': [10.0] * rows,
    })


class _Feed:
    kind = 'futures'
    channel = 'futures'
    api = None

    def __init__(self, frame: pd.DataFrame, version: int = 7):
        self.frame = frame
        self.version = version
        self.calls: list[tuple[str, int, int]] = []

    def available(self):
        return True

    def symbol_version(self, symbol):
        return self.version

    def klines(self, symbol, cycle, length=500):
        self.calls.append((symbol, int(cycle), int(length)))
        return self.frame

    def valid_symbol(self, symbol):
        return True

    def spec(self, symbol):
        return None


def _desk(feed: _Feed) -> Desk:
    desk = Desk.__new__(Desk)
    desk.feeds = [feed]
    desk.futures = feed
    desk.tabs = {}
    desk.pushed = []
    desk.push = lambda patch: desk.pushed.append(patch)
    desk.push_log = lambda *args, **kwargs: None
    desk.tab_length = lambda info=None: 1000
    desk._chart_update_interval_ms = lambda: 1000
    desk._cell_trade_at = 1e18
    return desk


def test_settings_cache_invalidates_on_save(monkeypatch):
    from minibt.desk import user_prefs as up

    calls = {'n': 0}
    original = up.load

    def counting_load():
        calls['n'] += 1
        return original()

    monkeypatch.setattr(up, 'load', counting_load)
    up.save({'settings': {'ta_badge': False,
                          'chart_view_realtime': {'x': 1}}})
    calls['n'] = 0
    first = up.settings()
    assert calls['n'] == 1
    assert up.settings()['chart_view_realtime'] == {'x': 1}
    assert calls['n'] == 1          # 缓存命中，不再读盘 / 解析 JSON ✓
    first['chart_view_realtime']['x'] = 99
    assert up.settings()['chart_view_realtime']['x'] == 1  # 返回深拷贝 ✓
    up.set_setting('ta_badge', True)
    assert up.settings().get('ta_badge') is True
    assert calls['n'] >= 2


def test_push_cell_bars_reuses_frame_and_short_increment(monkeypatch):
    symbol = 'SHFE.rb2610'
    old_frame = _frame(100.0)
    new_frame = _frame(100.5)
    feed = _Feed(new_frame)
    desk = _desk(feed)
    count, first, last = kline_signature(old_frame)
    old_key = desk._cell_kline_key(old_frame, count, first, last)
    info = {
        'feed': feed, 'cycle': 60, 'indicators': [],
        'layout': {
            'cols': 3, 'rows': 3, 'symbols': [symbol] * 9,
            'cells': [{'symbol': symbol, 'indicators': []}
                      for _ in range(9)],
            'cycles': [60] * 9,
        },
        '_cell_state': {index: old_key for index in range(1, 9)},
        '_cell_feed_ver': {index: (symbol, 60, 6)
                           for index in range(1, 9)},
        '_cell_cheap_state': {},
    }
    desk.tabs[symbol] = info
    seen: list[int] = []
    original = protocol.bars_from_frame

    def spy(frame, bar_count=0):
        seen.append(int(bar_count or 0))
        return original(frame, bar_count)

    monkeypatch.setattr(protocol, 'bars_from_frame', spy)
    desk._push_cell_bars(symbol, info)
    assert len(feed.calls) == 1        # 9 格同合约只取一次行情 ✓
    klines = [patch for patch in desk.pushed
              if patch.get('type') == 'kline' and patch.get('cell')]
    assert len(klines) == 8
    assert all(patch.get('replace') is False for patch in klines)
    assert all(len(patch.get('bars') or []) <= 2 for patch in klines)
    assert seen == [2]                 # 同帧 8 格只转换一次 ✓


def test_frame_seconds_vectorized_matches_row_fallback():
    import numpy as np

    base = _frame(30)
    for mode in ('int64', 'float', 'datetime64', 'object'):
        frame = base.copy()
        stamps = frame['datetime']
        if mode == 'datetime64':
            frame['datetime'] = pd.to_datetime(stamps)
        elif mode == 'float':
            frame['datetime'] = stamps.astype('float64')
        elif mode == 'object':
            frame['datetime'] = pd.to_datetime(stamps).tolist()
        assert protocol.frame_seconds(frame['datetime']) == [
            1_700_000_000 + i * 60 for i in range(len(frame))]
        assert protocol.bars_from_frame(frame) == \
            protocol._bars_from_frame_rows(frame)
        assert protocol.bars_from_frame(frame, 2) == \
            protocol._bars_from_frame_rows(frame, 2)
    # 占位行（datetime=0 / close=NaN）两边都要丢掉
    dirty = base.copy()
    dirty.loc[dirty.index[-5:], 'datetime'] = 0
    dirty.loc[dirty.index[-5:], 'close'] = np.nan
    assert protocol.frame_seconds(dirty['datetime'])[-5:] == [0] * 5
    assert protocol.bars_from_frame(dirty) == \
        protocol._bars_from_frame_rows(dirty)
    assert protocol.bars_from_frame(dirty, 7) == \
        protocol._bars_from_frame_rows(dirty, 7)


def test_tail_rows_fast_path_semantics():
    desk = Desk.__new__(Desk)
    assert desk._tail_rows([], [[1, 2]]) == [[1, 2]]
    assert desk._tail_rows([[1, 2]], [[1, 2]]) == []
    assert desk._tail_rows(
        [[1, 2], [2, 3]], [[1, 2], [2, 3], [3, 4]]) == [[3, 4]]
    assert desk._tail_rows(
        [[1, 2], [2, 3]], [[1, 2], [2, 9]]) == [[2, 9]]
    assert desk._tail_rows(
        [[1, 2], [2, 3]], [[1, 9], [2, 9]]) is None
    assert desk._tail_rows(
        [[1, 2], [2, 3]],
        [[1, 2], [2, 3]] + [[i, i] for i in range(10, 15)]) is None
    assert desk._tail_rows([[1, 2]], [[1, 9]]) is None


def test_attach_indicator_params_queries_catalog_once(monkeypatch):
    from minibt.desk import app as appmod
    from minibt.desk import indicator_catalog as cat

    calls = {'n': 0}
    original = cat.catalog

    def counting_catalog(*args, **kwargs):
        calls['n'] += 1
        return original(*args, **kwargs)

    monkeypatch.setattr(cat, 'catalog', counting_catalog)
    payload = {'items': [
        {'key': 'MA20', 'kind': 'line'},
        {'key': 'MACD_DIF', 'kind': 'line'},
        {'key': 'MACD_DEA', 'kind': 'line'},
        {'key': 'MACD_HIST', 'kind': 'hist'},
    ]}
    selected = [
        {'key': 'MA', 'params': {'length': 20}},
        {'key': 'MACD', 'params': {}},
    ]
    appmod._attach_indicator_params(payload, selected)
    assert calls['n'] == 1              # 一次补丁只查一遍目录索引 ✓
    assert payload['items'][0]['source'] == 'MA'
    assert payload['items'][1]['source'] == 'MACD'
    index = cat.catalog_index()
    assert index is cat.catalog_index()
    assert cat.entry('MA') is index.get('MA')


def test_push_cell_bars_shares_indicators_for_same_source(monkeypatch):
    symbol = 'SHFE.rb2610'
    frame = _frame(100.0)
    feed = _Feed(frame)
    desk = _desk(feed)
    indicators = [{'key': 'MA', 'params': {'length': 20}}]
    info = {
        'feed': feed, 'cycle': 60, 'indicators': [],
        'layout': {
            'cols': 3, 'rows': 3, 'symbols': [symbol] * 9,
            'cells': [{'symbol': symbol, 'indicators': list(indicators)}
                      for _ in range(9)],
            'cycles': [60] * 9,
        },
    }
    desk.tabs[symbol] = info
    calls: list[int] = []

    def fake_payload(tab_symbol, tab_info, index, cell_symbol, selected,
                     *, errors=None, frame=None, thrift=False,
                     defer_custom=True):
        calls.append(int(index))
        items = [{'key': 'ma:ma', 'kind': 'line', 'data': [[1, 2]]}]
        tab_info.setdefault('_cell_items', {})[index] = items
        return {
            'type': 'indicator', 'symbol': tab_symbol,
            'items': items,
            'pending': False, 'strategy': '', 'strategyContracts': [],
            'cell': int(index),
        }

    monkeypatch.setattr(desk, '_cell_indicator_payload', fake_payload)
    desk._push_cell_bars(symbol, info)
    assert calls == [1]        # 同合约同指标 8 格只算一次 ✓
    patches = [patch for patch in desk.pushed
               if patch.get('type') == 'indicator']
    assert [patch.get('cell') for patch in patches] == list(range(1, 9))
    assert all(patch.get('items') == [{'key': 'ma:ma', 'kind': 'line',
                                       'data': [[1, 2]]}]
               for patch in patches)
    assert set(info['_cell_items']) == set(range(1, 9))


def test_layout_sync_reuses_frame_for_same_symbol_cells():
    symbol = 'SHFE.rb2610'
    frame = _frame(100.0)
    feed = _Feed(frame, version=7)
    desk = _desk(feed)
    desk._resolve_tab_symbol = lambda value: str(value or '')
    desk._name_of = lambda value: str(value or '').split('.')[-1]
    desk._push_cell_indicators = lambda *args, **kwargs: None
    desk.tabs[symbol] = {
        'feed': feed, 'cycle': 60, 'indicators': [],
        'layout': {'cols': 1, 'rows': 1, 'symbols': [symbol],
                   'cells': [{'symbol': symbol, 'indicators': []}],
                   'cycles': [60]},
    }
    desk._on_layout_sync({
        'symbol': symbol, 'cols': 3, 'rows': 3,
        'symbols': [symbol] * 9, 'cycles': [60] * 9,
    })
    assert len(feed.calls) == 1
    # ★ 格 1 也会立刻补一次（cell 缺省 = 0）✓
    cells = {int(patch.get('cell') or 0) for patch in desk.pushed
             if patch.get('type') == 'kline'}
    assert cells == set(range(0, 9))
