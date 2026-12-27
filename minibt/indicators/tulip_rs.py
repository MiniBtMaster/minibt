"""**tulip_rs** 指标库（第三方库，**可选依赖** ✓）

* 入口：`kline.tulip_rs.<指标名>(...)`（前缀 `tulip_`）
* 数据源：调用它的 IndFrame 自己（`prices`→`close`、`high/low/open/volume`）
* 共 **88 个指标**；不支持的成员在 `NON_KLINE_INDICATORS` 里（desk 不显示）
* 生成：`scripts/gen_ext_libs.py`（**别手改本文件** ✓）

安装：`py -3.12 -m pip install tulip_rs`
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
_INDICATOR_NAMES = ('AD', 'ADAPTIVEMSW', 'ADOSC', 'ADX', 'ADXR', 'AO', 'APO', 'AROON', 'AROONOSC', 'ATR', 'AVGPRICE', 'BBANDS', 'BOP', 'CCI', 'CHAIKINMF', 'CHANDELIEREXIT', 'CMO', 'CVI', 'DEMA', 'DI', 'DM', 'DONCHIANCHANNEL', 'DPO', 'DX', 'EF', 'ELDERRAY', 'EMA', 'EMV', 'FISHER', 'FOSC', 'HIGHPASS', 'HILBERTTRANSFORM', 'HMA', 'HOMODYNEDISCRIMINATOR', 'ICHIMOKU', 'INSTANTANEOUSTRENDLINE', 'KAMA', 'KELTNERCHANNEL', 'KVO', 'LINREG', 'MACD', 'MARKETFI', 'MASS', 'MAX', 'MD', 'MEDPRICE', 'MFI', 'MIN', 'MOM', 'MSW', 'NATR', 'NVI', 'OBV', 'PIVOTPOINT', 'PPO', 'PSAR', 'PVI', 'QSTICK', 'ROC', 'ROCR', 'ROOFINGFILTER', 'RSI', 'SMA', 'SMAENVELOPE', 'STDDEV', 'STOCH', 'STOCHRSI', 'SUPERSMOOTHER', 'SUPERTREND', 'TEMA', 'TR', 'TRIMA', 'TRIX', 'TRVI', 'TSF', 'TYPPRICE', 'VHF', 'VOLATILITY', 'VORTEX', 'VOSC', 'VWAP', 'VWMA', 'WAD', 'WCPRICE', 'WILDERS', 'WILLR', 'WMA', 'ZLEMA')


class TulipRS:
    """## tulip 指标库（88 个指标）

    - 全部 `@tobtind(lib="tulip")`，数值由第三方库（Rust/C）计算；
    - 均线 / 通道类在主图，振荡类在副图；
    - `NON_KLINE_INDICATORS` 里的成员数据不全（订单流 / 市场宽度等）→ desk 不显示 ✓
    """
    _perfixes: str = "tulip_"
    _df: IndFrame | IndSeries

    def __init__(self, data):
        self._df = data
    @tobtind(lib="tulip", overlap=False, lines=['ad'])
    def AD(self, **kwargs) -> IndSeries:
        """`tulip.AD`（1 条线）
---------
数据: close, high, low, volume"""
        ...
    @tobtind(lib="tulip", overlap=False, lines=['sine', 'lead_sine'])
    def ADAPTIVEMSW(self, **kwargs) -> IndFrame:
        """`tulip.ADAPTIVEMSW`（2 条线）
---------
数据: """
        ...
    @tobtind(lib="tulip", overlap=False, lines=['adosc'])
    def ADOSC(self, short_period: int = 12, long_period: int = 26, **kwargs) -> IndSeries:
        """`tulip.ADOSC`（1 条线）
---------
参数: `short_period`=12, `long_period`=26
数据: close, high, low, volume"""
        ...
    @tobtind(lib="tulip", overlap=False, lines=['adx'])
    def ADX(self, period: int = 14, **kwargs) -> IndSeries:
        """`tulip.ADX`（1 条线）
---------
参数: `period`=14
数据: close, high, low"""
        ...
    @tobtind(lib="tulip", overlap=False, lines=['adxr'])
    def ADXR(self, period: int = 14, **kwargs) -> IndSeries:
        """`tulip.ADXR`（1 条线）
