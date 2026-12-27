"""**ferro_ta** 指标库（第三方库，**可选依赖** ✓）

* 入口：`kline.ferro.<指标名>(...)`（前缀 `ferro_`）
* 数据源：调用它的 IndFrame 自己（`prices`→`close`、`high/low/open/volume`）
* 共 **225 个指标**；不支持的成员在 `NON_KLINE_INDICATORS` 里（desk 不显示）
* 生成：`scripts/gen_ext_libs.py`（**别手改本文件** ✓）

安装：`py -3.12 -m pip install ferro_ta`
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
_INDICATOR_NAMES = ('AC', 'ACOS', 'AD', 'ADD', 'ADOSC', 'ADX', 'ADXR', 'ALLIGATOR', 'ALMA', 'AO', 'APO', 'AROON', 'AROONOSC', 'ASIN', 'ATAN', 'ATR', 'AVGPRICE', 'BBANDS', 'BBPERCENT', 'BBWIDTH', 'BETA', 'BOP', 'CCI', 'CDL2CROWS', 'CDL3BLACKCROWS', 'CDL3INSIDE', 'CDL3LINESTRIKE', 'CDL3OUTSIDE', 'CDL3STARSINSOUTH', 'CDL3WHITESOLDIERS', 'CDLABANDONEDBABY', 'CDLADVANCEBLOCK', 'CDLBELTHOLD', 'CDLBREAKAWAY', 'CDLCLOSINGMARUBOZU', 'CDLCONCEALBABYSWALL', 'CDLCOUNTERATTACK', 'CDLDARKCLOUDCOVER', 'CDLDOJI', 'CDLDOJISTAR', 'CDLDRAGONFLYDOJI', 'CDLENGULFING', 'CDLEVENINGDOJISTAR', 'CDLEVENINGSTAR', 'CDLGAPSIDESIDEWHITE', 'CDLGRAVESTONEDOJI', 'CDLHAMMER', 'CDLHANGINGMAN', 'CDLHARAMI', 'CDLHARAMICROSS', 'CDLHIGHWAVE', 'CDLHIKKAKE', 'CDLHIKKAKEMOD', 'CDLHOMINGPIGEON', 'CDLIDENTICAL3CROWS', 'CDLINNECK', 'CDLINVERTEDHAMMER', 'CDLKICKING', 'CDLKICKINGBYLENGTH', 'CDLLADDERBOTTOM', 'CDLLONGLEGGEDDOJI', 'CDLLONGLINE', 'CDLMARUBOZU', 'CDLMATCHINGLOW', 'CDLMATHOLD', 'CDLMORNINGDOJISTAR', 'CDLMORNINGSTAR', 'CDLONNECK', 'CDLPIERCING', 'CDLRICKSHAWMAN', 'CDLRISEFALL3METHODS', 'CDLSEPARATINGLINES', 'CDLSHOOTINGSTAR', 'CDLSHORTLINE', 'CDLSPINNINGTOP', 'CDLSTALLEDPATTERN', 'CDLSTICKSANDWICH', 'CDLTAKURI', 'CDLTASUKIGAP', 'CDLTHRUSTING', 'CDLTRISTAR', 'CDLUNIQUE3RIVER', 'CDLUPSIDEGAP2CROWS', 'CDLXSIDEGAP3METHODS', 'CEIL', 'CHAIKIN_VOL', 'CHANDELIER_EXIT', 'CHANDE_KROLL_STOP', 'CHANGE', 'CHO', 'CHOPPINESS_INDEX', 'CMF', 'CMO', 'COPPOCK', 'CORREL', 'COS', 'COSH', 'CROSS', 'CROSSOVER', 'CROSSUNDER', 'CRSI', 'DEMA', 'DIV', 'DMI', 'DONCHIAN', 'DPO', 'DX', 'ELDER_RAY', 'EMA', 'EMV', 'EXP', 'EXREM', 'FALLING', 'FISHER', 'FLIP', 'FLOOR', 'FORCE_INDEX', 'FRAMA', 'GATOR', 'HIGHEST', 'HISTORICAL_VOLATILITY', 'HT_DCPERIOD', 'HT_DCPHASE', 'HT_PHASOR', 'HT_SINE', 'HT_TRENDLINE', 'HT_TRENDMODE', 'HULL_MA', 'ICHIMOKU', 'KAMA', 'KELTNER_CHANNELS', 'KST', 'KVO', 'LINEARREG', 'LINEARREG_ANGLE', 'LINEARREG_INTERCEPT', 'LINEARREG_SLOPE', 'LN', 'LOG10', 'LOWEST', 'MA', 'MACD', 'MACDEXT', 'MACDFIX', 'MAMA', 'MASS', 'MAVP', 'MAX', 'MAXINDEX', 'MA_ENVELOPES', 'MCGINLEY', 'MEDIAN', 'MEDIAN_BANDS', 'MEDPRICE', 'MFI', 'MIDPOINT', 'MIDPRICE', 'MIN', 'MININDEX', 'MINUS_DI', 'MINUS_DM', 'MODE', 'MOM', 'MULT', 'NATR', 'NVI', 'NVI_WITH_EMA', 'OBV', 'OBV_SMOOTHED', 'PIVOT_POINTS', 'PLUS_DI', 'PLUS_DM', 'PO', 'PPO', 'PVI', 'PVI_WITH_SIGNAL', 'PVT', 'RISING', 'ROC', 'ROCP', 'ROCR', 'ROCR100', 'RSI', 'RVI', 'RVOL', 'RWI', 'SAR', 'SAREXT', 'SIN', 'SINH', 'SMA', 'SQRT', 'STARC', 'STC', 'STDDEV', 'STOCH', 'STOCHF', 'STOCHRSI', 'SUB', 'SUM', 'SUPERTREND', 'T3', 'TAN', 'TANH', 'TEMA', 'TRANGE', 'TRIMA', 'TRIX', 'TSF', 'TSI', 'TYPPRICE', 'ULCER_INDEX', 'ULTOSC', 'VAR', 'VIDYA', 'VOLOSC', 'VORTEX', 'VROC', 'VWAP', 'VWMA', 'WCLPRICE', 'WILLIAMS_FRACTALS', 'WILLR', 'WMA', 'ZLEMA')


class FerroTa:
    """## ferro 指标库（225 个指标）

    - 全部 `@tobtind(lib="ferro")`，数值由第三方库（Rust/C）计算；
    - 均线 / 通道类在主图，振荡类在副图；
    - `NON_KLINE_INDICATORS` 里的成员数据不全（订单流 / 市场宽度等）→ desk 不显示 ✓
    """
    _perfixes: str = "ferro_"
    _df: IndFrame | IndSeries

    def __init__(self, data):
        self._df = data
    @tobtind(lib="ferro", overlap=False, lines=['ac'])
    def AC(self, fastperiod: int = 5, slowperiod: int = 34, smoothperiod: int = 5, **kwargs) -> IndSeries:
        """`ferro.AC`（1 条线）
---------
参数: `fastperiod`=5, `slowperiod`=34, `smoothperiod`=5
数据: high, low"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['acos'])
    def ACOS(self, **kwargs) -> IndSeries:
        """`ferro.ACOS`（1 条线）
---------
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['ad'])
    def AD(self, **kwargs) -> IndSeries:
        """`ferro.AD`（1 条线）
---------
数据: close, high, low, volume"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['add'])
    def ADD(self, real1=None, **kwargs) -> IndSeries:
        """`ferro.ADD`（1 条线）
---------
参数: `real1`=None
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['adosc'])
    def ADOSC(self, fastperiod: int = 3, slowperiod: int = 10, **kwargs) -> IndSeries:
        """`ferro.ADOSC`（1 条线）
