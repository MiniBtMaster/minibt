"""**kand** 指标库（第三方库，**可选依赖** ✓）

* 入口：`kline.kand.<指标名>(...)`（前缀 `kand_`）
* 数据源：调用它的 IndFrame 自己（`prices`→`close`、`high/low/open/volume`）
* 共 **59 个指标**；不支持的成员在 `NON_KLINE_INDICATORS` 里（desk 不显示）
* 生成：`scripts/gen_ext_libs.py`（**别手改本文件** ✓）

安装：`py -3.12 -m pip install kand`
"""

from __future__ import annotations

from .base import tobtind
from ..signals import Compare, Threshold
from ..utils import Colors, LineDash, LineStyle
from ..utils import TYPE_CHECKING

if TYPE_CHECKING:
    from typing_ import *
    from .core import *

#: 全部指标名（`batch()` / 文档用 ✓）
_INDICATOR_NAMES = ('ad', 'adosc', 'adx', 'adxr', 'aroon', 'aroonosc', 'atr', 'bbands', 'bop', 'cci', 'cdl_doji', 'cdl_dragonfly_doji', 'cdl_gravestone_doji', 'cdl_hammer', 'cdl_inverted_hammer', 'cdl_long_shadow', 'cdl_marubozu', 'dema', 'dx', 'ecl', 'ema', 'macd', 'max', 'medprice', 'mfi', 'midpoint', 'midprice', 'min', 'minus_di', 'minus_dm', 'mom', 'natr', 'obv', 'plus_di', 'plus_dm', 'rma', 'roc', 'rocp', 'rocr', 'rocr100', 'rsi', 'sar', 'sma', 'stddev', 'stoch', 'sum', 'supertrend', 't3', 'tema', 'trange', 'trima', 'trix', 'typprice', 'var', 'vegas', 'vwap', 'wclprice', 'willr', 'wma')


class Kand:
    """## kand 指标库（59 个指标）

    - 全部 `@tobtind(lib="kand")`，数值由第三方库（Rust/C）计算；
    - 均线 / 通道类在主图，振荡类在副图；
    - `NON_KLINE_INDICATORS` 里的成员数据不全（订单流 / 市场宽度等）→ desk 不显示 ✓
    """
    _perfixes: str = "kand_"
    _df: IndFrame | IndSeries

    def __init__(self, data):
        self._df = data
    @tobtind(lib="kand", overlap=False, lines=['ad'])
    def ad(self, **kwargs) -> IndSeries:
        """`kand.ad`（1 条线）
---------
数据: close, high, low, volume"""
        ...
    @tobtind(lib="kand", overlap=False, lines=['adosc'])
    def adosc(self, fast_period: int = 12, slow_period: int = 26, **kwargs) -> IndSeries:
        """`kand.adosc`（1 条线）
---------
参数: `fast_period`=12, `slow_period`=26
数据: close, high, low, volume"""
        ...
    @tobtind(lib="kand", overlap=False, lines=['adx'])
    def adx(self, period: int = 14, **kwargs) -> IndSeries:
        """`kand.adx`（1 条线）
---------
参数: `period`=14
数据: close, high, low"""
        ...
    @tobtind(lib="kand", overlap=False, lines=['adxr'])
    def adxr(self, period: int = 14, **kwargs) -> IndSeries:
        """`kand.adxr`（1 条线）
---------
参数: `period`=14
数据: close, high, low"""
        ...
    @tobtind(lib="kand", overlap=False, lines=['aroon_up', 'aroon_down'])
    def aroon(self, period: int = 25, **kwargs) -> IndFrame:
        """`kand.aroon`（2 条线）
---------
参数: `period`=25
数据: high, low"""
        ...
    @tobtind(lib="kand", overlap=False, lines=['aroonosc'])
    def aroonosc(self, period: int = 25, **kwargs) -> IndSeries:
        """`kand.aroonosc`（1 条线）
---------
参数: `period`=25
数据: high, low"""
        ...
    @tobtind(lib="kand", overlap=False, lines=['atr'])
    def atr(self, period: int = 14, **kwargs) -> IndSeries:
        """`kand.atr`（1 条线）
---------
参数: `period`=14
数据: close, high, low"""
        ...
    @tobtind(lib="kand", overlap=True, lines=['upper', 'middle', 'lower'])
    def bbands(self, period: int = 20, dev_up: float = 2.0, dev_down: float = 2.0, **kwargs) -> IndFrame:
        """`kand.bbands`（3 条线）
---------
参数: `period`=20, `dev_up`=2.0, `dev_down`=2.0
数据: close"""
        ...
    @tobtind(lib="kand", overlap=False, lines=['bop'])
    def bop(self, **kwargs) -> IndSeries:
        """`kand.bop`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="kand", overlap=False, lines=['cci'])
    def cci(self, period: int = 20, **kwargs) -> IndSeries:
        """`kand.cci`（1 条线）
