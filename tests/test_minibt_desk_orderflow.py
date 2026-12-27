"""M5 Phase A：订单流 CVD / Delta + 盘口 DOM 汇总 ✓"""
from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from minibt.desk import indicators as ind
from minibt.desk import orderflow
from minibt.desk.app import Desk


def _frame(rows=4, *, orderflow_cols=True):
    times = pd.date_range('2026-01-01 09:00', periods=rows, freq='1min')
    close = 100 + np.arange(rows, dtype=float)
    data = {
        'datetime': times, 'open': close - 0.5, 'high': close + 1,
        'low': close - 1, 'close': close,
        'volume': [100, 120, 80, 90][:rows],
    }
    if orderflow_cols:
        data['buy_volume'] = [60, 30, 60, 50][:rows]
        data['sell_volume'] = [40, 90, 20, 40][:rows]
    return pd.DataFrame(data)


def _stamps(frame):
    from minibt.desk.protocol import frame_seconds
    return frame_seconds(frame['datetime'])


def test_frame_orderflow_build_items():
    frame = _frame()
    items, meta = orderflow.build_items('SHFE.rb', frame, ['CVD', 'DELTA'])
    assert meta['available'] is True
    assert meta['source'] == 'frame'
    by_key = {item['key']: item for item in items}
    assert set(by_key) == {'CVD', 'DELTA'}
    delta = [point[1] for point in by_key['DELTA']['data']]
    cvd = [point[1] for point in by_key['CVD']['data']]
    assert delta == [20.0, -60.0, 40.0, 10.0]
    assert cvd == [20.0, -40.0, 0.0, 10.0]
    assert [point[0] for point in by_key['CVD']['data']] == _stamps(frame)
    assert by_key['CVD']['pane'] == 'CVD'
    assert by_key['CVD']['overlay'] is False
    assert by_key['DELTA']['kind'] == 'hist'
    assert by_key['DELTA']['base'] == 0
    assert by_key['DELTA']['upColor'] == '#26a69a'
    assert by_key['DELTA']['downColor'] == '#ef5350'

    tail_items, _ = orderflow.build_items(
        'SHFE.rb', frame, ['CVD', 'DELTA'], tail_rows=2)
    tail_by = {item['key']: item for item in tail_items}
    assert [p[1] for p in tail_by['CVD']['data']] == [0.0, 10.0]
    assert len(tail_by['DELTA']['data']) == 2


def test_frame_orderflow_aliases_and_unavailable():
    frame = _frame(orderflow_cols=False)
    frame['taker_buy_volume'] = [70, 80, 40, 45]
    items, meta = orderflow.build_items('SHFE.rb', frame, ['DELTA'])
    assert meta['available'] is True
    delta = [point[1] for point in items[0]['data']]
    # sell = volume - taker_buy
    assert delta == [40.0, 40.0, 0.0, 0.0]

    plain = _frame(orderflow_cols=False)
    items, meta = orderflow.build_items('SHFE.rb', plain, ['CVD', 'DELTA'])
    assert meta['available'] is False
    assert '买卖方向' in meta['reason'] or '买卖量' in meta['reason']
    assert len(items) == 1
    table = items[0]
    assert table['kind'] == 'table'
    assert table['status'] == 'unavailable'
    assert any('不可用' in cell for row in table['rows'] for cell in row)


