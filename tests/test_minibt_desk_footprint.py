"""M5 Phase B：逐笔按天落盘 + Footprint 聚合 / 回退 ✓"""
from __future__ import annotations

import time

import pytest

from minibt.desk import footprint as fp
from minibt.desk.app import Desk


def _stamp(year, month, day, hour, minute, second=0):
    return int(time.mktime((year, month, day, hour, minute, second,
                            0, 0, -1)))


def _tick(stamp, price, volume, direction='', **extra):
    row = {'stamp': stamp, 'price': price, 'volume': volume,
           'direction': direction}
    row.update(extra)
    return row


def test_tick_store_partitions_dedups_and_queries(tmp_path):
    store = fp.TickStore(str(tmp_path))
    day1 = _stamp(2026, 1, 2, 9, 30)
    day2 = _stamp(2026, 1, 3, 9, 30)
    rows = [
        _tick(day1 + 2, 100.0, 3, '买'),
        _tick(day1 + 1, 99.0, 1, '卖', bid_price1=98.0, ask_price1=99.5),
        _tick(day1 + 2, 100.0, 3, '买'),          # 重复 → 去重
        _tick(day2 + 5, 101.0, 4, '卖'),
        {'stamp': 0, 'price': 1, 'volume': 1},     # 无时间 → 跳过
    ]
    written = store.append('SHFE.rb2610', rows)
    assert written == 3
    assert store.days('SHFE.rb2610') == [
        time.strftime('%Y%m%d', time.localtime(day1)),
        time.strftime('%Y%m%d', time.localtime(day2)),
    ]
    # 同一天重复写入不会增加
    assert store.append('SHFE.rb2610', rows) == 0

    got = store.query('SHFE.rb2610',
                      time.strftime('%Y%m%d', time.localtime(day1)))
    assert [row['price'] for row in got] == [99.0, 100.0]
    assert got[0]['bid1'] == 98.0
    assert got[0]['ask1'] == 99.5
    assert got[1]['direction'] == '买'

    all_rows = store.query('SHFE.rb2610', limit=2)
    assert len(all_rows) == 2
    assert all_rows[-1]['price'] == 101.0
    assert all_rows == sorted(all_rows, key=lambda row: row['stamp'])


def test_tick_recorder_filters_and_captures(tmp_path):
    recorder = fp.TickRecorder(str(tmp_path))
    assert recorder.running is False
    status = recorder.start(['SHFE.rb2610'])
    assert status['running'] is True and status['symbols'] == 1
    assert recorder.target_symbols(['X']) == ['SHFE.rb2610']
    stamp = _stamp(2026, 1, 2, 10, 0)
    assert recorder.capture('OTHER', [_tick(stamp, 1, 1, '买')]) == 0
    assert recorder.capture('SHFE.rb2610',
                            [_tick(stamp, 3500, 5, '买')]) == 1
    assert recorder.capture('SHFE.rb2610',
                            [_tick(stamp, 3500, 5, '买')]) == 0
    stopped = recorder.stop()
    assert stopped['running'] is False
    assert stopped['rows'] == 1
    assert recorder.capture('SHFE.rb2610',
                            [_tick(stamp + 1, 3501, 2, '卖')]) == 0


def test_footprint_bars_levels_poc_and_stacked_imbalance():
    base = _stamp(2026, 1, 2, 9, 30)
    ticks = [
        # 第 1 根：买 10@101，卖 1@101（买失衡）；买 12@102（买失衡）；卖 2@100
        _tick(base + 1, 101, 10, '买'),
        _tick(base + 2, 101, 1, '卖'),
        _tick(base + 3, 102, 12, '买'),
        _tick(base + 4, 100, 2, '卖'),
        # 第 2 根：卖 9@99（卖失衡）；买 1@99；卖 8@98（卖失衡）
        _tick(base + 61, 99, 9, '卖'),
        _tick(base + 62, 99, 1, '买'),
        _tick(base + 63, 98, 8, '卖'),
    ]
    bars = fp.footprint_bars(
        ticks, bar_stamps=[base, base + 60], price_step=1.0,
        imbalance_ratio=3.0, min_imbalance_run=2)
    assert len(bars) == 2
    first = bars[0]
    assert first['time'] == base
    assert first['open'] == 101.0 and first['close'] == 100.0
    assert first['high'] == 102.0 and first['low'] == 100.0
    assert first['buy'] == 22.0 and first['sell'] == 3.0
    assert first['delta'] == 19.0
    assert first['volume'] == 25.0
    levels = {row['price']: row for row in first['levels']}
    assert levels[102.0]['buy'] == 12.0
    assert levels[102.0]['imbalance'] == 'buy'
    assert levels[101.0]['imbalance'] == 'buy'     # 10 vs 1
    assert levels[100.0]['imbalance'] == 'sell'    # 0 vs 2 → 卖失衡
    assert first['poc'] == 102.0                    # 12 为最大成交量
    assert first['stacked_buy'] is True
    assert first['stacked_sell'] is False

    second = bars[1]
    assert second['delta'] == -16.0
    assert second['poc'] == 99.0                    # 10 > 8
    assert second['stacked_sell'] is True
    assert second['stacked_buy'] is False
    # 价格从高到低排列
    assert [row['price'] for row in second['levels']] == [99.0, 98.0]


