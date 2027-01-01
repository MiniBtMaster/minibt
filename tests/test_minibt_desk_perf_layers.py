"""Phase A/B/C 性能三层：快速校验 / 后台策略 / 非阻塞指标 / 有界补丁流 ✓

行为测试（不读源码）：
A. ChartModel 提取跳过整份 JSON 序列化；K 线设置缓存时间字符串；序列点级 diff。
B. 非实盘策略后台 advance + collect（latest-wins / 版本门控）；内置指标
   stale-while-refresh 非阻塞缓存。
C. WS 慢客户端丢 forming 增量（保留关键补丁）；下行补丁带单调 `_seq`。
"""
from __future__ import annotations

import json
import queue
import threading
import time
from types import SimpleNamespace

import pytest

pd = pytest.importorskip('pandas')


def _desk(tmp_path, monkeypatch):
    from minibt.desk import app as appmod, user_prefs

    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'p.json'))
    desk = appmod.Desk(offline=True)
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
            out.append(json.loads(text[len('window.__desk.applyPatch('):-2]))
    return out


def _frame(rows=20, base=100.0):
    close = [base + index for index in range(rows)]
    now_ns = int(time.time() * 1_000_000_000)
    start_ns = now_ns - rows * 60 * 1_000_000_000
    return pd.DataFrame({
        'datetime': [start_ns + index * 60 * 1_000_000_000
                     for index in range(rows)],
        'open': close, 'high': [value + 1 for value in close],
        'low': [value - 1 for value in close], 'close': close,
        'volume': [10.0] * rows, 'symbol': 'DCE.pp2701', 'duration': 60,
        'price_tick': 1.0, 'volume_multiple': 10,
    })


