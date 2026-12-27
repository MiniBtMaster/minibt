"""实时图表回放：任何时段（午休 / 收盘 / 周末 / 新周期）都能回放 ✓

用户反馈：当前休市状态下点「回放」，提示「回放：没有可用的历史 K 线」，
但图表上明明已经有 K 线。原因是回放直接向行情源请求 `count + 200` 的
新长度 / 新周期：天勤 `get_kline_serial` 首拍返回占位表（休市同样要等
历史下载），于是被当成没有数据。

修复：
* 回放优先复用图表已经缓存的同合约 + 同周期有效帧；
* 行情源请求优先使用图表当前序列长度（命中缓存），不盲目请求新长度；
* 新周期 / 首次订阅还在下载历史时登记等待，由下一拍自动续上，不误报。
"""
from __future__ import annotations

import os
import time

import pandas as pd
import pytest

os.environ.setdefault('MINIBT_DESK_NO_INDEX', '1')


def _frame(rows: int = 400, last: int = 1_700_500_000,
           cycle: int = 60) -> pd.DataFrame:
    start = last - (rows - 1) * cycle
    return pd.DataFrame({
        'datetime': pd.to_datetime(
            [start + i * cycle for i in range(rows)], unit='s'),
        'open': [8000.0 + i for i in range(rows)],
        'high': [8001.0 + i for i in range(rows)],
        'low': [7999.0 + i for i in range(rows)],
        'close': [8000.5 + i for i in range(rows)],
        'volume': [100 + i for i in range(rows)],
        'symbol': ['SHFE.demo01'] * rows,
        'duration': [cycle] * rows,
        'price_tick': [1.0] * rows,
        'volume_multiple': [10.0] * rows,
    })


def _placeholder(rows: int = 400) -> pd.DataFrame:
    """天勤首拍占位表：datetime = 0 / OHLC 全 NaN ✓"""
    return pd.DataFrame({
        'datetime': [0] * rows,
        'open': [float('nan')] * rows,
        'high': [float('nan')] * rows,
        'low': [float('nan')] * rows,
        'close': [float('nan')] * rows,
        'volume': [float('nan')] * rows,
        'volume_multiple': [10.0] * rows,
    })


class _Feed:
    api = None
    label = '测试期货'

    def __init__(self, *, valid_lengths=None, kind='futures', valid=False):
        self.kind = kind
        self.calls: list[tuple[int, int]] = []
        self.valid = valid
        self.valid_lengths = valid_lengths

    def available(self):
        return True

    def klines(self, symbol, cycle, length=500):
        length = int(length)
        self.calls.append((int(cycle), length))
        if self.valid_lengths is not None:
            if length in self.valid_lengths:
                return _frame(min(length, 400), cycle=cycle)
            return _placeholder(length)
        if not self.valid:
            return _placeholder(length)
        return _frame(min(length, 400), cycle=cycle)

    def quotes(self, keys):
        return []

    def spec(self, symbol):
        return None


def _desk(monkeypatch, tmp_path, feed):
    from minibt.desk import app as appmod, user_prefs

    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'prefs.json'))
    user_prefs.set_setting('chart_data_length', 1000)
    user_prefs.set_setting('chart_history', 1000)
    desk = appmod.Desk(offline=True)
    desk.sent = []
    desk.push = desk.sent.append
    desk.push_log = lambda *a, **k: None
    desk.push_alert = lambda *a, **k: None
    desk._booted = True
    desk.offline = False
    desk.feeds = [feed]
    monkeypatch.setattr(appmod, 'pick_feed', lambda feeds, symbol: feed)
    desk.tabs['SHFE.demo01'] = {
        'feed': feed, 'cycle': 60, 'indicators': [],
        'layout': {'cells': [{'symbol': 'SHFE.demo01', 'indicators': []}]},
    }
    return desk, appmod


def _replay_payload(sent):
    return next((item for item in sent
                 if isinstance(item, dict) and item.get('type') == 'replay'),
                None)


