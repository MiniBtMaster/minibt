"""格 1 主图空白回归：共享窗口不缓存空帧 + 实时窗口可刷新 + 布局同步补格 1 ✓"""
from __future__ import annotations

import pandas as pd

from minibt.desk.feed_windows import FeedWindowRegistry, _cacheable


def _frame(close: float = 100.0, rows: int = 4):
    stamps = pd.date_range('2026-12-01 09:00', periods=rows, freq='1min')
    return pd.DataFrame({
        'datetime': stamps, 'open': close, 'high': close + 1,
        'low': close - 1, 'close': close, 'volume': 10.0,
    })


def _desk(tmp_path, monkeypatch):
    from minibt.desk import app as appmod, user_prefs
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    monkeypatch.setattr(user_prefs, 'WORKSPACE_FILE',
                        str(tmp_path / 'workspace.json'))
    desk = appmod.Desk(offline=True)
    desk._booted = True
    desk.log_to_stdout = False
    desk.log_to_ui = False
    return desk


def test_registry_does_not_cache_none_or_empty_frames():
    registry = FeedWindowRegistry(release_delay=0.0)
    calls = []

    def loader():
        calls.append(1)
        return None if len(calls) == 1 else _frame()

    first, info1 = registry.acquire('chart:A#0', 'A', 60, 'latest:1000', loader)
    assert first is None and info1.get('cache_skipped') is True
    assert registry.stats() == []
    second, info2 = registry.acquire('chart:A#0', 'A', 60, 'latest:1000', loader)
    assert second is not None and len(second) == 4
    assert info2['cache_hit'] is False
    assert len(calls) == 2
    assert _cacheable(None) is False
    assert _cacheable(_frame()) is True
    assert _cacheable([]) is False


def test_registry_ttl_refreshes_latest_window_and_keeps_old_on_failure():
    now = [100.0]
    registry = FeedWindowRegistry(release_delay=5.0, clock=lambda: now[0])
    calls = []
    values = [100.0, 102.0, None]

    def loader():
        calls.append(1)
        value = values[min(len(calls) - 1, len(values) - 1)]
        return None if value is None else _frame(close=value)

    first, _ = registry.acquire('chart:A#0', 'A', 60, 'latest:1000', loader,
                                ttl=0.25)
    assert float(first['close'].iloc[-1]) == 100.0
    # TTL 内复用同一份 ✓
    same, info_cached = registry.acquire(
        'chart:A#0', 'A', 60, 'latest:1000', loader, ttl=0.25)
    assert same is first and info_cached['cache_hit'] is True
    assert len(calls) == 1
    # 过期 → 刷新为新帧 ✓
    now[0] = 101.0
    fresh, info_fresh = registry.acquire(
        'chart:A#0', 'A', 60, 'latest:1000', loader, ttl=0.25)
    assert float(fresh['close'].iloc[-1]) == 102.0
    assert info_fresh.get('refreshed') is True
    assert len(calls) == 2
    # 刷新失败（None）→ 保留旧帧，不清成空白 ✓
    now[0] = 102.0
    kept, _ = registry.acquire('chart:A#0', 'A', 60, 'latest:1000', loader,
                               ttl=0.25)
    assert float(kept['close'].iloc[-1]) == 102.0
    assert len(calls) == 3


class _LateFeed:
    """首拍取不到 K 线（行情晚到），之后返回正常帧 ✓"""

    def __init__(self):
        self.calls = 0

    def klines(self, symbol, cycle, length):
        self.calls += 1
        if self.calls == 1:
            return None
        return _frame(close=9550.0)


def test_window_klines_recovers_after_empty_first_frame(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    feed = _LateFeed()
    try:
        first = desk._window_klines(
            feed, 'DCE.pp2701', 60, 1000,
            owner='chart:DCE.pp2701#0', window='latest')
        assert first is None
        second = desk._window_klines(
            feed, 'DCE.pp2701', 60, 1000,
            owner='chart:DCE.pp2701#0', window='latest')
        assert second is not None and len(second) == 4
    finally:
        desk.close()


def test_contract_exists_uses_local_rows_and_watch_cache(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)

    class Api:
        # 局部 symbols：缺少 pp2701（真实存在的合约不能被当成不存在拉黑）
        _data = {'symbols': {'SHFE.ag2612': {}}}

    class Feed:
        api = Api()

    desk.futures = Feed()
    desk._last_rows = {'DCE.pp2701': {'symbol': 'DCE.pp2701'}}
    assert desk._contract_exists('pp2701') is True
    assert desk._contract_exists('DCE.pp2701') is True
    assert desk._contract_exists('ag2612') is True
    assert desk._contract_exists('rb2701') is False
    desk.close()


def test_pump_error_does_not_drop_known_watch_symbol(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    dropped = []

    class Api:
        _data = {'symbols': {'SHFE.ag2612': {}}}

    class Feed:
        api = Api()

        def drop_symbol(self, symbol):
            dropped.append(symbol)

    feed = Feed()
    desk.futures = feed
    desk._last_rows = {'DCE.pp2701': {'symbol': 'DCE.pp2701'}}
    desk._pump_error(Exception('non-existent instrument: [pp2701]'))
    assert dropped == []
    desk.close()


def test_layout_sync_pushes_cell0_bars_too(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    pushed = []
    desk.push = lambda patch: pushed.append(patch)
    frame = _frame(close=9550.0)

    class Feed:
        channel = 'futures'
        kind = 'futures'

        def available(self):
            return True

        def klines(self, symbol, cycle, length):
            return frame

    desk.feeds = [Feed()]
    desk.tabs['DCE.pp2701'] = {'cycle': 60}
    try:
        desk._on_layout_sync({
            'symbol': 'DCE.pp2701',
            'cols': 2, 'rows': 1,
            'symbols': ['DCE.pp2701', 'DCE.v2701'],
        })
        klines = [row for row in pushed if row.get('type') == 'kline']
        # 格 0 不再只等下一拍（_push_cell0_bars 直接推主图）
        assert any(row.get('symbol') == 'DCE.pp2701'
                   and int(row.get('cell', 0)) == 0 for row in klines)
        # 格 1 也照常推
        assert any(int(row.get('cell', -1)) == 1 for row in klines)
    finally:
        desk.close()