---------
参数: `period`=14
数据: close, high, low"""
        ...
    @tobtind(lib="tulip", overlap=True, lines=['ao'])
    def AO(self, **kwargs) -> IndSeries:
        """`tulip.AO`（1 条线）
---------
数据: high, low"""
        ...
    @tobtind(lib="tulip", overlap=True, lines=['apo'])
    def APO(self, short_period: int = 12, long_period: int = 26, **kwargs) -> IndSeries:
        """`tulip.APO`（1 条线）
---------
参数: `short_period`=12, `long_period`=26
数据: close"""
        ...
    @tobtind(lib="tulip", overlap=False, lines=['aroon_down', 'aroon_up'])
    def AROON(self, period: int = 25, **kwargs) -> IndFrame:
        """`tulip.AROON`（2 条线）
---------
参数: `period`=25
数据: high, low"""
        ...
    @tobtind(lib="tulip", overlap=False, lines=['aroonosc'])
    def AROONOSC(self, period: int = 25, **kwargs) -> IndSeries:
        """`tulip.AROONOSC`（1 条线）
---------
参数: `period`=25
数据: high, low"""
        ...
    @tobtind(lib="tulip", overlap=False, lines=['atr'])
    def ATR(self, period: int = 14, **kwargs) -> IndSeries:
        """`tulip.ATR`（1 条线）
---------
参数: `period`=14
数据: close, high, low"""
        ...
    @tobtind(lib="tulip", overlap=True, lines=['avgprice'])
    def AVGPRICE(self, **kwargs) -> IndSeries:
        """`tulip.AVGPRICE`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="tulip", overlap=True, lines=['bbands_lower', 'bbands_middle', 'bbands_upper'])
    def BBANDS(self, period: int = 20, std_dev: int = 20, **kwargs) -> IndFrame:
        """`tulip.BBANDS`（3 条线）
---------
参数: `period`=20, `std_dev`=20
数据: """
        ...
    @tobtind(lib="tulip", overlap=False, lines=['bop'])
    def BOP(self, **kwargs) -> IndSeries:
        """`tulip.BOP`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="tulip", overlap=True, lines=['cci'])
    def CCI(self, period: int = 20, **kwargs) -> IndSeries:
        """`tulip.CCI`（1 条线）
---------
参数: `period`=20
数据: close, high, low"""
        ...
    @tobtind(lib="tulip", overlap=False, lines=['cmf'])
    def CHAIKINMF(self, period: int = 14, **kwargs) -> IndSeries:
        """`tulip.CHAIKINMF`（1 条线）
---------
参数: `period`=14
数据: close, high, low, volume"""
        ...
    @tobtind(lib="tulip", overlap=True, lines=['long', 'short'])
    def CHANDELIEREXIT(self, period: int = 14, step: int = 14, **kwargs) -> IndFrame:
        """`tulip.CHANDELIEREXIT`（2 条线）
---------
参数: `period`=14, `step`=14
数据: close, high, low"""
        ...
    @tobtind(lib="tulip", overlap=False, lines=['cmo'])
    def CMO(self, period: int = 14, **kwargs) -> IndSeries:
        """`tulip.CMO`（1 条线）
---------
参数: `period`=14
数据: """
        ...
    @tobtind(lib="tulip", overlap=False, lines=['cvi'])
    def CVI(self, period: int = 14, **kwargs) -> IndSeries:
        """`tulip.CVI`（1 条线）
---------
参数: `period`=14
数据: high, low"""
        ...
    @tobtind(lib="tulip", overlap=True, lines=['dema'])
    def DEMA(self, period: int = 20, **kwargs) -> IndSeries:
        """`tulip.DEMA`（1 条线）
---------
参数: `period`=20
数据: """
        ...
    @tobtind(lib="tulip", overlap=False, lines=['plus_di', 'minus_di'])
    def DI(self, period: int = 14, **kwargs) -> IndFrame:
        """`tulip.DI`（2 条线）
---------
参数: `period`=14
数据: close, high, low"""
        ...
    @tobtind(lib="tulip", overlap=False, lines=['plus_dm', 'minus_dm'])
    def DM(self, period: int = 14, **kwargs) -> IndFrame:
        """`tulip.DM`（2 条线）
