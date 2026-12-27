"""选项 / 主题 / 画布参数解析（从 `minibt.utils` 拆出来的第 3 批 ✓）

**叶子模块**：只依赖标准库，不 import 任何 minibt 子模块 →
`utils → 本模块` 是向下依赖 ✓

| 名字 | 作用 |
| --- | --- |
| `Gui` | 图表引擎枚举（bokeh / pylightcharts / web / jupyter / desk） |
| `MinibtOptions` / `options` | 全局开关（`minibt.options`），含上下文管理器 |
| `resolve_theme*` / `theme_is_dark` | 主题优先级解析（`run(theme=)` > `self.theme` > `Config.theme`） |
| `resolve_y_margin` / `normalise_y_margin` / `DEFAULT_Y_MARGIN` | 价格轴上下留白 |
| `resolve_toolbox` / `resolve_grid` / `resolve_fullscreen` | 工具栏 / 网格 / 全屏 |

> `from minibt.utils import Gui, options, DEFAULT_Y_MARGIN …` **永远可用**（再导出）✓
"""
from __future__ import annotations

from contextlib import contextmanager
from enum import Enum
from typing import TYPE_CHECKING

import pandas as pd

from .checks import ispandasojb

if TYPE_CHECKING:                      # 只用于注解（避免 options → indicators 的静态依赖）
    from ..indicators.base import IndicatorsBase
from typing import Any, Literal, Optional, Union

__all__ = [
    'Gui',
    'MinibtOptions',
    'options',
    'DEFAULT_Y_MARGIN',
    'resolve_theme_detail',
    'resolve_theme',
    'theme_is_dark',
    'resolve_fullscreen',
    'resolve_grid',
    'resolve_indicator_recompute',
    'resolve_drawdown_plot',
    'resolve_watermark',
    'resolve_y_margin',
    'normalise_y_margin',
    'resolve_toolbox',
]


class Gui(str, Enum):
    """图表引擎。

    * ``Bokeh``：Bokeh 交互图（回测报告，本身也是网页）；
    * ``Pylightcharts``：原生 pylightcharts 窗口（回测/回放/实时）；
    * ``PylightchartsWeb``：pylightcharts 网页版（浏览器标签，实时用 SSE）；
    * ``Jupyter``：Jupyter 单元格内联（回测=``JupyterChart`` 静态快照；
      回放/实时=本地 SSE 服务 + ``IFrame`` 内嵌，持续刷新）；
    * ``Desk``：**minibt desk 行情终端**（``gui=Gui.Desk``）——
      指标 / 策略走「本地图表 → 加到图表」，回测 / 参数优化走 desk 的
      「策略回测 / 参数优化」页，``Bt(live=True)`` 走「实时图表 → 加到图表」
      （可同时开多个策略页 ✓）。
    """
    Bokeh = "bokeh"
    Pylightcharts = "pylightcharts"
    PylightchartsWeb = "pylightcharts_web"
    #: Jupyter 内联图（回测=静态快照；回放/实时=本地 SSE 服务 + iframe）
    Jupyter = "jupyter"
    #: minibt desk 行情终端（本地图表 / 实时图表 / 回测 / 参数优化 ✓）
    Desk = "desk"
    # 兼容旧名
    LightChart = "pylightcharts"  # noqa
    Browser = "pylightcharts_web"  # noqa

    def __str__(self) -> str:
        """``str(Gui.Bokeh)`` / ``f'{Gui.Bokeh}'`` → ``'bokeh'``。

        Python 3.11 起 ``str`` 枚举的默认 ``__str__`` 返回 ``'Gui.Bokeh'``，
        会让"把枚举直接当字符串用"的代码（比较、拼接、写进配置）莫名其妙地失效。
        """
        return self.value


