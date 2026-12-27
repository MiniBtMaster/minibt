"""A10：自选告警按周期追踪最新 1 万根 K 线 ✓"""
from __future__ import annotations

import time

import pandas as pd
import pytest

from minibt.desk import alert_series
from minibt.desk import alert_liveness


def _frame(times, closes, cycle=60):
    start = int(time.time()) // 60 * 60 - 300
    stamps = [(start + offset) * 10 ** 9 for offset in times]
    return pd.DataFrame({
        'datetime': stamps,
        'open': list(closes),
        'high': [value + 1 for value in closes],
        'low': [value - 1 for value in closes],
        'close': list(closes),
        'volume': [1.0] * len(closes),
        'duration': [cycle] * len(closes),
    })


def test_bar_context_uses_last_closed_bar_only():
    base = int(time.time()) // 60 * 60
    frame = pd.DataFrame({
        'datetime': [base * 10 ** 9, (base + 60) * 10 ** 9],
        'close': [100.0, 110.0],
        'duration': [60, 60],
    })
    ctx1 = alert_series.bar_context(frame, 60, now=base + 90)
    assert ctx1['live_time'] == base + 60
    assert ctx1['live_close'] == 110.0
    assert ctx1['closed_time'] == base
    assert ctx1['closed_close'] == 100.0
    # 再走 60 秒 → 第二根也闭合
    ctx2 = alert_series.bar_context(frame, 60, now=base + 130)
    assert ctx2['closed_time'] == base + 60
    assert ctx2['closed_close'] == 110.0
    # 没有闭合 bar（第一根也还没走完）→ closed_time=0 且没有 close
    ctx0 = alert_series.bar_context(frame.tail(1), 60, now=base + 10)
    assert ctx0['closed_time'] == 0
    assert ctx0['closed_close'] is None


def test_series_cache_merges_tail_and_trims():
    calls = []
    sets = [
        _frame([0, 60, 120, 180], [1, 2, 3, 4]),
        _frame([180, 240], [40, 5]),
    ]

    def loader(length):
        calls.append(length)
        return sets[min(len(calls) - 1, len(sets) - 1)]

    cache = alert_series.AlertSeriesCache(
        max_bars=5, tail_bars=2, ttl=0.0, clock=lambda: 10.0)
    first = cache.frame('SHFE.rb2610', 60, loader)
    assert calls == [5]
    assert len(first) == 4
    second = cache.frame('SHFE.rb2610', 60, loader)
    assert calls == [5, 2]
    assert len(second) == 5
    # 重复时间戳保留新值（bar at 180 → 40），并裁到 max_bars
    assert second['close'].tolist() == [1, 2, 3, 40, 5]


def test_series_cache_default_tracks_10000_bars():
    cache = alert_series.AlertSeriesCache()
    assert cache.max_bars == 10000
    assert alert_series.DEFAULT_MAX_BARS == 10000
    times = list(range(0, 12000 * 60, 60))
    frame = _frame(times, [1.0] * len(times))
    out = cache.frame('SHFE.rb2610', 60, lambda length: frame)
    assert len(out) == 10000
    assert int(out['datetime'].iloc[-1]) == int(frame['datetime'].iloc[-1])


class _AlertFeed:
    kind = 'futures'
    api = None

    def __init__(self, frame):
        self.frame = frame
        self.calls = []

    def available(self):
        return True

    def klines(self, symbol, cycle, length=500):
        self.calls.append((symbol, cycle, length))
        return self.frame

    def spec(self, symbol):
        return None


def _desk(monkeypatch, feed, fake_now):
    from minibt.desk.app import Desk
    from minibt.desk import notify

    monkeypatch.setattr('minibt.desk.app.time.time', lambda: fake_now[0])
    monkeypatch.setattr('minibt.desk.alert_series.time.time',
                        lambda: fake_now[0])
    monkeypatch.setattr(notify, 'notify_price_alert', lambda *a, **k: None)

    desk = Desk.__new__(Desk)
    desk.feeds = [feed]
    desk.tabs = {}
    desk.alerts = []
    desk.alert_log = []
    desk._alert_seq = 0
    desk.patched = []
    desk.push = lambda patch: desk.patched.append(patch)
    desk.push_log = lambda *a, **k: None
    desk._record_alert_event = lambda *a, **k: None
    desk._save_alerts = lambda: None
    desk._push_alerts = lambda *a, **k: None
    desk._alert_pref_bool = lambda *a, **k: False
    desk.decimals_of = lambda symbol, default=2: 2
    desk.is_replaying = lambda symbol: False
    desk._alert_account_label = lambda symbol, account: ''
    desk.ops_view = lambda: None
    return desk