---------
参数: `period`=20
数据: close, high, low"""
        ...
    @tobtind(lib="kand", overlap=False, lines=['cdl_doji'])
    def cdl_doji(self, body_percent: float = 0.1, shadow_equal_percent: float = 0.1, **kwargs) -> IndSeries:
        """`kand.cdl_doji`（1 条线）
---------
参数: `body_percent`=0.1, `shadow_equal_percent`=0.1
数据: close, high, low, open"""
        ...
    @tobtind(lib="kand", overlap=False, lines=['cdl_dragonfly_doji'])
    def cdl_dragonfly_doji(self, body_percent: float = 0.1, **kwargs) -> IndSeries:
        """`kand.cdl_dragonfly_doji`（1 条线）
---------
参数: `body_percent`=0.1
数据: close, high, low, open"""
        ...
    @tobtind(lib="kand", overlap=False, lines=['cdl_gravestone_doji'])
    def cdl_gravestone_doji(self, body_percent: float = 0.1, **kwargs) -> IndSeries:
        """`kand.cdl_gravestone_doji`（1 条线）
---------
参数: `body_percent`=0.1
数据: close, high, low, open"""
        ...
    @tobtind(lib="kand", overlap=False, lines=['cdl_hammer'])
    def cdl_hammer(self, period: int = 14, factor: float = 0.5, **kwargs) -> IndSeries:
        """`kand.cdl_hammer`（1 条线）
---------
参数: `period`=14, `factor`=0.5
数据: close, high, low, open"""
        ...
    @tobtind(lib="kand", overlap=False, lines=['cdl_inverted_hammer'])
    def cdl_inverted_hammer(self, period: int = 14, factor: float = 0.5, **kwargs) -> IndSeries:
        """`kand.cdl_inverted_hammer`（1 条线）
---------
参数: `period`=14, `factor`=0.5
数据: close, high, low, open"""
        ...
    @tobtind(lib="kand", overlap=False, lines=['cdl_long_shadow'])
    def cdl_long_shadow(self, period: int = 14, shadow_factor: float = 2.0, **kwargs) -> IndSeries:
        """`kand.cdl_long_shadow`（1 条线）
---------
参数: `period`=14, `shadow_factor`=2.0
数据: close, high, low, open"""
        ...
    @tobtind(lib="kand", overlap=False, lines=['cdl_marubozu'])
    def cdl_marubozu(self, period: int = 14, shadow_percent: float = 0.1, **kwargs) -> IndSeries:
        """`kand.cdl_marubozu`（1 条线）
---------
参数: `period`=14, `shadow_percent`=0.1
数据: close, high, low, open"""
        ...
    @tobtind(lib="kand", overlap=True, lines=['dema'])
    def dema(self, period: int = 20, **kwargs) -> IndSeries:
        """`kand.dema`（1 条线）
---------
参数: `period`=20
数据: close"""
        ...
    @tobtind(lib="kand", overlap=False, lines=['dx'])
    def dx(self, period: int = 14, **kwargs) -> IndSeries:
        """`kand.dx`（1 条线）
---------
参数: `period`=14
数据: close, high, low"""
        ...
    @tobtind(lib="kand", overlap=True, lines=['ecl'])
    def ecl(self, **kwargs) -> IndSeries:
        """`kand.ecl`（1 条线）
---------
数据: close, high, low"""
        ...
    @tobtind(lib="kand", overlap=True, lines=['ema'])
    def ema(self, period: int = 20, k: float | None = None, **kwargs) -> IndSeries:
        """`kand.ema`（1 条线）