---------
参数: `period`=14
数据: high, low"""
        ...
    @tobtind(lib="tulip", overlap=True, lines=['lower', 'middle', 'upper'])
    def DONCHIANCHANNEL(self, period: int = 14, **kwargs) -> IndFrame:
        """`tulip.DONCHIANCHANNEL`（3 条线）
---------
参数: `period`=14
数据: high, low"""
        ...
    @tobtind(lib="tulip", overlap=True, lines=['dpo'])
    def DPO(self, period: int = 14, **kwargs) -> IndSeries:
        """`tulip.DPO`（1 条线）
---------
参数: `period`=14
数据: """
        ...
    @tobtind(lib="tulip", overlap=False, lines=['dx'])
    def DX(self, period: int = 14, **kwargs) -> IndSeries:
        """`tulip.DX`（1 条线）
---------
参数: `period`=14
数据: close, high, low"""
        ...
    @tobtind(lib="tulip", overlap=False, lines=['ef'])
    def EF(self, period: int = 14, **kwargs) -> IndSeries:
        """`tulip.EF`（1 条线）
---------
参数: `period`=14
数据: """
        ...
    @tobtind(lib="tulip", overlap=True, lines=['bull', 'bear'])
    def ELDERRAY(self, period: int = 14, **kwargs) -> IndFrame:
        """`tulip.ELDERRAY`（2 条线）
---------
参数: `period`=14
数据: close, high, low"""
        ...
    @tobtind(lib="tulip", overlap=True, lines=['ema'])
    def EMA(self, period: int = 20, **kwargs) -> IndSeries:
        """`tulip.EMA`（1 条线）
---------
参数: `period`=20
数据: """
        ...
    @tobtind(lib="tulip", overlap=True, lines=['emv'])
    def EMV(self, **kwargs) -> IndSeries:
        """`tulip.EMV`（1 条线）
---------
数据: high, low, volume"""
        ...
    @tobtind(lib="tulip", overlap=False, lines=['fisher', 'fisher_signal'])
    def FISHER(self, period: int = 14, **kwargs) -> IndFrame:
        """`tulip.FISHER`（2 条线）
---------
参数: `period`=14
数据: high, low"""
        ...
    @tobtind(lib="tulip", overlap=True, lines=['fosc'])
    def FOSC(self, period: int = 14, **kwargs) -> IndSeries:
        """`tulip.FOSC`（1 条线）
---------
参数: `period`=14
数据: """
        ...
    @tobtind(lib="tulip", overlap=False, lines=['highpass'])
    def HIGHPASS(self, period: int = 14, **kwargs) -> IndSeries:
        """`tulip.HIGHPASS`（1 条线）
---------
参数: `period`=14
数据: """
        ...
    @tobtind(lib="tulip", overlap=False, lines=['in_phase', 'quadrature'])
    def HILBERTTRANSFORM(self, ss_period: int = 14, hp_period: int = 14, **kwargs) -> IndFrame:
        """`tulip.HILBERTTRANSFORM`（2 条线）
---------
参数: `ss_period`=14, `hp_period`=14
数据: """
        ...
    @tobtind(lib="tulip", overlap=True, lines=['hma'])
    def HMA(self, period: int = 14, **kwargs) -> IndSeries:
        """`tulip.HMA`（1 条线）
---------
参数: `period`=14
数据: """
        ...
    @tobtind(lib="tulip", overlap=False, lines=['dc_period'])
    def HOMODYNEDISCRIMINATOR(self, **kwargs) -> IndSeries:
        """`tulip.HOMODYNEDISCRIMINATOR`（1 条线）
---------
数据: """
        ...
    @tobtind(lib="tulip", overlap=True, lines=['conversion', 'base', 'leading_span_a', 'leading_span_b'])
    def ICHIMOKU(self, short_period: int = 12, long_period: int = 26, **kwargs) -> IndFrame:
        """`tulip.ICHIMOKU`（4 条线）
---------
参数: `short_period`=12, `long_period`=26
数据: close, high, low"""
        ...
    @tobtind(lib="tulip", overlap=True, lines=['trendline'])
    def INSTANTANEOUSTRENDLINE(self, **kwargs) -> IndSeries:
        """`tulip.INSTANTANEOUSTRENDLINE`（1 条线）