def test_check_alerts_watchlist_cycle_uses_closed_bar_and_no_duplicate(
        monkeypatch):
    base = int(time.time()) // 60 * 60 - 300
    fake_now = [base + 170]
    frame1 = pd.DataFrame({
        'datetime': [(base + offset) * 10 ** 9
                     for offset in (0, 60, 120)],
        'close': [100.0, 100.0, 110.0],
        'duration': [60, 60, 60],
    })
    feed = _AlertFeed(frame1)
    desk = _desk(monkeypatch, feed, fake_now)
    desk.alerts = [{
        'id': 1, 'symbol': 'SHFE.rb2610', 'price': 105.0,
        'cross': '上穿', 'cycle': 60, 'page': '', 'account': '',
        'action': 'none', 'qty': 1, 'fired': False, 'paused': False,
        'repeat': False, 'message': '自选预警',
    }]
    desk.check_alerts()
    assert desk.alerts[0]['fired'] is False      # 当前未闭合 bar 不触发
    assert desk.alerts[0].get('prev') == 100.0
    desk.alert_series_cache().ttl = 0.0

    # 下一根闭合：close 106 上穿 105 → 触发一次 ✓
    fake_now[0] = base + 230
    frame2 = pd.DataFrame({
        'datetime': [(base + offset) * 10 ** 9
                     for offset in (0, 60, 120, 180)],
        'close': [100.0, 100.0, 106.0, 120.0],
        'duration': [60, 60, 60, 60],
    })
    feed.frame = frame2
    desk.patched.clear()
    desk.check_alerts()
    alert = desk.alerts[0]
    assert alert['fired'] is True
    fired = [p for p in desk.patched if p.get('type') == 'alert_fired']
    assert len(fired) == 1 and fired[0]['last'] == 106.0
    assert alert.get('triggered_bar') == alert_liveness.make_bar_key(
        alert, base + 120, 60)

    # 同一 bar 重启（触发标记仍在）→ 不重复通知 ✓
    alert['fired'] = False
    desk.patched.clear()
    desk.check_alerts()
    assert not [p for p in desk.patched if p.get('type') == 'alert_fired']


def test_check_alerts_forming_bar_cross_does_not_trigger(monkeypatch):
    base = int(time.time()) // 60 * 60 - 300
    fake_now = [base + 110]                 # base+60 这根还没闭合
    frame = pd.DataFrame({
        'datetime': [base * 10 ** 9, (base + 60) * 10 ** 9],
        'close': [100.0, 200.0],             # 当前 bar 突破，但未闭合
        'duration': [60, 60],
    })
    feed = _AlertFeed(frame)
    desk = _desk(monkeypatch, feed, fake_now)
    desk.alerts = [{
        'id': 2, 'symbol': 'SHFE.rb2610', 'price': 105.0,
        'cross': '上穿', 'cycle': 60, 'page': '', 'account': '',
        'fired': False, 'paused': False, 'repeat': False,
    }]
    desk.check_alerts()
    assert desk.alerts[0]['fired'] is False
    assert desk.alerts[0].get('prev') == 100.0


def test_alert_series_no_feed_falls_back_gracefully(monkeypatch):
    from minibt.desk.app import Desk
    desk = Desk.__new__(Desk)
    desk.feeds = []
    desk._alert_series_cache = None
    assert desk._alert_series_frame('SHFE.rb2610', 60) is None
    assert desk._alert_series_info({
        'symbol': 'SHFE.rb2610', 'cycle': 60, 'page': ''}) is None
    # 本地页 / 本地账户不走周期行情
    assert desk._alert_series_info({
        'symbol': 'SHFE.rb2610', 'cycle': 60,
        'page': 'local:1'}) is None
    assert desk._alert_series_info({
        'symbol': 'SHFE.rb2610', 'cycle': 60,
        'account': 'local'}) is None


def test_series_cache_capacity_covers_200_watchlist_and_lru():
    cache = alert_series.AlertSeriesCache()
    assert cache.max_entries >= 200
    frame = _frame([0, 60], [1.0, 2.0])
    for index in range(200):
        cache.frame(f'S{index}', 60, lambda length: frame)
    assert len(cache) == 200
    assert cache.stats()['entries'] == 200

    clock = [0.0]
    small = alert_series.AlertSeriesCache(
        max_bars=10, tail_bars=2, ttl=0.0, max_entries=3,
        clock=lambda: clock[0])
    for index, name in enumerate(('A', 'B', 'C')):
        clock[0] = float(index)
        small.frame(name, 60, lambda length: frame)
    # 访问 A 更新 LRU 时间；再插入 D 时应淘汰更久未用的 B
    clock[0] = 5.0
    small.frame('A', 60, lambda length: frame)
    clock[0] = 6.0
    small.frame('D', 60, lambda length: frame)
    keys = set(small.keys())
    assert ('A', 60) in keys and ('D', 60) in keys
    assert ('B', 60) not in keys
    # prune_to 只保留活跃告警需要的键
    assert small.prune_to([('A', 60)]) == 2
    assert small.keys() == [('A', 60)]