---------
参数: `fastperiod`=3, `slowperiod`=10
数据: close, high, low, volume"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['adx'])
    def ADX(self, timeperiod: int = 14, **kwargs) -> IndSeries:
        """`ferro.ADX`（1 条线）
---------
参数: `timeperiod`=14
数据: close, high, low"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['adxr'])
    def ADXR(self, timeperiod: int = 14, **kwargs) -> IndSeries:
        """`ferro.ADXR`（1 条线）
---------
参数: `timeperiod`=14
数据: close, high, low"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['alligator_1', 'alligator_2', 'alligator_3'])
    def ALLIGATOR(self, jaw_period: int = 13, jaw_shift: int = 8, teeth_period: int = 8, teeth_shift: int = 5, lips_period: int = 5, lips_shift: int = 3, **kwargs) -> IndFrame:
        """`ferro.ALLIGATOR`（3 条线）
---------
参数: `jaw_period`=13, `jaw_shift`=8, `teeth_period`=8, `teeth_shift`=5, `lips_period`=5, `lips_shift`=3
数据: high, low"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['alma'])
    def ALMA(self, timeperiod: int = 14, offset: int = 0, sigma: float = 6.0, **kwargs) -> IndSeries:
        """`ferro.ALMA`（1 条线）
---------
参数: `timeperiod`=14, `offset`=0, `sigma`=6.0
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['ao'])
    def AO(self, fastperiod: int = 5, slowperiod: int = 34, **kwargs) -> IndSeries:
        """`ferro.AO`（1 条线）
---------
参数: `fastperiod`=5, `slowperiod`=34
数据: high, low"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['apo'])
    def APO(self, fastperiod: int = 12, slowperiod: int = 26, matype: int = 0, **kwargs) -> IndSeries:
        """`ferro.APO`（1 条线）
---------
参数: `fastperiod`=12, `slowperiod`=26, `matype`=0
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['aroon_down', 'aroon_up'])
    def AROON(self, timeperiod: int = 25, **kwargs) -> IndFrame:
        """`ferro.AROON`（2 条线）
---------
参数: `timeperiod`=25
数据: high, low"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['aroonosc'])
    def AROONOSC(self, timeperiod: int = 25, **kwargs) -> IndSeries:
        """`ferro.AROONOSC`（1 条线）
---------
参数: `timeperiod`=25
数据: high, low"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['asin'])
    def ASIN(self, **kwargs) -> IndSeries:
        """`ferro.ASIN`（1 条线）
---------
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['atan'])
    def ATAN(self, **kwargs) -> IndSeries:
        """`ferro.ATAN`（1 条线）
---------
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['atr'])
    def ATR(self, timeperiod: int = 14, **kwargs) -> IndSeries:
        """`ferro.ATR`（1 条线）
---------
参数: `timeperiod`=14
数据: close, high, low"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['avgprice'])
    def AVGPRICE(self, **kwargs) -> IndSeries:
        """`ferro.AVGPRICE`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['upper', 'middle', 'lower'])
    def BBANDS(self, timeperiod: int = 20, nbdevup: float = 2.0, nbdevdn: float = 2.0, matype: int = 0, **kwargs) -> IndFrame:
        """`ferro.BBANDS`（3 条线）
---------
参数: `timeperiod`=20, `nbdevup`=2.0, `nbdevdn`=2.0, `matype`=0
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['bbpercent'])
    def BBPERCENT(self, timeperiod: int = 14, nbdevup: float = 2.0, nbdevdn: float = 2.0, **kwargs) -> IndSeries:
        """`ferro.BBPERCENT`（1 条线）
---------
参数: `timeperiod`=14, `nbdevup`=2.0, `nbdevdn`=2.0
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['bbwidth'])
    def BBWIDTH(self, timeperiod: int = 14, nbdevup: float = 2.0, nbdevdn: float = 2.0, **kwargs) -> IndSeries:
        """`ferro.BBWIDTH`（1 条线）
---------
参数: `timeperiod`=14, `nbdevup`=2.0, `nbdevdn`=2.0
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['beta'])
    def BETA(self, real1=None, timeperiod: int = 14, **kwargs) -> IndSeries:
        """`ferro.BETA`（1 条线）
---------
参数: `real1`=None, `timeperiod`=14
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['bop'])
    def BOP(self, **kwargs) -> IndSeries:
        """`ferro.BOP`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cci'])
    def CCI(self, timeperiod: int = 20, **kwargs) -> IndSeries:
        """`ferro.CCI`（1 条线）
