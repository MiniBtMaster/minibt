from typing import TYPE_CHECKING as _TYPE_CHECKING

if _TYPE_CHECKING:  # pragma: no cover - 仅供静态分析 / LSP 悬停补全 ✓
    # 运行时仍由 PEP 562 __getattr__ 按需加载；这里给编辑器/jedi 提供静态符号 ✓
    from .bt import Bt
    from .strategy.strategy import Strategy
    from .indicators.core import (
        KLine, BtIndicator, Stop, IndicatorClass, CoreIndicators, Line,
        SeriesType, IndSeries, IndFrame, OptimizeConfig,
    )
    from .data.utils import LocalDatas
    from .stop import BtStop
    from .order import OrderType
    from .constant import LineDash, Colors, Markers, MaType
    from .other import FILED, SizeType, CommissionType
    from .experiment import (
        build_repro_manifest, verify_repro_manifest, run_backtest,
        BacktestResult, BacktestEngine, DataCatalog, BarStore,
    )

# -*- coding: utf-8 -*- # noqa
"""
minibt: 一站式量化交易策略开发库

- minibt 是一个专注于简化量化交易全流程的开发库，支持从策略编写、指标计算、
- 回测分析到实盘对接的完整链路，提供极简的API设计和丰富的工具链，助力快速落地量化想法。

核心功能:
- 内置丰富金融指标（TA-Lib、Pandas TA等），支持自定义指标扩展
- 高效回测引擎，支持多维度性能分析与参数优化
- 无缝对接实盘接口（如TQSDK），策略一键切换回测/实盘模式
- 集成可视化工具（Bokeh）与UI界面（PyQt/pylightcharts），简化策略调试与分析

相关资源:
- 作者: owen
- 版本信息: v1.4.2
- 许可证: Apache License 2.0
- GitHub仓库: https://github.com/MiniBtMaster/minibt
- PyPI仓库: https://pypi.org/project/minibt/
- 项目教程：https://www.minibt.cn
- 联系邮箱：407841129@qq.com
"""
import sys as _sys

if _sys.version_info < (3, 10):
    raise SystemExit(
        'minibt 需要 Python 3.10+（当前 %s.%s）；'
        '请用 py -3.12 -m minibt desk 启动' % _sys.version_info[:2])

# ---------------------------------------------------------------------------
# 控制台编码兜底：中文 Windows 下 stdout 默认是 GBK（cp936），而 minibt 的日志 /
# 警告里带 `✓ ✗ → …` 这类字符 → 一旦输出被重定向（IDE、CI、管道）就会抛
# `UnicodeEncodeError: 'gbk' codec can't encode character '✗'`，
# 把本来正常的流程打断 ✗（用户 2026-11-27 在 bokeh 绘图的子进程里踩到）。
# 这里把标准流切到 UTF-8 + errors='replace'：最坏情况是显示成 `?`，绝不崩 ✓
# ★ P2-8：顶层 API 全部改成 PEP 562 惰性导入（重依赖 pandas /
#   minibt.indicators / minibt.utils 不再随 `import minibt` 加载）✓
#   以前 `import minibt` ~1.3s（pandas 0.86s + indicators 0.27s）；
#   desk 启动只需要协议 / 行情 / 补丁，不应该先花 1 秒导 pandas。
import sys as _sys
for _name in ('stdout', 'stderr'):
    _stream = getattr(_sys, _name, None)
    try:
        _stream.reconfigure(encoding='utf-8', errors='replace')
    except Exception:                                            # noqa: BLE001
        ...
del _name, _stream

# 旧：`LocalDatas.rewrite(True)` 在 import 时执行（会拉起 pandas）→
# 改到首次访问 `minibt.LocalDatas` 时再执行 ✓
_LOCAL_DATAS_REWRITTEN = False
# 富途股票行情/交易接口（与 tqsdk TqApi 同形；惰性导入 futu-api）
# 期货账户落盘（权益曲线 / 成交；sqlite，只记录不撮合 ✓）

__author__ = "owen"
__copyright__ = "Copyright (c) 2025 minibt开发团队"
__license__ = "Apache-2.0"
__version__ = "1.4.2"
__version_info__ = (1, 4, 2)
__description__ = "一站式量化交易策略开发库，简化从策略搭建到实盘交易的全流程"
__url__ = "https://www.minibt.cn"
__email__ = "407841129@qq.com"


