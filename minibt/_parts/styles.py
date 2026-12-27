"""策略设置与交易样式（2.0 重构第 2 步 ✓，从 `minibt.utils` 拆出）

**运行时自洽**：`Config` / `TradeStyle` / `TradeMarkerStyle` 三个名字互相闭合
（`scripts/arch_frontier.py` 验证：额外依赖 = 无），只用到 `..constant` 里的
颜色与线型常量 ✓

| 名字 | 作用 |
| --- | --- |
| `Config` | 策略设置（资金 / 手续费 / 滑点 / 主题 / y_margin / 日志 / 回放…） |
| `TradeStyle` | 买卖点标记 + 入场→离场连线 |
| `TradeMarkerStyle` | 单个成交标记（色 / 图形 / 大小） |

> `from minibt.utils import Config, TradeStyle, TradeMarkerStyle`
> **永远可用**（再导出，同一对象）✓
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import time
from typing import Any, Literal, Optional, Union

from ..constant import Colors, LineDash, Markers

from .datasets import DataSetBase

__all__ = ['Config', 'TradeStyle', 'TradeMarkerStyle']


@dataclass
class Config:
    """## 策略设置

    >>> value: float = 1000_000.
        margin_rate: float = 0.05
        tick_commission: float = 0.
        percent_commission: float = 0.
        fixed_commission: float = 1.
        min_start_length: int = 0
        islog: bool = False
        isplot: bool = True
        clear_gap: bool = False
        data_segments: Union[float, int] = 1.
        slip_point = 0.
        print_account: bool = True
        key: str = 'datetime'
        start_time = None
        end_time = None
        time_segments: Union[time] = None
        profit_plot: bool = True
        click_policy: Literal["hide", "mute"] = "hide"
        take_time: bool = True
        on_close: bool = True
        equity_overlay: bool = False  # 回放：K 线主图叠加权益曲线
        capital_line: bool | dict = False   # 初始资金水平虚线（+色带）
        toolbox: bool = False               # 初始显示画图工具
        theme: str = 'light'                # 图表主题：'light'（默认）/ 'dark'
        # bokeh 全屏铺满：None=自动（Jupyter→False，浏览器→True）/ True / False
        bokeh_fullscreen: bool | None = None
        grid: bool = True                   # 是否显示图表网格线（bokeh 与 pylightcharts 共用）
        watermark: bool = True              # 是否给每个合约画水印（默认用合约名）
        tradestyle: TradeStyle | None = None  # 入场/离场连线样式（bokeh 与 pylightcharts 共用）
        drawdown_plot: bool = False           # 回测结果页是否显示「回撤」副图（默认 False）"""
    value: float = 1000_000.
    margin_rate: float = 0.05
    tick_commission: float = 0.
    percent_commission: float = 0.
    fixed_commission: float = 0.
    min_start_length: int = 0
    islog: bool = False
    islogorder: bool = False
    isplot: bool = True
    clear_gap: bool = False
    data_segments: float | int = 1.
    slip_point = 0.
    print_account: bool = True
    pprint: bool = False  # 旧版打印账户信息
    key: str = 'datetime'
    start_time = None
    end_time = None
    time_segments: time | None = None
    profit_plot: bool = True
    click_policy: Literal["hide", "mute"] = "hide"
    take_time: bool = False
    on_close: bool = True
    replay: bool = False
    performance: bool = False  # 是否显示性能评估面板
    # 成交量显示方式（策略绘图用）:
    #   'sub'     独立成交量副图（默认，与旧版行为一致）
    #   'overlay' 成交量叠加在**主图底部**（贴视口下沿，不影响价格 Y 轴范围）
    #   'both'    独立副图 + 主图叠加，两者都显示
    #   'none'    都不显示
    volume_mode: Literal['sub', 'overlay', 'both', 'none'] = 'overlay'
    log_to_file: bool = True  # 是否保存日志
    auto_clean_days: int = 15  # 清理日志的天数
    # 回放时在 K 线主图上叠加权益曲线（左刻度，右刻度仍是价格）
    equity_overlay: bool = False
    # 初始资金水平虚线：True 用默认样式；dict 可给色带的颜色/透明度
    # （`{'color': .., 'opacity': ..}`，或 fill_color/fill_alpha 写法）
    capital_line: bool | dict = False
    # 图表初始是否显示画图工具（等价于策略里 `self.toolbox = True`）
    toolbox: bool = False
    # 图表主题：'light'（浅色，默认）/ 'dark'（深色）。
    # 同时作用于 pylightcharts（``win.theme(...)``）与 bokeh 回测图（``black_style``）。
    # 也可在策略里写 ``self.theme = 'light'`` 覆盖（见 ``Strategy.theme``）。
    theme: str = 'light'
    # bokeh 回测图是否**全屏铺满**（默认 None = 自动）：
    #   None  → Jupyter 里 False（内联不方便铺满），浏览器打开 True；
    #   True  → 主图 : 副图 = 3 : 1，整页铺满视口，不出现纵向滚动条；
    #   False → 按各图固定高度排列，副图多时页面可纵向滚动。
    bokeh_fullscreen: bool | None = None
    # 是否显示图表网格线（默认 True，显示）；bokeh 与 pylightcharts 共用。
    grid: bool = True
    #: **价格轴上下留白**（K 线图顶部/底部的空白），只作用于 pylightcharts 引擎
    #: （bokeh 忽略它 ✗）。对应 lightweight-charts 的 ``scaleMargins``，
    #: 取值是**面板高度的比例**（0~1），不是像素 ✗：
    #:
    #: * ``None``（默认）→ 用 ``DEFAULT_Y_MARGIN``（**0.1**，上下各留 10%）✓
    #: * 单个数字（如 ``0.1``）→ 上下**同值**
    #: * ``(top, bottom)``（如 ``(0.1, 0.02)``）→ 上下**分别**设置
    #: * ``0.0`` → 铺满；``(0.2, 0.1)`` → 回到 lightweight-charts 原样
    #:
    #: 设了它 → 该策略的**所有合约**（含回测结果页里的各个副图 pane）统一生效 ✓；
    #: 也可在策略里写 ``self.y_margin = 0.08`` 覆盖 ✓；
    #: 上一次性的临时覆盖用 ``Bt().run(y_margin=…)`` ✓。
    y_margin: float | tuple | None = None
    # 是否给图表画水印（K 线背景的大字）。
    #   True （默认）→ **每个合约用自身的名称**（等价于在策略里写
    #                  ``self.data.watermark = f"{self.data.symbol}"``）；
    #                  策略里显式设过 ``self.data.watermark = '文本'`` 时用它的文本。
    #   False        → 所有合约都不画水印。
    # 策略里可写 ``self.config.watermark = False`` 覆盖（见 ``resolve_watermark``）。
    watermark: bool = True
    # 入场/离场连线（**真实成交**）的样式：四个方向的标记 + 连线线型。
    # None = 用内置默认（见 ``TradeStyle`` / ``resolve_tradestyle``）；bokeh 与
    # pylightcharts 两个引擎读的是同一份 `TradeStyle` ✓。
    tradestyle: TradeStyle | None = None
    # 指标参数重算（pylightcharts 图例齿轮菜单的「参数」页）
    #   True  → 齿轮菜单显示「参数」页，确认后按新参数**重算该指标并重画**
    #           （靠 `tobtind` 记录的原始调用元信息，见
    #           `minibt/strategy/indicator_menu.py`）；
    #   False（默认）→ 不显示「参数」页，避免误改。（视觉设置不受影响）
    indicator_recompute: bool = True
    # 多周期回放的**指标**精度（用户 2026-11-26）：
    #   True（默认）= 正在合成的大周期 K 线按当前累加值**重算**指标
    #                 （和实时图表一致；每根一次，做了 250ms 节流）
    #   False        = 只沿用全量预计算值（大周期收线才跳）
    replay_indicator_recompute: bool = True
    # 重算时只用最后多少根大周期 K 线（0 = 全量）：
    #   600 根对 MA/RSI/ATR 这类有限记忆指标完全等价，速度快很多；
    #   EMA / Wilder 这类无限记忆指标窗口内会有一点差异 → 想严格一致填 0
    replay_indicator_window: int = 600
    # 多周期 K 线的摆放（`ismain=True` 的那几条）—— 只作用于 pylightcharts：
    #   'grid'（默认）= **多格布局**：每条 ismain 的 K 线各占一格，
    #                   **2 格上下** / 3 格上 1 下 2 / 4 格 2×2
    #                   （用户 2026-11-26：多合约默认上下布局）
    #   'overlay'     = 叠加画在主图上（同一价格轴）
    #   'pane'        = 单独一块 pane，放在主图**上方**（要求 6 的严格版）
    multi_period_layout: Literal['grid', 'overlay', 'pane'] = 'grid'
    # 回测结果页（K 线 + 权益 + 回撤 + 盈亏）里的**回撤副图**是否显示：
    #   False（默认）→ 不画回撤副图（结果页 = K 线 + 权益 + 盈亏，少一个副图）；
    #   True         → 显示回撤副图（和权益同款的百分比双色带）。
    # 只作用于 **pylightcharts** 画出来的回测结果页（minibt 回测窗口 / 回放 /
    # desk 策略回测）；bokeh 引擎本来就不画回撤 ✗。
    # 策略里可写 ``self.config.drawdown_plot = True`` 覆盖（见 ``resolve_drawdown_plot``）。
    drawdown_plot: bool = False


    def validate(self) -> "Config":
        """校验关键配置字段（不合法时抛 ``ConfigError`` / 返回自身便于链式）✓"""
        from ..contracts.errors import ConfigError
        try:
            value = float(self.value)
        except (TypeError, ValueError):
            value = 0.0
        if not (value > 0):
            raise ConfigError(
                f'Config.value 必须为正数（当前 {self.value!r}）',
                hint='例如 Config(value=1_000_000)')
        try:
            margin = float(self.margin_rate)
        except (TypeError, ValueError):
            margin = -1.0
        if not (0 <= margin <= 1):
            raise ConfigError(
                f'Config.margin_rate 必须在 [0, 1]（当前 {self.margin_rate!r}）',
                hint='例如 Config(margin_rate=0.05)')
        if self.theme not in ('light', 'dark', 'system'):
            raise ConfigError(
                f'Config.theme 非法：{self.theme!r}',
                hint="可选 'light' / 'dark' / 'system'")
        if self.volume_mode not in ('sub', 'overlay', 'both', 'none'):
            raise ConfigError(
                f'Config.volume_mode 非法：{self.volume_mode!r}',
                hint="可选 'sub' / 'overlay' / 'both' / 'none'")
        if self.min_start_length is not None:
            try:
                if int(self.min_start_length) < 0:
                    raise ValueError
            except (TypeError, ValueError) as error:
                raise ConfigError(
                    f'Config.min_start_length 必须为非负整数（当前 {self.min_start_length!r}）',
                    hint='例如 Config(min_start_length=0)') from error
        return self

    def _get_commission(self) -> dict:
        """挑一种手续费配置（``percent > tick > fixed``，只看**显式 > 0** 的）。

        以前第一个分支是 ``percent_commission >= 0``，而它默认就是 ``0.0`` →
        永远命中该分支、且 ``dict.update()`` 返回 ``None`` → **Config 里设的
        tick/fixed 全被忽略**（手续费恒为 0）✗
        """
        for key in ('percent_commission', 'tick_commission',
                    'fixed_commission'):
            value = getattr(self, key, None)
            if isinstance(value, (int, float)) and value > 0:
                return {key: float(value)}
        return dict(fixed_commission=0.)  # noqa

    @property
    def logger_params_is_change(self) -> bool:
        return any([not self.log_to_file, self.auto_clean_days != 15])

    @property
    def logger_params(self) -> tuple:
        return self.log_to_file, self.auto_clean_days


