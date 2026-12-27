"""P0-4：性能探针 + 行情泵线程化 + 可见性轮转刷新。"""
from __future__ import annotations

import threading
import time

import numpy as np
import pandas as pd
import pytest

from minibt.desk.perf import PerfMonitor, percentile


class _Feed:
    kind = 'futures'
    channel = 'futures'
    api = None

    def __init__(self, rows: int = 80):
        self.calls: list[str] = []
        close = 3600 + np.arange(rows, dtype=float)
        self.frame = pd.DataFrame({
            'datetime': [(1_700_000_000 + i * 60) * 10 ** 9
                         for i in range(rows)],
            'open': close - 1, 'high': close + 2, 'low': close - 2,
            'close': close, 'volume': np.ones(rows),
            'symbol': 'SHFE.demo', 'duration': 60,
            'price_tick': 1.0, 'volume_multiple': 10.0,
        })

    def available(self):
        return True

    def contracts(self, ins_class, exchange):
        return []

    def contracts_local(self, ins_class, exchange):
        return []

    def fill_names(self, symbols):
        return None

    def name_of(self, symbol):
        return symbol

    def quotes(self, keys):
        return []

    def spec(self, symbol):
        return None

    def valid_symbol(self, symbol):
        return True

    def set_visible(self, symbols):
        return None

    def set_charts(self, symbols):
        return None

    def warm(self):
        return None

    def klines(self, symbol, cycle, length=500):
        self.calls.append(symbol)
        return self.frame


def _desk(tabs: int = 3):
    from minibt.desk.app import Desk

    desk = Desk(offline=True, allow_trading=False, log_to_stdout=False)
    desk.sent = []
    desk.sender = desk.sent.append
    feed = _Feed()
    desk.futures = feed
    desk.feeds = [feed]
    desk.offline = False
    desk.no_service = False
    desk._booted = True
    symbols = []
    for index in range(tabs):
        symbol = f'SHFE.rb{2610 + index:04d}'
        symbols.append(symbol)
        desk.tabs[symbol] = {'feed': feed, 'cycle': 60,
                             'indicators': []}
    return desk, feed, symbols


def test_perf_monitor_percentiles_and_prefix_filter():
    perf = PerfMonitor(maxlen=32)
    for value in (0.010, 0.020, 0.030, 0.040):
        perf.record('tick.total', value)
    perf.record('market_pump.futures', 0.005)
    stats = perf.snapshot(prefix='tick.')
    assert list(stats) == ['tick.total']
    row = stats['tick.total']
    assert row['count'] == 4
    assert row['p50_ms'] == pytest.approx(20.0)
    assert row['p99_ms'] == pytest.approx(40.0)
    assert row['max_ms'] == pytest.approx(40.0)
    assert percentile([1.0, 2.0, 3.0], 0.5) == 2.0
    report = perf.report()
    assert report['ok'] is True and report['stats']


def test_tick_records_step_perf_and_perf_stats_command():
    desk, _feed, _symbols = _desk(tabs=1)
    desk._tick_at = 0.0
    desk.tick()
    report = desk.perf_report()
    assert report['ok'] is True
    assert 'tick.total' in report['stats']
    assert 'tick.看盘 tab' in report['stats']
    assert report['market_pump']['running'] is False
    sent = desk._on_perf_stats({})
    assert sent['ok'] is True
    assert any('"type":"perf_stats"' in str(row) for row in desk.sent)
    desk.close()


def test_market_pump_thread_drives_wait_update():
    from minibt.desk.app import Desk

    desk = Desk(offline=True, allow_trading=False, log_to_stdout=False)
    calls = []
    event = threading.Event()

    class _Api:
        def wait_update(self, deadline=None):
            calls.append(deadline)
            event.set()
            time.sleep(0.005)
            return True

    class _PumpFeed:
        kind = 'futures'

        def __init__(self):
            self.api = _Api()

    feed = _PumpFeed()
    desk.futures = feed
    desk.feeds = [feed]
    thread = desk.start_market_pump()
    try:
        assert thread is not None and thread.is_alive()
        assert event.wait(3.0)
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline and len(calls) < 2:
            time.sleep(0.01)
        assert len(calls) >= 2
        before = len(calls)
        # 后台泵运行时 `Desk.pump()` 是 non-blocking kick（不自己等 wait_update）
        desk.pump()
        assert len(calls) >= before
        report = desk.perf_report()
        assert report['market_pump']['running'] is True
        assert report['market_pump']['calls'] >= 1
    finally:
        desk.stop_market_pump()
        desk.close()
    assert not report['market_pump']['running'] or desk._market_pump_thread is None


def test_hidden_tabs_rotate_instead_of_refreshing_all_every_tick():
    desk, feed, symbols = _desk(tabs=8)
    # 只上报当前激活页：其他 7 个 tab 应轮转低频刷新
    desk.ui_state = {'home': False, 'quote': False, 'chart': True,
                     'page': f'chart:{symbols[0]}',
                     'symbol': symbols[0]}
    loops = 10
    for _ in range(loops):
        # 清掉 0.25s 实时窗口缓存，让每拍都真实走到 feed.klines ✓
        desk.feed_windows().clear()
        desk._tick_at = 0.0
        desk.tick()
    active_calls = feed.calls.count(symbols[0])
    hidden_calls = sum(feed.calls.count(sym) for sym in symbols[1:])
    assert active_calls >= loops
    # 10 拍里每拍最多再轮转 1 个隐藏 tab
    assert hidden_calls <= loops
    assert hidden_calls >= 1
    # 兼容旧客户端：没有 page/symbol 时不降频，所有 tab 每拍都刷
    desk2, feed2, symbols2 = _desk(tabs=3)
    desk2.ui_state = {'home': False, 'quote': False, 'chart': True}
    for _ in range(4):
        desk2.feed_windows().clear()
        desk2._tick_at = 0.0
        desk2.tick()
    for sym in symbols2:
        assert feed2.calls.count(sym) >= 4
    desk.close()
    desk2.close()
