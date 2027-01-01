from __future__ import annotations  # noqa
from enum import Enum
from io import StringIO
import itertools
import re
import sys
import pandas as pd
import time as _time
from math import isfinite
from collections import OrderedDict
import warnings
from operator import neg, pos
from dataclasses import dataclass, field, fields
from .order import *
from .constant import *
from .other import *
from pandas._libs import lib
from pandas.io.formats import format as fmt
from pandas.core.window import Rolling, ExponentialMovingWindow, Expanding, ExpandingGroupby, ExponentialMovingWindowGroupby, RollingGroupby  # noqa
from inspect import signature, getsourcelines  # , stack, getsource# noqa
from queue import Queue, LifoQueue

try:                       # ← C 扩展（3.14 上暂时装不上）
    from iteration_utilities import flatten  # noqa
except Exception:         # noqa: BLE001  —— 没装 / 没轮子 → 纯 Python 兜底
    def flatten(items):
        """嵌套序列 → 一层（`iteration_utilities.flatten` 的等价实现）

        Python 3.14 上 `iteration-utilities` 的 C 扩展还没跟上（源码编不过），
        而它只用在 `Bt.run()` 里把「策略子类列表 + 列表」拍平（`bt.py`），
        所以给一个递归生成器就够了 ✓
        """
        for item in items:
            if isinstance(item, (list, tuple)):
                yield from flatten(item)
            else:
                yield item

from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor, as_completed, wait, FIRST_COMPLETED, ALL_COMPLETED
import joblib
from typing import Any, Callable, TYPE_CHECKING
from collections.abc import Iterable, Sequence, Mapping, Generator, Iterator  # noqa
from functools import wraps, cache, reduce, partial  # noqa
from collections import Counter
from cachetools import cachedmethod, Cache  # noqa
from operator import attrgetter  # noqa
import os
import pickle  # noqa
from pandas.core.generic import NDFrame
import psutil
from retrying import retry
from addict import Addict, Dict
from pandas._libs.internals import BlockPlacement  # noqa
from pandas.core import common  # noqa
from typing_extensions import Literal

# ---------------------------------------------------------------------------
# quantstats 惰性加载
# ---------------------------------------------------------------------------
# quantstats 会连带 seaborn / matplotlib / scipy.stats / plotly / statsmodels
# 等一大批库，导入代价约 2~3 秒，而只有统计/绘图功能需要它。
# 这里改为惰性加载：首次访问 qs_stats / qs_plot 时才真正 import，
# 并在首次加载 quantstats.stats 时应用 minibt 的修正补丁。
_qs_stats_module = None
_qs_plots_module = None


def _get_qs_stats():
    """首次使用时加载 quantstats.stats，并应用 minibt 的修正补丁。"""
    global _qs_stats_module
    if _qs_stats_module is None:
        try:
            import quantstats.stats as _m
        except ImportError as e:
            raise ImportError(
                "统计指标/tearsheet 功能需要依赖 quantstats，请安装： pip install quantstats"
            ) from e
        # 原函数有BUG，用 minibt 修正版覆盖
        _m.cagr = _cagr
        _m.omega = _omega
        _m.sharpe = globals()["__sharpe"]
        _qs_stats_module = _m
    return _qs_stats_module


def _get_qs_plots():
    """首次使用时加载 quantstats.plots。"""
    global _qs_plots_module
    if _qs_plots_module is None:
        try:
            import quantstats.plots as _m
        except ImportError as e:
            raise ImportError(
                "统计图表功能需要依赖 quantstats，请安装： pip install quantstats"
            ) from e
        _qs_plots_module = _m
    return _qs_plots_module


class _LazyModule:
    """惰性模块代理：首次属性访问时才加载目标模块。"""

    def __init__(self, loader):
        self.__dict__["_loader"] = loader

    def __getattr__(self, name):
        return getattr(self.__dict__["_loader"](), name)


qs_stats = _LazyModule(_get_qs_stats)
qs_plot = _LazyModule(_get_qs_plots)

# tqsdk 相关类型：保留 `from minibt.utils import Quote` 的兼容性，
# 但改为按需导入，避免模块导入时就拉起整个 tqsdk（连带 aiohttp 等）。
_LAZY_TQSDK_NAMES = ("Position", "Quote", "TqAccount",
                     "TqApi", "TargetPosTask")


def __getattr__(name):
    # 信号相关名字（原来在模块顶层 import，现在按需加载 ✓）
    if name in _LAZY_SIGNAL_NAMES:
        import importlib

        value = getattr(importlib.import_module('.signals', __package__), name)
        globals()[name] = value          # 缓存，后续访问不再走 __getattr__
        return value
    if name in _LAZY_TQSDK_NAMES:
        try:
            from tqsdk.objs import Position, Quote  # noqa
            from tqsdk.objs import Account as TqAccount
            from tqsdk import TqApi, TargetPosTask
        except ImportError as e:
            raise ImportError(
                "实盘交易功能需要依赖 tqsdk，请安装： pip install tqsdk"
            ) from e
        value = {
            "Position": Position,
            "Quote": Quote,
            "TqAccount": TqAccount,
            "TqApi": TqApi,
            "TargetPosTask": TargetPosTask,
        }[name]
        globals()[name] = value  # 缓存，后续访问不再走 __getattr__
        return value
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


# tqsdk 及其依赖（aiohttp 等）体积较大，且只有实盘交易才需要，
# 因此不再在模块导入时急切加载；TargetPosTask 在 tq_objs.__post_init__ 中按需导入。
pd.options.mode.chained_assignment = None
warnings.filterwarnings('ignore', category=UserWarning)
warnings.filterwarnings("ignore", category=FutureWarning)
if TYPE_CHECKING:
    from typing_ import *  # noqa
    from .indicators import (KLine, IndFrame, IndSeries, Line,
                             IndicatorsBase)
    from .strategy.strategy import Strategy
    from .indicators.tradingview import TradingView
    from .core import CoreFunc
    from .logger import Logger
    from tqsdk.objs import TradingTime

    class Params(dict):
        """参数字典"""

        def __getattr__(self, name: str) -> float: ...

    class corefunc:
        """核心函数"""

        def __getattr__(self, name: str) -> CoreFunc: ...

# ===========================================================================
# ★ 2.0 重构：`utils` 按主题拆到 `minibt/_parts/*`，这里**再导出**（永不破坏）
#   `from minibt.utils import BASE_DIR / DataSetBase / Gui …` 全部照旧可用 ✓
# ===========================================================================
from ._parts.checks import ispandasojb  # noqa: E402,F401
from ._parts.datasets import (  # noqa: E402,F401
    SIGNAL_Str,
    DataSetBase,
    BtID,
    SignalLabel,
    text_width_pt,
    signal_text_below,
    SpanStyle,
    span_add,
    span_sub,
    SpanList,
    SignalText,
    SIGNAL_TEXT_STYLE_ALIASES,
    SIGNAL_TEXT_STYLE_KEYS,
    normalise_signal_text_style,
    IndSetting,
    Quotes,
    SymbolInfo,
    DataFrameSet,
)

from ._parts.options import (  # noqa: E402,F401
    Gui,
    MinibtOptions,
    options,
    DEFAULT_Y_MARGIN,
    resolve_theme_detail,
    resolve_theme,
    theme_is_dark,
    resolve_fullscreen,
    resolve_grid,
    resolve_indicator_recompute,
    resolve_drawdown_plot,
    resolve_watermark,
    resolve_y_margin,
    normalise_y_margin,
    resolve_toolbox,
)

from ._parts.paths import (BASE_DIR, ensure_user_dir, user_dir)  # noqa: E402,F401
from ._parts.timing import PROGRAM_START, cyclestring, get_cycle  # noqa: E402,F401

#: **程序启动时间**（``utils`` 是最早被导入的模块之一）——
#: 「账户」页的「本次会话」曲线区间用它作起点 ✓
SPECIAL_FUNC = {"assign", }


def main_guard_missing(module=None) -> bool:
    """## 入口脚本是否缺少 ``if __name__ == '__main__':`` 保护

    Windows / macOS 用 **spawn** 启动子进程，它会**把入口脚本重新执行一遍**；
    没有这层保护时，pylightcharts 的原生窗口（子进程渲染）永远起不来 ——
    旧版本会一直卡住，新版本会抛 ``WindowStartError``。

    检测到这种情况时，minibt 会自动改用浏览器版（``gui='pylightcharts_web'``），
    所以快速脚本 / Notebook 里不用特意加保护也能看到图。

    :param module: 默认检查 ``sys.modules['__main__']``（可注入假模块做单测）。
    :return: True = 缺少保护（且能确认是脚本文件）；无法判断时返回 False，
        交给上层按原引擎处理。
    """
    if sys.platform not in ('win32', 'darwin'):
        return False                       # Linux 用 fork，不受影响
    main = module if module is not None else sys.modules.get('__main__')
    path = getattr(main, '__file__', None)
    if not path or not str(path).endswith('.py') or not os.path.isfile(path):
        return False                       # IPython / 交互式 / 冻结程序
    try:
        with open(path, encoding='utf-8', errors='ignore') as handle:
            source = handle.read()
    except OSError:
        return False
    names = ("'__main__'", '"__main__"')
    pattern = (r'^[ 	]*if[ 	]+__name__[ 	]*==[ 	]*('
               + '|'.join(re.escape(name) for name in names)
               + r')[ 	]*:')
    return re.search(pattern, source, re.M) is None  # noqa


# 全局选项实例


def _cagr(returns, rf=0.0, compounded=True, periods=252):
    """适合tick数据
    计算超额收益的年化增长率(CAGR%)

    如果rf非零，必须指定periods，此时rf被假定为年度化数据

    参数:
        returns: 收益数据，带时间索引
        rf: 无风险收益率
        compounded: 是否使用复利计算
        periods: 每年的交易周期数（默认252，适用于股票交易日）
    """

    total = qs_stats._utils._prepare_returns(returns, rf)

    # 计算总收益
    if compounded:
        total = qs_stats.comp(total)
    else:
        total = np.sum(total)

    # 计算时间跨度（年）
    try:
        # 获取时间差（天）
        time_diff_days = (returns.index[-1] - returns.index[0]).days

        # 处理时间跨度为0或负的情况
        if time_diff_days <= 0:
            # 对于单周期数据，直接返回对应周期的收益率（非年化）
            return total if not isinstance(returns, pd.DataFrame) else pd.Series(total, index=returns.columns)

        # 计算年数（避免除以零）
        years = time_diff_days / periods

        # 计算CAGR
        res = (abs(total + 1.0) ** (1.0 / years)) - 1

        # 保持返回格式与输入一致
        if isinstance(returns, pd.DataFrame):
            res = pd.Series(res)
            res.index = returns.columns

        return res

    except ZeroDivisionError:
        # 理论上已通过time_diff_days检查避免，但保留作为最后防护
        return total if not isinstance(returns, pd.DataFrame) else pd.Series(total, index=returns.columns)
    except Exception as e:
        # 处理其他可能的索引错误
        raise ValueError(f"计算CAGR时出错: {str(e)}") from e  # noqa


# 原函数有BUG（补丁已移到 _get_qs_stats()，首次加载 quantstats 时应用）


def _omega(returns, rf=0.0, required_return=0.0, periods=252):
    """
    修复后的Omega比率计算函数：
    1. 确保numer和denom为标量（单个数值）
    2. 处理空序列和异常情况
    """
    # 输入校验：确保returns有效
    if len(returns) < 2:
        return np.nan
    if required_return <= -1:
        return np.nan

    # 预处理收益率（去空值、计算超额收益）
    returns = qs_stats._utils._prepare_returns(returns, rf, periods)
    if returns.empty:  # 新增：处理空序列
        return np.nan

    # 计算目标收益率阈值
    if periods == 1:
        return_threshold = required_return
    else:
        return_threshold = (1 + required_return) ** (1.0 / periods) - 1

    # 计算超额收益（减去阈值）
    returns_less_thresh = returns - return_threshold

    # 核心修复：确保sum()返回标量，并处理可能的空序列
    # 1. 计算正超额收益总和（numerator）
    positive = returns_less_thresh[returns_less_thresh > 0.0]
    numer = positive.sum().item() if not positive.empty else 0.0  # .item()强制转为标量

    # 2. 计算负超额收益总和的绝对值（denominator）
    negative = returns_less_thresh[returns_less_thresh < 0.0]
    denom = -negative.sum().item() if not negative.empty else 0.0  # .item()强制转为标量

    # 避免除以零，同时确保denom是标量判断
    if isinstance(denom, (int, float)) and denom > 0.0:
        return numer / denom
    else:
        return np.nan


# 原函数有BUG（补丁已移到 _get_qs_stats()，首次加载 quantstats 时应用）


def _add_symbol_info(self: pd.DataFrame, **kwargs):
    """pd.DataFrame快速增加数据列"""
    if kwargs:
        ls = []
        cols = self.columns
        for k, v in kwargs.items():
            if k not in cols:
                try:
                    self[k] = v
                except:  # noqa
                    ls.append(k)
        else:  # noqa
            if ls:
                print(f"以下列：{ls}添加失败")
    return self


pd.DataFrame.add_info = _add_symbol_info


def __sharpe(returns, rf=0.0, periods=252, annualize=True, smart=False):
    """
    Calculates the sharpe ratio of access returns

    If rf is non-zero, you must specify periods.
    In this case, rf is assumed to be expressed in yearly (annualized) terms

    Args:
        * returns (Series, DataFrame): Input return series
        * rf (float): Risk-free rate expressed as a yearly (annualized) return
        * periods (int): Freq. of returns (252/365 for daily, 12 for monthly)
        * annualize: return annualize sharpe?
        * smart: return smart sharpe ratio
    """
    if rf != 0 and periods is None:
        raise Exception("Must provide periods if rf != 0")  # noqa

    returns = qs_stats._utils._prepare_returns(returns, rf, periods)
    divisor = returns.std(ddof=1)
    if smart:
        # penalize sharpe with auto correlation
        divisor = divisor * qs_stats.autocorr_penalty(returns)
    # 原函数有BUG
    if isinstance(divisor, pd.Series):
        divisor = divisor.iloc[0]
    if divisor:
        res = returns.mean() / divisor
    else:
        return .0

    if annualize:
        return res * qs_stats._np.sqrt(1 if periods is None else periods)

    return res


# 原函数有BUG（补丁已移到 _get_qs_stats()，首次加载 quantstats 时应用）

# 开盘时间
# OPEN_TIME: list[time] = [time(9, 0), time(13, 0), time(21, 0)]
# CPU核心个数
MAX_WORKERS = psutil.cpu_count(logical=True)-1


class TPE:
    """Initializes a new ThreadPoolExecutor instance.
    ---
    attr:
    --
    >>> self.executor = ThreadPoolExecutor()
    method:
    ---
    >>> multi_run  策略初始化时多指标计算
        replay_run 实时播放数据多线程计算
    """
    executor: ThreadPoolExecutor | None

    def __init__(self) -> None:
        self.executor = None

    def reinit(self, **kwargs):
        max_workers = kwargs.pop("max_workers", None)
        thread_name_prefix = kwargs.pop("thread_name_prefix", "")
        initializer = kwargs.pop("initializer", None)
        initargs = kwargs.pop("initargs", ())
        if max_workers is None:
            # ThreadPoolExecutor is often used to:
            # * CPU bound task which releases GIL
            # * I/O bound task (which releases GIL, of course)
            #
            # We use cpu_count + 4 for both types of tasks.
            # But we limit it to 32 to avoid consuming surprisingly large resource
            # on many core machine.
            max_workers = min(32, (os.cpu_count() or 1) + 4)
        if max_workers <= 0:
            raise ValueError("max_workers must be greater than 0")

        if initializer is not None and not callable(initializer):
            raise TypeError("initializer must be a callable")

        self.executor._max_workers = max_workers
        self.executor._thread_name_prefix = (thread_name_prefix or
                                             ("ThreadPoolExecutor-%d" % self.executor._counter()))  # noqa
        self.executor._initializer = initializer
        self.executor._initargs = initargs

    def multi_run(self, *args, **kwargs):
        """策略初始化时多指标计算"""
        df = kwargs.pop("data")
        if self.executor is None:
            self.executor = ThreadPoolExecutor()
        if kwargs:
            self.reinit(**kwargs)
        assert len(args) >= 2, "传参长度大于2"
        all_task = []
        for i, arg in enumerate(args):
            if isinstance(arg, Multiply):
                func, params, data = arg.values
                if data is not None:
                    data = data,
                else:
                    data = df,
                params = {**params, "_multi_index": i}
                assert isinstance(func, Callable), "请传入指标函数"
                all_task.append(self.executor.submit(func, *data, **params))
            elif isinstance(arg, Iterable) and len(arg) >= 2:
                func, params, *data = arg
                data = (data[0],) if data else None
                params = {**params, "_multi_index": i}
                assert isinstance(func, Callable), "请传入指标函数"
                all_task.append(self.executor.submit(func, **params))
            else:
                raise KeyError("参数有误")
        wait(all_task, return_when=FIRST_COMPLETED)
        results: list = []
        for f in as_completed(all_task):
            result = f.result()
            results.append(result)
        results = sorted(results, key=lambda x: x[0])
        return [value for _, value in results]

    def run(self, func, klines) -> np.ndarray:
        if self.executor is None:
            self.executor = ThreadPoolExecutor()
        values = []
        results = [self.executor.submit(func, i, k)
                   for i, k in enumerate(klines)]
        wait(results, return_when=ALL_COMPLETED)
        for f in as_completed(results):
            result = f.result()
            values.append(result)
        values = sorted(values, key=lambda x: x[0])
        return np.array(list(map(lambda x: x[1], values)))  # noqa

    def replay_run(self, func, klines, **kwargs) -> np.ndarray:
        """实时播放数据多线程计算"""
        from joblib import Parallel, delayed, parallel_backend
        with parallel_backend('loky'):  # 正确配置后端
            results = Parallel(
                n_jobs=-1,
                prefer='processes',
                max_nbytes='16M'
            )(delayed(func)(index=i, data_=k) for i, k in enumerate(klines))

        results = sorted(results, key=lambda x: x[0])
        return np.array(list(map(lambda x: x[1], results)))  # noqa


TPE = TPE()


class CategoryString(str):
    """## 指标类别字符串"""
    @property
    def iscandles(self) -> bool:
        """## 是否为蜡烛图"""
        return "candles" in self.lower()

    @property
    def isoverlap(self) -> bool:
        """## 是否为主图叠加类别"""
        return "overlap" in self.lower()


class CandlesCategory(metaclass=Meta):
    """## 蜡烛图类型

    >>> Candles: CategoryString = CategoryString("candles")
        Heikin_Ashi_Candles: CategoryString = CategoryString(
            "heikin_ashi_candles")
        Linear_Regression_Candles: CategoryString = CategoryString(
            "linear_regression_candles")"""
    Candles: CategoryString = CategoryString("candles")
    Heikin_Ashi_Candles: CategoryString = CategoryString("heikin_ashi_candles")
    Linear_Regression_Candles: CategoryString = CategoryString(
        "linear_regression_candles")


class Category(metaclass=Meta):
    """## 指标类别

    >>> Any: CategoryString = CategoryString("any")
        Candles: CategoryString = CategoryString("candles")
        Heikin_Ashi_Candles: CategoryString = CategoryString(
            "heikin_ashi_candles")
        Linear_Regression_Candles: CategoryString = CategoryString(
            "linear_regression_candles")
        Momentum: CategoryString = CategoryString("momentum")
        Overlap: CategoryString = CategoryString("overlap")
        Performance: CategoryString = CategoryString("performance")
        Statistics: CategoryString = CategoryString("statistics")
        Trend: CategoryString = CategoryString("trend")
        Volatility: CategoryString = CategoryString("volatility")
        Volume: CategoryString = CategoryString("volume")"""
    Any: CategoryString = CategoryString("any")
    Candles: CategoryString = CategoryString("candles")
    Heikin_Ashi_Candles: CategoryString = CategoryString("heikin_ashi_candles")
    Linear_Regression_Candles: CategoryString = CategoryString(
        "linear_regression_candles")
    Momentum: CategoryString = CategoryString("momentum")
    Overlap: CategoryString = CategoryString("overlap")
    Performance: CategoryString = CategoryString("performance")
    Statistics: CategoryString = CategoryString("statistics")
    Trend: CategoryString = CategoryString("trend")
    Volatility: CategoryString = CategoryString("volatility")
    Volume: CategoryString = CategoryString("volume")


# ★ 2.0 重构第 2 步：策略设置 / 交易样式 → `minibt/_parts/styles.py`
from ._parts.styles import (Config, TradeMarkerStyle,  # noqa: E402,F401
                            TradeStyle)


def _trade_marker_style(value, default: TradeMarkerStyle) -> TradeMarkerStyle:
    """把 `TradeMarkerStyle` / dict / ``(color, marker, size)`` / None
    归一成 `TradeMarkerStyle`（缺的字段用 `default` 补）。"""
    if value is None:
        return default
    if isinstance(value, TradeMarkerStyle):
        return TradeMarkerStyle(
            color=value.color if value.color is not None else default.color,
            marker=(value.marker if value.marker is not None
                    else default.marker),
            size=value.size if value.size is not None else default.size)
    if isinstance(value, dict):
        return TradeMarkerStyle(
            color=value.get('color', default.color),
            marker=value.get('marker', default.marker),
            size=value.get('size', default.size))
    if isinstance(value, (tuple, list)):
        parts = list(value) + [None, None, None]
        return TradeMarkerStyle(
            color=parts[0] if parts[0] is not None else default.color,
            marker=parts[1] if parts[1] is not None else default.marker,
            size=parts[2] if parts[2] is not None else default.size)
    return default


def normalise_tradestyle(value=None, default=None) -> TradeStyle:
    """把用户给的 `TradeStyle` / dict / None 补全成完整的 `TradeStyle`。"""
    base = default if isinstance(default, TradeStyle) else TradeStyle()
    if value is None:
        return base
    if isinstance(value, TradeStyle):
        source = value
    elif isinstance(value, dict):
        source = TradeStyle(
            long_entry=value.get('long_entry'),
            short_entry=value.get('short_entry'),
            long_exit=value.get('long_exit'),
            short_exit=value.get('short_exit'),
            line_color=value.get('line_color', base.line_color),
            line_width=value.get('line_width', base.line_width),
            line_dash=value.get('line_dash', base.line_dash),
            show=value.get('show', base.show))
    else:
        return base
    return TradeStyle(
        long_entry=_trade_marker_style(source.long_entry, base.long_entry),
        short_entry=_trade_marker_style(source.short_entry, base.short_entry),
        long_exit=_trade_marker_style(source.long_exit, base.long_exit),
        short_exit=_trade_marker_style(source.short_exit, base.short_exit),
        line_color=(source.line_color if source.line_color is not None
                    else base.line_color),
        line_width=(source.line_width if source.line_width is not None
                    else base.line_width),
        line_dash=(source.line_dash if source.line_dash is not None
                   else base.line_dash),
        show=bool(source.show))


def resolve_tradestyle(strategy=None, default=None) -> TradeStyle:
    """## 统一解析入场/离场连线样式（bokeh 与 pylightcharts 共用）。

    优先级：``strategy.config.tradestyle`` > 策略属性 ``self.tradestyle`` >
    ``default`` > 内置默认 :class:`TradeStyle`。返回的一定是**补全过的**
    :class:`TradeStyle`（四个标记 + 连线字段都不为 None ✓）。
    """
    for source in (getattr(strategy, 'config', None), strategy):
        if source is None:
            continue
        value = getattr(source, 'tradestyle', None)
        if value is not None:
            return normalise_tradestyle(value)
    return normalise_tradestyle(default)


#: 价格轴上下余量默认值（LWC `scaleMargins`，面板高度的比例）。
#: LWC 自带的是 ``top 0.2 / bottom 0.1`` —— 价格只占面板 70%，上下看着很空、
#: 图表被压；这里改成上下各 3%（价格占 94%）。
#: 想回到 LWC 原样传 ``y_margin=(0.2, 0.1)``；想铺满传 ``y_margin=0.0``。


def _addict__setattr__(self, name, value):
    super(Addict, self).__setattr__(name, value)
    # 使用 object.__getattribute__ 避免触发 Addict 的 __getattr__ 导致递归
    try:
        _bt_lines = object.__getattribute__(self, '_bt_lines')
        if isinstance(_bt_lines, Lines) and name not in _bt_lines:
            _bt_lines.append(name)
    except AttributeError:
        pass


def _addict__setitem__(self, name, value):
    super(Addict, self).__setitem__(name, value)
    # 使用 object.__getattribute__ 避免触发 Addict 的 __getattr__ 导致递归
    try:
        _bt_lines = object.__getattribute__(self, '_bt_lines')
        if isinstance(_bt_lines, Lines) and name not in _bt_lines:
            _bt_lines.append(name)
    except AttributeError:
        pass


def _addict__delattr__(self, name):
    super(Addict, self).__delattr__(name)
    # 使用 object.__getattribute__ 避免触发 Addict 的 __getattr__ 导致递归
    try:
        _bt_lines = object.__getattribute__(self, '_bt_lines')
        if isinstance(_bt_lines, Lines) and name in _bt_lines:
            _bt_lines.pop(_bt_lines.index(name))
    except AttributeError:
        pass


# 内置指标属性lines实现指标列设置
Addict.__setattr__ = _addict__setattr__
Addict.__setitem__ = _addict__setitem__
Addict.__delattr__ = _addict__delattr__


class Lines(list):
    """## 指标线列表"""
    _ind_obj: KLine | IndFrame | IndSeries | Line | None
    _ind_source: KLine | IndFrame | IndSeries | Line | None
    _lines: Addict

    def __init__(self, *args) -> None:
        _args = []
        for arg in args:
            if isinstance(arg, (list, tuple)):
                _args.extend(*arg)
            else:
                _args.append(arg)
        super(Lines, self).__init__(_args)  # noqa
        object.__setattr__(self, "_ind_obj", None)
        object.__setattr__(self, "_ind_source", None)
        object.__setattr__(self, "_lines", Addict())
        self._lines.__dict__['_bt_lines'] = self

    def __setattr__(self, __name: str, __value: Any) -> None:  # noqa
        if isinstance(__value, (pd.Series, np.ndarray)):
            # 始终同步 _lines 字典，确保 base.py 中 tobtind 能正确提取
            self._lines[__name] = __value
            if self._ind_obj is None:
                pass  # 仅 _lines 存储
            else:
                assert len(__value) == self._ind_source.length, "传入数据长度与指标长度不符"
                if self._ind_obj.isMDim:
                    self._ind_obj[__name] = __value
                else:
                    self._ind_obj[:] = __value
            return
        return super().__setattr__(__name, __value)

    def __getattribute__(self, name) -> IndSeries | Line | Any:
        # 避免无限递归：使用 object.__getattribute__ 直接访问 _ind_obj
        try:
            _lines = object.__getattribute__(self, '_lines')
            if _lines is not None:
                result = _lines.get(name)
                if result is not None:
                    return result
        except:  # noqa
            ...
        try:
            _ind_source = object.__getattribute__(self, '_ind_source')
            lines = _ind_source.lines
        except AttributeError:
            _ind_source = None
            lines = []
        if _ind_source is None:
            return super().__getattribute__(name)

        if name in lines:
            if _ind_source.ndim == 1:
                return _ind_source
            return object.__getattribute__(_ind_source, name)

        return super().__getattribute__(name)

    @property
    def values(self) -> list[str]:
        """## 指标线列表"""
        return list(self)

    @property
    def items(self) -> dict[str, pd.Series | np.ndarray]:
        """## 指标线数据"""
        return self._lines

    def __call__(self, ind) -> Lines:
        object.__setattr__(self, "_ind_source", ind)
        return self


# ★ 2.0 重构第 3 步：交易内核（全局状态 / 账户 / 券商 / 订单）
from ._parts.account import (Base, Broker, BtAccount,  # noqa: E402,F401
                               BtPosition, OrderedAddict, Orders,
                               PositionCreator, StrategyInstances,
                               TqObjs)


class BtIndicatorDataSet(OrderedDict, OrderedAddict):
    """## 策略指标数据集有序字典"""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for key, value in self.items():
            self._validate_key(key)
            self._validate_value(
                value, ["Line", "IndSeries", "IndFrame"])

    @property
    def isplot(self) -> dict[str, bool]:
        """
        ## 获取指标绘图开关（属性接口，预留）
        - 用于控制所有指标是否显示在图表中，实际逻辑在setter中实现
        - 可集中设置是否画图

        Returns:
            dict: 指标名称和绘图开关状态的字典
        """
        return {k: v.isplot for k, v in self.items()}

    @isplot.setter
    def isplot(self, value: bool):
        for _, v in self.items():  # noqa
            v.isplot = bool(value)

    @property
    def height(self) -> dict:
        """## 获取指标绘图高度（属性接口，预留）
        - 用于控制所有画图指标的高度
        - 可集中设置所有指标高度

        Returns:
            dict: 指标名称与绘图高度字典
        """
        return {k: v.height for k, v in self.items}

    @height.setter
    def height(self, value):
        if isinstance(value, (float, int)) and value >= 10:
            for _, v in self.items():  # noqa
                v.height = int(value)

    def update_values(self):
        """## 更新指标数据"""
        for value in self.values():
            value._update_replace()