def test_aggregate_ticks_and_tick_side():
    ticks = [
        {'stamp': 1001, 'price': 10.0, 'volume': 3, 'direction': '买'},
        {'stamp': 1002, 'price': 10.0, 'volume': 1, 'direction': '卖'},
        {'stamp': 1061, 'price': 11.0, 'volume': 2,
         'bid_price1': 10.9, 'ask_price1': 11.0},
        {'stamp': 1121, 'price': 10.8, 'volume': 4,
         'bid_price1': 10.8, 'ask_price1': 11.0},
        {'stamp': 1122, 'price': 10.9, 'volume': 5,
         'bid_price1': 10.9, 'ask_price1': 11.0},
    ]
    state = orderflow.aggregate_ticks(ticks, [1000, 1060, 1120])
    assert state is not None
    assert state['source'] == 'ticks'
    assert state['buy'].tolist() == [3.0, 2.0, 0.0]
    assert state['sell'].tolist() == [1.0, 0.0, 9.0]
    assert state['delta'].tolist() == [2.0, 2.0, -9.0]
    assert state['cvd'].tolist() == [2.0, 4.0, -5.0]
    assert state['ticks_used'] == 5

    assert orderflow.tick_side({'direction': 'BUY'}) == 'buy'
    assert orderflow.tick_side({'direction': 'sell'}) == 'sell'
    assert orderflow.tick_side({'price': 10}, previous_price=9) == 'buy'
    assert orderflow.tick_side({'price': 9}, previous_price=10) == 'sell'
    assert orderflow.aggregate_ticks(
        [{'stamp': 1001, 'price': 10, 'volume': 1, 'direction': 'unknown'}],
        [1000]) is None


def test_build_items_from_tick_provider():
    frame = _frame(orderflow_cols=False)
    stamps = _stamps(frame)
    ticks = [
        {'stamp': stamps[0] + 1, 'price': 101, 'volume': 4,
         'direction': '买'},
        {'stamp': stamps[1] + 1, 'price': 99, 'volume': 2,
         'direction': '卖'},
        {'stamp': stamps[2] + 1, 'price': 100, 'volume': 3,
         'direction': '买'},
    ]
    items, meta = orderflow.build_items(
        'SHFE.rb', frame, ['CVD'], tick_provider=lambda: ticks)
    assert meta['available'] is True
    assert meta['source'] == 'ticks'
    assert meta['bars_covered'] == 3
    data = items[0]['data']
    assert [point[1] for point in data] == [4.0, 2.0, 5.0]
    assert [point[0] for point in data] == stamps[:3]


def test_book_summary():
    asks = [{'price': 101.0, 'volume': 10}, {'price': 102.0, 'volume': 20}]
    bids = [{'price': 100.0, 'volume': 30}, {'price': 99.0, 'volume': 10}]
    summary = orderflow.book_summary(asks, bids)
    assert summary['ask_total'] == 30.0
    assert summary['bid_total'] == 40.0
    assert summary['imbalance'] == pytest.approx(0.142857, abs=1e-5)
    assert summary['spread'] == 1.0
    assert summary['ask_levels'] == 2
    assert summary['bid_levels'] == 2


def _desk_stub():
    desk = Desk.__new__(Desk)
    desk.tabs = {}
    desk.pushed = []
    desk.logs = []
    desk.push = lambda patch: desk.pushed.append(patch)
    desk.push_log = lambda text, level='info': desk.logs.append((level, text))
    desk.feeds = []
    desk.current_feed = lambda: None
    desk._can_offload = lambda *_args: False
    desk._indicator_last_values = {}
    desk._builtin_prefetch = None
    desk.trading = False
    return desk


def test_compute_builtin_merges_orderflow():
    desk = _desk_stub()
    frame = _frame()
    payload = desk._compute_builtin(
        'SHFE.rb2610', frame, [{'key': 'CVD'}, {'key': 'DELTA'}])
    items = {item['key']: item for item in payload['items']}
    assert set(items) == {'CVD', 'DELTA'}

    plain = _frame(orderflow_cols=False)
    unavailable = desk._compute_builtin(
        'SHFE.rb2610', plain, [{'key': 'CVD'}])
    assert unavailable['items'][0]['kind'] == 'table'
    assert unavailable['items'][0]['status'] == 'unavailable'

    # 逐笔 tick 回退路径（frame 没有买卖量列）✓
    stamps = _stamps(plain)
    desk._orderflow_ticks = lambda symbol, limit=800: [
        {'stamp': stamps[0] + 1, 'price': 100, 'volume': 6,
         'direction': '买'},
        {'stamp': stamps[1] + 1, 'price': 101, 'volume': 2,
         'direction': '卖'},
    ]
    payload = desk._compute_builtin(
        'SHFE.rb2610', plain, [{'key': 'CVD'}])
    assert [point[1] for point in payload['items'][0]['data']] == [6.0, 4.0]