@dataclass
class TradeMarkerStyle(DataSetBase):
    """## 单个交易标记（入场 / 离场）的样式：颜色 / 形状 / 大小。

    用于 :class:`TradeStyle` 的四个方向。`size` 的口径与 bokeh 的
    ``scatter(size=...)`` 一致（pylightcharts 侧会换算成自己的标记半径 ✓）。
    """
    color: str | Colors = Colors.tomato
    marker: str | Markers = Markers.triangle
    size: int | float = 12.



@dataclass
class TradeStyle(DataSetBase):
    """## 入场 / 离场连线样式（**真实成交**；bokeh 与 pylightcharts 共用）。

    写到策略的 ``config`` 里即可两个引擎一起生效::

        from minibt import (Colors, Markers, LineDash,
                            TradeStyle, TradeMarkerStyle)

        class MyStrategy(Strategy):
            def __init__(self):
                self.config.tradestyle = TradeStyle(
                    long_entry=TradeMarkerStyle(Colors.red, Markers.triangle, 12),
                    short_entry=TradeMarkerStyle(Colors.lime,
                                                 Markers.inverted_triangle, 12),
                    long_exit=TradeMarkerStyle(Colors.red, Markers.circle, 9),
                    short_exit=TradeMarkerStyle(Colors.lime, Markers.circle, 9),
                    line_color=Colors.blue, line_width=3,
                    line_dash=LineDash.dashed)

    只设其中一两个字段也可以（其余保持默认）::

        self.config.tradestyle = TradeStyle(line_color='orange')

    * ``long_entry`` / ``short_entry`` / ``long_exit`` / ``short_exit``：
      四个方向的 :class:`TradeMarkerStyle`
      （默认：多头入场红上三角、空头入场绿下三角、离场红/绿圆点）；
    * ``line_color``：入场→离场连线颜色；``None``（默认）= **跟随主题**
      （深色主题黄 / 浅色主题蓝，与 bokeh 一致）；
    * ``line_width`` / ``line_dash``：连线线宽 / 线型；
    * ``show=False``：关掉这组连线（等价于 ``Bt.run(trade_signal=False)``）。

    注意：标记 ``size`` 以 bokeh 口径为准；pylightcharts 用
    ``round(size * 0.8)`` 换算成自己的标记半径（默认 12 -> 10、9 -> 7，
    比指标信号大，容易分辨 ✓）。
    """
    long_entry: TradeMarkerStyle = field(
        default_factory=lambda: TradeMarkerStyle(
            '#e53935', Markers.triangle, 12.))
    short_entry: TradeMarkerStyle = field(
        default_factory=lambda: TradeMarkerStyle(
            '#26a69a', Markers.inverted_triangle, 12.))
    long_exit: TradeMarkerStyle = field(
        default_factory=lambda: TradeMarkerStyle('#e53935', Markers.circle, 9.))
    short_exit: TradeMarkerStyle = field(
        default_factory=lambda: TradeMarkerStyle('#26a69a', Markers.circle, 9.))
    line_color: str | Colors | None = None
    line_width: int | float = 3.
    line_dash: str | LineDash = LineDash.dashed
    show: bool = True
