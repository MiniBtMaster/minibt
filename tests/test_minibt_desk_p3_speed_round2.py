"""2026-12-20 续 2：首屏 / 共享图表引擎 / 缓存 / 首拍冷启动优化回归。"""
from __future__ import annotations

import gzip
import http.client
import json
import sys
import threading
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _frame(rows: int = 30):
    pd = pytest.importorskip('pandas')
    stamps = pd.to_datetime(
        [f'2026-10-19 02:{i:02d}:00' for i in range(rows)]).astype('int64')
    return pd.DataFrame({
        'datetime': stamps,
        'open': [10.0 + i for i in range(rows)],
        'high': [11.0 + i for i in range(rows)],
        'low': [9.0 + i for i in range(rows)],
        'close': [10.5 + i for i in range(rows)],
        'volume': [1.0] * rows,
    })


def test_existing_shared_worker_returns_none_without_blocking():
    from minibt.desk import worker

    assert worker._SHARED_LOCK.acquire(blocking=False)  # noqa: SLF001
    try:
        started = time.perf_counter()
        value = worker.existing_shared_worker('compute')
        elapsed = time.perf_counter() - started
    finally:
        worker._SHARED_LOCK.release()  # noqa: SLF001
    assert value is None
    assert elapsed < 0.1, f'预热线程持锁时不应阻塞主线：{elapsed:.3f}s'


def test_compute_worker_client_skips_blocking_start_during_warmup(monkeypatch):
    from minibt.desk.app import Desk
    from minibt.desk import worker as worker_mod

    desk = Desk(offline=True, allow_trading=False, log_to_stdout=False)
    try:
        desk._worker_warm_started = True
        monkeypatch.setattr(worker_mod, 'existing_shared_worker',
                            lambda name='compute': None)
        monkeypatch.setattr(
            worker_mod, 'shared_worker',
            lambda *a, **k: pytest.fail('预热进行中不应在主线程同步启动 worker'))
        started = time.perf_counter()
        assert desk._compute_worker_client() is None
        elapsed = time.perf_counter() - started
        assert elapsed < 0.2
    finally:
        desk.close()


def test_shift_timezone_cache_avoids_deep_copy_and_sees_updates():
    from minibt.desk import feeds

    frame = _frame(10)
    original = int(frame['datetime'].iloc[0])
    first = feeds.shift_timezone(frame)
    second = feeds.shift_timezone(frame)
    expected = original + feeds.TZ_OFFSET_HOURS * 3600 * 10 ** 9
    assert int(first['datetime'].iloc[0]) == expected
    assert int(second['datetime'].iloc[0]) == expected
    # 原始 frame 的 datetime 不能被改（否则 tqsdk 原始 serial 被污染）
    assert int(frame['datetime'].iloc[0]) == original
    # 同一 frame 后续 close 变了，新返回帧也要看到新值（不能返回陈旧缓存）
    frame.loc[frame.index[0], 'close'] = 99.5
    third = feeds.shift_timezone(frame)
    assert float(third['close'].iloc[0]) == 99.5


def test_feed_version_and_cheap_tail_skip_kline_recompute():
    from minibt.desk.app import Desk

    class Feed:
        kind = 'futures'
        api = None

        def __init__(self):
            self.update_version = 1
            self.calls = 0
            self.frame = _frame(30)

        def available(self):
            return True

        def klines(self, symbol, cycle, length=500):
            self.calls += 1
            return self.frame

        def quotes(self, keys):
            return []

        def spec(self, symbol):
            return None

        def get_position(self, symbol):
            return None

    feed = Feed()
    desk = Desk(offline=True, allow_trading=False, log_to_stdout=False)
    try:
        desk.sent = []
        desk.sender = desk.sent.append
        desk._booted = True
        desk.feeds = [feed]
        desk.futures = feed
        desk.offline = False
        desk.tabs = {'SHFE.demo01': {
            'feed': feed, 'cycle': 60, 'indicators': []}}
        desk._page_infos = {}
        desk._refresh_tabs()
        assert feed.calls == 1
        assert any('"type":"kline"' in row for row in desk.sent)
        desk.sent.clear()
        # 行情版本没变 → 连 feed.klines 都不调用
        desk._refresh_tabs()
        assert feed.calls == 1
        assert not any('"type":"kline"' in row for row in desk.sent)
        # 版本变了但同一根 K 线尾部没变 → 跳过 bars/指标重建
        feed.update_version += 1
        desk._refresh_tabs()
        assert feed.calls == 2
        assert not any('"type":"kline"' in row for row in desk.sent)
        # 最后一根 close 变化 → 正常重建并推增量 K 线
        feed.frame = feed.frame.copy()
        feed.frame.loc[feed.frame.index[-1], 'close'] = 12345.0
        feed.update_version += 1
        desk._refresh_tabs()
        assert any('"type":"kline"' in row for row in desk.sent)
    finally:
        desk.close()