# ------------------------------
# 公共接口导出（__all__定义）
# 仅暴露需要用户直接使用的类/函数/常量，隐藏内部实现
# ------------------------------
__all__ = [  # noqa
    # 核心框架
    'Bt', 'Strategy',
    # 股票实时接口（富途 Futu OpenD）
    'StockApi', 'StockTargetPosTask', 'futu_code',
    'TqAccountStore', 'TQ_ACCOUNT_DB',
    # 配置
    'Config', 'OptunaConfig', 'FILED',
    # 数据
    'LocalDatas', 'KLine',
    # 研究端流水线（minibt.lab：因子评估 / walk-forward / 过拟合 / 台账 / 门槛）
    'lab', 'factor',
    # point-in-time（防未来函数）：`pit.financials(...)` / `pit.clock()` ✓
    'pit',
    # 指标，只保留常用指标
    'BtIndicator', 'RollingVolumeProfile', 'PandasTa', 'TaLib', 'BtInd', 'TqTa',
    'TqFunc', 'TuLip', 'FinTa', 'Pair', 'Factors', 'TradingView',
    'BtStop', 'Stop', 'IndicatorClass', 'CoreIndicators',
    # 工具
    'np', 'pd', 'tq_auth', 'tq_account', 'Multiply',
    # 设置
    'options',
    # 订单类型
    'OrderType',
    # 可视化样式
    'BandStyle',
    'LineDash', 'Colors', 'Markers', 'WaterMark', 'Line', 'SeriesType',
    'CandleStyle', 'LineStyle', 'SignalStyle', 'TradeStyle', 'TradeMarkerStyle',
    'SpanStyle', 'PlotInfo', 'MaType', "SignalLabel",
    # 强化学习（Agents / BestAgents 已改为惰性加载，不放入 __all__，
    # 避免 `from minibt import *` 触发 torch；仍可用 `minibt.Agents`
    # 或 `from minibt import Agents` 访问）
    # 类型
    'IndSeries', 'IndFrame', 'IndSeries', 'IndFrame',  # noqa
    # 日志相关
    'LogLevel',
    # 策略相关
    'SizeType', 'CommissionType',
    # 回调装饰器
    'stop_callback',
    # 优化相关
    'OptimizeConfig',
    # 图形界面
    'Gui',
    'OpConfig',
    # 交易时间过滤器
    'TradeTimeFilter',
    # 行情终端（惰性：首次访问 minibt.Desk 才加载）
    'Desk',
    # 信号（v1.3.7-73）
    'Signal', 'Threshold', 'Compare', 'Osc', 'Trend',
    'Custom', 'summarize',
    # desk 多图布局（策略里 `desk_layout = 'grid4'` 就能指定 ✓）
    'DeskLayout',
    'DESK_LAYOUTS',
    'LayoutKey',
    # P1 契约 / 新入口
    'BacktestResult', 'run_backtest', 'run_backtests', 'BacktestEngine',
    'build_repro_manifest', 'verify_repro_manifest', 'verify_repro_manifest_payload', 'verify_repro_artifacts',
    'format_repro_report', 'lookahead_report_markdown',
    'as_of_frame', 'frame_time_bounds', 'assert_no_future',
    'deprecation_registry', 'warn_deprecated',
    'write_repro_manifest', 'verify_repro_manifest_file',
    'run_lookahead_for_file',
    'DataCatalog', 'BarStore', 'DataRequest', 'BarSchema',
    'ChartModel', 'extract_chart_model',
    'parallel_map', 'run_param_grid', 'ParallelExecutor',
    'choose_n_jobs', 'get_default_executor', 'shutdown_default_executors',
    'MinibtError', 'ConfigError', 'DataError', 'DataNotFoundError',
    'StrategyError', 'BrokerError',
    'OrderIntent', 'RiskDecision', 'RiskPolicy', 'ExecutionVenue',
    'PluginManifest', 'PluginManifestError', 'PluginRegistry',
    'get_default_registry', 'register_builtin_plugins', 'PerfMonitor',
    'get_logger', 'configure_logging', 'log_event',
    'to_pylightcharts_payload', 'to_bokeh_payload', 'to_bokeh_figure',
    # 内部工具（用 `DeskLayout.xxx()` 代替，见上面的注释 ✓）
    # 'desk_layout',
    # 'desk_layout_for_count',
    # 'resolve_desk_layout',
    # 'strategy_desk_layout',
]