class KLinesSet(OrderedDict, OrderedAddict):
    """## 策略KLine数据集有序字典"""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # 优化：添加缓存机制，避免重复计算
        self._max_length_cache = None
        self._lengths_cache = None
        self._max_length: int | None = None
        for key, value in self.items():
            self._validate_key(key)
            self._validate_value(value, "KLine")

    @property
    def max_length(self) -> int:
        """## KLine数据最大长度

        ⚠ **不能缓存**：实盘里 K 线是 ``_inplace_values()`` **原地长起来**的
        （不经过 ``add_data`` / ``update_values`` → 不会清缓存 ✗），缓存住就
        永远返回**初始化时**的长度。而 ``Strategy.__setattr__`` 正是用
        ``len(ind) in self._btklinedataset.lengths`` 判断“这个指标该不该登记”：
        长度对不上 → **新指标永远登记不进去** → 图上指标值就停在初始化那一刻
        （“初始化时的最后一根到最新一根前全部是固定值”✗）。
        """
        return max((len(value) for value in self.values()), default=0)

    @property
    def lengths(self) -> list[int]:
        """## 各个数据长度（**实时计算**，理由见 :attr:`max_length` ✓）。"""
        return [len(value) for value in self.values()]

    @property
    def cycles(self) -> list[int]:
        """## 各个数据周期"""
        return [value.cycle for _, value in self.items()]

    @property
    def date_index(self) -> pd.Index:
        """## KLine数据时间日期索引,用于回测分析"""
        max_length = self.max_length
        return pd.Index(list(filter(lambda x: len(x) == max_length, self.values()))[0].datetime.values)  # noqa

    @property
    def default_kline(self) -> KLine:
        """## KLine数据默认数据,索引为0的KLine数据"""
        return self[0]

    @property
    def last_kline(self) -> KLine:
        """## KLine数据最后添加的数据"""
        return self[-1]

    def add_data(self, key: str | int, value: KLine) -> None:
        """## 向数据集中添加数据,当键相同时直接代替原数据"""
        self._validate_key(key)
        self._validate_value(value, "KLine")
        self[key] = value
        # 优化：添加数据时清除缓存，确保下次访问时重新计算
        self._max_length_cache = None
        self._lengths_cache = None
        if not hasattr(self, "_isha"):
            self._isha = []
        self._isha.append(value._indsetting.isha)
        if not hasattr(self, "_islr"):
            self._islr = []
        self._islr.append(value._indsetting.islr)
        if self._max_length is None:
            self._max_length = len(value)
        else:
            self._max_length = max(self._max_length, len(value))

    def update_values(self):
        """## 更新K线数据"""
        for value in self.values():
            value._update_replace()
        # 优化：更新数据时清除缓存，确保下次访问时重新计算
        self._max_length_cache = None
        self._lengths_cache = None

    @property
    def tq_klines(self) -> list[pd.DataFrame]:
        """## 天勤K线数据集"""
        return [kline._dataset.tq_object for _, kline in self.items()]

    def get_replay_data(self, index) -> dict[str, KLine | pd.DataFrame]:
        return {k: v.pandas_object[:index+1] for k, v in self.items()}

    @property
    def isha(self) -> list[bool]:
        return self._isha

    @property
    def islr(self) -> list[bool]:
        return self._islr

    def update_values(self):  # noqa
        """## 更新K线数据"""
        for value in self.values():
            value._update_replace()

    @property
    def height(self) -> dict:
        """## 获取指标绘图高度（属性接口，预留）
        - 用于控制所有K线图指标的高度
        - 可集中设置所有指标高度

        Returns:
            dict: 指标名称与绘图高度字典
        """
        return {k: v.height for k, v in self.items}

    @height.setter
    def height(self, value):
        if isinstance(value, (float, int)) and value >= 100:
            for _, v in self.items():  # noqa
                v.height = int(value)


@dataclass
class DefaultIndicatorConfig(DataSetBase):
    """## 默认指标配置"""
    id: BtID = field(default_factory=BtID)
    sname: str = "name"
    ind_name: str = "ind_name"
    lines: list[str] = field(default_factory=lambda: ["line",])
    category: str | None = None
    isplot: bool = True
    ismain: bool = False
    isreplay: bool = False
    isresample: bool = False
    overlap: bool = False
    isindicator: bool = True
    iscustom: bool = False
    dim_math: bool = True
    heigth: int = 150


@dataclass
class CandleStyle(DataSetBase):
    """## 蜡烛图风格"""
    bear: str | Colors = Colors.tomato
    bull: str | Colors = Colors.lime


@dataclass
class LineStyle(DataSetBase):
    """## 指标线风格"""
    line_dash: str | LineDash = LineDash.solid
    line_width: int | float = 1.3
    line_color: str | Colors | None = None
    #: 默认**显示**价格线 / 价格标签（用户要求：所有指标默认打开 ✓）。
    #: 策略里显式写 ``price_line=False`` / ``price_label=False`` 仍会覆盖 ✓。
    price_line: bool = True
    price_label: bool = True
    # [新增] 柱体线(``line_dash=LineDash.vbar``)的**柱底基线**, 默认 None(=0.0)。
    #   柱体跳度为 [vbar_base, 该线数值]; 上下行配色也按"数值 vs 基线"判定。
    #   默认 0.0 与旧行为完全一致(旧代码把柱底硬编码为 0、配色用 ind>0)。
    #   用途: 像 LuxAlgo 市场结构振荡器的周期柱那样**围绕中轴(50)振荡**的柱状指标,
    #   需要把柱底抬到 50 才能画对位置。
    vbar_base: float | None = None
    # [新增] 柱体线(``line_dash=LineDash.vbar``)的**上下行配色**:
    #   > ``vbar_base`` 的柱用 ``vbar_up_color``，否则用 ``vbar_down_color``。
    #   不设(None) 就跟主图 K 线的上涨/下跌色一致（``candlestyle`` /
    #   ``color_by``；都没设时用 pylightcharts 默认的 #26a69a / #ef5350）。
    #   只在 ``line_dash=LineDash.vbar`` 时生效，其它线型忽略。
    #   例: ``LineStyle(line_dash=LineDash.vbar, vbar_up_color='red',
    #                   vbar_down_color='green', vbar_base=0)``
    #   优先级: vbar_up_color/vbar_down_color > line_color(单色) > K 线色 > 默认色
    vbar_up_color: str | Colors | None = None
    vbar_down_color: str | Colors | None = None
    # [新增] 柱体上下行配色的**分界位置**（默认 None = 跟随 ``vbar_base``，
    #   再默认 0）。用于“柱子从 0 画起、但按 50 分色”这类指标。
    vbar_color_base: float | None = None


@dataclass
class TableStyle(DataSetBase):
    """## 指标统计表格风格（pylightcharts 浮动表格）。

    像 :class:`LineStyle` 一样写在指标类的类体里即可，框架会把它存进
    ``PlotInfo.tablestyle``，图表侧（``minibt.strategy.realtime.apply_indicator_tables``）
    用 ``chart.create_table`` 画出来：

    .. code-block:: python

        class MyIndicator(BtIndicator):
            tablestyle = TableStyle(
                position='top-left', draggable=True,
                headings=('Metric', 'Value'),
                rows=[('RSI', '70 / 30')])

    ``rows`` 既可以是静态的 ``[(标签, 值), ...]``，也可以是
    ``callable(indicator[, index]) -> [(标签, 值), ...]``（拿得到算完的
    ``IndFrame``，用于“当前值”“Detected”这类动态单元格）。

    * ``live=True``（默认）时表格**跟随十字光标**：鼠标在哪根 bar 就把 ``index``
      传成那根（不传时是最后一根），移出 K 线回到最后一根；
    * ``margin_x`` / ``margin_y``：离“该角最近的水平/垂直边”的像素间距；
    * ``header`` / ``footer``：表格标题 / 脚注（对应 ``table.header(1)`` +
      ``table.header[0] = ...``）。
    """
    position: str = 'top-right'
    headings: tuple = ()
    rows: list | Callable = field(default_factory=list)
    width: float = 0.24
    height: float = 0.24
    draggable: bool = True
    #: 水平间距 px：从“该角最近的左/右边”到表格的距离
    margin_x: float = 0.0
    #: 垂直间距 px：从“该角最近的上/下边”到表格的距离
    margin_y: float = 0.0
    #: 表格标题（header 区），None = 不显示
    header: str | None = None
    #: 表格脚注（footer 区），None = 不显示
    footer: str | None = None
    #: 跟随光标 / 实时刷新：显示鼠标所在时间的值（移出 K 线回最后一根）；
    #: 实时图表行情推进时也会用最新值重填
    live: bool = True
    background_color: str | None = None
    border_color: str | None = None
    show: bool = True


class LineStyleType:
    """## 设置指标线风格代理类型"""
    long_signal: LineStyle
    exitlong_signal: LineStyle
    short_signal: LineStyle
    exitshort_signal: LineStyle

    def __init__(self, dataframe):
        # 使用 object.__setattr__ 避免触发自定义的 __setattr__
        object.__setattr__(self, '_dataframe', dataframe)

    def __getattr__(self, name) -> LineStyle:
        # 代理属性获取到 dataframe 的 linstyle 字典
        return getattr(object.__getattribute__(self, '_dataframe')._plotinfo.linestyle, name)

    def __setattr__(self, name, value):
        # 代理属性设置到 dataframe 的 linstyle 字典
        # 注意: 用字典赋值而非 setattr, 因为框架对 Addict.__setattr__ 做了
        # 行追踪补丁, 直接 setattr 会写到实例属性而不会更新字典键。
        _linestyle = object.__getattribute__(
            self, '_dataframe')._plotinfo.linestyle
        if name in _linestyle:
            _linestyle[name] = value


class LineAttrType:
    """## 设置指标线属性风格代理类型"""
    long_signal: str | float | LineDash | Colors
    exitlong_signal: str | float | LineDash | Colors
    short_signal: str | float | LineDash | Colors
    exitshort_signal: str | float | LineDash | Colors

    def __init__(self, dataframe, attr):
        object.__setattr__(self, '_dataframe', dataframe)
        object.__setattr__(self, '_attr', attr)

    def __getattr__(self, name):
        # 返回代理对象，允许链式操作
        return LineAttrProxy(object.__getattribute__(self, '_dataframe'), name)

    def __setattr__(self, name, value):
        if name == '_dataframe':
            object.__setattr__(self, name, value)
        else:
            # 直接设置指定线条的 line_dash
            df: IndFrame = object.__getattribute__(self, '_dataframe')
            attr = object.__getattribute__(self, '_attr')
            if name not in df._plotinfo.linestyle:
                df._plotinfo.linestyle[name] = LineStyle()
            setattr(df._plotinfo.linestyle[name], attr, value)


class LineAttrProxy:
    """## 代理类，支持链式赋值 d.line_dash.line = value"""

    def __init__(self, dataframe, key):
        object.__setattr__(self, '_dataframe', dataframe)
        object.__setattr__(self, '_key', key)

    def __setattr__(self, name, value):
        if name in ['_dataframe', '_key']:
            object.__setattr__(self, name, value)
        else:
            # 设置指定属性的 line_dash
            df: IndFrame = object.__getattribute__(self, '_dataframe')
            key = object.__getattribute__(self, '_key')
            if key not in df._plotinfo.linestyle:
                df._plotinfo.linestyle[key] = LineStyle()
            setattr(df._plotinfo.linestyle[key], name, value)


class SignalStyleType:
    """## 设置信号指标线风格代理类型"""
    long_signal: SignalStyle
    exitlong_signal: SignalStyle
    short_signal: SignalStyle
    exitshort_signal: SignalStyle

    def __init__(self, dataframe):
        # 使用 object.__setattr__ 避免触发自定义的 __setattr__
        object.__setattr__(self, '_dataframe', dataframe)

    def __getattr__(self, name) -> SignalStyle:
        # 代理属性获取到 dataframe 的 signalstyle 字典
        return getattr(object.__getattribute__(self, '_dataframe')._plotinfo.signalstyle, name)

    def __setattr__(self, name, value):
        # 代理属性设置到 dataframe 的 signalstyle 字典(用字典赋值, 原因同 LineStyleType)
        _signalstyle = object.__getattribute__(
            self, '_dataframe')._plotinfo.signalstyle
        if name in _signalstyle:
            _signalstyle[name] = value


class SignalAttrType:
    """## 设置信号指标线属性风格代理类型"""
    long_signal: str | Markers | bool | float | SignalLabel
    exitlong_signal: str | Markers | bool | float | SignalLabel
    short_signal: str | Markers | bool | float | SignalLabel
    exitshort_signal: str | Markers | bool | float | SignalLabel

    def __init__(self, dataframe, attr):
        object.__setattr__(self, '_dataframe', dataframe)
        object.__setattr__(self, '_attr', attr)

    def __getattr__(self, name) -> SignalStyle:
        # 返回代理对象，允许链式操作
        return SignalAttrProxy(object.__getattribute__(self, '_dataframe'), name)

    def __setattr__(self, name, value):
        if name == '_dataframe':
            object.__setattr__(self, name, value)
        else:
            # 直接设置指定线条的属性
            df: IndFrame = object.__getattribute__(self, '_dataframe')
            if name not in df._plotinfo.signalstyle:
                return
            attr = object.__getattribute__(self, '_attr')
            df._plotinfo.set_signal_attr(attr, name, value)


class SignalAttrProxy:
    """## 代理类，支持链式赋值 d.signal_key.long_signal = value"""

    def __init__(self, dataframe, key):
        object.__setattr__(self, '_dataframe', dataframe)
        object.__setattr__(self, '_key', key)

    def __setattr__(self, name, value):
        if name in ['_dataframe', '_key']:
            object.__setattr__(self, name, value)
        else:
            # 设置指定属性的属性
            key = object.__getattribute__(self, '_key')
            df: IndFrame = object.__getattribute__(self, '_dataframe')
            if key not in df._plotinfo.signallines:
                return
            df._plotinfo.set_signal_attr(key, name, value)


@dataclass
class SignalStyle(DataSetBase):
    """## 信号指标线风格"""
    key: str
    color: str
    marker: str
    overlap: bool = True
    show: bool = True
    #: 箭头大小。**默认按渲染引擎取**（bokeh 12 / pylightcharts 8）：
    #: pylightcharts 的自定义序列 12 会显得偏大（用户反馈 ✗）。
    #: 这里留 `None`，真正取值在 `resolved_size()` 里按引擎算 ✓
    size: int | float | None = None
    label: bool | SignalLabel = False

    #: 各引擎的默认箭头大小
    DEFAULT_SIZE = {'bokeh': 12, 'pylightcharts': 8}  # noqa

    def resolved_size(self, engine: str = '') -> int:
        """箭头大小：显式设了就用，否则按引擎默认（bokeh 12 / pylightcharts 8）✓

        ★ 2026-11-24：不再反查 `btplot`（底座依赖上层 ✗）——
        调用方传 `engine`，不传按 pylightcharts 默认 ✓
        """
        if self.size:
            return int(self.size)
        name = str(engine or '').strip().lower() or 'pylightcharts'
        if 'bokeh' in name:
            return int(self.DEFAULT_SIZE['bokeh'])
        return int(self.DEFAULT_SIZE['pylightcharts'])

    def plot_values(self, engine: str = 'bokeh') -> list:
        """与 :meth:`values` 同序，但 ``size`` **已按引擎解析好** ✓

        ⚠ ``size`` 默认是 ``None``（真正取值在 :meth:`resolved_size` 里按
        渲染引擎算）。图表引擎以前直接 ``list(style.values())`` 解包再
        ``float(size)`` → ``float(None)`` → 回测画图直接报
        ``TypeError: float() argument must be … not 'NoneType'`` ✗
        （用户 2026-11-2x 实测：``Bt().run(gui=Gui.Bokeh)``）。
        """
        return signal_style_values(self, engine)

    def set_default_label(self, name: str):
        self.name = name
        self.label = default_signal_label.get(
            name).copy().set_position(name, self.key)
        return self

    def set_label(self,
                  text: str = "",
                  size: int = 10,
                  style: Literal["normal", "bold"] = "bold",
                  color: str = "red", **kwargs) -> SignalStyle:
        if not hasattr(self, "name"):
            self.name = kwargs.pop("name", "")
        text = text if isinstance(
            text, str) and text else signal_text_map.get(self.name)
        self.label = SignalLabel(
            text, size, style, color).set_position(self.name, self.key)
        return self

    def set_text_style(self, **kwargs):
        """## 逐点文本样式（只作用于这条信号线，两个引擎共用一套键）

        例：``SignalStyle('low', 'red', Markers.triangle).set_label('B')
        .set_text_style(font_size=14, text_color='#ffd400')``
        """
        if not isinstance(self.label, SignalLabel):
            # 在**类体**里直接调用时还没有 name（只有 set_label /
            # set_default_label 才会设它），用空名 + key 兜底；
            # 同时把自动排布偏移算出来（SignalLabel.vars 需要 x/y_offset）
            self.label = SignalLabel()
            self.label.set_position(getattr(self, 'name', '') or '', self.key)
        self.label.set_text_style(**kwargs)
        return self


def resolve_signal_size(style, engine: str = 'bokeh') -> float:
    """信号箭头大小（``SignalStyle`` / 普通 dict 都认，``None`` → 按引擎默认）✓

    ``PlotInfo.vars`` 会把 ``signalstyle`` 递归成**普通 dict**（``size=None``），
    图表引擎直接 ``float(size)`` 就炸 ✗ → 统一在这里取值。
    """
    is_dict = isinstance(style, dict)
    size = style.get('size') if is_dict else getattr(style, 'size', None)
    if size is None and not is_dict:
        resolver = getattr(style, 'resolved_size', None)
        if callable(resolver):
            try:
                return float(resolver(engine))
            except Exception:                                # noqa: BLE001
                ...
    if size is None:
        name = str(engine or '').strip().lower()
        return float(12 if 'bokeh' in name else 8)
    try:
        return float(size)
    except (TypeError, ValueError):
        name = str(engine or '').strip().lower()
        return float(12 if 'bokeh' in name else 8)


def signal_style_values(style, engine: str = 'bokeh') -> list:
    """``SignalStyle`` / dict → 与 ``.values()`` 同序的值，``size`` 已解析 ✓

    图表引擎拿到的 ``plotinfo['signalstyle']`` 是 ``PlotInfo.vars`` 递归后的
    **普通 dict**（``size=None``）→ 直接 ``float(None)`` 报错 ✗
    （用户 2026-11-2x 实测：``Bt().run(gui=Gui.Bokeh)``）。
    """
    try:
        values = list(style.values())
        keys = list(style.keys())
    except AttributeError:
        return list(style)
    if 'size' in keys:
        values[keys.index('size')] = resolve_signal_size(style, engine)
    return values


signal_text_map = {
    "long_signal": "Long Entry",    # 多头入场标签
    "short_signal": "Short Entry",  # 空头入场标签
    "exitlong_signal": "Exit Long",  # 多头离场标签
    "exitshort_signal": "Exit Short"  # 空头离场标签
}

long_label = dict(size=10, style="bold", color="red")  # noqa
short_label = dict(size=10, style="bold", color="green")  # noqa

default_signal_label = {
    "long_signal": SignalLabel("Long Entry", **long_label),    # 多头入场标签
    "short_signal": SignalLabel("Short Entry", **short_label),  # 空头入场标签
    "exitlong_signal": SignalLabel("Exit Long", **short_label),  # 多头离场标签
    "exitshort_signal": SignalLabel("Exit Short", **long_label)  # 空头离场标签
}


def default_signal_style(name: str, overlap: bool = True,
                         show: bool = True, size=None) -> SignalStyle:
    """## 默认信号指标风格

    Args:
        name (str): 信号线名称
        overlap (bool, optional): 是否显示. Defaults to True.
        show (bool, optional): 是否显示. Defaults to True.
        size (_type_, optional): 图标大小. Defaults to 12..

    Returns:
        SignalStyle

    信号样式规则（四种信号各具特色，便于区分）：
        - long_signal: 多头买入信号 → 绿色三角形（lime + triangle）显示在低点
        - short_signal: 空头卖出信号 → 红色倒三角形（tomato + inverted_triangle）显示在高点
        - exitlong_signal: 多头平仓信号 → 橙色圆形（orange + circle）显示在高点
        - exitshort_signal: 空头平仓信号 → 蓝色圆形（blue + circle）显示在低点
    """
    if name == "long_signal":
        # 多头买入信号：绿色三角形显示在低点
        return long_signal_style(overlap, show, size)
    elif name == "short_signal":
        # 空头卖出信号：红色倒三角形显示在高点
        return short_signal_style(overlap, show, size)
    elif name == "exitlong_signal":
        # 多头平仓信号：橙色圆形显示在高点（与long_signal区分）
        return exit_long_signal_style(overlap, show, size)
    elif name == "exitshort_signal":
        # 空头平仓信号：蓝色圆形显示在低点（与short_signal区分）
        return exit_short_signal_style(overlap, show, size)
    else:
        # 默认使用空头信号样式
        return short_signal_style(overlap, show, size)


def long_signal_style(overlap: bool = True, show: bool = True,
                      size=None) -> SignalStyle:
    """## 多头买入或空头平仓信号风格

    Args:
        overlap (bool, optional): 是否显示. Defaults to True.
        show (bool, optional): 是否显示. Defaults to True.
        size (_type_, optional): 图标大小. Defaults to 12..

    Returns:
        SignalStyle
    """
    return SignalStyle("low", "lime", "triangle", overlap, show, size)


def short_signal_style(overlap: bool = True, show: bool = True,
                       size=None) -> SignalStyle:
    """## 多头平仓或空头卖出信号风格

    Args:
        overlap (bool, optional): 是否显示. Defaults to True.
        show (bool, optional): 是否显示. Defaults to True.
        size (_type_, optional): 图标大小. Defaults to 12..

    Returns:
        SignalStyle
    """
    return SignalStyle("high", "tomato", "inverted_triangle", overlap, show, size)


def exit_long_signal_style(overlap: bool = True, show: bool = True,
                           size=None) -> SignalStyle:
    """## 多头平仓信号风格（与long_signal区分）

    Args:
        overlap (bool, optional): 是否显示. Defaults to True.
        show (bool, optional): 是否显示. Defaults to True.
        size (_type_, optional): 图标大小. Defaults to 12..

    Returns:
        SignalStyle
    """
    return SignalStyle("high", "orange", "circle_x", overlap, show, size)


def exit_short_signal_style(overlap: bool = True, show: bool = True,
                            size=None) -> SignalStyle:
    """## 空头平仓信号风格（与short_signal区分）

    Args:
        overlap (bool, optional): 是否显示. Defaults to True.
        show (bool, optional): 是否显示. Defaults to True.
        size (_type_, optional): 图标大小. Defaults to 12..

    Returns:
        SignalStyle
    """
    return SignalStyle("low", "#908EEB", "circle_x", overlap, show, size)


@dataclass
class VPStyle(DataSetBase):
    """## 成交量分布图（Volume Profile）风格 —— **`category='vp'` 专用**

    只有 `category='vp'` 的指标（`RollingVolumeProfile` / `VolumeProfileMA`）
    会读它，pylightcharts 与 bokeh 两侧**同步生效**；其它指标设了也没用。

    像其它样式一样直接写在指标类的类体里（构造时也可用 `vpstyle=` 覆盖），
    或运行时改 ``ind.plotinfo.vpstyle``::

        class MyVP(BtIndicator):
            category = 'vp'
            lines = tuple(f'vp{j}' for j in range(40))
            vpstyle = VPStyle(bar_color='#26a69a', fill_alpha=0.55,
                              profile_frac=0.24, bin_ratio=0.8,
                              highlight_poc=False)

    ### 字段说明

    | 字段 | 类型 | 默认值 | 说明 |
    | --- | --- | --- | --- |
    | bar_color | str or Colors | '#3498db' | 横条颜色 |
    | poc_color | str or Colors | '#f39c12' | 量最大那一档（POC）的颜色 |
    | highlight_poc | bool | True | 是否用 `poc_color` 高亮 POC 档；False = 全部用 `bar_color` |
    | fill_alpha | float | 0.6 | 横条透明度（0~1） |
    | line_color | str or Colors or None | 'white' | 横条描边颜色；None = 不描边 |
    | line_width | float | 0.4 | 描边宽度（0 = 不描边） |
    | profile_frac | float | 0.30 | **满量程柱长** = 当前可视跨度 × 它（“柱体大小”） |
    | bin_ratio | float | 0.88 | 单根横条的**高度占档距的比例**（柱体粗细） |
    | price_bars | int or None | None | 档区窗口（该根往前多少根的 `[min(low), max(high)]`）；None = 跟指标 `params.price_bars` |
    | show_axis | bool | False | bokeh 顶部“成交量刻度”轴（默认关闭，只留分布柱体；pylightcharts 无此项） |
    | axis_column | str or None | None | 用哪个指标列作为 VP 的纵轴（如 MACD 柱 `hist`）；None = 用 K 线 `low/high` 价格区间 |
    | color_mode | str or None | None | `sign` = 按档位中心正负着色（MACD 柱 VP：正绿负红）；None = 沿用 K 线涨跌拆分 |

    ### 几何约定（两侧一致）

    - 位置**固定在可视范围最右端**（成交量 0 刻度），向左生长；
    - 鼠标在图上时画**鼠标那根**的分布（仅在 pylightcharts 下有鼠标跟随，
      bokeh 走它自己的十字线交互），鼠标移出则用最右那根。
    """
    bar_color: str | Colors = '#3498db'
    poc_color: str | Colors = '#f39c12'
    highlight_poc: bool = True
    fill_alpha: float = 0.6
    line_color: str | Colors | None = 'white'
    line_width: float = 0.4
    profile_frac: float = 0.30
    bin_ratio: float = 0.88
    price_bars: int | None = None
    show_axis: bool = False
    axis_column: str | None = None
    color_mode: str | None = None


#: `VPStyle` 的默认值（`vp_style_values` 用）
VP_STYLE_DEFAULTS = {
    'bar_color': '#3498db',
    'poc_color': '#f39c12',
    'highlight_poc': True,
    'fill_alpha': 0.6,
    'line_color': 'white',
    'line_width': 0.4,
    'profile_frac': 0.30,
    'bin_ratio': 0.88,
    'price_bars': None,
    'show_axis': False,
    'axis_column': None,
    'color_mode': None,
}


def vp_style_values(style) -> dict:
    """`VPStyle`（或 dict / None）-> 完整的样式字典。

    **只有 `category='vp'` 的指标会读它**；pylightcharts
    （``minibt/strategy/realtime.py``）与 bokeh
    （``minibt/strategy/bokeh_plot.py`` / ``minibt/btplot.py``）两侧都用这个
    函数取值，保证同一个 ``vpstyle`` 两边一致。
    """
    values = dict(VP_STYLE_DEFAULTS)
    if style is None:
        return values
    if hasattr(style, 'get'):
        def _get(key, default=None):
            return style.get(key, default)
    else:
        def _get(key, default=None):
            return getattr(style, key, default)
    for key in values:
        value = _get(key, None)
        if value is not None:
            values[key] = bool(value) if key == 'highlight_poc' else value
    return values


@dataclass
class WaterMark(DataSetBase):
    text: str = ""
    font_size: int = 44
    # color: str = 'rgba(180, 180, 200, 0.5)'


