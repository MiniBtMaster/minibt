"""P0 主线程减负（2026-12-29）：行为测试（不读源码）✓

覆盖：
1. 实时「添加指标」后台计算（主线程立即返回，算完自动推进）。
2. 内置指标首次 miss 走后台 pending → drain 标脏 → 下次命中缓存。
3. 多格预取在首次异步模式下不再同步等批量 IPC。
4. 指标选择器冷启动后台构建，回调补推完整列表。
5. 周期预警的缓存型源 `ensure_klines` 放后台，主线程不等 3 秒。
6. 二级报价默认不带分笔（仅买卖盘 👁 命中才带）；持仓推送 1s 缓存。
7. 账户面板周期推送：表格短 TTL 复用 + 非当前页错峰。
8. 看盘页 home_update 走 light 缓存路径（不重建全球 / 账户 / 信号）。
"""
from __future__ import annotations

import json
import threading
import time

import pytest

pd = pytest.importorskip('pandas')


def _desk(tmp_path, monkeypatch, **kwargs):
    from minibt.desk import app as appmod, user_prefs

    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    desk = appmod.Desk(offline=True, **kwargs)
    desk.sent = []
    desk.sender = desk.sent.append
    desk._booted = True
    desk.log_to_stdout = False
    desk.log_to_ui = False
    return desk


def _patches(desk):
    out = []
    for script in desk.sent:
        text = str(script)
        if text.startswith('window.__desk.applyPatch('):
            out.append(json.loads(
                text[len('window.__desk.applyPatch('):-2]))
    return out


def _frame(rows=20, base=100.0, symbol='SHFE.ag2612'):
    close = [base + index for index in range(rows)]
    now_ns = int(time.time() * 1_000_000_000)
    start_ns = now_ns - rows * 60 * 1_000_000_000
    return pd.DataFrame({
        'datetime': [start_ns + index * 60 * 1_000_000_000
                     for index in range(rows)],
        'open': close, 'high': [value + 1 for value in close],
        'low': [value - 1 for value in close], 'close': close,
        'volume': [10.0] * rows, 'symbol': symbol, 'duration': 60,
        'price_tick': 1.0, 'volume_multiple': 10,
    })


class _Feed:
    def __init__(self, frame=None, kind='futures'):
        self.frame = frame
        self.kind = kind
        self.channel = kind
        self.api = None

    def available(self):
        return True

    def klines(self, symbol, cycle, length=500):
        return self.frame

    def quotes(self, keys):
        return []

    def name_of(self, symbol):
        return symbol

    def spec(self, symbol):
        return None


