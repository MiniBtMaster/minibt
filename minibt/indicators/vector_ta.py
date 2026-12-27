"""**vector_ta** 指标库（第三方库，**可选依赖** ✓）

* 入口：`kline.vta.<指标名>(...)`（前缀 `vta_`）
* 数据源：调用它的 IndFrame 自己（`prices`→`close`、`high/low/open/volume`）
* 共 **209 个指标**；不支持的成员在 `NON_KLINE_INDICATORS` 里（desk 不显示）
* 生成：`scripts/gen_ext_libs.py`（**别手改本文件** ✓）

安装：`py -3.12 -m pip install vector_ta`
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
_INDICATOR_NAMES = ('absolute_strength_index_oscillator', 'accumulation_swing_index', 'acosc', 'ad', 'adaptive_macd', 'adaptive_momentum_oscillator', 'adosc', 'advance_decline_line', 'adx', 'adxr', 'alphatrend', 'ao', 'apo', 'aroon', 'aroonosc', 'aso', 'atr', 'atr_percentile', 'avsl', 'bollinger_bands', 'bop', 'buff_averages', 'bull_power_vs_bear_power', 'cci', 'cci_cycle', 'cfo', 'cg', 'chandelier_exit', 'cmo', 'corrected_moving_average', 'correl_hl', 'cvi', 'cwma', 'dec_osc', 'decycler', 'dema', 'demand_index', 'di', 'didi_index', 'directional_imbalance_index', 'disparity_index', 'dm', 'dma', 'donchian', 'donchian_channel_width', 'dpo', 'dual_ulcer_index', 'dvdiqqe', 'dx', 'dynamic_momentum_index', 'edcf', 'efi', 'ehlers_adaptive_cg', 'ehlers_autocorrelation_periodogram', 'ehlers_detrending_filter', 'ehlers_ecema', 'ehlers_fm_demodulator', 'ehlers_kama', 'ehlers_linear_extrapolation_predictor', 'ehlers_pma', 'ehlers_smoothed_adaptive_momentum', 'ehlers_undersampled_double_moving_average', 'ehma', 'ema', 'emv', 'epma', 'er', 'eri', 'ewma_volatility', 'fisher', 'fosc', 'fractal_dimension_index', 'fwma', 'garman_klass_volatility', 'gatorosc', 'gmma_oscillator', 'gopalakrishnan_range_index', 'highpass', 'historical_volatility', 'historical_volatility_percentile', 'hma', 'impulse_macd', 'intraday_momentum_index', 'jma', 'jsa', 'kairi_relative_index', 'kama', 'kase_peak_oscillator_with_divergences', 'kaufmanstop', 'kdj', 'keltner', 'keltner_channel_width_oscillator', 'kst', 'kurtosis', 'kvo', 'l1_ehlers_phasor', 'l2_ehlers_signal_to_noise', 'linear_correlation_oscillator', 'linear_regression_intensity', 'linearreg_angle', 'linearreg_intercept', 'linearreg_slope', 'linreg', 'maaq', 'mab', 'macd_wave_signal_pro', 'market_meanness_index', 'marketefi', 'mass', 'mean_ad', 'medium_ad', 'medprice', 'midpoint', 'midprice', 'mod_god_mode', 'mom', 'momentum_ratio_oscillator', 'msw', 'mwdx', 'nadaraya_watson_envelope', 'nama', 'natr', 'nma', 'nonlinear_regression_zero_lag_moving_average', 'normalized_volume_true_range', 'nvi', 'obv', 'on_balance_volume_oscillator', 'ott', 'parkinson_volatility', 'percentile_nearest_rank', 'pivot', 'pma', 'possible_rsi', 'ppo', 'premier_rsi_oscillator', 'pretty_good_oscillator', 'price_density_market_noise', 'projection_oscillator', 'psychological_line', 'pvi', 'pwma', 'qqe', 'qstick', 'range_filter', 'rank_correlation_index', 'reflex', 'roc', 'rocp', 'rocr', 'rogers_satchell_volatility', 'rolling_skewness_kurtosis', 'rolling_z_score_trend', 'rsi', 'rsx', 'sar', 'sgf', 'sinwma', 'sma', 'smma', 'squeeze_momentum', 'sqwma', 'srwma', 'stc', 'stoch', 'stochastic_connors_rsi', 'stochastic_money_flow_index', 'stochf', 'supersmoother', 'supersmoother_3_pole', 'supertrend', 'swma', 'tema', 'tilson', 'trend_continuation_factor', 'trend_direction_force_index', 'trend_follower', 'trend_trigger_factor', 'trendflex', 'trima', 'trix', 'tsf', 'tsi', 'ttm_squeeze', 'ttm_trend', 'twiggs_money_flow', 'ui', 'ultosc', 'var', 'velocity', 'velocity_acceleration_convergence_divergence_indicator', 'vertical_horizontal_filter', 'vlma', 'volatility_quality_index', 'volatility_ratio_adaptive_rsx', 'volume_weighted_rsi', 'volume_weighted_stochastic_rsi', 'volume_zone_oscillator', 'vosc', 'voss', 'vpt', 'wad', 'wclprice', 'wilders', 'willr', 'wma', 'zig_zag_channels', 'zlema', 'zscore')


class VectorTa:
    """## vta 指标库（209 个指标）

    - 全部 `@tobtind(lib="vta")`，数值由第三方库（Rust/C）计算；
    - 均线 / 通道类在主图，振荡类在副图；
    - `NON_KLINE_INDICATORS` 里的成员数据不全（订单流 / 市场宽度等）→ desk 不显示 ✓
    """
    _perfixes: str = "vta_"
    _df: IndFrame | IndSeries

    def __init__(self, data):
        self._df = data
    @tobtind(lib="vta", overlap=False, lines=['absolute_strength_index_oscillator_1', 'absolute_strength_index_oscillator_2', 'absolute_strength_index_oscillator_3'])
    def absolute_strength_index_oscillator(self, ema_length: int | None = None, signal_length: int | None = None, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.absolute_strength_index_oscillator`（3 条线）
---------
参数: `ema_length`=None, `signal_length`=None, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['accumulation_swing_index'])
    def accumulation_swing_index(self, daily_limit: float = 10000.0, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.accumulation_swing_index`（1 条线）
---------
参数: `daily_limit`=10000.0, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, high, low, open"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['acosc_1', 'acosc_2'])
    def acosc(self, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.acosc`（2 条线）
---------
参数: `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: high, low"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['ad'])
    def ad(self, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.ad`（1 条线）
---------
参数: `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, high, low, volume"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['macd', 'signal', 'histogram'], linestyle={'histogram': LineStyle(line_dash=LineDash.vbar, vbar_base=0.0, vbar_up_color=Colors.bull_color, vbar_down_color=Colors.bear_color)})
    def adaptive_macd(self, length: int = 14, fast_period: int = 12, slow_period: int = 26, signal_period: int = 9, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.adaptive_macd`（3 条线）
---------
参数: `length`=14, `fast_period`=12, `slow_period`=26, `signal_period`=9, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['adaptive_momentum_oscillator_1', 'adaptive_momentum_oscillator_2'])
    def adaptive_momentum_oscillator(self, length: int | None = None, smoothing_length: int | None = None, **kwargs) -> IndFrame:
        """`vta.adaptive_momentum_oscillator`（2 条线）