@dataclass
class BandStyle(DataSetBase):
    """## 带风格（两条指标线之间填充背景色）

    用于在 btplot 图表中将指定的两条指标线（lower/upper）之间区域填充为半透明背景色，
    直观展示通道、区间、趋势带等视觉效果。底层基于 Bokeh 的 `Band` 注解实现。

    ### 📘 **文档参考**:
    - 使用教程：docs/minibt_basic/1.25minibt_band_background_fill.md

    ### 使用示例:
    ```python
    class DualBand(BtIndicator):
        lines = ('ma_fast', 'ma_slow', 'upper', 'lower')

        def __init__(self):
            ... # noqa
            # 链式添加填充带（相同 lower+upper 自动去重）
            self.plotinfo.bandstyle += BandStyle(
                lower='lower', upper='upper',
                fill_color='green', fill_alpha=0.1,
            )
            self.plotinfo.bandstyle += BandStyle(
                lower='ma_fast', upper='ma_slow',
                fill_color='orange', fill_alpha=0.15,
            )
    ```

    ### 字段说明:

    | 字段 | 类型 | 默认值 | 说明 |
    | --- | --- | --- | --- |
    | lower | str | （必填） | 下限线列名，必须是指标 lines 中已存在的线条 |
    | upper | str | （必填） | 上限线列名，必须是指标 lines 中已存在的线条 |
    | level | Literal | "underlay" | 渲染层级（见下方层级说明表） |
    | fill_alpha | float | 0.03 | 填充透明度，取值 0~1 |
    | fill_color | str \\| Colors | Colors.steelblue | 填充颜色 |
    | line_color | str \\| Colors \\| None | None | 边线颜色，None 表示不绘制边线 |

    ### level 渲染层级说明（从下到上渲染顺序）:

    | 值 | 说明 |
    | --- | --- |
    | 'image' | 最底层（图片层） |
    | 'underlay' | 背景层，画在数据下方（推荐，不遮挡指标线） |
    | 'glyph' | 数据层，与数据同层 |
    | 'guide' | 参考线层 |
    | 'annotation' | 注解层（Bokeh Band 默认值） |
    | 'overlay' | 最顶层 |

    ### 注意事项:
    - lower/upper 必须是指标 lines 中已存在且 isplot=True 的线条名称，
      否则该填充带不会渲染
    - 当指标分主图/副图（overlap）时，填充带会根据 lower/upper 所属的
      图表面板自动绘制到对应面板中
    - 同一 (lower, upper) 组合重复添加时自动跳过（去重）
    """
    lower: str                                                                                  # 下限
    # 上限
    upper: str
    level: Literal["image", "underlay", "glyph", "guide",
                   "annotation", "overlay"] = "underlay"     # 画在数据下方(背景)
    # 透明度
    fill_alpha: float = 0.03
    # 填充色
    fill_color: str | Colors = Colors.steelblue
    # 不画边线
    line_color: str | Colors | None = None


def band_add(self, other):
    if isinstance(other, BandStyle):
        if not any(b.lower == other.lower and b.upper == other.upper for b in self):
            self.append(other)
    elif isinstance(other, Iterable):
        for item in other:
            if isinstance(item, BandStyle):  # noqa
                if not any(b.lower == item.lower and b.upper == item.upper for b in self):
                    self.append(item)
    return self


def band_sub(self, other):
    if isinstance(other, BandStyle):
        for i, b in enumerate(self):
            if b.lower == other.lower and b.upper == other.upper:
                self.pop(i)
                break
    elif isinstance(other, Iterable):
        for item in other:
            if isinstance(item, BandStyle):
                for i, b in enumerate(self):
                    if b.lower == item.lower and b.upper == item.upper:
                        self.pop(i)
                        break
    return self


class BandList(list):
    """## 带风格列表(两条线之间填充背景色)

    继承自 list，支持 += 和 -= 运算符
    用法:
        bandstyle = BandList()
        bandstyle += BandStyle(lower='ma5', upper='ma20', fill_color='green')
        bandstyle += [BandStyle(...), BandStyle(...)]
        bandstyle -= BandStyle(lower='ma5', upper='ma20')

    methods:
        append: 添加 BandStyle
        pop: 移除并返回指定位置的 BandStyle
        find: 查找指定 lower/upper 的 BandStyle
        remove: 移除指定 lower/upper 的 BandStyle
    """

    __add__ = band_add
    __sub__ = band_sub
    __radd__ = band_add
    __rsub__ = band_sub
    __iadd__ = band_add
    __isub__ = band_sub

    def __init__(self, iterable=()):
        super().__init__()
        try:
            if isinstance(iterable, BandStyle):
                iterable = [iterable,]
            for item in iterable:
                if isinstance(item, BandStyle):
                    self.append(item)
                elif hasattr(item, 'vars') and isinstance(item.vars, dict):
                    item_vars = item.vars
                    if "lower" in item_vars and "upper" in item_vars:
                        self.append(BandStyle(**item_vars))
                elif isinstance(item, dict) and 'lower' in item and 'upper' in item:
                    self.append(BandStyle(**item))
        except TypeError:
            raise TypeError(
                f"只支持 BandStyle 、DataSetBase、dict类型数据, 收到 {type(item).__name__}")

    def __repr__(self):
        if not self:
            return f"{self.__class__.__name__}()"
        items = ", ".join(repr(b) for b in self)
        return f"{self.__class__.__name__}([{items}])"

    def append(self, item: BandStyle):
        """## 添加 BandStyle，已存在(相同 lower+upper)则跳过"""
        if not isinstance(item, BandStyle):
            raise TypeError(f"只支持 BandStyle 类型, 收到 {type(item).__name__}")
        if any(b.lower == item.lower and b.upper == item.upper for b in self):
            return
        super().append(item)

    def pop(self, index: int = -1) -> BandStyle:
        """## 移除并返回指定位置的 BandStyle"""
        if not self:
            raise IndexError("pop from empty BandList")
        return super().pop(index)

    def find(self, lower: str, upper: str) -> BandStyle | None:
        """## 查找指定 lower/upper 的 BandStyle"""
        for b in self:
            if b.lower == lower and b.upper == upper:
                return b
        return None

    def remove_by(self, lower: str, upper: str) -> bool:
        """## 按 lower/upper 移除 BandStyle"""
        for i, b in enumerate(self):
            if b.lower == lower and b.upper == upper:
                super().pop(i)
                return True
        return False


#: 逐点文本样式：**规范键 → 兼容别名**（老的 bokeh 风格键名继续可用）

#: 逐点文本样式的规范键（bokeh / pylightcharts 两个引擎共用同一套键名）
#: ``padding`` 目前只有 pylightcharts 支持（bokeh 的 LabelSet 没有内边距概念）


def normalise_text_item(value) -> tuple:
    """## 逐点文本元素 → ``(text, style)``

    * ``str`` / 数字 → ``(str, {})``（老写法：只有文本）；
    * 映射（如 ``{'text': 'BUY' + nl + 'CCI', 'font_size': 14}``）→ 文本 + 逐点样式；
    * ``None`` / ``NaN`` → ``(None, {})``（该信号点不写字）。
    """
    if value is None or (isinstance(value, float) and value != value):  # noqa
        return None, {}
    try:
        if pd.isna(value):
            return None, {}
    except (TypeError, ValueError):
        pass
    if isinstance(value, Mapping):
        data = dict(value)
        text = data.pop('text', data.pop('label', None))
        return (None if text is None else str(text),
                normalise_signal_text_style(data))
    text = str(value)
    return (text or None), {}


def _label_text_style(label) -> dict:
    """``SignalLabel`` / 它的 ``vars`` dict → 规范样式。

    ``x_offset`` / ``y_offset`` 是 ``SignalLabel`` 按文本宽度**自动**算出来的
    排布值，不算"用户样式"，这里丢掉（否则 pylightcharts 的居中和 bokeh 会
    叠加成双倍偏移）。用户要控制偏移请用 ``set_text_style(offset_x=...)``。
    """
    if not label or isinstance(label, str):
        return {}
    if hasattr(label, 'vars'):                 # SignalLabel
        data = dict(label.vars)
    elif isinstance(label, Mapping):           # 已经物化的 dict
        data = dict(label)
    else:                                      # 鸭子类型的对象（测试/自定义）
        data = {'font_size': getattr(label, 'size', None),
                'text_color': getattr(label, 'color', None),
                'font_weight': getattr(label, 'style', None)}
        for key in SIGNAL_TEXT_STYLE_KEYS:
            if key not in data:
                value = getattr(label, key, None)
                if value is not None:
                    data[key] = value
    data = {k: v for k, v in data.items() if k not in ('x_offset', 'y_offset')}
    return normalise_signal_text_style(data)


def resolve_signal_text_style(signal_texts_map: SignalText | None = None,
                              black_style: bool = False, *,
                              label=None, point=None, **overrides) -> dict:
    """## 解析逐点文本最终样式（两个图表引擎共用）

    优先级（后者覆盖前者）：

    1. 主题预设（``SignalText.black`` / ``white``，跟随深浅色）；
    2. 指标级 ``self.signaltext.style``（``set_text_style(...)``）；
    3. 逐线 ``SignalStyle.label``（``set_label(size=, color=)`` /
       ``set_text_style(...)``）；
    4. 逐点（文本数组元素写成 dict，如 ``{'text': ..., 'font_size': 14}``）；
    5. 调用方 ``overrides``（渲染端兜底用）。

    返回**规范键**的 dict（见 :data:`SIGNAL_TEXT_STYLE_KEYS`）；没显式设置过的键
    仍然带着主题预设值，所以"不设置"就等于跟随主题。
    """
    style = normalise_signal_text_style(
        SignalText.black if black_style else SignalText.white)
    custom = getattr(signal_texts_map, 'style', None)
    if custom and custom not in (SignalText.black, SignalText.white):
        style.update(normalise_signal_text_style(custom))
    if label is not None:
        style.update(_label_text_style(label))
    if point is not None:
        style.update(normalise_signal_text_style(point))
    if overrides:
        style.update(normalise_signal_text_style(overrides))
    return style


def _resolve_signal_text_style_legacy(signal_texts_map: SignalText | None = None,
                                      black_style: bool = False) -> dict:
    """## 解析信号文本实际生效样式

    SignalText 默认以 black 预设(self.style = self.black)初始化;
    渲染层按图表明暗主题自适应预设:
        - 深色主题(black_style=True)  → black 预设: 白字 + #333333 深底
        - 浅色主题(black_style=False) → white 预设: 黑字 + #EAEAEA 浅底
    用户通过 set_text_style() 显式自定义整套样式(值不同于任一内置预设)时,
    以自定义 signal_style 为准, 优先使用。
    """
    style = getattr(signal_texts_map, "style", None)
    if not style:
        return SignalText.black if black_style else SignalText.white
    # 内置预设(默认 black / set_default_style 切换的 black|white) → 跟随图表主题
    if style == SignalText.black or style == SignalText.white:
        return SignalText.black if black_style else SignalText.white
    # 显式自定义样式 → 优先使用
    return style


@dataclass
class PlotInfo(DataSetBase, metaclass=KeyMeta):
    """## 画图信息"""
    #: ⚠ **已废弃**（2026-10-16）：以前用来固定指标 pane 的像素高度。
    #: 现在两个引擎都不再读它 —— pylightcharts 按 **pane 比例**布局（主图:副图
    #: = 3:1，见 ``_apply_pane_stretch`` ✓），bokeh 那边也直接置 ``None`` ✓。
    #: 仅为兼容老脚本保留字段与 ``height=`` 形参，**传了不生效** ✓；
    #: 下一版连字段一起移除（见 ``待办计划.md`` ✓）。
    height: int = 150
    length: int = 0
    sname: str = "name"
    ind_name: str = "ind_name"
    lines: Lines[str] = field(
        default_factory=lambda: Lines("line"))
    line_filed: list[str] = field(default_factory=list)
    signallines: list[str] = field(default_factory=list)
    category: CategoryString | str = Category.Any
    isplot: bool | dict[str, bool] = True
    #: 是否在图表左上角显示这个指标的**图例（标签）行**；
    #: ``False`` = 只画线不显示标签（`legend` 是 backtrader plotinfo 的标准键名 ✓）。
    #: pylightcharts 侧对应 ``create_line(legend=False)`` —— 序列以空名字创建，
    #: 不生成图例行，但**数据仍按原名字映射**（不会踩「空名字导致卡死」的坑 ✓）。
    #: 也支持 ``dict``（按**线名**，如 ``{'zero': False}`` 只隐藏零轴那一行）/
    #: ``list``（按**线序**，与 ``isplot`` 一致）✓。
    legend: bool | dict | list = True
    overlap: bool | dict[str, bool] = False
    candlestyle: CandleStyle | None = None
    linestyle: Addict[str, LineStyle] | dict[str,
                                             LineStyle] = field(default_factory=Addict)
    signalstyle: Addict[str, SignalStyle] | dict[str,
                                                 SignalStyle] = field(default_factory=Addict)
    spanstyle: SpanList[SpanStyle] | list[SpanStyle] = field(
        default_factory=SpanList)
    watermark: WaterMark | None = None
    source: str = ""
    bandstyle: BandList[BandStyle] | list[BandStyle] | tuple[BandStyle] = field(
        default_factory=BandList)
    #: 成交量分布图风格 —— **只有 `category='vp'` 的指标会读**
    #: （`minibt/utils.py::VPStyle`；pylightcharts 与 bokeh 两侧同步生效）
    vpstyle: 'VPStyle | None' = None  # noqa
    signal_texts: SignalText = field(default_factory=dict)
    # 逐点/逐根配色规则（由 KLine/IndSeries/Line.color_by 追加，
    # 图表侧 minibt.strategy.realtime.apply_color_rules 落地上色）
    color_rules: list = field(default_factory=list)
    # 指标自带的统计表格（`TableStyle`，图表侧 apply_indicator_tables 落地）
    tablestyle: 'TableStyle | None' = None  # noqa
    # 表格行生成钩子（类上覆写的 `table_rows(self, index, values)`，
    # 已绑定到 IndFrame；`TableStyle.rows` 为空时图表侧用它）
    table_rows: 'Callable | None' = None  # noqa

    def __post_init__(self):
        assert isinstance(self.lines, Iterable), "lines为可迭代字符串类型"
        # 传入 dict 时统一转成 Addict，保证 line_style.xxx / signal_style.xxx 代理可用
        if not isinstance(self.linestyle, Addict):
            self.linestyle = Addict(self.linestyle)
        if not isinstance(self.signalstyle, Addict):
            self.signalstyle = Addict(self.signalstyle)
        self.set_lines_plot()
        self.set_lines_overlap()
        self.set_default_linestyle()
        self.set_spanstyle()
        self.set_bandstyle()
        self.set_default_signalstyle()
        self.set_default_signaltext()
        self.category = CategoryString(self.category)

    def set_default_signaltext(self):
        """## 设置默认信号文本"""
        self.signal_texts = SignalText(self.length, **self.signalstyle)

    def split_by_lines(self, selected_lines: list[str], split: bool = False) -> tuple[PlotInfo, PlotInfo] | PlotInfo:
        """## 根据指定的lines元素分割PlotInfo对象

        ### 参数:
        - selected_lines: 要提取的lines元素列表
        - split: 是否返回两个PlotInfo（True=返回(selected, remaining), False=只返回selected）

        ### 返回:
        - 如果split=True: 返回元组(包含selected_lines的PlotInfo, 包含剩余lines的PlotInfo)
        - 如果split=False: 返回包含selected_lines的PlotInfo
        """
        # 计算剩余lines
        selected_lines = [
            line for line in self.lines if line in selected_lines]
        remaining_lines = [
            line for line in self.lines if line not in selected_lines]

        # 创建包含selected_lines的PlotInfo
        selected_plotinfo = self.extract_by_lines(selected_lines)

        # 根据split参数决定返回值
        if split and remaining_lines:
            remaining_plotinfo = self.extract_by_lines(remaining_lines)
            return selected_plotinfo, remaining_plotinfo
        else:
            return selected_plotinfo

    def extract_by_lines(self, selected_lines: list[str]) -> PlotInfo:
        """## 根据指定的lines元素创建新的PlotInfo对象

        ### 参数:
        - selected_lines: 要提取的lines元素列表

        ### 返回:
        - 一个新的PlotInfo对象，只包含指定的lines及其相关属性
        """
        # 准备新对象的参数
        new_kwargs = {}

        # 处理基础属性
        for field_name in ['height', 'sname', 'ind_name', 'category', 'source']:
            new_kwargs[field_name] = deepcopy(getattr(self, field_name))

        # 设置lines
        new_kwargs['lines'] = Lines(*selected_lines)
        new_kwargs['line_filed'] = [f"_{string}" for string in selected_lines]

        # 处理signallines：只保留在selected_lines中的信号线
        new_signallines = [
            sig for sig in self.signallines if sig in selected_lines]
        new_kwargs['signallines'] = deepcopy(new_signallines)

        # 处理isplot
        if isinstance(self.isplot, dict):
            new_isplot = {line: self.isplot[line]
                          for line in selected_lines if line in self.isplot}
            new_kwargs['isplot'] = deepcopy(new_isplot)
        else:
            new_kwargs['isplot'] = deepcopy(self.isplot)

        # 处理overlap
        if isinstance(self.overlap, dict):
            new_overlap = {line: self.overlap[line]
                           for line in selected_lines if line in self.overlap}
            new_kwargs['overlap'] = deepcopy(new_overlap)
        else:
            new_kwargs['overlap'] = deepcopy(self.overlap)

        # 处理candlestyle
        new_kwargs['candlestyle'] = deepcopy(self.candlestyle)

        # 处理linestyle：只保留selected_lines对应的样式
        if isinstance(self.linestyle, Mapping):  # 兼容dict/Addict
            new_linestyle = {}
            for line in selected_lines:
                if line in self.linestyle:
                    new_linestyle[line] = deepcopy(self.linestyle[line])
            # 保持原类型（Addict/dict）
            if isinstance(self.linestyle, Addict):
                new_kwargs['linestyle'] = Addict(new_linestyle)
            else:
                new_kwargs['linestyle'] = dict(new_linestyle)
        else:
            new_kwargs['linestyle'] = deepcopy(self.linestyle)

        # 处理signalstyle：严格筛选！仅保留new_signallines中存在且在self.signalstyle中存在的键
        new_kwargs['signalstyle'] = Addict() if isinstance(
            self.signalstyle, Addict) else {}
        if isinstance(self.signalstyle, Mapping):  # 兼容dict/Addict
            new_signalstyle = {}
            # 仅遍历新的信号线列表，杜绝普通指标线混入
            for sig in new_signallines:
                if sig in self.signalstyle:
                    new_signalstyle[sig] = deepcopy(self.signalstyle[sig])
            # 保持原类型（Addict/dict）
            if isinstance(self.signalstyle, Addict):
                new_kwargs['signalstyle'] = Addict(new_signalstyle)
            else:
                new_kwargs['signalstyle'] = dict(new_signalstyle)
        else:
            new_kwargs['signalstyle'] = deepcopy(self.signalstyle)

        # 处理signal_texts：逐点信号标签文本, 仅保留被选中的行 (deepcopy 防共享引用)
        if isinstance(self.signal_texts, Mapping) and self.signal_texts:
            new_kwargs['signal_texts'] = {
                k: deepcopy(v) for k, v in self.signal_texts.items()
                if k in selected_lines}
        else:
            new_kwargs['signal_texts'] = deepcopy(self.signal_texts)

        # 处理spanstyle
        new_kwargs['spanstyle'] = deepcopy(self.spanstyle)

        # 创建新对象
        new_plotinfo = PlotInfo(**new_kwargs)

        return new_plotinfo

    def set_default_signalstyle(self):
        """## 设置默认信号指标线样式"""
        if not self.signallines:
            return  # 无信号线时直接返回，避免空操作

        # 初始化空字典（保持原类型）
        if not isinstance(self.signalstyle, (dict, Addict)):
            self.signalstyle = Addict() if hasattr(
                self, 'signalstyle') and isinstance(self.signalstyle, Addict) else {}

        # 仅遍历signallines，为每个信号线设置默认样式
        for sig_line in self.signallines:
            if sig_line not in self.signalstyle:  # 避免覆盖已有的自定义样式
                self.signalstyle[sig_line] = default_signal_style(sig_line)

        # 后续处理信号叠加逻辑
        self._set_signal_overlap()

    def _set_signal_overlap(self):
        """## 当指标图**完全没有画线**时，禁止副图上显示，否则会有冲突

        注意判据是"整个指标有没有画线"，不是"这条信号线有没有画线"：
        信号线本身 ``isplot=False``（只画标记、不画线）是常态，按单条判断会把
        用户显式写的 ``SignalStyle(..., overlap=False)`` **无条件覆盖成主图** ——
        于是像 QQE 这种"QQE 线在副图、信号也想跟着去副图"的写法永远不生效。
        """
        if not self.signallines or not isinstance(self.isplot, dict):
            return
        if any(bool(self.isplot.get(line)) for line in self.isplot):
            return          # 指标自己有画线 → 尊重用户的 overlap 设置

        # 纯标记型指标（一条线都不画）：副图会是个空面板，强制回主图
        for sig_line in self.signallines:
            if sig_line in self.signalstyle:
                self.signalstyle[sig_line].overlap = True

    def set_default_candles(self, value, height=None, category=Category.Candles, candlestyle=CandleStyle()) -> PlotInfo:  # noqa
        """## 设置默认K线图样式

        ⚠ ``height`` 已废弃 ✗：图表按 **pane 比例**布局，这个参数只为兼容
        老代码保留，**传了也不生效** ✓（以前会写进 ``self.height`` ✗）。
        """
        self.category = category
        self.candlestyle = candlestyle
        self.spanstyle = SpanList([SpanStyle(value)])
        return self

    def copy(self) -> PlotInfo:
        """## 复制"""
        values = {}
        for k, v in self.items():
            values.update({k: deepcopy(v)})
        return PlotInfo(**values)

    def set_spanstyle(self):
        """## 设置水平线样式"""
        span = self.spanstyle
        if isinstance(span, Iterable) and span and all([isinstance(s, SpanStyle)] for s in span):
            self.spanstyle = SpanList(list(span))
            return
        if isinstance(span, float):
            span = SpanList([SpanStyle(span),])
        elif isinstance(span, SpanStyle):
            span = SpanList([span,])
        else:
            span = SpanList([SpanStyle(np.nan),])
        self.spanstyle = span

    def set_bandstyle(self):
        """## 设置填充带样式"""
        band = self.bandstyle
        if isinstance(band, BandList):
            return
        if isinstance(band, BandStyle):
            self.bandstyle = BandList([band])
        elif isinstance(band, (list, tuple)):
            if band and all(isinstance(b, BandStyle) for b in band):
                self.bandstyle = BandList(band)
            else:
                self.bandstyle = BandList()
        else:
            self.bandstyle = BandList()

    def set_default_linestyle(self):
        """## 设置默认指标线风格"""
        for line in self.lines:
            if line not in self.linestyle:
                self.linestyle.update({line: LineStyle()})

    def set_lines_plot(self, isplot=None):
        """## 设置指标线是否显示"""
        if isplot is None:
            isplot = self.isplot
        if len(self.lines) > 1:
            if isinstance(isplot, dict):
                isplot = [bool(isplot.get(
                    line, True)) for line in self.lines]
            elif isinstance(isplot, Iterable):
                isplot = list(isplot)
                isplot = len(self.lines) > len(isplot) and isplot + \
                    [True] * \
                    (len(self.lines) - len(isplot)
                     ) or isplot[:len(self.lines)]
                isplot = [bool(value) for value in isplot]
            else:
                isplot = [bool(isplot),]*len(self.lines)
            self.isplot = Addict(zip(self.lines, isplot))
        else:
            self.isplot = bool(isplot)

    def set_lines_overlap(self, overlap=None):
        """## 设置指标线是否为主图叠加

        规则:
        - ``category == "overlap"`` 时, 未显式指定的线默认主图叠加;
        - ``overlap`` 为 dict 时按线取值, 缺失的线回退到默认值;
        - ``overlap`` 为 list/tuple 时按位置取值, 不足的线回退到默认值;
        - ``overlap`` 为标量时所有线统一取默认值。
        """
        if overlap is None:
            overlap = self.overlap
        # category == "overlap" 隐含主图叠加; 标量 overlap=False 也要走该默认
        default_overlap = self.category == "overlap" or overlap
        if len(self.lines) > 1:
            if isinstance(overlap, dict):
                overlap = [bool(overlap.get(
                    line, default_overlap)) for line in self.lines]
            elif isinstance(overlap, Iterable):
                overlap = list(overlap)
                overlap = len(self.lines) > len(overlap) and overlap + \
                    [default_overlap] * \
                    (len(self.lines) - len(overlap)
                     ) or overlap[:len(self.lines)]
                overlap = [bool(value) for value in overlap]
            else:
                overlap = [bool(default_overlap),]*len(self.lines)
            self.overlap = Addict(zip(self.lines, overlap))
        else:
            if isinstance(overlap, dict) and self.lines:
                self.overlap = bool(
                    overlap.get(self.lines[0], default_overlap))
            else:
                self.overlap = bool(default_overlap)

    def rename_related_keys_using_mapping(self, values: dict):
        """## 使用传入的映射关系，对多个相关字典中的键进行重命名操作"""
        for old, new in values.items():
            if isinstance(self.isplot, dict):
                self.isplot[new] = self.isplot[old]
                del self.isplot[old]
            if isinstance(self.overlap, dict):
                self.overlap[new] = self.overlap[old]
                del self.overlap[old]
            if old in self.linestyle:
                self.linestyle[new] = self.linestyle[old]
                del self.linestyle[old]

    @property
    def signal_style(self) -> Addict[str, SignalStyle]:
        return self.signalstyle

    @signal_style.setter
    def signal_style(self, value: SignalStyle):
        if isinstance(value, SignalStyle):
            if not self.signalstyle:
                self.set_default_signalstyle()
            key = value.key
            assert key in self.lines or key in FILED.OHLC, f"{key}需要设置在指标线{self.lines.values}或在K线图{FILED.OHLC.tolist()}上."
            if key in self.signallines:
                value.overlap = False
            else:
                value.overlap = True
            # 只设置指定key的信号样式，而不是覆盖所有信号样式
            if key in self.signalstyle:
                self.signalstyle[key] = value.copy()
            else:
                # 如果key不在signalstyle中，添加它
                self.signalstyle[key] = value.copy()

    @property
    def signal_key(self) -> dict[str, str]:
        return {k: v.key for k, v in self.signalstyle.items()}

    @signal_key.setter
    def signal_key(self, value):
        if value in self.lines or value in FILED.OHLC:
            for k in self.signalstyle.keys():  # noqa
                setattr(self.signalstyle[k], "key", value)  # noqa
                setattr(self.signalstyle[k], "overlap",  # noqa
                        value not in self.signallines)

    @property
    def signal_show(self) -> dict[str, bool]:
        return {k: v.show for k, v in self.signalstyle.items()}

    @signal_show.setter
    def signal_show(self, value):
        if self.signalstyle:
            [setattr(self.signalstyle[k], "show", bool(value))
             for k in self.signalstyle.keys()]  # noqa

    @property
    def signal_color(self) -> dict[str, str]:
        return {k: v.color for k, v in self.signalstyle.items()}

    @signal_color.setter
    def signal_color(self, value):
        if self.signalstyle and value in Colors:
            [setattr(self.signalstyle[k], "color", value)
                for k in self.signalstyle.keys()]  # noqa

    @property
    def signal_overlap(self) -> dict[str, bool]:
        return {k: v.overlap for k, v in self.signalstyle.items()}

    @signal_overlap.setter
    def signal_overlap(self, value):
        if self.signalstyle:
            [setattr(self.signalstyle[k], "overlap", bool(value))
             for k in self.signalstyle.keys() if self.isplot[k]]  # noqa

    @property
    def signal_size(self) -> dict[str, int]:
        return {k: v.size for k, v in self.signalstyle.items()}

    @signal_size.setter
    def signal_size(self, value):
        if self.signalstyle and isinstance(value, (int, float)):
            [setattr(self.signalstyle[k], "size", float(max(1., value)))
             for k in self.signalstyle.keys()]  # noqa

    @property
    def signal_label(self) -> dict[str, SignalLabel | bool]:
        return {k: v.label for k, v in self.signalstyle.items()}

    @signal_label.setter
    def signal_label(self, value):
        if self.signalstyle:
            if isinstance(value, bool) and value:
                for k, v in self.signalstyle.items():
                    v.set_default_label(k)
            elif isinstance(value, SignalLabel):
                [setattr(self.signalstyle[k], "label", value.copy().set_position(k, v.key))
                 for k, v in self.signalstyle.items()]

    def set_signal_attr(self, attr: str, name: str, value: Any):
        if attr == "key" and isinstance(value, str) and (value in self.lines or value in FILED.OHLC):
            setattr(self.signalstyle[name], attr, value)
            setattr(self.signalstyle[name], "overlap",  # noqa
                    value in FILED.OHLC)
        elif attr == "show":
            setattr(self.signalstyle[name], attr, bool(value))
        elif attr == "color" and value in Colors:
            setattr(self.signalstyle[name], attr, value)
        elif attr == "overlap":
            setattr(self.signalstyle[name], attr, bool(value))
        elif attr == "size" and isinstance(value, (int, float)):
            setattr(self.signalstyle[name], attr, float(max(1., value)))
        elif attr == "label":
            if isinstance(value, str) and value:
                if not isinstance(self.signalstyle[name].label, SignalLabel):
                    self.signalstyle[name].set_default_label(name)
                self.signalstyle[name].label.text = value
            elif isinstance(value, SignalLabel) and value:
                self.signalstyle[name].label = value.set_position(
                    name, self.signalstyle[name].key)
            elif isinstance(value, bool):
                if value:
                    if not isinstance(self.signalstyle[name].label, SignalLabel):
                        self.signalstyle[name].set_default_label(name)
                else:
                    self.signalstyle[name].label = False

    @property
    def line_style(self) -> Addict[str, LineStyle]:
        return self.linestyle

    @line_style.setter
    def line_style(self, value: LineStyle):
        if isinstance(value, LineStyle):
            for k in self.linestyle.keys():  # noqa
                self.linestyle[k] = value.copy()
            # [setattr(self.linestyle, k, value.copy())
            #  for k in self.linestyle.keys()]

    @property
    def line_dash(self) -> dict[str, str]:
        return {k: v.line_dash for k, v in self.linestyle.items()}

    @line_dash.setter
    def line_dash(self, value):
        if value in LineDash:
            [setattr(self.linestyle[k].line_dash, value)
             for k in self.linestyle.keys()]  # noqa

    @property
    def line_width(self) -> dict[str, float]:
        return {k: v.line_width for k, v in self.linestyle.items()}

    @line_width.setter
    def line_width(self, value):
        if isinstance(value, (int, float)) and value > .0:
            [setattr(self.linestyle[k].line_width, float(value))
             for k in self.linestyle.keys()]  # noqa

    @property
    def line_color(self) -> dict[str, str | Colors]:
        return {k: v.line_color for k, v in self.linestyle.items()}

    @line_color.setter
    def line_color(self, value):
        if value in Colors or (value and isinstance(value, str)):
            [setattr(self.linestyle[k].line_color, value)
             for k in self.linestyle.keys()]  # noqa

    @property
    def price_line(self) -> dict[str, str | Colors]:
        return {k: v.price_line for k, v in self.linestyle.items()}

    @price_line.setter
    def price_line(self, value):
        [setattr(self.linestyle[k].price_line, bool(value))
            for k in self.linestyle.keys()]  # noqa

    @property
    def price_label(self) -> dict[str, str | Colors]:
        return {k: v.price_label for k, v in self.linestyle.items()}

    @price_label.setter
    def price_label(self, value):
        [setattr(self.linestyle[k].price_label, bool(value))
            for k in self.linestyle.keys()]  # noqa

    @property
    def span_style(self) -> Spanlist[SpanStyle]:
        return self.spanstyle

    @span_style.setter
    def span_style(self, value):
        self.spanstyle += value

    @property
    def span_location(self) -> list[float]:
        return [span.location for span in self.spanstyle]

    @property
    def span_color(self) -> list[str]:
        return [span.line_color for span in self.spanstyle]

    @span_color.setter
    def span_color(self, value):
        if value in Colors or (value and isinstance(value, str)):
            [setattr(span, "line_color", value) for span in self.spanstyle]

    @property
    def span_dash(self) -> list[str]:
        return [span.line_dash for span in self.spanstyle]

    @span_dash.setter
    def span_dash(self, value):
        if value in LineDash:
            [setattr(span, "line_dash", value) for span in self.spanstyle]

    @property
    def span_width(self) -> list[str]:
        return [span.line_width for span in self.spanstyle]

    @span_width.setter
    def span_width(self, value):
        if isinstance(value, (float, int)) and value > 0.:
            [setattr(span, "line_width", float(value))
             for span in self.spanstyle]