class MinibtOptions:
    """## 全局配置类

    Attributes:
        set_conversion_mode: 设置转换模式
            - 'strict': 仅同长度转换（默认）
            - 'free': 全部转换
        set_data_patching: 是否启用数据二次替换/修补模式（默认：False）
            - True: 开启高频数据替换（适合next中二次处理，性能低）
            - False: 关闭自动替换（适合纯回测，性能高）

    Examples:
        >>> # 全局设置
        >>> minibt.options.set_conversion_mode = 'strict'
        >>> minibt.options.set_data_patching = False

        >>> # 使用上下文管理器临时设置
        >>> with minibt.options.context(set_conversion_mode='free', set_data_patching=True):
        ... # noqa     # 在此代码块内使用自由转换+数据修补模式
        ... # noqa     result = some_computation()
    """

    def __init__(self):
        self._conversion_mode = 'strict'
        # 新增：数据替换模式开关，默认开启以保持向后兼容
        self._data_patching = False

    @property
    def set_conversion_mode(self) -> str:
        """## 内置指标转换模式
        Attributes:
            set_conversion_mode: 设置转换模式
                - 'strict': 仅同长度转换（默认）
                - 'free': 全部转换

        Examples:
            >>> # 全局设置
            >>> minibt.options.set_conversion_mode = 'strict'
            >>> minibt.options.set_conversion_mode = 'free'

            >>> # 使用上下文管理器临时设置
            >>> with minibt.options.context(set_conversion_mode='free'):
            ... # noqa     # 在此代码块内使用自由转换模式
            ... # noqa     indicator = df.rolling(10).apply(custom_function)"""
        return self._conversion_mode

    @set_conversion_mode.setter
    def set_conversion_mode(self, value: str):
        if value in ['strict', 'free']:
            self._conversion_mode = value

    # -------------------- 调整后的核心代码 --------------------
    @property
    def set_data_patching(self) -> bool:
        """## 数据二次替换模式开关
        控制是否执行高频的 `update_values` / `update_replace` 操作。
        关闭此模式可显著提升回测性能，适合不需要在next中修改数据的场景。

        Attributes:
            set_data_patching: True/False（默认：False）

        Examples:
            >>> # 全局关闭数据替换，最大化回测速度
            >>> minibt.options.set_data_patching = False

            >>> # 临时开启以处理数据
            >>> with minibt.options.context(set_data_patching=True):
            ... # noqa     self.data.ma5 = self.data.close.sma(5)
        """
        return self._data_patching

    @set_data_patching.setter
    def set_data_patching(self, value: bool):
        self._data_patching = bool(value)

    def check_conversion_mode(self, data: pd.DataFrame | pd.Series, indicator: IndicatorsBase) -> bool:
        """## 判断是否应该将pandas对象转换为minibt指标

        Args:
            data: 计算结果对象
            indicator: 内置指标

        Returns:
            bool: 是否应该转换
        """
        if not ispandasojb(data):
            return False

        if self._conversion_mode == 'free':
            return True

        if not indicator.isindicator:
            return True

        return len(data) == indicator.V

    @contextmanager
    def context(self, **kwargs):
        """## 临时修改配置的上下文管理器（统一入口）
        兼容 set_conversion_mode 和 set_data_patching。

        Args:
            **kwargs: 要临时修改的配置项（如 set_conversion_mode='free'、set_data_patching=True）

        Examples:
            >>> with minibt.options.context(set_conversion_mode='free', set_data_patching=True):
            ... # noqa     # 临时同时开启自由转换和数据修补
            ... # noqa     result = some_computation()
        """
        original_settings: dict[str, Any] = {}
        # 映射外部set开头的属性名到内部私有变量名
        attr_mapping = {
            'set_conversion_mode': '_conversion_mode',
            'set_data_patching': '_data_patching'
        }

        for key, value in kwargs.items():
            if key in attr_mapping:
                internal_key = attr_mapping[key]
                original_settings[internal_key] = getattr(self, internal_key)
                setattr(self, internal_key, value)
            else:
                raise AttributeError(f"MinibtOptions 不支持配置项: '{key}'")

        try:
            yield
        finally:
            # 恢复原始配置
            for internal_key, value in original_settings.items():
                setattr(self, internal_key, value)

    # 保留原有别名以确保兼容性
    context_conversion_mode = context

    def reset(self):
        """## 重置所有配置为默认值"""
        self._conversion_mode = 'strict'
        self._data_patching = False

    def get_settings(self) -> dict:
        """## 获取当前所有配置

        Returns:
            dict: 当前配置字典
        """
        return {
            'set_conversion_mode': self._conversion_mode,
            'set_data_patching': self._data_patching
        }

    def __repr__(self) -> str:
        return (f"MinibtOptions(set_conversion_mode='{self._conversion_mode}', "
                f"set_data_patching={self._data_patching})")


# 全局选项实例
options = MinibtOptions()