---------
参数: `timeperiod`=20
数据: close, high, low"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdl2crows'])
    def CDL2CROWS(self, **kwargs) -> IndSeries:
        """`ferro.CDL2CROWS`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdl3blackcrows'])
    def CDL3BLACKCROWS(self, **kwargs) -> IndSeries:
        """`ferro.CDL3BLACKCROWS`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdl3inside'])
    def CDL3INSIDE(self, **kwargs) -> IndSeries:
        """`ferro.CDL3INSIDE`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdl3linestrike'])
    def CDL3LINESTRIKE(self, **kwargs) -> IndSeries:
        """`ferro.CDL3LINESTRIKE`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdl3outside'])
    def CDL3OUTSIDE(self, **kwargs) -> IndSeries:
        """`ferro.CDL3OUTSIDE`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdl3starsinsouth'])
    def CDL3STARSINSOUTH(self, **kwargs) -> IndSeries:
        """`ferro.CDL3STARSINSOUTH`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdl3whitesoldiers'])
    def CDL3WHITESOLDIERS(self, **kwargs) -> IndSeries:
        """`ferro.CDL3WHITESOLDIERS`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdlabandonedbaby'])
    def CDLABANDONEDBABY(self, **kwargs) -> IndSeries:
        """`ferro.CDLABANDONEDBABY`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdladvanceblock'])
    def CDLADVANCEBLOCK(self, **kwargs) -> IndSeries:
        """`ferro.CDLADVANCEBLOCK`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdlbelthold'])
    def CDLBELTHOLD(self, **kwargs) -> IndSeries:
        """`ferro.CDLBELTHOLD`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdlbreakaway'])
    def CDLBREAKAWAY(self, **kwargs) -> IndSeries:
        """`ferro.CDLBREAKAWAY`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdlclosingmarubozu'])
    def CDLCLOSINGMARUBOZU(self, **kwargs) -> IndSeries:
        """`ferro.CDLCLOSINGMARUBOZU`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdlconcealbabyswall'])
    def CDLCONCEALBABYSWALL(self, **kwargs) -> IndSeries:
        """`ferro.CDLCONCEALBABYSWALL`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdlcounterattack'])
    def CDLCOUNTERATTACK(self, **kwargs) -> IndSeries:
        """`ferro.CDLCOUNTERATTACK`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdldarkcloudcover'])
    def CDLDARKCLOUDCOVER(self, **kwargs) -> IndSeries:
        """`ferro.CDLDARKCLOUDCOVER`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdldoji'])
    def CDLDOJI(self, **kwargs) -> IndSeries:
        """`ferro.CDLDOJI`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdldojistar'])
    def CDLDOJISTAR(self, **kwargs) -> IndSeries:
        """`ferro.CDLDOJISTAR`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdldragonflydoji'])
    def CDLDRAGONFLYDOJI(self, **kwargs) -> IndSeries:
        """`ferro.CDLDRAGONFLYDOJI`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdlengulfing'])
    def CDLENGULFING(self, **kwargs) -> IndSeries:
        """`ferro.CDLENGULFING`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdleveningdojistar'])
    def CDLEVENINGDOJISTAR(self, **kwargs) -> IndSeries:
        """`ferro.CDLEVENINGDOJISTAR`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdleveningstar'])
    def CDLEVENINGSTAR(self, **kwargs) -> IndSeries:
        """`ferro.CDLEVENINGSTAR`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdlgapsidesidewhite'])
    def CDLGAPSIDESIDEWHITE(self, **kwargs) -> IndSeries:
        """`ferro.CDLGAPSIDESIDEWHITE`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdlgravestonedoji'])
    def CDLGRAVESTONEDOJI(self, **kwargs) -> IndSeries:
        """`ferro.CDLGRAVESTONEDOJI`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdlhammer'])
    def CDLHAMMER(self, **kwargs) -> IndSeries:
        """`ferro.CDLHAMMER`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdlhangingman'])
    def CDLHANGINGMAN(self, **kwargs) -> IndSeries:
        """`ferro.CDLHANGINGMAN`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdlharami'])
    def CDLHARAMI(self, **kwargs) -> IndSeries:
        """`ferro.CDLHARAMI`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdlharamicross'])
    def CDLHARAMICROSS(self, **kwargs) -> IndSeries:
        """`ferro.CDLHARAMICROSS`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdlhighwave'])
    def CDLHIGHWAVE(self, **kwargs) -> IndSeries:
        """`ferro.CDLHIGHWAVE`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdlhikkake'])
    def CDLHIKKAKE(self, **kwargs) -> IndSeries:
        """`ferro.CDLHIKKAKE`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdlhikkakemod'])
    def CDLHIKKAKEMOD(self, **kwargs) -> IndSeries:
        """`ferro.CDLHIKKAKEMOD`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdlhomingpigeon'])
    def CDLHOMINGPIGEON(self, **kwargs) -> IndSeries:
        """`ferro.CDLHOMINGPIGEON`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdlidentical3crows'])
    def CDLIDENTICAL3CROWS(self, **kwargs) -> IndSeries:
        """`ferro.CDLIDENTICAL3CROWS`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdlinneck'])
    def CDLINNECK(self, **kwargs) -> IndSeries:
        """`ferro.CDLINNECK`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdlinvertedhammer'])
    def CDLINVERTEDHAMMER(self, **kwargs) -> IndSeries:
        """`ferro.CDLINVERTEDHAMMER`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdlkicking'])
    def CDLKICKING(self, **kwargs) -> IndSeries:
        """`ferro.CDLKICKING`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdlkickingbylength'])
    def CDLKICKINGBYLENGTH(self, **kwargs) -> IndSeries:
        """`ferro.CDLKICKINGBYLENGTH`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdlladderbottom'])
    def CDLLADDERBOTTOM(self, **kwargs) -> IndSeries:
        """`ferro.CDLLADDERBOTTOM`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdllongleggeddoji'])
    def CDLLONGLEGGEDDOJI(self, **kwargs) -> IndSeries:
        """`ferro.CDLLONGLEGGEDDOJI`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdllongline'])
    def CDLLONGLINE(self, **kwargs) -> IndSeries:
        """`ferro.CDLLONGLINE`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdlmarubozu'])
    def CDLMARUBOZU(self, **kwargs) -> IndSeries:
        """`ferro.CDLMARUBOZU`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdlmatchinglow'])
    def CDLMATCHINGLOW(self, **kwargs) -> IndSeries:
        """`ferro.CDLMATCHINGLOW`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdlmathold'])
    def CDLMATHOLD(self, **kwargs) -> IndSeries:
        """`ferro.CDLMATHOLD`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdlmorningdojistar'])
    def CDLMORNINGDOJISTAR(self, **kwargs) -> IndSeries:
        """`ferro.CDLMORNINGDOJISTAR`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdlmorningstar'])
    def CDLMORNINGSTAR(self, **kwargs) -> IndSeries:
        """`ferro.CDLMORNINGSTAR`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdlonneck'])
    def CDLONNECK(self, **kwargs) -> IndSeries:
        """`ferro.CDLONNECK`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdlpiercing'])
    def CDLPIERCING(self, **kwargs) -> IndSeries:
        """`ferro.CDLPIERCING`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdlrickshawman'])
    def CDLRICKSHAWMAN(self, **kwargs) -> IndSeries:
        """`ferro.CDLRICKSHAWMAN`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdlrisefall3methods'])
    def CDLRISEFALL3METHODS(self, **kwargs) -> IndSeries:
        """`ferro.CDLRISEFALL3METHODS`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdlseparatinglines'])
    def CDLSEPARATINGLINES(self, **kwargs) -> IndSeries:
        """`ferro.CDLSEPARATINGLINES`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdlshootingstar'])
    def CDLSHOOTINGSTAR(self, **kwargs) -> IndSeries:
        """`ferro.CDLSHOOTINGSTAR`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdlshortline'])
    def CDLSHORTLINE(self, **kwargs) -> IndSeries:
        """`ferro.CDLSHORTLINE`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdlspinningtop'])
    def CDLSPINNINGTOP(self, **kwargs) -> IndSeries:
        """`ferro.CDLSPINNINGTOP`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdlstalledpattern'])
    def CDLSTALLEDPATTERN(self, **kwargs) -> IndSeries:
        """`ferro.CDLSTALLEDPATTERN`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdlsticksandwich'])
    def CDLSTICKSANDWICH(self, **kwargs) -> IndSeries:
        """`ferro.CDLSTICKSANDWICH`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdltakuri'])
    def CDLTAKURI(self, **kwargs) -> IndSeries:
        """`ferro.CDLTAKURI`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdltasukigap'])
    def CDLTASUKIGAP(self, **kwargs) -> IndSeries:
        """`ferro.CDLTASUKIGAP`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdlthrusting'])
    def CDLTHRUSTING(self, **kwargs) -> IndSeries:
        """`ferro.CDLTHRUSTING`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdltristar'])
    def CDLTRISTAR(self, **kwargs) -> IndSeries:
        """`ferro.CDLTRISTAR`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdlunique3river'])
    def CDLUNIQUE3RIVER(self, **kwargs) -> IndSeries:
        """`ferro.CDLUNIQUE3RIVER`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdlupsidegap2crows'])
    def CDLUPSIDEGAP2CROWS(self, **kwargs) -> IndSeries:
        """`ferro.CDLUPSIDEGAP2CROWS`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cdlxsidegap3methods'])
    def CDLXSIDEGAP3METHODS(self, **kwargs) -> IndSeries:
        """`ferro.CDLXSIDEGAP3METHODS`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['ceil'])
    def CEIL(self, **kwargs) -> IndSeries:
        """`ferro.CEIL`（1 条线）
---------
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['chaikin_vol'])
    def CHAIKIN_VOL(self, timeperiod: int = 14, rocperiod: int = 10, **kwargs) -> IndSeries:
        """`ferro.CHAIKIN_VOL`（1 条线）
---------
参数: `timeperiod`=14, `rocperiod`=10
数据: high, low"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['chandelier_exit_1', 'chandelier_exit_2'])
    def CHANDELIER_EXIT(self, timeperiod: int = 14, multiplier: float = 3.0, **kwargs) -> IndFrame:
        """`ferro.CHANDELIER_EXIT`（2 条线）
