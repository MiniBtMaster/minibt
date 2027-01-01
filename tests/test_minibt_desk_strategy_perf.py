"""实时策略刷新性能：首拍不重复 init / 同根仍重算 / K线提取缓存 / 旧任务清理 ✓"""
from __future__ import annotations

from types import SimpleNamespace

import pandas as pd

from minibt import Config, Strategy
from minibt.desk.commands_strategy import StrategyCommands
from minibt.desk.strategy_runner import StrategyRunner


def _frame(rows: int = 20, base: float = 100.0, close_last=None):
    close = [base + index for index in range(rows)]
    if close_last is not None:
        close[-1] = float(close_last)
    return pd.DataFrame({
        'datetime': pd.date_range('2026-12-01', periods=rows, freq='1min'),
        'open': close, 'high': [value + 1 for value in close],
        'low': [value - 1 for value in close], 'close': close,
        'volume': [10.0] * rows, 'symbol': 'DCE.pp2701', 'duration': 60,
        'price_tick': 1.0, 'volume_multiple': 10,
    })


def _counter():
    class Counter(Strategy):
        params = {}
        config = Config(on_close=True)
        init_calls = 0

        def __init__(self):
            Counter.init_calls += 1
            self.ma = self.kline.close.rolling(3).mean(lines=['ma'])

        def next(self):
            pass

    return Counter


def test_prepare_then_first_same_frame_skips_init_but_same_bar_recomputes():
    cls = _counter()
    runner = StrategyRunner(cls, symbol='DCE.pp2701', cycle=60)
    frame = _frame(20)
    runner.prepare([('DCE.pp2701', frame)], seed_kline=True)
    assert cls.init_calls == 1
    # prepare 后第一拍仍是同一帧 → 不再重复 __init__ ✓
    assert runner.advance([('DCE.pp2701', frame)]) is True
    assert cls.init_calls == 1
    # 同根 K 线价格变化：必须重跑 __init__，指标线跟随行情 ✓
    changed = frame.copy()
    changed.loc[changed.index[-1], 'close'] = 500.0
    assert runner.advance([('DCE.pp2701', changed)]) is True
    assert cls.init_calls == 2
    # 下一根 K 线也重算 ✓
    assert runner.advance([('DCE.pp2701', _frame(21))]) is True
    assert cls.init_calls == 3


def test_extract_chart_model_reuses_bar_cache_and_updates_last_bar():
    cls = _counter()
    runner = StrategyRunner(cls, symbol='DCE.pp2701', cycle=60)
    frame = _frame(50)
    runner.prepare([('DCE.pp2701', frame)], seed_kline=True)
    from minibt.viz.extract import extract_chart_model
    model = extract_chart_model(runner.strategy)
    assert len(model.bars) == 50
    assert model.bars[-1]['close'] == frame['close'].iloc[-1]
    cache = getattr(runner.strategy.kline, '_chart_bar_records_cache', None)
    assert isinstance(cache, dict) and len(cache.get('bars') or []) == 50
    # 同根 K 线更新：只改最后一行并复用缓存，长度不变 ✓
    changed = frame.copy()
    changed.loc[changed.index[-1], 'close'] = 777.0
    runner.advance([('DCE.pp2701', changed)])
    model2 = extract_chart_model(runner.strategy)
    assert len(model2.bars) == 50
    assert model2.bars[-1]['close'] == 777.0
    # 新 K 线：长度增加，缓存重建 ✓
    runner.advance([('DCE.pp2701', _frame(51))])
    model3 = extract_chart_model(runner.strategy)
    assert len(model3.bars) == 51
    assert model3.meta['bars'] == 51


def test_dispose_cancels_old_live_target_tasks_once():
    cls = _counter()
    runner = StrategyRunner(cls, symbol='DCE.pp2701', cycle=60)
    runner.prepare([('DCE.pp2701', _frame(20))], seed_kline=True)
    calls = []

    class FakeTask:
        def cancel(self):
            calls.append('cancel')

    kline = runner._klines[0]
    kline._tqobjs = {'DCE.pp2701': SimpleNamespace(TargetPosTask=FakeTask())}
    runner.dispose()
    runner.dispose()
    assert calls == ['cancel']


def test_reuse_prepared_frames_for_params_update():
    frame = _frame(30)

    class FakeRunner:
        strategy = object()
        def update_symbols(self):
            return ['DCE.pp2701']

    class FakeDesk:
        def _strategy_frame(self, symbol, info, cycle):
            return frame if symbol == 'DCE.pp2701' else None

    info = {
        'strategy_runner': FakeRunner(),
        'strategy_contracts': ['DCE.pp2701'],
    }
    prepared = StrategyCommands._reuse_realtime_strategy_prepared(
        FakeDesk(), 'DCE.pp2701', info, 60)
    assert prepared and prepared['ok'] is True
    assert prepared['symbol'] == 'DCE.pp2701'
    assert prepared['frame'] is frame
    assert prepared['contracts'] == ['DCE.pp2701']