def test_push_dedupes_identical_high_frequency_patches():
    from minibt.desk.app import Desk

    desk = Desk(offline=True, allow_trading=False, log_to_stdout=False)
    try:
        desk.sent = []
        desk.sender = desk.sent.append
        desk._booted = True
        patch = {'type': 'book', 'symbol': 'X', 'page': 'chart:X',
                 'asks': [[1, 10]], 'bids': [[0, 20]]}
        desk.push(dict(patch))
        desk.push(dict(patch))
        assert len(desk.sent) == 1
        changed = dict(patch, asks=[[2, 11]])
        desk.push(changed)
        assert len(desk.sent) == 2
        # 非高频类型不去重（toast 等事件可能连续相同）
        desk.push({'type': 'toast', 'text': 'same'})
        desk.push({'type': 'toast', 'text': 'same'})
        assert len(desk.sent) == 4
    finally:
        desk.close()


def test_placeholder_frame_does_not_poison_feed_version():
    """切合约后首拍占位表不能把 _kline_feed_ver 写成 0 → 否则永远跳过取数 ✓"""
    from minibt.desk.app import Desk

    class Feed:
        kind = 'futures'
        api = None

        def __init__(self):
            self.calls = 0
            self.frames = []
            placeholder = _frame(30)
            placeholder['datetime'] = 0
            placeholder['close'] = float('nan')
            self.frames = [placeholder, _frame(30)]

        def available(self):
            return True

        def symbol_version(self, symbol):
            return 0              # 新合约按合约版本初始就是 0 ✓

        def klines(self, symbol, cycle, length=500):
            index = min(self.calls, len(self.frames) - 1)
            self.calls += 1
            return self.frames[index]

        def quotes(self, keys):
            return []

        def spec(self, symbol):
            return None

        def get_position(self, symbol):
            return None

    feed = Feed()
    desk = Desk(offline=True, allow_trading=False, log_to_stdout=False)
    try:
        desk.sent = []
        desk.sender = desk.sent.append
        desk._booted = True
        desk.feeds = [feed]
        desk.futures = feed
        desk.offline = False
        desk.tabs = {'SHFE.demo02': {
            'feed': feed, 'cycle': 60, 'indicators': []}}
        desk._page_infos = {}
        desk._refresh_tabs()
        assert feed.calls == 1
        assert desk.tabs['SHFE.demo02'].get('_kline_feed_ver') is None
        assert not any('"type":"kline"' in row for row in desk.sent)
        desk.feed_windows().clear()
        desk._refresh_tabs()
        assert feed.calls == 2
        assert any('"type":"kline"' in row for row in desk.sent)
    finally:
        desk.close()