---------
参数: `timeperiod`=14, `multiplier`=3.0
数据: close, high, low"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['chande_kroll_stop_1', 'chande_kroll_stop_2'])
    def CHANDE_KROLL_STOP(self, timeperiod: int = 14, multiplier: float = 3.0, stop_period: int = 9, **kwargs) -> IndFrame:
        """`ferro.CHANDE_KROLL_STOP`（2 条线）
---------
参数: `timeperiod`=14, `multiplier`=3.0, `stop_period`=9
数据: close, high, low"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['change'])
    def CHANGE(self, timeperiod: int = 14, **kwargs) -> IndSeries:
        """`ferro.CHANGE`（1 条线）
---------
参数: `timeperiod`=14
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cho'])
    def CHO(self, fastperiod: int = 3, slowperiod: int = 10, **kwargs) -> IndSeries:
        """`ferro.CHO`（1 条线）
---------
参数: `fastperiod`=3, `slowperiod`=10
数据: close, high, low, volume"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['choppiness_index'])
    def CHOPPINESS_INDEX(self, timeperiod: int = 14, **kwargs) -> IndSeries:
        """`ferro.CHOPPINESS_INDEX`（1 条线）
---------
参数: `timeperiod`=14
数据: close, high, low"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cmf'])
    def CMF(self, timeperiod: int = 14, **kwargs) -> IndSeries:
        """`ferro.CMF`（1 条线）
---------
参数: `timeperiod`=14
数据: close, high, low, volume"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cmo'])
    def CMO(self, timeperiod: int = 14, **kwargs) -> IndSeries:
        """`ferro.CMO`（1 条线）
---------
参数: `timeperiod`=14
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['coppock'])
    def COPPOCK(self, wma_period: int = 10, roc1_period: int = 14, roc2_period: int = 11, **kwargs) -> IndSeries:
        """`ferro.COPPOCK`（1 条线）
---------
参数: `wma_period`=10, `roc1_period`=14, `roc2_period`=11
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['correl'])
    def CORREL(self, real1=None, timeperiod: int = 14, **kwargs) -> IndSeries:
        """`ferro.CORREL`（1 条线）
---------
参数: `real1`=None, `timeperiod`=14
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cos'])
    def COS(self, **kwargs) -> IndSeries:
        """`ferro.COS`（1 条线）
---------
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cosh'])
    def COSH(self, **kwargs) -> IndSeries:
        """`ferro.COSH`（1 条线）
---------
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['cross'])
    def CROSS(self, real1=None, **kwargs) -> IndSeries:
        """`ferro.CROSS`（1 条线）
---------
参数: `real1`=None
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['crossover'])
    def CROSSOVER(self, real1=None, **kwargs) -> IndSeries:
        """`ferro.CROSSOVER`（1 条线）
---------
参数: `real1`=None
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['crossunder'])
    def CROSSUNDER(self, real1=None, **kwargs) -> IndSeries:
        """`ferro.CROSSUNDER`（1 条线）
---------
参数: `real1`=None
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['crsi'])
    def CRSI(self, timeperiod: int = 14, streakperiod: int = 2, rankperiod: int = 100, **kwargs) -> IndSeries:
        """`ferro.CRSI`（1 条线）
---------
参数: `timeperiod`=14, `streakperiod`=2, `rankperiod`=100
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['dema'])
    def DEMA(self, timeperiod: int = 20, **kwargs) -> IndSeries:
        """`ferro.DEMA`（1 条线）
---------
参数: `timeperiod`=20
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['div'])
    def DIV(self, real1=None, **kwargs) -> IndSeries:
        """`ferro.DIV`（1 条线）
---------
参数: `real1`=None
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['adx', 'plus_di', 'minus_di'])
    def DMI(self, timeperiod: int = 14, **kwargs) -> IndFrame:
        """`ferro.DMI`（3 条线）
---------
参数: `timeperiod`=14
数据: close, high, low"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['donchian_1', 'donchian_2', 'donchian_3'])
    def DONCHIAN(self, timeperiod: int = 14, **kwargs) -> IndFrame:
        """`ferro.DONCHIAN`（3 条线）
---------
参数: `timeperiod`=14
数据: high, low"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['dpo'])
    def DPO(self, timeperiod: int = 14, **kwargs) -> IndSeries:
        """`ferro.DPO`（1 条线）
---------
参数: `timeperiod`=14
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['dx'])
    def DX(self, timeperiod: int = 14, **kwargs) -> IndSeries:
        """`ferro.DX`（1 条线）
---------
参数: `timeperiod`=14
数据: close, high, low"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['elder_ray_1', 'elder_ray_2'])
    def ELDER_RAY(self, timeperiod: int = 14, **kwargs) -> IndFrame:
        """`ferro.ELDER_RAY`（2 条线）
---------
参数: `timeperiod`=14
数据: close, high, low"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['ema'])
    def EMA(self, timeperiod: int = 20, **kwargs) -> IndSeries:
        """`ferro.EMA`（1 条线）
---------
参数: `timeperiod`=20
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['emv'])
    def EMV(self, timeperiod: int = 14, divisor: float = 10000.0, **kwargs) -> IndSeries:
        """`ferro.EMV`（1 条线）
---------
参数: `timeperiod`=14, `divisor`=10000.0
数据: high, low, volume"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['exp'])
    def EXP(self, **kwargs) -> IndSeries:
        """`ferro.EXP`（1 条线）
---------
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['exrem'])
    def EXREM(self, secondary=None, **kwargs) -> IndSeries:
        """`ferro.EXREM`（1 条线）
---------
参数: `secondary`=None
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['falling'])
    def FALLING(self, timeperiod: int = 14, **kwargs) -> IndSeries:
        """`ferro.FALLING`（1 条线）
---------
参数: `timeperiod`=14
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['fisher_1', 'fisher_2'])
    def FISHER(self, timeperiod: int = 14, **kwargs) -> IndFrame:
        """`ferro.FISHER`（2 条线）
---------
参数: `timeperiod`=14
数据: high, low"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['flip'])
    def FLIP(self, secondary=None, **kwargs) -> IndSeries:
        """`ferro.FLIP`（1 条线）
---------
参数: `secondary`=None
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['floor'])
    def FLOOR(self, **kwargs) -> IndSeries:
        """`ferro.FLOOR`（1 条线）
---------
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['force_index'])
    def FORCE_INDEX(self, timeperiod: int = 14, **kwargs) -> IndSeries:
        """`ferro.FORCE_INDEX`（1 条线）
---------
参数: `timeperiod`=14
数据: close, volume"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['frama'])
    def FRAMA(self, timeperiod: int = 14, **kwargs) -> IndSeries:
        """`ferro.FRAMA`（1 条线）
---------
参数: `timeperiod`=14
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['gator_1', 'gator_2'])
    def GATOR(self, jaw_period: int = 13, jaw_shift: int = 8, teeth_period: int = 8, teeth_shift: int = 5, lips_period: int = 5, lips_shift: int = 3, **kwargs) -> IndFrame:
        """`ferro.GATOR`（2 条线）
---------
参数: `jaw_period`=13, `jaw_shift`=8, `teeth_period`=8, `teeth_shift`=5, `lips_period`=5, `lips_shift`=3
数据: high, low"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['highest'])
    def HIGHEST(self, timeperiod: int = 14, **kwargs) -> IndSeries:
        """`ferro.HIGHEST`（1 条线）
---------
参数: `timeperiod`=14
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['historical_volatility'])
    def HISTORICAL_VOLATILITY(self, timeperiod: int = 14, annual: float = 252.0, **kwargs) -> IndSeries:
        """`ferro.HISTORICAL_VOLATILITY`（1 条线）