---------
数据: """
        ...
    @tobtind(lib="tulip", overlap=True, lines=['kama'])
    def KAMA(self, period: int = 14, **kwargs) -> IndSeries:
        """`tulip.KAMA`（1 条线）
---------
参数: `period`=14
数据: """
        ...
    @tobtind(lib="tulip", overlap=True, lines=['lower', 'middle', 'upper'])
    def KELTNERCHANNEL(self, period: int = 14, step: int = 14, **kwargs) -> IndFrame:
        """`tulip.KELTNERCHANNEL`（3 条线）
---------
参数: `period`=14, `step`=14
数据: close, high, low"""
        ...
    @tobtind(lib="tulip", overlap=False, lines=['kvo'])
    def KVO(self, short_period: int = 12, long_period: int = 26, **kwargs) -> IndSeries:
        """`tulip.KVO`（1 条线）
---------
参数: `short_period`=12, `long_period`=26
数据: close, high, low, volume"""
        ...
    @tobtind(lib="tulip", overlap=True, lines=['linreg'])
    def LINREG(self, period: int = 14, **kwargs) -> IndSeries:
        """`tulip.LINREG`（1 条线）
---------
参数: `period`=14
数据: """
        ...
    @tobtind(lib="tulip", overlap=True, lines=['macd_line', 'signal_line', 'histogram'], linestyle={'histogram': LineStyle(line_dash=LineDash.vbar, vbar_base=0.0, vbar_up_color=Colors.bull_color, vbar_down_color=Colors.bear_color)})
    def MACD(self, short_period: int = 12, long_period: int = 26, signal_period: int = 9, **kwargs) -> IndFrame:
        """`tulip.MACD`（3 条线）
---------
参数: `short_period`=12, `long_period`=26, `signal_period`=9
数据: """
        ...
    @tobtind(lib="tulip", overlap=False, lines=['marketfi'])
    def MARKETFI(self, **kwargs) -> IndSeries:
        """`tulip.MARKETFI`（1 条线）
---------
数据: high, low, volume"""
        ...
    @tobtind(lib="tulip", overlap=False, lines=['mass'])
    def MASS(self, period: int = 14, **kwargs) -> IndSeries:
        """`tulip.MASS`（1 条线）
---------
参数: `period`=14
数据: high, low"""
        ...
    @tobtind(lib="tulip", overlap=True, lines=['max'])
    def MAX(self, period: int = 14, **kwargs) -> IndSeries:
        """`tulip.MAX`（1 条线）
---------
参数: `period`=14
数据: """
        ...
    @tobtind(lib="tulip", overlap=False, lines=['md'])
    def MD(self, period: int = 14, **kwargs) -> IndSeries:
        """`tulip.MD`（1 条线）
---------
参数: `period`=14
数据: """
        ...
    @tobtind(lib="tulip", overlap=True, lines=['medprice'])
    def MEDPRICE(self, **kwargs) -> IndSeries:
        """`tulip.MEDPRICE`（1 条线）
---------
数据: high, low"""
        ...
    @tobtind(lib="tulip", overlap=True, lines=['mfi'])
    def MFI(self, period: int = 14, **kwargs) -> IndSeries:
        """`tulip.MFI`（1 条线）
---------
参数: `period`=14
数据: close, high, low, volume"""
        ...
    @tobtind(lib="tulip", overlap=True, lines=['min'])
    def MIN(self, period: int = 14, **kwargs) -> IndSeries:
        """`tulip.MIN`（1 条线）
---------
参数: `period`=14
数据: """
        ...
    @tobtind(lib="tulip", overlap=False, lines=['mom'])
    def MOM(self, period: int = 10, **kwargs) -> IndSeries:
        """`tulip.MOM`（1 条线）
---------
参数: `period`=10
数据: """
        ...
    @tobtind(lib="tulip", overlap=False, lines=['msw_sine', 'msw_lead'])
    def MSW(self, period: int = 14, **kwargs) -> IndFrame:
        """`tulip.MSW`（2 条线）
---------
参数: `period`=14
数据: """
        ...
    @tobtind(lib="tulip", overlap=False, lines=['natr'])
    def NATR(self, period: int = 14, **kwargs) -> IndSeries:
        """`tulip.NATR`（1 条线）
