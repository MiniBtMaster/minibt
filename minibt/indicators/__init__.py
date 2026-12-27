# -*- coding: utf-8 -*-
"""MiniBT Indicators 模块

从 indicators.py 拆分出来的子包。

P0 优化（2026-12-24）：**不再在包导入时全量通配导入所有指标库**。
`import minibt.indicators` / `from minibt.indicators import KLine` 只加载
真正需要的模块；`pandas_ta` / `tradingview` / `pine` / `wickra` 等按属性
访问惰性加载（PEP 562 ``__getattr__``），保持旧的 ``from minibt.indicators
import X`` / ``from minibt.indicators import *`` 兼容 ✓
"""
from __future__ import annotations

import importlib

#: 可通过 ``minibt.indicators.<name>`` / ``from minibt.indicators import <name>``
#: 直接访问的子模块（首次访问才导入）。
_SUBMODULES = {
    '_typing', 'base', 'pandas_ta', 'btind', 'tulip', 'tqfunc', 'tqta',
    'talib', 'finta', 'pair', 'factors', 'core', 'tradingview', 'pine',
    'alpha', 'alpha101', 'alpha191', 'ferro_ta', 'kand', 'pta_rs',
    'tulip_rs', 'vector_ta', 'wickra',
}

#: 公共名字 → 优先从哪个子模块取（避免为了一个名字加载全部库）。
_EXPORT_MODULES = {
    # 类型 / 核心类
    'SeriesType': 'base',
    'IndicatorsBase': 'base',
    'KLineSetting': 'base',
    'IndFrame': 'core',
    'KLine': 'core',
    'IndSeries': 'core',
    'Line': 'core',
    'BtIndicator': 'core',
    'IndicatorClass': 'core',
    'BtIndType': 'core',
    'KLineType': 'core',
    'OptimizeConfig': 'core',
    'CoreIndicators': 'core',
    'Stop': 'core',
    # 指标库
    'PandasTa': 'pandas_ta',
    'BtInd': 'btind',
    'TuLip': 'tulip',
    'TqFunc': 'tqfunc',
    'TqTa': 'tqta',
    'TaLib': 'talib',
    'FinTa': 'finta',
    'Pair': 'pair',
    'Factors': 'factors',
    'TradingView': 'tradingview',
    'Pine': 'pine',
}

#: 旧包级通配导入的模块顺序（兼容未列在 ``__all__`` 里的历史名字）。
_MODULE_ORDER = (
    '_typing', 'base', 'pandas_ta', 'btind', 'tulip', 'tqfunc', 'tqta',
    'talib', 'finta', 'pair', 'factors', 'core', 'tradingview', 'pine',
)

#: 导出所有公共接口（保持不变）
__all__ = [
    # 类型
    "SeriesType",
    # 核心类
    "IndicatorsBase",
    "KLineSetting",
    "IndFrame",
    "KLine",
    "IndSeries",
    "Line",
    # 指标库
    "PandasTa",
    "BtInd",
    "TuLip",
    "TqFunc",
    "TqTa",
    "TaLib",
    "FinTa",
    "Pair",
    "Factors",
    "TradingView",
    "Pine",
    # 其他
    "BtIndicator",
    "IndicatorClass",
    "BtIndType",
    "KLineType",
    "OptimizeConfig",
    "pd",
]


def _load_module(module_name: str):
    return importlib.import_module(f'.{module_name}', __name__)


def __getattr__(name: str):
    if name.startswith('__') and name.endswith('__'):
        raise AttributeError(name)
    # 1) 子模块访问：`minibt.indicators.tradingview` / `from ... import tradingview`
    if name in _SUBMODULES:
        module = _load_module(name)
        globals()[name] = module
        return module
    # 2) 已知公共名：只加载对应库
    module_name = _EXPORT_MODULES.get(name)
    if module_name is not None:
        module = _load_module(module_name)
        try:
            value = getattr(module, name)
        except AttributeError:
            pass
        else:
            globals()[name] = value
            return value
    # 3) 兼容旧通配导出的其它名字：按原顺序查找
    for candidate in _MODULE_ORDER:
        try:
            module = _load_module(candidate)
        except Exception:                                        # noqa: BLE001
            continue
        if hasattr(module, name):
            value = getattr(module, name)
            globals()[name] = value
            return value
    raise AttributeError(
        f"module {__name__!r} has no attribute {name!r}")


def __dir__():
    return sorted(set(globals()) | set(__all__) | _SUBMODULES
                  | set(_EXPORT_MODULES))