---------
参数: `timeperiod`=14, `annual`=252.0
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['ht_dcperiod'])
    def HT_DCPERIOD(self, **kwargs) -> IndSeries:
        """`ferro.HT_DCPERIOD`（1 条线）
---------
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['ht_dcphase'])
    def HT_DCPHASE(self, **kwargs) -> IndSeries:
        """`ferro.HT_DCPHASE`（1 条线）
---------
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['ht_phasor_1', 'ht_phasor_2'])
    def HT_PHASOR(self, **kwargs) -> IndFrame:
        """`ferro.HT_PHASOR`（2 条线）
---------
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['ht_sine_1', 'ht_sine_2'])
    def HT_SINE(self, **kwargs) -> IndFrame:
        """`ferro.HT_SINE`（2 条线）
---------
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['ht_trendline'])
    def HT_TRENDLINE(self, **kwargs) -> IndSeries:
        """`ferro.HT_TRENDLINE`（1 条线）
---------
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['ht_trendmode'])
    def HT_TRENDMODE(self, **kwargs) -> IndSeries:
        """`ferro.HT_TRENDMODE`（1 条线）
---------
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['hull_ma'])
    def HULL_MA(self, timeperiod: int = 14, **kwargs) -> IndSeries:
        """`ferro.HULL_MA`（1 条线）
---------
参数: `timeperiod`=14
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['ichimoku_1', 'ichimoku_2', 'ichimoku_3', 'ichimoku_4', 'ichimoku_5'])
    def ICHIMOKU(self, tenkan_period: int = 9, kijun_period: int = 26, senkou_b_period: int = 52, displacement: int = 26, **kwargs) -> IndFrame:
        """`ferro.ICHIMOKU`（5 条线）
---------
参数: `tenkan_period`=9, `kijun_period`=26, `senkou_b_period`=52, `displacement`=26
数据: close, high, low"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['kama'])
    def KAMA(self, timeperiod: int = 14, **kwargs) -> IndSeries:
        """`ferro.KAMA`（1 条线）
---------
参数: `timeperiod`=14
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['keltner_channels_1', 'keltner_channels_2', 'keltner_channels_3'])
    def KELTNER_CHANNELS(self, timeperiod: int = 14, atr_period: int = 10, multiplier: float = 3.0, **kwargs) -> IndFrame:
        """`ferro.KELTNER_CHANNELS`（3 条线）
---------
参数: `timeperiod`=14, `atr_period`=10, `multiplier`=3.0
数据: close, high, low"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['kst_1', 'kst_2'])
    def KST(self, roc1: int = 10, roc2: int = 15, roc3: int = 20, roc4: int = 30, sma1: int = 10, sma2: int = 10, sma3: int = 10, sma4: int = 15, signalperiod: int = 9, **kwargs) -> IndFrame:
        """`ferro.KST`（2 条线）
---------
参数: `roc1`=10, `roc2`=15, `roc3`=20, `roc4`=30, `sma1`=10, `sma2`=10, `sma3`=10, `sma4`=15, `signalperiod`=9
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['kvo_1', 'kvo_2'])
    def KVO(self, fastperiod: int = 34, slowperiod: int = 55, signalperiod: int = 13, **kwargs) -> IndFrame:
        """`ferro.KVO`（2 条线）
---------
参数: `fastperiod`=34, `slowperiod`=55, `signalperiod`=13
数据: close, high, low, volume"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['linearreg'])
    def LINEARREG(self, timeperiod: int = 14, **kwargs) -> IndSeries:
        """`ferro.LINEARREG`（1 条线）
---------
参数: `timeperiod`=14
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['linearreg_angle'])
    def LINEARREG_ANGLE(self, timeperiod: int = 14, **kwargs) -> IndSeries:
        """`ferro.LINEARREG_ANGLE`（1 条线）
---------
参数: `timeperiod`=14
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['linearreg_intercept'])
    def LINEARREG_INTERCEPT(self, timeperiod: int = 14, **kwargs) -> IndSeries:
        """`ferro.LINEARREG_INTERCEPT`（1 条线）
---------
参数: `timeperiod`=14
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['linearreg_slope'])
    def LINEARREG_SLOPE(self, timeperiod: int = 14, **kwargs) -> IndSeries:
        """`ferro.LINEARREG_SLOPE`（1 条线）
---------
参数: `timeperiod`=14
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['ln'])
    def LN(self, **kwargs) -> IndSeries:
        """`ferro.LN`（1 条线）
---------
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['log10'])
    def LOG10(self, **kwargs) -> IndSeries:
        """`ferro.LOG10`（1 条线）
---------
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['lowest'])
    def LOWEST(self, timeperiod: int = 14, **kwargs) -> IndSeries:
        """`ferro.LOWEST`（1 条线）
---------
参数: `timeperiod`=14
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['ma'])
    def MA(self, timeperiod: int = 14, matype: int = 0, **kwargs) -> IndSeries:
        """`ferro.MA`（1 条线）
---------
参数: `timeperiod`=14, `matype`=0
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['macd', 'signal', 'histogram'], linestyle={'histogram': LineStyle(line_dash=LineDash.vbar, vbar_base=0.0, vbar_up_color=Colors.bull_color, vbar_down_color=Colors.bear_color)})
    def MACD(self, fastperiod: int = 12, slowperiod: int = 26, signalperiod: int = 9, **kwargs) -> IndFrame:
        """`ferro.MACD`（3 条线）
---------
参数: `fastperiod`=12, `slowperiod`=26, `signalperiod`=9
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['macd', 'signal', 'histogram'], linestyle={'histogram': LineStyle(line_dash=LineDash.vbar, vbar_base=0.0, vbar_up_color=Colors.bull_color, vbar_down_color=Colors.bear_color)})
    def MACDEXT(self, fastperiod: int = 12, fastmatype: int = 1, slowperiod: int = 26, slowmatype: int = 1, signalperiod: int = 9, signalmatype: int = 1, **kwargs) -> IndFrame:
        """`ferro.MACDEXT`（3 条线）
---------
参数: `fastperiod`=12, `fastmatype`=1, `slowperiod`=26, `slowmatype`=1, `signalperiod`=9, `signalmatype`=1
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['macd', 'signal', 'histogram'], linestyle={'histogram': LineStyle(line_dash=LineDash.vbar, vbar_base=0.0, vbar_up_color=Colors.bull_color, vbar_down_color=Colors.bear_color)})
    def MACDFIX(self, signalperiod: int = 9, **kwargs) -> IndFrame:
        """`ferro.MACDFIX`（3 条线）
---------
参数: `signalperiod`=9
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['mama_1', 'mama_2'])
    def MAMA(self, fastlimit: float = 0.5, slowlimit: float = 0.05, **kwargs) -> IndFrame:
        """`ferro.MAMA`（2 条线）
---------
参数: `fastlimit`=0.5, `slowlimit`=0.05
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['mass'])
    def MASS(self, timeperiod: int = 14, sumperiod: int = 25, **kwargs) -> IndSeries:
        """`ferro.MASS`（1 条线）
---------
参数: `timeperiod`=14, `sumperiod`=25
数据: high, low"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['mavp'])
    def MAVP(self, minperiod: int = 2, maxperiod: int = 30, matype: int = 0, **kwargs) -> IndSeries:
        """`ferro.MAVP`（1 条线）
---------
参数: `minperiod`=2, `maxperiod`=30, `matype`=0
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['max'])
    def MAX(self, timeperiod: int = 14, **kwargs) -> IndSeries:
        """`ferro.MAX`（1 条线）
---------
参数: `timeperiod`=14
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['maxindex'])
    def MAXINDEX(self, timeperiod: int = 14, **kwargs) -> IndSeries:
        """`ferro.MAXINDEX`（1 条线）