# ------------------------------
# 惰性属性（PEP 562）
# Agents / BestAgents 会连带导入 torch（约 1.5 秒），而绝大多数情况
# 并不使用强化学习，因此改为按需加载。
# ------------------------------
_LAZY_ATTRS = {
    'Agents': ('.elegantrl.agents', 'Agents'),
    'BestAgents': ('.elegantrl.agents', 'BestAgents'),
    # 行情终端（报价 + 看盘，UI 全是 JS/TS）：按需加载，别让 import minibt 拉起 Qt
    'Desk': ('.desk.app', 'Desk'),
}

#: 子模块惰性导入（实验室 / 因子研究不参与启动，首次访问再加载 ✓）
#: 顶层导出名 → (模块, 属性)；`minibt.<name>` 首次访问才导入对应重模块 ✓
_LAZY_EXPORTS: dict[str, tuple[str, str]] = {}
for _module, _names in {
    '.bt': ('Bt',),
    '.strategy.strategy': ('Strategy',),
    '.stock_api': ('StockApi', 'StockTargetPosTask', 'futu_code'),
    '.tq_store': ('TqAccountStore', 'TQ_ACCOUNT_DB'),
    '._parts.styles': ('Config', 'TradeStyle', 'TradeMarkerStyle'),
    '.utils': ('OptunaConfig', 'tq_auth', 'tq_account', 'Multiply',
               'BandStyle', 'WaterMark', 'CandleStyle', 'LineStyle',
               'SignalStyle', 'PlotInfo', 'OpConfig', 'TradeTimeFilter',
               'SignalLabel', 'np', 'pd'),
    '.other': ('FILED', 'SizeType', 'CommissionType'),
    '.data.utils': ('LocalDatas',),
    '.indicators.core': ('KLine', 'BtIndicator', 'Stop', 'IndicatorClass',
                         'CoreIndicators', 'Line', 'SeriesType', 'IndSeries',
                         'IndFrame', 'OptimizeConfig'),
    '.indicators.tradingview': ('RollingVolumeProfile', 'TradingView'),
    '.indicators.pandas_ta': ('PandasTa',),
    '.indicators.talib': ('TaLib',),
    '.indicators.btind': ('BtInd',),
    '.indicators.tqta': ('TqTa',),
    '.indicators.tqfunc': ('TqFunc',),
    '.indicators.tulip': ('TuLip',),
    '.indicators.finta': ('FinTa',),
    '.indicators.pair': ('Pair',),
    '.indicators.factors': ('Factors',),
    '.stop': ('BtStop',),
    '.order': ('OrderType',),
    '.constant': ('LineDash', 'Colors', 'Markers', 'MaType'),
    '._parts.options': ('options', 'Gui'),
    '._parts.datasets': ('SpanStyle',),
    '.logger': ('LogLevel',),
    '.callback': ('stop_callback',),
    '._parts.desk_layout': ('DeskLayout', 'LayoutKey', 'DESK_LAYOUTS'),
    # P1 契约 / 新入口（惰性：首次访问才导入）
    '.contracts.backtest': ('BacktestResult',),
    '.experiment': ('build_repro_manifest', 'verify_repro_manifest',
                    'verify_repro_manifest_payload',
                    'verify_repro_artifacts', 'format_repro_report',
                    'lookahead_report_markdown',
                    'write_repro_manifest', 'verify_repro_manifest_file',
                    'run_lookahead_for_file'),
    '.backtest': ('run_backtest', 'run_backtests', 'BacktestEngine'),
    '.data.catalog': ('DataCatalog', 'BarStore'),
    '.data.pit': ('as_of_frame', 'frame_time_bounds', 'assert_no_future'),
    '.deprecations': ('deprecation_registry', 'warn_deprecated', 'DEPRECATIONS'),
    '.contracts.data': ('DataRequest', 'BarSchema'),
    '.contracts.chart': ('ChartModel',),
    '.viz.extract': ('extract_chart_model',),
    '.parallel': ('parallel_map', 'run_param_grid', 'ParallelExecutor',
                 'choose_n_jobs', 'get_default_executor',
                 'shutdown_default_executors'),
    '.contracts.errors': ('MinibtError', 'ConfigError', 'DataError',
                          'DataNotFoundError', 'StrategyError', 'BrokerError'),
    '.execution': ('OrderIntent', 'RiskDecision', 'RiskPolicy',
                   'ExecutionVenue'),
    '.plugins': ('PluginManifest', 'PluginManifestError',
                 'PluginRegistry', 'get_default_registry',
                 'register_builtin_plugins'),
    '.observability': ('PerfMonitor', 'get_monitor'),
    '.logging_utils': ('get_logger', 'configure_logging', 'log_event'),
    '.viz.pylightcharts_adapter': ('to_pylightcharts_payload',),
    '.viz.bokeh_adapter': ('to_bokeh_payload', 'to_bokeh_figure'),
}.items():
    for _export in _names:
        _LAZY_EXPORTS[_export] = (_module, _export)