def _toasts(sent):
    return [item for item in sent
            if isinstance(item, dict) and item.get('type') == 'toast']


# ------------------------------------------------------- ① 休市 / 缓存复用
def test_replay_uses_chart_cached_frame_when_feed_is_placeholder(
        monkeypatch, tmp_path):
    """休市时行情源给占位表，但图表已经显示过历史 K 线 → 回放直接复用 ✓"""
    feed = _Feed()                       # valid=False：所有请求都是占位表
    desk, _appmod = _desk(monkeypatch, tmp_path, feed)
    info = desk.tabs['SHFE.demo01']
    cached = _frame(1000, last=1_700_500_000, cycle=60)
    desk._cache_kline_frame(info, 'SHFE.demo01', 60, cached)

    desk._on_replay({'symbol': 'SHFE.demo01', 'cycle': 60,
                     'seek': 0.3, 'speed': 5})

    payload = _replay_payload(desk.sent)
    assert payload is not None, _toasts(desk.sent)
    assert len(payload['bars']) == 1000
    assert payload['bars'][-1]['time'] == int(
        cached['datetime'].iloc[-1].timestamp())
    assert not [item for item in _toasts(desk.sent)
                if item.get('level') == 'warning']
    # 缓存命中 → 不需要再向行情源发请求（休市 / 断线也可以回放）
    assert feed.calls == []


def test_replay_prefers_existing_chart_length_not_count_plus_200(
        monkeypatch, tmp_path):
    """不能请求 `count+200` 新长度（天勤新请求首拍是占位表）✓"""
    # 图表当前长度 1000 有数据；1200 新长度的首拍是占位表
    feed = _Feed(valid_lengths={1000})
    desk, _appmod = _desk(monkeypatch, tmp_path, feed)

    desk._on_replay({'symbol': 'SHFE.demo01', 'cycle': 60,
                     'seek': 0.3, 'speed': 5})

    payload = _replay_payload(desk.sent)
    assert payload is not None, _toasts(desk.sent)
    assert len(payload['bars']) == 400  # 测试行情源最多给 400 根
    assert (60, 1000) in feed.calls
    assert all(length != 1200 for _cycle, length in feed.calls)


# ------------------------------------------------------- ② 新周期等待重试
def test_replay_new_cycle_waits_then_resumes_when_history_arrives(
        monkeypatch, tmp_path):
    """新周期 / 首次订阅首拍占位表 → 不报错，下一拍拿到历史自动进入回放 ✓"""
    feed = _Feed()
    desk, _appmod = _desk(monkeypatch, tmp_path, feed)
    info = desk.tabs['SHFE.demo01']

    desk._on_replay({'symbol': 'SHFE.demo01', 'cycle': 300,
                     'count': 300, 'seek': 0.3, 'speed': 5})

    assert _replay_payload(desk.sent) is None
    assert isinstance(info.get('_replay_pending'), dict)
    assert 'SHFE.demo01' not in desk.replay_symbols
    assert not [item for item in _toasts(desk.sent)
                if item.get('level') == 'warning']
    assert any(item.get('level') == 'info' for item in _toasts(desk.sent))

    # 历史下载完成（下一拍）
    feed.valid = True
    desk._retry_pending_replays()

    payload = _replay_payload(desk.sent)
    assert payload is not None, _toasts(desk.sent)
    assert payload['cycle'] == 300
    assert len(payload['bars']) == 300
    assert '_replay_pending' not in info
    assert 'SHFE.demo01' in desk.replay_symbols


def test_replay_pending_times_out_with_clear_warning(monkeypatch, tmp_path):
    """长时间（>15s）仍没有历史 → 才提示没有可用 K 线，且不污染回放状态 ✓"""
    feed = _Feed()
    desk, _appmod = _desk(monkeypatch, tmp_path, feed)
    info = desk.tabs['SHFE.demo01']

    desk._on_replay({'symbol': 'SHFE.demo01', 'cycle': 60,
                     'seek': 0.3, 'speed': 5})
    pending = info.get('_replay_pending')
    assert isinstance(pending, dict)
    pending['started'] = time.monotonic() - 100.0

    desk._retry_pending_replays()

    assert '_replay_pending' not in info
    assert 'SHFE.demo01' not in desk.replay_symbols
    warnings = [item for item in _toasts(desk.sent)
                if item.get('level') == 'warning']
    assert warnings and warnings[-1].get('text') == '回放：没有可用的历史 K 线'