@dataclass
class Multiply:
    """## 指标信息
    - 引用于多线程计算

    Args:
        func: Callable     :指标函数
        params: dict       :指标参数
        data: Any | KLine :指标数据

    Examples:
    >>> self.ebsw, self.ma1, self.ma2, self.buy_signal, self.sell_signal, self.ema40 = self.multi_apply(
            Multiply(Ebsw, data=self.data),
            [self.data.sma, dict(length=20),],
            [self.data.sma, dict(length=30),],
            [self.test1.t1.cross_up, dict(b=self.test1.t2)],
            [self.test1.t1.cross_down, dict(b=self.test1.t2),],
            Multiply(PandasTa.ema, dict(length=40), data=self.data))
            Multiply(PandasTa.ema, dict(length=20), self.data)
    """
    func: Callable
    params: dict = field(default_factory=dict)
    data = None

    @property
    def values(self) -> tuple[Callable, dict, KLine]:
        """## 返回计算指标信息"""
        return self.func, self.params, self.data


class _tq:
    @property
    def values(self) -> dict:
        return {k: v for k, v in vars(self).items()}


@dataclass
class tq_account(_tq):
    broker_id: str
    account_id: str
    password: str


@dataclass
class tq_auth(_tq):
    user_name: str
    password: str


# 缓存字典，用于存储get_cycle函数的结果
_get_cycle_cache = {}


def ffillnan(arr: np.ndarray) -> np.ndarray:
    """## 过滤NAN值"""
    if len(arr.shape) > 1:
        arr = pd.DataFrame(arr)
    else:
        arr = pd.Series(arr)
    arr.ffill(inplace=True)
    return arr.values


def abc(df: pd.DataFrame, lim: float = 5., **kwargs) -> pd.DataFrame:
    """## 将K线范围压缩至lim个price_tick以内"""
    col = list(df.columns)
    if "price_tick" in kwargs:
        price_tick = kwargs.pop("price_tick")
    else:
        price_tick = df.price_tick.iloc[0] if 'price_tick' in col else 0.01
    col1 = FILED.OHLC.tolist()
    col2 = list(set(col)-set(col1))
    assert set(col).issuperset(col1)
    frame = pd.DataFrame(columns=col1)
    df1, df2 = df[col1], df[col2]
    for rows in df1.itertuples():
        index, open, high, low, close = rows
        tick = abs(open-close)/price_tick
        if index:
            diff = open-preclose
            open -= diff
            high -= diff
            low -= diff
            close -= diff

            if tick > lim:
                if close >= open:
                    up = high-close
                    close = open+lim*price_tick
                    high = close+up
                else:
                    down = close-low
                    close = open-lim*price_tick
                    low = close-down
        else:
            if tick > lim:
                if close >= open:
                    up = high-close
                    close = open+lim*price_tick
                    high = close+up
                else:
                    down = close-low
                    close = open-lim*price_tick
                    low = close-down
        # preclose = close
        frame.loc[index, :] = [open, high, low, close]
    frame = frame.astype(np.float64)
    return pd.concat([frame, df2], axis=1)[col]


def get_category(category: Any) -> str | None:
    """## 类别转换"""
    if isinstance(category, bool) and category:
        return 'overlap'
    elif isinstance(category, str):
        return category


def retry_with_different_params(params_list, times=3):
    """
    ## 装饰器:使用retrying库,在每次重试时更换参数组合。

    ### 参数:
        params_list (list): 参数列表

    ### 返回:
        装饰后的函数，调用时会按顺序尝试参数列表中的参数
    """
    def decorator(func):
        # 将参数列表转换为迭代器
        params_iter = iter(params_list)

        @retry(
            stop_max_attempt_number=min(
                len(params_list), times),  # 最大尝试次数=参数个数
            retry_on_exception=lambda _: True,        # 对所有异常重试
            wrap_exception=True                       # 保留原始异常信息
        )
        def wrapped_function():
            try:
                current_params = next(params_iter)     # 获取下一个参数
            except StopIteration:
                raise ValueError("所有参数尝试均失败")

            try:
                # 根据参数类型调用函数
                return func(current_params)
            except Exception as e:
                print(f"参数 {current_params} 失败: {e}")
                raise  # 抛出异常以触发重试

        return wrapped_function
    return decorator


def check_type(datas):
    """## 检查数据是否为np.ndarray, pd.Series, pd.DataFrame类型"""
    if isinstance(datas, (list, tuple)):
        return all([isinstance(data, (np.ndarray, pd.Series, pd.DataFrame)) for data in datas])  # noqa
    return isinstance(datas, (np.ndarray, pd.Series, pd.DataFrame))


def get_stats(func):
    """## quantstats统计"""
    @wraps(func)
    def wrapper(*args, **kwargs):
        func_name = func.__name__
        return getattr(qs_stats, func_name)(*args, **kwargs)
    return wrapper


def qs_plots(func):
    """## quantstats图表"""
    @wraps(func)
    def wrapper(*args, **kwargs):
        func_name = func.__name__
        return getattr(qs_plot, func_name)(*args, **kwargs)
    return wrapper


# def storeData(data, filename='examplePickle'):
#     """## 读取pickle数据"""
#     with open(filename, 'wb') as f:
#         pickle.dump(data, f)


# def loadData(filename='examplePickle'):
#     """## 保存为pickle数据"""
#     try:
#         with open(filename, 'rb') as f:
#             db = pickle.load(f)
#         return db
#     except:
#         return None


def storeData(data, filename='exampleJoblib'):
    try:
        # joblib.dump 直接写入文件，无需手动打开文件句柄（更简洁）
        joblib.dump(data, filename, compress=3)
    except Exception as e:  # 建议捕获具体异常，而非空except# noqa
        # 可添加异常提示，方便调试
        # print(f"保存数据失败：{str(e)}")
        return None  # noqa


def loadData(filename='exampleJoblib'):
    try:
        # joblib.load 直接读取文件
        db = joblib.load(filename)
        return db
    except Exception as e:  # noqa
        # print(f"加载数据失败：{str(e)}")
        return None


def trytokline(data: pd.DataFrame) -> pd.DataFrame:
    """## 将原始dataframe数据转为一定格式的内部数据
    - 时间包含date,其它的包括open,high,low,close,volume"""
    from pandas.api.types import is_datetime64_any_dtype, is_string_dtype, is_float_dtype  # noqa
    data.columns = [col.lower() for col in data.columns]
    cols = data.columns
    datetime_list = [col for col in cols if is_datetime64_any_dtype(data[col])]
    if datetime_list:  # 按时间类型直接寻找时间序列
        datetime = data[datetime_list[0]]
    else:  # 在关键字符date中查找
        datetime_list = [col for col in cols if 'date' in col]
        if_fall = False
        if datetime_list:
            try:  # 将包含date字符的列进行时间转换
                datetime = data[datetime_list[0]]
                datetime = datetime.apply(time_to_datetime)
            except:  # noqa
                if_fall = True
        if if_fall:  # 在列数据为字符串中查找
            datetime_list = [col for col in cols if is_string_dtype(data[col])]
            assert datetime_list, '找不到时间序列'
            datetime, if_break = None, False
            for date in datetime_list:
                try:  # 深度将字符串转为时间类型
                    datetime_ = data[date]
                    datetime = datetime_.apply(time_to_datetime)
                    if_break = True
                except:  # noqa
                    ...
                if if_break:
                    break
            assert datetime is not None, '找不到时间序列'
    datas = [datetime,]
    try:
        datas.extend([data[[col for col in cols if (  # noqa
            'vol' if 'vol' in filed else filed) in col][0]] for filed in FILED.OHLCV])
    except:  # 以open,high,low,close,volume首个字母来确定数据列# noqa
        datas_ = [data[[col for col in cols if col.startswith(filed)][0]] for filed in [  # noqa
            'o', 'h', 'l', 'c', 'v']]
        assert all([is_float_dtype(data_) for data_ in datas_]  # noqa
                   ), 'open,high,low,close,volume列中有非浮点类型数据'
        datas.extend(datas_)
        assert len(datas) < 6, '找不到时间序列'
    return pd.DataFrame(dict(zip(FILED.ALL, datas)))


class Actions(int, Enum):
    """## 动作

    >>> HOLD :持仓
        BUY :买入
        SELL :卖出
        Long_exit :多头平仓
        Short_exit :空头平仓
        Long_reversing :多头反手(卖出)
        Short_reversing :空头反手(买入)
    """
    HOLD = 0
    BUY = 1
    SELL = 2
    Long_exit = 3
    Short_exit = 4
    Long_reversing = 5
    Short_reversing = 6


class TrainPosition(int, Enum):
    """## 强化学习动作"""
    SHORT = -1
    FLAT = 0
    LONG = 1


def default_symbol_info(data: pd.DataFrame) -> dict:
    try:
        # 过滤掉小于等于0的值，获取大于0的最小值
        positive_cycles = data.datetime.diff().apply(lambda x: x.seconds).values
        positive_cycles = positive_cycles[positive_cycles > 0]
        cycle = positive_cycles.min() if len(positive_cycles) > 0 else 60
    except:  # noqa
        cycle = 60
    return SymbolInfo("symbol", cycle, 0.01, 1.).vars


#: `set_property` **永不覆盖**的框架属性（线名撞上它们时必须让路 ✓）
_PROPERTY_RESERVED = frozenset({
    'line', 'lines', 'close', 'open', 'high', 'low', 'volume', 'datetime',
    'values', 'index', 'name', 'data', 'id', 'at', 'iloc', 'loc', 'shape',
    'columns', 'dtypes', 'empty', 'size', 'ndim', 'T', 'plot', 'isin',
})


def set_property(cls, attr: str):
    """## IndFrame快速创建Line的property接口
    - 在类上创建 property，但避免覆盖已有的 callable 方法（如 PandasTa/TaLib 指标）。"""
    # 框架自带的属性绝不能被子线名顶掉（用户 2026-11-26）：
    #   某个指标（ta-lib 的 *line* 之类）的线名恰好叫 `line` → 以前会把
    #   `KLine.line` 换成 `getattr(self, '_line')`（= None）→
    #   之后**所有** KLine 的 `.line` 都是 None →
    #   `Strategy.__setattr__` 里 `[*value.line, value]` 直接
    #   `TypeError: Value after * must be an iterable, not NoneType` ✗
    if attr in _PROPERTY_RESERVED:
        return
    for klass in cls.__mro__:
        if attr in klass.__dict__:
            existing = klass.__dict__[attr]
            # 已有 property（框架属性 / 上次建的线属性）→ 不再覆盖 ✓
            if isinstance(existing, property):
                return
            # 若类或其父类中已存在同名的 callable（且不是 property），
            # 则跳过创建 property，防止污染/覆盖原有方法调用能力。
            if callable(existing):
                return

    def _getter(self): return getattr(self, f'_{attr}')
    def _setter(self, value): self[attr] = value
    setattr(cls, f"{attr}", property(_getter, _setter))


class TradeTimeFilter:
    """## 交易时间段过滤器

    用于设置策略在指定时间段内可以/不可以交易。
    结合合约的交易时段，支持排除特定时间段、开盘后N分钟禁止交易、
    收盘前N分钟禁止交易等功能。

    ### 使用示例：
    >>> # 1. 通过策略的 tq_objs 创建过滤器
    >>> trade_filter = TradeTimeFilter(self.tq_obj)
    >>>
    >>> # 2. 通用排除：9:00-9:30 不可交易
    >>> trade_filter.exclude_time("09:00:00", "09:30:00")
    >>>
    >>> # 3. 快捷设置：开盘后15分钟不可交易
    >>> trade_filter.exclude_open_minutes(15)
    >>>
    >>> # 4. 快捷设置：收盘前15分钟不可交易
    >>> trade_filter.exclude_close_minutes(15)
    >>>
    >>> # 5. 在 next() 中检查
    >>> def next(self):
    >>>     if not self.trade_filter.can_trade():
    >>>         return
    >>>     # ... 交易逻辑

    ### 会话识别规则：
    - 相邻时段间隔 > 30 分钟视为不同会话
    - 早盘 (9:00-11:30)：含 10:15-10:30 中场休息，视为同一会话
    - 午盘 (13:30-15:00)
    - 夜盘 (21:00-xxx)：根据合约不同，收盘时间各异
    """

    def __init__(self, tq_obj: TqObjs | None = None, day_segments=None, night_segments=None):
        if tq_obj is None:
            # 直接给时段时也要解析（'09:00:00' → 秒）。以前这里原样保存，
            # `_group_sessions` 里做减法就 `str - str` 崩了 ✗
            self._day_segments = self._parse_segments(day_segments or [])
            self._night_segments = self._parse_segments(night_segments or [])
        else:
            trading_time = tq_obj.tradingtime
            # 解析日盘和夜盘时段（秒为单位，夜盘保留 25:00 等跨日格式）
            self._day_segments = self._parse_segments(trading_time.day or [])
            self._night_segments = self._parse_segments(
                trading_time.night or [])
        self._all_segments: list[tuple[int, int]] = sorted(
            self._night_segments + self._day_segments, key=lambda s: s[0])
        # 排除的时段
        self._exclusions: list[tuple[int, int]] = []
        # 识别会话（开盘/收盘时间）
        self._sessions = self._group_sessions(self._all_segments)

    # ── 内部方法 ──

    @staticmethod
    def _parse_segments(segments: list) -> list[tuple[int, int]]:
        """``[('09:00:00', '11:30:00'), ...]`` 或 ``[(32400, 41400), ...]`` → 秒。"""
        def _sec(value) -> int:
            if isinstance(value, str):
                return TradeTimeFilter._time_to_seconds(value)
            return int(value)

        return [(_sec(seg[0]), _sec(seg[1])) for seg in segments]

    @staticmethod
    def _time_to_seconds(time_str: str) -> int:
        """时间字符串 → 秒（兼容 '25:00:00' 等跨日格式）"""
        parts = time_str.split(':')
        h, m, s = int(parts[0]), int(parts[1]), int(parts[2])
        return h * 3600 + m * 60 + s

    @staticmethod
    def _seconds_to_str(seconds: int) -> str:
        """秒数 → 24小时制时间字符串"""
        h = seconds // 3600
        m = (seconds % 3600) // 60
        s = seconds % 60
        return f'{h:02d}:{m:02d}:{s:02d}'

    @staticmethod
    def _to_seconds_from_time(current_time) -> int:
        """将各种时间格式转为当日秒数（0-86400）"""
        if current_time is None:
            from datetime import datetime
            now = datetime.now()  # noqa
            return now.hour * 3600 + now.minute * 60 + now.second
        if isinstance(current_time, str):
            return TradeTimeFilter._time_to_seconds(current_time)
        if hasattr(current_time, 'hour'):
            return current_time.hour * 3600 + current_time.minute * 60 + current_time.second
        if isinstance(current_time, (int, float)):
            return int(current_time)
        return 0

    @staticmethod
    def _group_sessions(segments: list) -> list[list[tuple[int, int]]]:
        """将时段分组为会话（用于识别开盘/收盘时间）

        相邻时段间隔 > 30 分钟视为不同会话。
        例如 [21:00-23:00, 9:00-10:15, 10:30-11:30, 13:30-15:00]
        分组 → [夜盘], [早盘(含中场休息)], [午盘]
        """
        if not segments:
            return []
        sessions = [[segments[0]]]
        for i in range(1, len(segments)):
            gap = segments[i][0] - segments[i - 1][1]
            if gap > 1800:  # 间隔 > 30 分钟 → 新会话
                sessions.append([segments[i]])
            else:
                sessions[-1].append(segments[i])
        return sessions

    def _get_session_name(self, session: list) -> str:
        """根据开盘时段自动识别会话名称"""
        start_hour = session[0][0] // 3600
        if 21 <= start_hour or start_hour <= 3:
            return '夜盘'
        elif 9 <= start_hour < 12:
            return '早盘'
        elif 13 <= start_hour < 18:
            return '午盘'
        return '未知'

    # ── 通用排除（底层机制） ──

    def exclude_time(self, start: str, end: str) -> 'TradeTimeFilter':  # noqa
        """排除指定时间段（不可交易）

        Args:
            start: 开始时间，如 "09:00:00"
            end: 结束时间，如 "09:30:00"

        Returns:
            self，支持链式调用

        >>> trade_filter.exclude_time("08:55:00", "09:00:00")
        """
        self._exclusions.append((
            self._time_to_seconds(start),
            self._time_to_seconds(end),
        ))
        return self

    # ── 快捷排除（基于会话开盘/收盘） ──

    def exclude_open_minutes(self, minutes: int) -> 'TradeTimeFilter':  # noqa
        """开盘后 N 分钟内不可交易

        自动识别各会话开盘时间（早盘 9:00、午盘 13:30、夜盘 21:00），
        对每个开盘时间后 N 分钟设为不可交易。

        **注意**：10:30 不是开盘时间（早盘中场休息后的恢复），不会被排除。

        Args:
            minutes: 开盘后不可交易的分钟数

        >>> trade_filter.exclude_open_minutes(15)
        """
        for session in self._sessions:
            open_time = session[0][0]  # 会话第一个时段开始 = 开盘
            self._exclusions.append((open_time, open_time + minutes * 60))
        return self

    def exclude_close_minutes(self, minutes: int) -> 'TradeTimeFilter':  # noqa
        """收盘前 N 分钟内不可交易

        自动识别各会话收盘时间（早盘 11:30、午盘 15:00、夜盘收盘按合约），
        对每个收盘时间前 N 分钟设为不可交易。

        Args:
            minutes: 收盘前不可交易的分钟数

        >>> trade_filter.exclude_close_minutes(15)
        """
        for session in self._sessions:
            close_time = session[-1][1]  # 会话最后一个时段结束 = 收盘
            self._exclusions.append((close_time - minutes * 60, close_time))
        return self

    # ── 结果查询 ──

    def get_tradable_segments(self) -> list[tuple[int, int]]:
        """获取当前可交易时段（已扣除所有排除段）

        Returns:
            [(start_seconds, end_seconds), ...]
        """
        result = list(self._all_segments)
        for exc_start, exc_end in self._exclusions:
            new_result: list[tuple[int, int]] = []
            for seg_start, seg_end in result:
                if exc_end <= seg_start or exc_start >= seg_end:
                    new_result.append((seg_start, seg_end))
                else:
                    if seg_start < exc_start:
                        new_result.append((seg_start, exc_start))
                    if seg_end > exc_end:
                        new_result.append((exc_end, seg_end))
            result = new_result
        return sorted(result, key=lambda s: s[0])

    def get_sessions_info(self) -> list[dict]:
        """获取各会话信息（名称、开盘、收盘、时段）

        Returns:
            [{'name': '夜盘', 'open': '21:00:00', 'close': '23:00:00',
              'segments': [('21:00:00','23:00:00')]}, ...]
        """
        return [
            dict(  # noqa
                name=self._get_session_name(s),
                open=self._seconds_to_str(s[0][0]),
                close=self._seconds_to_str(s[-1][1]),
                segments=[
                    (self._seconds_to_str(seg[0]),
                     self._seconds_to_str(seg[1]))
                    for seg in s
                ],
            )
            for s in self._sessions
        ]

    def can_trade(self, current_time=None) -> bool:
        """检查指定时间是否可交易

        Args:
            current_time: 要检查的时间，支持：
                - None（默认）：使用系统当前时间
                - str："HH:MM:SS" 格式
                - datetime.time：时间对象
                - datetime.datetime：日期时间对象
                - int：当日秒数（0-86400）

        Returns:
            bool: 是否可交易

        >>> if not self.trade_filter.can_trade():
        >>>     return
        >>> trade_filter.can_trade("09:30:00")
        >>> trade_filter.can_trade(self.data.datetime[-1])
        """
        from datetime import datetime as _datetime
        seconds = self._to_seconds_from_time(current_time)
        if isinstance(current_time, _datetime):
            seconds = current_time.hour * 3600 + \
                current_time.minute * 60 + current_time.second

        segments = self.get_tradable_segments()
        for seg_start, seg_end in segments:
            if seg_start <= seconds < seg_end:
                return True
            # 跨日检查（夜盘跨越 24:00，如 21:00-25:00）
            # 当前时间在 0:00-2:00 范围，秒数 + 86400 后匹配
            if seg_end > 86400 and seg_start <= seconds + 86400 < seg_end:
                return True
        return False

    @property
    def tradable_str(self) -> str:
        """可交易时段的字符串表示"""
        segments = self.get_tradable_segments()
        seg_strs = [
            f'{self._seconds_to_str(s)}-{self._seconds_to_str(e)}'
            for s, e in segments
        ]
        return ', '.join(seg_strs)

    def __repr__(self):
        return f'TradeTimeFilter({self.tradable_str})'


class PandasObject(metaclass=Meta):
    """## pandas对象"""
    DataFrame = pd.DataFrame
    Series = pd.Series


def np_random(seed: int | None = None) -> tuple[np.random.Generator]:
    """## 根据种子生成随机数生成器并返回生成器和种子

    Args:
        seed: 用于创建生成器的种子

    Returns:
        生成器和结果种子

    Raises:
        Error: 种子必须是非负整数或省略
    """
    if seed is not None and not (isinstance(seed, int) and 0 <= seed):
        raise Exception(  # noqa
            f"Seed must be a non-negative integer or omitted, not {seed}")

    seed_seq = np.random.SeedSequence(seed)
    np_seed = seed_seq.entropy
    rng = np.random.Generator(np.random.PCG64(seed_seq))
    return rng, np_seed


class GAOpConfig:
    def __new__(cls,
                worker_num: int = None,  # noqa
                MU: int = 80,
                population_size: int = 100,
                ngen_size: int = 20,
                cx_prb: float = 0.9,
                show_bar: bool = True,
                ) -> dict:
        return dict(  # noqa
            worker_num=worker_num,
            MU=MU,
            population_size=population_size,
            ngen_size=ngen_size,
            cx_prb=cx_prb,
            show_bar=show_bar
        )


class OptunaConfig:
    def __new__(cls,
                n_trials: int | None = 100,
                timeout: float | None = None,
                n_jobs: int | str = 1,
                catch=(),
                callbacks=None,
                gc_after_trial: bool = False,
                show_progress_bar: bool = True,

                storage=None,
                sampler: Literal['BaseSampler', 'GridSampler', 'RandomSampler', 'TPESampler', 'CmaEsSampler',
                                 'PartialFixedSampler', 'NSGAIISampler', 'NSGAIIISampler', 'MOTPESampler',
                                 'QMCSampler', 'BruteForceSampler', 'IntersectionSearchSpace',
                                 'intersection_search_space'] = 'NSGAIISampler',
                pruner: Literal['BasePruner', 'MedianPruner', 'NopPruner', 'PatientPruner',
                                'PercentilePruner', 'SuccessiveHalvingPruner', 'HyperbandPruner',
                                'ThresholdPruner'] = 'HyperbandPruner',
                study_name='test_optuna',
                direction=None,
                load_if_exists=False,
                directions=None,
                logging: bool = False,
                optunaplot: Literal['plot_rank', 'plot_pareto_front',
                                    'plot_param_importances'] = 'plot_pareto_front',
                ) -> tuple[dict]:
        return dict(  # noqa
            n_trials=n_trials,
            timeout=timeout,
            n_jobs=n_jobs,
            catch=catch,
            callbacks=callbacks,
            gc_after_trial=gc_after_trial,
            show_progress_bar=show_progress_bar,), dict(  # noqa
            storage=storage,
            sampler=sampler,
            pruner=pruner,
            study_name=study_name,
            direction=direction,
            load_if_exists=load_if_exists,
            directions=directions,
            logging=logging,
            optunaplot=optunaplot,
        )


class OpConfig:
    def __new__(cls,
                target: OPTTargetType | list[OPTTargetType] = 'profit_ratio',
                weights: float | tuple[float] = 1.,
                opconfig: GAOpConfig | OptunaConfig | dict | list[dict] = {},  # noqa
                op_method: OPTMethodType = 'optuna',
                params: dict = {}) -> dict:  # noqa
        return dict(  # noqa
            target=target,
            weights=weights,
            opconfig=opconfig,
            op_method=op_method,
            params=params,
        )


# def execute_once(func):
#     """## 确保函数只执行一次
#     - 用于在指标类中确保每个指标只执行一次
#     - 用于在交易类中确保每个交易只执行一次
#     """
#     def wrapper(self, *args, **kwargs):
#         if not hasattr(self, '_executed'):
#             self._executed = False
#
#         result = func(self, *args, **kwargs)
#         setattr(self, '_executed', True)
#         return result
#     return wrapper


def _create_operator_func(op: str, reverse: bool = False, isbool: bool = False) -> Callable:
    def func(self: IndicatorsBase, other):
        return self._apply_operator(other, op, reverse, isbool)
    return func


def _create_unary_func(expr: str) -> Callable:
    def func(self: IndicatorsBase):
        return self._apply_operate_string(expr)
    return func


