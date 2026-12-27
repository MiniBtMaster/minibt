"""9.2：多档盘口快照落盘 + Liquidity Heatmap 聚合 ✓"""
from __future__ import annotations

import time

import pandas as pd

from minibt.desk import footprint as fp
from minibt.desk import liquidity as liq
from minibt.desk import orderflow
from minibt.desk.app import Desk


def _stamp(year, month, day, hour, minute, second=0):
    return int(time.mktime((year, month, day, hour, minute, second,
                            0, 0, -1)))


def test_book_store_partitions_dedups_and_queries(tmp_path):
    store = liq.BookStore(str(tmp_path))
    day1 = _stamp(2026, 1, 2, 9, 30)
    day2 = _stamp(2026, 1, 3, 9, 30)
    snap = {
        'stamp': day1 + 1,
        'asks': [[101.5, 5], [102.0, 3], {'price': 103.0, 'volume': 2}],
        'bids': [[100.0, 4], [99.0, 2]],
    }
    written = store.append('SHFE.rb2610', [
        snap,
        snap,                                    # 重复 → 去重
        {'stamp': day2 + 5, 'asks': [[104, 1]], 'bids': [[103, 2]]},
        {'asks': [], 'bids': []},                 # 空盘口 → 跳过
    ])
    assert written == 2
    assert store.days('SHFE.rb2610') == [
        time.strftime('%Y%m%d', time.localtime(day1)),
        time.strftime('%Y%m%d', time.localtime(day2)),
    ]
    assert store.append('SHFE.rb2610', [snap]) == 0
    rows = store.query('SHFE.rb2610')
    assert len(rows) == 2
    first = rows[0]
    assert first['stamp'] == day1 + 1
    assert first['asks'] == [[101.5, 5.0], [102.0, 3.0], [103.0, 2.0]]
    assert first['bids'] == [[100.0, 4.0], [99.0, 2.0]]
    assert rows[-1]['stamp'] == day2 + 5
    assert store.query('SHFE.rb2610', limit=1)[0]['stamp'] == day2 + 5


def test_aggregate_book_liquidity_total_and_sides():
    stamps = [1000, 1060]
    snaps = [
        {'stamp': 1001, 'asks': [[101, 5], [102, 3]],
         'bids': [[100, 4], [99, 2]]},
        {'stamp': 1061, 'asks': [[103, 7]], 'bids': [[102, 6]]},
    ]
    state = liq.aggregate_book_liquidity(snaps, stamps, bins=8)
    assert state is not None
    assert state['source'] == 'books'
    assert state['times'] == stamps
    assert state['lo'] == 99.0 and state['hi'] == 103.0
    assert state['bins'] == 8
    assert state['samples'] == 6
    assert state['total'] == 27.0
    assert len(state['matrix']) == 2
    assert all(len(row) == 8 for row in state['matrix'])
    assert sum(sum(row) for row in state['bid_matrix']) == 12.0
    assert sum(sum(row) for row in state['ask_matrix']) == 15.0
    assert liq.aggregate_book_liquidity([], stamps) is None
    assert liq.aggregate_book_liquidity(
        [{'stamp': 1001, 'asks': [], 'bids': []}], stamps) is None

    # 行数上限：只保留最近 max_rows 行
    stamps2 = [1000, 1060, 1120, 1180, 1240]
    snaps2 = [
        {'stamp': 1001, 'asks': [[101, 1]], 'bids': []},
        {'stamp': 1241, 'asks': [[102, 2]], 'bids': []},
    ]
    capped = liq.aggregate_book_liquidity(snaps2, stamps2, bins=8,
                                          max_rows=3)
    assert capped is not None
    assert len(capped['times']) == 3
    assert capped['times'] == stamps2[-3:]