---------
参数: `timeperiod`=14
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['ma_envelopes_1', 'ma_envelopes_2', 'ma_envelopes_3'])
    def MA_ENVELOPES(self, timeperiod: int = 14, percent: float = 0.1, matype: int = 0, **kwargs) -> IndFrame:
        """`ferro.MA_ENVELOPES`（3 条线）
---------
参数: `timeperiod`=14, `percent`=0.1, `matype`=0
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['mcginley'])
    def MCGINLEY(self, timeperiod: int = 14, **kwargs) -> IndSeries:
        """`ferro.MCGINLEY`（1 条线）
---------
参数: `timeperiod`=14
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['median'])
    def MEDIAN(self, timeperiod: int = 14, **kwargs) -> IndSeries:
        """`ferro.MEDIAN`（1 条线）
---------
参数: `timeperiod`=14
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['median_bands_1', 'median_bands_2', 'median_bands_3', 'median_bands_4'])
    def MEDIAN_BANDS(self, timeperiod: int = 14, atr_period: int = 14, multiplier: float = 3.0, **kwargs) -> IndFrame:
        """`ferro.MEDIAN_BANDS`（4 条线）
---------
参数: `timeperiod`=14, `atr_period`=14, `multiplier`=3.0
数据: close, high, low"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['medprice'])
    def MEDPRICE(self, **kwargs) -> IndSeries:
        """`ferro.MEDPRICE`（1 条线）
---------
数据: high, low"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['mfi'])
    def MFI(self, timeperiod: int = 14, **kwargs) -> IndSeries:
        """`ferro.MFI`（1 条线）
---------
参数: `timeperiod`=14
数据: close, high, low, volume"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['midpoint'])
    def MIDPOINT(self, timeperiod: int = 20, **kwargs) -> IndSeries:
        """`ferro.MIDPOINT`（1 条线）
---------
参数: `timeperiod`=20
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['midprice'])
    def MIDPRICE(self, timeperiod: int = 20, **kwargs) -> IndSeries:
        """`ferro.MIDPRICE`（1 条线）
---------
参数: `timeperiod`=20
数据: high, low"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['min'])
    def MIN(self, timeperiod: int = 14, **kwargs) -> IndSeries:
        """`ferro.MIN`（1 条线）
---------
参数: `timeperiod`=14
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['minindex'])
    def MININDEX(self, timeperiod: int = 14, **kwargs) -> IndSeries:
        """`ferro.MININDEX`（1 条线）
---------
参数: `timeperiod`=14
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['minus_di'])
    def MINUS_DI(self, timeperiod: int = 14, **kwargs) -> IndSeries:
        """`ferro.MINUS_DI`（1 条线）
---------
参数: `timeperiod`=14
数据: close, high, low"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['minus_dm'])
    def MINUS_DM(self, timeperiod: int = 14, **kwargs) -> IndSeries:
        """`ferro.MINUS_DM`（1 条线）
---------
参数: `timeperiod`=14
数据: high, low"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['mode'])
    def MODE(self, timeperiod: int = 14, bins: int = 10, **kwargs) -> IndSeries:
        """`ferro.MODE`（1 条线）
---------
参数: `timeperiod`=14, `bins`=10
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['mom'])
    def MOM(self, timeperiod: int = 10, **kwargs) -> IndSeries:
        """`ferro.MOM`（1 条线）
---------
参数: `timeperiod`=10
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['mult'])
    def MULT(self, real1=None, **kwargs) -> IndSeries:
        """`ferro.MULT`（1 条线）
---------
参数: `real1`=None
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['natr'])
    def NATR(self, timeperiod: int = 14, **kwargs) -> IndSeries:
        """`ferro.NATR`（1 条线）
---------
参数: `timeperiod`=14
数据: close, high, low"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['nvi'])
    def NVI(self, **kwargs) -> IndSeries:
        """`ferro.NVI`（1 条线）
---------
数据: close, volume"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['nvi_with_ema_1', 'nvi_with_ema_2'])
    def NVI_WITH_EMA(self, timeperiod: int = 14, **kwargs) -> IndFrame:
        """`ferro.NVI_WITH_EMA`（2 条线）
---------
参数: `timeperiod`=14
数据: close, volume"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['obv'])
    def OBV(self, **kwargs) -> IndSeries:
        """`ferro.OBV`（1 条线）
---------
数据: close, volume"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['obv_smoothed'])
    def OBV_SMOOTHED(self, timeperiod: int = 14, matype: int = 0, **kwargs) -> IndSeries:
        """`ferro.OBV_SMOOTHED`（1 条线）
---------
参数: `timeperiod`=14, `matype`=0
数据: close, volume"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['pivot_points_1', 'pivot_points_2', 'pivot_points_3', 'pivot_points_4', 'pivot_points_5'])
    def PIVOT_POINTS(self, method: str = 'classic', **kwargs) -> IndFrame:
        """`ferro.PIVOT_POINTS`（5 条线）
---------
参数: `method`=classic
数据: close, high, low"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['plus_di'])
    def PLUS_DI(self, timeperiod: int = 14, **kwargs) -> IndSeries:
        """`ferro.PLUS_DI`（1 条线）
---------
参数: `timeperiod`=14
数据: close, high, low"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['plus_dm'])
    def PLUS_DM(self, timeperiod: int = 14, **kwargs) -> IndSeries:
        """`ferro.PLUS_DM`（1 条线）
---------
参数: `timeperiod`=14
数据: high, low"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['po'])
    def PO(self, fastperiod: int = 10, slowperiod: int = 21, **kwargs) -> IndSeries:
        """`ferro.PO`（1 条线）
---------
参数: `fastperiod`=10, `slowperiod`=21
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['ppo_1', 'ppo_2', 'ppo_3'])
    def PPO(self, fastperiod: int = 12, slowperiod: int = 26, signalperiod: int = 9, matype: int = 0, **kwargs) -> IndFrame:
        """`ferro.PPO`（3 条线）
---------
参数: `fastperiod`=12, `slowperiod`=26, `signalperiod`=9, `matype`=0
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['pvi'])
    def PVI(self, **kwargs) -> IndSeries:
        """`ferro.PVI`（1 条线）
---------
数据: close, volume"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['pvi_with_signal_1', 'pvi_with_signal_2'])
    def PVI_WITH_SIGNAL(self, timeperiod: int = 14, matype: int = 0, **kwargs) -> IndFrame:
        """`ferro.PVI_WITH_SIGNAL`（2 条线）
---------
参数: `timeperiod`=14, `matype`=0
数据: close, volume"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['pvt'])
    def PVT(self, **kwargs) -> IndSeries:
        """`ferro.PVT`（1 条线）
---------
数据: close, volume"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['rising'])
    def RISING(self, timeperiod: int = 14, **kwargs) -> IndSeries:
        """`ferro.RISING`（1 条线）
---------
参数: `timeperiod`=14
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['roc'])
    def ROC(self, timeperiod: int = 10, **kwargs) -> IndSeries:
        """`ferro.ROC`（1 条线）
---------
参数: `timeperiod`=10
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['rocp'])
    def ROCP(self, timeperiod: int = 10, **kwargs) -> IndSeries:
        """`ferro.ROCP`（1 条线）
---------
参数: `timeperiod`=10
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['rocr'])
    def ROCR(self, timeperiod: int = 10, **kwargs) -> IndSeries:
        """`ferro.ROCR`（1 条线）
