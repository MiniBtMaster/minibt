# -*- coding: utf-8 -*-
"""minibt 公共契约层（P1）。

提供 :class:`BacktestResult` / ``DataRequest`` / ``BarSchema`` /
:class:`ChartModel` / 统一异常等稳定接口。所有属性惰性加载，
``import minibt.contracts`` 不导入 pandas / bokeh 等重依赖 ✓
"""
from __future__ import annotations

import importlib

__all__ = [
    'BacktestResult', 'MinibtError', 'ConfigError', 'DataError',
    'DataNotFoundError', 'StrategyError', 'BrokerError',
    'DataRequest', 'BarSchema', 'ChartModel',
]

_LAZY = {
    'BacktestResult': ('.backtest', 'BacktestResult'),
    'MinibtError': ('.errors', 'MinibtError'),
    'ConfigError': ('.errors', 'ConfigError'),
    'DataError': ('.errors', 'DataError'),
    'DataNotFoundError': ('.errors', 'DataNotFoundError'),
    'StrategyError': ('.errors', 'StrategyError'),
    'BrokerError': ('.errors', 'BrokerError'),
    'DataRequest': ('.data', 'DataRequest'),
    'BarSchema': ('.data', 'BarSchema'),
    'ChartModel': ('.chart', 'ChartModel'),
}


def __getattr__(name: str):
    target = _LAZY.get(name)
    if target is None:
        raise AttributeError(f'module {__name__!r} has no attribute {name!r}')
    module_name, attr = target
    module = importlib.import_module(module_name, __name__)
    value = getattr(module, attr)
    globals()[name] = value
    return value


def __dir__():
    return sorted(set(globals()) | set(__all__))