def test_alert_cache_cleanup_on_drop_pause_clear_and_cycle_change(monkeypatch):
    base = int(time.time()) // 60 * 60 - 300
    fake_now = [base + 170]
    frame = pd.DataFrame({
        'datetime': [(base + offset) * 10 ** 9 for offset in (0, 60, 120)],
        'close': [100.0, 100.0, 110.0],
        'duration': [60, 60, 60],
    })
    feed = _AlertFeed(frame)
    desk = _desk(monkeypatch, feed, fake_now)
    desk._alert_account_of = lambda page, symbol, cell=None: ''
    desk.alerts = [
        {'id': 1, 'symbol': 'SHFE.rb2610', 'price': 105.0,
         'cross': '上穿', 'cycle': 60, 'page': '', 'account': '',
         'action': 'none', 'qty': 1, 'fired': False, 'paused': False,
         'repeat': False, 'message': ''},
        {'id': 2, 'symbol': 'DCE.m2609', 'price': 105.0,
         'cross': '上穿', 'cycle': 120, 'page': '', 'account': '',
         'action': 'none', 'qty': 1, 'fired': False, 'paused': False,
         'repeat': False, 'message': ''},
    ]
    desk.check_alerts()
    cache = desk.alert_series_cache()
    assert set(cache.keys()) == {('SHFE.rb2610', 60), ('DCE.m2609', 120)}

    # 删除一条只释放它自己的缓存
    desk._on_drop_alert({'id': 1})
    assert set(cache.keys()) == {('DCE.m2609', 120)}

    # 暂停 → 释放对应缓存；恢复后重新拉取
    desk._on_alert_state({'id': 2, 'action': 'pause'})
    assert cache.keys() == []
    desk._on_alert_state({'id': 2, 'action': 'resume'})
    desk.check_alerts()
    assert cache.keys() == [('DCE.m2609', 120)]

    # 改周期 → 旧周期缓存释放（新周期在下次 check 时拉取）
    desk._on_add_alert({'id': 2, 'symbol': 'DCE.m2609', 'price': 106.0,
                        'cross': '上穿', 'cycle': 300, 'page': '',
                        'account': '', 'repeat': False, '_silent': True})
    assert cache.keys() == []

    # 清除全部 → 缓存清空
    desk.check_alerts()
    assert cache.keys() == [('DCE.m2609', 300)]
    desk._on_clear_alerts()
    assert cache.keys() == []


def test_200_watchlist_alerts_share_first_full_and_tail_increment(monkeypatch):
    base = int(time.time()) // 60 * 60 - 300
    fake_now = [base + 170]
    frame = pd.DataFrame({
        'datetime': [(base + offset) * 10 ** 9 for offset in (0, 60, 120)],
        'close': [100.0, 100.0, 110.0],
        'duration': [60, 60, 60],
    })
    feed = _AlertFeed(frame)
    desk = _desk(monkeypatch, feed, fake_now)
    desk.alerts = [{
        'id': index + 1, 'symbol': f'S{index}', 'price': 105.0,
        'cross': '上穿', 'cycle': 60, 'page': '', 'account': '',
        'action': 'none', 'qty': 1, 'fired': False, 'paused': False,
        'repeat': False, 'message': '',
    } for index in range(200)]
    desk.check_alerts()
    cache = desk.alert_series_cache()
    assert len(cache) == 200
    assert len(feed.calls) == 200
    assert all(length == alert_series.DEFAULT_MAX_BARS
               for _symbol, _cycle, length in feed.calls)
    assert all(alert.get('prev') == 100.0 for alert in desk.alerts)

    # 下一拍只补尾部 500 根；仍保留 200 个缓存条目，不被默认容量淘汰
    cache.ttl = 0.0
    feed.calls.clear()
    desk.check_alerts()
    assert len(cache) == 200
    assert {symbol for symbol, _cycle, _length in feed.calls} == {
        f'S{index}' for index in range(200)}
    assert all(length == alert_series.DEFAULT_TAIL_BARS
               for _symbol, _cycle, length in feed.calls)


def test_cycle_signal_alert_uses_alert_series_frame(monkeypatch):
    from minibt.desk.app import Desk
    from minibt.desk import ta as _ta

    seen = []
    monkeypatch.setattr(_ta, 'snapshot', lambda frame, rows=None: (
        seen.append(frame) or {'groups': [{'rows': [{'signal': 1}]}]}))
    desk = Desk.__new__(Desk)
    frame = object()
    desk._alert_series_frame = lambda symbol, cycle: frame
    desk._ta_frame = lambda symbol: (_ for _ in ()).throw(
        AssertionError('周期告警不应回退图表上下文'))
    desk._alert_last_price = lambda symbol, alert: 110.0
    alert = {'symbol': 'SHFE.rb2610', 'cycle': 60, 'page': '',
             'account': '', 'key': 'macd', 'op': 'buy',
             'signal': {'kind': 'macd', 'key': 'macd'}}
    hit, last = desk._signal_alert_hit(alert)
    assert hit is True and last == 110.0
    assert seen == [frame]