class BtNDFrame:
    # ------------------------------
    # 运算符重载（支持指标间直接运算）
    # ------------------------------
    # 比较运算符（<, <=, ==, !=, >, >=）

    def __lt__(self, other) -> IndFrame | IndSeries:
        return _create_operator_func('<')(self, other)

    def __le__(self, other) -> IndFrame | IndSeries:
        return _create_operator_func('<=')(self, other)

    def __eq__(self, other) -> IndFrame | IndSeries:
        try:
            return _create_operator_func('==')(self, other)
        except:  # noqa
            return object().__eq__(other)

    def __ne__(self, other) -> IndFrame | IndSeries:
        return _create_operator_func('!=')(self, other)

    def __gt__(self, other) -> IndFrame | IndSeries:
        return _create_operator_func('>')(self, other)

    def __ge__(self, other) -> IndFrame | IndSeries:
        return _create_operator_func('>=')(self, other)

    # 反向比较运算符（如a < b 等效于 b > a）
    def __rlt__(self, other) -> IndFrame | IndSeries:
        return _create_operator_func('<', True)(self, other)

    def __rle__(self, other) -> IndFrame | IndSeries:
        return _create_operator_func('<=', True)(self, other)

    def __req__(self, other) -> IndFrame | IndSeries:
        return _create_operator_func('==', True)(self, other)

    def __rne__(self, other) -> IndFrame | IndSeries:
        return _create_operator_func('!=', True)(self, other)

    def __rgt__(self, other) -> IndFrame | IndSeries:
        return _create_operator_func('>', True)(self, other)

    def __rge__(self, other) -> IndFrame | IndSeries:
        return _create_operator_func('>=', True)(self, other)

    # 一元运算符（将布尔值转换为float，支持数值运算）
    def __pos__(self) -> IndFrame | IndSeries:
        return _create_unary_func('value=+(self.pandas_object.astype(np.float64))')(self)

    def __neg__(self) -> IndFrame | IndSeries:
        return _create_unary_func('value=-(self.pandas_object.astype(np.float64))')(self)

    def __abs__(self) -> IndFrame | IndSeries:
        return _create_unary_func('value=self.pandas_object.astype(np.float64).abs()')(self)

    def __invert__(self) -> IndFrame | IndSeries:
        return _create_unary_func('value=~self.pandas_object.astype(np.bool_)')(self)

    # 二元算术运算符（+, -, *, /, //, %, **）
    def __add__(self, other) -> IndFrame | IndSeries:
        return _create_operator_func('+')(self, other)

    def __sub__(self, other) -> IndFrame | IndSeries:
        return _create_operator_func('-')(self, other)

    def __mul__(self, other) -> IndFrame | IndSeries:
        return _create_operator_func('*')(self, other)

    def __truediv__(self, other) -> IndFrame | IndSeries:
        return _create_operator_func('/')(self, other)

    def __floordiv__(self, other) -> IndFrame | IndSeries:
        return _create_operator_func('//')(self, other)

    def __mod__(self, other) -> IndFrame | IndSeries:
        return _create_operator_func('%')(self, other)

    def __pow__(self, other) -> IndFrame | IndSeries:
        return _create_operator_func('**')(self, other)

    # 二元逻辑运算符（&, |，仅布尔值）
    def __and__(self, other) -> IndFrame | IndSeries:
        return _create_operator_func('&')(self, other)

    def __or__(self, other) -> IndFrame | IndSeries:
        return _create_operator_func('|')(self, other)

    # 反向二元运算符（如a + b 等效于 b + a）
    def __radd__(self, other) -> IndFrame | IndSeries:
        return _create_operator_func('+', True)(self, other)

    def __rsub__(self, other) -> IndFrame | IndSeries:
        return _create_operator_func('-', True)(self, other)

    def __rmul__(self, other) -> IndFrame | IndSeries:
        return _create_operator_func('*', True)(self, other)

    def __rtruediv__(self, other) -> IndFrame | IndSeries:
        return _create_operator_func('/', True)(self, other)

    def __rfloordiv__(self, other) -> IndFrame | IndSeries:
        return _create_operator_func('//', True)(self, other)

    def __rmod__(self, other) -> IndFrame | IndSeries:
        return _create_operator_func('%', True)(self, other)

    def __rpow__(self, other) -> IndFrame | IndSeries:
        return _create_operator_func('**', True)(self, other)

    # 反向二元逻辑运算符（&, |，仅布尔值）
    def __rand__(self, other) -> IndFrame | IndSeries:
        return _create_operator_func('&', True, True)(self, other)

    def __ror__(self, other) -> IndFrame | IndSeries:
        return _create_operator_func('|', True, True)(self, other)

    # 原地运算符（如a += b，直接修改a的值）
    def __iadd__(self, other) -> IndFrame | IndSeries:
        return _create_operator_func('+')(self, other)

    def __isub__(self, other) -> IndFrame | IndSeries:
        return _create_operator_func('-')(self, other)

    def __imul__(self, other) -> IndFrame | IndSeries:
        return _create_operator_func('*')(self, other)

    def __itruediv__(self, other) -> IndFrame | IndSeries:
        return _create_operator_func('/')(self, other)

    def __ifloordiv__(self, other) -> IndFrame | IndSeries:
        return _create_operator_func('//')(self, other)

    def __imod__(self, other) -> IndFrame | IndSeries:
        return _create_operator_func('%')(self, other)

    def __ipow__(self, other) -> IndFrame | IndSeries:
        return _create_operator_func('**')(self, other)

    def __iand__(self, other) -> IndFrame | IndSeries:
        return _create_operator_func('&', isbool=True)(self, other)

    def __ior__(self, other) -> IndFrame | IndSeries:
        return _create_operator_func('|', isbool=True)(self, other)

    def __iter__(self: IndFrame | IndSeries | KLine | Line) -> Iterator[Line] | Iterator[float | bool]:
        if self.ndim == 1:
            return iter(self.values.tolist())
        return iter([getattr(self, col) for col in self._plotinfo.line_filed])

    def __repr__(self: IndFrame | IndSeries | KLine | Line | NDFrame) -> str:
        """## 返回DataFrame或Series的字符串表示

        返回特定DataFrame的字符串表示。
        返回特定Series的字符串表示。
        """
        if self.isMDim:
            if self._info_repr():
                buf = StringIO()
                self.info(buf=buf)
                return buf.getvalue()

            repr_params = fmt.get_dataframe_repr_params()
        else:
            repr_params = fmt.get_series_repr_params()
        return self.pandas_object.to_string(**repr_params)

    # ----------------------------------------------------------------------
    # Arithmetic Methods
    def eq(self, other, axis: Axis = "columns", level=None, fill_value=None, **kwargs) -> IndFrame | IndSeries:
        """## 等于比较（显式方法，对应 == 运算符）

        Args:
            other: 比较的对象（如数值、Series、DataFrame）
            axis: 对齐轴（默认"columns"，按列对齐；"index"按行对齐）
            level: 多层索引时的对齐层级（默认None）
            fill_value: 缺失值填充值（默认None，缺失值参与运算仍为缺失值）
            **kwargs: 框架扩展参数

        Returns:
            IndFrame | IndSeries: 元素为布尔值（True表示相等，False表示不相等）
        """
        ...  # noqa

    def ne(self, other, axis: Axis = "columns", level=None, fill_value=None, **kwargs) -> IndFrame | IndSeries:
        """## 不等于比较（显式方法，对应 != 运算符）

        Args:
            other: 比较的对象（如数值、Series、DataFrame）
            axis: 对齐轴（默认"columns"，按列对齐；"index"按行对齐）
            level: 多层索引时的对齐层级（默认None）
            fill_value: 缺失值填充值（默认None，缺失值参与运算仍为缺失值）
            **kwargs: 框架扩展参数

        Returns:
            IndFrame | IndSeries: 元素为布尔值（True表示不相等，False表示相等）
        """
        ...  # noqa

    def le(self, other, axis: Axis = "columns", level=None, fill_value=None, **kwargs) -> IndFrame | IndSeries:
        """## 小于等于比较（显式方法，对应 <= 运算符）

        Args:
            other: 比较的对象（如数值、Series、DataFrame）
            axis: 对齐轴（默认"columns"，按列对齐；"index"按行对齐）
            level: 多层索引时的对齐层级（默认None）
            fill_value: 缺失值填充值（默认None，缺失值参与运算仍为缺失值）
            **kwargs: 框架扩展参数

        Returns:
            IndFrame | IndSeries: 元素为布尔值（True表示小于等于，False表示大于）
        """
        ...  # noqa

    def lt(self, other, axis: Axis = "columns", level=None, fill_value=None, **kwargs) -> IndFrame | IndSeries:
        """## 小于比较（显式方法，对应 < 运算符）

        Args:
            other: 比较的对象（如数值、Series、DataFrame）
            axis: 对齐轴（默认"columns"，按列对齐；"index"按行对齐）
            level: 多层索引时的对齐层级（默认None）
            fill_value: 缺失值填充值（默认None，缺失值参与运算仍为缺失值）
            **kwargs: 框架扩展参数

        Returns:
            IndFrame | IndSeries: 元素为布尔值（True表示小于，False表示不小于）
        """
        ...  # noqa

    def ge(self, other, axis: Axis = "columns", level=None, fill_value=None, **kwargs) -> IndFrame | IndSeries:
        """## 大于等于比较（显式方法，对应 >= 运算符）

        Args:
            other: 比较的对象（如数值、Series、DataFrame）
            axis: 对齐轴（默认"columns"，按列对齐；"index"按行对齐）
            level: 多层索引时的对齐层级（默认None）
            fill_value: 缺失值填充值（默认None，缺失值参与运算仍为缺失值）
            **kwargs: 框架扩展参数

        Returns:
            IndFrame | IndSeries: 元素为布尔值（True表示大于等于，False表示小于）
        """
        ...  # noqa

    def gt(self, other, axis: Axis = "columns", level=None, fill_value=None, **kwargs) -> IndFrame | IndSeries:
        """## 大于比较（显式方法，对应 > 运算符）

        Args:
            other: 比较的对象（如数值、Series、DataFrame）
            axis: 对齐轴（默认"columns"，按列对齐；"index"按行对齐）
            level: 多层索引时的对齐层级（默认None）
            fill_value: 缺失值填充值（默认None，缺失值参与运算仍为缺失值）
            **kwargs: 框架扩展参数

        Returns:
            IndFrame | IndSeries: 元素为布尔值（True表示大于，False表示不大于）
        """
        ...  # noqa

    def add(self, other, axis: Axis = "columns", level=None, fill_value=None, **kwargs) -> IndFrame | IndSeries:
        """## 算术加法（显式方法，对应 + 运算符）

        Args:
            other: 相加的对象（如数值、Series、DataFrame）
            axis: 对齐轴（默认"columns"，按列对齐；"index"按行对齐）
            level: 多层索引时的对齐层级（默认None）
            fill_value: 缺失值填充值（默认None，缺失值参与运算仍为缺失值）
            **kwargs: 框架扩展参数

        Returns:
            IndFrame | IndSeries: 存储加法运算结果
        """
        ...  # noqa

    def radd(self, other, axis: Axis = "columns", level=None, fill_value=None, **kwargs) -> IndFrame | IndSeries:
        """## 反向加法（显式方法，对应 other + df）

        Args:
            other: 相加的对象（如数值、Series、DataFrame）
            axis: 对齐轴（默认"columns"，按列对齐；"index"按行对齐）
            level: 多层索引时的对齐层级（默认None）
            fill_value: 缺失值填充值（默认None，缺失值参与运算仍为缺失值）
            **kwargs: 框架扩展参数

        Returns:
            IndFrame | IndSeries: 存储反向加法运算结果
        """
        ...  # noqa

    def sub(self, other, axis: Axis = "columns", level=None, fill_value=None, **kwargs) -> IndFrame | IndSeries:
        """## 算术减法（显式方法，对应 - 运算符）

        Args:
            other: 相减的对象（如数值、Series、DataFrame）
            axis: 对齐轴（默认"columns"，按列对齐；"index"按行对齐）
            level: 多层索引时的对齐层级（默认None）
            fill_value: 缺失值填充值（默认None，缺失值参与运算仍为缺失值）
            **kwargs: 框架扩展参数

        Returns:
            IndFrame | IndSeries: 存储减法运算结果
        """
        ...  # noqa

    subtract = sub

    def rsub(self, other, axis: Axis = "columns", level=None, fill_value=None, **kwargs) -> IndFrame | IndSeries:
        """## 反向减法（显式方法，对应 other - df）

        Args:
            other: 相减的对象（如数值、Series、DataFrame）
            axis: 对齐轴（默认"columns"，按列对齐；"index"按行对齐）
            level: 多层索引时的对齐层级（默认None）
            fill_value: 缺失值填充值（默认None，缺失值参与运算仍为缺失值）
            **kwargs: 框架扩展参数

        Returns:
            IndFrame | IndSeries: 存储反向减法运算结果
        """
        ...  # noqa

    def mul(self, other, axis: Axis = "columns", level=None, fill_value=None, **kwargs) -> IndFrame | IndSeries:
        """## 算术乘法（显式方法，对应 * 运算符）

        Args:
            other: 相乘的对象（如数值、Series、DataFrame）
            axis: 对齐轴（默认"columns"，按列对齐；"index"按行对齐）
            level: 多层索引时的对齐层级（默认None）
            fill_value: 缺失值填充值（默认None，缺失值参与运算仍为缺失值）
            **kwargs: 框架扩展参数

        Returns:
            IndFrame | IndSeries: 存储乘法运算结果
        """
        ...  # noqa

    multiply = mul

    def rmul(self, other, axis: Axis = "columns", level=None, fill_value=None, **kwargs) -> IndFrame | IndSeries:
        """## 反向乘法（显式方法，对应 other * df）

        Args:
            other: 相乘的对象（如数值、Series、DataFrame）
            axis: 对齐轴（默认"columns"，按列对齐；"index"按行对齐）
            level: 多层索引时的对齐层级（默认None）
            fill_value: 缺失值填充值（默认None，缺失值参与运算仍为缺失值）
            **kwargs: 框架扩展参数

        Returns:
            IndFrame | IndSeries: 存储反向乘法运算结果
        """
        ...  # noqa

    def truediv(self, other, axis: Axis = "columns", level=None, fill_value=None, **kwargs) -> IndFrame | IndSeries:
        """## 真除法（显式方法，强制返回浮点数结果）

        Args:
            other: 相除的对象（如数值、Series、DataFrame）
            axis: 对齐轴（默认"columns"，按列对齐；"index"按行对齐）
            level: 多层索引时的对齐层级（默认None）
            fill_value: 缺失值填充值（默认None，缺失值参与运算仍为缺失值）
            **kwargs: 框架扩展参数

        Returns:
            IndFrame | IndSeries: 存储真除法运算结果（浮点数）
        """
        ...  # noqa
    div = truediv
    divide = truediv

    def rtruediv(self, other, axis: Axis = "columns", level=None, fill_value=None, **kwargs) -> IndFrame | IndSeries:
        """## 反向真除法（显式方法，强制返回浮点数结果）

        Args:
            other: 相除的对象（如数值、Series、DataFrame）
            axis: 对齐轴（默认"columns"，按列对齐；"index"按行对齐）
            level: 多层索引时的对齐层级（默认None）
            fill_value: 缺失值填充值（默认None，缺失值参与运算仍为缺失值）
            **kwargs: 框架扩展参数

        Returns:
            IndFrame | IndSeries: 存储反向真除法运算结果（浮点数）
        """
        ...  # noqa

    rdiv = rtruediv

    def floordiv(self, other, axis: Axis = "columns", level=None, fill_value=None, **kwargs) -> IndFrame | IndSeries:
        """## 向下取整除法（显式方法，对应 // 运算符）

        Args:
            other: 相除的对象（如数值、Series、DataFrame）
            axis: 对齐轴（默认"columns"，按列对齐；"index"按行对齐）
            level: 多层索引时的对齐层级（默认None）
            fill_value: 缺失值填充值（默认None，缺失值参与运算仍为缺失值）
            **kwargs: 框架扩展参数

        Returns:
            IndFrame | IndSeries: 存储整除运算结果（整数）
        """
        ...  # noqa

    def rfloordiv(self, other, axis: Axis = "columns", level=None, fill_value=None, **kwargs) -> IndFrame | IndSeries:
        """## 反向向下取整除法（显式方法，对应 other // df）

        Args:
            other: 相除的对象（如数值、Series、DataFrame）
            axis: 对齐轴（默认"columns"，按列对齐；"index"按行对齐）
            level: 多层索引时的对齐层级（默认None）
            fill_value: 缺失值填充值（默认None，缺失值参与运算仍为缺失值）
            **kwargs: 框架扩展参数

        Returns:
            IndFrame | IndSeries: 存储反向整除运算结果（整数）
        """
        ...  # noqa

    def mod(self, other, axis: Axis = "columns", level=None, fill_value=None, **kwargs) -> IndFrame | IndSeries:
        """## 取模运算（显式方法，对应 % 运算符）

        Args:
            other: 取模的对象（如数值、Series、DataFrame）
            axis: 对齐轴（默认"columns"，按列对齐；"index"按行对齐）
            level: 多层索引时的对齐层级（默认None）
            fill_value: 缺失值填充值（默认None，缺失值参与运算仍为缺失值）
            **kwargs: 框架扩展参数

        Returns:
            IndFrame | IndSeries: 存储取余运算结果
        """
        ...  # noqa

    def rmod(self, other, axis: Axis = "columns", level=None, fill_value=None, **kwargs) -> IndFrame | IndSeries:
        """## 反向取模（显式方法，对应 other % df）

        Args:
            other: 取模的对象（如数值、Series、DataFrame）
            axis: 对齐轴（默认"columns"，按列对齐；"index"按行对齐）
            level: 多层索引时的对齐层级（默认None）
            fill_value: 缺失值填充值（默认None，缺失值参与运算仍为缺失值）
            **kwargs: 框架扩展参数

        Returns:
            IndFrame | IndSeries: 存储反向取余运算结果
        """
        ...  # noqa

    def pow(self, other, axis: Axis = "columns", level=None, fill_value=None, **kwargs) -> IndFrame | IndSeries:
        """## 幂运算（显式方法，对应 ** 运算符）

        Args:
            other: 幂运算的指数（如数值、Series、DataFrame）
            axis: 对齐轴（默认"columns"，按列对齐；"index"按行对齐）
            level: 多层索引时的对齐层级（默认None）
            fill_value: 缺失值填充值（默认None，缺失值参与运算仍为缺失值）
            **kwargs: 框架扩展参数

        Returns:
            IndFrame | IndSeries: 存储幂次运算结果
        """
        ...  # noqa

    def rpow(self, other, axis: Axis = "columns", level=None, fill_value=None, **kwargs) -> IndFrame | IndSeries:
        """## 反向幂运算（显式方法，对应 other ** df）

        Args:
            other: 幂运算的底数（如数值、Series、DataFrame）
            axis: 对齐轴（默认"columns"，按列对齐；"index"按行对齐）
            level: 多层索引时的对齐层级（默认None）
            fill_value: 缺失值填充值（默认None，缺失值参与运算仍为缺失值）
            **kwargs: 框架扩展参数

        Returns:
            IndFrame | IndSeries: 存储反向幂次运算结果
        """
        ...  # noqa

    ########################## NDFrame ##########################
    # attrs
    # flags
    # set_flags
    # shape
    # axes
    # ndim
    # size
    # set_axis
    # swapaxes
    # droplevel
    # squeeze
    # equals
    # bool

    def abs(self, **kwargs) -> IndFrame | IndSeries:
        """## 计算DataFrame中每个元素的绝对值

        对DataFrame或Series中的所有数值元素取绝对值，非数值元素保持不变。

        Args:
            **kwargs: 框架扩展参数（如指标名称、绘图配置等）

        Returns:
            IndFrame | IndSeries: 元素为原数据绝对值的新对象

        Examples:
            >>> df = IndFrame({'A': [1, -2, 3], 'B': [-4.5, 5.5, -6.5]})
            >>> result = df.abs()
            >>> print(result)
                 A    B
            0  1.0  4.5
            1  2.0  5.5
            2  3.0  6.5
        """
        ...  # noqa

    # keys
    # items
    # empty
    # ----------------------------------------------------------------------
    # I/O Methods
    # to_excel
    # to_json
    # to_hdf
    # to_sql
    # to_pickle
    # to_clipboard
    # to_xarray
    # to_latex
    # to_csv
    # ----------------------------------------------------------------------
    # Indexing Methods

    def take(self, indices, axis: Axis = 0, **kwargs) -> IndFrame | IndSeries:
        """## 沿指定轴按位置索引获取元素

        根据整数位置索引获取DataFrame的子集，类似于NumPy的take操作。

        Args:
            indices: 位置索引列表或数组
            axis: 操作轴（0表示行，1表示列，默认0）
            **kwargs: 其他关键字参数

        Returns:
            IndFrame | IndSeries : 按位置索引选取的数据子集

        Note:
            当选取结果与原始数据长度相同时返回内置指标格式，否则返回原函数格式

        Examples:
            >>> df = IndFrame({'A': [1, 2, 3, 4], 'B': [5, 6, 7, 8], 'C': [5, 6, 7, 8]})
            >>> result = df.take([0, 1], axis=1)  # 取前两列
            >>> print(result)
               A  B
            0  1  5
            1  2  6
            2  3  7
            3  4  8
        """
        ...  # noqa

    # xs
    # get
    # reindex_like
    # ...
    # add_prefix
    # add_suffix

    def filter(
        self,
        items=None,
        like: str | None = None,
        regex: str | None = None,
        axis: Axis | None = None,
    ) -> IndFrame | IndSeries:
        """## 根据标签名称过滤数据

        通过列名或索引名过滤数据，支持精确匹配、包含匹配和正则表达式匹配。

        Args:
            items: 精确匹配的标签列表
            like: 包含指定字符串的标签（模糊匹配）
            regex: 匹配正则表达式的标签
            axis: 过滤轴（0表示行索引，1表示列索引，默认None自动判断）

        Returns:
            IndFrame | IndSeries: 过滤后的数据子集

        Examples:
            >>> df = IndFrame({'open_price': [1, 2], 'close_price': [3, 4], 'volume': [5, 6]})
            >>> # 过滤包含'price'的列
            >>> result = df.filter(like='price')
            >>> print(result)
               open_price  close_price
            0           1            3
            1           2            4
        """
        ...  # noqa

    # head
    # tail
    # sample

    def pipe(
        self,
        func: Callable | tuple[Callable, str],
        *args,
        **kwargs,
    ) -> IndFrame | IndSeries:
        """## 链式方法调用管道

        将DataFrame作为参数传递给函数，支持链式方法调用，提高代码可读性。

        Args:
            func: 要应用的函数或(函数, 方法名)元组
            *args: 函数的其他位置参数
            **kwargs: 函数的关键字参数

        Returns:
            IndFrame | IndSeries : 函数处理后的结果

        Examples:
            >>> df = IndFrame({'A': [1, 2, 3], 'B': [4, 5, 6]})
            >>>
            >>> # 定义处理函数
            >>> def normalize_data(df):
            ... # noqa     return (df - df.mean()) / df.std()
            >>>
            >>> result = df.pipe(normalize_data)
            >>> print(result)
                      A         B
            0 -1.224745 -1.224745
            1  0.000000  0.000000
            2  1.224745  1.224745
        """
        ...  # noqa

    # ----------------------------------------------------------------------
    # Internal Interface Methods
    # values
    # dtypes
    def astype(self, dtype, copy: bool | None = None, errors: IgnoreRaise = "raise", **kwargs) -> IndFrame | IndSeries:
        """## 转换DataFrame的数据类型

        将DataFrame或Series的数据转换为指定类型，支持数值类型、字符串类型等转换。

        Args:
            dtype: 目标数据类型（如np.float64、'str'、'int32'等）
            copy: 是否复制数据（True创建新对象，False尝试修改原对象，默认None自动判断）
            errors: 类型转换错误处理（"raise"抛出错误，"ignore"忽略错误并保留原类型，默认"raise"）
            **kwargs: 框架扩展参数

        Returns:
            IndFrame | IndSeries: 类型转换后的新对象

        Examples:
            >>> df = IndFrame({'A': [1, 2, 3], 'B': [1.1, 2.2, 3.3]})
            >>> # 将A列转换为浮点型
            >>> result = df.astype({'A': 'float64'})
            >>> print(result.dtypes)
            A    float64
            B    float64
            dtype: object
        """
        ...  # noqa

    def copy(self, as_internal=False, deep=True, ** kwargs) -> IndFrame | IndSeries:
        """## 复制当前指标对象

        创建DataFrame或Series的副本，可控制复制深度和内部属性。

        Args:
            as_internal: 是否转为框架内部指标（True转为内部指标，False保持原属性，默认False）
            deep: 复制深度（True深复制完全独立，False浅复制共享数据，默认True）
            **kwargs: 其他关键字参数（如特定属性过滤等）

        Returns:
            IndFrame | IndSeries: 复制后的新对象

        Examples:
            >>> df = IndFrame({'A': [1, 2, 3], 'B': [4, 5, 6]})
            >>> df_copy = df.copy(deep=True)
            >>>
            >>> # 修改副本不会影响原对象
            >>> df_copy['A'] = [10, 20, 30]
            >>> print(df['A'])  # 原对象不变
            0    1
            1    2
            2    3
            Name: A, dtype: int64
        """
        ...  # noqa

    # infer_objects
    # convert_dtypes

    def fillna(
            self,
            value: Hashable | Mapping | pd.Series | pd.DataFrame | None = None,
            *,
            axis: Axis | None = None,
            inplace: bool = False,
            limit: int | None = None,
            **kwargs) -> IndFrame | IndSeries | None:
        """## 填充缺失值

        使用指定值或方法填充DataFrame中的NaN或None值。

        Args:
            value: 填充值（标量、字典、Series或DataFrame）
            axis: 填充轴（0按列填充，1按行填充，默认None自动判断）
            inplace: 是否修改原对象（True修改原对象，False返回新对象，默认False）
            limit: 最大填充次数（None无限制，默认None）
            **kwargs: 框架扩展参数

        Returns:
            IndFrame | IndSeries | None: inplace=False时返回填充后的新对象，否则返回None

        Examples:
            >>> import numpy as np
            >>> df = IndFrame({'A': [1, np.nan, 3], 'B': [np.nan, 5, 6]})
            >>> # 用0填充所有缺失值
            >>> result = df.fillna(0)
            >>> print(result)
                 A    B
            0  1.0  0.0
            1  0.0  5.0
            2  3.0  6.0
        """
        ...  # noqa

    def ffill(
            self,
            *,
            axis: None | Axis = None,
            inplace: bool = False,
            limit: None | int = None,
            limit_area: Literal["inside", "outside"] | None = None,
            **kwargs) -> IndFrame | IndSeries:
        """## 向前填充缺失值

        使用前一个非缺失值填充当前缺失值，适用于时间序列数据的缺失值处理。

        Args:
            axis: 填充轴（0按列向下填充，1按行向右填充，默认None自动判断）
            inplace: 是否修改原对象（True修改原对象，False返回新对象，默认False）
            limit: 最大填充次数（None无限制，默认None）
            limit_area: 填充范围（'inside'仅填充连续缺失值内部，'outside'仅填充边缘缺失值，默认None无限制）
            **kwargs: 框架扩展参数

        Returns:
            IndFrame | IndSeries: inplace=False时返回填充后的新对象，否则返回原对象

        Examples:
            >>> import numpy as np
            >>> df = IndFrame({'price': [1, np.nan, np.nan, 4, np.nan]})
            >>> # 向前填充缺失值
            >>> result = df.ffill()
            >>> print(result)
               price
            0    1.0
            1    1.0
            2    1.0
            3    4.0
            4    4.0
        """
        ...  # noqa

    def pad(
        self,
        *,
        axis: None | Axis = None,
        inplace: bool = False,
        limit: None | int = None,
        limit_area: Literal["inside", "outside"] | None = None,
    ) -> IndFrame | IndSeries | None:
        """## 向前填充缺失值（ffill的别名）

        参数和功能与ffill方法完全相同。

        Examples:
            >>> import numpy as np
            >>> df = IndFrame({'A': [1, np.nan, 3]})
            >>> result = df.pad()
            >>> print(result)
                 A
            0  1.0
            1  1.0
            2  3.0
        """
        ...  # noqa

    def bfill(
            self,
            *,
            axis: None | Axis = None,
            inplace: bool = False,
            limit: None | int = None,
            limit_area: Literal["inside", "outside"] | None = None,
            **kwargs) -> IndFrame | IndSeries | None:
        """## 向后填充缺失值

        使用后一个非缺失值填充当前缺失值，与ffill方向相反。

        Args:
            axis: 填充轴（0按列向上填充，1按行向左填充，默认None自动判断）
            inplace: 是否修改原对象（True修改原对象，False返回新对象，默认False）
            limit: 最大填充次数（None无限制，默认None）
            limit_area: 填充范围（'inside'仅填充连续缺失值内部，'outside'仅填充边缘缺失值，默认None无限制）
            **kwargs: 框架扩展参数

        Returns:
            IndFrame | IndSeries | None: inplace=False时返回填充后的新对象，否则返回None

        Examples:
            >>> import numpy as np
            >>> df = IndFrame({'price': [np.nan, 2, np.nan, 4, np.nan]})
            >>> # 向后填充缺失值
            >>> result = df.bfill()
            >>> print(result)
               price
            0    2.0
            1    2.0
            2    4.0
            3    4.0
            4    NaN
        """
        ...  # noqa

    def replace(
            self,
            to_replace=None,
            value=None,
            *,
            inplace: bool = False,
            regex: bool = False,
            **kwargs) -> IndFrame | IndSeries:
        """## 替换DataFrame中的指定值

        将DataFrame中的特定值替换为新值，支持单值、列表、字典和正则表达式匹配。

        Args:
            to_replace: 待替换的值（标量、列表、字典或正则表达式）
            value: 替换后的值（需与to_replace匹配的类型）
            inplace: 是否修改原对象（True修改原对象，False返回新对象，默认False）
            regex: 是否使用正则表达式匹配（True使用正则，False精确匹配，默认False）
            **kwargs: 框架扩展参数

        Returns:
            IndFrame | IndSeries: inplace=False时返回替换后的新对象，否则返回原对象

        Examples:
            >>> df = IndFrame({'A': [1, 2, 3, 1], 'B': ['x', 'y', 'x', 'z']})
            >>> # 将所有的1替换为100
            >>> result = df.replace(1, 100)
            >>> print(result)
                 A  B
            0  100  x
            1    2  y
            2    3  x
            3  100  z
        """
        ...  # noqa

    def interpolate(
            self,
            method: InterpolateOptions = "linear",
            *,
            axis: Axis = 0,
            limit: int | None = None,
            inplace: bool = False,
            limit_direction: Literal["forward",
                                     "backward", "both"] | None = None,
            limit_area: Literal["inside", "outside"] | None = None,
            **kwargs) -> IndFrame | IndSeries:
        """## 插值法填充缺失值

        使用各种插值方法填充DataFrame中的缺失值，适用于数值型数据的连续填充。

        Args:
            method: 插值方法（'linear'线性插值，'polynomial'多项式插值，'spline'样条插值等，默认'linear'）
            axis: 插值轴（0按列插值，1按行插值，默认0）
            limit: 最大插值次数（None无限制，默认None）
            inplace: 是否修改原对象（True修改原对象，False返回新对象，默认False）
            limit_direction: 插值方向（'forward'向前插值，'backward'向后插值，'both'双向插值，默认None）
            limit_area: 插值范围（'inside'仅插值连续缺失值内部，'outside'仅插值边缘缺失值，默认None）
            **kwargs: 框架扩展参数（如多项式插值的order参数）

        Returns:
            IndFrame | IndSeries: inplace=False时返回插值后的新对象，否则返回原对象

        Examples:
            >>> import numpy as np
            >>> df = IndFrame({'price': [1, np.nan, np.nan, 4, 5]})
            >>> # 线性插值填充缺失值
            >>> result = df.interpolate(method='linear')
            >>> print(result)
               price
            0    1.0
            1    2.0
            2    3.0
            3    4.0
            4    5.0
        """
        ...  # noqa
    # asof

    def clip(
            self,
            lower=None,
            upper=None,
            *,
            axis: Axis | None = None,
            inplace: bool = False,
            **kwargs) -> IndFrame | IndSeries | None:
        """## 将值裁剪到指定范围

        将DataFrame中的值限制在[lower, upper]范围内，超出范围的值被替换为边界值。

        Args:
            lower: 裁剪下限（None表示不限制下限，默认None）
            upper: 裁剪上限（None表示不限制上限，默认None）
            axis: 裁剪轴（0按列裁剪，1按行裁剪，默认None自动判断）
            inplace: 是否原地修改原对象（True修改原对象，False返回新对象，默认False）
            **kwargs: 框架扩展参数（如指标名称、绘图配置等）

        Returns:
            IndFrame | IndSeries | None: inplace=False时返回裁剪后的新对象，否则返回None

        Examples:
            >>> df = IndFrame({'A': [1, 5, 10], 'B': [-5, 0, 5]})
            >>> # 将值裁剪到[0, 8]范围内
            >>> result = df.clip(lower=0, upper=8)
            >>> print(result)
                 A  B
            0  1.0  0
            1  5.0  0
            2  8.0  5
        """
        ...  # noqa

    # asfreq
    # at_time
    # between_time
    # resample
    # first
    # last

    def rank(
            self,
            axis: Axis = 0,
            method: Literal["average", "min", "max",
                            "first", "dense"] = "average",
            numeric_only: bool = False,
            na_option: Literal["keep", "top", "bottom"] = "keep",
            ascending: bool = True,
            pct: bool = False,
            **kwargs) -> IndFrame | IndSeries:
        """## 计算数据的排名

        为DataFrame中的元素计算排名，支持多种排名方法和缺失值处理方式。

        Args:
            axis: 排名轴（0按列排名，1按行排名，默认0）
            method: 排名方法：
                    - 'average'：相同值取平均排名（默认）
                    - 'min'：相同值取最小排名
                    - 'max'：相同值取最大排名
                    - 'first'：按出现顺序排名
                    - 'dense'：相同值同排名，但排名序列连续无间隔
            numeric_only: 是否仅对数值列排名（True仅数值列，False所有列，默认False）
            na_option: NaN值处理方式：
                       - 'keep'：保留NaN，不参与排名（默认）
                       - 'top'：NaN排在最前
                       - 'bottom'：NaN排在最后
            ascending: 是否升序排名（True小值排名靠前，False大值排名靠前，默认True）
            pct: 是否返回百分比排名（True返回[0,1]区间百分比，False返回绝对排名，默认False）
            **kwargs: 框架扩展参数

        Returns:
            IndFrame | IndSeries: 与输入数据相同形状的排名结果

        Examples:
            >>> df = IndFrame({'A': [3, 1, 2], 'B': [1, 2, 1]})
            >>> # 计算百分比排名
            >>> result = df.rank(pct=True)
            >>> print(result)
                 A         B
            0   1.0       0.5
            1  0.333333   1.0
            2  0.666667   0.5
        """
        ...  # noqa

    # align
    def where(self,
              cond,
              other=np.nan,
              *,
              inplace: bool = False,
              axis: Axis | None = None,
              level: Hashable | None = None,
              **kwargs) -> IndFrame | IndSeries | None:
        """## 条件替换（满足条件保留原值，不满足替换）

        根据条件表达式保留或替换值，满足条件的保留原值，不满足条件的用other替换。

        Args:
            cond: 条件表达式（布尔型DataFrame/Series或可产生布尔值的函数）
            other: 替换值（不满足cond时使用，默认np.nan）
            inplace: 是否修改原对象（True修改原对象，False返回新对象，默认False）
            axis: 对齐轴（0按行对齐，1按列对齐，默认None自动判断）
            level: 多层索引时的对齐层级（默认None）
            **kwargs: 框架扩展参数

        Returns:
            IndFrame | IndSeries | None: inplace=False时返回条件替换后的新对象，否则返回None

        Examples:
            >>> df = IndFrame({'price': [10, 20, 30], 'volume': [100, 50, 200]})
            >>> # 价格大于15的保留原值，否则设为NaN
            >>> result = df.where(df['price'] > 15)
            >>> print(result)
               price  volume
            0    NaN     NaN
            1   20.0    50.0
            2   30.0   200.0
        """
        ...  # noqa

    def mask(
            self,
            cond,
            other=None,
            *,
            inplace: bool = False,
            axis: Axis | None = None,
            level: Hashable | None = None,
            **kwargs) -> IndFrame | IndSeries:
        """## 条件掩码（满足条件替换，不满足保留原值）

        与where方法逻辑相反，满足条件的用other替换，不满足条件的保留原值。

        Args:
            cond: 条件表达式（布尔型DataFrame/Series或可产生布尔值的函数）
            other: 替换值（满足cond时使用，默认None）
            inplace: 是否修改原对象（True修改原对象，False返回新对象，默认False）
            axis: 对齐轴（0按行对齐，1按列对齐，默认None自动判断）
            level: 多层索引时的对齐层级（默认None）
            **kwargs: 框架扩展参数

        Returns:
            IndFrame | IndSeries: inplace=False时返回条件掩码后的新对象，否则返回原对象

        Examples:
            >>> df = IndFrame({'price': [10, 20, 30], 'volume': [100, 50, 200]})
            >>> # 价格大于15的设为0，否则保留原值
            >>> result = df.mask(df['price'] > 15, 0)
            >>> print(result)
               price  volume
            0     10     100
            1      0       0
            2      0       0
        """
        ...  # noqa
    # tz_convert
    # tz_localize
    # describe

    def pct_change(
            self,
            periods: int = 1,
            fill_method: None = None,
            freq=None,
            **kwargs) -> IndFrame | IndSeries:
        """## 计算百分比变化

        计算相邻期或指定期间隔的百分比变化，常用于计算收益率、增长率等。

        Args:
            periods: 变化步长（1表示与前1期比较，2表示与前2期比较，默认1）
            fill_method: 已废弃，保持为None以兼容pandas 3.0
            freq: 时间序列频率（仅对时间索引有效，默认None）
            **kwargs: 框架扩展参数

        Returns:
            IndFrame | IndSeries: 与输入数据相同长度的百分比变化结果

        Examples:
            >>> df = IndFrame({'price': [100, 110, 99, 105]})
            >>> # 计算每日收益率（百分比变化）
            >>> result = df.pct_change()
            >>> print(result)
                   price
            0       NaN
            1  0.100000
            2 -0.100000
            3  0.060606
        """
        ...  # noqa

    def shift(
            self,
            periods: int | Sequence[int] = 1,
            freq: Frequency | None = None,
            axis: Axis = 0,
            fill_value: Hashable = None,
            suffix: str | None = None,
            **kwargs) -> IndFrame | IndSeries:
        """## 将IndFrame/IndSeries数据按指定步长移动

        - 常用于计算时序数据的滞后/超前值，支持时间频率移动。

        Args:
            periods: 移动步长（正数向下/向右移，负数向上/向左移，默认1）
            freq: 时间序列的频率（仅index为DatetimeIndex时有效，默认None）
            axis: 移动轴（0按行移动，1按列移动，默认0）
            fill_value: 移动后空值的填充值（默认None表示用NaN填充）
            suffix: 移动后列名后缀（默认None）
            **kwargs: 框架扩展参数

        Returns:
        >>> IndFrame | IndSeries: 存储移动后的数据

        Examples:
            >>> df = IndFrame({'price': [10, 20, 30, 40]})
            >>> result = df.shift(periods=1)
            >>> print(result)
               price
            0    NaN
            1   10.0
            2   20.0
            3   30.0
            >>> df = IndSeries([10, 20, 30, 40])
            >>> result = df.shift(periods=1)
            >>> print(result)
            0    NaN
            1   10.0
            2   20.0
            3   30.0
        """
        ...  # noqa