---------
参数: `period`=20, `k`=None
数据: close"""
        ...
    @tobtind(lib="kand", overlap=False, lines=['macd', 'signal', 'histogram'], linestyle={'histogram': LineStyle(line_dash=LineDash.vbar, vbar_base=0.0, vbar_up_color=Colors.bull_color, vbar_down_color=Colors.bear_color)})
    def macd(self, fast_period: int = 12, slow_period: int = 26, signal_period: int = 9, **kwargs) -> IndFrame:
        """`kand.macd`（3 条线）
---------
参数: `fast_period`=12, `slow_period`=26, `signal_period`=9
数据: close"""
        ...
    @tobtind(lib="kand", overlap=True, lines=['max'])
    def max(self, period: int = 14, **kwargs) -> IndSeries:
        """`kand.max`（1 条线）
---------
参数: `period`=14
数据: close"""
        ...
    @tobtind(lib="kand", overlap=True, lines=['medprice'])
    def medprice(self, **kwargs) -> IndSeries:
        """`kand.medprice`（1 条线）
---------
数据: high, low"""
        ...
    @tobtind(lib="kand", overlap=False, lines=['mfi'])
    def mfi(self, period: int = 14, **kwargs) -> IndSeries:
        """`kand.mfi`（1 条线）
---------
参数: `period`=14
数据: close, high, low, volume"""
        ...
    @tobtind(lib="kand", overlap=True, lines=['midpoint'])
    def midpoint(self, period: int = 20, **kwargs) -> IndSeries:
        """`kand.midpoint`（1 条线）
---------
参数: `period`=20
数据: close"""
        ...
    @tobtind(lib="kand", overlap=True, lines=['midprice'])
    def midprice(self, period: int = 20, **kwargs) -> IndSeries:
        """`kand.midprice`（1 条线）
---------
参数: `period`=20
数据: high, low"""
        ...
    @tobtind(lib="kand", overlap=True, lines=['min'])
    def min(self, period: int = 14, **kwargs) -> IndSeries:
        """`kand.min`（1 条线）
---------
参数: `period`=14
数据: close"""
        ...
    @tobtind(lib="kand", overlap=False, lines=['minus_di'])
    def minus_di(self, period: int = 14, **kwargs) -> IndSeries:
        """`kand.minus_di`（1 条线）
---------
参数: `period`=14
数据: close, high, low"""
        ...
    @tobtind(lib="kand", overlap=False, lines=['minus_dm'])
    def minus_dm(self, period: int = 14, **kwargs) -> IndSeries:
        """`kand.minus_dm`（1 条线）
---------
参数: `period`=14
数据: high, low"""
        ...
    @tobtind(lib="kand", overlap=False, lines=['mom'])
    def mom(self, period: int = 10, **kwargs) -> IndSeries:
        """`kand.mom`（1 条线）
---------
参数: `period`=10
数据: close"""
        ...
    @tobtind(lib="kand", overlap=False, lines=['natr'])
    def natr(self, period: int = 14, **kwargs) -> IndSeries:
        """`kand.natr`（1 条线）
---------
参数: `period`=14
数据: close, high, low"""
        ...
    @tobtind(lib="kand", overlap=False, lines=['obv'])
    def obv(self, **kwargs) -> IndSeries:
        """`kand.obv`（1 条线）
---------
数据: close, volume"""
        ...
    @tobtind(lib="kand", overlap=False, lines=['plus_di'])
    def plus_di(self, period: int = 14, **kwargs) -> IndSeries:
        """`kand.plus_di`（1 条线）
---------
参数: `period`=14
数据: close, high, low"""
        ...
    @tobtind(lib="kand", overlap=False, lines=['plus_dm'])
    def plus_dm(self, period: int = 14, **kwargs) -> IndSeries:
        """`kand.plus_dm`（1 条线）
---------
参数: `period`=14
数据: high, low"""
        ...
    @tobtind(lib="kand", overlap=True, lines=['rma'])
    def rma(self, period: int = 20, **kwargs) -> IndSeries:
        """`kand.rma`（1 条线）
---------
参数: `period`=20
数据: close"""
        ...
    @tobtind(lib="kand", overlap=False, lines=['roc'])
    def roc(self, period: int = 10, **kwargs) -> IndSeries:
        """`kand.roc`（1 条线）