---------
参数: `length`=None, `smoothing_length`=None
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['adosc'])
    def adosc(self, short_period: int = 12, long_period: int = 26, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.adosc`（1 条线）
---------
参数: `short_period`=12, `long_period`=26, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, high, low, volume"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['advance_decline_line'])
    def advance_decline_line(self, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.advance_decline_line`（1 条线）
---------
参数: `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['adx'])
    def adx(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.adx`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, high, low"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['adxr'])
    def adxr(self, period: int | None = None, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.adxr`（1 条线）
---------
参数: `period`=None, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, high, low"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['alphatrend_1', 'alphatrend_2'])
    def alphatrend(self, coeff: float = 1.0, period: int = 14, no_volume: bool = False, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.alphatrend`（2 条线）
---------
参数: `coeff`=1.0, `period`=14, `no_volume`=False, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, high, low, open, volume"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['ao'])
    def ao(self, short_period: int = 12, long_period: int = 26, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.ao`（1 条线）
---------
参数: `short_period`=12, `long_period`=26, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: high, low"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['apo'])
    def apo(self, short_period: int = 12, long_period: int = 26, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.apo`（1 条线）
---------
参数: `short_period`=12, `long_period`=26, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['aroon_down', 'aroon_up'])
    def aroon(self, length: int = 25, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.aroon`（2 条线）
---------
参数: `length`=25, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: high, low"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['aroonosc'])
    def aroonosc(self, length: int = 25, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.aroonosc`（1 条线）
---------
参数: `length`=25, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: high, low"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['aso_1', 'aso_2'])
    def aso(self, period: int | None = None, mode: str | None = None, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.aso`（2 条线）
---------
参数: `period`=None, `mode`=None, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, high, low, open"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['atr'])
    def atr(self, length: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.atr`（1 条线）
---------
参数: `length`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, high, low"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['atr_percentile'])
    def atr_percentile(self, atr_length: int = 10, percentile_length: int = 50, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.atr_percentile`（1 条线）
---------
参数: `atr_length`=10, `percentile_length`=50, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, high, low"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['avsl'])
    def avsl(self, fast_period: int | None = None, slow_period: int | None = None, multiplier: float | None = None, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.avsl`（1 条线）
---------
参数: `fast_period`=None, `slow_period`=None, `multiplier`=None, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, low, volume"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['upper', 'middle', 'lower'])
    def bollinger_bands(self, period: int = 14, devup: float = 2.0, devdn: float = 2.0, matype: str = 'sma', devtype: int = 0, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.bollinger_bands`（3 条线）
---------
参数: `period`=14, `devup`=2.0, `devdn`=2.0, `matype`=sma, `devtype`=0, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['bop'])
    def bop(self, **kwargs) -> IndSeries:
        """`vta.bop`（1 条线）
---------
数据: close, high, low, open"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['buff_averages_1', 'buff_averages_2'])
    def buff_averages(self, fast_period: int = 12, slow_period: int = 26, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.buff_averages`（2 条线）
---------
参数: `fast_period`=12, `slow_period`=26, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, volume"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['bull_power_vs_bear_power'])
    def bull_power_vs_bear_power(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.bull_power_vs_bear_power`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, high, low, open"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['cci'])
    def cci(self, period: int = 20, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.cci`（1 条线）
---------
参数: `period`=20, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['cci_cycle'])
    def cci_cycle(self, length: int = 14, factor: float = 0.5, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.cci_cycle`（1 条线）
---------
参数: `length`=14, `factor`=0.5, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['cfo'])
    def cfo(self, period: int = 14, scalar: float = 2.0, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.cfo`（1 条线）
---------
参数: `period`=14, `scalar`=2.0, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['cg'])
    def cg(self, period: int | None = None, **kwargs) -> IndSeries:
        """`vta.cg`（1 条线）
---------
参数: `period`=None
数据: close"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['chandelier_exit_1', 'chandelier_exit_2'])
    def chandelier_exit(self, period: int | None = None, mult: str | None = None, use_close: str | None = None, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.chandelier_exit`（2 条线）
---------
参数: `period`=None, `mult`=None, `use_close`=None, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, high, low"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['cmo'])
    def cmo(self, period: int | None = None, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.cmo`（1 条线）
---------
参数: `period`=None, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['corrected_moving_average'])
    def corrected_moving_average(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.corrected_moving_average`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['correl_hl'])
    def correl_hl(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.correl_hl`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: high, low"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['cvi'])
    def cvi(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.cvi`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: high, low"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['cwma'])
    def cwma(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.cwma`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['dec_osc'])
    def dec_osc(self, hp_period: int = 125, k: float = 1.0, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.dec_osc`（1 条线）
---------
参数: `hp_period`=125, `k`=1.0, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['decycler'])
    def decycler(self, hp_period: int | None = None, k: float | None = None, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.decycler`（1 条线）
---------
参数: `hp_period`=None, `k`=None, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['dema'])
    def dema(self, period: int = 20, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.dema`（1 条线）
---------
参数: `period`=20, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['demand_index_1', 'demand_index_2'])
    def demand_index(self, len_bs: str | None = None, len_bs_ma: str | None = None, len_di_ma: str | None = None, ma_type: str | None = None, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.demand_index`（2 条线）
---------
参数: `len_bs`=None, `len_bs_ma`=None, `len_di_ma`=None, `ma_type`=None, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, high, low, volume"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['di_1', 'di_2'])
    def di(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.di`（2 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, high, low"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['didi_index_1', 'didi_index_2'])
    def didi_index(self, short_length: int | None = None, medium_length: int | None = None, long_length: int | None = None, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.didi_index`（2 条线）
---------
参数: `short_length`=None, `medium_length`=None, `long_length`=None, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap={
        'directional_imbalance_index_1': False,
        'directional_imbalance_index_2': False,
        'directional_imbalance_index_3': False,
        'directional_imbalance_index_4': False,
        'directional_imbalance_index_5': True,
        'directional_imbalance_index_6': True,
    }, lines=[
        'directional_imbalance_index_1',
        'directional_imbalance_index_2',
        'directional_imbalance_index_3',
        'directional_imbalance_index_4',
        'directional_imbalance_index_5',
        'directional_imbalance_index_6',
    ])
    def directional_imbalance_index(self, length: int = 14, period: int = 14, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.directional_imbalance_index`（6 条线）
---------
参数: `length`=14, `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: high, low"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['disparity_index'])
    def disparity_index(self, ema_period: int = 14, lookback_period: int = 14, smoothing_period: int = 9, smoothing_type: str = 'ema', kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.disparity_index`（1 条线）
---------
参数: `ema_period`=14, `lookback_period`=14, `smoothing_period`=9, `smoothing_type`=ema, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['dm_1', 'dm_2'])
    def dm(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.dm`（2 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: high, low"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['dma'])
    def dma(self, hull_length: int = 7, ema_length: int = 20, ema_gain_limit: int = 50, hull_ma_type: str = 'WMA', kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.dma`（1 条线）
---------
参数: `hull_length`=7, `ema_length`=20, `ema_gain_limit`=50, `hull_ma_type`=WMA, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['donchian_1', 'donchian_2', 'donchian_3'])
    def donchian(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.donchian`（3 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: high, low"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['donchian_channel_width'])
    def donchian_channel_width(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.donchian_channel_width`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: high, low"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['dpo'])
    def dpo(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.dpo`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['dual_ulcer_index_1', 'dual_ulcer_index_2', 'dual_ulcer_index_3'])
    def dual_ulcer_index(self, period: int = 14, auto_threshold: bool = True, threshold: float = 0.5, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.dual_ulcer_index`（3 条线）
---------
参数: `period`=14, `auto_threshold`=True, `threshold`=0.5, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['dvdiqqe_1', 'dvdiqqe_2', 'dvdiqqe_3', 'dvdiqqe_4'])
    def dvdiqqe(self, period: int | None = None, smoothing_period: int | None = None, fast_multiplier: str | None = None, slow_multiplier: str | None = None, volume_type: str | None = None, center_type: str | None = None, tick_size: str | None = None, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.dvdiqqe`（4 条线）
---------
参数: `period`=None, `smoothing_period`=None, `fast_multiplier`=None, `slow_multiplier`=None, `volume_type`=None, `center_type`=None, `tick_size`=None, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, high, low, open, volume"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['dx'])
    def dx(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.dx`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, high, low"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['dynamic_momentum_index'])
    def dynamic_momentum_index(self, rsi_period: int = 14, volatility_period: int = 5, volatility_sma_period: int = 10, upper_limit: int = 30, lower_limit: int = 5, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.dynamic_momentum_index`（1 条线）
---------
参数: `rsi_period`=14, `volatility_period`=5, `volatility_sma_period`=10, `upper_limit`=30, `lower_limit`=5, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['edcf'])
    def edcf(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.edcf`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['efi'])
    def efi(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.efi`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, volume"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['ehlers_adaptive_cg_1', 'ehlers_adaptive_cg_2'])
    def ehlers_adaptive_cg(self, alpha: float | None = None, **kwargs) -> IndFrame:
        """`vta.ehlers_adaptive_cg`（2 条线）
---------
参数: `alpha`=None
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['ehlers_autocorrelation_periodogram_1', 'ehlers_autocorrelation_periodogram_2'])
    def ehlers_autocorrelation_periodogram(self, min_period: int | None = None, max_period: int | None = None, avg_length: int | None = None, enhance: str | None = None, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.ehlers_autocorrelation_periodogram`（2 条线）
---------
参数: `min_period`=None, `max_period`=None, `avg_length`=None, `enhance`=None, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['ehlers_detrending_filter_1', 'ehlers_detrending_filter_2'])
    def ehlers_detrending_filter(self, length: int = 14, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.ehlers_detrending_filter`（2 条线）
---------
参数: `length`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['ehlers_ecema'])
    def ehlers_ecema(self, length: int = 14, gain_limit: int = 50, pine_compatible: bool = False, confirmed_only: bool = False, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.ehlers_ecema`（1 条线）
---------
参数: `length`=14, `gain_limit`=50, `pine_compatible`=False, `confirmed_only`=False, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['ehlers_fm_demodulator'])
    def ehlers_fm_demodulator(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.ehlers_fm_demodulator`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, open"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['ehlers_kama'])
    def ehlers_kama(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.ehlers_kama`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['ehlers_linear_extrapolation_predictor_1', 'ehlers_linear_extrapolation_predictor_2'])
    def ehlers_linear_extrapolation_predictor(self, high_pass_length: int | None = None, low_pass_length: int | None = None, gain: str | None = None, bars_forward: str | None = None, signal_mode: str | None = None, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.ehlers_linear_extrapolation_predictor`（2 条线）
---------
参数: `high_pass_length`=None, `low_pass_length`=None, `gain`=None, `bars_forward`=None, `signal_mode`=None, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['ehlers_pma_1', 'ehlers_pma_2'])
    def ehlers_pma(self, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.ehlers_pma`（2 条线）
---------
参数: `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['ehlers_smoothed_adaptive_momentum'])
    def ehlers_smoothed_adaptive_momentum(self, alpha: float = 0.07, cutoff: float = 8.0, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.ehlers_smoothed_adaptive_momentum`（1 条线）
---------
参数: `alpha`=0.07, `cutoff`=8.0, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['ehlers_undersampled_double_moving_average_1', 'ehlers_undersampled_double_moving_average_2'])
    def ehlers_undersampled_double_moving_average(self, fast_length: int = 6, slow_length: int = 12, sample_length: int = 5, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.ehlers_undersampled_double_moving_average`（2 条线）
---------
参数: `fast_length`=6, `slow_length`=12, `sample_length`=5, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['ehma'])
    def ehma(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.ehma`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['ema'])
    def ema(self, period: int = 20, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.ema`（1 条线）
---------
参数: `period`=20, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['emv'])
    def emv(self, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.emv`（1 条线）
---------
参数: `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, high, low, volume"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['epma'])
    def epma(self, period: int = 14, offset: int = 0, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.epma`（1 条线）
---------
参数: `period`=14, `offset`=0, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['er'])
    def er(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.er`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['eri_1', 'eri_2'])
    def eri(self, period: int = 14, ma_type: str = 'ema', kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.eri`（2 条线）
---------
参数: `period`=14, `ma_type`=ema, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, high, low"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['ewma_volatility'])
    def ewma_volatility(self, lambda_: float = 0.94, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.ewma_volatility`（1 条线）
---------
参数: `lambda_`=0.94, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['fisher_1', 'fisher_2'])
    def fisher(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.fisher`（2 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: high, low"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['fosc'])
    def fosc(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.fosc`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['fractal_dimension_index'])
    def fractal_dimension_index(self, length: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.fractal_dimension_index`（1 条线）
---------
参数: `length`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['fwma'])
    def fwma(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.fwma`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['garman_klass_volatility'])
    def garman_klass_volatility(self, lookback: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.garman_klass_volatility`（1 条线）
---------
参数: `lookback`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, high, low, open"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['gatorosc_1', 'gatorosc_2', 'gatorosc_3', 'gatorosc_4'])
    def gatorosc(self, jaws_length: int = 13, jaws_shift: int = 8, teeth_length: int = 8, teeth_shift: int = 5, lips_length: int = 5, lips_shift: int = 3, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.gatorosc`（4 条线）
---------
参数: `jaws_length`=13, `jaws_shift`=8, `teeth_length`=8, `teeth_shift`=5, `lips_length`=5, `lips_shift`=3, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['gmma_oscillator_1', 'gmma_oscillator_2'])
    def gmma_oscillator(self, gmma_type: str = 'guppy', smooth_length: int = 1, signal_length: int = 13, anchor_minutes: int = 0, interval_minutes: str | None = None, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.gmma_oscillator`（2 条线）
---------
参数: `gmma_type`=guppy, `smooth_length`=1, `signal_length`=13, `anchor_minutes`=0, `interval_minutes`=None, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['gopalakrishnan_range_index'])
    def gopalakrishnan_range_index(self, length: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.gopalakrishnan_range_index`（1 条线）
---------
参数: `length`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: high, low"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['highpass'])
    def highpass(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.highpass`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['historical_volatility'])
    def historical_volatility(self, lookback: int = 20, annualization_days: float = 250.0, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.historical_volatility`（1 条线）
---------
参数: `lookback`=20, `annualization_days`=250.0, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['historical_volatility_percentile_1', 'historical_volatility_percentile_2'])
    def historical_volatility_percentile(self, length: int = 14, annual_length: int = 252, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.historical_volatility_percentile`（2 条线）
---------
参数: `length`=14, `annual_length`=252, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['hma'])
    def hma(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.hma`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['macd', 'signal', 'histogram'], linestyle={'histogram': LineStyle(line_dash=LineDash.vbar, vbar_base=0.0, vbar_up_color=Colors.bull_color, vbar_down_color=Colors.bear_color)})
    def impulse_macd(self, length_ma: int = 34, length_signal: int = 9, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.impulse_macd`（3 条线）
---------
参数: `length_ma`=34, `length_signal`=9, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, high, low"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['intraday_momentum_index_1', 'intraday_momentum_index_2', 'intraday_momentum_index_3', 'intraday_momentum_index_4'])
    def intraday_momentum_index(self, length: int | None = None, length_ma: str | None = None, mult: str | None = None, length_bb: str | None = None, apply_smoothing: str | None = None, low_band: str | None = None, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.intraday_momentum_index`（4 条线）
---------
参数: `length`=None, `length_ma`=None, `mult`=None, `length_bb`=None, `apply_smoothing`=None, `low_band`=None, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, open"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['jma'])
    def jma(self, period: int = 14, phase: float = 50.0, power: int = 2, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.jma`（1 条线）
---------
参数: `period`=14, `phase`=50.0, `power`=2, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['jsa'])
    def jsa(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.jsa`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['kairi_relative_index'])
    def kairi_relative_index(self, length: int = 14, ma_type: str = 'SMA', kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.kairi_relative_index`（1 条线）
---------
参数: `length`=14, `ma_type`=SMA, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, volume"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['kama'])
    def kama(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.kama`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=[
        'kase_peak_oscillator_with_divergences_1',
        'kase_peak_oscillator_with_divergences_2',
        'kase_peak_oscillator_with_divergences_3',
        'kase_peak_oscillator_with_divergences_4',
        'kase_peak_oscillator_with_divergences_5',
        'kase_peak_oscillator_with_divergences_6',
        'kase_peak_oscillator_with_divergences_7',
        'kase_peak_oscillator_with_divergences_8',
        'kase_peak_oscillator_with_divergences_9',
    ])
    def kase_peak_oscillator_with_divergences(self, deviations: str | None = None, short_cycle: str | None = None, long_cycle: str | None = None, sensitivity: str | None = None, all_peaks_mode: str | None = None, lb_r: str | None = None, lb_l: str | None = None, range_upper: str | None = None, range_lower: str | None = None, plot_bull: str | None = None, plot_hidden_bull: str | None = None, plot_bear: str | None = None, plot_hidden_bear: str | None = None, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.kase_peak_oscillator_with_divergences`（9 条线）
---------
参数: `deviations`=None, `short_cycle`=None, `long_cycle`=None, `sensitivity`=None, `all_peaks_mode`=None, `lb_r`=None, `lb_l`=None, `range_upper`=None, `range_lower`=None, `plot_bull`=None, `plot_hidden_bull`=None, `plot_bear`=None, `plot_hidden_bear`=None, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, high, low"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['kaufmanstop'])
    def kaufmanstop(self, period: int = 14, mult: float = 2.0, direction: str = 'long', ma_type: str = 'sma', kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.kaufmanstop`（1 条线）
---------
参数: `period`=14, `mult`=2.0, `direction`=long, `ma_type`=sma, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: high, low"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['k', 'd', 'j'])
    def kdj(self, fast_k_period: int = 9, slow_k_period: int = 3, slow_k_ma_type: str = 'sma', slow_d_period: int = 3, slow_d_ma_type: str = 'sma', kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.kdj`（3 条线）
---------
参数: `fast_k_period`=9, `slow_k_period`=3, `slow_k_ma_type`=sma, `slow_d_period`=3, `slow_d_ma_type`=sma, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, high, low"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['keltner_1', 'keltner_2', 'keltner_3'])
    def keltner(self, period: int = 14, multiplier: float = 3.0, ma_type: str = 'ema', kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.keltner`（3 条线）
---------
参数: `period`=14, `multiplier`=3.0, `ma_type`=ema, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, high, low"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['keltner_channel_width_oscillator_1', 'keltner_channel_width_oscillator_2'])
    def keltner_channel_width_oscillator(self, length: int = 14, multiplier: float = 3.0, use_exponential: bool = True, bands_style: str = 'Average True Range', atr_length: int = 10, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.keltner_channel_width_oscillator`（2 条线）
---------
参数: `length`=14, `multiplier`=3.0, `use_exponential`=True, `bands_style`=Average True Range, `atr_length`=10, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, high, low"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['kst_1', 'kst_2'])
    def kst(self, sma_period1: str | None = None, sma_period2: str | None = None, sma_period3: str | None = None, sma_period4: str | None = None, roc_period1: str | None = None, roc_period2: str | None = None, roc_period3: str | None = None, roc_period4: str | None = None, signal_period: int | None = None, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.kst`（2 条线）
---------
参数: `sma_period1`=None, `sma_period2`=None, `sma_period3`=None, `sma_period4`=None, `roc_period1`=None, `roc_period2`=None, `roc_period3`=None, `roc_period4`=None, `signal_period`=None, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['kurtosis'])
    def kurtosis(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.kurtosis`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['kvo'])
    def kvo(self, short_period: int | None = None, long_period: int | None = None, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.kvo`（1 条线）
---------
参数: `short_period`=None, `long_period`=None, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, high, low, volume"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['l1_ehlers_phasor'])
    def l1_ehlers_phasor(self, domestic_cycle_length: int = 15, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.l1_ehlers_phasor`（1 条线）
---------
参数: `domestic_cycle_length`=15, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['l2_ehlers_signal_to_noise'])
    def l2_ehlers_signal_to_noise(self, smooth_period: int = 10, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.l2_ehlers_signal_to_noise`（1 条线）
---------
参数: `smooth_period`=10, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, high, low"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['linear_correlation_oscillator'])
    def linear_correlation_oscillator(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.linear_correlation_oscillator`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['linear_regression_intensity'])
    def linear_regression_intensity(self, lookback_period: int = 12, range_tolerance: float = 90.0, linreg_length: int = 90, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.linear_regression_intensity`（1 条线）
---------
参数: `lookback_period`=12, `range_tolerance`=90.0, `linreg_length`=90, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['linearreg_angle'])
    def linearreg_angle(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.linearreg_angle`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['linearreg_intercept'])
    def linearreg_intercept(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.linearreg_intercept`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['linearreg_slope'])
    def linearreg_slope(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.linearreg_slope`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['linreg'])
    def linreg(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.linreg`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['maaq'])
    def maaq(self, period: int = 14, fast_period: int = 12, slow_period: int = 26, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.maaq`（1 条线）
---------
参数: `period`=14, `fast_period`=12, `slow_period`=26, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['mab_1', 'mab_2', 'mab_3'])
    def mab(self, fast_period: int = 12, slow_period: int = 26, devup: float = 1.0, devdn: float = 1.0, fast_ma_type: str = 'sma', slow_ma_type: str = 'sma', kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.mab`（3 条线）
---------
参数: `fast_period`=12, `slow_period`=26, `devup`=1.0, `devdn`=1.0, `fast_ma_type`=sma, `slow_ma_type`=sma, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['macd_wave_signal_pro_1', 'macd_wave_signal_pro_2', 'macd_wave_signal_pro_3', 'macd_wave_signal_pro_4'])
    def macd_wave_signal_pro(self, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.macd_wave_signal_pro`（4 条线）
---------
参数: `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, high, low, open"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['market_meanness_index_1', 'market_meanness_index_2'])
    def market_meanness_index(self, length: int = 14, source_mode: str = 'Price', kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.market_meanness_index`（2 条线）
---------
参数: `length`=14, `source_mode`=Price, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, open"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['marketefi'])
    def marketefi(self, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.marketefi`（1 条线）
---------
参数: `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: high, low, volume"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['mass'])
    def mass(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.mass`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: high, low"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['mean_ad'])
    def mean_ad(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.mean_ad`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['medium_ad'])
    def medium_ad(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.medium_ad`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['medprice'])
    def medprice(self, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.medprice`（1 条线）
---------
参数: `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: high, low"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['midpoint'])
    def midpoint(self, period: int | None = None, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.midpoint`（1 条线）
---------
参数: `period`=None, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['midprice'])
    def midprice(self, period: int = 20, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.midprice`（1 条线）
---------
参数: `period`=20, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: high, low"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['mod_god_mode_1', 'mod_god_mode_2', 'mod_god_mode_3'])
    def mod_god_mode(self, n1: str | None = None, n2: str | None = None, n3: str | None = None, mode: str | None = None, use_volume: str | None = None, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.mod_god_mode`（3 条线）
---------
参数: `n1`=None, `n2`=None, `n3`=None, `mode`=None, `use_volume`=None, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, high, low, volume"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['mom'])
    def mom(self, period: int = 10, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.mom`（1 条线）
---------
参数: `period`=10, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['momentum_ratio_oscillator_1', 'momentum_ratio_oscillator_2'])
    def momentum_ratio_oscillator(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.momentum_ratio_oscillator`（2 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['msw_1', 'msw_2'])
    def msw(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.msw`（2 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['mwdx'])
    def mwdx(self, factor: float = 0.5, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.mwdx`（1 条线）
---------
参数: `factor`=0.5, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['nadaraya_watson_envelope_1', 'nadaraya_watson_envelope_2'])
    def nadaraya_watson_envelope(self, bandwidth: float = 8.0, multiplier: float = 3.0, lookback: int = 500, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.nadaraya_watson_envelope`（2 条线）
---------
参数: `bandwidth`=8.0, `multiplier`=3.0, `lookback`=500, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['nama'])
    def nama(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.nama`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['natr'])
    def natr(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.natr`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, high, low"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['nma'])
    def nma(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.nma`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['nonlinear_regression_zero_lag_moving_average_1', 'nonlinear_regression_zero_lag_moving_average_2'])
    def nonlinear_regression_zero_lag_moving_average(self, zlma_period: int = 15, regression_period: int = 15, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.nonlinear_regression_zero_lag_moving_average`（2 条线）
---------
参数: `zlma_period`=15, `regression_period`=15, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=[
        'normalized_volume_true_range_1',
        'normalized_volume_true_range_2',
        'normalized_volume_true_range_3',
        'normalized_volume_true_range_4',
        'normalized_volume_true_range_5',
    ])
    def normalized_volume_true_range(self, true_range_style: str | None = None, outlier_range: str | None = None, atr_length: int | None = None, volume_length: int | None = None, **kwargs) -> IndFrame:
        """`vta.normalized_volume_true_range`（5 条线）
---------
参数: `true_range_style`=None, `outlier_range`=None, `atr_length`=None, `volume_length`=None
数据: close, high, low, open, volume"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['nvi'])
    def nvi(self, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.nvi`（1 条线）
---------
参数: `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, volume"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['obv'])
    def obv(self, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.obv`（1 条线）
---------
参数: `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, volume"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['on_balance_volume_oscillator_1', 'on_balance_volume_oscillator_2'])
    def on_balance_volume_oscillator(self, obv_length: int = 20, ema_length: int = 9, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.on_balance_volume_oscillator`（2 条线）
---------
参数: `obv_length`=20, `ema_length`=9, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, volume"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['ott'])
    def ott(self, period: int = 14, percent: float = 0.1, ma_type: str = 'VAR', kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.ott`（1 条线）
---------
参数: `period`=14, `percent`=0.1, `ma_type`=VAR, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['parkinson_volatility_1', 'parkinson_volatility_2'])
    def parkinson_volatility(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.parkinson_volatility`（2 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: high, low"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['percentile_nearest_rank'])
    def percentile_nearest_rank(self, length: int = 14, percentage: float = 50.0, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.percentile_nearest_rank`（1 条线）
---------
参数: `length`=14, `percentage`=50.0, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['pivot_1', 'pivot_2', 'pivot_3', 'pivot_4', 'pivot_5', 'pivot_6', 'pivot_7', 'pivot_8', 'pivot_9'])
    def pivot(self, mode: int = 3, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.pivot`（9 条线）
---------
参数: `mode`=3, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, high, low, open"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['pma_1', 'pma_2'])
    def pma(self, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.pma`（2 条线）
---------
参数: `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['possible_rsi_1', 'possible_rsi_2', 'possible_rsi_3', 'possible_rsi_4'])
    def possible_rsi(self, period: int = 14, rsi_mode: str = 'regular', norm_period: int = 100, normalization_mode: str = 'gaussian_fisher', normalization_length: int = 15, nonlag_period: int = 15, dynamic_zone_period: int = 20, buy_probability: float = 0.2, sell_probability: float = 0.2, signal_type: str = 'zeroline_crossover', run_highpass: bool = False, highpass_period: int = 15, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.possible_rsi`（4 条线）
---------
参数: `period`=14, `rsi_mode`=regular, `norm_period`=100, `normalization_mode`=gaussian_fisher, `normalization_length`=15, `nonlag_period`=15, `dynamic_zone_period`=20, `buy_probability`=0.2, `sell_probability`=0.2, `signal_type`=zeroline_crossover, `run_highpass`=False, `highpass_period`=15, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['ppo'])
    def ppo(self, fast_period: int | None = None, slow_period: int | None = None, ma_type: str | None = None, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.ppo`（1 条线）
---------
参数: `fast_period`=None, `slow_period`=None, `ma_type`=None, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['premier_rsi_oscillator'])
    def premier_rsi_oscillator(self, rsi_length: int | None = None, stoch_length: int | None = None, smooth_length: int | None = None, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.premier_rsi_oscillator`（1 条线）
---------
参数: `rsi_length`=None, `stoch_length`=None, `smooth_length`=None, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['pretty_good_oscillator'])
    def pretty_good_oscillator(self, length: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.pretty_good_oscillator`（1 条线）
---------
参数: `length`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, high, low"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['price_density_market_noise_1', 'price_density_market_noise_2'])
    def price_density_market_noise(self, length: int = 14, eval_period: int = 200, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.price_density_market_noise`（2 条线）
---------
参数: `length`=14, `eval_period`=200, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, high, low"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['projection_oscillator_1', 'projection_oscillator_2'])
    def projection_oscillator(self, length: int = 14, smooth_length: int = 4, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.projection_oscillator`（2 条线）
---------
参数: `length`=14, `smooth_length`=4, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, high, low"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['psychological_line'])
    def psychological_line(self, length: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.psychological_line`（1 条线）
---------
参数: `length`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['pvi'])
    def pvi(self, initial_value: str | None = None, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.pvi`（1 条线）
---------
参数: `initial_value`=None, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, volume"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['pwma'])
    def pwma(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.pwma`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['qqe_1', 'qqe_2'])
    def qqe(self, rsi_period: int = 14, smoothing_factor: int = 5, fast_factor: float = 4.236, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.qqe`（2 条线）
---------
参数: `rsi_period`=14, `smoothing_factor`=5, `fast_factor`=4.236, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['qstick'])
    def qstick(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.qstick`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, open"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['range_filter_1', 'range_filter_2', 'range_filter_3'])
    def range_filter(self, range_size: float = 2.618, range_period: int = 14, smooth_range: bool = True, smooth_period: int = 27, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.range_filter`（3 条线）
---------
参数: `range_size`=2.618, `range_period`=14, `smooth_range`=True, `smooth_period`=27, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['rank_correlation_index'])
    def rank_correlation_index(self, length: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.rank_correlation_index`（1 条线）
---------
参数: `length`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['reflex'])
    def reflex(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.reflex`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['roc'])
    def roc(self, period: int = 10, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.roc`（1 条线）
---------
参数: `period`=10, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['rocp'])
    def rocp(self, period: int = 10, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.rocp`（1 条线）
---------
参数: `period`=10, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['rocr'])
    def rocr(self, period: int = 10, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.rocr`（1 条线）
---------
参数: `period`=10, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['rogers_satchell_volatility_1', 'rogers_satchell_volatility_2'])
    def rogers_satchell_volatility(self, lookback: int = 8, signal_length: int = 8, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.rogers_satchell_volatility`（2 条线）
---------
参数: `lookback`=8, `signal_length`=8, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, high, low, open"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['rolling_skewness_kurtosis_1', 'rolling_skewness_kurtosis_2'])
    def rolling_skewness_kurtosis(self, length: int = 14, smooth_length: int = 3, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.rolling_skewness_kurtosis`（2 条线）
---------
参数: `length`=14, `smooth_length`=3, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['rolling_z_score_trend_1', 'rolling_z_score_trend_2'])
    def rolling_z_score_trend(self, lookback_period: int = 20, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.rolling_z_score_trend`（2 条线）
---------
参数: `lookback_period`=20, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['rsi'])
    def rsi(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.rsi`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['rsx'])
    def rsx(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.rsx`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['sar'])
    def sar(self, acceleration: str | None = None, maximum: str | None = None, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.sar`（1 条线）
---------
参数: `acceleration`=None, `maximum`=None, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: high, low"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['sgf'])
    def sgf(self, period: int = 14, poly_order: int = 2, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.sgf`（1 条线）
---------
参数: `period`=14, `poly_order`=2, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['sinwma'])
    def sinwma(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.sinwma`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['sma'])
    def sma(self, period: int = 20, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.sma`（1 条线）
---------
参数: `period`=20, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['smma'])
    def smma(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.smma`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['squeeze_momentum_2', 'squeeze_momentum_3'])
    def squeeze_momentum(self, length_bb: int = 20, mult_bb: float = 2.0, length_kc: int = 20, mult_kc: float = 1.5, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.squeeze_momentum`（2 条线）
---------
参数: `length_bb`=20, `mult_bb`=2.0, `length_kc`=20, `mult_kc`=1.5, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, high, low"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['sqwma'])
    def sqwma(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.sqwma`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['srwma'])
    def srwma(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.srwma`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['stc'])
    def stc(self, fast_period: int = 12, slow_period: int = 26, k_period: int = 14, d_period: int = 3, fast_ma_type: str = 'ema', slow_ma_type: str = 'ema', kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.stc`（1 条线）
---------
参数: `fast_period`=12, `slow_period`=26, `k_period`=14, `d_period`=3, `fast_ma_type`=ema, `slow_ma_type`=ema, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['k', 'd'])
    def stoch(self, fastk_period: int = 14, slowk_period: int = 3, slowk_ma_type: str = 'sma', slowd_period: int = 3, slowd_ma_type: str = 'sma', kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.stoch`（2 条线）
---------
参数: `fastk_period`=14, `slowk_period`=3, `slowk_ma_type`=sma, `slowd_period`=3, `slowd_ma_type`=sma, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, high, low"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['k', 'd'])
    def stochastic_connors_rsi(self, stoch_length: int = 3, smooth_k: int = 3, smooth_d: int = 3, rsi_length: int = 3, updown_length: int = 2, roc_length: int = 100, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.stochastic_connors_rsi`（2 条线）
---------
参数: `stoch_length`=3, `smooth_k`=3, `smooth_d`=3, `rsi_length`=3, `updown_length`=2, `roc_length`=100, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['k', 'd'])
    def stochastic_money_flow_index(self, stoch_k_length: int = 14, stoch_k_smooth: int = 3, stoch_d_smooth: int = 3, mfi_length: int = 14, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.stochastic_money_flow_index`（2 条线）
---------
参数: `stoch_k_length`=14, `stoch_k_smooth`=3, `stoch_d_smooth`=3, `mfi_length`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, volume"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['k', 'd'])
    def stochf(self, fastk_period: int | None = None, fastd_period: int | None = None, fastd_matype: str | None = None, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.stochf`（2 条线）
---------
参数: `fastk_period`=None, `fastd_period`=None, `fastd_matype`=None, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, high, low"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['supersmoother'])
    def supersmoother(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.supersmoother`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['supersmoother_3_pole'])
    def supersmoother_3_pole(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.supersmoother_3_pole`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['supertrend_1'])
    def supertrend(self, period: int = 14, factor: float = 0.5, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.supertrend`（1 条线）
---------
参数: `period`=14, `factor`=0.5, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, high, low"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['swma'])
    def swma(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.swma`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['tema'])
    def tema(self, period: int = 20, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.tema`（1 条线）
---------
参数: `period`=20, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['tilson'])
    def tilson(self, period: int = 14, volume_factor: str | None = None, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.tilson`（1 条线）
---------
参数: `period`=14, `volume_factor`=None, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['trend_continuation_factor_1', 'trend_continuation_factor_2'])
    def trend_continuation_factor(self, length: int = 14, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.trend_continuation_factor`（2 条线）
---------
参数: `length`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['trend_direction_force_index'])
    def trend_direction_force_index(self, length: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.trend_direction_force_index`（1 条线）
---------
参数: `length`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['trend_follower'])
    def trend_follower(self, matype: str = 'ema', trend_period: int = 20, ma_period: int = 20, channel_rate_percent: float = 1.0, use_linear_regression: bool = True, linear_regression_period: int = 5, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.trend_follower`（1 条线）
---------
参数: `matype`=ema, `trend_period`=20, `ma_period`=20, `channel_rate_percent`=1.0, `use_linear_regression`=True, `linear_regression_period`=5, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, high, low, volume"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['trend_trigger_factor'])
    def trend_trigger_factor(self, length: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.trend_trigger_factor`（1 条线）
---------
参数: `length`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: high, low"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['trendflex'])
    def trendflex(self, period: int | None = None, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.trendflex`（1 条线）
---------
参数: `period`=None, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['trima'])
    def trima(self, period: int = 20, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.trima`（1 条线）
---------
参数: `period`=20, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['trix'])
    def trix(self, period: int = 10, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.trix`（1 条线）
---------
参数: `period`=10, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['tsf'])
    def tsf(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.tsf`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['tsi'])
    def tsi(self, long_period: int = 26, short_period: int = 12, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.tsi`（1 条线）
---------
参数: `long_period`=26, `short_period`=12, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['ttm_squeeze_1', 'ttm_squeeze_2'])
    def ttm_squeeze(self, length: int = 14, bb_mult: float = 2.0, kc_mult_high: float = 1.0, kc_mult_mid: float = 1.5, kc_mult_low: float = 2.0, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.ttm_squeeze`（2 条线）
---------
参数: `length`=14, `bb_mult`=2.0, `kc_mult_high`=1.0, `kc_mult_mid`=1.5, `kc_mult_low`=2.0, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, high, low"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['ttm_trend'])
    def ttm_trend(self, period: int = 14, kernel=None, **kwargs) -> IndSeries:
        """`vta.ttm_trend`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['twiggs_money_flow_1', 'twiggs_money_flow_2'])
    def twiggs_money_flow(self, length: int = 14, smoothing_length: int = 14, ma_type: str = 'WMA', kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.twiggs_money_flow`（2 条线）
---------
参数: `length`=14, `smoothing_length`=14, `ma_type`=WMA, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, high, low, volume"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['ui'])
    def ui(self, period: int = 14, scalar: float = 2.0, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.ui`（1 条线）
---------
参数: `period`=14, `scalar`=2.0, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['ultosc'])
    def ultosc(self, timeperiod1: str | None = None, timeperiod2: str | None = None, timeperiod3: str | None = None, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.ultosc`（1 条线）
---------
参数: `timeperiod1`=None, `timeperiod2`=None, `timeperiod3`=None, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, high, low"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['var'])
    def var(self, period: int = 20, nbdev: float = 1.0, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.var`（1 条线）
---------
参数: `period`=20, `nbdev`=1.0, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['velocity'])
    def velocity(self, length: int = 14, smooth_length: int = 5, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.velocity`（1 条线）
---------
参数: `length`=14, `smooth_length`=5, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['velocity_acceleration_convergence_divergence_indicator_1', 'velocity_acceleration_convergence_divergence_indicator_2'])
    def velocity_acceleration_convergence_divergence_indicator(self, length: int = 14, smooth_length: int = 5, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.velocity_acceleration_convergence_divergence_indicator`（2 条线）
---------
参数: `length`=14, `smooth_length`=5, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['vertical_horizontal_filter'])
    def vertical_horizontal_filter(self, length: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.vertical_horizontal_filter`（1 条线）
---------
参数: `length`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['vlma'])
    def vlma(self, min_period: int = 5, max_period: int = 50, matype: str = 'sma', devtype: int = 0, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.vlma`（1 条线）
---------
参数: `min_period`=5, `max_period`=50, `matype`=sma, `devtype`=0, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['volatility_quality_index_1', 'volatility_quality_index_2', 'volatility_quality_index_3'])
    def volatility_quality_index(self, fast_length: int = 9, slow_length: int = 200, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.volatility_quality_index`（3 条线）
---------
参数: `fast_length`=9, `slow_length`=200, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, high, low, open"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['volatility_ratio_adaptive_rsx_1', 'volatility_ratio_adaptive_rsx_2'])
    def volatility_ratio_adaptive_rsx(self, period: int = 14, speed: float = 0.5, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.volatility_ratio_adaptive_rsx`（2 条线）
---------
参数: `period`=14, `speed`=0.5, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['volume_weighted_rsi'])
    def volume_weighted_rsi(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.volume_weighted_rsi`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, volume"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['k', 'd'])
    def volume_weighted_stochastic_rsi(self, rsi_length: int = 14, stoch_length: int = 14, k_length: int = 3, d_length: int = 3, ma_type: str = 'WSMA', kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.volume_weighted_stochastic_rsi`（2 条线）
---------
参数: `rsi_length`=14, `stoch_length`=14, `k_length`=3, `d_length`=3, `ma_type`=WSMA, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, volume"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['volume_zone_oscillator'])
    def volume_zone_oscillator(self, length: int = 14, intraday_smoothing: bool = True, noise_filter: int = 4, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.volume_zone_oscillator`（1 条线）
---------
参数: `length`=14, `intraday_smoothing`=True, `noise_filter`=4, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, volume"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['vosc'])
    def vosc(self, short_period: int = 12, long_period: int = 26, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.vosc`（1 条线）
---------
参数: `short_period`=12, `long_period`=26, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['voss_1', 'voss_2'])
    def voss(self, period: int = 14, predict: int = 3, bandwidth: float = 0.25, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.voss`（2 条线）
---------
参数: `period`=14, `predict`=3, `bandwidth`=0.25, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['vpt'])
    def vpt(self, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.vpt`（1 条线）
---------
参数: `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, volume"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['wad'])
    def wad(self, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.wad`（1 条线）
---------
参数: `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, high, low"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['wclprice'])
    def wclprice(self, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.wclprice`（1 条线）
---------
参数: `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, high, low"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['wilders'])
    def wilders(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.wilders`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['willr'])
    def willr(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.willr`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, high, low"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['wma'])
    def wma(self, period: int = 20, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.wma`（1 条线）
---------
参数: `period`=20, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['zig_zag_channels_1', 'zig_zag_channels_2', 'zig_zag_channels_3'])
    def zig_zag_channels(self, length: int = 14, extend: bool = True, kernel: str | None = None, **kwargs) -> IndFrame:
        """`vta.zig_zag_channels`（3 条线）
---------
参数: `length`=14, `extend`=True, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close, high, low, open"""
        ...
    @tobtind(lib="vta", overlap=True, lines=['zlema'])
    def zlema(self, period: int = 14, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.zlema`（1 条线）
---------
参数: `period`=14, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    @tobtind(lib="vta", overlap=False, lines=['zscore'])
    def zscore(self, period: int = 14, ma_type: str = 'sma', nbdev: float = 1.0, devtype: int = 0, kernel: str | None = None, **kwargs) -> IndSeries:
        """`vta.zscore`（1 条线）
---------
参数: `period`=14, `ma_type`=sma, `nbdev`=1.0, `devtype`=0, `kernel`=None
  - `kernel`：计算内核（Rust 后端）：`None`/`'auto'` = 自动挑最好的；`'scalar'` = 纯标量（任何 CPU 都能跑）；`'avx2'` / `'avx512'` = SIMD 内核，**只有该 wheel 编进对应指令集**才可用（否则库抛 `AVX2 kernel not compiled in this build`）。结果与内核无关（数值完全一致），只影响速度
数据: close"""
        ...
    #: 数据不全 / 不是指标 → desk 不显示（方法仍在）
    NON_KLINE_INDICATORS = ['sar', 'ttm_trend']
    #: 建议信号（目录 / 技术分析用；**想改就改这张表** ✓）
    SIGNALS = {
        'adx': {'adx': Threshold(50, 1, label='adx 在 50 上方看多')},
        'adxr': {'adxr': Threshold(50, 1, label='adxr 在 50 上方看多')},
        'aroon': {'aroon_down': Threshold(50, 1, label='aroon_down 在 50 上方看多'), 'aroon_up': Threshold(50, 1, label='aroon_up 在 50 上方看多')},
        'aroonosc': {'aroonosc': Compare(-2, 1, label='aroonosc 高于前一根看多')},
        'atr': {'atr': Compare(-2, 1, label='atr 高于前一根看多')},
        'cci': {'cci': Compare(-2, 1, label='cci 高于前一根看多')},
        'dx': {'dx': Threshold(50, 1, label='dx 在 50 上方看多')},
        'ema': {'ema': Compare(-2, 1, label='ema 高于前一根看多')},
        'mom': {'mom': Compare(-2, 1, label='mom 高于前一根看多')},
        'obv': {'obv': Compare(-2, 1, label='obv 高于前一根看多')},
        'roc': {'roc': Compare(-2, 1, label='roc 高于前一根看多')},
        'rsi': {'rsi': Threshold(50, 1, label='rsi 在 50 上方看多')},
        'sma': {'sma': Compare(-2, 1, label='sma 高于前一根看多')},
        'stoch': {'k': Threshold(50, 1, label='k 在 50 上方看多'), 'd': Threshold(50, 1, label='d 在 50 上方看多')},
        'supertrend': {'supertrend_1': Compare(-2, 1, label='supertrend_1 高于前一根看多')},
        'trix': {'trix': Compare(-2, 1, label='trix 高于前一根看多')},
        'ultosc': {'ultosc': Threshold(50, 1, label='ultosc 在 50 上方看多')},
        'willr': {'willr': Compare(-2, 1, label='willr 高于前一根看多')},
        'wma': {'wma': Compare(-2, 1, label='wma 高于前一根看多')},
    }