def test_feed_version_skip_has_heartbeat_fallback():
    """按合约版本追踪失效时，也不能永久跳过取数（最多 2 秒兜底刷新）✓"""
    from minibt.desk.app import Desk

    class Feed:
        kind = 'futures'
        api = None

        def __init__(self):
            self.calls = 0
            self.frame = _frame(30)

        def available(self):
            return True

        def symbol_version(self, symbol):
            return 0              # 版本永远不变（模拟 is_changing 失效）

        def klines(self, symbol, cycle, length=500):
            self.calls += 1
            return self.frame

        def quotes(self, keys):
            return []

        def spec(self, symbol):
            return None

        def get_position(self, symbol):
            return None

    feed = Feed()
    desk = Desk(offline=True, allow_trading=False, log_to_stdout=False)
    try:
        desk.sent = []
        desk.sender = desk.sent.append
        desk._booted = True
        desk.feeds = [feed]
        desk.futures = feed
        desk.offline = False
        desk.tabs = {'SHFE.demo03': {
            'feed': feed, 'cycle': 60, 'indicators': []}}
        desk._page_infos = {}
        desk._refresh_tabs()
        assert feed.calls == 1
        desk._refresh_tabs()
        assert feed.calls == 1, '版本未变时短间隔内应跳过 ✓'
        # 模拟 2 秒兜底到期 + 尾部价格变化 → 必须重新取数并推送
        desk.tabs['SHFE.demo03']['_kline_checked_at'] = (
            __import__('time').monotonic() - 3.0)
        feed.frame = feed.frame.copy()
        feed.frame.loc[feed.frame.index[-1], 'close'] = 4321.0
        desk.feed_windows().clear()
        desk.sent.clear()
        desk._refresh_tabs()
        assert feed.calls == 2
        assert any('"type":"kline"' in row for row in desk.sent)
    finally:
        desk.close()


def test_multi_cell_skips_feed_version_and_cheap_tail():
    from minibt.desk.app import Desk
    from minibt.desk import commands_chart

    class Feed:
        kind = 'futures'
        api = None

        def __init__(self):
            self.update_version = 1
            self.calls = []
            self.frame = _frame(30)

        def available(self):
            return True

        def klines(self, symbol, cycle, length=500):
            self.calls.append((symbol, int(cycle)))
            return self.frame

        def quotes(self, keys):
            return []

        def spec(self, symbol):
            return None

        def get_position(self, symbol):
            return None

    feed = Feed()
    desk = Desk(offline=True, allow_trading=False, log_to_stdout=False)
    try:
        desk.sent = []
        desk.sender = desk.sent.append
        desk._booted = True
        desk.feeds = [feed]
        desk.futures = feed
        desk.offline = False
        tab = 'SHFE.cell0'
        desk.tabs = {tab: {
            'feed': feed, 'cycle': 60, 'indicators': [],
            'layout': {
                'cols': 1, 'rows': 2,
                'symbols': [tab, 'SHFE.cell1'],
                'cycles': [60, 60],
                'cells': [{'symbol': tab}, {'symbol': 'SHFE.cell1'}],
            },
        }}
        desk._page_infos = {}
        desk._refresh_tabs()
        assert feed.calls
        calls_after_first = len(feed.calls)
        desk.sent.clear()
        # 版本没变 → 格 1 / 格 2 都不再调用 feed.klines
        desk._refresh_tabs()
        assert len(feed.calls) == calls_after_first
        # 版本变了但数据尾部没变 → 不再做全列签名（格 1 / 格 2 都跳过）
        signature_calls = []
        original = commands_chart._kline_signature
        commands_chart._kline_signature = (
            lambda frame: (signature_calls.append(1) or original(frame)))
        try:
            feed.update_version += 1
            desk._refresh_tabs()
        finally:
            commands_chart._kline_signature = original
        assert len(feed.calls) > calls_after_first
        assert signature_calls == []
    finally:
        desk.close()


def test_frame_delta_forces_full_when_second_last_row_changes():
    from minibt.desk.app import Desk

    desk = Desk(offline=True, allow_trading=False, log_to_stdout=False)
    try:
        frame1 = _frame(30)
        args1, state1 = desk._build_frame_request(
            'delta-key', frame1, {}, force_full=True)
        assert 'frame' in args1
        desk._frame_send_state['delta-key'] = state1
        frame2 = frame1.copy()
        stamps = frame2['datetime']
        first = int(stamps.iloc[0])
        frame2['datetime'] = [first + i * 180 * 10 ** 9
                              for i in range(len(frame2))]
        args2, _state2 = desk._build_frame_request(
            'delta-key', frame2, {}, force_full=False)
        assert 'frame' in args2 and 'frame_tail' not in args2
    finally:
        desk.close()