class PandasDataFrame(BtNDFrame, pd.DataFrame):
    """
    量化框架自定义的DataFrame增强类，继承自pandas原生pd.DataFrame
    核心功能：
    1. 重载 pandas 所有常用运算符（比较、算术、反向算术、原地算术），确保运算结果自动转为框架自定义的IndFrame类型
    2. 重写 pandas 核心数据处理方法（如数值计算、缺失值填充、数据转换等），保持原生功能逻辑的同时，
       通过 self._pandas_object_method 或 inplace_values 适配框架内数据类型，兼容后续指标计算、可视化等扩展能力
    3. 支持 inplace 参数控制是否修改原对象，统一返回框架自定义的IndFrame类型（或Optional[IndFrame]），适配量化回测数据流程
    """

    def _repr_html_(self) -> str | None:
        """## 返回特定DataFrame的HTML表示
        主要用于IPython笔记本中显示DataFrame。
        """
        return pd.DataFrame._repr_html_(self.pandas_object)

    ######################## DataFrame ############################

    # ----------------------------------------------------------------------
    # axes
    # shape
    # to_string
    # style
    # items
    # iterrows
    # itertuples
    # dot
    # ----------------------------------------------------------------------
    # IO methods (to / from other formats)
    # from_dict
    # to_numpy
    # to_dict
    # to_gbq
    # from_records
    # to_records
    # to_stata
    # to_feather
    # to_markdown
    # to_parquet
    # to_orc
    # to_html
    # to_xml

    # ----------------------------------------------------------------------
    # info
    # memory_usage
    # transpose
    # T
    # ----------------------------------------------------------------------
    # Indexing Methods
    # def isetitem(self, loc, value) -> None:
    #     ...
    # ----------------------------------------------------------------------
    # Unsorted
    # query
    # def query(self, expr: str, *, inplace: bool = False, **kwargs) -> IndFrame | None:
    #     """## 使用布尔表达式查询DataFrame数据

    #     通过字符串表达式筛选DataFrame的行，支持复杂的条件组合。

    #     Args:
    #         expr: 查询表达式字符串（如"price > 100 and volume > 1000"）
    #         inplace: 是否修改原对象（True修改原对象，False返回新对象，默认False）
    #         **kwargs: 其他关键字参数

    #     Returns:
    #         IndFrame | None: inplace=False时返回查询结果的新对象，否则返回None

    #     Examples:
    #         >>> df = IndFrame({'price': [95, 105, 110], 'volume': [800, 1200, 1500]})
    #         >>> result = df.query("price > 100 and volume > 1000")
    #         >>> print(result)
    #            price  volume
    #         1    105    1200
    #         2    110    1500
    #     """
    #     ...

    def eval(self, expr: str, *, inplace: bool = False, **kwargs) -> IndFrame:
        """## 执行字符串表达式计算

        - 在DataFrame的上下文中执行Python表达式，支持列名直接参与运算。

        Args:
            expr: 计算表达式字符串（如"price * volume"）
            inplace: 是否修改原对象（True修改原对象，False返回新对象，默认False）
            **kwargs: 其他关键字参数

        Returns:
            IndFrame  : 表达式计算结果

        Examples:
            >>> df = IndFrame({'price': [10, 20], 'volume': [100, 200]})
            >>> result = df.eval("total = price * volume")
            >>> print(result)
               price  volume  total
            0     10     100   1000
            1     20     200   4000
        """
        ...  # noqa

    def insert(
        self,
        loc: int,
        column: Hashable,
        value: Scalar | AnyArrayLike,
        allow_duplicates: bool | None = None,
        inplace: bool = True,
        **kwargs
    ) -> IndFrame:
        """## 在指定位置插入列

        - 在DataFrame的指定位置插入新列。

        Args:
            loc: 插入位置索引（0表示第一列前）
            column: 新列名称
            value: 列数据（标量或数组）
            allow_duplicates: 是否允许列名重复（默认None，遵循全局设置）

        Returns:
            None: 原地修改，无返回值

        Examples:
            >>> df = IndFrame({'A': [1, 2], 'B': [3, 4]})
            >>> df.insert(1, 'C', [5, 6])
            >>> print(df)
               A  C  B
            0  1  5  3
            1  2  6  4
        """
        ...  # noqa

    def assign(self, **kwargs) -> IndFrame:
        """## 分配新列（链式操作）

        - 为DataFrame分配新列，返回包含新列的新对象，支持链式操作。

        Args:
            **kwargs: 列名和列数据的键值对

        Returns:
            IndFrame: 包含新列的新对象

        Examples:
            >>> df = IndFrame({'A': [1, 2], 'B': [3, 4]})
            >>> result = df.assign(C=lambda x: x.A + x.B, D=[5, 6])
            >>> print(result)
               A  B  C  D
            0  1  3  4  5
            1  2  4  6  6
        """
        ...  # noqa
    # set_axis
    # reindex

    def drop(
            self,
            labels: IndexLabel | None = None,
            *,
            axis: Axis = 0,
            index: IndexLabel | None = None,
            columns: IndexLabel | None = None,
            level: Hashable | None = None,
            inplace: bool = False,
            errors: IgnoreRaise = "raise",
            **kwargs) -> IndFrame | pd.DataFrame:
        """## 删除DataFrame中的指定行或列

        - 删除指定的行或列，支持多种删除方式。

        Args:
            labels: 待删除的行/列标签（默认None）
            axis: 删除轴（0删除行，1删除列，默认0）
            index: 直接指定待删除的行标签（优先级高于labels+axis=0）
            columns: 直接指定待删除的列标签（优先级高于labels+axis=1）
            level: 多层索引时的删除层级（默认None）
            inplace: 是否修改原对象（默认False）
            errors: 标签不存在时的处理（'raise'抛出错误，'ignore'忽略，默认'raise'）
            **kwargs: 框架扩展参数

        Returns:
            IndFrame | pd.DataFrame | None: inplace=False时返回删除后的新对象，否则返回None

        ## None:
            删除行返回的是pd.DataFrame

        Examples:
            >>> df = IndFrame({'A': [1, 2, 3], 'B': [4, 5, 6], 'C': [7, 8, 9]})
            >>> result = df.drop(columns=['B'])
            >>> print(result)
               A  C
            0  1  7
            1  2  8
            2  3  9
        """
        ...  # noqa
    # rename

    # def shift(
    #         self,
    #         periods: int | Sequence[int] = 1,
    #         freq: Frequency | None = None,
    #         axis: Axis = 0,
    #         fill_value: Hashable = None,
    #         suffix: str | None = None,
    #         **kwargs) -> IndFrame:
    #     """## 将IndFrame数据按指定步长移动

    #     - 常用于计算时序数据的滞后/超前值，支持时间频率移动。

    #     Args:
    #         periods: 移动步长（正数向下/向右移，负数向上/向左移，默认1）
    #         freq: 时间序列的频率（仅index为DatetimeIndex时有效，默认None）
    #         axis: 移动轴（0按行移动，1按列移动，默认0）
    #         fill_value: 移动后空值的填充值（默认None表示用NaN填充）
    #         suffix: 移动后列名后缀（默认None）
    #         **kwargs: 框架扩展参数

    #     Returns:
    #         IndFrame: 存储移动后的数据

    #     Examples:
    #         >>> df = IndFrame({'price': [10, 20, 30, 40]})
    #         >>> result = df.shift(periods=1)
    #         >>> print(result)
    #            price
    #         0    NaN
    #         1   10.0
    #         2   20.0
    #         3   30.0
    #     """
    #     ...
    # set_index

    def reset_index(
        self,
        level: IndexLabel | None = None,
        *,
        drop: bool = False,
        inplace: bool = False,
        col_level: Hashable = 0,
        col_fill: Hashable = "",
        allow_duplicates: bool | lib.NoDefault = lib.no_default,
        names: Hashable | Sequence[Hashable] | None = None,
    ) -> IndFrame:
        """## 重置索引

        - 将索引重置为默认整数索引，原索引转为列。

        Args:
            level: 要重置的索引层级（多层索引时使用，默认None重置所有）
            drop: 是否丢弃原索引（True丢弃，False保留为列，默认False）
            inplace: 是否修改原对象（默认False）
            col_level: 多层列索引时的插入层级（默认0）
            col_fill: 列名填充值（默认""）
            allow_duplicates: 是否允许列名重复（默认None）
            names: 新索引的名称（默认None）

        Returns:
            IndFrame | None: inplace=False时返回重置后的新对象，否则返回None

        Examples:
            >>> df = IndFrame({'value': [1, 2, 3]}, index=['a', 'b', 'c'])
            >>> result = df.reset_index()
            >>> print(result)
              index  value
            0     a      1
            1     b      2
            2     c      3
        """
        ...  # noqa
    # ----------------------------------------------------------------------
    # Reindex-based selection methods

    def isna(self, **kwargs) -> IndFrame:
        """## 检测DataFrame中的空元素

        返回与原始DataFrame相同形状的布尔值DataFrame，其中：
        - True 表示对应位置的元素为空值（NaN、None等）
        - False 表示对应位置的元素为非空值

        Returns:
            IndFrame: 与输入数据相同长度，存储布尔值结果

        Examples:
            >>> import numpy as np
            >>> df = IndFrame({'A': [1, np.nan, 3], 'B': [None, 5, 6]})
            >>> result = df.isna()
            >>> print(result)
                   A      B
            0  False   True
            1   True  False
            2  False  False
        """
        ...  # noqa

    def isnull(self, **kwargs) -> IndFrame:
        """## 检测DataFrame中的空元素（isnull是isna的别名）

        返回与原始DataFrame相同形状的布尔值DataFrame，其中：
        - True 表示对应位置的元素为空值（NaN、None等）
        - False 表示对应位置的元素为非空值

        Returns:
            IndFrame: 与输入数据相同长度，存储布尔值结果

        Examples:
            >>> import numpy as np
            >>> df = IndFrame({'A': [1, np.nan, 3], 'B': [None, 5, 6]})
            >>> result = df.isnull()
            >>> print(result)
                   A      B
            0  False   True
            1   True  False
            2  False  False
        """
        ...  # noqa

    def notna(self, **kwargs) -> IndFrame:
        """## 检测DataFrame中的非空元素

        返回与原始DataFrame相同形状的布尔值DataFrame，其中：
        - True 表示对应位置的元素为非空值
        - False 表示对应位置的元素为空值（NaN、None等）

        Returns:
            IndFrame: 与输入数据相同长度，存储布尔值结果

        Examples:
            >>> import numpy as np
            >>> df = IndFrame({'A': [1, np.nan, 3], 'B': [None, 5, 6]})
            >>> result = df.notna()
            >>> print(result)
                   A      B
            0   True  False
            1  False   True
            2   True   True
        """
        ...  # noqa

    def notnull(self, **kwargs) -> IndFrame:
        """## 检测DataFrame中的非空元素（notnull是notna的别名）

        返回与原始DataFrame相同形状的布尔值DataFrame，其中：
        - True 表示对应位置的元素为非空值
        - False 表示对应位置的元素为空值（NaN、None等）

        Returns:
            IndFrame: 与输入数据相同长度，存储布尔值结果

        Examples:
            >>> import numpy as np
            >>> df = IndFrame({'A': [1, np.nan, 3], 'B': [None, 5, 6]})
            >>> result = df.notnull()
            >>> print(result)
                   A      B
            0   True  False
            1  False   True
            2   True   True
        """
        ...  # noqa
    # dropna?
    # def dropna(
    #     self,
    #     *,
    #     axis: Axis = 0,
    #     how: AnyAll | None = None,
    #     thresh: int | None = None,
    #     subset: IndexLabel | None = None,
    #     inplace: bool = False,
    #     ignore_index: bool = False,
    # ) -> IndFrame | None:
    #     """## 删除包含缺失值的行或列

    #     根据缺失值情况删除DataFrame的行或列。

    #     Args:
    #         axis: 删除轴（0删除行，1删除列，默认0）
    #         how: 删除条件（'any'任意缺失即删除，'all'全部缺失才删除，默认'any'）
    #         thresh: 非缺失值的最小数量阈值（默认None）
    #         subset: 检查缺失值的列子集（默认None检查所有列）
    #         inplace: 是否修改原对象（默认False）
    #         ignore_index: 是否重置索引（默认False）

    #     Returns:
    #         IndFrame | None: inplace=False时返回删除后的新对象，否则返回None

    #     Examples:
    #         >>> import numpy as np
    #         >>> df = IndFrame({'A': [1, np.nan, 3], 'B': [4, 5, np.nan]})
    #         >>> result = df.dropna()
    #         >>> print(result)
    #              A    B
    #         0  1.0  4.0
    #     """
    #     ...

    # drop_duplicates

    def duplicated(
        self,
        subset: Hashable | Sequence[Hashable] | None = None,
        keep: Literal["first", "last", False] = "first",
        **kwargs
    ) -> IndSeries:
        """## 标记重复行

        - 返回布尔值Series，标识DataFrame中的重复行。

        Args:
            subset: 用于判断重复的列子集（默认使用所有列）
            keep: 重复标记策略：
                  - 'first'：除第一次出现外，标记所有重复为True
                  - 'last'：除最后一次出现外，标记所有重复为True
                  - False：标记所有重复为True
            **kwargs: 框架扩展参数

        Returns:
            IndSeries: 与输入数据相同长度，存储布尔值结果

        Examples:
            >>> df = IndFrame({'A': [1, 2, 1, 3], 'B': [4, 5, 4, 6]})
            >>> result = df.duplicated()
            >>> print(result)
            0    False
            1    False
            2     True
            3    False
            dtype: bool
        """
        ...  # noqa

    # ----------------------------------------------------------------------
    # Sorting

    def sort_values(
        self,
        by: IndexLabel,
        *,
        axis: Axis = 0,
        ascending: bool | list[bool] | tuple[bool, ...] = True,
        inplace: bool = False,
        kind: SortKind = "quicksort",
        na_position: str = "last",
        ignore_index: bool = False,
        key: ValueKeyFunc | None = None,
        **kwargs
    ) -> IndFrame | None:
        """## 按值排序

        - 根据指定列或行的值对DataFrame进行排序。

        Args:
            by: 排序依据的列名或行索引
            axis: 排序轴（0按列排序，1按行排序，默认0）
            ascending: 是否升序排序（默认True）
            inplace: 是否修改原对象（默认False）
            kind: 排序算法（'quicksort', 'mergesort', 'heapsort'，默认'quicksort'）
            na_position: 缺失值位置（'first'排在最前，'last'排在最后，默认'last'）
            ignore_index: 是否重置索引（默认False）
            key: 排序前应用于数据的函数（默认None）

        Returns:
            IndFrame | None: inplace=False时返回排序后的新对象，否则返回None

        Examples:
            >>> df = IndFrame({'A': [3, 1, 2], 'B': [6, 4, 5]})
            >>> result = df.sort_values(by='A')
            >>> print(result)
               A  B
            1  1  4
            2  2  5
            0  3  6
        """
        ...  # noqa

    def sort_index(
        self,
        *,
        axis: Axis = 0,
        level: IndexLabel | None = None,
        ascending: bool | Sequence[bool] = True,
        inplace: bool = False,
        kind: SortKind = "quicksort",
        na_position: NaPosition = "last",
        sort_remaining: bool = True,
        ignore_index: bool = False,
        key: IndexKeyFunc | None = None,
    ) -> IndFrame:
        """## 按索引排序

        - 根据行索引或列名对DataFrame进行排序。

        Args:
            axis: 排序轴（0按行索引排序，1按列名排序，默认0）
            level: 多层索引时的排序层级（默认None）
            ascending: 是否升序排序（默认True）
            inplace: 是否修改原对象（默认False）
            kind: 排序算法（默认'quicksort'）
            na_position: 缺失值位置（默认'last'）
            sort_remaining: 是否排序剩余层级（默认True）
            ignore_index: 是否重置索引（默认False）
            key: 排序前应用于索引的函数（默认None）

        Returns:
            IndFrame | None: inplace=False时返回排序后的新对象，否则返回None

        Examples:
            >>> df = IndFrame({'A': [1, 2, 3]}, index=[2, 0, 1])
            >>> result = df.sort_index()
            >>> print(result)
               A
            0  2
            1  3
            2  1
        """
        ...  # noqa
    # value_counts
    # nlargest
    # nsmallest
    # swaplevel
    # reorder_levels
    # ----------------------------------------------------------------------
    # Combination-Related

    # def compare(
    #     self,
    #     other: pd.DataFrame,
    #     align_axis: Axis = 1,
    #     keep_shape: bool = False,
    #     keep_equal: bool = False,
    #     result_names: Suffixes = ("self", "other"),
    # ) -> IndFrame:
    #     """## 比较两个DataFrame的差异

    #     比较当前DataFrame与另一个DataFrame的差异，返回差异结果。

    #     Args:
    #         other: 要比较的另一个DataFrame
    #         align_axis: 结果对齐轴（1列对齐，0行对齐，默认1）
    #         keep_shape: 是否保持原始形状（默认False）
    #         keep_equal: 是否保留相等值（默认False）
    #         result_names: 结果列名后缀（默认('self', 'other')）

    #     Returns:
    #         IndFrame: 包含差异比较结果

    #     Examples:
    #         >>> df1 = IndFrame({'A': [1, 2], 'B': [3, 4]})
    #         >>> df2 = IndFrame({'A': [1, 3], 'B': [3, 5]})
    #         >>> result = df1.compare(df2)
    #         >>> print(result)
    #              A         B
    #            self other self other
    #         1   2.0   3.0  4.0   5.0
    #     """
    #     ...

    def combine(
        self,
        other: pd.DataFrame,
        func: Callable[[pd.Series, pd.Series], pd.Series | Hashable],
        fill_value=None,
        overwrite: bool = True,
        **kwargs
    ) -> IndFrame:
        """## 按元素组合两个DataFrame

        - 使用指定函数按元素组合两个DataFrame。

        Args:
            other: 要组合的另一个DataFrame
            func: 组合函数，接受两个Series返回一个Series或标量
            fill_value: 缺失值填充值（默认None）
            overwrite: 是否覆盖原值（默认True）

        Returns:
            IndFrame: 组合后的结果

        Examples:
            >>> df1 = IndFrame({'A': [1, 2], 'B': [3, 4]})
            >>> df2 = IndFrame({'A': [5, 6], 'B': [7, 8]})
            >>> result = df1.combine(df2, lambda x, y: x + y)
            >>> print(result)
               A   B
            0  6  10
            1  8  12
        """
        ...  # noqa

    def combine_first(self, other: pd.DataFrame, **kwargs) -> IndFrame:
        """## 用另一个DataFrame填充缺失值

        - 使用另一个DataFrame的非空值填充当前DataFrame的缺失值。

        Args:
            other: 用于填充的DataFrame

        Returns:
            IndFrame: 填充后的结果

        Examples:
            >>> import numpy as np
            >>> df1 = IndFrame({'A': [1, np.nan], 'B': [np.nan, 4]})
            >>> df2 = IndFrame({'A': [5, 6], 'B': [7, 8]})
            >>> result = df1.combine_first(df2)
            >>> print(result)
                 A    B
            0  1.0  7.0
            1  6.0  4.0
        """
        ...  # noqa

    def update(
        self,
        other,
        join: UpdateJoin = "left",
        overwrite: bool = True,
        filter_func=None,
        errors: IgnoreRaise = "ignore",
        inplace: bool = True,
        **kwargs
    ) -> IndFrame:
        """## 使用另一个DataFrame更新当前对象

        - 使用另一个DataFrame的值更新当前DataFrame，默认原地修改。

        Args:
            other: 用于更新的DataFrame
            join: 连接方式（'left'左连接，默认'left'）
            overwrite: 是否覆盖非空值（默认True）
            filter_func: 过滤函数（默认None）
            errors: 错误处理（'ignore'忽略错误，'raise'抛出错误，默认'ignore'）
            inplace:新增参数,是否原地修改,默认为True

        Returns:
            IndFrame: 原值

        Examples:
            >>> df1 = IndFrame({'A': [1, 2], 'B': [3, 4]})
            >>> df2 = IndFrame({'A': [5, 6]}, index=[0, 1])
            >>> df1.update(df2)
            >>> print(df1)
               A  B
            0  5  3
            1  6  4
        """
        ...  # noqa

    # Data reshaping
    # groupby
    # pivot
    # pivot_table
    # def stack(
    #     self,
    #     level: IndexLabel = -1,
    #     dropna: bool | None = None,
    #     sort: bool | None = None,
    #     future_stack: bool = False,
    # ) -> IndSeries | IndFrame:
    #     """## 堆叠列到行（宽表转长表）

    #     将列层级堆叠到行索引，实现宽表向长表的转换。

    #     Args:
    #         level: 要堆叠的列层级（默认-1）
    #         dropna: 是否删除缺失值（默认None）
    #         sort: 是否排序结果（默认None）
    #         future_stack: 是否使用未来堆叠行为（默认False）

    #     Returns:
    #         IndSeries | IndFrame: 堆叠后的结果

    #     Note:
    #         返回的数据长度可能发生变化，可能返回pandas原生的Series或DataFrame

    #     Examples:
    #         >>> df = IndFrame({'A': [1, 2], 'B': [3, 4]}, index=['x', 'y'])
    #         >>> result = df.stack()
    #         >>> print(result)
    #         x  A    1
    #            B    3
    #         y  A    2
    #            B    4
    #         dtype: int64
    #     """
    #     ...

    # def explode(
    #     self,
    #     column: IndexLabel,
    #     ignore_index: bool = False,
    # ) -> IndFrame:
    #     """## 爆炸列表列

    #     将包含列表-like数据的列拆分为多行。

    #     Args:
    #         column: 要爆炸的列名
    #         ignore_index: 是否重置索引（默认False）

    #     Returns:
    #         IndFrame: 爆炸后的结果

    #     Examples:
    #         >>> df = IndFrame({'A': [[1, 2], [3]], 'B': ['x', 'y']})
    #         >>> result = df.explode('A')
    #         >>> print(result)
    #              A  B
    #         0    1  x
    #         0    2  x
    #         1    3  y
    #     """
        ...  # noqa

    # def unstack(self, level: IndexLabel = -1, fill_value=None, sort: bool = True) -> IndFrame | IndSeries:
    #     """## 展开行到列（长表转宽表）

    #     将行索引层级展开为列，实现长表向宽表的转换。

    #     Args:
    #         level: 要展开的行层级（默认-1）
    #         fill_value: 缺失值填充值（默认None）
    #         sort: 是否排序结果（默认True）

    #     Returns:
    #         IndFrame | IndSeries: 展开后的结果

    #     Note:
    #         返回的数据长度可能发生变化，可能返回pandas原生的Series或DataFrame

    #     Examples:
    #         >>> s = pd.Series([1, 2, 3, 4], index=pd.MultiIndex.from_tuples([('x', 'a'), ('x', 'b'), ('y', 'a'), ('y', 'b')]))
    #         >>> df = IndFrame(s)
    #         >>> result = df.unstack()
    #         >>> print(result)
    #              a  b
    #         x  1.0  2.0
    #         y  3.0  4.0
    #     """
    #     ...

    # def melt(
    #     self,
    #     id_vars=None,
    #     value_vars=None,
    #     var_name=None,
    #     value_name: Hashable = "value",
    #     col_level: Level | None = None,
    #     ignore_index: bool = True,
    # ) -> IndFrame:
    #     """## 熔化DataFrame（宽表转长表）

    #     将多列转换为键值对形式，实现宽表向长表的转换。

    #     Args:
    #         id_vars: 作为标识符的列
    #         value_vars: 要熔化的列
    #         var_name: 变量列名称
    #         value_name: 值列名称（默认"value"）
    #         col_level: 多层列索引时的层级（默认None）
    #         ignore_index: 是否重置索引（默认True）

    #     Returns:
    #         IndFrame: 熔化后的结果

    #     Examples:
    #         >>> df = IndFrame({'A': [1, 2], 'B': [3, 4], 'C': [5, 6]})
    #         >>> result = df.melt(id_vars=['A'], value_vars=['B', 'C'])
    #         >>> print(result)
    #            A variable  value
    #         0  1        B      3
    #         1  2        B      4
    #         2  1        C      5
    #         3  2        C      6
    #     """
    #     ...

    # Time IndSeries-related
    def diff(self, periods: int = 1, axis: Axis = 0, **kwargs) -> IndFrame:
        """## 计算DataFrame数据的差分

        - 计算相邻元素的差值，常用于时序数据平稳性检验。

        Args:
            periods: 差分步长（默认1，即当前值减前1期值）
            axis: 差分轴（0按行差分，1按列差分，默认0）
            **kwargs: 框架扩展参数

        Returns:
            IndFrame: 存储差分结果（首periods行/列为NaN）

        Examples:
            >>> df = IndFrame({'price': [10, 12, 15, 14]})
            >>> result = df.diff()
            >>> print(result)
               price
            0    NaN
            1    2.0
            2    3.0
            3   -1.0
        """
        ...  # noqa
    # Function application

    # def aggregate(self, func: AggFuncType, axis: Axis = 0, *args, **kwargs) -> IndFrame | IndSeries:
    #     """## 聚合计算

    #     对DataFrame进行聚合计算，支持多种聚合函数。

    #     Args:
    #         func: 聚合函数或函数列表
    #         axis: 聚合轴（0按列聚合，1按行聚合，默认0）
    #         *args: 传递给聚合函数的参数
    #         **kwargs: 关键字参数

    #     Returns:
    #         IndFrame | IndSeries: 聚合结果

    #     Note:
    #         当axis=0时返回IndSeries，axis=1时返回IndFrame，具体取决于聚合结果

    #     Examples:
    #         >>> df = IndFrame({'A': [1, 2, 3], 'B': [4, 5, 6]})
    #         >>> result = df.aggregate(['sum', 'mean'])
    #         >>> print(result)
    #              A    B
    #         sum   6.0  15.0
    #         mean  2.0   5.0
    #     """
    #     ...

    # agg = aggregate

    def transform(
        self, func: AggFuncType, axis: Axis = 0, *args, **kwargs
    ) -> IndFrame:
        """## 转换数据

        - 对DataFrame应用函数并返回相同形状的结果。

        Args:
            func: 转换函数
            axis: 转换轴（0按列转换，1按行转换，默认0）
            *args: 传递给函数的参数
            **kwargs: 关键字参数

        Returns:
            IndFrame: 转换后的结果，与输入形状相同

        Examples:
            >>> df = IndFrame({'A': [1, 2, 3], 'B': [4, 5, 6]})
            >>> result = df.transform(lambda x: x - x.mean())
            >>> print(result)
                 A    B
            0 -1.0 -1.0
            1  0.0  0.0
            2  1.0  1.0
        """
        ...  # noqa

    def apply(
        self,
        func: AggFuncType,
        axis: Axis = 0,
        raw: bool = False,
        result_type: Literal["expand", "reduce", "broadcast"] | None = None,
        args=(),
        by_row: Literal[False, "compat"] = "compat",
        engine: Literal["python", "numba"] | None = None,
        engine_kwargs: dict[str, bool] | None = None,
        **kwargs,
    ) -> IndSeries | IndFrame:
        """## 对DataFrame按指定轴应用自定义函数

        - 支持元素级、行/列级计算，灵活处理DataFrame数据。

        Args:
            func: 自定义函数（如lambda x: x.sum()、np.mean）
            axis: 应用轴（0按列应用函数，1按行应用函数，默认0）
            raw: 是否传入原始数组（True传入ndarray，False传入Series，默认False）
            result_type: 返回结果类型（'expand'展开为DataFrame，'reduce'压缩为Series，默认None自动判断）
            args: 传递给func的额外位置参数（默认()）
            by_row: 按行应用方式（默认"compat"）
            engine: 执行引擎（'python'或'numba'，默认'python'）
            engine_kwargs: 引擎参数（默认None）
            **kwargs: 传递给func的额外关键字参数，及框架扩展参数

        Returns:
            IndSeries | IndFrame: 框架自定义IndSeries（结果为1维时）或IndFrame（结果为多维时）

        Examples:
            >>> df = IndFrame({'A': [1, 2, 3], 'B': [4, 5, 6]})
            >>> result = df.apply(lambda x: x.max() - x.min(), axis=0)
            >>> print(result)
            A    2
            B    2
            dtype: int64
        """
        ...  # noqa

    def map(self, func: PythonFuncType, na_action: Literal["ignore"] | None = None, **kwargs) -> IndFrame:
        """## 对DataFrame每个元素应用自定义函数

        - 元素级运算，类似元素遍历，支持字典映射。

        Args:
            func: 元素级自定义函数（如lambda x: x*2，或字典映射）
            na_action: 缺失值处理（'ignore'跳过缺失值，默认None表示不跳过）
            **kwargs: 框架扩展参数

        Returns:
            IndFrame: 存储元素级运算结果

        Examples:
            >>> df = IndFrame({'A': [1, 2, 3], 'B': [4, 5, 6]})
            >>> result = df.map(lambda x: x * 2)
            >>> print(result)
               A   B
            0  2   8
            1  4  10
            2  6  12
        """
        ...  # noqa

    # ----------------------------------------------------------------------
    # Merging / joining methods

    # def _append(
    #     self,
    #     other,
    #     ignore_index: bool = False,
    #     verify_integrity: bool = False,
    #     sort: bool = False,
    # ) -> IndFrame:
    #     """## 追加数据（已弃用，建议使用concat）

    #     将其他DataFrame追加到当前DataFrame末尾。

    #     Args:
    #         other: 要追加的DataFrame
    #         ignore_index: 是否重置索引（默认False）
    #         verify_integrity: 是否验证索引完整性（默认False）
    #         sort: 是否排序列（默认False）

    #     Returns:
    #         IndFrame: 追加后的结果

    #     Examples:
    #         >>> df1 = IndFrame({'A': [1, 2], 'B': [3, 4]})
    #         >>> df2 = IndFrame({'A': [5, 6], 'B': [7, 8]})
    #         >>> result = df1._append(df2, ignore_index=True)
    #         >>> print(result)
    #            A  B
    #         0  1  3
    #         1  2  4
    #         2  5  7
    #         3  6  8
    #     """
    #     ...

    def join(
        self,
        other: pd.DataFrame | pd.Series | Iterable[pd.DataFrame | pd.Series],
        on: IndexLabel | None = None,
        how: MergeHow = "left",
        lsuffix: str = "",
        rsuffix: str = "",
        sort: bool = False,
        validate: JoinValidate | None = None,
        **kwargs
    ) -> IndFrame | pd.DataFrame:
        """## 连接操作

        - 基于索引连接DataFrame，类似SQL的JOIN操作。

        Args:
            other: 要连接的DataFrame、Series或它们的可迭代对象
            on: 连接的列名（默认None使用索引）
            how: 连接方式（'left', 'right', 'outer', 'inner'，默认'left'）
            lsuffix: 左重复列后缀（默认""）
            rsuffix: 右重复列后缀（默认""）
            sort: 是否排序结果（默认False）
            validate: 连接验证（默认None）

        Returns:
            IndFrame: 连接后的结果

        Note:
            返回的数据长度取决于连接方式和索引匹配情况：
            - 'left': 保持左表长度，右表无匹配则为NaN
            - 'right': 保持右表长度，左表无匹配则为NaN  
            - 'inner': 仅保留两表都有匹配的行
            - 'outer': 保留所有行，无匹配则为NaN

        Examples:
            >>> # 创建索引不完全匹配的DataFrame
            >>> df1 = IndFrame({'A': [1, 2, 3]}, index=['x', 'y', 'z'])
            >>> df2 = IndFrame({'B': [4, 5]}, index=['x', 'y'])
            >>> # 左连接：保持左表所有行，右表无匹配的显示为NaN
            >>> result = df1.join(df2, how='left')
            >>> print(result)
               A    B
            x  1  4.0
            y  2  5.0
            z  3  NaN
            >>> print(f"原始左表长度: {len(df1)}, 连接后长度: {len(result)}")
            原始左表长度: 3, 连接后长度: 3
        """
        ...  # noqa

    def merge(
        self,
        right: pd.DataFrame | pd.Series,
        how: MergeHow = "inner",
        on: IndexLabel | AnyArrayLike | None = None,
        left_on: IndexLabel | AnyArrayLike | None = None,
        right_on: IndexLabel | AnyArrayLike | None = None,
        left_index: bool = False,
        right_index: bool = False,
        sort: bool = False,
        suffixes: Suffixes = ("_x", "_y"),
        copy: bool | None = None,
        indicator: str | bool = False,
        validate: MergeValidate | None = None,
        **kwargs
    ) -> IndFrame | pd.DataFrame:
        """## 合并操作

        - 基于列值合并DataFrame，类似SQL的JOIN操作。

        Args:
            right: 要合并的右DataFrame
            how: 合并方式（'left', 'right', 'outer', 'inner'，默认'inner'）
            on: 合并依据的列名
            left_on: 左表合并列
            right_on: 右表合并列
            left_index: 是否使用左表索引（默认False）
            right_index: 是否使用右表索引（默认False）
            sort: 是否排序结果（默认False）
            suffixes: 重复列后缀（默认('_x', '_y')）
            copy: 是否复制数据（默认None）
            indicator: 是否添加合并指示列（默认False）
            validate: 合并验证（默认None）

        Returns:
            IndFrame: 合并后的结果

        Note:
            返回的数据长度取决于合并方式和键匹配情况：
            - 'inner': 仅保留两个表中都存在的键，长度可能减少
            - 'left': 保留左表所有行，右表无匹配则为NaN，长度等于左表
            - 'right': 保留右表所有行，左表无匹配则为NaN，长度等于右表
            - 'outer': 保留所有行，无匹配则为NaN，长度可能增加

        Examples:
            >>> # 创建完全匹配的DataFrame，确保合并后长度相同
            >>> df1 = IndFrame({'key': ['a', 'b', 'c'], 'A': [1, 2, 3]})
            >>> df2 = IndFrame({'key': ['a', 'b', 'c'], 'B': [4, 5, 6]})
            >>> # 内连接：只保留两个表都有的键，这里完全匹配所以长度不变
            >>> result = df1.merge(df2, on='key', how='inner')
            >>> print(result)
              key  A  B
            0   a  1  4
            1   b  2  5
            2   c  3  6
            >>> print(f"左表长度: {len(df1)}, 右表长度: {len(df2)}, 合并后长度: {len(result)}")
            左表长度: 3, 右表长度: 3, 合并后长度: 3
        """
        ...  # noqa

    def round(self, decimals: int | dict[IndexLabel, int] | pd.Series = 0, *args, **kwargs) -> IndFrame:
        """## 对DataFrame元素按指定小数位数四舍五入

        - 对数值型数据进行四舍五入处理。

        Args:
            decimals: 保留的小数位数（默认0，即取整）
            *args: 其他位置参数
            **kwargs: 框架扩展参数

        Returns:
            IndFrame: 元素为四舍五入后的值

        Examples:
            >>> df = IndFrame({'A': [1.234, 2.567], 'B': [3.891, 4.123]})
            >>> result = df.round(1)
            >>> print(result)
                 A    B
            0  1.2  3.9
            1  2.6  4.1
        """
        ...  # noqa

    # ----------------------------------------------------------------------
    # Statistical methods, etc.
    # corr
    # cov
    # corrwith

    # ----------------------------------------------------------------------
    # ndarray-like stats methods
    # 以下操作axis !=0返回的是内置数据
    def count(self, axis: Axis = 0, numeric_only: bool = False, **kwargs) -> IndSeries:
        """## 计算非空值数量

        - 统计每行或每列的非空值数量。

        Args:
            axis: 统计轴（0按列统计，1按行统计，默认0）
            numeric_only: 是否仅统计数值列（默认False）

        Returns:
            IndSeries: 非空值数量统计结果

        ## NOTE
            按列统计时返回的是pd.Series

        Examples:
            >>> import numpy as np
            >>> df = IndFrame({'A': [1, np.nan, 3], 'B': [4, 5, np.nan]})
            >>> result = df.count()
            >>> print(result)
            A    2
            B    2
            dtype: int64
        """
        ...  # noqa

    def any(  # type: ignore[override]
        self,
        *,
        axis: Axis | None = 0,
        bool_only: bool = False,
        skipna: bool = True,
        **kwargs,
    ) -> IndSeries | bool:
        """## 判断是否存在True值

        - 检查每行或每列是否存在至少一个True值。

        Args:
            axis: 检查轴（0按列检查，1按行检查，默认0）
            bool_only: 是否仅检查布尔列（默认False）
            skipna: 是否跳过缺失值（默认True）
            **kwargs: 框架扩展参数

        Returns:
            IndSeries | bool: 检查结果，当axis=None时返回标量

        ## NOTE
            按列统计时返回的是pd.Series

        Examples:
            >>> df = IndFrame({'A': [True, False], 'B': [False, True]})
            >>> result = df.any()
            >>> print(result)
            A     True
            B     True
            dtype: bool
        """
        ...  # noqa

    def all(
        self,
        axis: Axis | None = 0,
        bool_only: bool = False,
        skipna: bool = True,
        **kwargs,
    ) -> IndSeries | bool:
        """## 判断是否全部为True值

        - 检查每行或每列是否全部为True值。

        Args:
            axis: 检查轴（0按列检查，1按行检查，默认0）
            bool_only: 是否仅检查布尔列（默认False）
            skipna: 是否跳过缺失值（默认True）
            **kwargs: 框架扩展参数

        Returns:
            IndSeries | bool: 检查结果，当axis=None时返回标量

        ## NOTE
            按列统计时返回的是pd.Series

        Examples:
            >>> df = IndFrame({'A': [True, True], 'B': [True, False]})
            >>> result = df.all()
            >>> print(result)
            A     True
            B    False
            dtype: bool
        """
        ...  # noqa

    def min(
        self,
        axis: Axis | None = 0,
        skipna: bool = True,
        numeric_only: bool = False,
        **kwargs,
    ) -> IndSeries:
        """## 计算最小值

        - 计算每行或每列的最小值。

        Args:
            axis: 计算轴（0按列计算，1按行计算，默认0）
            skipna: 是否跳过缺失值（默认True）
            numeric_only: 是否仅计算数值列（默认False）
            **kwargs: 框架扩展参数

        Returns:
            IndSeries : 最小值结果，当axis=None时返回标量

        ## NOTE
            按列统计时返回的是pd.Series

        Examples:
            >>> df = IndFrame({'A': [1, 5], 'B': [3, 2]})
            >>> result = df.min()
            >>> print(result)
            A    1
            B    2
            dtype: int64
        """
        ...  # noqa

    def max(
        self,
        axis: Axis | None = 0,
        skipna: bool = True,
        numeric_only: bool = False,
        **kwargs,
    ) -> IndSeries:
        """## 计算最大值

        - 计算每行或每列的最大值。

        Args:
            axis: 计算轴（0按列计算，1按行计算，默认0）
            skipna: 是否跳过缺失值（默认True）
            numeric_only: 是否仅计算数值列（默认False）
            **kwargs: 框架扩展参数

        Returns:
            IndSeries : 最大值结果，当axis=None时返回标量

        ## NOTE
            按列统计时返回的是pd.Series

        Examples:
            >>> df = IndFrame({'A': [1, 5], 'B': [3, 2]})
            >>> result = df.max()
            >>> print(result)
            A    5
            B    3
            dtype: int64
        """
        ...  # noqa

    def sum(
        self,
        axis: Axis | None = 0,
        skipna: bool = True,
        numeric_only: bool = False,
        min_count: int = 0,
        **kwargs,
    ) -> IndSeries:
        """## 计算和

        - 计算每行或每列的和。

        Args:
            axis: 计算轴（0按列计算，1按行计算，默认0）
            skipna: 是否跳过缺失值（默认True）
            numeric_only: 是否仅计算数值列（默认False）
            min_count: 非空值最小数量（默认0）
            **kwargs: 框架扩展参数

        Returns:
            IndSeries : 和的结果，当axis=None时返回标量

        ## NOTE
            按列统计时返回的是pd.Series

        Examples:
            >>> df = IndFrame({'A': [1, 2, 3], 'B': [4, 5, 6]})
            >>> result = df.sum()
            >>> print(result)
            A     6
            B    15
            dtype: int64
        """
        ...  # noqa

    def prod(
        self,
        axis: Axis | None = 0,
        skipna: bool = True,
        numeric_only: bool = False,
        min_count: int = 0,
        **kwargs,
    ) -> IndSeries:
        """## 计算乘积

        - 计算每行或每列的乘积。

        Args:
            axis: 计算轴（0按列计算，1按行计算，默认0）
            skipna: 是否跳过缺失值（默认True）
            numeric_only: 是否仅计算数值列（默认False）
            min_count: 非空值最小数量（默认0）
            **kwargs: 框架扩展参数

        Returns:
            IndSeries : 乘积结果，当axis=None时返回标量

        ## NOTE
            按列统计时返回的是pd.Series

        Examples:
            >>> df = IndFrame({'A': [1, 2, 3], 'B': [4, 5, 6]})
            >>> result = df.prod()
            >>> print(result)
            A      6
            B    120
            dtype: int64
        """
        ...  # noqa

    product = prod  # NDFrame

    def mean(
        self,
        axis: Axis | None = 0,
        skipna: bool = True,
        numeric_only: bool = False,
        **kwargs,
    ) -> IndSeries:
        """## 计算平均值

        - 计算每行或每列的平均值。

        Args:
            axis: 计算轴（0按列计算，1按行计算，默认0）
            skipna: 是否跳过缺失值（默认True）
            numeric_only: 是否仅计算数值列（默认False）
            **kwargs: 框架扩展参数

        Returns:
            IndSeries : 平均值结果，当axis=None时返回标量

        ## NOTE
            按列统计时返回的是pd.Series

        Examples:
            >>> df = IndFrame({'A': [1, 2, 3], 'B': [4, 5, 6]})
            >>> result = df.mean()
            >>> print(result)
            A    2.0
            B    5.0
            dtype: float64
        """
        ...  # noqa

    def median(
        self,
        axis: Axis | None = 0,
        skipna: bool = True,
        numeric_only: bool = False,
        **kwargs,
    ) -> IndSeries:
        """## 计算中位数

        - 计算每行或每列的中位数。

        Args:
            axis: 计算轴（0按列计算，1按行计算，默认0）
            skipna: 是否跳过缺失值（默认True）
            numeric_only: 是否仅计算数值列（默认False）
            **kwargs: 框架扩展参数

        Returns:
            IndSeries : 中位数结果，当axis=None时返回标量

        ## NOTE
            按列统计时返回的是pd.Series

        Examples:
            >>> df = IndFrame({'A': [1, 2, 3], 'B': [4, 5, 6]})
            >>> result = df.median()
            >>> print(result)
            A    2.0
            B    5.0
            dtype: float64
        """
        ...  # noqa

    def sem(
        self,
        axis: Axis | None = 0,
        skipna: bool = True,
        ddof: int = 1,
        numeric_only: bool = False,
        **kwargs,
    ) -> IndSeries:
        """## 计算标准误差

        - 计算每行或每列的标准误差。

        Args:
            axis: 计算轴（0按列计算，1按行计算，默认0）
            skipna: 是否跳过缺失值（默认True）
            ddof: 自由度 Delta（默认1）
            numeric_only: 是否仅计算数值列（默认False）
            **kwargs: 框架扩展参数

        Returns:
            IndSeries : 标准误差结果，当axis=None时返回标量

        ## NOTE
            按列统计时返回的是pd.Series

        Examples:
            >>> df = IndFrame({'A': [1, 2, 3], 'B': [4, 5, 6]})
            >>> result = df.sem()
            >>> print(result)
            A    0.57735
            B    0.57735
            dtype: float64
        """
        ...  # noqa

    def var(
        self,
        axis: Axis | None = 0,
        skipna: bool = True,
        ddof: int = 1,
        numeric_only: bool = False,
        **kwargs,
    ) -> IndSeries:
        """## 计算方差

        - 计算每行或每列的方差。

        Args:
            axis: 计算轴（0按列计算，1按行计算，默认0）
            skipna: 是否跳过缺失值（默认True）
            ddof: 自由度 Delta（默认1）
            numeric_only: 是否仅计算数值列（默认False）
            **kwargs: 框架扩展参数

        Returns:
            IndSeries : 方差结果，当axis=None时返回标量

        ## NOTE
            按列统计时返回的是pd.Series

        Examples:
            >>> df = IndFrame({'A': [1, 2, 3], 'B': [4, 5, 6]})
            >>> result = df.var()
            >>> print(result)
            A    1.0
            B    1.0
            dtype: float64
        """
        ...  # noqa

    def std(
        self,
        axis: Axis | None = 0,
        skipna: bool = True,
        ddof: int = 1,
        numeric_only: bool = False,
        **kwargs,
    ) -> IndSeries:
        """## 计算标准差

        - 计算每行或每列的标准差。

        Args:
            axis: 计算轴（0按列计算，1按行计算，默认0）
            skipna: 是否跳过缺失值（默认True）
            ddof: 自由度 Delta（默认1）
            numeric_only: 是否仅计算数值列（默认False）
            **kwargs: 框架扩展参数

        Returns:
            IndSeries : 标准差结果，当axis=None时返回标量

        ## NOTE
            按列统计时返回的是pd.Series

        Examples:
            >>> df = IndFrame({'A': [1, 2, 3], 'B': [4, 5, 6]})
            >>> result = df.std()
            >>> print(result)
            A    1.0
            B    1.0
            dtype: float64
        """
        ...  # noqa

    def skew(
        self,
        axis: Axis | None = 0,
        skipna: bool = True,
        numeric_only: bool = False,
        **kwargs,
    ) -> IndSeries:
        """## 计算偏度

        - 计算每行或每列的偏度（数据分布不对称性的度量）。

        Args:
            axis: 计算轴（0按列计算，1按行计算，默认0）
            skipna: 是否跳过缺失值（默认True）
            numeric_only: 是否仅计算数值列（默认False）
            **kwargs: 框架扩展参数

        Returns:
            IndSeries : 偏度结果，当axis=None时返回标量

        ## NOTE
            按列统计时返回的是pd.Series

        Examples:
            >>> df = IndFrame({'A': [1, 2, 3, 4, 5], 'B': [1, 1, 2, 2, 5]})
            >>> result = df.skew()
            >>> print(result)
            A    0.0
            B    1.735582
            dtype: float64
        """
        ...  # noqa

    def kurt(
        self,
        axis: Axis | None = 0,
        skipna: bool = True,
        numeric_only: bool = False,
        **kwargs,
    ) -> IndSeries:
        """## 计算峰度

        - 计算每行或每列的峰度（数据分布尖锐程度的度量）。

        Args:
            axis: 计算轴（0按列计算，1按行计算，默认0）
            skipna: 是否跳过缺失值（默认True）
            numeric_only: 是否仅计算数值列（默认False）
            **kwargs: 框架扩展参数

        Returns:
            IndSeries Any: 峰度结果，当axis=None时返回标量

        ## NOTE
            按列统计时返回的是pd.Series

        Examples:
            >>> df = IndFrame({'A': [1, 2, 3, 4, 5], 'B': [1, 1, 2, 2, 5]})
            >>> result = df.kurt()
            >>> print(result)
            A   -1.2
            B    3.251029
            dtype: float64
        """
        ...  # noqa

    kurtosis = kurt
    product = prod  # noqa

    def cummin(self, axis: Axis | None = None, skipna: bool = True, *args, **kwargs) -> IndFrame | pd.DataFrame:
        """## 计算DataFrame数据的累计最小值

        - 常用于计算时序数据的谷值。

        Args:
            axis: 累计轴（0按列累计，1按行累计，None按所有元素累计，默认None）
            skipna: 是否跳过缺失值（True跳过，False缺失值参与累计仍为NaN，默认True）
            *args: 其他位置参数
            **kwargs: 框架扩展参数

        Returns:
            IndFrame | pd.DataFrame: 存储累计最小值结果

        ## NOTE
            按列统计时返回的是pd.DataFrame

        Examples:
            >>> df = IndFrame({'price': [10, 8, 12, 9]})
            >>> result = df.cummin()
            >>> print(result)
               price
            0     10
            1      8
            2      8
            3      8
        """
        ...  # noqa

    def cummax(self, axis: Axis | None = None, skipna: bool = True, *args, **kwargs) -> IndFrame | pd.DataFrame:
        """## 计算DataFrame数据的累计最大值

        - 常用于计算时序数据的峰值。

        Args:
            axis: 累计轴（0按列累计，1按行累计，None按所有元素累计，默认None）
            skipna: 是否跳过缺失值（True跳过，False缺失值参与累计仍为NaN，默认True）
            *args: 其他位置参数
            **kwargs: 框架扩展参数

        Returns:
            IndFrame | pd.DataFrame: 存储累计最大值结果

        ## NOTE
            按列统计时返回的是pd.DataFrame

        Examples:
            >>> df = IndFrame({'price': [10, 12, 8, 15]})
            >>> result = df.cummax()
            >>> print(result)
               price
            0     10
            1     12
            2     12
            3     15
        """
        ...  # noqa

    def cumsum(self, axis: Axis | None = None, skipna: bool = True, *args, **kwargs) -> IndFrame | pd.DataFrame:
        """## 计算DataFrame数据的累计和

        - 常用于计算累计收益、累计成交量等。

        Args:
            axis: 累计轴（0按列累计，1按行累计，None按所有元素累计，默认None）
            skipna: 是否跳过缺失值（True跳过，False缺失值参与累计仍为NaN，默认True）
            *args: 其他位置参数
            **kwargs: 框架扩展参数

        Returns:
            IndFrame | pd.DataFrame: 存储累计和结果

        ## NOTE
            按列统计时返回的是pd.DataFrame

        Examples:
            >>> df = IndFrame({'returns': [0.01, 0.02, -0.01, 0.03]})
            >>> result = df.cumsum()
            >>> print(result)
               returns
            0     0.01
            1     0.03
            2     0.02
            3     0.05
        """
        ...  # noqa

    def cumprod(self, axis: Axis | None = None, skipna: bool = True, *args, **kwargs) -> IndFrame | pd.DataFrame:
        """## 计算DataFrame数据的累计积

        - 常用于计算复利收益。

        Args:
            axis: 累计轴（0按列累计，1按行累计，None按所有元素累计，默认None）
            skipna: 是否跳过缺失值（True跳过，False缺失值参与累计仍为NaN，默认True）
            *args: 其他位置参数
            **kwargs: 框架扩展参数

        Returns:
            IndFrame | pd.DataFrame: 存储累计积结果

        ## NOTE
            按列统计时返回的是pd.DataFrame

        Examples:
            >>> df = IndFrame({'returns': [1.01, 1.02, 0.99, 1.03]})
            >>> result = df.cumprod()
            >>> print(result)
               returns
            0    1.0100
            1    1.0302
            2    1.0199
            3    1.0505
        """
        ...  # noqa

    def nunique(self, axis: Axis = 0, dropna: bool = True) -> IndSeries:
        """## 计算唯一值数量

        - 统计每行或每列的唯一值数量。

        Args:
            axis: 统计轴（0按列统计，1按行统计，默认0）
            dropna: 是否排除缺失值（默认True）

        Returns:
            IndSeries: 唯一值数量统计结果

        ## NOTE
            按列统计时返回的是pd.Series

        Examples:
            >>> df = IndFrame({'A': [1, 2, 1], 'B': [3, 3, 4]})
            >>> result = df.nunique()
            >>> print(result)
            A    2
            B    2
            dtype: int64
        """
        ...  # noqa

    # def idxmin(
    #     self, axis: Axis = 0, skipna: bool = True, numeric_only: bool = False
    # ) -> IndSeries:
    #     """## 查找最小值所在位置

    #     返回每行或每列最小值所在的索引位置。

    #     Args:
    #         axis: 查找轴（0按列查找，1按行查找，默认0）
    #         skipna: 是否跳过缺失值（默认True）
    #         numeric_only: 是否仅查找数值列（默认False）

    #     Returns:
    #         IndSeries: 最小值索引位置

    #     Examples:
    #         >>> df = IndFrame({'A': [1, 5, 3], 'B': [4, 2, 6]})
    #         >>> result = df.idxmin()
    #         >>> print(result)
    #         A    0
    #         B    1
    #         dtype: int64
    #     """
    #     ...

    # def idxmax(
    #     self, axis: Axis = 0, skipna: bool = True, numeric_only: bool = False
    # ) -> IndSeries:
    #     """## 查找最大值所在位置

    #     返回每行或每列最大值所在的索引位置。

    #     Args:
    #         axis: 查找轴（0按列查找，1按行查找，默认0）
    #         skipna: 是否跳过缺失值（默认True）
    #         numeric_only: 是否仅查找数值列（默认False）

    #     Returns:
    #         IndSeries: 最大值索引位置

    #     Examples:
    #         >>> df = IndFrame({'A': [1, 5, 3], 'B': [4, 2, 6]})
    #         >>> result = df.idxmax()
    #         >>> print(result)
    #         A    1
    #         B    2
    #         dtype: int64
    #     """
    #     ...

    # def mode(
    #     self, axis: Axis = 0, numeric_only: bool = False, dropna: bool = True
    # ) -> IndFrame:
    #     """## 计算众数

    #     计算每行或每列的众数（出现频率最高的值）。

    #     Args:
    #         axis: 计算轴（0按列计算，1按行计算，默认0）
    #         numeric_only: 是否仅计算数值列（默认False）
    #         dropna: 是否排除缺失值（默认True）

    #     Returns:
    #         IndFrame: 众数结果

    #     Example:
    #         >>> df = IndFrame({'A': [1, 2, 1], 'B': [3, 3, 4]})
    #         >>> result = df.mode()
    #         >>> print(result)
    #            A    B
    #         0  1  3.0
    #     """
    #     ...
    # quantile
    # to_timestamp
    # to_period

    def isin(self, values: pd.Series | pd.DataFrame | Sequence | Mapping, **kwargs) -> IndFrame:
        """## 判断DataFrame中的每个元素是否包含在指定值集合中

        - 返回与原始DataFrame相同形状的布尔值DataFrame。

        Args:
            values: 要检查的值集合，可以是：
                   - 可迭代对象（列表、元组等）
                   - Series（按索引匹配）
                   - DataFrame（按索引和列名匹配）
                   - 字典（键为列名，值为该列要检查的值列表）
            **kwargs: 框架扩展参数

        Returns:
            IndFrame: 与输入数据相同长度，存储布尔值结果

        Examples:
            >>> df = IndFrame({'A': [1, 2, 3], 'B': [4, 5, 6]})
            >>> result = df.isin([1, 4, 5])
            >>> print(result)
                   A      B
            0   True   True
            1  False   True
            2  False  False
        """
        ...  # noqa