---------
参数: `period`=14
数据: close, high, low"""
        ...
    @tobtind(lib="tulip", overlap=False, lines=['nvi'])
    def NVI(self, **kwargs) -> IndSeries:
        """`tulip.NVI`（1 条线）
---------
数据: close, volume"""
        ...
    @tobtind(lib="tulip", overlap=False, lines=['obv'])
    def OBV(self, **kwargs) -> IndSeries:
        """`tulip.OBV`（1 条线）
---------
数据: close, volume"""
        ...
    @tobtind(lib="tulip", overlap=True, lines=['s3'])
    def PIVOTPOINT(self, period: int = 14, **kwargs) -> IndSeries:
        """`tulip.PIVOTPOINT`（1 条线）
---------
参数: `period`=14
数据: close, high, low"""
        ...
    @tobtind(lib="tulip", overlap=True, lines=['ppo'])
    def PPO(self, short_period: int = 12, long_period: int = 26, **kwargs) -> IndSeries:
        """`tulip.PPO`（1 条线）
---------
参数: `short_period`=12, `long_period`=26
数据: """
        ...
    @tobtind(lib="tulip", overlap=True, lines=['psar'])
    def PSAR(self, acceleration_factor: float = 0.02, max_acceleration_factor: int = 14, **kwargs) -> IndSeries:
        """`tulip.PSAR`（1 条线）
---------
参数: `acceleration_factor`=0.02, `max_acceleration_factor`=14
数据: high, low"""
        ...
    @tobtind(lib="tulip", overlap=False, lines=['pvi'])
    def PVI(self, **kwargs) -> IndSeries:
        """`tulip.PVI`（1 条线）
---------
数据: close, volume"""
        ...
    @tobtind(lib="tulip", overlap=False, lines=['qstick'])
    def QSTICK(self, period: int = 14, **kwargs) -> IndSeries:
        """`tulip.QSTICK`（1 条线）
---------
参数: `period`=14
数据: close, open"""
        ...
    @tobtind(lib="tulip", overlap=False, lines=['roc'])
    def ROC(self, period: int = 10, **kwargs) -> IndSeries:
        """`tulip.ROC`（1 条线）
---------
参数: `period`=10
数据: """
        ...
    @tobtind(lib="tulip", overlap=False, lines=['rocr'])
    def ROCR(self, period: int = 10, **kwargs) -> IndSeries:
        """`tulip.ROCR`（1 条线）
---------
参数: `period`=10
数据: """
        ...
    @tobtind(lib="tulip", overlap=False, lines=['roofing'])
    def ROOFINGFILTER(self, ss_period: int = 14, hp_period: int = 14, **kwargs) -> IndSeries:
        """`tulip.ROOFINGFILTER`（1 条线）
---------
参数: `ss_period`=14, `hp_period`=14
数据: """
        ...
    @tobtind(lib="tulip", overlap=False, lines=['rsi'])
    def RSI(self, period: int = 14, **kwargs) -> IndSeries:
        """`tulip.RSI`（1 条线）
---------
参数: `period`=14
数据: """
        ...
    @tobtind(lib="tulip", overlap=True, lines=['sma'])
    def SMA(self, period: int = 20, **kwargs) -> IndSeries:
        """`tulip.SMA`（1 条线）
---------
参数: `period`=20
数据: """
        ...
    @tobtind(lib="tulip", overlap=True, lines=['lower', 'middle', 'upper'])
    def SMAENVELOPE(self, period: int = 14, percentage: int = 14, **kwargs) -> IndFrame:
        """`tulip.SMAENVELOPE`（3 条线）
---------
参数: `period`=14, `percentage`=14
数据: """
        ...
    @tobtind(lib="tulip", overlap=True, lines=['stddev'])
    def STDDEV(self, period: int = 20, **kwargs) -> IndSeries:
        """`tulip.STDDEV`（1 条线）
---------
参数: `period`=20
数据: """
        ...
    @tobtind(lib="tulip", overlap=False, lines=['stoch_k', 'stoch_d'])
    def STOCH(self, k_period: int = 14, k_slow: int = 3, d_period: int = 3, **kwargs) -> IndFrame:
        """`tulip.STOCH`（2 条线）