def test_encoded_frame_cache_reuses_payload_for_same_signature():
    from minibt.desk.app import Desk

    desk = Desk(offline=True, allow_trading=False, log_to_stdout=False)
    try:
        frame = _frame(12)
        args1, state1 = desk._build_frame_request(
            'cache-key', frame, {'symbol': 'X'}, force_full=True)
        args2, state2 = desk._build_frame_request(
            'cache-key', frame, {'symbol': 'X'}, force_full=True)
        assert state1 == state2
        assert args1['frame'] is args2['frame']
        frame.loc[frame.index[-1], 'close'] = 123.0
        args3, _state3 = desk._build_frame_request(
            'cache-key', frame, {'symbol': 'X'}, force_full=True)
        assert args3['frame'] is not args1['frame']
    finally:
        desk.close()


def test_sse_hub_drains_queued_patches_into_one_batch():
    from minibt.desk.web import _Hub

    hub = _Hub()
    hub._patches.put({'type': 'toast', 'text': 'a'})  # noqa: SLF001
    hub._patches.put({'type': 'toast', 'text': 'b'})  # noqa: SLF001
    batch = hub._drain_patches(timeout=0.2)  # noqa: SLF001
    assert len(batch) == 2
    assert [item['text'] for item in batch] == ['a', 'b']
    assert hub._drain_patches(timeout=0.01) == []  # noqa: SLF001


def test_probe_thresholds_check_client_perf_and_fixture_feed(tmp_path):
    sys.path.insert(0, str(ROOT / '_ab_shell'))
    import run_perf_probe as probe

    result = {
        'import_ms': 1.0,
        'perf': {'stats': {'tick.total': {'p99_ms': 1.0, 'max_ms': 1.0}}},
        'client': {
            'longtask': {'p99_ms': 120.0, 'max_ms': 150.0},
            'raf': {'p99_ms': 5.0, 'max_ms': 20.0},
            'patch': {'transport': {'p99_ms': 4.0},
                      'paint': {'p99_ms': 22.0, 'max_ms': 30.0}},
        },
    }
    checks = probe._thresholds(result)
    assert 'client.longtask.p99_ms' in checks['failed']
    # 真实 CSV fixture 能被 _FakeFeed 读入并保持数值列
    csv = tmp_path / 'kline.csv'
    csv.write_text(
        'datetime,open,high,low,close,volume\n'
        '2026-10-19 09:30:00,10,11,9,10.5,100\n'
        '2026-10-19 09:31:00,10.5,11.5,10,11,120\n',
        encoding='utf-8')
    feed = probe._FakeFeed(rows=20, fixture=str(csv))
    frame = feed.klines('SHFE.rb2610', 60, 10)
    assert len(frame) == 2
    assert float(frame['close'].iloc[-1]) == 11.0


def test_client_perf_file_and_web_perf_endpoint(tmp_path, monkeypatch):
    from minibt.desk.app import Desk
    from minibt.desk import web

    target = tmp_path / 'client_perf.json'
    monkeypatch.setenv('MINIBT_DESK_CLIENT_PERF_FILE', str(target))
    desk = Desk(offline=True, port=0)
    desk._on_client_perf({'fcp_ms': 42.5,
                          'longtask': {'p99_ms': 10},
                          'window_s': 5})
    saved = json.loads(target.read_text(encoding='utf-8'))
    assert saved['fcp_ms'] == 42.5
    desk._on_client_perf({'fcp_ms': 50.0})
    assert json.loads(target.read_text(encoding='utf-8'))['fcp_ms'] == 50.0

    thread = threading.Thread(
        target=lambda: web.serve(desk, open_browser=False), daemon=True)
    thread.start()
    try:
        for _ in range(100):
            if getattr(desk, 'url', None):
                break
            time.sleep(0.05)
        conn = http.client.HTTPConnection('127.0.0.1', int(desk.port),
                                          timeout=5)
        try:
            conn.request('GET', '/api/perf', headers={
                'X-Desk-Token': str(getattr(desk, '_web_token', '') or '')})
            resp = conn.getresponse()
            payload = json.loads(resp.read().decode('utf-8'))
            assert resp.status == 200
            assert payload.get('ok') is True
            assert 'client' in (payload.get('data') or {})
            assert (payload['data']['client'].get('fcp_ms')) == 50.0
        finally:
            conn.close()
    finally:
        try:
            desk.close()
        except Exception:
            ...