---------
参数: `period`=10
数据: close"""
        ...
    @tobtind(lib="kand", overlap=False, lines=['rocp'])
    def rocp(self, period: int = 10, **kwargs) -> IndSeries:
        """`kand.rocp`（1 条线）
---------
参数: `period`=10
数据: close"""
        ...
    @tobtind(lib="kand", overlap=False, lines=['rocr'])
    def rocr(self, period: int = 10, **kwargs) -> IndSeries:
        """`kand.rocr`（1 条线）
---------
参数: `period`=10
数据: close"""
        ...
    @tobtind(lib="kand", overlap=False, lines=['rocr100'])
    def rocr100(self, period: int = 10, **kwargs) -> IndSeries:
        """`kand.rocr100`（1 条线）
---------
参数: `period`=10
数据: close"""
        ...
    @tobtind(lib="kand", overlap=False, lines=['rsi'])
    def rsi(self, period: int = 14, **kwargs) -> IndSeries:
        """`kand.rsi`（1 条线）
---------
参数: `period`=14
数据: close"""
        ...
    @tobtind(lib="kand", overlap=False, lines=['sar'])
    def sar(self, acceleration: float = 0.02, maximum: float = 0.2, **kwargs) -> IndSeries:
        """`kand.sar`（1 条线）
---------
参数: `acceleration`=0.02, `maximum`=0.2
数据: high, low"""
        ...
    @tobtind(lib="kand", overlap=True, lines=['sma'])
    def sma(self, period: int = 20, **kwargs) -> IndSeries:
        """`kand.sma`（1 条线）
---------
参数: `period`=20
数据: close"""
        ...
    @tobtind(lib="kand", overlap=False, lines=['stddev'])
    def stddev(self, period: int = 20, **kwargs) -> IndSeries:
        """`kand.stddev`（1 条线）
---------
参数: `period`=20
数据: close"""
        ...
    @tobtind(lib="kand", overlap=False, lines=['k', 'd'])
    def stoch(self, k_period: int = 14, k_slow_period: int = 3, d_period: int = 3, **kwargs) -> IndFrame:
        """`kand.stoch`（2 条线）
---------
参数: `k_period`=14, `k_slow_period`=3, `d_period`=3
数据: close, high, low"""
        ...
    @tobtind(lib="kand", overlap=False, lines=['sum'])
    def sum(self, period: int = 14, **kwargs) -> IndSeries:
        """`kand.sum`（1 条线）
---------
参数: `period`=14
数据: close"""
        ...
    @tobtind(lib="kand", overlap=True, lines=['trend', 'supertrend'])
    def supertrend(self, period: int = 14, multiplier: float = 3.0, **kwargs) -> IndFrame:
        """`kand.supertrend`（2 条线）
---------
参数: `period`=14, `multiplier`=3.0
数据: close, high, low"""
        ...
    @tobtind(lib="kand", overlap=True, lines=['t3'])
    def t3(self, period: int = 20, vfactor: float = 0.7, **kwargs) -> IndSeries:
        """`kand.t3`（1 条线）
---------
参数: `period`=20, `vfactor`=0.7
数据: close"""
        ...
    @tobtind(lib="kand", overlap=True, lines=['tema'])
    def tema(self, period: int = 20, **kwargs) -> IndSeries:
        """`kand.tema`（1 条线）
---------
参数: `period`=20
数据: close"""
        ...
    @tobtind(lib="kand", overlap=False, lines=['trange'])
    def trange(self, **kwargs) -> IndSeries:
        """`kand.trange`（1 条线）
---------
数据: close, high, low"""
        ...
    @tobtind(lib="kand", overlap=True, lines=['trima'])
    def trima(self, period: int = 20, **kwargs) -> IndSeries:
        """`kand.trima`（1 条线）
---------
参数: `period`=20
数据: close"""
        ...
    @tobtind(lib="kand", overlap=False, lines=['trix'])
    def trix(self, period: int = 10, **kwargs) -> IndSeries:
        """`kand.trix`（1 条线）
---------
参数: `period`=10
数据: close"""
        ...
    @tobtind(lib="kand", overlap=True, lines=['typprice'])
    def typprice(self, **kwargs) -> IndSeries:
        """`kand.typprice`（1 条线）