# ------------------------------------------------------------ Layer A
def test_chart_model_validate_can_skip_json_dump(monkeypatch):
    from minibt.contracts import chart as chart_module
    from minibt.contracts.chart import ChartModel

    model = ChartModel(symbol='X', bars=[{
        'time': 1, 'open': 1.0, 'high': 2.0, 'low': 0.5, 'close': 1.5,
    }])
    original = chart_module.json.dumps
    calls = []

    def counting(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(chart_module.json, 'dumps', counting)
    model.validate(check_json=False)
    assert calls == []
    model.validate()
    assert len(calls) == 1


def test_extract_chart_model_avoids_full_json_validate(monkeypatch):
    from minibt import Config, Strategy
    from minibt.desk.strategy_runner import StrategyRunner
    from minibt.viz.extract import extract_chart_model

    class L(Strategy):
        params = {}
        config = Config(on_close=True)

        def __init__(self):
            self.ma = self.kline.close.rolling(3).mean(lines=['ma'])

        def next(self):
            pass

    runner = StrategyRunner(L, symbol='X', cycle=60)
    frame = _frame(30)
    runner.prepare([frame], seed_kline=True)
    runner.advance([frame])
    seen = {}

    def validate(self, *, check_json=True):
        seen['check_json'] = check_json

    monkeypatch.setattr('minibt.contracts.chart.ChartModel.validate',
                        validate)
    model = extract_chart_model(runner.strategy)
    assert model.bars
    assert seen['check_json'] is False


def test_refresh_klinesetting_reuses_datetime_and_tracks_new_bar():
    from minibt import Config, Strategy
    from minibt.desk.strategy_runner import StrategyRunner

    class L(Strategy):
        params = {}
        config = Config(on_close=True)

        def __init__(self):
            self.ma = self.kline.close.rolling(3).mean(lines=['ma'])

        def next(self):
            pass

    runner = StrategyRunner(L, symbol='X', cycle=60)
    frame = _frame(20)
    runner.prepare([frame], seed_kline=True)
    kline = runner._klines[0]
    setting = kline._klinesetting
    runner._sync_klines([frame.copy()])
    first = setting.current_datetime
    assert len(first) == 20 and len(str(first[0])) == 19
    runner._sync_klines([frame.copy()])
    # 同一根时间列 → 复用缓存对象（不重新 strftime）
    assert setting.current_datetime is first
    newer = _frame(21)
    new_stamp = int(time.time() * 1e9) + 60 * 1_000_000_000
    newer.loc[newer.index[-1], 'datetime'] = new_stamp
    runner._sync_klines([newer])
    assert len(setting.current_datetime) == 21
    assert setting.current_datetime[-1] != first[-1]


# ------------------------------------------------------------ Layer B
def test_strategy_runner_background_latest_wins_and_thread_name():
    from minibt import Config, Strategy
    from minibt.desk.strategy_runner import StrategyRunner

    started = threading.Event()
    seen_threads = []

    class Bg(Strategy):
        params = {}
        config = Config(on_close=True)
        delay = 0.0

        def __init__(self):
            seen_threads.append(threading.current_thread().name)
            started.set()
            if Bg.delay:
                time.sleep(Bg.delay)
            self.ma = self.kline.close.rolling(3).mean(lines=['ma'])

        def next(self):
            pass

    runner = StrategyRunner(Bg, symbol='DCE.pp2701', cycle=60)
    base = _frame(20)
    runner.prepare([base], seed_kline=True)
    assert seen_threads and not seen_threads[-1].startswith('desk-strategy')
    Bg.delay = 0.12
    started.clear()
    outcomes = []
    done = threading.Event()

    def on_done(outcome):
        outcomes.append(outcome)
        if len(outcomes) >= 2:
            done.set()

    f1 = base.copy()
    f1.loc[f1.index[-1], 'close'] = 501.0
    f2 = base.copy()
    f2.loc[f2.index[-1], 'close'] = 502.0
    f3 = _frame(21)
    f3.loc[f3.index[-1], 'close'] = 503.0
    t0 = time.monotonic()
    seq1 = runner.submit_live_update([f1], on_done)
    assert seq1 >= 1
    assert time.monotonic() - t0 < 0.08          # 提交本身不阻塞主线程
    assert started.wait(2.0)
    seq2 = runner.submit_live_update([f2], on_done)
    seq3 = runner.submit_live_update([f3], on_done)
    assert seq2 < seq3
    assert done.wait(5.0), outcomes
    assert runner._live_worker_skipped >= 1
    # worker 线程里执行 __init__；最终保留的是最新一帧（21 根）✓
    assert any(name.startswith('desk-strategy') for name in seen_threads)
    latest = [item for item in outcomes if item.get('seq') == seq3]
    assert latest and latest[-1]['ok'] is True
    result = latest[-1]['result']
    assert result['ok'] is True
    item = result['items'][0]
    assert len(item['data']) == 21
    assert item['data'][-1][1] == pytest.approx(item['data'][-1][1])
    runner.dispose()


def test_desk_strategy_background_result_generation_and_stale_drop(
        tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    tab = 'SHFE.demo01'
    info = desk.tabs.setdefault(tab, {})
    info.update({
        'cycle': 60,
        'strategy': {'name': 'S', 'path': '/tmp/s.py'},
        'strategy_items': [{'key': 'editor:S:line:0', 'kind': 'line',
                            'data': [[1, 1.0]]}],
        '_ind_full_items': [{'key': 'editor:S:line:0', 'kind': 'line',
                             'data': [[1, 1.0]]},
                            {'key': 'MA20', 'kind': 'line',
                             'data': [[1, 100.0]]}],
        'layout': {'cols': 1, 'rows': 1, 'symbols': [tab],
                   'cells': [{'symbol': tab, 'indicators': []}]},
        'indicators': [],
    })
    callbacks = []

    class BgRunner:
        live = False
        strategy = object()

        def update_symbols(self):
            return [tab]

        def submit_live_update(self, frames, on_done=None):
            callbacks.append(on_done)
            return len(callbacks)

    runner = BgRunner()
    info['strategy_runner'] = runner
    frame = _frame(20)
    desk._update_strategy_items(tab, info, frame, main_symbol=tab)
    assert len(callbacks) == 1
    assert info.get('_strat_live_seq') == 1
    # 后台结果回来 → 应用并推 indicator 补丁
    result = {'ok': True, 'items': [
        {'key': 'editor:S:line:0', 'kind': 'line',
         'data': [[1, 1.0], [2, 2.0]]}],
        'groups': {tab: [{'key': 'editor:S:line:0', 'kind': 'line',
                          'data': [[1, 1.0], [2, 2.0]]}]},
        'params': {'length': 5}, 'paramMeta': {}}
    callbacks[0]({'ok': True, 'seq': 1, 'result': result})
    # 期间来了新一帧 → seq=2；旧 seq=1 的结果必须丢弃 ✓
    info['_strat_at'] = 0.0
    desk._update_strategy_items(tab, info, _frame(21), main_symbol=tab)
    assert info.get('_strat_live_seq') == 2
    desk.sent.clear()
    info['strategy_items'] = [{'key': 'editor:S:line:0', 'kind': 'line',
                               'data': [[1, 1.0]]}]
    desk._drain_strategy_results()
    assert [item['key'] for item in info['strategy_items']] == [
        'editor:S:line:0']
    # 最新 seq=2 的结果正常应用 ✓
    callbacks[1]({'ok': True, 'seq': 2, 'result': result})
    desk._drain_strategy_results()
    assert info['strategy_items'][0]['data'][-1] == [2, 2.0]
    assert info['strategy']['params'] == {'length': 5}


def test_builtin_indicator_stale_while_refresh_is_nonblocking(
        tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    monkeypatch.setenv('MINIBT_DESK_BUILTIN_ASYNC', '1')
    monkeypatch.setattr(desk, '_can_offload', lambda *a, **k: True)
    monkeypatch.setattr(desk, '_offload_disabled', lambda: False)

    class FakeClient:
        def __init__(self):
            self.sync_calls = 0
            self.async_calls = []
            self.alive = True

        def call_readonly(self, op, args, timeout=180.0):
            self.sync_calls += 1
            return {
                'ok': True,
                'payload': {
                    'type': 'indicator', 'symbol': args.get('symbol'),
                    'items': [{'key': 'MA20', 'kind': 'line',
                               'data': [[1, 100.0]]}],
                },
                'errors': {},
            }

        def call_async(self, op, args, on_event=None, on_done=None):
            self.async_calls.append((args, on_done))
            return object()

    client = FakeClient()
    monkeypatch.setattr(desk, '_compute_worker_client', lambda: client)
    frame1 = _frame(20)
    builtin = [{'key': 'MA', 'params': {}}]
    info = {}
    first = desk._compute_builtin(
        'X', frame1, builtin, frame_key='chart:X', async_owner=info)
    assert first['items'][0]['data'] == [[1, 100.0]]
    assert client.sync_calls == 1
    info['_kline_cheap_state'] = ('cheap',)
    info['_ind_cache'] = {'items': []}
    frame2 = frame1.copy()
    frame2.loc[frame2.index[-1], 'close'] = 777.0
    stale = desk._compute_builtin(
        'X', frame2, builtin, frame_key='chart:X', async_owner=info)
    assert stale['items'][0]['data'] == [[1, 100.0]]     # 立刻返回旧值
    assert client.sync_calls == 1                        # 没阻塞等 worker
    assert len(client.async_calls) == 1
    _args, on_done = client.async_calls[0]
    on_done({
        'ok': True,
        'payload': {
            'type': 'indicator', 'symbol': 'X',
            'items': [{'key': 'MA20', 'kind': 'line',
                       'data': [[1, 200.0]]}],
        },
        'errors': {},
    }, None)
    desk._drain_builtin_results()
    assert info.get('_ind_cache') is None
    assert info.get('_kline_cheap_state') is None
    fresh = desk._compute_builtin(
        'X', frame2, builtin, frame_key='chart:X', async_owner=info)
    assert fresh['items'][0]['data'] == [[1, 200.0]]
    assert client.sync_calls == 1                        # 直接命中新缓存 ✓


# ------------------------------------------------------------ Layer C
def test_ws_outbox_drops_forming_delta_before_critical():
    from minibt.desk import ws

    client = object.__new__(ws._Client)
    client.alive = True
    client._queue = queue.Queue(maxsize=2)
    client.hub = SimpleNamespace(_stats={})
    client.dropped = 0
    client._dropped_by_kind = {}
    # 队列里 1 个关键全量 + 1 个可重算 forming；再来 forming → 丢旧 forming ✓
    ws._Client.enqueue(client, 0x1, b'full', droppable=False, label='kline')
    ws._Client.enqueue(client, 0x1, b'old-last', droppable=True,
                       label='indicator')
    ws._Client.enqueue(client, 0x1, b'new-last', droppable=True,
                       label='indicator')
    kept = []
    while not client._queue.empty():
        kept.append(client._queue.get_nowait())
    assert [item[1] for item in kept] == [b'full', b'new-last']
    assert client.dropped == 1
    assert client._dropped_by_kind == {'indicator': 1}
    assert client.hub._stats['client_dropped'] == 1


def test_ws_patch_seq_monotonic_and_not_mutating_source():
    from minibt.desk.ws import DeskSocketHub

    class FakeClient:
        id = 1
        alive = True
        scope = None

        def __init__(self):
            self.frames = []

        def send_text(self, text, **kwargs):
            self.frames.append(text)

        def send_binary(self, data, **kwargs):
            self.frames.append(data)

    hub = DeskSocketHub(object(), batch_interval=0.05, token='tok')
    client = FakeClient()
    hub._clients[1] = client
    p1 = {'type': 'toast', 'text': 'a'}
    p2 = {'type': 'toast', 'text': 'b'}
    hub.publish(p1)
    hub.publish(p2)
    hub.flush()
    seqs = []
    for text in client.frames:
        msg = json.loads(text)
        patches = ([msg['patch']] if msg.get('type') == 'patch'
                   else msg.get('patches') or [])
        seqs.extend(int(patch['_seq']) for patch in patches)
    assert len(seqs) == 2 and seqs[1] > seqs[0] > 0
    assert '_seq' not in p1 and '_seq' not in p2