def test_patch_deduper_fingerprint_and_force():
    from minibt.desk.protocol import PatchDeduper

    deduper = PatchDeduper()
    patch = {'type': 'book', 'symbol': 'X', 'page': 'chart:X',
             'asks': [[1, 10]]}
    assert deduper.unchanged(patch) is False
    assert deduper.unchanged(dict(patch)) is True
    assert deduper.unchanged({**patch, 'asks': [[2, 11]]}) is False
    assert deduper.unchanged({**patch, 'force': True, 'asks': [[2, 11]]}) is False
    assert deduper.unchanged({'type': 'toast', 'text': 'x'}) is False
    assert deduper.unchanged({'type': 'toast', 'text': 'x'}) is False


def test_base_feed_symbol_version_tracks_only_changed_symbol():
    from minibt.desk.feeds import BaseFeed

    class Api:
        def __init__(self):
            self.frames = {'A': _frame(5), 'B': _frame(5)}
            self.changed = self.frames['A']

        def get_kline_serial(self, symbol, cycle, length):
            return self.frames[symbol]

        def wait_update(self, deadline=None):
            return True

        def is_changing(self, obj):
            return obj is self.changed

    api = Api()
    feed = BaseFeed(api=api)
    feed.time_shift_hours = 0
    feed.klines('A', 60)
    feed.klines('B', 60)
    feed.pump_update(0.01)
    assert feed.symbol_version('A') == 1
    assert feed.symbol_version('B') == 0
    api.changed = api.frames['B']
    feed.pump_update(0.01)
    assert feed.symbol_version('A') == 1
    assert feed.symbol_version('B') == 1


def test_position_payload_cache_reuses_unchanged_row_and_sees_updates():
    from minibt.desk.app import Desk

    class Row:
        volume_long = 2
        position_price_long = 10.0
        float_profit_long = 5.0
        volume_short = 0

    class Api:
        def get_position(self, symbol):
            return row

    class Feed:
        api = Api()
        kind = 'futures'

    row = Row()
    feed = Feed()
    desk = Desk(offline=True, allow_trading=False, log_to_stdout=False)
    try:
        desk.feeds = [feed]
        desk.futures = feed
        desk._last_rows = {'SHFE.rb2610': {'last': 10.5}}
        first = desk.position_payload('SHFE.rb2610', feed)
        second = desk.position_payload('SHFE.rb2610', feed)
        assert first == second
        assert first is not second
        row.volume_long = 3
        third = desk.position_payload('SHFE.rb2610', feed)
        assert third != first
        assert third['long']['volume'] == 3.0
    finally:
        desk.close()


def test_perf_report_includes_boot_marks():
    from minibt.desk.app import Desk

    desk = Desk(offline=True, allow_trading=False, log_to_stdout=False)
    try:
        boot = desk.perf_report()['boot']
        assert boot['desk_init_ms'] >= 0
        desk.mark_boot('custom_stage')
        assert desk.perf_report()['boot']['custom_stage'] >= 0
    finally:
        desk.close()


def test_web_static_supports_versioned_cache_gzip_and_etag_304():
    from minibt.desk.app import Desk
    from minibt.desk import web

    desk = Desk(offline=True, port=0)
    thread = threading.Thread(
        target=lambda: web.serve(desk, open_browser=False), daemon=True)
    thread.start()
    try:
        for _ in range(100):
            if getattr(desk, 'url', None):
                break
            time.sleep(0.05)
        assert getattr(desk, 'url', None)
        port = int(desk.port)
        conn = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
        try:
            conn.request('GET', '/static/desk.css?v=test',
                         headers={'Accept-Encoding': 'gzip'})
            resp = conn.getresponse()
            body = resp.read()
            assert resp.status == 200
            assert resp.getheader('Content-Encoding') == 'gzip'
            assert 'immutable' in (resp.getheader('Cache-Control') or '')
            etag = resp.getheader('ETag')
            assert etag
            assert b'.desk-root' in gzip.decompress(body)

            conn.request('GET', '/static/desk.css?v=test',
                         headers={'If-None-Match': etag})
            resp2 = conn.getresponse()
            resp2.read()
            assert resp2.status == 304
            assert resp2.getheader('ETag') == etag
        finally:
            conn.close()
    finally:
        try:
            desk.close()
        except Exception:
            ...