---------
参数: `timeperiod`=10
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['rocr100'])
    def ROCR100(self, timeperiod: int = 10, **kwargs) -> IndSeries:
        """`ferro.ROCR100`（1 条线）
---------
参数: `timeperiod`=10
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['rsi'])
    def RSI(self, timeperiod: int = 14, **kwargs) -> IndSeries:
        """`ferro.RSI`（1 条线）
---------
参数: `timeperiod`=14
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['rvi_1', 'rvi_2'])
    def RVI(self, timeperiod: int = 14, **kwargs) -> IndFrame:
        """`ferro.RVI`（2 条线）
---------
参数: `timeperiod`=14
数据: close, high, low, open"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['rvol'])
    def RVOL(self, timeperiod: int = 14, **kwargs) -> IndSeries:
        """`ferro.RVOL`（1 条线）
---------
参数: `timeperiod`=14
数据: volume"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['rwi_1', 'rwi_2'])
    def RWI(self, timeperiod: int = 14, **kwargs) -> IndFrame:
        """`ferro.RWI`（2 条线）
---------
参数: `timeperiod`=14
数据: close, high, low"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['sar'])
    def SAR(self, acceleration: float = 0.02, maximum: float = 0.2, **kwargs) -> IndSeries:
        """`ferro.SAR`（1 条线）
---------
参数: `acceleration`=0.02, `maximum`=0.2
数据: high, low"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['sarext'])
    def SAREXT(self, startvalue: float = 0.0, offsetonreverse: float = 0.0, accelerationinitlong: float = 0.02, accelerationlong: float = 0.02, accelerationmaxlong: float = 0.2, accelerationinitshort: float = 0.02, accelerationshort: float = 0.02, accelerationmaxshort: float = 0.2, **kwargs) -> IndSeries:
        """`ferro.SAREXT`（1 条线）
---------
参数: `startvalue`=0.0, `offsetonreverse`=0.0, `accelerationinitlong`=0.02, `accelerationlong`=0.02, `accelerationmaxlong`=0.2, `accelerationinitshort`=0.02, `accelerationshort`=0.02, `accelerationmaxshort`=0.2
数据: high, low"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['sin'])
    def SIN(self, **kwargs) -> IndSeries:
        """`ferro.SIN`（1 条线）
---------
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['sinh'])
    def SINH(self, **kwargs) -> IndSeries:
        """`ferro.SINH`（1 条线）
---------
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['sma'])
    def SMA(self, timeperiod: int = 20, **kwargs) -> IndSeries:
        """`ferro.SMA`（1 条线）
---------
参数: `timeperiod`=20
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['sqrt'])
    def SQRT(self, **kwargs) -> IndSeries:
        """`ferro.SQRT`（1 条线）
---------
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['starc_1', 'starc_2', 'starc_3'])
    def STARC(self, timeperiod: int = 14, atr_period: int = 15, multiplier: float = 3.0, **kwargs) -> IndFrame:
        """`ferro.STARC`（3 条线）
---------
参数: `timeperiod`=14, `atr_period`=15, `multiplier`=3.0
数据: close, high, low"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['stc'])
    def STC(self, fastperiod: int = 23, slowperiod: int = 50, cycleperiod: int = 10, d1: int = 3, d2: int = 3, **kwargs) -> IndSeries:
        """`ferro.STC`（1 条线）
---------
参数: `fastperiod`=23, `slowperiod`=50, `cycleperiod`=10, `d1`=3, `d2`=3
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['stddev'])
    def STDDEV(self, timeperiod: int = 20, nbdev: float = 1.0, **kwargs) -> IndSeries:
        """`ferro.STDDEV`（1 条线）
---------
参数: `timeperiod`=20, `nbdev`=1.0
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['k', 'd'])
    def STOCH(self, fastk_period: int = 5, slowk_period: int = 3, slowk_matype: int = 0, slowd_period: int = 3, slowd_matype: int = 0, **kwargs) -> IndFrame:
        """`ferro.STOCH`（2 条线）
---------
参数: `fastk_period`=5, `slowk_period`=3, `slowk_matype`=0, `slowd_period`=3, `slowd_matype`=0
数据: close, high, low"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['k', 'd'])
    def STOCHF(self, fastk_period: int = 5, fastd_period: int = 3, fastd_matype: int = 0, **kwargs) -> IndFrame:
        """`ferro.STOCHF`（2 条线）
---------
参数: `fastk_period`=5, `fastd_period`=3, `fastd_matype`=0
数据: close, high, low"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['k', 'd'])
    def STOCHRSI(self, timeperiod: int = 14, fastk_period: int = 5, fastd_period: int = 3, fastd_matype: int = 0, **kwargs) -> IndFrame:
        """`ferro.STOCHRSI`（2 条线）
---------
参数: `timeperiod`=14, `fastk_period`=5, `fastd_period`=3, `fastd_matype`=0
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['sub'])
    def SUB(self, real1=None, **kwargs) -> IndSeries:
        """`ferro.SUB`（1 条线）
---------
参数: `real1`=None
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['sum'])
    def SUM(self, timeperiod: int = 14, **kwargs) -> IndSeries:
        """`ferro.SUM`（1 条线）
---------
参数: `timeperiod`=14
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['supertrend_1'])
    def SUPERTREND(self, timeperiod: int = 14, multiplier: float = 3.0, **kwargs) -> IndSeries:
        """`ferro.SUPERTREND`（1 条线）
---------
参数: `timeperiod`=14, `multiplier`=3.0
数据: close, high, low"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['t3'])
    def T3(self, timeperiod: int = 20, vfactor: float = 0.7, **kwargs) -> IndSeries:
        """`ferro.T3`（1 条线）
---------
参数: `timeperiod`=20, `vfactor`=0.7
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['tan'])
    def TAN(self, **kwargs) -> IndSeries:
        """`ferro.TAN`（1 条线）
---------
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['tanh'])
    def TANH(self, **kwargs) -> IndSeries:
        """`ferro.TANH`（1 条线）
---------
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['tema'])
    def TEMA(self, timeperiod: int = 20, **kwargs) -> IndSeries:
        """`ferro.TEMA`（1 条线）
---------
参数: `timeperiod`=20
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['trange'])
    def TRANGE(self, **kwargs) -> IndSeries:
        """`ferro.TRANGE`（1 条线）
---------
数据: close, high, low"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['trima'])
    def TRIMA(self, timeperiod: int = 20, **kwargs) -> IndSeries:
        """`ferro.TRIMA`（1 条线）
---------
参数: `timeperiod`=20
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['trix'])
    def TRIX(self, timeperiod: int = 10, **kwargs) -> IndSeries:
        """`ferro.TRIX`（1 条线）
---------
参数: `timeperiod`=10
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['tsf'])
    def TSF(self, timeperiod: int = 14, **kwargs) -> IndSeries:
        """`ferro.TSF`（1 条线）
---------
参数: `timeperiod`=14
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['tsi_1', 'tsi_2'])
    def TSI(self, longperiod: int = 25, shortperiod: int = 13, signalperiod: int = 13, **kwargs) -> IndFrame:
        """`ferro.TSI`（2 条线）
---------
参数: `longperiod`=25, `shortperiod`=13, `signalperiod`=13
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['typprice'])
    def TYPPRICE(self, **kwargs) -> IndSeries:
        """`ferro.TYPPRICE`（1 条线）