# ------------------------------------------------------- ③ 日内任意周期
@pytest.mark.parametrize('cycle', [1, 17, 120, 3400, 86400, 259200])
def test_replay_supports_tianqin_arbitrary_intraday_cycles(
        monkeypatch, tmp_path, cycle):
    """天勤回放：日线以内任意整数秒（120 秒等）+ 日线以上整天 ≤28 天 ✓"""
    feed = _Feed(valid=True)
    desk, _appmod = _desk(monkeypatch, tmp_path, feed)

    desk._on_replay({'symbol': 'SHFE.demo01', 'cycle': cycle,
                     'count': 300, 'seek': 0.3, 'speed': 5})

    payload = _replay_payload(desk.sent)
    assert payload is not None, _toasts(desk.sent)
    assert payload['cycle'] == cycle
    assert len(payload['bars']) == 300
    assert any(request_cycle == cycle for request_cycle, _length in feed.calls)
    assert not [item for item in _toasts(desk.sent)
                if item.get('level') == 'warning']


def test_replay_rejects_tianqin_cycle_over_28_days(monkeypatch, tmp_path):
    """超过 28 天的天勤周期 → 直接提示不支持，不进入等待 / 不改回放状态 ✓"""
    feed = _Feed(valid=True)
    desk, _appmod = _desk(monkeypatch, tmp_path, feed)
    info = desk.tabs['SHFE.demo01']

    desk._on_replay({'symbol': 'SHFE.demo01', 'cycle': 86400 * 30,
                     'count': 300, 'seek': 0.3, 'speed': 5})

    assert _replay_payload(desk.sent) is None
    assert '_replay_pending' not in info
    assert 'SHFE.demo01' not in desk.replay_symbols
    warnings = [item for item in _toasts(desk.sent)
                if item.get('level') == 'warning']
    assert warnings and '最大支持 28 天周期' in warnings[-1].get('text', '')
    assert warnings[-1].get('placement') == 'top'
    assert feed.calls == []


def test_replay_120s_with_cached_120s_frame_works_offhours(
        monkeypatch, tmp_path):
    """休市时图表当前就是 120 秒 → 缓存按 120 秒匹配，直接回放 ✓"""
    feed = _Feed()                      # 行情源占位表
    desk, _appmod = _desk(monkeypatch, tmp_path, feed)
    info = desk.tabs['SHFE.demo01']
    info['cycle'] = 120
    cached = _frame(1000, last=1_700_500_000, cycle=120)
    desk._cache_kline_frame(info, 'SHFE.demo01', 120, cached)

    desk._on_replay({'symbol': 'SHFE.demo01', 'seek': 0.3, 'speed': 5})

    payload = _replay_payload(desk.sent)
    assert payload is not None, _toasts(desk.sent)
    assert payload['cycle'] == 120
    assert len(payload['bars']) == 1000
    assert feed.calls == []


def test_replay_non_tianqin_still_uses_supported_list(monkeypatch, tmp_path):
    """股票 / 加密等其它行情源仍按支持清单校验（不误放行任意秒）✓"""
    feed = _Feed(kind='stocks', valid=True)
    desk, _appmod = _desk(monkeypatch, tmp_path, feed)

    desk._on_replay({'symbol': 'SHFE.demo01', 'cycle': 120,
                     'count': 300, 'seek': 0.3, 'speed': 5})

    assert _replay_payload(desk.sent) is None
    warnings = [item for item in _toasts(desk.sent)
                if item.get('level') == 'warning']
    assert warnings and '不支持的周期' in warnings[-1].get('text', '')
    assert feed.calls == []