def test_orderflow_catalog_menu_and_groups(monkeypatch):
    desk = _desk_stub()
    from minibt.desk import indicator_catalog as _cat
    from minibt.desk import personal as _pi
    monkeypatch.setattr(_cat, 'catalog_async', lambda **kwargs: [])
    monkeypatch.setattr(_pi, 'scan_async', lambda *args, **kwargs: [])
    desk._on_indicator_menu({'symbol': 'SHFE.rb2610'})
    menu = desk.pushed[-1]
    assert menu['type'] == 'indicator_menu'
    keys = {(item['key'], item['group']) for item in menu['items']}
    assert ('CVD', '订单流') in keys
    assert ('DELTA', '订单流') in keys
    assert ('LIQUIDITY', '订单流') in keys
    assert {'CVD', 'DELTA', 'LIQUIDITY'} <= ind.known_keys()
    info = {'indicators': [{'key': 'CVD'}]}
    _main, sub, custom = desk._indicator_groups(info)
    assert 'CVD' in sub
    assert custom == []


def test_book_payload_summary_and_levels():
    class Quote:
        last_price = 100.0
        pre_settlement = 99.0
        price_tick = 1.0
        ask_price1, ask_volume1 = 101.0, 10.0
        ask_price2, ask_volume2 = 102.0, 20.0
        ask_price3, ask_volume3 = 103.0, 5.0
        ask_price4, ask_volume4 = 104.0, 1.0
        ask_price5, ask_volume5 = 105.0, 1.0
        bid_price1, bid_volume1 = 100.0, 30.0
        bid_price2, bid_volume2 = 99.0, 10.0
        bid_price3, bid_volume3 = 98.0, 5.0
        bid_price4, bid_volume4 = 97.0, 1.0
        bid_price5, bid_volume5 = 96.0, 1.0

    class Feed:
        kind = 'futures'
        api = None

        def spec(self, symbol):
            return Quote()

    desk = _desk_stub()
    feed = Feed()
    desk.feeds = [feed]
    payload = desk.book_payload('SHFE.rb2610', feed, ticks=False)
    assert payload['levels'] == 5
    assert len(payload['asks']) == 5
    summary = payload['summary']
    assert summary['ask_total'] == 37.0
    assert summary['bid_total'] == 47.0
    assert summary['imbalance'] == pytest.approx(10.0 / 84.0, abs=1e-5)
    assert summary['spread'] == 1.0

    shallow = desk.book_payload('SHFE.rb2610', feed, ticks=False, levels=3)
    assert shallow['levels'] == 3
    assert len(shallow['bids']) == 3
    assert shallow['summary']['bid_total'] == 45.0


def test_book_ticks_rows_carry_stamp():
    class Api:
        def get_tick_serial(self, symbol):
            return pd.DataFrame({
                'datetime': pd.date_range('2026-01-01 09:00:01',
                                          periods=3, freq='1s'),
                'last_price': [100.0, 101.0, 100.0],
                'volume': [10, 13, 15],
                'bid_price1': [99.0, 100.0, 99.0],
                'ask_price1': [101.0, 101.0, 100.0],
            })

    class Feed:
        kind = 'futures'

        def __init__(self):
            self.api = Api()

    desk = _desk_stub()
    rows = desk._book_ticks(Feed(), 'SHFE.rb2610', limit=10,
                            with_stamp=True)
    assert rows
    assert all('stamp' in row and row['stamp'] > 0 for row in rows)
    assert rows[0]['volume'] == 2          # 最新一笔：15 - 13
    assert rows[0]['direction'] in ('买', '卖', '')
    # 默认（二级报价面板）保持原有四个字段 ✓
    plain = desk._book_ticks(Feed(), 'SHFE.rb2610', limit=10)
    assert set(plain[0]) == {'time', 'price', 'volume', 'direction'}
    # 带 stamp 时带上盘口档位（Liquidity Heatmap 用）✓
    assert rows[0].get('bid1') == 99.0
    assert rows[0].get('ask1') == 100.0