---------
数据: close, high, low"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['ulcer_index'])
    def ULCER_INDEX(self, timeperiod: int = 14, **kwargs) -> IndSeries:
        """`ferro.ULCER_INDEX`（1 条线）
---------
参数: `timeperiod`=14
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['ultosc'])
    def ULTOSC(self, timeperiod1: int = 7, timeperiod2: int = 14, timeperiod3: int = 28, **kwargs) -> IndSeries:
        """`ferro.ULTOSC`（1 条线）
---------
参数: `timeperiod1`=7, `timeperiod2`=14, `timeperiod3`=28
数据: close, high, low"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['var'])
    def VAR(self, timeperiod: int = 20, nbdev: float = 1.0, **kwargs) -> IndSeries:
        """`ferro.VAR`（1 条线）
---------
参数: `timeperiod`=20, `nbdev`=1.0
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['vidya'])
    def VIDYA(self, timeperiod: int = 14, cmo_period: int = 9, **kwargs) -> IndSeries:
        """`ferro.VIDYA`（1 条线）
---------
参数: `timeperiod`=14, `cmo_period`=9
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['volosc'])
    def VOLOSC(self, fastperiod: int = 5, slowperiod: int = 10, **kwargs) -> IndSeries:
        """`ferro.VOLOSC`（1 条线）
---------
参数: `fastperiod`=5, `slowperiod`=10
数据: volume"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['vortex_1', 'vortex_2'])
    def VORTEX(self, timeperiod: int = 14, **kwargs) -> IndFrame:
        """`ferro.VORTEX`（2 条线）
---------
参数: `timeperiod`=14
数据: close, high, low"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['vroc'])
    def VROC(self, timeperiod: int = 14, **kwargs) -> IndSeries:
        """`ferro.VROC`（1 条线）
---------
参数: `timeperiod`=14
数据: volume"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['vwap'])
    def VWAP(self, timeperiod: int = 14, **kwargs) -> IndSeries:
        """`ferro.VWAP`（1 条线）
---------
参数: `timeperiod`=14
数据: close, high, low, volume"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['vwma'])
    def VWMA(self, timeperiod: int = 14, **kwargs) -> IndSeries:
        """`ferro.VWMA`（1 条线）
---------
参数: `timeperiod`=14
数据: close, volume"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['wclprice'])
    def WCLPRICE(self, **kwargs) -> IndSeries:
        """`ferro.WCLPRICE`（1 条线）
---------
数据: close, high, low"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['williams_fractals_1', 'williams_fractals_2'])
    def WILLIAMS_FRACTALS(self, timeperiod: int = 14, **kwargs) -> IndFrame:
        """`ferro.WILLIAMS_FRACTALS`（2 条线）
---------
参数: `timeperiod`=14
数据: high, low"""
        ...
    @tobtind(lib="ferro", overlap=False, lines=['willr'])
    def WILLR(self, timeperiod: int = 14, **kwargs) -> IndSeries:
        """`ferro.WILLR`（1 条线）
---------
参数: `timeperiod`=14
数据: close, high, low"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['wma'])
    def WMA(self, timeperiod: int = 20, **kwargs) -> IndSeries:
        """`ferro.WMA`（1 条线）
---------
参数: `timeperiod`=20
数据: close"""
        ...
    @tobtind(lib="ferro", overlap=True, lines=['zlema'])
    def ZLEMA(self, timeperiod: int = 14, **kwargs) -> IndSeries:
        """`ferro.ZLEMA`（1 条线）
---------
参数: `timeperiod`=14
数据: close"""
        ...
    #: 数据不全 / 不是指标 → desk 不显示（方法仍在）
    NON_KLINE_INDICATORS = ['ADD', 'BETA', 'CDL2CROWS', 'CDL3BLACKCROWS', 'CDL3STARSINSOUTH', 'CDL3WHITESOLDIERS', 'CDLABANDONEDBABY', 'CDLCONCEALBABYSWALL', 'CDLDARKCLOUDCOVER', 'CDLGAPSIDESIDEWHITE', 'CDLKICKING', 'CDLKICKINGBYLENGTH', 'CDLMATHOLD', 'CDLRISEFALL3METHODS', 'CDLTRISTAR', 'CDLUPSIDEGAP2CROWS', 'CORREL', 'CROSS', 'CROSSOVER', 'CROSSUNDER', 'DIV', 'EXREM', 'FALLING', 'FLIP', 'HT_TRENDMODE', 'MULT', 'RISING', 'SUB', 'TANH']
    #: 建议信号（目录 / 技术分析用；**想改就改这张表** ✓）
    SIGNALS = {
        'ADX': {'adx': Threshold(50, 1, label='adx 在 50 上方看多')},
        'ADXR': {'adxr': Threshold(50, 1, label='adxr 在 50 上方看多')},
        'ALMA': {'alma': Compare(-2, 1, label='alma 高于前一根看多')},
        'AO': {'ao': Compare(-2, 1, label='ao 高于前一根看多')},
        'APO': {'apo': Compare(-2, 1, label='apo 高于前一根看多')},
        'ATR': {'atr': Compare(-2, 1, label='atr 高于前一根看多')},
        'CCI': {'cci': Compare(-2, 1, label='cci 高于前一根看多')},
        'CMF': {'cmf': Compare(-2, 1, label='cmf 高于前一根看多')},
        'CMO': {'cmo': Compare(-2, 1, label='cmo 高于前一根看多')},
        'DEMA': {'dema': Compare(-2, 1, label='dema 高于前一根看多')},
        'DMI': {'adx': Threshold(50, 1, label='adx 在 50 上方看多'), 'plus_di': Threshold(50, 1, label='plus_di 在 50 上方看多'), 'minus_di': Threshold(50, 1, label='minus_di 在 50 上方看多')},
        'EMA': {'ema': Compare(-2, 1, label='ema 高于前一根看多')},
        'KAMA': {'kama': Compare(-2, 1, label='kama 高于前一根看多')},
        'MACD': {'macd': Compare(-2, 1, label='macd 高于前一根看多'), 'signal': Compare(-2, 1, label='signal 高于前一根看多'), 'histogram': Compare(-2, 1, label='histogram 高于前一根看多')},
        'MFI': {'mfi': Threshold(50, 1, label='mfi 在 50 上方看多')},
        'OBV': {'obv': Compare(-2, 1, label='obv 高于前一根看多')},
        'PPO': {'ppo_1': Compare(-2, 1, label='ppo_1 高于前一根看多'), 'ppo_2': Compare(-2, 1, label='ppo_2 高于前一根看多'), 'ppo_3': Compare(-2, 1, label='ppo_3 高于前一根看多')},
        'ROC': {'roc': Compare(-2, 1, label='roc 高于前一根看多')},
        'RSI': {'rsi': Threshold(50, 1, label='rsi 在 50 上方看多')},
        'SMA': {'sma': Compare(-2, 1, label='sma 高于前一根看多')},
        'TEMA': {'tema': Compare(-2, 1, label='tema 高于前一根看多')},
        'TRIMA': {'trima': Compare(-2, 1, label='trima 高于前一根看多')},
        'TRIX': {'trix': Compare(-2, 1, label='trix 高于前一根看多')},
        'TSI': {'tsi_1': Compare(-2, 1, label='tsi_1 高于前一根看多'), 'tsi_2': Compare(-2, 1, label='tsi_2 高于前一根看多')},
        'VWAP': {'vwap': Compare(-2, 1, label='vwap 高于前一根看多')},
        'VWMA': {'vwma': Compare(-2, 1, label='vwma 高于前一根看多')},
        'WMA': {'wma': Compare(-2, 1, label='wma 高于前一根看多')},
    }