def _wait(predicate, timeout=3.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return bool(predicate())


def test_add_indicator_runs_in_background(tmp_path, monkeypatch):
    monkeypatch.setenv('MINIBT_DESK_ADD_INDICATOR_ASYNC', '1')
    desk = _desk(tmp_path, monkeypatch)
    feed = _Feed(_frame())
    tab = 'SHFE.ag2612'
    desk.feeds = [feed]
    desk.futures = feed
    desk.tabs[tab] = {'cycle': 60, 'feed': feed,
                      'layout': {'symbols': [tab],
                                 'cells': [{'symbol': tab}]}}
    seen_thread = []
    started = threading.Event()

    def slow_compute(symbol, frame, builtin, **kwargs):
        seen_thread.append(threading.current_thread().name)
        started.set()
        time.sleep(0.25)
        return {'type': 'indicator', 'symbol': symbol,
                'items': [{'key': 'MA20', 'kind': 'line',
                           'data': [[1, 100.0]]}]}

    monkeypatch.setattr(desk, '_compute_builtin', slow_compute)
    desk._in_command = 'add_indicator'
    t0 = time.monotonic()
    ok = desk._on_add_indicator({'symbol': tab, 'key': 'MA'})
    elapsed = time.monotonic() - t0
    assert ok is True
    assert elapsed < 0.12          # 主线程没有被 0.25s 计算卡住
    assert started.wait(2.0)
    assert seen_thread and seen_thread[0].startswith('desk-ind-add-')
    assert _wait(lambda: bool(desk._outbox))
    desk.flush_outbox()
    assert any(patch.get('type') == 'indicator'
               for patch in _patches(desk))
    assert not desk.tabs[tab].get('_ind_add_busy')
    desk.close()


def test_builtin_first_miss_is_pending_and_drains_cell(
        tmp_path, monkeypatch):
    monkeypatch.setenv('MINIBT_DESK_BUILTIN_ASYNC', '1')
    monkeypatch.setenv('MINIBT_DESK_BUILTIN_FIRST_ASYNC', '1')
    desk = _desk(tmp_path, monkeypatch)
    monkeypatch.setattr(desk, '_can_offload', lambda *a, **k: True)
    monkeypatch.setattr(desk, '_offload_disabled', lambda: False)

    class FakeClient:
        def __init__(self):
            self.sync_calls = 0
            self.async_calls = []

        def call_readonly(self, *args, **kwargs):
            self.sync_calls += 1
            raise AssertionError('首次 miss 不应同步 call_readonly')

        def call_async(self, op, args, on_event=None, on_done=None):
            self.async_calls.append((op, args, on_done))
            return object()

    client = FakeClient()
    monkeypatch.setattr(desk, '_compute_worker_client', lambda: client)
    frame = _frame(20)
    info = {}
    t0 = time.monotonic()
    first = desk._compute_builtin(
        'SHFE.ag2612', frame, [{'key': 'MA', 'params': {}}],
        frame_key='cell:SHFE.ag2612:SHFE.ag2612:60',
        async_owner=info, async_cell=1)
    assert time.monotonic() - t0 < 0.1
    assert first.get('pending') is True
    assert first.get('pending_keys') == ['MA']
    assert client.sync_calls == 0
    assert len(client.async_calls) == 1
    op, args, on_done = client.async_calls[0]
    assert op == 'indicator_compute'
    on_done({
        'ok': True,
        'payload': {
            'type': 'indicator', 'symbol': 'SHFE.ag2612',
            'items': [{'key': 'MA20', 'kind': 'line',
                       'data': [[1, 100.0]]}],
        },
        'errors': {},
    }, None)
    desk._drain_builtin_results()
    assert info.get('_cell_ind_dirty', {}).get(1) is True
    assert info.get('_kline_cheap_state') is None
    again = desk._compute_builtin(
        'SHFE.ag2612', frame, [{'key': 'MA', 'params': {}}],
        frame_key='cell:SHFE.ag2612:SHFE.ag2612:60',
        async_owner=info, async_cell=1)
    assert again.get('pending') is None
    assert again['items'][0]['key'] == 'MA20'
    assert client.sync_calls == 0
    desk.close()


def test_prefetch_cell_builtins_skips_sync_batch_in_first_async(
        tmp_path, monkeypatch):
    monkeypatch.setenv('MINIBT_DESK_BUILTIN_ASYNC', '1')
    monkeypatch.setenv('MINIBT_DESK_BUILTIN_FIRST_ASYNC', '1')
    desk = _desk(tmp_path, monkeypatch)
    monkeypatch.setattr(desk, '_can_offload', lambda *a, **k: True)
    monkeypatch.setattr(desk, '_offload_disabled', lambda: False)

    class BadClient:
        def call_readonly(self, *args, **kwargs):
            raise AssertionError('不应同步批量 IPC')

    monkeypatch.setattr(desk, '_compute_worker_client', lambda: BadClient())
    symbols = ['SHFE.ag2612', 'SHFE.au2612', 'SHFE.cu2612']
    info = {
        'cycle': 60,
        'layout': {
            'cols': 3, 'rows': 1, 'symbols': symbols,
            'cells': [
                {'symbol': symbols[0], 'indicators': []},
                {'symbol': symbols[1],
                 'indicators': [{'key': 'MA', 'params': {}}]},
                {'symbol': symbols[2],
                 'indicators': [{'key': 'EMA', 'params': {}}]},
            ],
        },
    }
    assert desk._prefetch_cell_builtins('SHFE.ag2612', info, {}) is None
    desk.close()


def test_indicator_picker_async_returns_then_callback(tmp_path, monkeypatch):
    monkeypatch.setenv('MINIBT_DESK_PICKER_ASYNC', '1')
    desk = _desk(tmp_path, monkeypatch)
    from minibt.desk import indicator_catalog as cat
    from minibt.desk import personal as pi

    rows = [{'key': f'k{index}', 'label': f'K{index}',
             'group': 'PandasTA', 'prefix': 'pta',
             'section': 'pta', 'overlap': False, 'params': []}
            for index in range(7)]
    state = {'ready': False}
    callbacks = []

    def fake_async(on_ready=None, refresh=False):
        callbacks.append(on_ready)
        if state['ready']:
            return rows
        return []

    monkeypatch.setattr(cat, 'catalog_async', fake_async)
    monkeypatch.setattr(pi, 'scan_async',
                        lambda *a, **k: [])
    desk._on_indicator_picker({'reload': False})
    first = [p for p in _patches(desk)
             if p.get('type') == 'indicator_picker']
    assert len(first) == 1
    assert first[0]['items'] == []
    assert first[0]['loading'] is True
    assert callbacks and callbacks[0] is not None
    state['ready'] = True
    callbacks[0](rows)
    second = [p for p in _patches(desk)
              if p.get('type') == 'indicator_picker']
    assert len(second) >= 2
    assert len(second[-1]['items']) == 7
    assert second[-1]['loading'] is False
    desk.close()


def test_alert_series_ensure_is_warmed_in_background(
        tmp_path, monkeypatch):
    monkeypatch.setenv('MINIBT_DESK_ALERTS_ASYNC', '1')
    desk = _desk(tmp_path, monkeypatch)
    frame = _frame(3, symbol='GLOBAL.SPX')
    frame['duration'] = 86400
    entered = threading.Event()
    threads = []

    class GlobalFeed(_Feed):
        def __init__(self):
            super().__init__(frame=None, kind='global')

        def ensure_klines(self, symbol, cycle, length=500, timeout=3.0):
            threads.append(threading.current_thread().name)
            entered.set()
            time.sleep(0.25)
            return frame

    feed = GlobalFeed()
    desk.feeds = [feed]
    desk.globals = feed
    t0 = time.monotonic()
    got = desk._alert_series_frame('GLOBAL.SPX', 86400)
    assert time.monotonic() - t0 < 0.12   # 主线程没有等 0.25s ensure
    assert got is None
    assert entered.wait(2.0)
    assert threads and threads[0] == 'desk-alert-series'
    cache = desk.alert_series_cache()

    def ready():
        frame = (cache._entries.get(('GLOBAL.SPX', 86400)) or {}).get('frame')
        return frame is not None and len(frame) == 3

    assert _wait(ready, 2.0)
    assert len(desk._alert_series_frame('GLOBAL.SPX', 86400)) == 3
    desk.close()


def test_watch_payload_book_ticks_only_when_watched(
        tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    feed = _Feed(_frame(), kind='futures')
    tab = 'SHFE.ag2612'
    desk.feeds = [feed]
    desk.futures = feed
    desk.tabs[tab] = {'cycle': 60, 'feed': feed}
    calls = []

    def fake_book(symbol, feed=None, ticks=True, levels=None):
        calls.append(ticks)
        return {'type': 'book', 'symbol': symbol, 'ticks': []}

    monkeypatch.setattr(desk, 'book_payload', fake_book)
    monkeypatch.setattr(desk, '_cached_position_for_push',
                        lambda *a, **k: {'type': 'position'})
    monkeypatch.setattr(desk, 'orders_payload',
                        lambda *a, **k: {'type': 'orders'})
    desk._book_watch = {}
    desk._push_watch_payloads(tab, tab, feed)
    assert calls[-1] is False            # 默认不拉同步阻塞的分笔
    desk._book_watch = {f'chart:{tab}': {'0': tab}}
    desk._push_watch_payloads(tab, tab, feed)
    assert calls[-1] is True             # 打开买卖盘 👁 才带分笔
    desk._book_watch = {}
    desk._on_book_shown({'page': f'chart:{tab}~2', 'on': True,
                         'silent': True})
    desk._push_watch_payloads(tab, tab, feed)
    assert calls[-1] is True             # 右侧二级报价面板打开也带分笔
    desk._on_book_shown({'page': f'chart:{tab}~2', 'on': False,
                         'silent': True})
    desk._push_watch_payloads(tab, tab, feed)
    assert calls[-1] is False
    desk.close()


def test_position_push_cache_ttl_and_invalidation(tmp_path, monkeypatch):
    monkeypatch.setenv('MINIBT_DESK_PUSH_CACHE', '1')
    desk = _desk(tmp_path, monkeypatch)
    calls = []

    def fake_position(symbol, feed=None):
        calls.append(symbol)
        return {'type': 'position', 'symbol': symbol, 'long': {'volume': 1}}

    monkeypatch.setattr(desk, 'position_payload', fake_position)
    feed = _Feed()
    first = desk._cached_position_for_push('SHFE.ag2612', feed)
    second = desk._cached_position_for_push('SHFE.ag2612', feed)
    assert len(calls) == 1
    assert first == second and first is not second
    desk.invalidate_orders_cache('SHFE.ag2612')
    desk._cached_position_for_push('SHFE.ag2612', feed)
    assert len(calls) == 2
    desk.close()


def test_refresh_docks_tables_ttl_and_stagger(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    calls = []

    def fake_patch(symbol='', page='', **kwargs):
        calls.append((symbol, page, kwargs.get('tables_ttl')))
        return {'type': 'account', 'symbol': symbol, 'page': page}

    monkeypatch.setattr(desk, '_account_patch', fake_patch)
    monkeypatch.setattr(desk, '_push_orders', lambda *a, **k: None)
    for symbol in ('SHFE.a', 'SHFE.b', 'SHFE.c'):
        desk.tabs[symbol] = {'cycle': 60}
    desk.ui_state = {'page': 'chart:SHFE.a'}
    desk._dock_at = 0.0
    desk._refresh_docks()
    first = list(calls)
    assert first
    assert all(item[2] == 3.0 for item in first)
    assert len(first) <= 4               # 非当前页每拍最多补 3 页
    assert first[0][1] == 'chart:SHFE.a'
    calls.clear()
    desk._dock_at = 0.0
    desk._refresh_docks()
    assert [item[1] for item in calls] == ['chart:SHFE.a']
    desk.close()


def test_refresh_home_light_on_chart_page(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    desk._home_active = False
    desk.ui_state = {'chart': True, 'page': 'chart:SHFE.ag2612',
                     'symbol': 'SHFE.ag2612'}
    desk._home_at = 0.0
    desk._home_extra = []

    def boom(*args, **kwargs):
        raise AssertionError('看盘页不需要重建全球 / 账户 / 信号')

    monkeypatch.setattr(desk, 'global_payload', boom)
    monkeypatch.setattr(desk, 'home_account', boom)
    desk._refresh_home()
    patches = _patches(desk)
    assert patches and patches[-1]['type'] == 'home_update'
    assert patches[-1].get('watchlist') == []
    assert 'global' not in patches[-1] and 'account' not in patches[-1]
    desk.close()

def test_signal_alert_snapshot_runs_in_background(
        tmp_path, monkeypatch):
    monkeypatch.setenv('MINIBT_DESK_ALERTS_ASYNC', '1')
    desk = _desk(tmp_path, monkeypatch)
    frame = _frame(20)
    monkeypatch.setattr(desk, '_alert_series_frame',
                        lambda symbol, cycle: frame)
    monkeypatch.setattr(desk, '_alert_last_price',
                        lambda symbol, alert: 123.0)
    from minibt.desk import ta as ta_mod
    started = threading.Event()
    threads = []

    def slow_snapshot(frame_arg, rows=None):
        threads.append(threading.current_thread().name)
        started.set()
        time.sleep(0.25)
        return {'groups': [{'rows': [{'signal': 1}]}]}

    monkeypatch.setattr(ta_mod, 'snapshot', slow_snapshot)
    alert = {
        'id': 1, 'symbol': 'SHFE.ag2612', 'cycle': 60, 'page': '',
        'account': '', 'kind': 'signal', 'key': 'MA',
        'op': 'buy', 'signal': {}, 'fired': False, 'paused': False,
        'repeat': False,
    }
    t0 = time.monotonic()
    hit, last = desk._signal_alert_hit(alert)
    assert time.monotonic() - t0 < 0.12
    assert hit is False and last is None
    assert started.wait(2.0)
    assert threads and threads[0] == 'desk-alert-signal'
    assert _wait(lambda: bool(getattr(desk, '_alert_signal_cache', {})))
    hit, last = desk._signal_alert_hit(alert)
    assert hit is True and last == 123.0
    desk.close()