---------
数据: close, high, low"""
        ...
    @tobtind(lib="kand", overlap=False, lines=['var'])
    def var(self, period: int = 20, **kwargs) -> IndSeries:
        """`kand.var`（1 条线）
---------
参数: `period`=20
数据: close"""
        ...
    @tobtind(lib="kand", overlap=True, lines=['vegas'])
    def vegas(self, **kwargs) -> IndSeries:
        """`kand.vegas`（1 条线）
---------
数据: close"""
        ...
    @tobtind(lib="kand", overlap=True, lines=['vwap'])
    def vwap(self, **kwargs) -> IndSeries:
        """`kand.vwap`（1 条线）
---------
数据: close, high, low, volume"""
        ...
    @tobtind(lib="kand", overlap=True, lines=['wclprice'])
    def wclprice(self, **kwargs) -> IndSeries:
        """`kand.wclprice`（1 条线）
---------
数据: close, high, low"""
        ...
    @tobtind(lib="kand", overlap=False, lines=['willr'])
    def willr(self, period: int = 14, **kwargs) -> IndSeries:
        """`kand.willr`（1 条线）
---------
参数: `period`=14
数据: close, high, low"""
        ...
    @tobtind(lib="kand", overlap=True, lines=['wma'])
    def wma(self, period: int = 20, **kwargs) -> IndSeries:
        """`kand.wma`（1 条线）
---------
参数: `period`=20
数据: close"""
        ...
    #: 数据不全 / 不是指标 → desk 不显示（方法仍在）
    NON_KLINE_INDICATORS = ['cdl_doji', 'sar', 'vegas']
    #: 建议信号（目录 / 技术分析用；**想改就改这张表** ✓）
    SIGNALS = {
        'adx': {'adx': Compare(-2, 1, label='adx 高于前一根看多')},
        'adxr': {'adxr': Compare(-2, 1, label='adxr 高于前一根看多')},
        'aroon': {'aroon_up': Compare(-2, 1, label='aroon_up 高于前一根看多'), 'aroon_down': Compare(-2, 1, label='aroon_down 高于前一根看多')},
        'aroonosc': {'aroonosc': Compare(-2, 1, label='aroonosc 高于前一根看多')},
        'atr': {'atr': Compare(-2, 1, label='atr 高于前一根看多')},
        'bbands': {'upper': Compare(-2, 1, label='upper 高于前一根看多'), 'middle': Compare(-2, 1, label='middle 高于前一根看多'), 'lower': Compare(-2, 1, label='lower 高于前一根看多')},
        'cci': {'cci': Compare(-2, 1, label='cci 高于前一根看多')},
        'dx': {'dx': Compare(-2, 1, label='dx 高于前一根看多')},
        'ema': {'ema': Compare(-2, 1, label='ema 高于前一根看多')},
        'macd': {'macd': Compare(-2, 1, label='macd 高于前一根看多'), 'signal': Compare(-2, 1, label='signal 高于前一根看多'), 'histogram': Compare(-2, 1, label='histogram 高于前一根看多')},
        'mfi': {'mfi': Compare(-2, 1, label='mfi 高于前一根看多')},
        'mom': {'mom': Compare(-2, 1, label='mom 高于前一根看多')},
        'obv': {'obv': Compare(-2, 1, label='obv 高于前一根看多')},
        'rma': {'rma': Compare(-2, 1, label='rma 高于前一根看多')},
        'roc': {'roc': Compare(-2, 1, label='roc 高于前一根看多')},
        'rsi': {'rsi': Compare(-2, 1, label='rsi 高于前一根看多')},
        'sma': {'sma': Compare(-2, 1, label='sma 高于前一根看多')},
        'stoch': {'k': Compare(-2, 1, label='k 高于前一根看多'), 'd': Compare(-2, 1, label='d 高于前一根看多')},
        'supertrend': {'trend': Compare(-2, 1, label='trend 高于前一根看多'), 'supertrend': Compare(-2, 1, label='supertrend 高于前一根看多')},
        'trix': {'trix': Compare(-2, 1, label='trix 高于前一根看多')},
        'vwap': {'vwap': Compare(-2, 1, label='vwap 高于前一根看多')},
        'willr': {'willr': Compare(-2, 1, label='willr 高于前一根看多')},
        'wma': {'wma': Compare(-2, 1, label='wma 高于前一根看多')},
    }