def resolve_theme_detail(theme=None, black_style=None, strategy=None,
                         default: str = 'light') -> tuple[str, str]:
    """## 统一解析图表主题（同时告诉调用方**值来自哪里** ✓）

    优先级（高 → 低）：

    =========================  =============================================
    来源                        说明
    =========================  =============================================
    ``black_style=True/False``  旧参数（仅为了兼容老代码；新代码请用 ``theme``）
    ``theme='light'/'dark'``    ``Bt().run(theme=...)`` / ``bokeh_plot(theme=...)``
                                —— **临时覆盖**，只影响这一次出图
    ``self.theme``             策略里写的 ``self.theme = 'light'``
    ``config.theme``           ``Config(theme=...)`` —— **推荐**的长期设置
    ``default``                都没有 → ``'light'``
    =========================  =============================================

    Returns:
        ``(主题名, 来源说明)``，主题名只会是 ``'light'`` / ``'dark'``。

    注意：``Config(theme=...)`` 与 ``Bt().run(theme=...)`` **不冲突**——
    前者是策略的默认值，后者是本次运行的显式覆盖（类似函数参数覆盖默认值）。
    """
    if black_style is not None:
        return ('dark' if black_style else 'light'), 'black_style（旧参数）'
    if isinstance(theme, str) and theme.strip():
        return theme.strip().lower(), 'run(theme=...) / plot(theme=...)'
    if strategy is not None:
        # 策略里 `self.theme = ...` 会存到 `_chart_theme`（真实来源 ✓）
        try:
            explicit = (strategy.__dict__ or {}).get('_chart_theme')
        except Exception:                                    # noqa: BLE001
            explicit = None
        if isinstance(explicit, str) and explicit.strip():
            return explicit.strip().lower(), 'self.theme'
        value = getattr(strategy, 'theme', None)
        if isinstance(value, str) and value.strip():
            return value.strip().lower(), 'config.theme'
        value = getattr(getattr(strategy, 'config', None), 'theme', None)
        if isinstance(value, str) and value.strip():
            return value.strip().lower(), 'config.theme'
    return str(default or 'light').strip().lower(), '默认值'


def resolve_theme(theme=None, black_style=None, strategy=None,
                  default: str = 'light') -> str:
    """## 统一解析图表主题

    优先级：显式 ``black_style``（旧参数，兼容）> 显式 ``theme`` >
    ``strategy.theme``（策略里 ``self.theme`` / ``config.theme``）> ``default``。

    ``Config(theme=...)`` 是长期设置；``run(theme=...)`` 是本次运行的临时覆盖
    （两者不冲突，run 的显式值优先 ✓）。具体来源用
    :func:`resolve_theme_detail` 查看。

    返回 ``'dark'`` 或 ``'light'``。
    """
    return resolve_theme_detail(theme, black_style, strategy, default)[0]



def theme_is_dark(theme=None, black_style=None, strategy=None,
                  default: str = 'light') -> bool:
    """主题是否为深色（内部按 ``resolve_theme(...) == 'dark'`` 判断）。"""
    return resolve_theme(theme, black_style, strategy, default) == 'dark'


def resolve_fullscreen(strategy=None, jupyter: bool = False, default=None):
    """## 解析 bokeh 全屏开关

    ``config.bokeh_fullscreen`` 为 ``None``（未设置）时：Jupyter → False，浏览器 → True。
    """
    val = None
    if strategy is not None:
        val = getattr(getattr(strategy, 'config', None),
                      'bokeh_fullscreen', None)
    if val is None:
        val = default
    return (not jupyter) if val is None else bool(val)


def resolve_grid(strategy=None, default: bool = False) -> bool:
    """## 是否显示图表网格线（bokeh 与 pylightcharts 共用 ``config.grid``）。"""
    if strategy is not None:
        val = getattr(getattr(strategy, 'config', None), 'grid', None)
        if val is not None:
            return bool(val)
    return bool(default)


def resolve_indicator_recompute(strategy=None, default: bool = False) -> bool:
    """## 指标参数是否可重算（``config.indicator_recompute``，默认 **False**）

    False（默认）：pylightcharts 图例齿轮菜单**不显示**「参数」页，避免误改；
    True：显示「参数」页，确认后按新参数重算该指标并重画。

    把它做成开关是为了把“新功能”与现有行为分开：不开就是原来的图表，开了才有
    重算（重算依赖 ``tobtind`` 记录的原始调用，见 ``indicator_menu``）。
    """
    if strategy is not None:
        val = getattr(getattr(strategy, 'config', None), 'indicator_recompute',
                      None)
        if val is not None:
            return bool(val)
    return bool(default)