def test_liquidity_heatmap_aggregation_and_items():
    stamps = [1000, 1060]
    ticks = [
        {'stamp': 1001, 'price': 100, 'bid1': 99, 'ask1': 101,
         'bid_volume1': 5, 'ask_volume1': 7},
        {'stamp': 1061, 'price': 101, 'bid1': 100, 'ask1': 102,
         'bid_volume1': 3, 'ask_volume1': 4},
    ]
    state = orderflow.aggregate_liquidity(ticks, stamps, bins=8)
    assert state is not None
    assert state['times'] == stamps
    assert state['bins'] == 8
    assert state['lo'] == 99.0 and state['hi'] == 102.0
    assert len(state['matrix']) == 2
    assert all(len(row) == 8 for row in state['matrix'])
    assert state['total'] == 19.0
    assert state['samples'] == 4
    assert orderflow.aggregate_liquidity([], stamps) is None
    assert orderflow.aggregate_liquidity(
        [{'stamp': 1001, 'price': 100}], stamps) is None

    frame = _frame(orderflow_cols=False)
    frame_stamps = _stamps(frame)
    tick_rows = [
        {'stamp': frame_stamps[0] + 1, 'price': 100,
         'bid1': 99, 'ask1': 101, 'bid_volume1': 5, 'ask_volume1': 7},
        {'stamp': frame_stamps[1] + 1, 'price': 101,
         'bid1': 100, 'ask1': 102, 'bid_volume1': 3, 'ask_volume1': 4},
    ]
    items, meta = orderflow.build_items(
        'SHFE.rb2610', frame, ['LIQUIDITY'],
        tick_provider=lambda: tick_rows)
    assert meta['available'] is True
    assert meta['source'] == 'ticks'
    item = items[0]
    assert item['kind'] == 'heatmap'
    assert item['key'] == 'LIQUIDITY'
    assert item['overlay'] is True
    assert len(item['heatMatrix']) == 2
    assert len(item['heatTimes']) == 2
    assert item['heatLo'] == 99.0 and item['heatHi'] == 102.0
    assert item['heatBins'] == 48

    # 无盘口数据 → 明确不可用表格（不伪造热力）✓
    empty_items, empty_meta = orderflow.build_items(
        'SHFE.rb2610', frame, ['LIQUIDITY'], tick_provider=lambda: [])
    assert empty_meta['available'] is False
    assert empty_items[0]['kind'] == 'table'
    assert empty_items[0]['status'] == 'unavailable'
    assert empty_items[0]['key'] == 'LIQUIDITY'
    assert 'LIQUIDITY' in ind.known_keys()

    # 完整链路：_compute_builtin 把 LIQUIDITY 交给订单流计算 ✓
    desk = _desk_stub()
    desk._orderflow_ticks = lambda symbol, limit=800: [
        {'stamp': frame_stamps[0] + 1, 'price': 100,
         'bid1': 99, 'ask1': 101, 'bid_volume1': 5, 'ask_volume1': 7},
    ]
    payload = desk._compute_builtin(
        'SHFE.rb2610', frame, [{'key': 'LIQUIDITY'}])
    by_key = {row['key']: row for row in payload['items']}
    assert by_key['LIQUIDITY']['kind'] == 'heatmap'
    assert by_key['LIQUIDITY']['heatLo'] == 99.0
    assert by_key['LIQUIDITY']['heatHi'] == 101.0
