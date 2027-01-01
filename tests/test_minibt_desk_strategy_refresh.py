"""策略初始化 / 逻辑 next 的分频与 on_close（上一根完成后再跑）✓"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from minibt import Config, LocalDatas, Strategy
from minibt.desk.strategy_runner import StrategyRunner


def _frame(rows=12, base=100.0):
    close = [base + index * 0.5 for index in range(rows)]
    return pd.DataFrame({
        'datetime': pd.date_range('2024-01-01', periods=rows, freq='1min'),
        'open': close, 'high': [value + 1 for value in close],
        'low': [value - 1 for value in close], 'close': close,
        'volume': [10.0] * rows, 'symbol': 'test', 'duration': 60,
        'price_tick': 1.0, 'volume_multiple': 10,
    })


def _strategy():
    class Counter(Strategy):
        params = {}
        config = Config(on_close=True)
        init_calls = 0
        next_calls = 0
        last_index = -1

        def __init__(self):
            Counter.init_calls += 1
            self.data = self.get_kline(LocalDatas.test)

        def next(self):
            Counter.next_calls += 1
            Counter.last_index = int(getattr(self, '_btindex', -1))

    return Counter


def _runner(strategy_cls):
    runner = StrategyRunner(strategy_cls, symbol='test', cycle=60)
    runner.prepare([('test', _frame(12))], seed_kline=True)
    return runner


def test_on_close_runs_next_on_previous_completed_bar():
    cls = _strategy()
    runner = _runner(cls)
    frame = _frame(12)
    # 第一拍：__init__ 后按**上一根已完成**的 K 线跑一次 next（index 11）✓
    assert runner.advance([frame]) is True
    assert cls.init_calls >= 1
    assert cls.next_calls == 1
    assert cls.last_index == 10
    # 同一根 K 线：继续更新指标，但不重复跑 next
    assert runner.advance([frame]) is True
    assert cls.next_calls == 1
    # 新 K 线出现：on_close=True → 跑**上一根**（index 11），不是新的一根 12
    frame2 = _frame(13)
    assert runner.advance([frame2]) is True
    assert cls.next_calls == 2
    assert cls.last_index == 11


def test_on_close_false_uses_latest_bar():
    cls = _strategy()
    cls.config = Config(on_close=False)
    runner = _runner(cls)
    runner.advance([_frame(12)])
    assert cls.next_calls == 1
    frame2 = _frame(13)
    runner.advance([frame2])
    assert cls.next_calls == 2
    assert cls.last_index == 12


def test_frequency_mode_runs_next_when_data_changes():
    cls = _strategy()
    cls.config = Config(on_close=True)
    runner = _runner(cls)
    runner.override = {'next_on_new_bar': False}
    frame = _frame(12)
    runner.advance([frame])
    assert cls.next_calls == 1      # 频率模式：第一拍有数据就运行
    # 同一根 K 线、close 不变 → 不重复运行 next
    runner.advance([frame])
    assert cls.next_calls == 1
    # 同一根 K 线、close 变化 → 有新数据，运行 next
    frame2 = frame.copy()
    frame2.loc[frame2.index[-1], 'close'] = 101.0
    runner.advance([frame2])
    assert cls.next_calls == 2


def test_run_next_false_only_refreshes_init():
    cls = _strategy()
    runner = _runner(cls)
    runner.override = {'run_next': False}
    runner.advance([_frame(12)])
    runner.advance([_frame(13)])
    assert cls.next_calls == 0
    assert cls.init_calls >= 2


# ---------------------------------------------------------------- 2026-12-29
# 用户实测：实时图表策略指标停在初始时刻、next 不运行/不成交
def _line_strategy():
    class Lines(Strategy):
        params = {}
        config = Config(on_close=True)

        def __init__(self):
            close = self.kline.close
            self.ma = close.rolling(3).mean(lines=['ma'])

        def next(self):
            pass

    return Lines


def test_advance_refreshes_plot_datas_with_new_bars():
    cls = _line_strategy()
    runner = _runner(cls)
    frame = _frame(200)
    runner.advance([frame])
    from minibt.desk import strategy_overlay
    first = strategy_overlay.collect_chart_model(runner, frame, None)
    item = first['items'][0]
    assert len(item['data']) == 200
    assert item['data'][-1][0] > 0
    # 新 K 线：图表线必须变长并跟到最新时间（以前 _plot_datas 不刷新停在 200 根）
    newer = _frame(201)
    runner.advance([newer])
    second = strategy_overlay.collect_chart_model(runner, newer, None)
    assert len(second['items'][0]['data']) == 201
    assert second['items'][0]['data'][-1][0] > item['data'][-1][0]


def test_advance_growing_frame_fills_next_order_and_registers_stop():
    from minibt import BtStop

    class BuyStop(Strategy):
        params = {}
        config = Config(on_close=True)

        def __init__(self):
            close = self.kline.close
            self.ma = close.rolling(3).mean(lines=['ma'])

        def next(self):
            if not self.kline.position.pos:
                self.kline.buy(stop=BtStop.SegmentationTracking)

    frame = _frame(200)
    runner = StrategyRunner(BuyStop, symbol='test', cycle=60)
    runner.prepare([frame], seed_kline=True)
    for rows in range(201, 207):
        assert runner.advance([_frame(rows)]) is True
        if runner.orders:
            break
    assert runner.error == ''
    assert len(runner.orders) == 1
    # 订单必须真的成交（position 0→1）且止损器挂上（以前 Broker.length 旧值
    # 让 update 丢弃成交 → position 恒 0、next 反复重复开仓、无止损线）
    assert runner.strategy.kline.position.pos == 1
    assert runner.strategy.kline._klinesetting.isstop is True
    from minibt.desk import strategy_overlay
    model = strategy_overlay.collect_chart_model(runner, _frame(206), None)
    keys = [item['key'] for item in model['items']]
    assert any('stop_price' in key for key in keys)


def test_live_order_submission_is_nonblocking():
    """desk 实盘图表策略：TargetPosTask 只投递，不能在主线程 wait_update 等成交 ✓"""
    from minibt.desk.strategy_runner import StrategyRunner

    class AnyObj:
        def __init__(self, *args, **kwargs):
            pass

        def __getattr__(self, name):
            if name.startswith('__'):
                raise AttributeError(name)
            return 0

        def __bool__(self):
            return True

    class Position(AnyObj):
        def __init__(self):
            self.pos = 0
            self.float_profit = 0.0
            self.open_price_long = 0.0
            self.open_price_short = 0.0
            self.pos_long = 0
            self.pos_short = 0
            self.margin = 0
            self.open_price = 0

    class Quote(AnyObj):
        def __init__(self):
            self.price_tick = 0.01
            self.volume_multiple = 5.0
            self.last_price = 100.0

    class Target:
        def __init__(self, position):
            self.position = position
            self.targets = []

        def set_target_volume(self, target):
            self.targets.append(target)
            self.position.pos = int(target)

    class Api:
        def __init__(self):
            self.positions = {}
            self.quotes = Quote()
            self.account_obj = AnyObj()
            self.wait_calls = 0
            self.targets = {}

        def get_quote(self, symbol):
            return self.quotes

        def get_position(self, symbol, **kwargs):
            return self.positions.setdefault(symbol, Position())

        def get_account(self, *args, **kwargs):
            return self.account_obj

        def target_pos_task(self, symbol):
            if symbol not in self.targets:
                self.targets[symbol] = Target(self.get_position(symbol))
            return self.targets[symbol]

        def wait_update(self, timeout=1):
            self.wait_calls += 1
            return None

        def is_changing(self, *args, **kwargs):
            return True

    class Account:
        name = 'sim'

    class LiveBuy(Strategy):
        params = {}

        def __init__(self):
            close = self.kline.close
            self.ma = close.rolling(3).mean(lines=['ma'])

        def next(self):
            if not self.kline.position.pos:
                self.kline.buy()

    api = Api()
    runner = StrategyRunner(LiveBuy, symbol='test', cycle=60, live=True,
                            api=api, account=Account())
    from minibt.utils import Base
    was_live, was_api = Base._is_live_trading, Base._api
    Base._is_live_trading, Base._api = True, api
    try:
        runner.prepare([_frame(200)], seed_kline=True)
    finally:
        Base._is_live_trading, Base._api = was_live, was_api
    assert runner.advance([_frame(201)]) is True
    assert len(runner.orders) == 0         # live 不进 backtest runner.orders
    assert api.wait_calls == 0             # 不阻塞桌面主线程等成交
    assert api.targets['test'].targets == [1]