def resolve_drawdown_plot(strategy=None, default: bool = False) -> bool:
    """## 回测结果页是否显示「回撤」副图（``config.drawdown_plot``，默认 **False**）

    作用范围是 **pylightcharts** 生成的回测结果页（K 线 + 权益 + 回撤 + 盈亏）：

    * ``False``（默认）→ 不画回撤副图（用户反馈这个副图可有可无，省一格高度）；
    * ``True`` → 显示回撤副图（百分比双色带，与权益同一套画法）。

    覆盖方式：

    * 策略里写 ``self.config.drawdown_plot = True``（推荐）；
    * 直接调 ``BacktestPage(..., show_drawdown=True)``。

    bokeh 引擎的回测图本来就没有回撤副图，这个开关对它没有影响。
    """
    if strategy is not None:
        val = getattr(getattr(strategy, 'config', None), 'drawdown_plot', None)
        if val is not None:
            return bool(val)
    return bool(default)


def resolve_watermark(strategy=None, default: bool = True) -> bool:
    """## 是否给图表画水印（``config.watermark``，默认 **True**）

    取策略的 ``config.watermark``（策略里可写 ``self.config.watermark = False``
    覆盖），没配置时用 ``default``（True）。

    * ``True``：**每个合约用水印 = 自身名称**（等价于在策略里写
      ``self.data.watermark = f"{self.data.symbol}"``）；若策略里给某个 K 线
      显式设过 ``.watermark = '文本'``（或 ``WaterMark(...)``），那个合约用
      它的文本。
    * ``False``：全部合约都不画水印。
    """
    if strategy is not None:
        cfg = getattr(getattr(strategy, 'config', None), 'watermark', None)
        if cfg is not None:
            return bool(cfg)
    return bool(default)


DEFAULT_Y_MARGIN = 0.1


def resolve_y_margin(strategy=None, override=None, default=DEFAULT_Y_MARGIN):
    """## 价格轴上下留白（K 线图顶部/底部的空白）统一解析 ✓

    优先级：显式 ``override``（``run(y_margin=…)``，**临时**覆盖 ✓）>
    策略里 ``self.y_margin`` > ``Config.y_margin`` > ``default``（0.1）✓。

    返回值已归一成 ``(top, bottom)`` 比例（0~1）；全都不设就用默认值 ✓。
    对所有策略/合约（含回测结果页的各个 pane）统一生效 ✓。
    """
    if override is not None:
        return normalise_y_margin(override, default=default)
    if strategy is not None:
        # 策略里 `self.y_margin = ...` 会把值存进 __dict__ ✓
        explicit = getattr(strategy, '__dict__', {}).get('y_margin')
        if explicit is not None:
            return normalise_y_margin(explicit, default=default)
        cfg = getattr(getattr(strategy, 'config', None), 'y_margin', None)
        if cfg is not None:
            return normalise_y_margin(cfg, default=default)
    return normalise_y_margin(None, default=default)


def normalise_y_margin(value, default=DEFAULT_Y_MARGIN):
    """把价格轴上下余量归一成 ``(top, bottom)``（0..1）。

    接受单个数字（两边同值）或 ``(top, bottom)``，对应 lightweight-charts
    价格轴的 ``scaleMargins``（**面板高度**的比例）；上限 0.9（两边都拉满
    就没绘图区了）。

    ``None``（或不传）→ 用 ``default``（默认 :data:`DEFAULT_Y_MARGIN` = 0.03）；
    非法值也回退到 ``default``。
    """
    if value is None:
        value = default
    if value is None:
        return None
    if isinstance(value, (list, tuple)):
        items = list(value) or [None]
        top = items[0]
        bottom = items[1] if len(items) > 1 else items[0]
    else:
        top = bottom = value
    try:
        # 0.9 上限：两边都拉到 0.9 就没有绘图区了
        return (max(0.0, min(0.9, float(top))),
                max(0.0, min(0.9, float(bottom))))
    except (TypeError, ValueError):
        # 非法值：退回 default（通常就是 0.03），而不是不动
        if default is None or default == value:
            return None
        return normalise_y_margin(None, default=default)


def resolve_toolbox(strategy=None, default: bool = False) -> bool:
    """## 统一解析“初始化时是否显示工具/工具栏”

    优先级：策略里显式设过的 ``self.toolbox`` > ``config.toolbox`` > ``default``。
    bokeh（右侧工具栏）与 pylightcharts（画线工具）共用这一个开关。
    """
    if strategy is not None:
        # 策略里 `self.toolbox = True` 会把值存在 __dict__['_toolbox']
        explicit = strategy.__dict__.get('_toolbox')
        if explicit is not None:
            return bool(explicit)
        cfg = getattr(getattr(strategy, 'config', None), 'toolbox', None)
        if cfg is not None:
            return bool(cfg)
    return bool(default)