---------
参数: `k_period`=14, `k_slow`=3, `d_period`=3
数据: close, high, low"""
        ...
    @tobtind(lib="tulip", overlap=False, lines=['stochrsi'])
    def STOCHRSI(self, period: int = 14, **kwargs) -> IndSeries:
        """`tulip.STOCHRSI`（1 条线）
---------
参数: `period`=14
数据: """
        ...
    @tobtind(lib="tulip", overlap=True, lines=['supersmoother'])
    def SUPERSMOOTHER(self, period: int = 14, **kwargs) -> IndSeries:
        """`tulip.SUPERSMOOTHER`（1 条线）
---------
参数: `period`=14
数据: """
        ...
    @tobtind(lib="tulip", overlap=True, lines=['supertrend'])
    def SUPERTREND(self, period: int = 14, step: int = 14, **kwargs) -> IndSeries:
        """`tulip.SUPERTREND`（1 条线）
---------
参数: `period`=14, `step`=14
数据: close, high, low"""
        ...
    @tobtind(lib="tulip", overlap=True, lines=['tema'])
    def TEMA(self, period: int = 20, **kwargs) -> IndSeries:
        """`tulip.TEMA`（1 条线）
---------
参数: `period`=20
数据: """
        ...
    @tobtind(lib="tulip", overlap=False, lines=['tr'])
    def TR(self, **kwargs) -> IndSeries:
        """`tulip.TR`（1 条线）
---------
数据: close, high, low"""
        ...
    @tobtind(lib="tulip", overlap=True, lines=['trima'])
    def TRIMA(self, period: int = 20, **kwargs) -> IndSeries:
        """`tulip.TRIMA`（1 条线）
---------
参数: `period`=20
数据: """
        ...
    @tobtind(lib="tulip", overlap=True, lines=['trix'])
    def TRIX(self, period: int = 10, **kwargs) -> IndSeries:
        """`tulip.TRIX`（1 条线）
---------
参数: `period`=10
数据: """
        ...
    @tobtind(lib="tulip", overlap=False, lines=['trvi'])
    def TRVI(self, period: int = 14, **kwargs) -> IndSeries:
        """`tulip.TRVI`（1 条线）
---------
参数: `period`=14
数据: close, high, low"""
        ...
    @tobtind(lib="tulip", overlap=True, lines=['tsf'])
    def TSF(self, period: int = 14, **kwargs) -> IndSeries:
        """`tulip.TSF`（1 条线）
---------
参数: `period`=14
数据: """
        ...
    @tobtind(lib="tulip", overlap=True, lines=['typprice'])
    def TYPPRICE(self, **kwargs) -> IndSeries:
        """`tulip.TYPPRICE`（1 条线）
---------
数据: close, high, low"""
        ...
    @tobtind(lib="tulip", overlap=False, lines=['vhf'])
    def VHF(self, period: int = 14, **kwargs) -> IndSeries:
        """`tulip.VHF`（1 条线）
---------
参数: `period`=14
数据: """
        ...
    @tobtind(lib="tulip", overlap=False, lines=['volatility'])
    def VOLATILITY(self, period: int = 14, **kwargs) -> IndSeries:
        """`tulip.VOLATILITY`（1 条线）
---------
参数: `period`=14
数据: """
        ...
    @tobtind(lib="tulip", overlap=False, lines=['vi_up', 'vi_down'])
    def VORTEX(self, period: int = 14, **kwargs) -> IndFrame:
        """`tulip.VORTEX`（2 条线）
---------
参数: `period`=14
数据: close, high, low"""
        ...
    @tobtind(lib="tulip", overlap=False, lines=['vosc'])
    def VOSC(self, short_period: int = 12, long_period: int = 26, **kwargs) -> IndSeries:
        """`tulip.VOSC`（1 条线）
---------
参数: `short_period`=12, `long_period`=26
数据: volume"""
        ...
    @tobtind(lib="tulip", overlap=True, lines=['vwap'])
    def VWAP(self, **kwargs) -> IndSeries:
        """`tulip.VWAP`（1 条线）
---------
数据: close, high, low, volume"""
        ...
    @tobtind(lib="tulip", overlap=True, lines=['vwma'])
    def VWMA(self, period: int = 14, **kwargs) -> IndSeries:
        """`tulip.VWMA`（1 条线）