def test_build_items_prefers_book_provider_split():
    frame = pd.DataFrame({
        'datetime': pd.date_range('2026-01-01 09:00', periods=2,
                                  freq='1min'),
        'open': [100.0, 101.0], 'high': [101.0, 102.0],
        'low': [99.0, 100.0], 'close': [100.0, 101.0],
        'volume': [10.0, 12.0],
    })
    from minibt.desk.protocol import frame_seconds
    stamps = frame_seconds(frame['datetime'])
    snaps = [{
        'stamp': stamps[0] + 1,
        'asks': [[101, 5], [102, 3]],
        'bids': [[100, 4], [99, 2]],
    }]
    items, meta = orderflow.build_items(
        'SHFE.rb2610', frame, ['LIQUIDITY'],
        tick_provider=lambda: [], book_provider=lambda: snaps)
    assert meta['available'] is True
    assert meta['source'] == 'books'
    item = items[0]
    assert item['kind'] == 'heatmap'
    assert item['heatBidMatrix']
    assert item['heatAskMatrix']
    assert item['heatStyle']['split'] is True
    assert meta['liquidity']['source'] == 'books'

    # 无盘口 → 回退不可用表格
    empty, empty_meta = orderflow.build_items(
        'SHFE.rb2610', frame, ['LIQUIDITY'],
        tick_provider=lambda: [], book_provider=lambda: [])
    assert empty_meta['available'] is False
    assert empty[0]['kind'] == 'table'


def _desk_stub():
    desk = Desk.__new__(Desk)
    desk.tabs = {}
    desk.pushed = []
    desk.logs = []
    desk.push = lambda patch: desk.pushed.append(patch)
    desk.push_log = lambda text, level='info': desk.logs.append((level, text))
    desk.feeds = []
    desk.current_feed = lambda: None
    desk.trading = False
    return desk


def test_desk_record_book_memory_and_store(tmp_path):
    desk = _desk_stub()
    store = liq.BookStore(str(tmp_path))
    desk._book_store = store
    stamp = _stamp(2026, 1, 2, 9, 30)
    desk._record_book('SHFE.rb2610',
                      [{'price': 101.0, 'volume': 5}],
                      [{'price': 100.0, 'volume': 4}], stamp=stamp)
    rows = desk._liquidity_snapshots('SHFE.rb2610')
    assert len(rows) == 1
    assert rows[0]['asks'] == [[101.0, 5.0]]
    assert rows[0]['bids'] == [[100.0, 4.0]]

    # 录制器开启 → 同时落盘；清空内存后仍能读回
    recorder = fp.TickRecorder(str(tmp_path))
    recorder.start(['SHFE.rb2610'])
    desk._tick_recorder = recorder
    desk._book_history = {}
    desk._record_book('SHFE.rb2610', [[102.0, 3]], [[101.0, 2]],
                      stamp=stamp + 1)
    assert store.days('SHFE.rb2610')
    resumed = desk._liquidity_snapshots('SHFE.rb2610')
    assert len(resumed) >= 1
    assert resumed[-1]['stamp'] == stamp + 1


def test_book_payload_records_levels():
    class Quote:
        last_price = 100.0
        pre_settlement = 99.0
        price_tick = 1.0
        ask_price1, ask_volume1 = 101.0, 10.0
        ask_price2, ask_volume2 = 102.0, 20.0
        bid_price1, bid_volume1 = 100.0, 30.0
        bid_price2, bid_volume2 = 99.0, 10.0

    class Feed:
        kind = 'futures'
        api = None

        def available(self):
            return True

        def spec(self, symbol):
            return Quote()

    desk = _desk_stub()
    feed = Feed()
    desk.feeds = [feed]
    payload = desk.book_payload('SHFE.rb2610', feed, ticks=False)
    assert payload['asks']
    rows = desk._liquidity_snapshots('SHFE.rb2610')
    assert rows and rows[-1]['asks']
    assert len(rows[-1]['asks']) >= 2
    levels = desk._quote_book_levels('SHFE.rb2610')
    assert levels is not None and levels[0] and levels[1]