_LAZY_EXPORTS['TQ_ACCOUNT_DB'] = ('.tq_store', 'DEFAULT_DB')
del _module, _names, _export

#: 常用子模块也可以直接 `minibt.indicators` 访问（首次访问再导入）✓
_LAZY_SUBMODULES = (
    'indicators', 'utils', 'constant', 'other', 'order', 'data',
    'strategy', 'bt', 'stop', 'callback', 'logger', 'tq_store',
    'stock_api', 'packs', 'signals', 'desk',
)

#: 兼容旧的 `from .constant import *`：未知名字最后再试一次 constant ✓
_LAZY_FALLBACK_MODULES = ('.constant', '.other', '.utils')

_LAZY_MODULES = {
    'lab': '.lab',
    'factor': '.factor',
    # ★ 2026-12-26：point-in-time 统一入口（行情切帧 + 基本面披露日）
    'pit': '.pit',
}


def __getattr__(name):
    """模块级惰性属性：首次访问 minibt.Agents / minibt.lab 等时才导入 ✓"""
    import importlib
    if name in _LAZY_MODULES:
        module = importlib.import_module(_LAZY_MODULES[name], __name__)
        globals()[name] = module
        return module
    if name in _LAZY_ATTRS:
        module_name, attr = _LAZY_ATTRS[name]
        try:
            module = importlib.import_module(module_name, __name__)
        except ImportError as e:
            raise ImportError(
                f"强化学习功能（{name}）需要依赖 torch，请安装： pip install torch"
            ) from e
        value = getattr(module, attr)
        globals()[name] = value  # 缓存，后续访问不再走 __getattr__
        return value
    if name in _LAZY_SUBMODULES:
        module = importlib.import_module('.' + name, __name__)
        globals()[name] = module
        return module
    export = _LAZY_EXPORTS.get(name)
    if export is not None:
        module_path, attr = export
        module = importlib.import_module(module_path, __name__)
        value = getattr(module, attr)
        if name == 'LocalDatas':
            global _LOCAL_DATAS_REWRITTEN
            if not _LOCAL_DATAS_REWRITTEN:
                _LOCAL_DATAS_REWRITTEN = True
                try:
                    value.rewrite(True)
                except Exception:                                    # noqa: BLE001
                    ...
        globals()[name] = value
        return value
    # `from .constant import *` 以前导出的其它常量 / 颜色 / 枚举 ✓
    for module_path in _LAZY_FALLBACK_MODULES:
        try:
            module = importlib.import_module(module_path, __name__)
        except Exception:                                            # noqa: BLE001
            continue
        if hasattr(module, name):
            value = getattr(module, name)
            globals()[name] = value
            return value
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__():
    return sorted(set(globals()) | set(_LAZY_ATTRS) | set(_LAZY_MODULES)
                  | set(_LAZY_EXPORTS) | set(_LAZY_SUBMODULES))


# 信号（v1.3.7-73）：`signals = {'rsi': Threshold(0, 1)}`（纯标准库，轻）
from .signals import (Compare, Custom, Osc, Signal, Threshold, Trend,  # noqa
                      evaluate_values, resolve_signal, spec_of, summarize)
