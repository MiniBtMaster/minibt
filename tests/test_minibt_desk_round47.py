"""第 47 轮：新 K 线内置指标缓存 / 滑动窗口增量 / 策略 TargetPosTask 重用修复 ✓"""
from __future__ import annotations

from types import SimpleNamespace

pd = __import__('pytest').importorskip('pandas')


def _frame(rows=20, last_close=None, shift=0, symbol='DCE.pp2701'):
    close = [100.0 + index * 0.5 for index in range(rows)]
    if last_close is not None:
        close[-1] = float(last_close)
    start_ns = 1_700_000_000_000_000_000 + int(shift) * 60_000_000_000
    return pd.DataFrame({
        'datetime': [start_ns + index * 60_000_000_000
                     for index in range(rows)],
        'open': close, 'high': [value + 0.5 for value in close],
        'low': [value - 0.5 for value in close], 'close': close,
        'volume': [10.0] * rows, 'symbol': symbol, 'duration': 60,
        'price_tick': 0.1, 'volume_multiple': 10.0,
    })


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


def test_builtin_cache_new_bar_bypasses_stale_and_same_bar_still_stale(
        tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    monkeypatch.setenv('MINIBT_DESK_BUILTIN_ASYNC', '1')
    monkeypatch.setenv('MINIBT_DESK_BUILTIN_FIRST_ASYNC', '1')
    monkeypatch.setattr(desk, '_can_offload', lambda *a, **k: True)
    monkeypatch.setattr(desk, '_offload_disabled', lambda: False)

    class FakeClient:
        def __init__(self):
            self.sync_calls = 0
            self.async_calls = []

        def call_readonly(self, op, args, timeout=180.0):
            self.sync_calls += 1
            return {
                'ok': True,
                'payload': {
                    'type': 'indicator', 'symbol': args.get('symbol'),
                    'items': [{'key': 'MACD_HIST', 'kind': 'hist',
                               'data': [[int(self.sync_calls) + 10, 200.0]]}],
                },
                'errors': {},
            }

        def call_async(self, op, args, on_event=None, on_done=None):
            self.async_calls.append((args, on_done))
            return object()

    client = FakeClient()
    monkeypatch.setattr(desk, '_compute_worker_client', lambda: client)
    info = {}
    builtin = [{'key': 'MACD', 'params': {}}]
    frame1 = _frame(20)
    first = desk._compute_builtin(
        'X', frame1, builtin, frame_key='chart:X', async_owner=info)
    assert first.get('pending') is True and client.sync_calls == 0
    assert len(client.async_calls) == 1
    client.async_calls[0][1]({
        'ok': True,
        'payload': {
            'type': 'indicator', 'symbol': 'X',
            'items': [{'key': 'MACD_HIST', 'kind': 'hist',
                       'data': [[1, 100.0]]}],
        },
        'errors': {},
    }, None)
    desk._drain_builtin_results()
    cached = desk._compute_builtin(
        'X', frame1, builtin, frame_key='chart:X', async_owner=info)
    assert cached['items'][0]['data'] == [[1, 100.0]]
    assert client.sync_calls == 0

    # 新 K 线（窗口时间整体后移一根）→ 不能返回旧值 / pending，必须同步新算 ✓
    frame2 = _frame(20, shift=1)
    fresh = desk._compute_builtin(
        'X', frame2, builtin, frame_key='chart:X', async_owner=info)
    assert fresh.get('pending') is None
    assert fresh['items'][0]['data'] == [[11, 200.0]]
    assert client.sync_calls == 1
    assert len(client.async_calls) == 1

    # 同一根 K 线内只有报价变化 → 仍然允许先返回旧值（stale-while-refresh）✓
    frame2b = frame2.copy()
    frame2b.loc[frame2b.index[-1], 'close'] = 777.0
    stale = desk._compute_builtin(
        'X', frame2b, builtin, frame_key='chart:X', async_owner=info)
    assert stale['items'][0]['data'] == [[11, 200.0]]
    assert client.sync_calls == 1
    assert len(client.async_calls) == 2
    desk.close()


def test_refresh_indicator_last_rejects_sliding_window(tmp_path, monkeypatch):
    desk = _desk(tmp_path, monkeypatch)
    monkeypatch.setattr(desk, '_can_offload', lambda *a, **k: False)
    tab = 'DCE.pp2701'
    info = desk.tabs.setdefault(tab, {})
    info.update({
        'cycle': 60,
        'indicators': [{'key': 'MA', 'params': {'length': 3}}],
        'layout': {'cols': 1, 'rows': 1, 'symbols': [tab],
                   'cells': [{'symbol': tab, 'indicators': []}]},
    })
    from minibt.desk import protocol

    frame1 = _frame(20)
    bars1 = protocol.bars_from_frame(frame1)
    desk._refresh_indicators(tab, info, bars1, frame1)
    first_cache = dict(info.get('_ind_cache') or {})
    assert first_cache['first'] == int(frame1['datetime'].iloc[0])
    assert len(first_cache['items'][0]['data']) == 18

    # 窗口滑动：丢掉最旧一根、尾部加一根新 K 线（长度仍 20）✓
    frame2 = _frame(21, shift=1).iloc[1:].reset_index(drop=True)
    bars2 = protocol.bars_from_frame(frame2)
    assert int(frame2['datetime'].iloc[0]) != first_cache['first']
    assert desk._refresh_indicator_last(
        tab, info, frame2, count=2, frame_cycle=60) is False
    desk._refresh_indicators(tab, info, bars2, frame2)
    cache = info.get('_ind_cache') or {}
    assert cache['first'] == int(frame2['datetime'].iloc[0])
    data = cache['items'][0]['data']
    assert len(data) == 18                      # 不增长（3000→3001 会错位 / Value is null）
    assert data[-1][0] == int(frame2['datetime'].iloc[-1]) // 1_000_000_000
    desk.close()


def test_dispose_clears_shared_target_task_for_readd(tmp_path, monkeypatch):
    from minibt._parts.account import TqObjs
    from minibt.desk.strategy_runner import StrategyRunner
    from minibt import Config, Strategy

    class FakeTask:
        def __init__(self):
            self.c_called = False
            self.targets = []

        def cancel(self):
            self.c_called = True

        def is_finished(self):
            return False                 # 天勤：cancel 后事件循环未回收前仍 False ✓

        def set_target_volume(self, value):
            if getattr(self, '_minibt_canceled', False):
                raise Exception('已经结束的 TargetPosTask 实例不可以再设置手数。')
            self.targets.append(value)

    class FakeApi:
        def __init__(self):
            self.current = None
            self.released = False
            self.created = 0

        def target_pos_task(self, symbol):
            if self.current is None or self.released:
                self.current = FakeTask()
                self.created += 1
                self.released = False
            return self.current

        def get_quote(self, symbol):
            return SimpleNamespace()

        def get_position(self, symbol, **kwargs):
            return SimpleNamespace()

    api = FakeApi()
    tqobj = object.__new__(TqObjs)
    tqobj.symbol = 'DCE.pp2701'
    tqobj.account = None
    tqobj._api = api
    tqobj.Quote = None
    tqobj.Position = None
    tqobj.TargetPosTask = None
    tqobj.__post_init__()
    old_task = tqobj.TargetPosTask

    class S(Strategy):
        params = {}
        config = Config(on_close=True)

        def __init__(self):
            self.ma = self.kline.close.rolling(3).mean(lines=['ma'])

        def next(self):
            pass

    runner = StrategyRunner(S, symbol='DCE.pp2701', cycle=60)
    runner.prepare([_frame(20)], seed_kline=True)
    runner._klines[0]._tqobjs = {'DCE.pp2701': tqobj}
    runner.dispose()
    assert old_task.c_called is True
    assert getattr(old_task, '_minibt_canceled', False) is True
    assert tqobj.TargetPosTask is None
    # 旧任务还在天勤单例里（未回收）→ 不能返回旧实例 ✓
    assert tqobj.ensure_target_pos_task() is None
    assert tqobj.TargetPosTask is None
    # 事件循环回收旧任务后 → 重新「加到图表」/下单拿到全新可用任务 ✓
    api.released = True
    fresh = tqobj.ensure_target_pos_task()
    assert fresh is not None and fresh is not old_task
    fresh.set_target_volume(1)
    assert fresh.targets == [1]
    assert api.created == 2


def test_live_strategy_uses_ensure_target_task_fallback(monkeypatch):
    """策略实盘下单优先走 ``ensure_target_pos_task()``（旧 Task 已结束也能恢复 ✓）"""
    from minibt.strategy.strategy import Strategy

    class Fresh:
        def __init__(self):
            self.targets = []

        def set_target_volume(self, value):
            self.targets.append(value)

    fresh = Fresh()
    tqobj = SimpleNamespace(
        Position=SimpleNamespace(pos=0, float_profit=0.0),
        TargetPosTask=SimpleNamespace(set_target_volume=lambda _v: (_ for _ in ()).throw(
            Exception('已经结束的 TargetPosTask 实例不可以再设置手数。'))),
        ensure_target_pos_task=lambda: fresh,
    )
    data = SimpleNamespace(symbol='DCE.pp2701')
    fake_strategy = SimpleNamespace(
        _btklinedataset=SimpleNamespace(default_kline=data),
        _tqobjs={'DCE.pp2701': tqobj},
        _nonblocking_live_orders=True,
    )
    Strategy._set_target_size_live_trading(
        fake_strategy, data=data, size=1)
    assert fresh.targets == [1]