---------
参数: `period`=14
数据: close, volume"""
        ...
    @tobtind(lib="tulip", overlap=False, lines=['wad'])
    def WAD(self, **kwargs) -> IndSeries:
        """`tulip.WAD`（1 条线）
---------
数据: close, high, low"""
        ...
    @tobtind(lib="tulip", overlap=True, lines=['wcprice'])
    def WCPRICE(self, **kwargs) -> IndSeries:
        """`tulip.WCPRICE`（1 条线）
---------
数据: close, high, low"""
        ...
    @tobtind(lib="tulip", overlap=True, lines=['wilders'])
    def WILDERS(self, period: int = 14, **kwargs) -> IndSeries:
        """`tulip.WILDERS`（1 条线）
---------
参数: `period`=14
数据: """
        ...
    @tobtind(lib="tulip", overlap=True, lines=['willr'])
    def WILLR(self, period: int = 14, **kwargs) -> IndSeries:
        """`tulip.WILLR`（1 条线）
---------
参数: `period`=14
数据: close, high, low"""
        ...
    @tobtind(lib="tulip", overlap=True, lines=['wma'])
    def WMA(self, period: int = 20, **kwargs) -> IndSeries:
        """`tulip.WMA`（1 条线）
---------
参数: `period`=20
数据: """
        ...
    @tobtind(lib="tulip", overlap=True, lines=['zlema'])
    def ZLEMA(self, period: int = 14, **kwargs) -> IndSeries:
        """`tulip.ZLEMA`（1 条线）
---------
参数: `period`=14
数据: """
        ...
    #: 数据不全 / 不是指标 → desk 不显示（方法仍在）
    NON_KLINE_INDICATORS = []
    #: 建议信号（目录 / 技术分析用；**想改就改这张表** ✓）
    SIGNALS = {
        'ADX': {'adx': Compare(-2, 1, label='adx 高于前一根看多')},
        'ADXR': {'adxr': Compare(-2, 1, label='adxr 高于前一根看多')},
        'AO': {'ao': Compare(-2, 1, label='ao 高于前一根看多')},
        'APO': {'apo': Compare(-2, 1, label='apo 高于前一根看多')},
        'ATR': {'atr': Compare(-2, 1, label='atr 高于前一根看多')},
        'CCI': {'cci': Compare(-2, 1, label='cci 高于前一根看多')},
        'CMO': {'cmo': Compare(-2, 1, label='cmo 高于前一根看多')},
        'DEMA': {'dema': Compare(-2, 1, label='dema 高于前一根看多')},
        'EMA': {'ema': Compare(-2, 1, label='ema 高于前一根看多')},
        'HMA': {'hma': Compare(-2, 1, label='hma 高于前一根看多')},
        'KAMA': {'kama': Compare(-2, 1, label='kama 高于前一根看多')},
        'MACD': {'macd_line': Compare(-2, 1, label='macd_line 高于前一根看多'), 'signal_line': Compare(-2, 1, label='signal_line 高于前一根看多'), 'histogram': Compare(-2, 1, label='histogram 高于前一根看多')},
        'MFI': {'mfi': Compare(-2, 1, label='mfi 高于前一根看多')},
        'OBV': {'obv': Compare(-2, 1, label='obv 高于前一根看多')},
        'PPO': {'ppo': Compare(-2, 1, label='ppo 高于前一根看多')},
        'ROC': {'roc': Compare(-2, 1, label='roc 高于前一根看多')},
        'RSI': {'rsi': Compare(-2, 1, label='rsi 高于前一根看多')},
        'SMA': {'sma': Compare(-2, 1, label='sma 高于前一根看多')},
        'TEMA': {'tema': Compare(-2, 1, label='tema 高于前一根看多')},
        'TRIMA': {'trima': Compare(-2, 1, label='trima 高于前一根看多')},
        'TRIX': {'trix': Compare(-2, 1, label='trix 高于前一根看多')},
        'VWAP': {'vwap': Compare(-2, 1, label='vwap 高于前一根看多')},
        'VWMA': {'vwma': Compare(-2, 1, label='vwma 高于前一根看多')},
        'WMA': {'wma': Compare(-2, 1, label='wma 高于前一根看多')},
    }