class PandasSeries(BtNDFrame, pd.Series):
    """
    量化框架自定义的Series增强类，继承自pandas原生pd.Series
    核心功能：
    1. 重载 pandas 所有常用运算符（比较、算术、反向算术、原地算术），确保运算结果自动转为框架自定义的IndSeries类型
    2. 重写 pandas 核心数据处理方法（数值计算、缺失值填充、数据转换等），保持原生功能逻辑的同时，
       通过 self._pandas_object_method 或 inplace_values 适配框架内数据类型，兼容后续指标计算、可视化等扩展能力
    3. 支持 inplace 参数控制是否修改原对象，统一返回框架自定义的IndSeries类型（或None），适配量化回测的时序数据处理流程
    """
    ######################## Series ############################
    # ----------------------------------------------------------------------
    # dtype
    # dtypes
    # name
    # values
    # array
    # ops----------------------------------------------------------------------
    # ravel
    # view
    # indexers----------------------------------------------------------------------
    # axes
    # Unsorted----------------------------------------------------------------------
    # repeat

    def reset_index(
        self,
        level: IndexLabel | None = None,
        *,
        drop: bool = False,
        name: Hashable = lib.no_default,
        inplace: bool = False,
        allow_duplicates: bool = False,
        **kwargs
    ) -> IndFrame | IndSeries:
        """## 重置Series索引

        - 将索引重置为默认整数索引，原索引转为列。

        Args:
            level: 指定重置的索引层级（多层索引时使用，默认None重置所有）
            drop: 是否丢弃原索引（True丢弃，False保留为列，默认False）
            name: 重置后Series的名称（默认None）
            inplace: 是否修改原对象（True修改原对象，False返回新对象，默认False）
            allow_duplicates: 是否允许重复列名（默认False）
            **kwargs: 其他关键字参数

        Returns:
            IndFrame | IndSeries : drop=False时返回DataFrame，drop=True时返回Series

        Examples:
            >>> s = IndSeries([1, 2, 3], index=['a', 'b', 'c'])
            >>> result = s.reset_index()
            >>> print(result)
               index  0
            0     a  1
            1     b  2
            2     c  3
        """
        ...  # noqa
    # Rendering Methods----------------------------------------------------------------------
    # to_string
    # to_markdown
    # items
    # keys
    # to_dict

    def to_frame(self, name: Hashable = None, **kwargs) -> IndFrame:
        """## 将Series转换为DataFrame

        - 将Series转换为单列的DataFrame。

        Args:
            name: 新DataFrame的列名（默认None使用原Series名称）
            **kwargs: 其他关键字参数

        Returns:
            IndFrame: 转换后的DataFrame

        Examples:
            >>> s = IndSeries([1, 2, 3], name='values')
            >>> df = s.to_frame()
            >>> print(df)
               values
            0       1
            1       2
            2       3
        """
        ...  # noqa
    # groupby
    # Statistics, overridden ndarray methods-------------------------------------------------------
    # count
    # mode
    # unique
    # drop_duplicates

    def duplicated(self, keep: DropKeep = "first", **kwargs) -> IndSeries:
        """## 检测重复值

        - 标记Series中的重复值。

        Args:
            keep: 重复值标记策略（'first'标记第一个后的重复，'last'标记最后一个前的重复，False标记所有重复，默认'first'）
            **kwargs: 其他关键字参数

        Returns:
            IndSeries: 布尔Series，重复值为True

        Examples:
            >>> s = IndSeries([1, 2, 2, 3, 1])
            >>> result = s.duplicated()
            >>> print(result)
            0    False
            1    False
            2     True
            3    False
            4     True
            dtype: bool
        """
        ...  # noqa
    # idxmin
    # idxmax

    def round(self, decimals: int = 0, *args, **kwargs) -> IndSeries:
        """## 对Series值进行四舍五入

        - 将Series中的数值四舍五入到指定小数位数。

        Args:
            decimals: 小数位数（默认0，即取整）
            *args: 位置参数
            **kwargs: 关键字参数

        Returns:
            IndSeries: 四舍五入后的Series

        Examples:
            >>> s = IndSeries([1.234, 2.567, 3.891])
            >>> result = s.round(2)
            >>> print(result)
            0    1.23
            1    2.57
            2    3.89
            dtype: float64
        """
        ...  # noqa
    # quantile
    # corr
    # cov

    def diff(self, periods: int = 1) -> IndSeries:
        """## 计算元素之间的差值

        - 计算Series中元素与前一个元素的差值，常用于计算时序数据的变化量。

        Args:
            periods: 差值计算的间隔周期（默认1，即相邻元素差值）

        Returns:
            IndSeries: 差值计算结果

        Examples:
            >>> s = IndSeries([10, 15, 13, 18])
            >>> result = s.diff()
            >>> print(result)
            0    NaN
            1    5.0
            2   -2.0
            3    5.0
            dtype: float64
        """
        ...  # noqa
    # autocorr
    # dot
    # searchsorted
    # compare
    # combine
    # combine_first

    def update(self, other: pd.Series | Sequence | Mapping) -> None:
        """## 使用另一个Series的值更新当前Series

        - 使用other中的非空值替换当前Series的对应值，原地修改。

        Args:
            other: 用于更新的数据（Series、序列或映射）

        Returns:
            None: 原地修改，无返回值

        Examples:
            >>> s1 = IndSeries([1, 2, 3, 4])
            >>> s2 = pd.Series([10, 20], index=[1, 2])
            >>> s1.update(s2)
            >>> print(s1)
            0     1
            1    10
            2    20
            3     4
            dtype: int64
        """
        ...  # noqa

    def sort_values(
        self,
        *,
        axis: Axis = 0,
        ascending: bool | Sequence[bool] = True,
        inplace: bool = False,
        kind: SortKind = "quicksort",
        na_position: NaPosition = "last",
        ignore_index: bool = False,
        key: ValueKeyFunc | None = None,
    ) -> IndSeries | None:
        """## 按值排序Series

        - 对Series的值进行排序，支持升序降序和缺失值位置控制。

        Args:
            axis: 排序轴（Series固定为0）
            ascending: 是否升序排序（True升序，False降序，默认True）
            inplace: 是否修改原对象（True修改原对象，False返回新对象，默认False）
            kind: 排序算法（'quicksort'快速排序，'mergesort'归并排序，'heapsort'堆排序，默认'quicksort'）
            na_position: 缺失值位置（'first'放在开头，'last'放在末尾，默认'last'）
            ignore_index: 是否重置索引（True重置为0-based索引，默认False）
            key: 排序前应用于值的函数（默认None）

        Returns:
            IndSeries | None: inplace=False时返回排序后的新对象，否则返回None

        Examples:
            >>> s = IndSeries([3, 1, 4, 2])
            >>> result = s.sort_values()
            >>> print(result)
            1    1
            3    2
            0    3
            2    4
            dtype: int64
        """
        ...  # noqa

    def sort_index(
        self,
        *,
        axis: Axis = 0,
        level: IndexLabel | None = None,
        ascending: bool | Sequence[bool] = True,
        inplace: bool = False,
        kind: SortKind = "quicksort",
        na_position: NaPosition = "last",
        sort_remaining: bool = True,
        ignore_index: bool = False,
        key: IndexKeyFunc | None = None,
    ) -> IndSeries | None:
        """## 按索引排序Series

        - 对Series的索引进行排序，支持多层索引排序。

        Args:
            axis: 排序轴（Series固定为0）
            level: 多层索引时指定排序层级（默认None）
            ascending: 是否升序排序（默认True）
            inplace: 是否修改原对象（默认False）
            kind: 排序算法（默认'quicksort'）
            na_position: 缺失值位置（默认'last'）
            sort_remaining: 多层索引时是否排序剩余层级（默认True）
            ignore_index: 是否重置索引（默认False）
            key: 排序前应用于索引的函数（默认None）

        Returns:
            IndSeries | None: inplace=False时返回排序后的新对象，否则返回None

        Examples:
            >>> s = IndSeries([1, 2, 3], index=['c', 'a', 'b'])
            >>> result = s.sort_index()
            >>> print(result)
            a    2
            b    3
            c    1
            dtype: int64
        """
        ...  # noqa

    def argsort(
        self,
        axis: Axis = 0,
        kind: SortKind = "quicksort",
        order: None = None,
        stable: None = None,
    ) -> IndSeries:
        """## 返回排序后的索引位置

        - 返回将Series值排序后的索引位置数组。

        Args:
            axis: 排序轴（Series固定为0）
            kind: 排序算法（默认'quicksort'）
            order: 保留参数（默认None）
            stable: 是否使用稳定排序（默认None）

        Returns:
            IndSeries: 排序后的索引位置

        Examples:
            >>> s = IndSeries([30, 10, 20])
            >>> result = s.argsort()
            >>> print(result)
            1    1
            2    2
            0    0
            dtype: int64
        """
        ...  # noqa
    # nlargest
    # nsmallest
    # swaplevel
    # reorder_levels
    # explode
    # unstack
    # function application----------------------------------------------------------------

    def map(
        self,
        arg: Callable | Mapping | pd.Series | None = None,
        na_action: Literal["ignore"] | None = None,
        engine: Callable | None = None,
        **kwargs,
    ) -> IndSeries:
        """## 映射Series值

        - 根据映射函数、字典或Series替换Series中的值。

        Args:
            arg: 映射关系（函数、字典或Series）
            na_action: 对缺失值的处理（'ignore'忽略缺失值，默认None）
            engine: 执行引擎（如numba.jit，默认None）

        Returns:
            IndSeries: 映射后的Series

        Examples:
            >>> s = IndSeries(['a', 'b', 'c'])
            >>> result = s.map({'a': 1, 'b': 2, 'c': 3})
            >>> print(result)
            0    1
            1    2
            2    3
            dtype: int64
        """
        ...  # noqa
    # aggregate
    # agg
    # transform

    def apply(
        self,
        func: AggFuncType,
        args: tuple[Any, ...] = (),
        *,
        by_row: Literal[False, "compat"] = "compat",
        **kwargs,
    ) -> IndFrame | IndSeries:
        """## 对Series应用函数

        - 将函数应用于Series的每个元素，支持复杂的数据转换。

        Args:
            func: 应用的函数
            args: 传递给函数的额外位置参数
            by_row: 逐行应用模式（默认'compat'）
            **kwargs: 传递给函数的额外关键字参数

        Returns:
            IndFrame | IndSeries: 函数应用结果

        Examples:
            >>> s = IndSeries([1, 2, 3])
            >>> result = s.apply(lambda x: x * 2)
            >>> print(result)
            0    2
            1    4
            2    6
            dtype: int64
        """
        ...  # noqa

    # rename
    # set_axis
    # reindex
    # rename_axis
    # drop
    # pop
    # info
    # memory_usage
    def isin(self, values) -> IndSeries:
        """## 检查Series值是否在给定集合中

        - 返回布尔Series，表示每个元素是否在给定的值集合中。

        Args:
            values: 要检查的值集合（列表、元组、Series等）

        Returns:
            IndSeries: 布尔Series，存在为True

        Examples:
            >>> s = IndSeries([1, 2, 3, 4, 5])
            >>> result = s.isin([2, 4])
            >>> print(result)
            0    False
            1     True
            2    False
            3     True
            4    False
            dtype: bool
        """
        ...  # noqa

    def between(
        self,
        left,
        right,
        inclusive: Literal["both", "neither", "left", "right"] = "both",
    ) -> IndSeries:
        """## 检查值是否在给定范围内

        - 返回布尔Series，表示每个元素是否在指定的左右边界范围内。

        Args:
            left: 左边界值
            right: 右边界值
            inclusive: 边界包含方式（'both'包含两边，'neither'不包含，'left'只包含左，'right'只包含右，默认'both'）

        Returns:
            IndSeries: 布尔Series，在范围内为True

        Examples:
            >>> s = IndSeries([1, 2, 3, 4, 5])
            >>> result = s.between(2, 4)
            >>> print(result)
            0    False
            1     True
            2     True
            3     True
            4    False
            dtype: bool
        """
        ...  # noqa

    def case_when(
        self,
        caselist: list[
            tuple[
                ArrayLike | Callable[[pd.Series],
                                     pd.Series | np.ndarray | Sequence[bool]],
                ArrayLike | Scalar | Callable[[
                    pd.Series], pd.Series | np.ndarray],
            ],
        ],
    ) -> IndSeries:
        """## 多条件值替换

        - 根据条件列表进行多分支的值替换，类似于SQL的CASE WHEN语句。

        Args:
            caselist: 条件-值对列表，每个元组包含（条件，替换值）

        Returns:
            IndSeries: 替换后的Series

        Examples:
            >>> s = IndSeries([1, 2, 3, 4, 5])
            >>> result = s.case_when([
            ... # noqa     (s < 2, 'low'),
            ... # noqa     (s < 4, 'medium'), 
            ... # noqa     (s >= 4, 'high')
            ... # noqa ])
            >>> print(result)
            0      low
            1   medium
            2   medium
            3     high
            4     high
            dtype: object
        """
        ...  # noqa

    def isna(self) -> IndSeries:
        """## 检测缺失值

        - 返回布尔Series，标记所有缺失值（NaN、NaT、None等）。

        Returns:
            IndSeries: 布尔Series，缺失值为True

        Examples:
            >>> s = IndSeries([1, np.nan, 3, None])
            >>> result = s.isna()
            >>> print(result)
            0    False
            1     True
            2    False
            3     True
            dtype: bool
        """
        ...  # noqa

    def isnull(self) -> IndSeries:
        """## 检测空值（isna的别名）

        - 与isna功能相同，检测Series中的缺失值。

        Returns:
            IndSeries: 布尔Series，空值为True

        Examples:
            >>> s = IndSeries([1, np.nan, 3, None])
            >>> result = s.isnull()
            >>> print(result)
            0    False
            1     True
            2    False
            3     True
            dtype: bool
        """
        ...  # noqa

    def notna(self) -> IndSeries:
        """## 检测非缺失值

        - 返回布尔Series，标记所有非缺失值。

        Returns:
            IndSeries: 布尔Series，非缺失值为True

        Examples:
            >>> s = IndSeries([1, np.nan, 3, None])
            >>> result = s.notna()
            >>> print(result)
            0     True
            1    False
            2     True
            3    False
            dtype: bool
        """
        ...  # noqa

    def notnull(self) -> IndSeries:
        """## 检测非空值（notna的别名）

        - 与notna功能相同，检测Series中的非缺失值。

        Returns:
            IndSeries: 布尔Series，非空值为True

        Examples:
            >>> s = IndSeries([1, np.nan, 3, None])
            >>> result = s.notnull()
            >>> print(result)
            0     True
            1    False
            2     True
            3    False
            dtype: bool
        """
        ...  # noqa
    # dropna
    # Time IndSeries-oriented methods---------------------------------------------------------------
    # to_timestamp
    # to_period
    # index
    # str = CachedAccessor("str", StringMethods)
    # dt = CachedAccessor("dt", CombinedDatetimelikeProperties)
    # cat = CachedAccessor("cat", CategoricalAccessor)
    # plot = CachedAccessor("plot", pandas.plotting.PlotAccessor)
    # sparse = CachedAccessor("sparse", SparseAccessor)
    # struct = CachedAccessor("struct", StructAccessor)
    # list = CachedAccessor("list", ListAccessor)
    # ----------------------------------------------------------------------
    # Add plotting methods to Series
    # hist = pandas.plotting.hist_IndSeries
    # Reductions-----------------------------------------------------------------
    # any
    # all
    # min
    # max
    # sum
    # prod
    # mean
    # median
    # sem
    # var
    # std
    # skew
    # kurt
    # kurtosis = kurt
    # product = prod

    def cummin(self, axis: Axis | None = None, skipna: bool = True, *args, **kwargs) -> IndSeries:
        """## 计算累积最小值

        - 返回Series的累积最小值。

        Args:
            axis: 计算轴（Series固定为0）
            skipna: 是否跳过缺失值（默认True）
            *args: 位置参数
            **kwargs: 关键字参数

        Returns:
            IndSeries: 累积最小值序列

        Examples:
            >>> s = IndSeries([3, 1, 4, 2])
            >>> result = s.cummin()
            >>> print(result)
            0    3
            1    1
            2    1
            3    1
            dtype: int64
        """
        ...  # noqa

    def cummax(self, axis: Axis | None = None, skipna: bool = True, *args, **kwargs) -> IndSeries:
        """## 计算累积最大值

        - 返回Series的累积最大值。

        Args:
            axis: 计算轴（Series固定为0）
            skipna: 是否跳过缺失值（默认True）
            *args: 位置参数
            **kwargs: 关键字参数

        Returns:
            IndSeries: 累积最大值序列

        Examples:
            >>> s = IndSeries([3, 1, 4, 2])
            >>> result = s.cummax()
            >>> print(result)
            0    3
            1    3
            2    4
            3    4
            dtype: int64
        """
        ...  # noqa

    def cumsum(self, axis: Axis | None = None, skipna: bool = True, *args, **kwargs) -> IndSeries:
        """## 计算累积和

        - 返回Series的累积求和。

        Args:
            axis: 计算轴（Series固定为0）
            skipna: 是否跳过缺失值（默认True）
            *args: 位置参数
            **kwargs: 关键字参数

        Returns:
            IndSeries: 累积和序列

        Examples:
            >>> s = IndSeries([1, 2, 3, 4])
            >>> result = s.cumsum()
            >>> print(result)
            0     1
            1     3
            2     6
            3    10
            dtype: int64
        """
        ...  # noqa

    def cumprod(self, axis: Axis | None = None, skipna: bool = True, *args, **kwargs) -> IndSeries:
        """## 计算累积乘积

        - 返回Series的累积乘积。

        Args:
            axis: 计算轴（Series固定为0）
            skipna: 是否跳过缺失值（默认True）
            *args: 位置参数
            **kwargs: 关键字参数

        Returns:
            IndSeries: 累积乘积序列

        Examples:
            >>> s = IndSeries([1, 2, 3, 4])
            >>> result = s.cumprod()
            >>> print(result)
            0     1
            1     2
            2     6
            3    24
            dtype: int64
        """
        ...  # noqa

    # def shift(
    #         self,
    #         periods: int | Sequence[int] = 1,
    #         freq: Frequency | None = None,
    #         axis: Axis = 0,
    #         fill_value: Hashable = None,
    #         suffix: str | None = None,
    #         **kwargs) -> IndSeries:
    #     """## 将IndSeries数据按指定步长移动

    #     - 常用于计算时序数据的滞后/超前值，支持时间频率移动。

    #     Args:
    #         periods: 移动步长（正数向下/向右移，负数向上/向左移，默认1）
    #         freq: 时间序列的频率（仅index为DatetimeIndex时有效，默认None）
    #         axis: 移动轴（0按行移动，1按列移动，默认0）
    #         fill_value: 移动后空值的填充值（默认None表示用NaN填充）
    #         suffix: 移动后列名后缀（默认None）
    #         **kwargs: 框架扩展参数

    #     Returns:
    #         IndSeries: 存储移动后的数据

    #     Examples:
    #         >>> df = IndSeries([10, 20, 30, 40])
    #         >>> result = df.shift(periods=1)
    #         >>> print(result)
    #         0    NaN
    #         1   10.0
    #         2   20.0
    #         3   30.0
    #     """
    #     ...


