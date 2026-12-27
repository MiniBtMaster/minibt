# -*- coding: utf-8 -*-
"""新回测入口外观：``run_backtest()`` / ``BacktestEngine``（P1-1）。

旧 ``Bt().run()`` 保持原行为；新入口内部委托现有引擎并返回
:class:`minibt.contracts.backtest.BacktestResult`。
"""
from __future__ import annotations

from typing import Any

__all__ = ['BacktestEngine', 'run_backtest', 'run_backtests']


def _strategy_with_params(strategy_cls, params: dict | None):
    if not params:
        return strategy_cls
    merged = {**dict(getattr(strategy_cls, 'params', None) or {}),
              **dict(params)}
    return type(strategy_cls.__name__, (strategy_cls,), {'params': merged})


def run_backtests(strategies, *, params: dict | list | None = None,
                  isplot: bool = False, isreport: bool = False,
                  lookahead: dict | None = None,
                  data_meta: dict | None = None,
                  as_of=None, **kwargs) -> list:
    """运行一组策略回测，返回与输入顺序一致的 ``list[BacktestResult]`` ✓

    ``params`` 可以是统一 dict（应用到全部策略），也可以是长度匹配的 list[dict]。
    """
    from .bt import Bt
    from .contracts.backtest import build_backtest_result

    items = list(strategies) if isinstance(strategies, (list, tuple)) else [strategies]
    if not items:
        raise ValueError('strategies 不能为空')
    classes = [item if isinstance(item, type) else item.__class__ for item in items]
    if isinstance(params, list):
        param_list = [dict(item or {}) for item in params]
        if len(param_list) != len(classes):
            raise ValueError('params 列表长度必须与 strategies 一致')
    else:
        shared = dict(params or {})
        param_list = [shared for _ in classes]
    wrapped = [_strategy_with_params(cls, item)
               for cls, item in zip(classes, param_list)]
    bt = Bt(auto=False)
    for cls in wrapped:
        bt.addstrategy(cls)
    bt.run(isplot=isplot, isreport=isreport, **kwargs)
    if len(bt.strategies) != len(wrapped):
        raise RuntimeError('回测结果数量与策略数量不一致')
    return [build_backtest_result(strategy, params=item,
                                  lookahead=lookahead,
                                  data_meta=data_meta, as_of=as_of)
            for strategy, item in zip(bt.strategies, param_list)]


def run_backtest(strategy_cls, *, params: dict | None = None,
                 isplot: bool = False, isreport: bool = False,
                 lookahead: dict | None = None,
                 data_meta: dict | None = None,
                 as_of=None, **kwargs):
    """运行单个策略回测并返回 ``BacktestResult`` ✓

    Args:
        strategy_cls: ``Strategy`` 子类（若给实例则按其类运行）
        params: 覆盖策略参数（合并到 ``strategy_cls.params``）
        isplot / isreport: 透传 ``Bt.run``（默认均为 False）
        **kwargs: 其它 ``Bt.run`` 参数
    """
    results = run_backtests([strategy_cls], params=params, isplot=isplot,
                            isreport=isreport, lookahead=lookahead,
                            data_meta=data_meta, as_of=as_of, **kwargs)
    if not results:
        raise RuntimeError('回测未产生策略实例')
    return results[0]


class BacktestEngine:
    """``BacktestResult`` 外观引擎（构造一次，多次 run）✓"""

    def __init__(self, strategy_cls, *, params: dict | None = None,
                 **defaults: Any):
        if not isinstance(strategy_cls, type):
            strategy_cls = strategy_cls.__class__
        self.strategy_cls = strategy_cls
        self.params = dict(params or {})
        self.defaults = dict(defaults)

    def run(self, *, params: dict | None = None, **kwargs):
        run_kwargs = {**self.defaults, **kwargs}
        merged = {**self.params, **dict(params or {})}
        return run_backtest(self.strategy_cls, params=merged or None,
                            **run_kwargs)

    def run_many(self, param_grid, **kwargs):
        """同一策略多组参数顺序回测（返回 ``list[BacktestResult]``）✓"""
        from .bt import Bt
        from .contracts.backtest import build_backtest_result
        run_kwargs = {**self.defaults, **kwargs}
        results = []
        for params in param_grid:
            merged = {**self.params, **dict(params or {})}
            cls = _strategy_with_params(self.strategy_cls, merged)
            bt = Bt(auto=False).addstrategy(cls)
            bt.run(**run_kwargs)
            results.append(build_backtest_result(bt.strategies[0], params=merged))
        return results
