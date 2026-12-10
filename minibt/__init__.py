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
- 版本信息: v1.4.0
- 许可证: MIT License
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
from .indicators import (
    TradingView,  # 从 indicators 子包导入
    # 指标构造器
    BtIndicator,
    # 成交量分布（VolumeProfile / 用户脚本里 `class X(RollingVolumeProfile)` ✓）
    RollingVolumeProfile,
    # 内置指标类型
    KLine,
    IndSeries,
    IndFrame,
    Line,
    SeriesType,
    # 第三方指标库封装
    PandasTa,
    TaLib,
    BtInd,
    TqTa,
    TqFunc,
    TuLip,
    FinTa,
    Pair,
    Factors,
    Stop,
    # 指标基类与核心指标
    IndicatorClass,
    CoreIndicators,
    OptimizeConfig,
    pd,

)
from . import lab  # 研究端流水线：因子评估 / walk-forward / 过拟合检验 / 台账 / 门槛 ✓
from . import factor  # Alpha101 / Alpha191 横截面因子研究接口 ✓
from .data.utils import LocalDatas  # 本地数据源管理
from .utils import (
    Config,
    FILED,
    OptunaConfig,
    tq_auth,
    tq_account,
    Multiply,
    CandleStyle,
    LineStyle,
    SignalStyle,
    TradeStyle,
    TradeMarkerStyle,
    SpanStyle,
    Markers,
    WaterMark,
    BandStyle,
    PlotInfo,
    MaType,
    SignalLabel,
    OrderType,
    options,
    np,
    Gui,
    OpConfig,
    TradeTimeFilter,
    # desk 多图布局（策略里 `desk_layout = 'grid4'` 就能指定 ✓）
    DeskLayout,
    LayoutKey,
    DESK_LAYOUTS,
    # ★ 下面 4 个是**内部工具**（desk 自己 / `DeskLayout` 类方法在用）
    #   基本用不到 → 不占顶层命名空间。等价的用法：
    #     desk_layout(key)              →  DeskLayout.presets().get(key)
    #     desk_layout_for_count(n)      →  DeskLayout.default_for(n)
    #     resolve_desk_layout(n, key)   →  DeskLayout.resolve(n, key)
    #     strategy_desk_layout(cls)     →  DeskLayout.for_strategy(cls)
    #   真要原始函数：`from minibt.utils import resolve_desk_layout`
    # desk_layout,
    # desk_layout_for_count,
    # resolve_desk_layout,
    # strategy_desk_layout,
)
from .constant import *
from .strategy.base import SizeType, CommissionType
from .strategy.strategy import Strategy
from .callback import stop_callback
from .tq_store import TqAccountStore, DEFAULT_DB as TQ_ACCOUNT_DB
from .stock_api import StockApi, StockTargetPosTask, futu_code
from .bt import Bt
from .stop import BtStop
import sys as _sys
for _name in ('stdout', 'stderr'):
    _stream = getattr(_sys, _name, None)
    try:
        _stream.reconfigure(encoding='utf-8', errors='replace')
    except Exception:                                            # noqa: BLE001
        ...
del _name, _stream

from .logger import LogLevel  # noqa
# 富途股票行情/交易接口（与 tqsdk TqApi 同形；惰性导入 futu-api）
# 期货账户落盘（权益曲线 / 成交；sqlite，只记录不撮合 ✓）

__author__ = "owen"
__copyright__ = "Copyright (c) 2025 minibt开发团队"
__license__ = "MIT"
__version__ = "1.4.0"
__version_info__ = (1, 4, 0)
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
    # 内部工具（用 `DeskLayout.xxx()` 代替，见上面的注释 ✓）
    # 'desk_layout',
    # 'desk_layout_for_count',
    # 'resolve_desk_layout',
    # 'strategy_desk_layout',
]

# 初始化本地数据源索引（``minibt/data/utils.py``）：
# 两个数据目录里的 CSV 会写成 ``LocalDatas`` 的类属性
# 有哪些本地数据可调用；集合没变时不会重写文件。
LocalDatas.rewrite(True)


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


def __getattr__(name):
    """模块级惰性属性：首次访问 minibt.Agents / minibt.BestAgents 时才导入 torch。"""
    if name in _LAZY_ATTRS:
        import importlib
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
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__():
    return sorted(set(globals()) | set(_LAZY_ATTRS))


# 信号（v1.3.7-73）：`signals = {'rsi': Threshold(0, 1)}`
from .signals import (Compare, Custom, Osc, Signal, Threshold, Trend,  # noqa
                      evaluate_values, resolve_signal, spec_of, summarize)