def get_pandas_explicit_methods(cls) -> set[str]:
    """
    ## 动态提取类显式定义的公共方法（非继承、非下划线开头、可调用、非属性）
    - 自动适配类新增的方法，无需手动维护列表
    """
    explicit_methods = set()

    # 遍历类自身定义的成员（__dict__ 仅包含类自己定义的，不包含继承的）
    for name in cls.__dict__:
        # 1. 排除以下划线开头的方法（私有/保护方法）
        if name.startswith('_'):
            continue

        # 2. 获取成员对象（可能是方法、属性、常量等）
        member = cls.__dict__[name]

        # 3. 排除属性（仅保留可调用的方法）
        if isinstance(member, property):
            continue

        # 4. 确保是可调用的方法（排除类变量、常量等）
        if callable(member):
            explicit_methods.add(name)

    return explicit_methods


# 用于转换为框架内指标
pandas_method = get_pandas_explicit_methods(PandasSeries) | get_pandas_explicit_methods(
    PandasDataFrame) | get_pandas_explicit_methods(BtNDFrame)
rolling_method = get_pandas_explicit_methods(Rolling)
ewm_method = get_pandas_explicit_methods(ExponentialMovingWindow)
expanding_method = get_pandas_explicit_methods(Expanding)

# ---------------------------------------------------------------- 信号（v1.3.7-73）
# 指标 / 策略里声明 `signals = {'rsi': Threshold(0, 1)}`；
# 技术分析插件据此给出 1（多）/ 0（中立）/ -1（空）。
# ★ 2026-11-24：改成**懒加载**（见 `__getattr__`），utils 不再顶层依赖 signals ✓
_LAZY_SIGNAL_NAMES = ('Compare', 'Custom', 'Osc', 'Signal', 'Threshold',
                      'Trend', 'evaluate_values', 'resolve_signal',
                      'signal_from_spec', 'spec_of', 'summarize')


# ======================================================================
# desk 多图布局（`DeskLayout` / `LayoutKey`）
# ======================================================================
# 实现在 `minibt/_parts/desk_layout.py`（utils 有行数上限 ✓），这里再导出：
from ._parts.desk_layout import (  # noqa: E402,F401
    DESK_LAYOUT_ATTR, DESK_LAYOUTS, DeskLayout, LayoutKey, desk_layout,
    desk_layout_for_count, resolve_desk_layout, strategy_desk_layout,
)