def test_build_footprint_fallback_without_ticks():
    bars, meta = fp.build_footprint('SHFE.rb2610', ticks=[])
    assert bars == []
    assert meta['available'] is False
    assert '缺少逐笔' in meta['reason'] or '回退' in meta['reason']

    base = _stamp(2026, 1, 2, 9, 30)
    bars, meta = fp.build_footprint(
        'SHFE.rb2610',
        ticks=[_tick(base + 1, 10, 2, '买'), _tick(base + 2, 10.5, 1, '卖')],
        bar_seconds=60, price_step=0.5)
    assert meta['available'] is True
    assert meta['bars'] == 1
    assert bars[0]['time'] == base - (base % 60)
    assert bars[0]['delta'] == 1.0


def _desk_stub():
    desk = Desk.__new__(Desk)
    desk.tabs = {'SHFE.rb2610': {'cycle': 60}}
    desk.pushed = []
    desk.logs = []
    desk.push = lambda patch: desk.pushed.append(patch)
    desk.push_log = lambda text, level='info': desk.logs.append((level, text))
    desk.feeds = []
    desk.current_feed = lambda: None
    return desk


def test_orderflow_record_commands_and_footprint_patch(tmp_path, monkeypatch):
    desk = _desk_stub()
    recorder = fp.TickRecorder(str(tmp_path))
    desk._tick_recorder = recorder
    desk._orderflow_ticks = lambda symbol, limit=800: []
    base = _stamp(2026, 1, 2, 9, 30)

    desk._on_orderflow_record({'action': 'start',
                               'symbols': ['SHFE.rb2610']})
    records = [item for item in desk.pushed
               if item.get('type') == 'orderflow_record']
    assert records[-1]['running'] is True
    desk._capture_ticks('SHFE.rb2610', [
        _tick(base + 1, 100, 4, '买'),
        _tick(base + 2, 101, 3, '卖'),
    ])
    desk._on_orderflow_record({'action': 'query', 'symbol': 'SHFE.rb2610'})
    query = desk.pushed[-1]
    assert query['type'] == 'orderflow_ticks'
    assert query['count'] == 2
    desk._on_orderflow_record({'action': 'status'})
    assert desk.pushed[-1]['rows'] == 2
    desk._on_orderflow_record({'action': 'stop'})
    records = [item for item in desk.pushed
               if item.get('type') == 'orderflow_record']
    assert records[-1]['running'] is False

    # footprint 命令：实时逐笔优先
    desk._orderflow_ticks = lambda symbol, limit=800: [
        _tick(base + 1, 100, 4, '买'),
        _tick(base + 2, 101, 3, '卖'),
    ]
    desk._on_footprint({'symbol': 'SHFE.rb2610', 'cycle': 60})
    patch = desk.pushed[-1]
    assert patch['type'] == 'footprint'
    assert patch['symbol'] == 'SHFE.rb2610'
    assert patch['meta']['available'] is True
    assert len(patch['bars']) == 1
    assert patch['bars'][0]['delta'] == 1.0

    # 实时没有逐笔时回退到当日落盘数据（之前录的 2 笔 ✓）
    desk._orderflow_ticks = lambda symbol, limit=800: []
    desk._on_footprint({'symbol': 'SHFE.rb2610', 'cycle': 60})
    stored = desk.pushed[-1]
    assert stored['meta']['available'] is True
    assert stored['meta']['source'].startswith('store:')

    # 切到 footprint 图表类型 → 同时推 footprint 数据
    desk.tabs['SHFE.rb9999'] = {'cycle': 60}
    desk._on_set_chart_type({'symbol': 'SHFE.rb9999', 'kind': 'footprint',
                             'cell': 0, 'cycle': 60})
    kinds = [item.get('type') for item in desk.pushed[-2:]]
    assert 'chart_type' in kinds and 'footprint' in kinds
    fallback = desk.pushed[-1]
    assert fallback['meta']['available'] is False
