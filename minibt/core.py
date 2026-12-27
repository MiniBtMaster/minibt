from __future__ import annotations  # noqa
import re
# from ast import arg
from typing import TYPE_CHECKING
from .ta import *
from .ta import _rolling_mad
from .indicators import core_algos as _core_algos
# `ta.py` 现在延迟导入 pandas_ta（加快 `import minibt`）；
# 这里在 core 加载时再取（core 本身是惰性加载的）。
from pandas_ta.core import AnalysisIndicators
from pandas.api.types import is_datetime64_any_dtype
from .ta_ import PairTrading, Factors
if TYPE_CHECKING:
    import tulipy  # noqa
    import talib as Talib

    from finta import TA as FinTa

    class BtObject(object):  # noqa
        # pyright: ignore[reportUninitializedInstanceVariable]
        _df: pd.DataFrame | pd.Series | None
        # pyright: ignore[reportUninitializedInstanceVariable]
        pandas_object: pd.DataFrame | pd.Series | None


from .core_helpers import (is_bt_ind_type, isminibtobject, get_factors_df,
                           get_data, get_tqta_dataframe, _get_column_,
                           _ti_get_data, _get_data_, _finta_get_data)


@pd.api.extensions.register_series_accessor("ta")
# class SeriesIndicators(BasePandasObject, LazyImport):
class SeriesIndicators(LazyImport):
    _indicator_cache = {}  # noqa
    _df = pd.Series()

    def __init__(self, pandas_obj):
        self._validate(pandas_obj)
        self._df = pandas_obj

    @staticmethod
    def _validate(obj: pd.Series):
        if not isinstance(obj, pd.Series):
            raise AttributeError(  # noqa
                "[X] Must be either a Pandas Series.")

    def __getattr__(self, name):
        """优化：拦截指标方法调用，添加缓存机制"""
        if name in self._indicator_cache:
            return self._indicator_cache[name]
        else:  # 检查CoreFunc是否有该方法
            if hasattr(CoreFunc, name):
                method = getattr(CoreFunc, name)
                # 缓存方法
                self._indicator_cache[name] = method
                # 返回缓存的方法
                return self._indicator_cache[name]

        # 其他属性和方法正常处理
        # pyright: ignore[reportUnknownMemberType]
        return super().__getattr__(name)


def length(self) -> int:
    return len(self._df)


# 设置AnalysisIndicators类的__getattr__方法
setattr(AnalysisIndicators, "_indicator_cache", {})  # noqa
setattr(AnalysisIndicators, '__getattr__', SeriesIndicators.__getattr__)  # noqa

# pyright: ignore[reportAttributeAccessIssue]
AnalysisIndicators.length = property(length)
# pyright: ignore[reportAttributeAccessIssue]
SeriesIndicators.length = property(length)
setattr(AnalysisIndicators, '_get_column_', _get_column_)  # noqa
setattr(SeriesIndicators, '_get_column_', _get_column_)  # noqa
setattr(AnalysisIndicators, '_get_data_', _get_data_)  # noqa
setattr(SeriesIndicators, '_get_data_', _get_data_)  # noqa
setattr(AnalysisIndicators, '_finta_get_data', _finta_get_data)  # noqa
setattr(SeriesIndicators, '_finta_get_data', _finta_get_data)  # noqa
setattr(AnalysisIndicators, '_ti_get_data', _ti_get_data)  # noqa
setattr(SeriesIndicators, '_ti_get_data', _ti_get_data)  # noqa


# ---------------------------------------------------------------- Alpha
# py-alpha-lib（Rust，**可选依赖**）：`import alpha` 失败时给可读错误 ✓
# ⚠ 必须是**模块级函数**：`CoreFunc` 的方法经 pandas accessor 是**未绑定**调用
#   （`self._alpha_apply()` 会把第一个参数当成 self ✗），所以这里显式传 core。






#: `alpha.<NAME>` 的参数注解缓存（`A` = 数组；`int` / `float` = 标量）✓
_ALPHA_SIGNATURE_CACHE: dict = {}



# 兼容提示：Alpha 指标缺失时提示 py -3.12 -m pip install py-alpha-lib
# 实现内部使用 _LazyModule("alpha") 惰性加载；实现见 indicators/core_algos.py
def _alpha_apply(core, name: str, local: dict, **kwargs):
    return _core_algos.alpha_apply(core, name, local, **kwargs)


from .indicators.core_algos import (_alpha_array, _alpha_is_scalar,
                                    _alpha_signature)


# <ext-libs:helpers:begin>  ← gen_ext_libs.py 生成，勿手改
# ------------------------------------------------------- kand / wickra（第三方）
#: 合法的 `kernel`（vector-ta 的计算内核）；其它值 → 回落默认 ✓
KERNEL_VALUES = {"auto", "scalar", "avx2", "avx512"}

#: 可当作数据列的入参名（其余都当参数 ✓）
COLUMN_FIELDS = {"open", "high", "low", "close", "volume", "timestamp"}

#: 第三方库对同一列的不同叫法 ✓
COLUMN_ALIASES = {"prices": "close", "price": "close", "data": "close",
                  "input": "close", "values": "close", "series": "close",
                  "input_price": "close", "real": "close",
                  "real0": "close", "real1": "close", "primary": "close",
                  "secondary": "close", "value": "close", "source": "close",
                  "vol": "volume", "time": "timestamp", "ts": "timestamp",
                  "timestamps": "timestamp", "p_open": "open"}

#: 第三方库的调用说明：{lib: {name: {args, lines, params}}}
#: 按库放 ``minibt/indicators/_ext_specs_data/<lib>.json``，首次读取才解析 ✓
from .indicators._ext_specs import LazyExtSpecs as _LazyExtSpecs
_EXT_SPECS: dict = _LazyExtSpecs()


def _ext_apply(core, lib: str, name: str, params: dict):
    """统一调用第三方指标库（`kand` / `wickra`）✓

    * `args` 里的 `close/high/low/open/volume/timestamp` 从**调用它的数据**取；
    * 其余是参数（调用方传进来的覆盖默认值）；
    * 返回值可能是 `ndarray` / `array.array` / **tuple**（多输出）→ 统一成
      `pd.Series` 或 `pd.DataFrame`，索引对齐原数据 ✓
    """
    import importlib

    module = importlib.import_module(lib)
    spec = _EXT_SPECS[lib][name]
    frame = getattr(core, "_df", core)
    index = getattr(frame, "index", None)

    def _column(field: str):
        if field == "timestamp":
            stamps = pd.to_datetime(pd.Series(frame["datetime"]))
            return stamps.astype("int64") // 10 ** 9
        return np.ascontiguousarray(np.asarray(frame[field],
                                               dtype=np.float64))

    def _field(item: str) -> str:
        return COLUMN_ALIASES.get(item, item)

    series_params = set(spec.get("series") or [])
    merged = {**spec["params"], **(params or {})}
    # 空字符串 → 回落到**库/生成器默认值**（desk 参数框清空就是 '' ✗）
    kinds = spec.get("kinds") or {}
    for key, value in list(merged.items()):
        if isinstance(value, str):
            if not value.strip():
                merged[key] = spec["params"].get(key)
                continue
            if key == "kernel" and value.strip().lower() not in KERNEL_VALUES:
                merged[key] = spec["params"].get(key)   # 填错 → 回落默认 ✓
                continue
            kind = kinds.get(key)
            text = value.strip().lower()
            try:                                # 旧偏好 / 表单可能传 "20" ✓
                if kind == "int":
                    merged[key] = int(float(value))
                elif kind == "float":
                    merged[key] = float(value)
                elif kind == "bool":
                    merged[key] = text in ("1", "true", "yes", "on")
            except (TypeError, ValueError):
                ...
    columns = {key: _column(_field(key)) for key in spec["args"]
               if _field(key) in COLUMN_FIELDS and key not in series_params}
    call_args = [columns[item] if item in columns else merged.get(item)
                 for item in spec["args"]]
    # 需要"第二条序列"的（加减乘除 / BETA / CORREL / CROSS …）✓
    for position, item in enumerate(spec["args"]):
        if item not in (spec.get("series") or []):
            continue
        value = call_args[position]
        if value is None:
            raise ValueError(
                f"{lib}.{name} 需要第二条序列 {item}（pd.Series / np.ndarray，"
                f"长度与 K 线一致）")
        array = np.asarray(
            value.to_numpy() if hasattr(value, "to_numpy") else value,
            dtype=np.float64).ravel()
        call_args[position] = np.ascontiguousarray(array)
    if lib == "tulip_rs":
        module_name = "tulip_rs"
        package = importlib.import_module(module_name)
        engine = getattr(package.indicators, spec.get("lib_name") or name.lower())
        options = [merged.get(key, spec["params"].get(key))
                   for key in spec["params"]]
        result = engine.indicator([columns[item] for item in spec["args"]],
                                  options)
        if isinstance(result, tuple):
            result = result[0]
        return _ext_frame(result, spec, index, pad=True)
    if lib == "wickra":
        cls = getattr(module, name)
        kwargs = {key: merged.get(key, spec["params"].get(key))
                  for key in spec["params"]}
        engine = cls(**_pick_kwargs(cls, kwargs, spec["params"]))
        data_args = [value for key, value in zip(spec["args"], call_args)
                     if key in columns]
        result = engine.batch(*data_args)
    else:
        result = getattr(module, name)(*call_args)

    return _ext_frame(result, spec, index)


def _pick_kwargs(cls, kwargs: dict, defaults: dict) -> dict:
    """把参数按构造器签名过滤（各库构造参数名不完全一样 ✓）

    ⚠ `wickra` 的类是 C 扩展：`__init__` 只有 `*args/**kwargs`，
    真实参数名在 `__text_signature__` 里 → 这种情况下**全部透传**。
    """
    import inspect as _inspect

    try:
        params = _inspect.signature(cls.__init__).parameters
    except (TypeError, ValueError):
        return dict(kwargs or defaults)
    named = {key for key, param in params.items()
             if key != 'self'
             and param.kind not in (_inspect.Parameter.VAR_POSITIONAL,
                                    _inspect.Parameter.VAR_KEYWORD)}
    if not named:                      # C 扩展 → 直接传
        return dict(kwargs)
    merged = dict(kwargs)
    for key, value in defaults.items():
        merged.setdefault(key, value)
    return {key: value for key, value in merged.items() if key in named}


def _is_line_array(item) -> bool:
    """元素是不是"一条线的数组"（`ndarray` / `array.array`）✓

    `wickra.Matrix.tolist()` 得到的是 **list of list**（行）→ 不是多条线 ✗
    """
    return isinstance(item, np.ndarray) or hasattr(item, '__array__')         or hasattr(item, 'tolist')


def _ext_frame(result, spec: dict, index, pad: bool = False):
    """第三方返回值 → Series / DataFrame（索引对齐 ✓）

    三种形态都要认：

    * `tuple` → 多输出（每个元素一条线，kand 就是这种）；
    * `array.array` / `ndarray` / list（元素是数字）→ 单条线；
    * `wickra.Matrix` → `.tolist()` 后是**行优先矩阵**，按"哪一维等于输入长度"
      判定方向（`(n, k)` 要转置）✓
    """
    size = 0 if index is None else len(index)
    value = result
    if hasattr(value, 'tolist') and not isinstance(value, (list, tuple)):
        value = value.tolist()
    if isinstance(value, tuple):
        arrays = [np.asarray(item, dtype=np.float64).ravel() for item in value]
    elif isinstance(value, list) and value and all(
            _is_line_array(item) for item in value):
        # 一串 1-D 数组（tulip 各输出预热长度不一 ✓）
        arrays = [np.asarray(item, dtype=np.float64).ravel() for item in value]
    elif isinstance(value, list) and value and isinstance(
            value[0], (list, tuple, np.ndarray)):
        matrix = np.asarray(value, dtype=np.float64)
        if matrix.ndim == 1:
            arrays = [matrix]
        elif size and matrix.shape[0] == size:
            arrays = [matrix[:, position]
                      for position in range(matrix.shape[1])]
        else:
            arrays = [matrix[position] for position in range(matrix.shape[0])]
    else:
        arrays = [np.asarray(value, dtype=np.float64).ravel()]
    arrays = [np.where(np.isinf(item), np.nan, item) for item in arrays]
    if pad and size:
        padded = []
        for array in arrays:
            if 0 < array.size < size:              # 紧凑数组 → 左侧补 NaN ✓
                array = np.concatenate([np.full(size - array.size, np.nan),
                                        array])
            padded.append(array)
        arrays = padded
    keep = spec.get("idx")
    lines = spec.get("lines") or []
    if keep:
        arrays = [arrays[position] for position in keep
                  if position < len(arrays)]
    # 稀疏线（ZigZag / 斐波那契水平这类只在"拐点"有值）→ 线性插值，
    # 不然 desk 上只剩几个点、看起来"没有线"（用户 2026-11-22 反馈 ✓）
    smoothed = []
    for array in arrays:
        finite = np.isfinite(array)
        if finite.any() and finite.mean() < 0.02 and finite.sum() >= 2:
            array = pd.Series(array).interpolate(
                limit_direction="both").to_numpy(dtype=np.float64)
        smoothed.append(array)
    arrays = smoothed
    if not arrays:
        return pd.Series(dtype=np.float64, index=index)
    if len(arrays) == 1:
        return pd.Series(arrays[0], index=index)
    out = {}
    for position, line in enumerate(lines):
        if position < len(arrays) and arrays[position].size == size:
            out[line] = arrays[position]
        else:
            out[line] = np.full(size, np.nan)
    return pd.DataFrame(out, index=index)
# <ext-libs:helpers:end>

# <pta-rs:helpers:begin>  ← gen_pta_rs.py 生成，勿手改
# ------------------------------------------------------- PtaRs（pandas_ta 的 Rust 版）
def _pta_rs_arrays(core) -> dict:
    """取 OHLCV（**连续 float64**，`alpha` 只吃这种 ✓）+ 时间戳"""
    frame = getattr(core, "_df", core)
    out: dict = {"index": getattr(frame, "index", None)}
    for key in ("open", "high", "low", "close", "volume"):
        try:
            values = np.asarray(frame[key], dtype=np.float64)
        except Exception:                                        # noqa: BLE001
            values = None
        if values is not None:
            out[key] = np.ascontiguousarray(values.ravel())
    return out


def _pta_rs_day_stamps(core):
    """交易日的**日期前缀**（只有 `vwap` 用；别的指标不算，省 17 ms/次 ✓）"""
    frame = getattr(core, "_df", core)
    try:
        if isinstance(frame.index, pd.DatetimeIndex):
            return pd.Series(frame.index).dt.normalize().to_numpy()
        if "datetime" in frame:
            return pd.to_datetime(pd.Series(frame["datetime"])).dt.normalize(
                ).to_numpy()
    except Exception:                                            # noqa: BLE001
        return None
    return None


def _pta_rs_ema(values, length):
    """EMA（**SMA 种子**，α = 2/(n+1)）—— 和 TA-Lib / pandas_ta 完全一致 ✓

    `alpha.EMA` 是"从第一个值开始递归"，而 pandas_ta/TA-Lib 是"前 n 根均值当
    种子、从第 n 根开始递归"。把种子的位置替换掉再交给 Rust 即可 ✓
    """
    from .ta_ import _LazyModule

    alpha = _LazyModule("alpha")
    array = np.ascontiguousarray(np.asarray(values, dtype=np.float64).ravel())
    window = max(1, int(length))
    valid = np.isfinite(array)
    first = 0 if valid.all() else (int(np.argmax(valid)) if valid.any()
                                  else array.size)
    out = np.full(array.shape, np.nan, dtype=np.float64)
    start = first + window - 1
    if start >= array.size:
        return out
    view = array[start:]                     # 连续**视图**，不拷数据 ✓
    raw = np.asarray(alpha.EMA(view, window), dtype=np.float64)
    # EMA 对种子是线性的：正确种子 = 前 n 根均值 → 用衰减项修正前若干根
    # （(1-α)^k < 1e-12 之后可以忽略，所以只改开头几百个点，零成本 ✓）
    seed = float(np.mean(array[first:start + 1]))
    smoothing = 2.0 / (window + 1)
    if smoothing < 1.0 and seed != float(view[0]):
        span = int(np.ceil(np.log(1e-12) / np.log1p(-smoothing)))
        limit = min(view.size, max(window, span))
        decay = np.power(1.0 - smoothing, np.arange(limit))
        raw[:limit] += (seed - float(view[0])) * decay
    out[start:] = raw
    return out


def _pta_rs_expand(func, values, length):
    """`alpha.EMA` 系列：**跳过开头的缺失值**再算，前面补 NaN ✓

    pandas 的 `ewm(min_periods=length)` 会从**第一个有效值**开始递归、前面留 NaN；
    `alpha.EMA` 见到 NaN 会整条中毒 → 这里先切掉开头的无效段。
    """
    array = np.ascontiguousarray(np.asarray(values, dtype=np.float64).ravel())
    valid = np.isfinite(array)
    if valid.all():
        return func(array, int(length))
    first = int(np.argmax(valid)) if valid.any() else array.size
    out = np.full(array.shape, np.nan, dtype=np.float64)
    if first < array.size:
        out[first:] = func(np.ascontiguousarray(array[first:]), int(length))
    return out


def _pta_rs_rma(values, length):
    """Wilder 平滑 = 通达信式 `SMA(x, n, 1)`（同样跳过开头缺失）✓"""
    from .ta_ import _LazyModule

    alpha = _LazyModule("alpha")
    array = np.array(values, dtype=np.float64).ravel()      # 一次拷贝
    valid = np.isfinite(array)
    if valid.all():
        return alpha.SMA(array, int(length), 1)
    first = int(np.argmax(valid)) if valid.any() else array.size
    out = np.full(array.shape, np.nan, dtype=np.float64)
    if first < array.size:
        out[first:] = alpha.SMA(array[first:], int(length), 1)   # 视图 ✓
    return out


def _pta_rs_popstd(values, length):
    """**总体**标准差（pandas_ta 的口径）＝ 样本 std × √((n-1)/n) ✓"""
    from .ta_ import _LazyModule

    alpha = _LazyModule("alpha")
    window = max(2, int(length))
    sample = alpha.STDDEV(np.ascontiguousarray(np.asarray(values,
                                                          dtype=np.float64)),
                          window)
    return sample * np.sqrt((window - 1) / window)


#: numba（可选）—— 有就用 JIT 版滚动偏度/峰度，没有就回落 MOMENT 组合 ✓
try:                                                             # noqa: SIM105
    from numba import njit as _pta_rs_njit
except Exception:                                                # noqa: BLE001
    _pta_rs_njit = None


if _pta_rs_njit is not None:

    @_pta_rs_njit(cache=True)
    def _pta_rs_skew_kurt_numba(values, window, fourth):     # noqa: D401
        """滚动偏度 / 超额峰度（adjust=False 的 Fisher 修正，和 pandas 一致 ✓）"""
        size = values.size
        out = np.full(size, np.nan)
        if window < (4 if fourth else 3):
            return out
        for index in range(window - 1, size):
            start = index - window + 1
            total = 0.0
            for offset in range(start, index + 1):
                total += values[offset]
            mean = total / window
            sum2 = 0.0
            sum3 = 0.0
            sum4 = 0.0
            for offset in range(start, index + 1):
                delta = values[offset] - mean
                square = delta * delta
                sum2 += square
                if fourth:
                    sum4 += square * square
                else:
                    sum3 += square * delta
            variance = sum2 / (window - 1)
            if variance <= 0.0:
                continue
            std = np.sqrt(variance)
            if fourth:
                count = float(window)
                term = (count * (count + 1.0)
                        / ((count - 1) * (count - 2) * (count - 3))
                        * (sum4 / std ** 4))
                out[index] = term - (3.0 * (count - 1) ** 2
                                     / ((count - 2) * (count - 3)))
            else:
                count = float(window)
                out[index] = (count / ((count - 1) * (count - 2))
                              * (sum3 / std ** 3))
        return out


def _pta_rs_skew(values, window, fourth: bool = False) -> np.ndarray:
    """滚动偏度（`fourth=False`）/ 超额峰度（`fourth=True`）✓

    优先用 numba 的滑窗实现（单遍 O(n·w)），没有 numba 时回落
    "MOMENT + STDDEV 组合"（纯 Rust 算子，精度同样 ≤1e-6）。
    """
    array = np.ascontiguousarray(np.asarray(values, dtype=np.float64).ravel())
    size = max(1, int(window))
    if _pta_rs_njit is not None and array.size > 200:
        return _pta_rs_skew_kurt_numba(array, size, bool(fourth))
    from .ta_ import _LazyModule

    alpha = _LazyModule("alpha")
    std = np.asarray(alpha.STDDEV(array, size), dtype=np.float64)
    scale = np.where(std == 0, np.nan, std)
    count = float(size)
    if fourth:
        moment = np.asarray(alpha.MOMENT(array, size, 4), dtype=np.float64)
        term = (count * (count + 1.0)
                / ((count - 1) * (count - 2) * (count - 3))
                * (moment * count / scale ** 4))
        return term - 3 * (count - 1) ** 2 / ((count - 2) * (count - 3))
    moment = np.asarray(alpha.MOMENT(array, size, 3), dtype=np.float64)
    return count / ((count - 1) * (count - 2)) * (moment * count / scale ** 3)


def _pta_rs_vwap(typical, volume, days=None) -> np.ndarray:
    """VWAP（**按交易日重置**）：numpy 前缀和实现，比 pandas `groupby.cumsum` 快 ✓"""
    size = typical.size
    wp = np.cumsum(typical * volume)
    cum_vol = np.cumsum(volume)
    if days is None or len(days) != size:
        out = wp / np.where(cum_vol == 0, np.nan, cum_vol)
        return out
    change = np.empty(size, dtype=bool)
    change[0] = True
    change[1:] = days[1:] != days[:-1]
    starts = np.flatnonzero(change)
    counts = np.diff(np.append(starts, size))
    base_index = np.maximum(starts - 1, 0)
    base_wp = np.where(starts > 0, wp[base_index], 0.0)
    base_vol = np.where(starts > 0, cum_vol[base_index], 0.0)
    group_wp = wp - np.repeat(base_wp, counts)
    group_vol = cum_vol - np.repeat(base_vol, counts)
    return group_wp / np.where(group_vol == 0, np.nan, group_vol)


def _pta_rs_count(size: int, length) -> np.ndarray:
    """每根 K 线的**实际窗口个数**（min(n, i+1)）→ 部分窗口也能算 ✓"""
    return np.minimum(max(1, int(length)),
                      np.arange(1, int(size) + 1)).astype(np.float64)


def _pta_rs_delay(values, periods: int = 1):
    """**pandas 的 `shift()`**：前面补 NaN（`alpha.REF` 是补首值 ✗ 不能直接用）"""
    array = np.ascontiguousarray(np.asarray(values, dtype=np.float64).ravel())
    step = max(0, int(periods))
    if step == 0:
        return array
    out = np.full(array.shape, np.nan, dtype=np.float64)
    if step < array.size:
        out[step:] = array[:-step]
    return out


def _pta_rs_atr(high, low, close, length):
    """ATR（**含 pandas_ta 的 `presma` 种子**：前 n 根均值当首值 ✓）"""
    from .ta_ import _LazyModule

    alpha = _LazyModule("alpha")
    tr = _pta_rs_true_range(high, low, close)
    window = max(2, int(length))
    work = np.array(tr, dtype=np.float64, copy=True)
    seed = np.nanmean(work[:window])
    work[:window - 1] = np.nan
    work[window - 1] = seed
    out = np.full(work.shape, np.nan, dtype=np.float64)
    out[window - 1:] = alpha.SMA(
        np.ascontiguousarray(work[window - 1:]), window, 1)
    # pandas_ta / TA-Lib 都把"种子那一根"丢掉（`min_periods=n`）→ 对齐 ✓
    out[window - 1] = np.nan
    return out


def _pta_rs_true_range(high, low, close, drift: int = 1):
    """TR = max(H-L, |H-C₋₁|, |C₋₁-L|)；第一根缺失（和 pandas_ta 一致 ✓）"""
    previous = _pta_rs_delay(close, int(drift))
    return np.maximum(np.maximum(high - low, np.abs(high - previous)),
                      np.abs(low - previous))
# <pta-rs:helpers:end>

# <alpha101-191:helpers:begin>  ← gen_alpha_factors.py 生成，勿手改
# ------------------------------------------------------- Alpha101 / Alpha191
def _alpha_factor_apply(core, family: str, no: int):
    """算一个 Alpha101 / Alpha191 因子（**数据源 = `core` 自己** ✓）

    * `core` 就是调用方传进来的数据（`IndFrame` / K 线）：里面的
      列原样交给上游 `alpha.context.ExecContext`；
    * 面板列（`securityid` / `tradetime` / `indclass` / `cap` …）有就用，
      没有就按**单标的**处理（`securities = 1`）；
    * 数据不满足因子要求时**不拦**：alpha 自己会抛原生错误 ✓；
    * 计算在 `alpha` 的线程上下文里跑，跑完还原（不污染别的调用 ✓）。
    """
    from .indicators._alpha_factors import compute_series

    return compute_series(core, family, no)
# <alpha101-191:helpers:end>

class CoreFunc:
    """## 核心指标计算器

    - 该类重载并统一了来自多个技术分析库的指标计算方法，
    - 提供一致的用户体验和数据返回格式。

    ### 主要功能：
    1. **统一调用接口**：不同库的指标通过统一的前缀调用
    2. **自动数据适配**：自动处理输入数据的格式转换
    3. **批量计算支持**：支持对DataFrame的多列同时计算
    4. **错误处理**：内置错误处理和异常捕获机制

    ### 属性说明：
    - `length` : 返回数据的长度（样本数）
    - `_df` : 底层数据对象（pandas DataFrame或Series）

    ### 内部方法（用于数据准备）：
    - `_finta_get_data()` : 为FinTA库准备数据
    - `_get_column_()` : 获取指定列的数据
    - `_get_data_()` : 获取单列数据
    - `_ti_get_data()` : 为TuLip库准备数据

    ### 支持的指标库前缀：
    - `pta_` : PandasTA 指标 - 基于pandas的高性能技术分析库
    - `btind_` : BtInd 指标 - 回测专用指标库
    - `ti_` : TuLip 指标 - 传统技术分析指标库
    - `talib_` : TA-Lib 指标 - 行业标准技术分析库（C语言实现，速度快）
    - `finta_` : FinTA 指标 - 金融技术分析库
    - `tqfunc_` : TqFunc 指标 - 天勤量化函数库
    - `tqta_` : TqTa 指标 - 天勤技术分析库
    - `pair_` : Pair 指标 - 配对交易专用指标
    - `factor_` : Factors 指标 - 多因子模型指标
    """
    _df: pd.DataFrame | pd.Series  # pyright: ignore[reportUninitializedInstanceVariable]

    @property
    def length(self) -> int:
        ...

    def _finta_get_data(self, **kwargs):
        ...

    def _get_column_(self, *args, source: bool = False) -> tuple[list[pd.Series] | dict] | dict:
        ...

    def _get_data_(self, a) -> pd.Series:
        ...

    # pyright: ignore[reportMissingTypeArgument]
    def _ti_get_data(self) -> tuple[list, dict]:
        ...




    def alpha_abs(self, **kwargs) -> pd.Series:
        """绝对值（`alpha.ABS`，Rust 实现）

        逐元素取绝对值（ABS(x) = |x|），构造幅度类条件时用。

        计算方法：ABS(x) = |x|

        args : close
        """
        return _alpha_apply(self, "ABS", locals(), **kwargs)

    def alpha_all(self, periods: int = 20, **kwargs) -> pd.Series:
        """窗口内恒成立（`alpha.ALL`，Rust 实现）

        窗口内条件**始终为真**返回 1，否则 0（periods=0 = 从开始至今）。

        计算方法：ALL(cond, periods)

        args : close
        """
        return _alpha_apply(self, "ALL", locals(), **kwargs)

    def alpha_alpha(self, benchmark=None, periods: int = 20, **kwargs) -> pd.Series:
        """滚动 Jensen Alpha（`alpha.ALPHA`，Rust 实现）

        扣除 Beta 后的**超额收益**（跑赢基准多少），因子研究常用。

        计算方法：α = mean(x) - β·mean(benchmark)

        args : close + ALPHA.benchmark
        """
        return _alpha_apply(self, "ALPHA", locals(), **kwargs)

    def alpha_any(self, periods: int = 20, **kwargs) -> pd.Series:
        """窗口内至少一次成立（`alpha.ANY`，Rust 实现）

        窗口内条件**出现过**返回 1，否则 0。

        计算方法：ANY(cond, periods)

        args : close
        """
        return _alpha_apply(self, "ANY", locals(), **kwargs)

    def alpha_backfill(self, **kwargs) -> pd.Series:
        """向前填充 NaN（`alpha.BACKFILL`，Rust 实现）

        用最近一个有效值填补 NaN（开头的 NaN 保留），清洗数据用。

        计算方法：x[i] = x[i-1] if isnan(x[i])

        args : close
        """
        return _alpha_apply(self, "BACKFILL", locals(), **kwargs)

    def alpha_backset(self, periods: int = 20, **kwargs) -> pd.Series:
        """回溯置真（`alpha.BACKSET`，Rust 实现）

        条件成立时，把**当前及之前 periods-1 根**都置为真（画"多久之前发生过"）。

        计算方法：BACKSET(cond, periods)

        args : close
        """
        return _alpha_apply(self, "BACKSET", locals(), **kwargs)

    def alpha_barslast(self, **kwargs) -> pd.Series:
        """距上次成立的根数（`alpha.BARSLAST`，Rust 实现）

        距**最近一次**条件为真的根数（0 = 当前这根），判断信号新鲜度。

        计算方法：bars since last(cond)

        args : close
        """
        return _alpha_apply(self, "BARSLAST", locals(), **kwargs)

    def alpha_barssince(self, **kwargs) -> pd.Series:
        """距首次成立的根数（`alpha.BARSSINCE`，Rust 实现）

        距**第一次**条件为真的根数，用于统计"已经涨了几天"。

        计算方法：bars since first(cond)

        args : close
        """
        return _alpha_apply(self, "BARSSINCE", locals(), **kwargs)

    def alpha_beta(self, benchmark=None, periods: int = 20, **kwargs) -> pd.Series:
        """滚动 Beta（`alpha.BETA`，Rust 实现）

        标的相对基准的**系统性风险**（1 = 同步，>1 更波动）。

        计算方法：β = Cov(x, benchmark) / Var(benchmark)

        args : close + BETA.benchmark
        """
        return _alpha_apply(self, "BETA", locals(), **kwargs)

    def alpha_bins(self, bins: int = 10, **kwargs) -> pd.Series:
        """等宽分箱编号（`alpha.BINS`，Rust 实现）

        把数值离散成 0..bins-1 的桶号（同值同桶），常用来做分组 / 直方图；放副图。

        计算方法：bin = floor((x - min) / (max - min) * bins)

        args : close

        ⚠ py-alpha-lib 0.5.0 的 BINS 在普通 numpy 数组上返回全 0（实测）；
        这里按同一公式自己算，保持相同签名 / 索引 / NaN 处理 ✓
        """
        data = get_data(self)
        if hasattr(data, 'columns'):
            values = data['close'] if 'close' in data.columns else data.iloc[:, 0]
        else:
            values = data
        series = pd.Series(pd.to_numeric(values, errors='coerce'),
                           index=getattr(values, 'index', None),
                           dtype='float64')
        count = max(1, int(bins or 10))
        arr = series.to_numpy(dtype='float64')
        finite = np.isfinite(arr)
        out = np.full(arr.shape, np.nan, dtype='float64')
        if finite.any():
            low = float(np.nanmin(arr[finite]))
            high = float(np.nanmax(arr[finite]))
            if high > low:
                scaled = np.floor((arr[finite] - low) / (high - low) * count)
                out[finite] = np.clip(scaled, 0, count - 1)
            else:
                out[finite] = 0.0
        return pd.Series(out, index=series.index, name=series.name)

    def alpha_bw_split(self, dividend=None, transfer_shares=None, right_shares=None, right_price=None, **kwargs) -> pd.Series:
        """后向拆股 / 分红复权（`alpha.BW_SPLIT`，Rust 实现）

        从最新往最早按等差数列调整价格（除权除息后保持历史连续）。

        计算方法：price_adj = price / factor

        args : close + BW_SPLIT.dividend, BW_SPLIT.transfer_shares, BW_SPLIT.right_shares, BW_SPLIT.right_price
        """
        return _alpha_apply(self, "BW_SPLIT", locals(), **kwargs)

    def alpha_bw_split_factor(self, dividend=None, transfer_shares=None, right_shares=None, right_price=None, **kwargs) -> pd.Series:
        """后向复权因子（`alpha.BW_SPLIT_FACTOR`，Rust 实现）

        只算后向复权因子（等比数列），价格自己乘即可。

        计算方法：factor 逐步相乘

        args : close + BW_SPLIT_FACTOR.dividend, BW_SPLIT_FACTOR.transfer_shares, BW_SPLIT_FACTOR.right_shares, BW_SPLIT_FACTOR.right_price
        """
        return _alpha_apply(self, "BW_SPLIT_FACTOR", locals(), **kwargs)

    def alpha_cc_rank(self, **kwargs) -> pd.Series:
        """横截面排名百分比（`alpha.CC_RANK`，Rust 实现）

        同一时刻跨标的排名百分比（0~1，同值取平均）。

        计算方法：rank(x) / groups

        args : close
        """
        return _alpha_apply(self, "CC_RANK", locals(), **kwargs)

    def alpha_cc_zscore(self, **kwargs) -> pd.Series:
        """横截面 Z 分数（`alpha.CC_ZSCORE`，Rust 实现）

        同一时刻跨标的标准化（NaN 不参与均值/方差）。

        计算方法：z = (x - mean) / std（跨标的）

        args : close
        """
        return _alpha_apply(self, "CC_ZSCORE", locals(), **kwargs)

    def alpha_corr(self, periods: int = 20, **kwargs) -> pd.Series:
        """时序相关性（`alpha.CORR`，Rust 实现）

        窗口内价格与**时间序号**的相关系数，衡量趋势线性程度（±1 很直，0 很乱）；放副图。

        计算方法：corr(x, index) in window

        args : close
        """
        return _alpha_apply(self, "CORR", locals(), **kwargs)

    def alpha_corr2(self, y=None, periods: int = 20, **kwargs) -> pd.Series:
        """两序列滚动相关（`alpha.CORR2`，Rust 实现）

        两条序列在窗口内的相关系数（±1），配对 / 对冲时判断联动强弱。

        计算方法：corr = Cov(x,y) / (σx·σy)

        args : close + CORR2.y
        """
        return _alpha_apply(self, "CORR2", locals(), **kwargs)

    def alpha_count(self, periods: int = 20, **kwargs) -> pd.Series:
        """窗口内条件计数（`alpha.COUNT`，Rust 实现）

        窗口内**条件成立**的根数，统计连续上涨 / 放量天数等；放副图。

        计算方法：count(cond, n)

        args : close
        """
        return _alpha_apply(self, "COUNT", locals(), **kwargs)

    def alpha_count_nans(self, periods: int = 20, **kwargs) -> pd.Series:
        """窗口内 NaN 计数（`alpha.COUNT_NANS`，Rust 实现）

        前 periods 根里 NaN 的个数，数据质量体检用。

        计算方法：count(isnan, n)

        args : close
        """
        return _alpha_apply(self, "COUNT_NANS", locals(), **kwargs)

    def alpha_count_v(self, periods: int = 20, **kwargs) -> pd.Series:
        """窗口内条件计数（可变窗口）（`alpha.COUNT_V`，Rust 实现）

        和 `COUNT` 相同，窗口可逐根变化。

        计算方法：count(cond, n_i)

        args : close
        """
        return _alpha_apply(self, "COUNT_V", locals(), **kwargs)

    def alpha_cov(self, y=None, periods: int = 20, **kwargs) -> pd.Series:
        """滚动协方差（`alpha.COV`，Rust 实现）

        两条序列的协方差（方向一致的联动程度）。

        计算方法：cov = (Σxy - ΣxΣy/n) / (n-1)

        args : close + COV.y
        """
        return _alpha_apply(self, "COV", locals(), **kwargs)

    def alpha_cross(self, b=None, **kwargs) -> pd.Series:
        """上穿（金叉）（`alpha.CROSS`，Rust 实现）

        `a` 上穿 `b`（上一根 a<b、当前 a>=b）为真；`a` 固定取 close，`b` 由参数传入。

        计算方法：CROSS(a,b) = a[i-1] < b[i-1] and a[i] >= b[i]

        args : close + CROSS.b
        """
        return _alpha_apply(self, "CROSS", locals(), **kwargs)

    def alpha_dma(self, weight: float = 0.5, **kwargs) -> pd.Series:
        """指数平滑（固定权重）（`alpha.DMA`，Rust 实现）

        直接用权重做指数平滑，等价于自定义 α 的 EMA。

        计算方法：dma_i = w·x_i + (1-w)·dma_{i-1}

        args : close
        """
        return _alpha_apply(self, "DMA", locals(), **kwargs)

    def alpha_dma_v(self, weight: float = 0.5, **kwargs) -> pd.Series:
        """指数平滑（可变权重）（`alpha.DMA_V`，Rust 实现）

        权重可逐根变化，常用于自适应均线。

        计算方法：dma_i = w_i·x_i + (1-w_i)·dma_{i-1}

        args : close
        """
        return _alpha_apply(self, "DMA_V", locals(), **kwargs)

    def alpha_ema(self, period: int = 20, **kwargs) -> pd.Series:
        """指数移动平均（`alpha.EMA`，Rust 实现）

        按指数衰减加权，越新的价格权重越大，比 MA 更灵敏。

        计算方法：ema_i = α·x_i + (1-α)·ema_{i-1}，α = 2/(period+1)

        args : close
        """
        return _alpha_apply(self, "EMA", locals(), **kwargs)

    def alpha_ema_v(self, periods: int = 20, **kwargs) -> pd.Series:
        """指数移动平均（可变窗口）（`alpha.EMA_V`，Rust 实现）

        和 `EMA` 相同，平滑系数可**逐根变化**。

        计算方法：α_i = 2/(period_i+1)

        args : close
        """
        return _alpha_apply(self, "EMA_V", locals(), **kwargs)

    def alpha_entropy(self, periods: int = 20, bins: int = 10, **kwargs) -> pd.Series:
        """滚动香农熵（`alpha.ENTROPY`，Rust 实现）

        窗口内分箱后的信息熵，衡量"混乱度"（熵低 = 单边，熵高 = 震荡）；放副图。

        计算方法：-sum(p·ln p)，p 为等宽分箱频率

        args : close
        """
        return _alpha_apply(self, "ENTROPY", locals(), **kwargs)

    def alpha_filter(self, periods: int = 20, **kwargs) -> pd.Series:
        """信号去抖（`alpha.FILTER`，Rust 实现）

        条件成立一次后，**之后 periods 根内不再算成立**（过滤连续信号）。

        计算方法：FILTER(cond, periods)

        args : close
        """
        return _alpha_apply(self, "FILTER", locals(), **kwargs)

    def alpha_fret(self, close=None, is_calc=None, delay: int = 1, periods: int = 20, **kwargs) -> pd.Series:
        """未来收益（回测标签）（`alpha.FRET`，Rust 实现）

        从延迟 delay 根后的开盘价，到之后再 periods-1 根的收盘价的收益率——**用于生成训练标签**（未来函数）。

        计算方法：(Close[t+delay+periods-1] - Open[t+delay]) / Open[t+delay]

        args : close + FRET.close, FRET.is_calc
        """
        return _alpha_apply(self, "FRET", locals(), **kwargs)

    def alpha_fw_split(self, dividend=None, transfer_shares=None, right_shares=None, right_price=None, **kwargs) -> pd.Series:
        """前向拆股 / 分红复权（`alpha.FW_SPLIT`，Rust 实现）

        从最早往最新按等差数列调整价格（前复权口径）。

        计算方法：price_adj = price * factor

        args : close + FW_SPLIT.dividend, FW_SPLIT.transfer_shares, FW_SPLIT.right_shares, FW_SPLIT.right_price
        """
        return _alpha_apply(self, "FW_SPLIT", locals(), **kwargs)

    def alpha_fw_split_factor(self, dividend=None, transfer_shares=None, right_shares=None, right_price=None, **kwargs) -> pd.Series:
        """前向复权因子（`alpha.FW_SPLIT_FACTOR`，Rust 实现）

        只算前向复权因子（等比数列）。

        计算方法：factor 逐步相乘

        args : close + FW_SPLIT_FACTOR.dividend, FW_SPLIT_FACTOR.transfer_shares, FW_SPLIT_FACTOR.right_shares, FW_SPLIT_FACTOR.right_price
        """
        return _alpha_apply(self, "FW_SPLIT_FACTOR", locals(), **kwargs)

    def alpha_group_rank(self, input=None, **kwargs) -> pd.Series:
        """分组内排名（`alpha.GROUP_RANK`，Rust 实现）

        同一时刻按 `category` 分组后组内排名（0~1），横截面选股用。

        计算方法：rank(x) within category

        args : close + GROUP_RANK.input
        """
        return _alpha_apply(self, "GROUP_RANK", locals(), **kwargs)

    def alpha_group_zscore(self, input=None, **kwargs) -> pd.Series:
        """分组内 Z 分数（`alpha.GROUP_ZSCORE`，Rust 实现）

        同一时刻按 `category` 分组后组内标准化，横截面比较用。

        计算方法：z = (x - group_mean) / group_std

        args : close + GROUP_ZSCORE.input
        """
        return _alpha_apply(self, "GROUP_ZSCORE", locals(), **kwargs)

    def alpha_hhv(self, periods: int = 20, **kwargs) -> pd.Series:
        """区间最高值（`alpha.HHV`，Rust 实现）

        前 n 根（含当前）的最高价——画通道上沿、突破位。

        计算方法：HHV(x, n) = max(x[i-n+1 .. i])

        args : close
        """
        return _alpha_apply(self, "HHV", locals(), **kwargs)

    def alpha_hhvbars(self, periods: int = 20, **kwargs) -> pd.Series:
        """距区间最高点的根数（`alpha.HHVBARS`，Rust 实现）

        最高点出现在几根之前（0 = 就是当前这根），用于判断高点新旧。

        计算方法：i - argmax(x[i-n+1 .. i])

        args : close
        """
        return _alpha_apply(self, "HHVBARS", locals(), **kwargs)

    def alpha_hhvbars_v(self, periods: int = 20, **kwargs) -> pd.Series:
        """距区间最高点的根数（可变窗口）（`alpha.HHVBARS_V`，Rust 实现）

        和 `HHVBARS` 相同，回看根数可逐根变化。

        计算方法：同上，n 用 n_i

        args : close
        """
        return _alpha_apply(self, "HHVBARS_V", locals(), **kwargs)

    def alpha_hhv_v(self, periods: int = 20, **kwargs) -> pd.Series:
        """区间最高值（可变窗口）（`alpha.HHV_V`，Rust 实现）

        和 `HHV` 相同，回看根数可逐根变化。

        计算方法：同上，n 用 n_i

        args : close
        """
        return _alpha_apply(self, "HHV_V", locals(), **kwargs)

    def alpha_intercept(self, periods: int = 20, **kwargs) -> pd.Series:
        """线性回归截距（`alpha.INTERCEPT`，Rust 实现）

        窗口内价格回归直线的截距（≈ 窗口起点价格水平），可当趋势基准线；主图。

        计算方法：intercept of linreg(x, n)

        args : close
        """
        return _alpha_apply(self, "INTERCEPT", locals(), **kwargs)

    def alpha_kurtosis(self, periods: int = 20, **kwargs) -> pd.Series:
        """滚动超额峰度（`alpha.KURTOSIS`，Rust 实现）

        尾部厚度（>0 尖峰厚尾、<0 平顶），极端行情预警用；放副图。

        计算方法：调整 Fisher 公式（与 pandas 一致，超额峰度）

        args : close
        """
        return _alpha_apply(self, "KURTOSIS", locals(), **kwargs)

    def alpha_last(self, **kwargs) -> pd.Series:
        """连续成立根数（`alpha.LAST`，Rust 实现）

        截至当前条件**连续成立**了多少根（断掉归零）。

        计算方法：LAST(cond)

        args : close
        """
        return _alpha_apply(self, "LAST", locals(), **kwargs)

    def alpha_llv(self, periods: int = 20, **kwargs) -> pd.Series:
        """区间最低值（`alpha.LLV`，Rust 实现）

        前 n 根（含当前）的最低价——画通道下沿、支撑位。

        计算方法：LLV(x, n) = min(x[i-n+1 .. i])

        args : close
        """
        return _alpha_apply(self, "LLV", locals(), **kwargs)

    def alpha_llvbars(self, periods: int = 20, **kwargs) -> pd.Series:
        """距区间最低点的根数（`alpha.LLVBARS`，Rust 实现）

        最低点出现在几根之前（0 = 当前这根）。

        计算方法：i - argmin(x[i-n+1 .. i])

        args : close
        """
        return _alpha_apply(self, "LLVBARS", locals(), **kwargs)

    def alpha_llvbars_v(self, periods: int = 20, **kwargs) -> pd.Series:
        """距区间最低点的根数（可变窗口）（`alpha.LLVBARS_V`，Rust 实现）

        和 `LLVBARS` 相同，回看根数可逐根变化。

        计算方法：同上，n 用 n_i

        args : close
        """
        return _alpha_apply(self, "LLVBARS_V", locals(), **kwargs)

    def alpha_llv_v(self, periods: int = 20, **kwargs) -> pd.Series:
        """区间最低值（可变窗口）（`alpha.LLV_V`，Rust 实现）

        和 `LLV` 相同，回看根数可逐根变化。

        计算方法：同上，n 用 n_i

        args : close
        """
        return _alpha_apply(self, "LLV_V", locals(), **kwargs)

    def alpha_longcross(self, b=None, n: int = 5, **kwargs) -> pd.Series:
        """长期上穿（`alpha.LONGCROSS`，Rust 实现）

        连续 n 根 `a<b` 之后**首次**上穿 `b`（要求"站上去之前压了 n 根"）。

        计算方法：all(a<b, n) then a>=b

        args : close + LONGCROSS.b
        """
        return _alpha_apply(self, "LONGCROSS", locals(), **kwargs)

    def alpha_lwma(self, periods: int = 20, **kwargs) -> pd.Series:
        """线性加权移动平均（`alpha.LWMA`，Rust 实现）

        窗口内按 1..n 线性加权，越新权重越大（比 MA 跟手、比 EMA 稳）。

        计算方法：LWMA = sum(x_i · w_i) / sum(w_i)，w_i = 1..n

        args : close
        """
        return _alpha_apply(self, "LWMA", locals(), **kwargs)

    def alpha_lwma_v(self, periods: int = 20, **kwargs) -> pd.Series:
        """线性加权移动平均（可变窗口）（`alpha.LWMA_V`，Rust 实现）

        和 `LWMA` 相同，窗口可逐根变化。

        计算方法：同上，n 用 n_i

        args : close
        """
        return _alpha_apply(self, "LWMA_V", locals(), **kwargs)

    def alpha_ma(self, periods: int = 20, **kwargs) -> pd.Series:
        """简单移动平均（`alpha.MA`，Rust 实现）

        最基础的均线：窗口内收盘价的算术平均，用来平滑噪声、看趋势方向。

        计算方法：MA(x, n) = sum(x, n) / n

        args : close
        """
        return _alpha_apply(self, "MA", locals(), **kwargs)

    def alpha_max(self, b=None, **kwargs) -> pd.Series:
        """逐元素取大（`alpha.MAX`，Rust 实现）

        两个序列逐根取较大值（可当"价格站上某线"的台阶线）。

        计算方法：MAX(a, b)

        args : close + MAX.b
        """
        return _alpha_apply(self, "MAX", locals(), **kwargs)

    def alpha_max_drawdown(self, periods: int = 20, **kwargs) -> pd.Series:
        """滚动最大回撤（`alpha.MAX_DRAWDOWN`，Rust 实现）

        窗口内的最大峰谷跌幅（负数，-0.2 = 回撤 20%），评估持有风险；放副图。

        计算方法：min((x - 峰值) / 峰值)

        args : close
        """
        return _alpha_apply(self, "MAX_DRAWDOWN", locals(), **kwargs)

    def alpha_ma_v(self, periods: int = 20, **kwargs) -> pd.Series:
        """简单移动平均（可变窗口）（`alpha.MA_V`，Rust 实现）

        和 `MA` 相同，只是窗口长度可以**逐根变化**（例如用 ATR 或成交量自适应）。

        计算方法：MA_V(x, n_i) = sum(x, n_i) / n_i

        args : close
        """
        return _alpha_apply(self, "MA_V", locals(), **kwargs)

    def alpha_min(self, b=None, **kwargs) -> pd.Series:
        """逐元素取小（`alpha.MIN`，Rust 实现）

        两个序列逐根取较小值。

        计算方法：MIN(a, b)

        args : close + MIN.b
        """
        return _alpha_apply(self, "MIN", locals(), **kwargs)

    def alpha_min_max_diff(self, periods: int = 20, **kwargs) -> pd.Series:
        """区间振幅（`alpha.MIN_MAX_DIFF`，Rust 实现）

        窗口内最高与最低之差（ATR 的极值版），衡量波动幅度；放副图。

        计算方法：max(x, d) - min(x, d)

        args : close
        """
        return _alpha_apply(self, "MIN_MAX_DIFF", locals(), **kwargs)

    def alpha_moment(self, periods: int = 20, k: int = 1, **kwargs) -> pd.Series:
        """滚动 k 阶中心矩（`alpha.MOMENT`，Rust 实现）

        分布形状的原始矩（k=2 方差、k=3 偏度、k=4 峰度）；放副图。

        计算方法：moment = mean((x - mean)^k)

        args : close
        """
        return _alpha_apply(self, "MOMENT", locals(), **kwargs)

    def alpha_neutralize(self, input=None, **kwargs) -> pd.Series:
        """中性化（`alpha.NEUTRALIZE`，Rust 实现）

        剔除 `category`（行业等）对数值的影响，得到行业内可比的残差。

        计算方法：x - group_mean(x)（按 category 分组）

        args : close + NEUTRALIZE.input
        """
        return _alpha_apply(self, "NEUTRALIZE", locals(), **kwargs)

    def alpha_product(self, periods: int = 20, **kwargs) -> pd.Series:
        """滚动乘积（`alpha.PRODUCT`，Rust 实现）

        窗口内连乘（periods=0 时从头累计），复利 / 比值累乘场景用；放副图。

        计算方法：prod(x[i-n+1 .. i])

        args : close
        """
        return _alpha_apply(self, "PRODUCT", locals(), **kwargs)

    def alpha_quantile(self, periods: int = 20, q: float = 0.5, **kwargs) -> pd.Series:
        """滚动分位数（`alpha.QUANTILE`，Rust 实现）

        窗口内的 q 分位值（线性插值），可做动态支撑 / 压力；放副图。

        计算方法：quantile(x[i-n+1 .. i], q)

        args : close
        """
        return _alpha_apply(self, "QUANTILE", locals(), **kwargs)

    def alpha_rank(self, periods: int = 20, **kwargs) -> pd.Series:
        """滚动分位排名（`alpha.RANK`，Rust 实现）

        当前值在窗口内的排名（min 法处理并列），取值 0..n，做横截面 / 时序强弱比较好用；放副图。

        计算方法：rank(x_i) in x[i-n+1 .. i]

        args : close
        """
        return _alpha_apply(self, "RANK", locals(), **kwargs)

    def alpha_rcross(self, b=None, **kwargs) -> pd.Series:
        """下穿（死叉）（`alpha.RCROSS`，Rust 实现）

        `a` 下穿 `b`（上一根 a>b、当前 a<=b）为真；`a` 固定取 close。

        计算方法：RCROSS(a,b) = a[i-1] > b[i-1] and a[i] <= b[i]

        args : close + RCROSS.b
        """
        return _alpha_apply(self, "RCROSS", locals(), **kwargs)

    def alpha_ref(self, periods: int = 20, **kwargs) -> pd.Series:
        """向前引用（位移）（`alpha.REF`，Rust 实现）

        取 n 根之前的值（0 = 当前），常用于算涨跌、比较前高前低。

        计算方法：REF(x, n)_i = x[i-n]

        args : close
        """
        return _alpha_apply(self, "REF", locals(), **kwargs)

    def alpha_ref_v(self, periods: int = 20, **kwargs) -> pd.Series:
        """向前引用（可变位移）（`alpha.REF_V`，Rust 实现）

        和 `REF` 相同，回退根数可逐根变化。

        计算方法：REF_V(x, n)_i = x[i-n_i]

        args : close
        """
        return _alpha_apply(self, "REF_V", locals(), **kwargs)

    def alpha_regbeta(self, x=None, periods: int = 20, **kwargs) -> pd.Series:
        """回归系数（Y 对 X）（`alpha.REGBETA`，Rust 实现）

        Y 对 X 回归的斜率 Beta（X 变 1 单位，Y 平均变多少）。

        计算方法：β = Cov(x, y) / Var(x)

        args : close + REGBETA.x
        """
        return _alpha_apply(self, "REGBETA", locals(), **kwargs)

    def alpha_regresi(self, x=None, periods: int = 20, **kwargs) -> pd.Series:
        """回归残差（`alpha.REGRESI`，Rust 实现）

        Y 对 X 回归后**最后一点的残差**，衡量偏离程度（均值回归信号）。

        计算方法：ε = y - (a + b·x)

        args : close + REGRESI.x
        """
        return _alpha_apply(self, "REGRESI", locals(), **kwargs)

    def alpha_rlongcross(self, b=None, n: int = 5, **kwargs) -> pd.Series:
        """长期下穿（`alpha.RLONGCROSS`，Rust 实现）

        连续 n 根 `a>b` 之后**首次**下穿 `b`。

        计算方法：all(a>b, n) then a<=b

        args : close + RLONGCROSS.b
        """
        return _alpha_apply(self, "RLONGCROSS", locals(), **kwargs)

    def alpha_scan_add(self, condition=None, **kwargs) -> pd.Series:
        """条件累加（自引用）（`alpha.SCAN_ADD`，Rust 实现）

        `r[i] = r[i-1] + (cond ? x : 0)`；用于 GTJA 这类需要**自引用**的 alpha 表达式。

        计算方法：r[i] = r[i-1] + (cond[i] ? x[i] : 0)

        args : close + SCAN_ADD.condition
        """
        return _alpha_apply(self, "SCAN_ADD", locals(), **kwargs)

    def alpha_scan_mul(self, condition=None, **kwargs) -> pd.Series:
        """条件累乘（自引用）（`alpha.SCAN_MUL`，Rust 实现）

        `r[i] = r[i-1] * (cond ? x : 1)`；自引用乘法版的 alpha 表达式。

        计算方法：r[i] = r[i-1] * (cond[i] ? x[i] : 1)

        args : close + SCAN_MUL.condition
        """
        return _alpha_apply(self, "SCAN_MUL", locals(), **kwargs)

    def alpha_sharpe(self, periods: int = 20, **kwargs) -> pd.Series:
        """滚动夏普比率（`alpha.SHARPE`，Rust 实现）

        窗口内收益均值 / 收益标准差，衡量风险调整后的收益质量；放副图。

        计算方法：sharpe = mean(ret) / stddev(ret)

        args : close
        """
        return _alpha_apply(self, "SHARPE", locals(), **kwargs)

    def alpha_skewness(self, periods: int = 20, **kwargs) -> pd.Series:
        """滚动偏度（`alpha.SKEWNESS`，Rust 实现）

        分布左右偏斜程度（>0 右偏 / 尖峰在左），配合波动率看风险形态；放副图。

        计算方法：Fisher-Pearson 调整式（与 pandas 一致）

        args : close
        """
        return _alpha_apply(self, "SKEWNESS", locals(), **kwargs)

    def alpha_slope(self, periods: int = 20, **kwargs) -> pd.Series:
        """线性回归斜率（`alpha.SLOPE`，Rust 实现）

        窗口内价格回归直线的斜率（每根变化量），判断趋势强弱 / 转向；放副图。

        计算方法：slope of linreg(x, n)

        args : close
        """
        return _alpha_apply(self, "SLOPE", locals(), **kwargs)

    def alpha_sma(self, n: int = 5, m: int = 2, **kwargs) -> pd.Series:
        """SMA（通达信式指数平均）（`alpha.SMA`，Rust 实现）

        权重 = m/n 的指数平均，即通称的 `SMA(X, N, M)`；比 EMA 更平滑。

        计算方法：y_i = (m·x_i + (n-m)·y_{i-1}) / n

        args : close
        """
        return _alpha_apply(self, "SMA", locals(), **kwargs)

    def alpha_sma_v(self, ns: int = 1, m: int = 2, **kwargs) -> pd.Series:
        """SMA（可变周期）（`alpha.SMA_V`，Rust 实现）

        和 `SMA` 相同，周期可逐根变化。

        计算方法：y_i = (m·x_i + (ns_i-m)·y_{i-1}) / ns_i

        args : close
        """
        return _alpha_apply(self, "SMA_V", locals(), **kwargs)

    def alpha_stddev(self, periods: int = 20, **kwargs) -> pd.Series:
        """滚动标准差（`alpha.STDDEV`，Rust 实现）

        衡量波动大小（σ），是布林带 / 波动率过滤的基础；放副图。

        计算方法：std = sqrt(sum((x-mean)^2) / (n-1))

        args : close
        """
        return _alpha_apply(self, "STDDEV", locals(), **kwargs)

    def alpha_sum(self, periods: int = 20, **kwargs) -> pd.Series:
        """滚动求和（`alpha.SUM`，Rust 实现）

        窗口内求和（periods=0 时是从头累计），成交量 / 资金流指标常用；放副图。

        计算方法：sum(x[i-n+1 .. i])

        args : close
        """
        return _alpha_apply(self, "SUM", locals(), **kwargs)

    def alpha_sumbars(self, amount: float = 1.0, **kwargs) -> pd.Series:
        """累计达到目标值的根数（`alpha.SUMBARS`，Rust 实现）

        从当前往回累加，到累计值 ≥ `amount` 需要几根（AmiBroker 同款）。

        计算方法：bars until sum >= amount

        args : close
        """
        return _alpha_apply(self, "SUMBARS", locals(), **kwargs)

    def alpha_sumif(self, condition=None, periods: int = 20, **kwargs) -> pd.Series:
        """条件滚动求和（`alpha.SUMIF`，Rust 实现）

        窗口内**只对条件成立**的根求和（例如只统计上涨日的成交量）。

        计算方法：sum(x where cond, n)

        args : close + SUMIF.condition
        """
        return _alpha_apply(self, "SUMIF", locals(), **kwargs)

    def alpha_var(self, periods: int = 20, **kwargs) -> pd.Series:
        """滚动方差（`alpha.VAR`，Rust 实现）

        标准差的平方（σ²），波动率的原始度量；放副图。

        计算方法：var = sum((x-mean)^2) / (n-1)

        args : close
        """
        return _alpha_apply(self, "VAR", locals(), **kwargs)

    def alpha_weighted_delay(self, periods: int = 20, **kwargs) -> pd.Series:
        """加权延迟（滞后 LWMA）（`alpha.WEIGHTED_DELAY`，Rust 实现）

        对**滞后序列**做线性加权，等价于"把过去 k 根按 1..k 加权"的平滑滞后值。

        计算方法：sum((k-i)·x[i]) / (k(k+1)/2)

        args : close
        """
        return _alpha_apply(self, "WEIGHTED_DELAY", locals(), **kwargs)

    def alpha_where(self, a=None, b=None, **kwargs) -> pd.Series:
        """条件选择（`alpha.WHERE`，Rust 实现）

        按条件在 a / b 之间逐根取值（三元表达式向量化）。

        计算方法：WHERE(cond, a, b) = a if cond else b

        args : close + WHERE.a, WHERE.b
        """
        return _alpha_apply(self, "WHERE", locals(), **kwargs)

    def alpha_zscore(self, periods: int = 20, **kwargs) -> pd.Series:
        """滚动 Z 分数（`alpha.ZSCORE`，Rust 实现）

        当前值偏离均值多少个 σ（|z|>2 常视为极端），用于标准化信号；放副图。

        计算方法：z = (x - mean) / std（样本 std，ddof=1）

        args : close
        """
        return _alpha_apply(self, "ZSCORE", locals(), **kwargs)

# <ext-libs:methods:begin>  ← gen_ext_libs.py 生成，勿手改

    def kand_ad(self, **kwargs):
        """`kand.ad`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "ad", {})

    def kand_adosc(self, fast_period: int = 12, slow_period: int = 26, **kwargs):
        """`kand.adosc`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "adosc", {"fast_period": fast_period, "slow_period": slow_period})

    def kand_adx(self, period: int = 14, **kwargs):
        """`kand.adx`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "adx", {"period": period})

    def kand_adxr(self, period: int = 14, **kwargs):
        """`kand.adxr`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "adxr", {"period": period})

    def kand_aroon(self, period: int = 25, **kwargs):
        """`kand.aroon`（第三方库；2 条线）"""
        return _ext_apply(self, "kand", "aroon", {"period": period})

    def kand_aroonosc(self, period: int = 25, **kwargs):
        """`kand.aroonosc`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "aroonosc", {"period": period})

    def kand_atr(self, period: int = 14, **kwargs):
        """`kand.atr`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "atr", {"period": period})

    def kand_bbands(self, period: int = 20, dev_up: float = 2.0, dev_down: float = 2.0, **kwargs):
        """`kand.bbands`（第三方库；3 条线）"""
        return _ext_apply(self, "kand", "bbands", {"period": period, "dev_up": dev_up, "dev_down": dev_down})

    def kand_bop(self, **kwargs):
        """`kand.bop`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "bop", {})

    def kand_cci(self, period: int = 20, **kwargs):
        """`kand.cci`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "cci", {"period": period})

    def kand_cdl_doji(self, body_percent: float = 0.1, shadow_equal_percent: float = 0.1, **kwargs):
        """`kand.cdl_doji`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "cdl_doji", {"body_percent": body_percent, "shadow_equal_percent": shadow_equal_percent})

    def kand_cdl_dragonfly_doji(self, body_percent: float = 0.1, **kwargs):
        """`kand.cdl_dragonfly_doji`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "cdl_dragonfly_doji", {"body_percent": body_percent})

    def kand_cdl_gravestone_doji(self, body_percent: float = 0.1, **kwargs):
        """`kand.cdl_gravestone_doji`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "cdl_gravestone_doji", {"body_percent": body_percent})

    def kand_cdl_hammer(self, period: int = 14, factor: float = 0.5, **kwargs):
        """`kand.cdl_hammer`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "cdl_hammer", {"period": period, "factor": factor})

    def kand_cdl_inverted_hammer(self, period: int = 14, factor: float = 0.5, **kwargs):
        """`kand.cdl_inverted_hammer`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "cdl_inverted_hammer", {"period": period, "factor": factor})

    def kand_cdl_long_shadow(self, period: int = 14, shadow_factor: float = 2.0, **kwargs):
        """`kand.cdl_long_shadow`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "cdl_long_shadow", {"period": period, "shadow_factor": shadow_factor})

    def kand_cdl_marubozu(self, period: int = 14, shadow_percent: float = 0.1, **kwargs):
        """`kand.cdl_marubozu`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "cdl_marubozu", {"period": period, "shadow_percent": shadow_percent})

    def kand_dema(self, period: int = 20, **kwargs):
        """`kand.dema`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "dema", {"period": period})

    def kand_dx(self, period: int = 14, **kwargs):
        """`kand.dx`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "dx", {"period": period})

    def kand_ecl(self, **kwargs):
        """`kand.ecl`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "ecl", {})

    def kand_ema(self, period: int = 20, k: float | None = None, **kwargs):
        """`kand.ema`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "ema", {"period": period, "k": k})

    def kand_macd(self, fast_period: int = 12, slow_period: int = 26, signal_period: int = 9, **kwargs):
        """`kand.macd`（第三方库；3 条线）"""
        return _ext_apply(self, "kand", "macd", {"fast_period": fast_period, "slow_period": slow_period, "signal_period": signal_period})

    def kand_max(self, period: int = 14, **kwargs):
        """`kand.max`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "max", {"period": period})

    def kand_medprice(self, **kwargs):
        """`kand.medprice`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "medprice", {})

    def kand_mfi(self, period: int = 14, **kwargs):
        """`kand.mfi`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "mfi", {"period": period})

    def kand_midpoint(self, period: int = 20, **kwargs):
        """`kand.midpoint`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "midpoint", {"period": period})

    def kand_midprice(self, period: int = 20, **kwargs):
        """`kand.midprice`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "midprice", {"period": period})

    def kand_min(self, period: int = 14, **kwargs):
        """`kand.min`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "min", {"period": period})

    def kand_minus_di(self, period: int = 14, **kwargs):
        """`kand.minus_di`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "minus_di", {"period": period})

    def kand_minus_dm(self, period: int = 14, **kwargs):
        """`kand.minus_dm`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "minus_dm", {"period": period})

    def kand_mom(self, period: int = 10, **kwargs):
        """`kand.mom`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "mom", {"period": period})

    def kand_natr(self, period: int = 14, **kwargs):
        """`kand.natr`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "natr", {"period": period})

    def kand_obv(self, **kwargs):
        """`kand.obv`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "obv", {})

    def kand_plus_di(self, period: int = 14, **kwargs):
        """`kand.plus_di`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "plus_di", {"period": period})

    def kand_plus_dm(self, period: int = 14, **kwargs):
        """`kand.plus_dm`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "plus_dm", {"period": period})

    def kand_rma(self, period: int = 20, **kwargs):
        """`kand.rma`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "rma", {"period": period})

    def kand_roc(self, period: int = 10, **kwargs):
        """`kand.roc`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "roc", {"period": period})

    def kand_rocp(self, period: int = 10, **kwargs):
        """`kand.rocp`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "rocp", {"period": period})

    def kand_rocr(self, period: int = 10, **kwargs):
        """`kand.rocr`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "rocr", {"period": period})

    def kand_rocr100(self, period: int = 10, **kwargs):
        """`kand.rocr100`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "rocr100", {"period": period})

    def kand_rsi(self, period: int = 14, **kwargs):
        """`kand.rsi`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "rsi", {"period": period})

    def kand_sar(self, acceleration: float = 0.02, maximum: float = 0.2, **kwargs):
        """`kand.sar`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "sar", {"acceleration": acceleration, "maximum": maximum})

    def kand_sma(self, period: int = 20, **kwargs):
        """`kand.sma`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "sma", {"period": period})

    def kand_stddev(self, period: int = 20, **kwargs):
        """`kand.stddev`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "stddev", {"period": period})

    def kand_stoch(self, k_period: int = 14, k_slow_period: int = 3, d_period: int = 3, **kwargs):
        """`kand.stoch`（第三方库；2 条线）"""
        return _ext_apply(self, "kand", "stoch", {"k_period": k_period, "k_slow_period": k_slow_period, "d_period": d_period})

    def kand_sum(self, period: int = 14, **kwargs):
        """`kand.sum`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "sum", {"period": period})

    def kand_supertrend(self, period: int = 14, multiplier: float = 3.0, **kwargs):
        """`kand.supertrend`（第三方库；2 条线）"""
        return _ext_apply(self, "kand", "supertrend", {"period": period, "multiplier": multiplier})

    def kand_t3(self, period: int = 20, vfactor: float = 0.7, **kwargs):
        """`kand.t3`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "t3", {"period": period, "vfactor": vfactor})

    def kand_tema(self, period: int = 20, **kwargs):
        """`kand.tema`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "tema", {"period": period})

    def kand_trange(self, **kwargs):
        """`kand.trange`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "trange", {})

    def kand_trima(self, period: int = 20, **kwargs):
        """`kand.trima`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "trima", {"period": period})

    def kand_trix(self, period: int = 10, **kwargs):
        """`kand.trix`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "trix", {"period": period})

    def kand_typprice(self, **kwargs):
        """`kand.typprice`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "typprice", {})

    def kand_var(self, period: int = 20, **kwargs):
        """`kand.var`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "var", {"period": period})

    def kand_vegas(self, **kwargs):
        """`kand.vegas`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "vegas", {})

    def kand_vwap(self, **kwargs):
        """`kand.vwap`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "vwap", {})

    def kand_wclprice(self, **kwargs):
        """`kand.wclprice`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "wclprice", {})

    def kand_willr(self, period: int = 14, **kwargs):
        """`kand.willr`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "willr", {"period": period})

    def kand_wma(self, period: int = 20, **kwargs):
        """`kand.wma`（第三方库；1 条线）"""
        return _ext_apply(self, "kand", "wma", {"period": period})

    def wickra_ADAPTIVECCI(self, period: int = 20, **kwargs):
        """`wickra.ADAPTIVECCI`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "ADAPTIVECCI", {"period": period})

    def wickra_ADAPTIVERSI(self, period: int = 14, **kwargs):
        """`wickra.ADAPTIVERSI`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "ADAPTIVERSI", {"period": period})

    def wickra_ADL(self, **kwargs):
        """`wickra.ADL`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "ADL", {})

    def wickra_ADX(self, period: int = 14, **kwargs):
        """`wickra.ADX`（第三方库；3 条线）"""
        return _ext_apply(self, "wickra", "ADX", {"period": period})

    def wickra_ADXR(self, period: int = 14, **kwargs):
        """`wickra.ADXR`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "ADXR", {"period": period})

    def wickra_ALMA(self, period: int = 9, offset: float = 0.85, sigma: float = 6.0, **kwargs):
        """`wickra.ALMA`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "ALMA", {"period": period, "offset": offset, "sigma": sigma})

    def wickra_APO(self, fast: int = 12, slow: int = 26, **kwargs):
        """`wickra.APO`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "APO", {"fast": fast, "slow": slow})

    def wickra_ATR(self, period: int = 14, **kwargs):
        """`wickra.ATR`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "ATR", {"period": period})

    def wickra_AUTOCORRPGRAM(self, min_period: int = 10, max_period: int = 48, **kwargs):
        """`wickra.AUTOCORRPGRAM`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "AUTOCORRPGRAM", {"min_period": min_period, "max_period": max_period})

    def wickra_AVGPRICE(self, **kwargs):
        """`wickra.AVGPRICE`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "AVGPRICE", {})

    def wickra_AbandonedBaby(self, **kwargs):
        """`wickra.AbandonedBaby`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "AbandonedBaby", {})

    def wickra_Abcd(self, **kwargs):
        """`wickra.Abcd`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "Abcd", {})

    def wickra_AccelerationBands(self, period: int = 20, factor: float = 4.0, **kwargs):
        """`wickra.AccelerationBands`（第三方库；3 条线）"""
        return _ext_apply(self, "wickra", "AccelerationBands", {"period": period, "factor": factor})

    def wickra_AcceleratorOscillator(self, ao_fast: int = 5, ao_slow: int = 34, signal_period: int = 5, **kwargs):
        """`wickra.AcceleratorOscillator`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "AcceleratorOscillator", {"ao_fast": ao_fast, "ao_slow": ao_slow, "signal_period": signal_period})

    def wickra_AdOscillator(self, **kwargs):
        """`wickra.AdOscillator`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "AdOscillator", {})

    def wickra_AdaptiveCycle(self, **kwargs):
        """`wickra.AdaptiveCycle`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "AdaptiveCycle", {})

    def wickra_AdaptiveLaguerre(self, period: int = 13, **kwargs):
        """`wickra.AdaptiveLaguerre`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "AdaptiveLaguerre", {"period": period})

    def wickra_AdvanceBlock(self, **kwargs):
        """`wickra.AdvanceBlock`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "AdvanceBlock", {})

    def wickra_Alligator(self, jaw: int = 13, teeth: int = 8, lips: int = 5, **kwargs):
        """`wickra.Alligator`（第三方库；3 条线）"""
        return _ext_apply(self, "wickra", "Alligator", {"jaw": jaw, "teeth": teeth, "lips": lips})

    def wickra_AnchoredRSI(self, **kwargs):
        """`wickra.AnchoredRSI`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "AnchoredRSI", {})

    def wickra_AnchoredVWAP(self, **kwargs):
        """`wickra.AnchoredVWAP`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "AnchoredVWAP", {})

    def wickra_AndrewsPitchfork(self, strength: int = 2, **kwargs):
        """`wickra.AndrewsPitchfork`（第三方库；3 条线）"""
        return _ext_apply(self, "wickra", "AndrewsPitchfork", {"strength": strength})

    def wickra_Aroon(self, period: int = 14, **kwargs):
        """`wickra.Aroon`（第三方库；2 条线）"""
        return _ext_apply(self, "wickra", "Aroon", {"period": period})

    def wickra_AroonOscillator(self, period: int = 14, **kwargs):
        """`wickra.AroonOscillator`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "AroonOscillator", {"period": period})

    def wickra_AtrBands(self, period: int = 14, multiplier: float = 3.0, **kwargs):
        """`wickra.AtrBands`（第三方库；3 条线）"""
        return _ext_apply(self, "wickra", "AtrBands", {"period": period, "multiplier": multiplier})

    def wickra_AtrRatchet(self, atr_period: int = 14, start_mult: float = 4.0, increment: float = 0.1, **kwargs):
        """`wickra.AtrRatchet`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "AtrRatchet", {"atr_period": atr_period, "start_mult": start_mult, "increment": increment})

    def wickra_AtrTrailingStop(self, atr_period: int = 14, multiplier: float = 3.0, **kwargs):
        """`wickra.AtrTrailingStop`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "AtrTrailingStop", {"atr_period": atr_period, "multiplier": multiplier})

    def wickra_AutoFib(self, **kwargs):
        """`wickra.AutoFib`（第三方库；7 条线）"""
        return _ext_apply(self, "wickra", "AutoFib", {})

    def wickra_Autocorrelation(self, period: int = 20, lag: int = 1, **kwargs):
        """`wickra.Autocorrelation`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "Autocorrelation", {"period": period, "lag": lag})

    def wickra_AverageDrawdown(self, period: int = 14, **kwargs):
        """`wickra.AverageDrawdown`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "AverageDrawdown", {"period": period})

    def wickra_AwesomeOscillator(self, fast: int = 5, slow: int = 34, **kwargs):
        """`wickra.AwesomeOscillator`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "AwesomeOscillator", {"fast": fast, "slow": slow})

    def wickra_AwesomeOscillatorHistogram(self, fast: int = 5, slow: int = 34, sma_period: int = 5, **kwargs):
        """`wickra.AwesomeOscillatorHistogram`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "AwesomeOscillatorHistogram", {"fast": fast, "slow": slow, "sma_period": sma_period})

    def wickra_BANDPASS(self, period: int = 20, bandwidth: float = 0.3, **kwargs):
        """`wickra.BANDPASS`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "BANDPASS", {"period": period, "bandwidth": bandwidth})

    def wickra_BalanceOfPower(self, **kwargs):
        """`wickra.BalanceOfPower`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "BalanceOfPower", {})

    def wickra_Bat(self, **kwargs):
        """`wickra.Bat`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "Bat", {})

    def wickra_BeltHold(self, **kwargs):
        """`wickra.BeltHold`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "BeltHold", {})

    def wickra_BetterVolume(self, period: int = 14, **kwargs):
        """`wickra.BetterVolume`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "BetterVolume", {"period": period})

    def wickra_BipowerVariation(self, period: int = 20, **kwargs):
        """`wickra.BipowerVariation`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "BipowerVariation", {"period": period})

    def wickra_BodySizePct(self, **kwargs):
        """`wickra.BodySizePct`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "BodySizePct", {})

    def wickra_BollingerBands(self, period: int = 20, multiplier: float = 2.0, **kwargs):
        """`wickra.BollingerBands`（第三方库；4 条线）"""
        return _ext_apply(self, "wickra", "BollingerBands", {"period": period, "multiplier": multiplier})

    def wickra_BollingerBandwidth(self, period: int = 20, multiplier: float = 2.0, **kwargs):
        """`wickra.BollingerBandwidth`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "BollingerBandwidth", {"period": period, "multiplier": multiplier})

    def wickra_BomarBands(self, period: int = 20, coverage: float = 0.85, **kwargs):
        """`wickra.BomarBands`（第三方库；3 条线）"""
        return _ext_apply(self, "wickra", "BomarBands", {"period": period, "coverage": coverage})

    def wickra_Breakaway(self, **kwargs):
        """`wickra.Breakaway`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "Breakaway", {})

    def wickra_BurkeRatio(self, period: int = 12, **kwargs):
        """`wickra.BurkeRatio`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "BurkeRatio", {"period": period})

    def wickra_Butterfly(self, **kwargs):
        """`wickra.Butterfly`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "Butterfly", {})

    def wickra_CCI(self, period: int = 20, **kwargs):
        """`wickra.CCI`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "CCI", {"period": period})

    def wickra_CFO(self, period: int = 14, **kwargs):
        """`wickra.CFO`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "CFO", {"period": period})

    def wickra_CMO(self, period: int = 14, **kwargs):
        """`wickra.CMO`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "CMO", {"period": period})

    def wickra_CTI(self, period: int = 20, **kwargs):
        """`wickra.CTI`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "CTI", {"period": period})

    def wickra_CalmarRatio(self, period: int = 14, **kwargs):
        """`wickra.CalmarRatio`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "CalmarRatio", {"period": period})

    def wickra_Camarilla(self, **kwargs):
        """`wickra.Camarilla`（第三方库；9 条线）"""
        return _ext_apply(self, "wickra", "Camarilla", {})

    def wickra_CandleVolume(self, period: int = 20, **kwargs):
        """`wickra.CandleVolume`（第三方库；2 条线）"""
        return _ext_apply(self, "wickra", "CandleVolume", {"period": period})

    def wickra_CenterOfGravity(self, period: int = 14, **kwargs):
        """`wickra.CenterOfGravity`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "CenterOfGravity", {"period": period})

    def wickra_CentralPivotRange(self, **kwargs):
        """`wickra.CentralPivotRange`（第三方库；3 条线）"""
        return _ext_apply(self, "wickra", "CentralPivotRange", {})

    def wickra_ChaikinMoneyFlow(self, period: int = 20, **kwargs):
        """`wickra.ChaikinMoneyFlow`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "ChaikinMoneyFlow", {"period": period})

    def wickra_ChaikinOscillator(self, fast: int = 3, slow: int = 10, **kwargs):
        """`wickra.ChaikinOscillator`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "ChaikinOscillator", {"fast": fast, "slow": slow})

    def wickra_ChaikinVolatility(self, ema_period: int = 10, roc_period: int = 10, **kwargs):
        """`wickra.ChaikinVolatility`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "ChaikinVolatility", {"ema_period": ema_period, "roc_period": roc_period})

    def wickra_ChandeKrollStop(self, atr_period: int = 10, atr_multiplier: float = 1.0, stop_period: int = 9, **kwargs):
        """`wickra.ChandeKrollStop`（第三方库；2 条线）"""
        return _ext_apply(self, "wickra", "ChandeKrollStop", {"atr_period": atr_period, "atr_multiplier": atr_multiplier, "stop_period": stop_period})

    def wickra_ChandelierExit(self, period: int = 22, multiplier: float = 3.0, **kwargs):
        """`wickra.ChandelierExit`（第三方库；2 条线）"""
        return _ext_apply(self, "wickra", "ChandelierExit", {"period": period, "multiplier": multiplier})

    def wickra_ChoppinessIndex(self, period: int = 14, **kwargs):
        """`wickra.ChoppinessIndex`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "ChoppinessIndex", {"period": period})

    def wickra_ClassicPivots(self, **kwargs):
        """`wickra.ClassicPivots`（第三方库；7 条线）"""
        return _ext_apply(self, "wickra", "ClassicPivots", {})

    def wickra_CloseVsOpen(self, **kwargs):
        """`wickra.CloseVsOpen`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "CloseVsOpen", {})

    def wickra_ClosingMarubozu(self, **kwargs):
        """`wickra.ClosingMarubozu`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "ClosingMarubozu", {})

    def wickra_CoefficientOfVariation(self, period: int = 20, **kwargs):
        """`wickra.CoefficientOfVariation`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "CoefficientOfVariation", {"period": period})

    def wickra_CommonSenseRatio(self, period: int = 20, **kwargs):
        """`wickra.CommonSenseRatio`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "CommonSenseRatio", {"period": period})

    def wickra_CompositeProfile(self, period: int = 20, bin_count: int = 24, value_area_pct: float = 0.7, **kwargs):
        """`wickra.CompositeProfile`（第三方库；3 条线）"""
        return _ext_apply(self, "wickra", "CompositeProfile", {"period": period, "bin_count": bin_count, "value_area_pct": value_area_pct})

    def wickra_ConcealingBabySwallow(self, **kwargs):
        """`wickra.ConcealingBabySwallow`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "ConcealingBabySwallow", {})

    def wickra_ConditionalValueAtRisk(self, period: int = 14, confidence: float = 0.95, **kwargs):
        """`wickra.ConditionalValueAtRisk`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "ConditionalValueAtRisk", {"period": period, "confidence": confidence})

    def wickra_ConnorsRSI(self, period_rsi: int = 3, period_streak: int = 2, period_rank: int = 100, **kwargs):
        """`wickra.ConnorsRSI`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "ConnorsRSI", {"period_rsi": period_rsi, "period_streak": period_streak, "period_rank": period_rank})

    def wickra_Coppock(self, roc_long: int = 14, roc_short: int = 11, wma_period: int = 10, **kwargs):
        """`wickra.Coppock`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "Coppock", {"roc_long": roc_long, "roc_short": roc_short, "wma_period": wma_period})

    def wickra_Counterattack(self, **kwargs):
        """`wickra.Counterattack`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "Counterattack", {})

    def wickra_Crab(self, **kwargs):
        """`wickra.Crab`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "Crab", {})

    def wickra_CupAndHandle(self, **kwargs):
        """`wickra.CupAndHandle`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "CupAndHandle", {})

    def wickra_CyberneticCycle(self, period: int = 14, **kwargs):
        """`wickra.CyberneticCycle`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "CyberneticCycle", {"period": period})

    def wickra_Cypher(self, **kwargs):
        """`wickra.Cypher`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "Cypher", {})

    def wickra_DEMA(self, period: int = 14, **kwargs):
        """`wickra.DEMA`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "DEMA", {"period": period})

    def wickra_DPO(self, period: int = 20, **kwargs):
        """`wickra.DPO`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "DPO", {"period": period})

    def wickra_DX(self, period: int = 14, **kwargs):
        """`wickra.DX`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "DX", {"period": period})

    def wickra_Decycler(self, period: int = 14, **kwargs):
        """`wickra.Decycler`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "Decycler", {"period": period})

    def wickra_DemandIndex(self, period: int = 10, **kwargs):
        """`wickra.DemandIndex`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "DemandIndex", {"period": period})

    def wickra_DemarkPivots(self, **kwargs):
        """`wickra.DemarkPivots`（第三方库；3 条线）"""
        return _ext_apply(self, "wickra", "DemarkPivots", {})

    def wickra_DerivativeOscillator(self, rsi_period: int = 14, smooth1: int = 5, smooth2: int = 3, signal_period: int = 9, **kwargs):
        """`wickra.DerivativeOscillator`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "DerivativeOscillator", {"rsi_period": rsi_period, "smooth1": smooth1, "smooth2": smooth2, "signal_period": signal_period})

    def wickra_DetrendedStdDev(self, period: int = 14, **kwargs):
        """`wickra.DetrendedStdDev`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "DetrendedStdDev", {"period": period})

    def wickra_DisparityIndex(self, period: int = 14, **kwargs):
        """`wickra.DisparityIndex`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "DisparityIndex", {"period": period})

    def wickra_Doji(self, signed: bool = False, **kwargs):
        """`wickra.Doji`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "Doji", {"signed": signed})

    def wickra_DojiStar(self, **kwargs):
        """`wickra.DojiStar`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "DojiStar", {})

    def wickra_DollarBars(self, dollar_per_bar: int = 14, **kwargs):
        """`wickra.DollarBars`（第三方库；6 条线）"""
        return _ext_apply(self, "wickra", "DollarBars", {"dollar_per_bar": dollar_per_bar})

    def wickra_Donchian(self, period: int = 20, **kwargs):
        """`wickra.Donchian`（第三方库；3 条线）"""
        return _ext_apply(self, "wickra", "Donchian", {"period": period})

    def wickra_DonchianStop(self, period: int = 10, **kwargs):
        """`wickra.DonchianStop`（第三方库；2 条线）"""
        return _ext_apply(self, "wickra", "DonchianStop", {"period": period})

    def wickra_DoubleBollinger(self, period: int = 20, k_inner: float = 1.0, k_outer: float = 2.0, **kwargs):
        """`wickra.DoubleBollinger`（第三方库；5 条线）"""
        return _ext_apply(self, "wickra", "DoubleBollinger", {"period": period, "k_inner": k_inner, "k_outer": k_outer})

    def wickra_DoubleTopBottom(self, **kwargs):
        """`wickra.DoubleTopBottom`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "DoubleTopBottom", {})

    def wickra_DownsideGapThreeMethods(self, **kwargs):
        """`wickra.DownsideGapThreeMethods`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "DownsideGapThreeMethods", {})

    def wickra_DragonflyDoji(self, **kwargs):
        """`wickra.DragonflyDoji`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "DragonflyDoji", {})

    def wickra_DrawdownDuration(self, **kwargs):
        """`wickra.DrawdownDuration`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "DrawdownDuration", {})

    def wickra_DumplingTop(self, period: int = 9, **kwargs):
        """`wickra.DumplingTop`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "DumplingTop", {"period": period})

    def wickra_DynamicMomentumIndex(self, period: int = 14, **kwargs):
        """`wickra.DynamicMomentumIndex`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "DynamicMomentumIndex", {"period": period})

    def wickra_EHMA(self, period: int = 9, **kwargs):
        """`wickra.EHMA`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "EHMA", {"period": period})

    def wickra_EMA(self, period: int = 14, **kwargs):
        """`wickra.EMA`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "EMA", {"period": period})

    def wickra_EVENBETTERSINE(self, hp_period: int = 40, ssf_length: int = 10, **kwargs):
        """`wickra.EVENBETTERSINE`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "EVENBETTERSINE", {"hp_period": hp_period, "ssf_length": ssf_length})

    def wickra_EVWMA(self, period: int = 20, **kwargs):
        """`wickra.EVWMA`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "EVWMA", {"period": period})

    def wickra_EaseOfMovement(self, period: int = 14, divisor: float = 100000000.0, **kwargs):
        """`wickra.EaseOfMovement`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "EaseOfMovement", {"period": period, "divisor": divisor})

    def wickra_EhlersStochastic(self, period: int = 14, **kwargs):
        """`wickra.EhlersStochastic`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "EhlersStochastic", {"period": period})

    def wickra_ElderImpulse(self, ema_period: int = 13, macd_fast: int = 12, macd_slow: int = 26, macd_signal: int = 9, **kwargs):
        """`wickra.ElderImpulse`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "ElderImpulse", {"ema_period": ema_period, "macd_fast": macd_fast, "macd_slow": macd_slow, "macd_signal": macd_signal})

    def wickra_ElderRay(self, period: int = 13, **kwargs):
        """`wickra.ElderRay`（第三方库；2 条线）"""
        return _ext_apply(self, "wickra", "ElderRay", {"period": period})

    def wickra_ElderSafeZone(self, period: int = 14, coeff: float = 2.0, **kwargs):
        """`wickra.ElderSafeZone`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "ElderSafeZone", {"period": period, "coeff": coeff})

    def wickra_EmpiricalModeDecomposition(self, period: int = 20, fraction: float = 0.1, **kwargs):
        """`wickra.EmpiricalModeDecomposition`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "EmpiricalModeDecomposition", {"period": period, "fraction": fraction})

    def wickra_Engulfing(self, **kwargs):
        """`wickra.Engulfing`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "Engulfing", {})

    def wickra_Equivolume(self, period: int = 20, **kwargs):
        """`wickra.Equivolume`（第三方库；2 条线）"""
        return _ext_apply(self, "wickra", "Equivolume", {"period": period})

    def wickra_EveningDojiStar(self, **kwargs):
        """`wickra.EveningDojiStar`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "EveningDojiStar", {})

    def wickra_EwmaVolatility(self, lambda_: float = 0.94, **kwargs):
        """`wickra.EwmaVolatility`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "EwmaVolatility", {"lambda_": lambda_})

    def wickra_Expectancy(self, period: int = 20, **kwargs):
        """`wickra.Expectancy`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "Expectancy", {"period": period})

    def wickra_FAMA(self, fast_limit: float = 0.5, slow_limit: float = 0.05, **kwargs):
        """`wickra.FAMA`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "FAMA", {"fast_limit": fast_limit, "slow_limit": slow_limit})

    def wickra_FRAMA(self, period: int = 16, **kwargs):
        """`wickra.FRAMA`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "FRAMA", {"period": period})

    def wickra_FallingThreeMethods(self, **kwargs):
        """`wickra.FallingThreeMethods`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "FallingThreeMethods", {})

    def wickra_FibArcs(self, **kwargs):
        """`wickra.FibArcs`（第三方库；3 条线）"""
        return _ext_apply(self, "wickra", "FibArcs", {})

    def wickra_FibChannel(self, **kwargs):
        """`wickra.FibChannel`（第三方库；4 条线）"""
        return _ext_apply(self, "wickra", "FibChannel", {})

    def wickra_FibConfluence(self, **kwargs):
        """`wickra.FibConfluence`（第三方库；2 条线）"""
        return _ext_apply(self, "wickra", "FibConfluence", {})

    def wickra_FibExtension(self, **kwargs):
        """`wickra.FibExtension`（第三方库；5 条线）"""
        return _ext_apply(self, "wickra", "FibExtension", {})

    def wickra_FibFan(self, **kwargs):
        """`wickra.FibFan`（第三方库；3 条线）"""
        return _ext_apply(self, "wickra", "FibFan", {})

    def wickra_FibProjection(self, **kwargs):
        """`wickra.FibProjection`（第三方库；4 条线）"""
        return _ext_apply(self, "wickra", "FibProjection", {})

    def wickra_FibRetracement(self, **kwargs):
        """`wickra.FibRetracement`（第三方库；7 条线）"""
        return _ext_apply(self, "wickra", "FibRetracement", {})

    def wickra_FibTimeZones(self, **kwargs):
        """`wickra.FibTimeZones`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "FibTimeZones", {})

    def wickra_FibonacciPivots(self, **kwargs):
        """`wickra.FibonacciPivots`（第三方库；7 条线）"""
        return _ext_apply(self, "wickra", "FibonacciPivots", {})

    def wickra_FisherRSI(self, period: int = 14, **kwargs):
        """`wickra.FisherRSI`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "FisherRSI", {"period": period})

    def wickra_FisherTransform(self, period: int = 14, **kwargs):
        """`wickra.FisherTransform`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "FisherTransform", {"period": period})

    def wickra_FlagPennant(self, **kwargs):
        """`wickra.FlagPennant`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "FlagPennant", {})

    def wickra_ForceIndex(self, period: int = 13, **kwargs):
        """`wickra.ForceIndex`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "ForceIndex", {"period": period})

    def wickra_FractalChaosBands(self, k: int = 2, **kwargs):
        """`wickra.FractalChaosBands`（第三方库；2 条线）"""
        return _ext_apply(self, "wickra", "FractalChaosBands", {"k": k})

    def wickra_FryPanBottom(self, period: int = 9, **kwargs):
        """`wickra.FryPanBottom`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "FryPanBottom", {"period": period})

    def wickra_GD(self, period: int = 14, v: float = 0.7, **kwargs):
        """`wickra.GD`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "GD", {"period": period, "v": v})

    def wickra_GMA(self, period: int = 14, **kwargs):
        """`wickra.GMA`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "GMA", {"period": period})

    def wickra_GainLossRatio(self, period: int = 14, **kwargs):
        """`wickra.GainLossRatio`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "GainLossRatio", {"period": period})

    def wickra_GainToPainRatio(self, period: int = 12, **kwargs):
        """`wickra.GainToPainRatio`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "GainToPainRatio", {"period": period})

    def wickra_GapSideBySideWhite(self, **kwargs):
        """`wickra.GapSideBySideWhite`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "GapSideBySideWhite", {})

    def wickra_Garch11(self, omega: float = 2e-06, alpha: float = 0.1, beta: float = 0.88, **kwargs):
        """`wickra.Garch11`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "Garch11", {"omega": omega, "alpha": alpha, "beta": beta})

    def wickra_GarmanKlassVolatility(self, period: int = 20, trading_periods: int = 252, **kwargs):
        """`wickra.GarmanKlassVolatility`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "GarmanKlassVolatility", {"period": period, "trading_periods": trading_periods})

    def wickra_Gartley(self, **kwargs):
        """`wickra.Gartley`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "Gartley", {})

    def wickra_GatorOscillator(self, jaw_period: int = 13, teeth_period: int = 8, lips_period: int = 5, **kwargs):
        """`wickra.GatorOscillator`（第三方库；2 条线）"""
        return _ext_apply(self, "wickra", "GatorOscillator", {"jaw_period": jaw_period, "teeth_period": teeth_period, "lips_period": lips_period})

    def wickra_GoldenPocket(self, **kwargs):
        """`wickra.GoldenPocket`（第三方库；3 条线）"""
        return _ext_apply(self, "wickra", "GoldenPocket", {})

    def wickra_GravestoneDoji(self, **kwargs):
        """`wickra.GravestoneDoji`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "GravestoneDoji", {})

    def wickra_HIGHPASS(self, period: int = 48, **kwargs):
        """`wickra.HIGHPASS`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "HIGHPASS", {"period": period})

    def wickra_HMA(self, period: int = 14, **kwargs):
        """`wickra.HMA`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "HMA", {"period": period})

    def wickra_HT_DCPHASE(self, **kwargs):
        """`wickra.HT_DCPHASE`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "HT_DCPHASE", {})

    def wickra_HT_PHASOR(self, **kwargs):
        """`wickra.HT_PHASOR`（第三方库；2 条线）"""
        return _ext_apply(self, "wickra", "HT_PHASOR", {})

    def wickra_HT_TRENDMODE(self, **kwargs):
        """`wickra.HT_TRENDMODE`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "HT_TRENDMODE", {})

    def wickra_Hammer(self, **kwargs):
        """`wickra.Hammer`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "Hammer", {})

    def wickra_HangingMan(self, **kwargs):
        """`wickra.HangingMan`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "HangingMan", {})

    def wickra_Harami(self, **kwargs):
        """`wickra.Harami`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "Harami", {})

    def wickra_HaramiCross(self, **kwargs):
        """`wickra.HaramiCross`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "HaramiCross", {})

    def wickra_HeadAndShoulders(self, **kwargs):
        """`wickra.HeadAndShoulders`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "HeadAndShoulders", {})

    def wickra_HeikinAshi(self, **kwargs):
        """`wickra.HeikinAshi`（第三方库；4 条线）"""
        return _ext_apply(self, "wickra", "HeikinAshi", {})

    def wickra_HeikinAshiOscillator(self, period: int = 5, **kwargs):
        """`wickra.HeikinAshiOscillator`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "HeikinAshiOscillator", {"period": period})

    def wickra_HiLoActivator(self, period: int = 3, **kwargs):
        """`wickra.HiLoActivator`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "HiLoActivator", {"period": period})

    def wickra_HighLowRange(self, **kwargs):
        """`wickra.HighLowRange`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "HighLowRange", {})

    def wickra_HighLowVolumeNodes(self, period: int = 20, bin_count: int = 24, **kwargs):
        """`wickra.HighLowVolumeNodes`（第三方库；2 条线）"""
        return _ext_apply(self, "wickra", "HighLowVolumeNodes", {"period": period, "bin_count": bin_count})

    def wickra_HighWave(self, **kwargs):
        """`wickra.HighWave`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "HighWave", {})

    def wickra_Hikkake(self, **kwargs):
        """`wickra.Hikkake`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "Hikkake", {})

    def wickra_HikkakeModified(self, **kwargs):
        """`wickra.HikkakeModified`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "HikkakeModified", {})

    def wickra_HilbertDominantCycle(self, **kwargs):
        """`wickra.HilbertDominantCycle`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "HilbertDominantCycle", {})

    def wickra_HistoricalVolatility(self, period: int = 20, trading_periods: int = 252, **kwargs):
        """`wickra.HistoricalVolatility`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "HistoricalVolatility", {"period": period, "trading_periods": trading_periods})

    def wickra_HoltWinters(self, alpha: float = 0.2, beta: float = 0.1, **kwargs):
        """`wickra.HoltWinters`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "HoltWinters", {"alpha": alpha, "beta": beta})

    def wickra_HomingPigeon(self, **kwargs):
        """`wickra.HomingPigeon`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "HomingPigeon", {})

    def wickra_HurstChannel(self, period: int = 10, multiplier: float = 0.5, **kwargs):
        """`wickra.HurstChannel`（第三方库；3 条线）"""
        return _ext_apply(self, "wickra", "HurstChannel", {"period": period, "multiplier": multiplier})

    def wickra_HurstExponent(self, period: int = 100, chunks: int = 4, **kwargs):
        """`wickra.HurstExponent`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "HurstExponent", {"period": period, "chunks": chunks})

    def wickra_IMI(self, period: int = 14, **kwargs):
        """`wickra.IMI`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "IMI", {"period": period})

    def wickra_Ichimoku(self, tenkan_period: int = 9, kijun_period: int = 26, senkou_b_period: int = 52, displacement: int = 26, **kwargs):
        """`wickra.Ichimoku`（第三方库；5 条线）"""
        return _ext_apply(self, "wickra", "Ichimoku", {"tenkan_period": tenkan_period, "kijun_period": kijun_period, "senkou_b_period": senkou_b_period, "displacement": displacement})

    def wickra_IdenticalThreeCrows(self, **kwargs):
        """`wickra.IdenticalThreeCrows`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "IdenticalThreeCrows", {})

    def wickra_ImbalanceBars(self, threshold: float = 0.5, **kwargs):
        """`wickra.ImbalanceBars`（第三方库；8963 条线）"""
        return _ext_apply(self, "wickra", "ImbalanceBars", {"threshold": threshold})

    def wickra_InNeck(self, **kwargs):
        """`wickra.InNeck`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "InNeck", {})

    def wickra_Inertia(self, rvi_period: int = 14, linreg_period: int = 20, **kwargs):
        """`wickra.Inertia`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "Inertia", {"rvi_period": rvi_period, "linreg_period": linreg_period})

    def wickra_InitialBalance(self, period: int = 12, **kwargs):
        """`wickra.InitialBalance`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "InitialBalance", {"period": period})

    def wickra_InstantaneousTrendline(self, period: int = 14, **kwargs):
        """`wickra.InstantaneousTrendline`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "InstantaneousTrendline", {"period": period})

    def wickra_IntradayIntensity(self, **kwargs):
        """`wickra.IntradayIntensity`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "IntradayIntensity", {})

    def wickra_InverseFisherTransform(self, scale: float = 1.0, **kwargs):
        """`wickra.InverseFisherTransform`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "InverseFisherTransform", {"scale": scale})

    def wickra_InvertedHammer(self, **kwargs):
        """`wickra.InvertedHammer`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "InvertedHammer", {})

    def wickra_JARQUEBERA(self, period: int = 20, **kwargs):
        """`wickra.JARQUEBERA`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "JARQUEBERA", {"period": period})

    def wickra_JMA(self, period: int = 14, phase: float = 0.0, power: int = 2, **kwargs):
        """`wickra.JMA`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "JMA", {"period": period, "phase": phase, "power": power})

    def wickra_JumpIndicator(self, period: int = 20, threshold: float = 3.0, **kwargs):
        """`wickra.JumpIndicator`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "JumpIndicator", {"period": period, "threshold": threshold})

    def wickra_KAMA(self, er_period: int = 10, fast: int = 2, slow: int = 30, **kwargs):
        """`wickra.KAMA`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "KAMA", {"er_period": er_period, "fast": fast, "slow": slow})

    def wickra_KRatio(self, period: int = 30, **kwargs):
        """`wickra.KRatio`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "KRatio", {"period": period})

    def wickra_KST(self, roc1: int = 10, roc2: int = 15, roc3: int = 20, roc4: int = 30, sma1: int = 10, sma2: int = 10, sma3: int = 10, sma4: int = 15, signal: int = 9, **kwargs):
        """`wickra.KST`（第三方库；2 条线）"""
        return _ext_apply(self, "wickra", "KST", {"roc1": roc1, "roc2": roc2, "roc3": roc3, "roc4": roc4, "sma1": sma1, "sma2": sma2, "sma3": sma3, "sma4": sma4, "signal": signal})

    def wickra_KVO(self, fast: int = 34, slow: int = 55, **kwargs):
        """`wickra.KVO`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "KVO", {"fast": fast, "slow": slow})

    def wickra_KagiBars(self, reversal: int = 14, **kwargs):
        """`wickra.KagiBars`（第三方库；593 条线）"""
        return _ext_apply(self, "wickra", "KagiBars", {"reversal": reversal})

    def wickra_KaseDevStop(self, period: int = 30, dev: float = 1.0, **kwargs):
        """`wickra.KaseDevStop`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "KaseDevStop", {"period": period, "dev": dev})

    def wickra_KasePermissionStochastic(self, length: int = 9, smooth: int = 3, **kwargs):
        """`wickra.KasePermissionStochastic`（第三方库；2 条线）"""
        return _ext_apply(self, "wickra", "KasePermissionStochastic", {"length": length, "smooth": smooth})

    def wickra_KellyCriterion(self, period: int = 14, **kwargs):
        """`wickra.KellyCriterion`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "KellyCriterion", {"period": period})

    def wickra_Keltner(self, ema_period: int = 20, atr_period: int = 10, multiplier: float = 2.0, **kwargs):
        """`wickra.Keltner`（第三方库；3 条线）"""
        return _ext_apply(self, "wickra", "Keltner", {"ema_period": ema_period, "atr_period": atr_period, "multiplier": multiplier})

    def wickra_Kicking(self, **kwargs):
        """`wickra.Kicking`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "Kicking", {})

    def wickra_KickingByLength(self, **kwargs):
        """`wickra.KickingByLength`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "KickingByLength", {})

    def wickra_Kurtosis(self, period: int = 20, **kwargs):
        """`wickra.Kurtosis`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "Kurtosis", {"period": period})

    def wickra_LINEARREG_INTERCEPT(self, period: int = 14, **kwargs):
        """`wickra.LINEARREG_INTERCEPT`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "LINEARREG_INTERCEPT", {"period": period})

    def wickra_LadderBottom(self, **kwargs):
        """`wickra.LadderBottom`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "LadderBottom", {})

    def wickra_LaguerreRSI(self, gamma: float = 0.5, **kwargs):
        """`wickra.LaguerreRSI`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "LaguerreRSI", {"gamma": gamma})

    def wickra_LinRegAngle(self, period: int = 14, **kwargs):
        """`wickra.LinRegAngle`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "LinRegAngle", {"period": period})

    def wickra_LinRegChannel(self, period: int = 20, multiplier: float = 2.0, **kwargs):
        """`wickra.LinRegChannel`（第三方库；3 条线）"""
        return _ext_apply(self, "wickra", "LinRegChannel", {"period": period, "multiplier": multiplier})

    def wickra_LinRegSlope(self, period: int = 14, **kwargs):
        """`wickra.LinRegSlope`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "LinRegSlope", {"period": period})

    def wickra_LinearRegression(self, period: int = 14, **kwargs):
        """`wickra.LinearRegression`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "LinearRegression", {"period": period})

    def wickra_LogReturn(self, period: int = 1, **kwargs):
        """`wickra.LogReturn`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "LogReturn", {"period": period})

    def wickra_LongLeggedDoji(self, **kwargs):
        """`wickra.LongLeggedDoji`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "LongLeggedDoji", {})

    def wickra_LongLine(self, **kwargs):
        """`wickra.LongLine`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "LongLine", {})

    def wickra_M2Measure(self, period: int = 14, risk_free: int = 14, benchmark_stddev: int = 14, **kwargs):
        """`wickra.M2Measure`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "M2Measure", {"period": period, "risk_free": risk_free, "benchmark_stddev": benchmark_stddev})

    def wickra_MACD(self, fast: int = 12, slow: int = 26, signal: int = 9, **kwargs):
        """`wickra.MACD`（第三方库；3 条线）"""
        return _ext_apply(self, "wickra", "MACD", {"fast": fast, "slow": slow, "signal": signal})

    def wickra_MACDEXT(self, fast: int = 12, fast_matype: int = 0, slow: int = 26, slow_matype: int = 0, signal: int = 9, signal_matype: int = 0, **kwargs):
        """`wickra.MACDEXT`（第三方库；3 条线）"""
        return _ext_apply(self, "wickra", "MACDEXT", {"fast": fast, "fast_matype": fast_matype, "slow": slow, "slow_matype": slow_matype, "signal": signal, "signal_matype": signal_matype})

    def wickra_MACDFIX(self, signal: int = 9, **kwargs):
        """`wickra.MACDFIX`（第三方库；3 条线）"""
        return _ext_apply(self, "wickra", "MACDFIX", {"signal": signal})

    def wickra_MAMA(self, fast_limit: float = 0.5, slow_limit: float = 0.05, **kwargs):
        """`wickra.MAMA`（第三方库；2 条线）"""
        return _ext_apply(self, "wickra", "MAMA", {"fast_limit": fast_limit, "slow_limit": slow_limit})

    def wickra_MFI(self, period: int = 14, **kwargs):
        """`wickra.MFI`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "MFI", {"period": period})

    def wickra_MIDPOINT(self, period: int = 14, **kwargs):
        """`wickra.MIDPOINT`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "MIDPOINT", {"period": period})

    def wickra_MIDPRICE(self, period: int = 14, **kwargs):
        """`wickra.MIDPRICE`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "MIDPRICE", {"period": period})

    def wickra_MINUS_DI(self, period: int = 14, **kwargs):
        """`wickra.MINUS_DI`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "MINUS_DI", {"period": period})

    def wickra_MINUS_DM(self, period: int = 14, **kwargs):
        """`wickra.MINUS_DM`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "MINUS_DM", {"period": period})

    def wickra_MOM(self, period: int = 10, **kwargs):
        """`wickra.MOM`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "MOM", {"period": period})

    def wickra_MaEnvelope(self, period: int = 20, percent: float = 0.025, **kwargs):
        """`wickra.MaEnvelope`（第三方库；3 条线）"""
        return _ext_apply(self, "wickra", "MaEnvelope", {"period": period, "percent": percent})

    def wickra_MacdHistogram(self, fast: int = 12, slow: int = 26, signal: int = 9, **kwargs):
        """`wickra.MacdHistogram`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "MacdHistogram", {"fast": fast, "slow": slow, "signal": signal})

    def wickra_MarketFacilitationIndex(self, **kwargs):
        """`wickra.MarketFacilitationIndex`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "MarketFacilitationIndex", {})

    def wickra_MartinRatio(self, period: int = 14, **kwargs):
        """`wickra.MartinRatio`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "MartinRatio", {"period": period})

    def wickra_Marubozu(self, **kwargs):
        """`wickra.Marubozu`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "Marubozu", {})

    def wickra_MassIndex(self, ema_period: int = 9, sum_period: int = 25, **kwargs):
        """`wickra.MassIndex`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "MassIndex", {"ema_period": ema_period, "sum_period": sum_period})

    def wickra_MatHold(self, **kwargs):
        """`wickra.MatHold`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "MatHold", {})

    def wickra_MatchingLow(self, **kwargs):
        """`wickra.MatchingLow`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "MatchingLow", {})

    def wickra_MaxDrawdown(self, period: int = 14, **kwargs):
        """`wickra.MaxDrawdown`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "MaxDrawdown", {"period": period})

    def wickra_McGinleyDynamic(self, period: int = 10, **kwargs):
        """`wickra.McGinleyDynamic`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "McGinleyDynamic", {"period": period})

    def wickra_MedianAbsoluteDeviation(self, period: int = 20, **kwargs):
        """`wickra.MedianAbsoluteDeviation`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "MedianAbsoluteDeviation", {"period": period})

    def wickra_MedianChannel(self, period: int = 20, multiplier: float = 2.0, **kwargs):
        """`wickra.MedianChannel`（第三方库；3 条线）"""
        return _ext_apply(self, "wickra", "MedianChannel", {"period": period, "multiplier": multiplier})

    def wickra_MedianMA(self, period: int = 14, **kwargs):
        """`wickra.MedianMA`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "MedianMA", {"period": period})

    def wickra_MedianPrice(self, **kwargs):
        """`wickra.MedianPrice`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "MedianPrice", {})

    def wickra_ModifiedMaStop(self, period: int = 14, **kwargs):
        """`wickra.ModifiedMaStop`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "ModifiedMaStop", {"period": period})

    def wickra_MorningDojiStar(self, **kwargs):
        """`wickra.MorningDojiStar`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "MorningDojiStar", {})

    def wickra_MorningEveningStar(self, **kwargs):
        """`wickra.MorningEveningStar`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "MorningEveningStar", {})

    def wickra_MurreyMathLines(self, period: int = 64, **kwargs):
        """`wickra.MurreyMathLines`（第三方库；9 条线）"""
        return _ext_apply(self, "wickra", "MurreyMathLines", {"period": period})

    def wickra_NATR(self, period: int = 14, **kwargs):
        """`wickra.NATR`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "NATR", {"period": period})

    def wickra_NVI(self, baseline: float = 1000.0, **kwargs):
        """`wickra.NVI`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "NVI", {"baseline": baseline})

    def wickra_NakedPoc(self, session_len: int = 20, bin_count: int = 24, **kwargs):
        """`wickra.NakedPoc`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "NakedPoc", {"session_len": session_len, "bin_count": bin_count})

    def wickra_NewPriceLines(self, count: int = 5, **kwargs):
        """`wickra.NewPriceLines`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "NewPriceLines", {"count": count})

    def wickra_Nrtr(self, pct: float = 2.0, **kwargs):
        """`wickra.Nrtr`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "Nrtr", {"pct": pct})

    def wickra_OBV(self, **kwargs):
        """`wickra.OBV`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "OBV", {})

    def wickra_OmegaRatio(self, period: int = 14, threshold: float = 0.0, **kwargs):
        """`wickra.OmegaRatio`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "OmegaRatio", {"period": period, "threshold": threshold})

    def wickra_OnNeck(self, **kwargs):
        """`wickra.OnNeck`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "OnNeck", {})

    def wickra_OpeningMarubozu(self, **kwargs):
        """`wickra.OpeningMarubozu`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "OpeningMarubozu", {})

    def wickra_OpeningRange(self, period: int = 6, **kwargs):
        """`wickra.OpeningRange`（第三方库；2 条线）"""
        return _ext_apply(self, "wickra", "OpeningRange", {"period": period})

    def wickra_PGO(self, period: int = 14, **kwargs):
        """`wickra.PGO`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "PGO", {"period": period})

    def wickra_PLUS_DI(self, period: int = 14, **kwargs):
        """`wickra.PLUS_DI`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "PLUS_DI", {"period": period})

    def wickra_PLUS_DM(self, period: int = 14, **kwargs):
        """`wickra.PLUS_DM`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "PLUS_DM", {"period": period})

    def wickra_PMO(self, smoothing1: int = 35, smoothing2: int = 20, **kwargs):
        """`wickra.PMO`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "PMO", {"smoothing1": smoothing1, "smoothing2": smoothing2})

    def wickra_POLARIZED_FRACTAL_EFFICIENCY(self, period: int = 10, smoothing: int = 5, **kwargs):
        """`wickra.POLARIZED_FRACTAL_EFFICIENCY`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "POLARIZED_FRACTAL_EFFICIENCY", {"period": period, "smoothing": smoothing})

    def wickra_PPO(self, fast: int = 12, slow: int = 26, **kwargs):
        """`wickra.PPO`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "PPO", {"fast": fast, "slow": slow})

    def wickra_PSAR(self, af_start: float = 0.02, af_step: float = 0.02, af_max: float = 0.2, **kwargs):
        """`wickra.PSAR`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "PSAR", {"af_start": af_start, "af_step": af_step, "af_max": af_max})

    def wickra_PVI(self, baseline: float = 1000.0, **kwargs):
        """`wickra.PVI`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "PVI", {"baseline": baseline})

    def wickra_PainIndex(self, period: int = 14, **kwargs):
        """`wickra.PainIndex`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "PainIndex", {"period": period})

    def wickra_ParkinsonVolatility(self, period: int = 20, trading_periods: int = 252, **kwargs):
        """`wickra.ParkinsonVolatility`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "ParkinsonVolatility", {"period": period, "trading_periods": trading_periods})

    def wickra_PercentB(self, period: int = 20, multiplier: float = 2.0, **kwargs):
        """`wickra.PercentB`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "PercentB", {"period": period, "multiplier": multiplier})

    def wickra_PercentageTrailingStop(self, percent: float = 5.0, **kwargs):
        """`wickra.PercentageTrailingStop`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "PercentageTrailingStop", {"percent": percent})

    def wickra_PiercingDarkCloud(self, **kwargs):
        """`wickra.PiercingDarkCloud`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "PiercingDarkCloud", {})

    def wickra_PivotReversal(self, left: int = 2, right: int = 2, **kwargs):
        """`wickra.PivotReversal`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "PivotReversal", {"left": left, "right": right})

    def wickra_PointAndFigureBars(self, box_size: int = 14, reversal: int = 3, **kwargs):
        """`wickra.PointAndFigureBars`（第三方库；149 条线）"""
        return _ext_apply(self, "wickra", "PointAndFigureBars", {"box_size": box_size, "reversal": reversal})

    def wickra_PpoHistogram(self, fast: int = 12, slow: int = 26, signal: int = 9, **kwargs):
        """`wickra.PpoHistogram`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "PpoHistogram", {"fast": fast, "slow": slow, "signal": signal})

    def wickra_ProfileShape(self, period: int = 20, bin_count: int = 24, **kwargs):
        """`wickra.ProfileShape`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "ProfileShape", {"period": period, "bin_count": bin_count})

    def wickra_ProfitFactor(self, period: int = 14, **kwargs):
        """`wickra.ProfitFactor`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "ProfitFactor", {"period": period})

    def wickra_ProjectionBands(self, period: int = 14, **kwargs):
        """`wickra.ProjectionBands`（第三方库；3 条线）"""
        return _ext_apply(self, "wickra", "ProjectionBands", {"period": period})

    def wickra_ProjectionOscillator(self, period: int = 14, **kwargs):
        """`wickra.ProjectionOscillator`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "ProjectionOscillator", {"period": period})

    def wickra_QQE(self, rsi_period: int = 14, smoothing: int = 5, factor: float = 4.236, **kwargs):
        """`wickra.QQE`（第三方库；2 条线）"""
        return _ext_apply(self, "wickra", "QQE", {"rsi_period": rsi_period, "smoothing": smoothing, "factor": factor})

    def wickra_Qstick(self, period: int = 10, **kwargs):
        """`wickra.Qstick`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "Qstick", {"period": period})

    def wickra_QuartileBands(self, period: int = 20, **kwargs):
        """`wickra.QuartileBands`（第三方库；3 条线）"""
        return _ext_apply(self, "wickra", "QuartileBands", {"period": period})

    def wickra_REFLEX(self, period: int = 20, **kwargs):
        """`wickra.REFLEX`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "REFLEX", {"period": period})

    def wickra_RMI(self, period: int = 14, momentum: int = 14, **kwargs):
        """`wickra.RMI`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "RMI", {"period": period, "momentum": momentum})

    def wickra_ROC(self, period: int = 10, **kwargs):
        """`wickra.ROC`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "ROC", {"period": period})

    def wickra_ROCP(self, period: int = 10, **kwargs):
        """`wickra.ROCP`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "ROCP", {"period": period})

    def wickra_ROCR(self, period: int = 10, **kwargs):
        """`wickra.ROCR`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "ROCR", {"period": period})

    def wickra_ROCR100(self, period: int = 10, **kwargs):
        """`wickra.ROCR100`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "ROCR100", {"period": period})

    def wickra_ROLLINGMINMAX(self, period: int = 20, **kwargs):
        """`wickra.ROLLINGMINMAX`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "ROLLINGMINMAX", {"period": period})

    def wickra_RSI(self, period: int = 14, **kwargs):
        """`wickra.RSI`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "RSI", {"period": period})

    def wickra_RSX(self, period: int = 14, **kwargs):
        """`wickra.RSX`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "RSX", {"period": period})

    def wickra_RSquared(self, period: int = 14, **kwargs):
        """`wickra.RSquared`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "RSquared", {"period": period})

    def wickra_RVI(self, period: int = 10, **kwargs):
        """`wickra.RVI`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "RVI", {"period": period})

    def wickra_RVIVolatility(self, period: int = 10, **kwargs):
        """`wickra.RVIVolatility`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "RVIVolatility", {"period": period})

    def wickra_RWI(self, period: int = 14, **kwargs):
        """`wickra.RWI`（第三方库；2 条线）"""
        return _ext_apply(self, "wickra", "RWI", {"period": period})

    def wickra_RangeBars(self, range: int = 14, **kwargs):
        """`wickra.RangeBars`（第三方库；957 条线）"""
        return _ext_apply(self, "wickra", "RangeBars", {"range": range})

    def wickra_RealizedVolatility(self, period: int = 20, **kwargs):
        """`wickra.RealizedVolatility`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "RealizedVolatility", {"period": period})

    def wickra_RecoveryFactor(self, **kwargs):
        """`wickra.RecoveryFactor`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "RecoveryFactor", {})

    def wickra_RectangleRange(self, **kwargs):
        """`wickra.RectangleRange`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "RectangleRange", {})

    def wickra_RegimeLabel(self, vol_period: int = 5, lookback: int = 20, **kwargs):
        """`wickra.RegimeLabel`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "RegimeLabel", {"vol_period": vol_period, "lookback": lookback})

    def wickra_RenkoBars(self, box_size: int = 14, **kwargs):
        """`wickra.RenkoBars`（第三方库；602 条线）"""
        return _ext_apply(self, "wickra", "RenkoBars", {"box_size": box_size})

    def wickra_RenkoTrailingStop(self, block_size: float = 1.0, **kwargs):
        """`wickra.RenkoTrailingStop`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "RenkoTrailingStop", {"block_size": block_size})

    def wickra_RickshawMan(self, **kwargs):
        """`wickra.RickshawMan`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "RickshawMan", {})

    def wickra_RisingThreeMethods(self, **kwargs):
        """`wickra.RisingThreeMethods`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "RisingThreeMethods", {})

    def wickra_RogersSatchellVolatility(self, period: int = 20, trading_periods: int = 252, **kwargs):
        """`wickra.RogersSatchellVolatility`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "RogersSatchellVolatility", {"period": period, "trading_periods": trading_periods})

    def wickra_RollingIqr(self, period: int = 14, **kwargs):
        """`wickra.RollingIqr`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "RollingIqr", {"period": period})

    def wickra_RollingPercentileRank(self, period: int = 14, **kwargs):
        """`wickra.RollingPercentileRank`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "RollingPercentileRank", {"period": period})

    def wickra_RollingQuantile(self, period: int = 20, quantile: float = 0.5, **kwargs):
        """`wickra.RollingQuantile`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "RollingQuantile", {"period": period, "quantile": quantile})

    def wickra_RollingVWAP(self, period: int = 14, **kwargs):
        """`wickra.RollingVWAP`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "RollingVWAP", {"period": period})

    def wickra_RoofingFilter(self, lp_period: int = 10, hp_period: int = 48, **kwargs):
        """`wickra.RoofingFilter`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "RoofingFilter", {"lp_period": lp_period, "hp_period": hp_period})

    def wickra_RunBars(self, run_length: int = 14, **kwargs):
        """`wickra.RunBars`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "RunBars", {"run_length": run_length})

    def wickra_RunningDrawdown(self, **kwargs):
        """`wickra.RunningDrawdown`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "RunningDrawdown", {})

    def wickra_SAMPLEENT(self, period: int = 20, m: int = 2, r_factor: float = 0.2, **kwargs):
        """`wickra.SAMPLEENT`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "SAMPLEENT", {"period": period, "m": m, "r_factor": r_factor})

    def wickra_SAREXT(self, start_value: float = 0.0, offset_on_reverse: float = 0.0, accel_init_long: float = 0.02, accel_long: float = 0.02, accel_max_long: float = 0.2, accel_init_short: float = 0.02, accel_short: float = 0.02, accel_max_short: float = 0.2, **kwargs):
        """`wickra.SAREXT`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "SAREXT", {"start_value": start_value, "offset_on_reverse": offset_on_reverse, "accel_init_long": accel_init_long, "accel_long": accel_long, "accel_max_long": accel_max_long, "accel_init_short": accel_init_short, "accel_short": accel_short, "accel_max_short": accel_max_short})

    def wickra_SHANNONENT(self, period: int = 20, bins: int = 8, **kwargs):
        """`wickra.SHANNONENT`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "SHANNONENT", {"period": period, "bins": bins})

    def wickra_SMA(self, period: int = 14, **kwargs):
        """`wickra.SMA`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "SMA", {"period": period})

    def wickra_SMI(self, period: int = 5, d_period: int = 3, d2_period: int = 3, **kwargs):
        """`wickra.SMI`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "SMI", {"period": period, "d_period": d_period, "d2_period": d2_period})

    def wickra_SMMA(self, period: int = 14, **kwargs):
        """`wickra.SMMA`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "SMMA", {"period": period})

    def wickra_STC(self, fast: int = 23, slow: int = 50, schaff_period: int = 10, factor: float = 0.5, **kwargs):
        """`wickra.STC`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "STC", {"fast": fast, "slow": slow, "schaff_period": schaff_period, "factor": factor})

    def wickra_SWMA(self, period: int = 14, **kwargs):
        """`wickra.SWMA`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "SWMA", {"period": period})

    def wickra_SeparatingLines(self, **kwargs):
        """`wickra.SeparatingLines`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "SeparatingLines", {})

    def wickra_Shark(self, **kwargs):
        """`wickra.Shark`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "Shark", {})

    def wickra_SharpeRatio(self, period: int = 14, risk_free: float = 0.0, **kwargs):
        """`wickra.SharpeRatio`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "SharpeRatio", {"period": period, "risk_free": risk_free})

    def wickra_ShootingStar(self, **kwargs):
        """`wickra.ShootingStar`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "ShootingStar", {})

    def wickra_ShortLine(self, **kwargs):
        """`wickra.ShortLine`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "ShortLine", {})

    def wickra_SineWave(self, **kwargs):
        """`wickra.SineWave`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "SineWave", {})

    def wickra_SinglePrints(self, period: int = 20, bin_count: int = 24, **kwargs):
        """`wickra.SinglePrints`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "SinglePrints", {"period": period, "bin_count": bin_count})

    def wickra_Skewness(self, period: int = 20, **kwargs):
        """`wickra.Skewness`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "Skewness", {"period": period})

    def wickra_SmoothedHeikinAshi(self, period: int = 5, **kwargs):
        """`wickra.SmoothedHeikinAshi`（第三方库；4 条线）"""
        return _ext_apply(self, "wickra", "SmoothedHeikinAshi", {"period": period})

    def wickra_SortinoRatio(self, period: int = 14, mar: float = 0.0, **kwargs):
        """`wickra.SortinoRatio`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "SortinoRatio", {"period": period, "mar": mar})

    def wickra_SpinningTop(self, **kwargs):
        """`wickra.SpinningTop`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "SpinningTop", {})

    def wickra_StalledPattern(self, **kwargs):
        """`wickra.StalledPattern`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "StalledPattern", {})

    def wickra_StandardError(self, period: int = 14, **kwargs):
        """`wickra.StandardError`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "StandardError", {"period": period})

    def wickra_StandardErrorBands(self, period: int = 21, multiplier: float = 2.0, **kwargs):
        """`wickra.StandardErrorBands`（第三方库；3 条线）"""
        return _ext_apply(self, "wickra", "StandardErrorBands", {"period": period, "multiplier": multiplier})

    def wickra_StarcBands(self, sma_period: int = 6, atr_period: int = 15, multiplier: float = 2.0, **kwargs):
        """`wickra.StarcBands`（第三方库；3 条线）"""
        return _ext_apply(self, "wickra", "StarcBands", {"sma_period": sma_period, "atr_period": atr_period, "multiplier": multiplier})

    def wickra_StdDev(self, period: int = 20, **kwargs):
        """`wickra.StdDev`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "StdDev", {"period": period})

    def wickra_StepTrailingStop(self, step_size: float = 1.0, **kwargs):
        """`wickra.StepTrailingStop`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "StepTrailingStop", {"step_size": step_size})

    def wickra_SterlingRatio(self, period: int = 12, **kwargs):
        """`wickra.SterlingRatio`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "SterlingRatio", {"period": period})

    def wickra_StickSandwich(self, **kwargs):
        """`wickra.StickSandwich`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "StickSandwich", {})

    def wickra_StochRSI(self, rsi_period: int = 14, stoch_period: int = 14, **kwargs):
        """`wickra.StochRSI`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "StochRSI", {"rsi_period": rsi_period, "stoch_period": stoch_period})

    def wickra_Stochastic(self, k_period: int = 14, d_period: int = 3, **kwargs):
        """`wickra.Stochastic`（第三方库；2 条线）"""
        return _ext_apply(self, "wickra", "Stochastic", {"k_period": k_period, "d_period": d_period})

    def wickra_StochasticCCI(self, period: int = 14, **kwargs):
        """`wickra.StochasticCCI`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "StochasticCCI", {"period": period})

    def wickra_SuperSmoother(self, period: int = 14, **kwargs):
        """`wickra.SuperSmoother`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "SuperSmoother", {"period": period})

    def wickra_SuperTrend(self, atr_period: int = 10, multiplier: float = 3.0, **kwargs):
        """`wickra.SuperTrend`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "SuperTrend", {"atr_period": atr_period, "multiplier": multiplier})

    def wickra_T3(self, period: int = 14, v: float = 0.7, **kwargs):
        """`wickra.T3`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "T3", {"period": period, "v": v})

    def wickra_TDCamouflage(self, **kwargs):
        """`wickra.TDCamouflage`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "TDCamouflage", {})

    def wickra_TDClop(self, **kwargs):
        """`wickra.TDClop`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "TDClop", {})

    def wickra_TDClopwin(self, **kwargs):
        """`wickra.TDClopwin`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "TDClopwin", {})

    def wickra_TDCombo(self, setup_lookback: int = 4, setup_target: int = 9, countdown_lookback: int = 2, countdown_target: int = 13, **kwargs):
        """`wickra.TDCombo`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "TDCombo", {"setup_lookback": setup_lookback, "setup_target": setup_target, "countdown_lookback": countdown_lookback, "countdown_target": countdown_target})

    def wickra_TDCountdown(self, setup_lookback: int = 4, setup_target: int = 9, countdown_lookback: int = 2, countdown_target: int = 13, **kwargs):
        """`wickra.TDCountdown`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "TDCountdown", {"setup_lookback": setup_lookback, "setup_target": setup_target, "countdown_lookback": countdown_lookback, "countdown_target": countdown_target})

    def wickra_TDDWave(self, strength: int = 2, **kwargs):
        """`wickra.TDDWave`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "TDDWave", {"strength": strength})

    def wickra_TDDeMarker(self, period: int = 14, **kwargs):
        """`wickra.TDDeMarker`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "TDDeMarker", {"period": period})

    def wickra_TDDifferential(self, **kwargs):
        """`wickra.TDDifferential`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "TDDifferential", {})

    def wickra_TDLines(self, lookback: int = 4, target: int = 9, **kwargs):
        """`wickra.TDLines`（第三方库；2 条线）"""
        return _ext_apply(self, "wickra", "TDLines", {"lookback": lookback, "target": target})

    def wickra_TDMovingAverage(self, period_st1: int = 5, period_st2: int = 13, **kwargs):
        """`wickra.TDMovingAverage`（第三方库；2 条线）"""
        return _ext_apply(self, "wickra", "TDMovingAverage", {"period_st1": period_st1, "period_st2": period_st2})

    def wickra_TDOpen(self, **kwargs):
        """`wickra.TDOpen`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "TDOpen", {})

    def wickra_TDPressure(self, period: int = 5, **kwargs):
        """`wickra.TDPressure`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "TDPressure", {"period": period})

    def wickra_TDPropulsion(self, **kwargs):
        """`wickra.TDPropulsion`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "TDPropulsion", {})

    def wickra_TDREI(self, period: int = 5, **kwargs):
        """`wickra.TDREI`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "TDREI", {"period": period})

    def wickra_TDRangeProjection(self, **kwargs):
        """`wickra.TDRangeProjection`（第三方库；2 条线）"""
        return _ext_apply(self, "wickra", "TDRangeProjection", {})

    def wickra_TDRiskLevel(self, lookback: int = 4, target: int = 9, **kwargs):
        """`wickra.TDRiskLevel`（第三方库；2 条线）"""
        return _ext_apply(self, "wickra", "TDRiskLevel", {"lookback": lookback, "target": target})

    def wickra_TDSequential(self, setup_lookback: int = 4, setup_target: int = 9, countdown_lookback: int = 2, countdown_target: int = 13, **kwargs):
        """`wickra.TDSequential`（第三方库；2 条线）"""
        return _ext_apply(self, "wickra", "TDSequential", {"setup_lookback": setup_lookback, "setup_target": setup_target, "countdown_lookback": countdown_lookback, "countdown_target": countdown_target})

    def wickra_TDSetup(self, lookback: int = 4, target: int = 9, **kwargs):
        """`wickra.TDSetup`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "TDSetup", {"lookback": lookback, "target": target})

    def wickra_TDTrap(self, **kwargs):
        """`wickra.TDTrap`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "TDTrap", {})

    def wickra_TEMA(self, period: int = 14, **kwargs):
        """`wickra.TEMA`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "TEMA", {"period": period})

    def wickra_TII(self, sma_period: int = 60, dev_period: int = 30, **kwargs):
        """`wickra.TII`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "TII", {"sma_period": sma_period, "dev_period": dev_period})

    def wickra_TRENDFLEX(self, period: int = 20, **kwargs):
        """`wickra.TRENDFLEX`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "TRENDFLEX", {"period": period})

    def wickra_TREND_STRENGTH_INDEX(self, period: int = 20, **kwargs):
        """`wickra.TREND_STRENGTH_INDEX`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "TREND_STRENGTH_INDEX", {"period": period})

    def wickra_TRIMA(self, period: int = 14, **kwargs):
        """`wickra.TRIMA`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "TRIMA", {"period": period})

    def wickra_TRIX(self, period: int = 30, **kwargs):
        """`wickra.TRIX`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "TRIX", {"period": period})

    def wickra_TSF(self, period: int = 14, **kwargs):
        """`wickra.TSF`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "TSF", {"period": period})

    def wickra_TSI(self, long: int = 25, short: int = 13, **kwargs):
        """`wickra.TSI`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "TSI", {"long": long, "short": short})

    def wickra_TSV(self, period: int = 18, **kwargs):
        """`wickra.TSV`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "TSV", {"period": period})

    def wickra_TTM_TREND(self, period: int = 6, **kwargs):
        """`wickra.TTM_TREND`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "TTM_TREND", {"period": period})

    def wickra_TailRatio(self, period: int = 20, **kwargs):
        """`wickra.TailRatio`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "TailRatio", {"period": period})

    def wickra_Takuri(self, **kwargs):
        """`wickra.Takuri`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "Takuri", {})

    def wickra_TasukiGap(self, **kwargs):
        """`wickra.TasukiGap`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "TasukiGap", {})

    def wickra_ThreeDrives(self, **kwargs):
        """`wickra.ThreeDrives`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "ThreeDrives", {})

    def wickra_ThreeInside(self, **kwargs):
        """`wickra.ThreeInside`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "ThreeInside", {})

    def wickra_ThreeLineBreak(self, lines: int = 3, **kwargs):
        """`wickra.ThreeLineBreak`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "ThreeLineBreak", {"lines": lines})

    def wickra_ThreeLineBreakBars(self, lines: int = 3, **kwargs):
        """`wickra.ThreeLineBreakBars`（第三方库；1782 条线）"""
        return _ext_apply(self, "wickra", "ThreeLineBreakBars", {"lines": lines})

    def wickra_ThreeLineStrike(self, **kwargs):
        """`wickra.ThreeLineStrike`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "ThreeLineStrike", {})

    def wickra_ThreeOutside(self, **kwargs):
        """`wickra.ThreeOutside`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "ThreeOutside", {})

    def wickra_ThreeSoldiersOrCrows(self, **kwargs):
        """`wickra.ThreeSoldiersOrCrows`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "ThreeSoldiersOrCrows", {})

    def wickra_ThreeStarsInSouth(self, **kwargs):
        """`wickra.ThreeStarsInSouth`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "ThreeStarsInSouth", {})

    def wickra_Thrusting(self, **kwargs):
        """`wickra.Thrusting`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "Thrusting", {})

    def wickra_TickBars(self, ticks: int = 14, **kwargs):
        """`wickra.TickBars`（第三方库；640 条线）"""
        return _ext_apply(self, "wickra", "TickBars", {"ticks": ticks})

    def wickra_TimeBasedStop(self, max_bars: int = 5, **kwargs):
        """`wickra.TimeBasedStop`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "TimeBasedStop", {"max_bars": max_bars})

    def wickra_TowerTopBottom(self, **kwargs):
        """`wickra.TowerTopBottom`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "TowerTopBottom", {})

    def wickra_TpoProfile(self, period: int = 30, bin_count: int = 50, **kwargs):
        """`wickra.TpoProfile`（第三方库；52 条线）"""
        return _ext_apply(self, "wickra", "TpoProfile", {"period": period, "bin_count": bin_count})

    def wickra_TradeVolumeIndex(self, min_tick: float = 0.25, **kwargs):
        """`wickra.TradeVolumeIndex`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "TradeVolumeIndex", {"min_tick": min_tick})

    def wickra_TrendLabel(self, period: int = 10, **kwargs):
        """`wickra.TrendLabel`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "TrendLabel", {"period": period})

    def wickra_Triangle(self, **kwargs):
        """`wickra.Triangle`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "Triangle", {})

    def wickra_TripleTopBottom(self, **kwargs):
        """`wickra.TripleTopBottom`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "TripleTopBottom", {})

    def wickra_Tristar(self, **kwargs):
        """`wickra.Tristar`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "Tristar", {})

    def wickra_TrueRange(self, **kwargs):
        """`wickra.TrueRange`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "TrueRange", {})

    def wickra_TsfOscillator(self, period: int = 14, **kwargs):
        """`wickra.TsfOscillator`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "TsfOscillator", {"period": period})

    def wickra_TtmSqueeze(self, period: int = 20, bb_mult: float = 2.0, kc_mult: float = 1.5, **kwargs):
        """`wickra.TtmSqueeze`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "TtmSqueeze", {"period": period, "bb_mult": bb_mult, "kc_mult": kc_mult})

    def wickra_Tweezer(self, **kwargs):
        """`wickra.Tweezer`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "Tweezer", {})

    def wickra_TwiggsMoneyFlow(self, period: int = 21, **kwargs):
        """`wickra.TwiggsMoneyFlow`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "TwiggsMoneyFlow", {"period": period})

    def wickra_TwoCrows(self, **kwargs):
        """`wickra.TwoCrows`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "TwoCrows", {})

    def wickra_TypicalPrice(self, **kwargs):
        """`wickra.TypicalPrice`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "TypicalPrice", {})

    def wickra_UNIVERSALOSC(self, period: int = 20, **kwargs):
        """`wickra.UNIVERSALOSC`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "UNIVERSALOSC", {"period": period})

    def wickra_UlcerIndex(self, period: int = 14, **kwargs):
        """`wickra.UlcerIndex`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "UlcerIndex", {"period": period})

    def wickra_UltimateOscillator(self, short: int = 7, mid: int = 14, long: int = 28, **kwargs):
        """`wickra.UltimateOscillator`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "UltimateOscillator", {"short": short, "mid": mid, "long": long})

    def wickra_UniqueThreeRiver(self, **kwargs):
        """`wickra.UniqueThreeRiver`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "UniqueThreeRiver", {})

    def wickra_UpsideGapThreeMethods(self, **kwargs):
        """`wickra.UpsideGapThreeMethods`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "UpsideGapThreeMethods", {})

    def wickra_UpsideGapTwoCrows(self, **kwargs):
        """`wickra.UpsideGapTwoCrows`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "UpsideGapTwoCrows", {})

    def wickra_UpsidePotentialRatio(self, period: int = 14, mar: float = 0.0, **kwargs):
        """`wickra.UpsidePotentialRatio`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "UpsidePotentialRatio", {"period": period, "mar": mar})

    def wickra_VIDYA(self, period: int = 14, cmo_period: int = 9, **kwargs):
        """`wickra.VIDYA`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "VIDYA", {"period": period, "cmo_period": cmo_period})

    def wickra_VWAP(self, **kwargs):
        """`wickra.VWAP`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "VWAP", {})

    def wickra_VWMA(self, period: int = 14, **kwargs):
        """`wickra.VWMA`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "VWMA", {"period": period})

    def wickra_VZO(self, period: int = 14, **kwargs):
        """`wickra.VZO`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "VZO", {"period": period})

    def wickra_ValueArea(self, period: int = 20, bin_count: int = 50, value_area_pct: float = 0.7, **kwargs):
        """`wickra.ValueArea`（第三方库；3 条线）"""
        return _ext_apply(self, "wickra", "ValueArea", {"period": period, "bin_count": bin_count, "value_area_pct": value_area_pct})

    def wickra_ValueAtRisk(self, period: int = 14, confidence: float = 0.95, **kwargs):
        """`wickra.ValueAtRisk`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "ValueAtRisk", {"period": period, "confidence": confidence})

    def wickra_Variance(self, period: int = 20, **kwargs):
        """`wickra.Variance`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "Variance", {"period": period})

    def wickra_VerticalHorizontalFilter(self, period: int = 28, **kwargs):
        """`wickra.VerticalHorizontalFilter`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "VerticalHorizontalFilter", {"period": period})

    def wickra_VolatilityCone(self, window: int = 20, lookback: int = 60, **kwargs):
        """`wickra.VolatilityCone`（第三方库；5 条线）"""
        return _ext_apply(self, "wickra", "VolatilityCone", {"window": window, "lookback": lookback})

    def wickra_VolatilityOfVolatility(self, vol_window: int = 20, vov_window: int = 20, **kwargs):
        """`wickra.VolatilityOfVolatility`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "VolatilityOfVolatility", {"vol_window": vol_window, "vov_window": vov_window})

    def wickra_VolatilityRatio(self, period: int = 14, **kwargs):
        """`wickra.VolatilityRatio`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "VolatilityRatio", {"period": period})

    def wickra_VoltyStop(self, atr_period: int = 14, multiplier: float = 2.0, **kwargs):
        """`wickra.VoltyStop`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "VoltyStop", {"atr_period": atr_period, "multiplier": multiplier})

    def wickra_VolumeBars(self, volume_per_bar: int = 14, **kwargs):
        """`wickra.VolumeBars`（第三方库；8927 条线）"""
        return _ext_apply(self, "wickra", "VolumeBars", {"volume_per_bar": volume_per_bar})

    def wickra_VolumeOscillator(self, fast: int = 14, slow: int = 28, **kwargs):
        """`wickra.VolumeOscillator`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "VolumeOscillator", {"fast": fast, "slow": slow})

    def wickra_VolumePriceTrend(self, **kwargs):
        """`wickra.VolumePriceTrend`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "VolumePriceTrend", {})

    def wickra_VolumeProfile(self, period: int = 20, bin_count: int = 50, **kwargs):
        """`wickra.VolumeProfile`（第三方库；52 条线）"""
        return _ext_apply(self, "wickra", "VolumeProfile", {"period": period, "bin_count": bin_count})

    def wickra_VolumeRsi(self, period: int = 14, **kwargs):
        """`wickra.VolumeRsi`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "VolumeRsi", {"period": period})

    def wickra_VolumeWeightedMacd(self, fast: int = 12, slow: int = 26, signal: int = 9, **kwargs):
        """`wickra.VolumeWeightedMacd`（第三方库；3 条线）"""
        return _ext_apply(self, "wickra", "VolumeWeightedMacd", {"fast": fast, "slow": slow, "signal": signal})

    def wickra_VolumeWeightedSr(self, period: int = 20, **kwargs):
        """`wickra.VolumeWeightedSr`（第三方库；2 条线）"""
        return _ext_apply(self, "wickra", "VolumeWeightedSr", {"period": period})

    def wickra_Vortex(self, period: int = 14, **kwargs):
        """`wickra.Vortex`（第三方库；2 条线）"""
        return _ext_apply(self, "wickra", "Vortex", {"period": period})

    def wickra_VwapStdDevBands(self, multiplier: float = 2.0, **kwargs):
        """`wickra.VwapStdDevBands`（第三方库；4 条线）"""
        return _ext_apply(self, "wickra", "VwapStdDevBands", {"multiplier": multiplier})

    def wickra_WAVE_PM(self, length: int = 32, smoothing: int = 3, **kwargs):
        """`wickra.WAVE_PM`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "WAVE_PM", {"length": length, "smoothing": smoothing})

    def wickra_WMA(self, period: int = 14, **kwargs):
        """`wickra.WMA`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "WMA", {"period": period})

    def wickra_Wad(self, **kwargs):
        """`wickra.Wad`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "Wad", {})

    def wickra_WaveTrend(self, channel_period: int = 10, average_period: int = 21, signal_period: int = 4, **kwargs):
        """`wickra.WaveTrend`（第三方库；2 条线）"""
        return _ext_apply(self, "wickra", "WaveTrend", {"channel_period": channel_period, "average_period": average_period, "signal_period": signal_period})

    def wickra_Wedge(self, **kwargs):
        """`wickra.Wedge`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "Wedge", {})

    def wickra_WeightedClose(self, **kwargs):
        """`wickra.WeightedClose`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "WeightedClose", {})

    def wickra_WickRatio(self, **kwargs):
        """`wickra.WickRatio`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "WickRatio", {})

    def wickra_WilliamsFractals(self, **kwargs):
        """`wickra.WilliamsFractals`（第三方库；2 条线）"""
        return _ext_apply(self, "wickra", "WilliamsFractals", {})

    def wickra_WilliamsR(self, period: int = 14, **kwargs):
        """`wickra.WilliamsR`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "WilliamsR", {"period": period})

    def wickra_WinRate(self, period: int = 20, **kwargs):
        """`wickra.WinRate`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "WinRate", {"period": period})

    def wickra_WoodiePivots(self, **kwargs):
        """`wickra.WoodiePivots`（第三方库；5 条线）"""
        return _ext_apply(self, "wickra", "WoodiePivots", {})

    def wickra_YangZhangVolatility(self, period: int = 20, trading_periods: int = 252, **kwargs):
        """`wickra.YangZhangVolatility`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "YangZhangVolatility", {"period": period, "trading_periods": trading_periods})

    def wickra_YoyoExit(self, atr_period: int = 14, multiplier: float = 2.0, **kwargs):
        """`wickra.YoyoExit`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "YoyoExit", {"atr_period": atr_period, "multiplier": multiplier})

    def wickra_ZLEMA(self, period: int = 14, **kwargs):
        """`wickra.ZLEMA`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "ZLEMA", {"period": period})

    def wickra_ZScore(self, period: int = 20, **kwargs):
        """`wickra.ZScore`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "ZScore", {"period": period})

    def wickra_ZeroLagMACD(self, fast: int = 12, slow: int = 26, signal: int = 9, **kwargs):
        """`wickra.ZeroLagMACD`（第三方库；3 条线）"""
        return _ext_apply(self, "wickra", "ZeroLagMACD", {"fast": fast, "slow": slow, "signal": signal})

    def wickra_ZigZag(self, threshold: float = 0.05, **kwargs):
        """`wickra.ZigZag`（第三方库；1 条线）"""
        return _ext_apply(self, "wickra", "ZigZag", {"threshold": threshold})

    def vta_absolute_strength_index_oscillator(self, ema_length: int | None = None, signal_length: int | None = None, kernel: str | None = None, **kwargs):
        """`vector_ta.absolute_strength_index_oscillator`（第三方库；3 条线）"""
        return _ext_apply(self, "vector_ta", "absolute_strength_index_oscillator", {"ema_length": ema_length, "signal_length": signal_length, "kernel": kernel})

    def vta_accumulation_swing_index(self, daily_limit: float = 10000.0, kernel: str | None = None, **kwargs):
        """`vector_ta.accumulation_swing_index`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "accumulation_swing_index", {"daily_limit": daily_limit, "kernel": kernel})

    def vta_acosc(self, kernel: str | None = None, **kwargs):
        """`vector_ta.acosc`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "acosc", {"kernel": kernel})

    def vta_ad(self, kernel: str | None = None, **kwargs):
        """`vector_ta.ad`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "ad", {"kernel": kernel})

    def vta_adaptive_macd(self, length: int = 14, fast_period: int = 12, slow_period: int = 26, signal_period: int = 9, kernel: str | None = None, **kwargs):
        """`vector_ta.adaptive_macd`（第三方库；3 条线）"""
        return _ext_apply(self, "vector_ta", "adaptive_macd", {"length": length, "fast_period": fast_period, "slow_period": slow_period, "signal_period": signal_period, "kernel": kernel})

    def vta_adaptive_momentum_oscillator(self, length: int | None = None, smoothing_length: int | None = None, **kwargs):
        """`vector_ta.adaptive_momentum_oscillator`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "adaptive_momentum_oscillator", {"length": length, "smoothing_length": smoothing_length})

    def vta_adosc(self, short_period: int = 12, long_period: int = 26, kernel: str | None = None, **kwargs):
        """`vector_ta.adosc`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "adosc", {"short_period": short_period, "long_period": long_period, "kernel": kernel})

    def vta_advance_decline_line(self, kernel: str | None = None, **kwargs):
        """`vector_ta.advance_decline_line`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "advance_decline_line", {"kernel": kernel})

    def vta_adx(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.adx`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "adx", {"period": period, "kernel": kernel})

    def vta_adxr(self, period: int | None = None, kernel: str | None = None, **kwargs):
        """`vector_ta.adxr`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "adxr", {"period": period, "kernel": kernel})

    def vta_alphatrend(self, coeff: float = 1.0, period: int = 14, no_volume: bool = False, kernel: str | None = None, **kwargs):
        """`vector_ta.alphatrend`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "alphatrend", {"coeff": coeff, "period": period, "no_volume": no_volume, "kernel": kernel})

    def vta_ao(self, short_period: int = 12, long_period: int = 26, kernel: str | None = None, **kwargs):
        """`vector_ta.ao`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "ao", {"short_period": short_period, "long_period": long_period, "kernel": kernel})

    def vta_apo(self, short_period: int = 12, long_period: int = 26, kernel: str | None = None, **kwargs):
        """`vector_ta.apo`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "apo", {"short_period": short_period, "long_period": long_period, "kernel": kernel})

    def vta_aroon(self, length: int = 25, kernel: str | None = None, **kwargs):
        """`vector_ta.aroon`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "aroon", {"length": length, "kernel": kernel})

    def vta_aroonosc(self, length: int = 25, kernel: str | None = None, **kwargs):
        """`vector_ta.aroonosc`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "aroonosc", {"length": length, "kernel": kernel})

    def vta_aso(self, period: int | None = None, mode: str | None = None, kernel: str | None = None, **kwargs):
        """`vector_ta.aso`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "aso", {"period": period, "mode": mode, "kernel": kernel})

    def vta_atr(self, length: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.atr`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "atr", {"length": length, "kernel": kernel})

    def vta_atr_percentile(self, atr_length: int = 10, percentile_length: int = 50, kernel: str | None = None, **kwargs):
        """`vector_ta.atr_percentile`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "atr_percentile", {"atr_length": atr_length, "percentile_length": percentile_length, "kernel": kernel})

    def vta_avsl(self, fast_period: int | None = None, slow_period: int | None = None, multiplier: float | None = None, kernel: str | None = None, **kwargs):
        """`vector_ta.avsl`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "avsl", {"fast_period": fast_period, "slow_period": slow_period, "multiplier": multiplier, "kernel": kernel})

    def vta_bollinger_bands(self, period: int = 14, devup: float = 2.0, devdn: float = 2.0, matype: str = 'sma', devtype: int = 0, kernel: str | None = None, **kwargs):
        """`vector_ta.bollinger_bands`（第三方库；3 条线）"""
        return _ext_apply(self, "vector_ta", "bollinger_bands", {"period": period, "devup": devup, "devdn": devdn, "matype": matype, "devtype": devtype, "kernel": kernel})

    def vta_bop(self, **kwargs):
        """`vector_ta.bop`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "bop", {})

    def vta_buff_averages(self, fast_period: int = 12, slow_period: int = 26, kernel: str | None = None, **kwargs):
        """`vector_ta.buff_averages`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "buff_averages", {"fast_period": fast_period, "slow_period": slow_period, "kernel": kernel})

    def vta_bull_power_vs_bear_power(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.bull_power_vs_bear_power`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "bull_power_vs_bear_power", {"period": period, "kernel": kernel})

    def vta_cci(self, period: int = 20, kernel: str | None = None, **kwargs):
        """`vector_ta.cci`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "cci", {"period": period, "kernel": kernel})

    def vta_cci_cycle(self, length: int = 14, factor: float = 0.5, kernel: str | None = None, **kwargs):
        """`vector_ta.cci_cycle`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "cci_cycle", {"length": length, "factor": factor, "kernel": kernel})

    def vta_cfo(self, period: int = 14, scalar: float = 2.0, kernel: str | None = None, **kwargs):
        """`vector_ta.cfo`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "cfo", {"period": period, "scalar": scalar, "kernel": kernel})

    def vta_cg(self, period: int | None = None, **kwargs):
        """`vector_ta.cg`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "cg", {"period": period})

    def vta_chandelier_exit(self, period: int | None = None, mult: str | None = None, use_close: str | None = None, kernel: str | None = None, **kwargs):
        """`vector_ta.chandelier_exit`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "chandelier_exit", {"period": period, "mult": mult, "use_close": use_close, "kernel": kernel})

    def vta_cmo(self, period: int | None = None, kernel: str | None = None, **kwargs):
        """`vector_ta.cmo`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "cmo", {"period": period, "kernel": kernel})

    def vta_corrected_moving_average(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.corrected_moving_average`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "corrected_moving_average", {"period": period, "kernel": kernel})

    def vta_correl_hl(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.correl_hl`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "correl_hl", {"period": period, "kernel": kernel})

    def vta_cvi(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.cvi`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "cvi", {"period": period, "kernel": kernel})

    def vta_cwma(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.cwma`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "cwma", {"period": period, "kernel": kernel})

    def vta_dec_osc(self, hp_period: int = 125, k: float = 1.0, kernel: str | None = None, **kwargs):
        """`vector_ta.dec_osc`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "dec_osc", {"hp_period": hp_period, "k": k, "kernel": kernel})

    def vta_decycler(self, hp_period: int | None = None, k: float | None = None, kernel: str | None = None, **kwargs):
        """`vector_ta.decycler`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "decycler", {"hp_period": hp_period, "k": k, "kernel": kernel})

    def vta_dema(self, period: int = 20, kernel: str | None = None, **kwargs):
        """`vector_ta.dema`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "dema", {"period": period, "kernel": kernel})

    def vta_demand_index(self, len_bs: str | None = None, len_bs_ma: str | None = None, len_di_ma: str | None = None, ma_type: str | None = None, kernel: str | None = None, **kwargs):
        """`vector_ta.demand_index`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "demand_index", {"len_bs": len_bs, "len_bs_ma": len_bs_ma, "len_di_ma": len_di_ma, "ma_type": ma_type, "kernel": kernel})

    def vta_di(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.di`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "di", {"period": period, "kernel": kernel})

    def vta_didi_index(self, short_length: int | None = None, medium_length: int | None = None, long_length: int | None = None, kernel: str | None = None, **kwargs):
        """`vector_ta.didi_index`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "didi_index", {"short_length": short_length, "medium_length": medium_length, "long_length": long_length, "kernel": kernel})

    def vta_directional_imbalance_index(self, length: int = 14, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.directional_imbalance_index`（第三方库；6 条线）"""
        return _ext_apply(self, "vector_ta", "directional_imbalance_index", {"length": length, "period": period, "kernel": kernel})

    def vta_disparity_index(self, ema_period: int = 14, lookback_period: int = 14, smoothing_period: int = 9, smoothing_type: str = 'ema', kernel: str | None = None, **kwargs):
        """`vector_ta.disparity_index`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "disparity_index", {"ema_period": ema_period, "lookback_period": lookback_period, "smoothing_period": smoothing_period, "smoothing_type": smoothing_type, "kernel": kernel})

    def vta_dm(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.dm`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "dm", {"period": period, "kernel": kernel})

    def vta_dma(self, hull_length: int = 7, ema_length: int = 20, ema_gain_limit: int = 50, hull_ma_type: str = 'WMA', kernel: str | None = None, **kwargs):
        """`vector_ta.dma`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "dma", {"hull_length": hull_length, "ema_length": ema_length, "ema_gain_limit": ema_gain_limit, "hull_ma_type": hull_ma_type, "kernel": kernel})

    def vta_donchian(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.donchian`（第三方库；3 条线）"""
        return _ext_apply(self, "vector_ta", "donchian", {"period": period, "kernel": kernel})

    def vta_donchian_channel_width(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.donchian_channel_width`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "donchian_channel_width", {"period": period, "kernel": kernel})

    def vta_dpo(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.dpo`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "dpo", {"period": period, "kernel": kernel})

    def vta_dual_ulcer_index(self, period: int = 14, auto_threshold: bool = True, threshold: float = 0.5, kernel: str | None = None, **kwargs):
        """`vector_ta.dual_ulcer_index`（第三方库；3 条线）"""
        return _ext_apply(self, "vector_ta", "dual_ulcer_index", {"period": period, "auto_threshold": auto_threshold, "threshold": threshold, "kernel": kernel})

    def vta_dvdiqqe(self, period: int | None = None, smoothing_period: int | None = None, fast_multiplier: str | None = None, slow_multiplier: str | None = None, volume_type: str | None = None, center_type: str | None = None, tick_size: str | None = None, kernel: str | None = None, **kwargs):
        """`vector_ta.dvdiqqe`（第三方库；4 条线）"""
        return _ext_apply(self, "vector_ta", "dvdiqqe", {"period": period, "smoothing_period": smoothing_period, "fast_multiplier": fast_multiplier, "slow_multiplier": slow_multiplier, "volume_type": volume_type, "center_type": center_type, "tick_size": tick_size, "kernel": kernel})

    def vta_dx(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.dx`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "dx", {"period": period, "kernel": kernel})

    def vta_dynamic_momentum_index(self, rsi_period: int = 14, volatility_period: int = 5, volatility_sma_period: int = 10, upper_limit: int = 30, lower_limit: int = 5, kernel: str | None = None, **kwargs):
        """`vector_ta.dynamic_momentum_index`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "dynamic_momentum_index", {"rsi_period": rsi_period, "volatility_period": volatility_period, "volatility_sma_period": volatility_sma_period, "upper_limit": upper_limit, "lower_limit": lower_limit, "kernel": kernel})

    def vta_edcf(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.edcf`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "edcf", {"period": period, "kernel": kernel})

    def vta_efi(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.efi`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "efi", {"period": period, "kernel": kernel})

    def vta_ehlers_adaptive_cg(self, alpha: float | None = None, **kwargs):
        """`vector_ta.ehlers_adaptive_cg`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "ehlers_adaptive_cg", {"alpha": alpha})

    def vta_ehlers_autocorrelation_periodogram(self, min_period: int | None = None, max_period: int | None = None, avg_length: int | None = None, enhance: str | None = None, kernel: str | None = None, **kwargs):
        """`vector_ta.ehlers_autocorrelation_periodogram`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "ehlers_autocorrelation_periodogram", {"min_period": min_period, "max_period": max_period, "avg_length": avg_length, "enhance": enhance, "kernel": kernel})

    def vta_ehlers_detrending_filter(self, length: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.ehlers_detrending_filter`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "ehlers_detrending_filter", {"length": length, "kernel": kernel})

    def vta_ehlers_ecema(self, length: int = 14, gain_limit: int = 50, pine_compatible: bool = False, confirmed_only: bool = False, kernel: str | None = None, **kwargs):
        """`vector_ta.ehlers_ecema`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "ehlers_ecema", {"length": length, "gain_limit": gain_limit, "pine_compatible": pine_compatible, "confirmed_only": confirmed_only, "kernel": kernel})

    def vta_ehlers_fm_demodulator(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.ehlers_fm_demodulator`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "ehlers_fm_demodulator", {"period": period, "kernel": kernel})

    def vta_ehlers_kama(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.ehlers_kama`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "ehlers_kama", {"period": period, "kernel": kernel})

    def vta_ehlers_linear_extrapolation_predictor(self, high_pass_length: int | None = None, low_pass_length: int | None = None, gain: str | None = None, bars_forward: str | None = None, signal_mode: str | None = None, kernel: str | None = None, **kwargs):
        """`vector_ta.ehlers_linear_extrapolation_predictor`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "ehlers_linear_extrapolation_predictor", {"high_pass_length": high_pass_length, "low_pass_length": low_pass_length, "gain": gain, "bars_forward": bars_forward, "signal_mode": signal_mode, "kernel": kernel})

    def vta_ehlers_pma(self, kernel: str | None = None, **kwargs):
        """`vector_ta.ehlers_pma`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "ehlers_pma", {"kernel": kernel})

    def vta_ehlers_smoothed_adaptive_momentum(self, alpha: float = 0.07, cutoff: float = 8.0, kernel: str | None = None, **kwargs):
        """`vector_ta.ehlers_smoothed_adaptive_momentum`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "ehlers_smoothed_adaptive_momentum", {"alpha": alpha, "cutoff": cutoff, "kernel": kernel})

    def vta_ehlers_undersampled_double_moving_average(self, fast_length: int = 6, slow_length: int = 12, sample_length: int = 5, kernel: str | None = None, **kwargs):
        """`vector_ta.ehlers_undersampled_double_moving_average`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "ehlers_undersampled_double_moving_average", {"fast_length": fast_length, "slow_length": slow_length, "sample_length": sample_length, "kernel": kernel})

    def vta_ehma(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.ehma`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "ehma", {"period": period, "kernel": kernel})

    def vta_ema(self, period: int = 20, kernel: str | None = None, **kwargs):
        """`vector_ta.ema`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "ema", {"period": period, "kernel": kernel})

    def vta_emv(self, kernel: str | None = None, **kwargs):
        """`vector_ta.emv`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "emv", {"kernel": kernel})

    def vta_epma(self, period: int = 14, offset: int = 0, kernel: str | None = None, **kwargs):
        """`vector_ta.epma`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "epma", {"period": period, "offset": offset, "kernel": kernel})

    def vta_er(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.er`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "er", {"period": period, "kernel": kernel})

    def vta_eri(self, period: int = 14, ma_type: str = 'ema', kernel: str | None = None, **kwargs):
        """`vector_ta.eri`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "eri", {"period": period, "ma_type": ma_type, "kernel": kernel})

    def vta_ewma_volatility(self, lambda_: float = 0.94, kernel: str | None = None, **kwargs):
        """`vector_ta.ewma_volatility`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "ewma_volatility", {"lambda_": lambda_, "kernel": kernel})

    def vta_fisher(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.fisher`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "fisher", {"period": period, "kernel": kernel})

    def vta_fosc(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.fosc`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "fosc", {"period": period, "kernel": kernel})

    def vta_fractal_dimension_index(self, length: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.fractal_dimension_index`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "fractal_dimension_index", {"length": length, "kernel": kernel})

    def vta_fwma(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.fwma`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "fwma", {"period": period, "kernel": kernel})

    def vta_garman_klass_volatility(self, lookback: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.garman_klass_volatility`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "garman_klass_volatility", {"lookback": lookback, "kernel": kernel})

    def vta_gatorosc(self, jaws_length: int = 13, jaws_shift: int = 8, teeth_length: int = 8, teeth_shift: int = 5, lips_length: int = 5, lips_shift: int = 3, kernel: str | None = None, **kwargs):
        """`vector_ta.gatorosc`（第三方库；4 条线）"""
        return _ext_apply(self, "vector_ta", "gatorosc", {"jaws_length": jaws_length, "jaws_shift": jaws_shift, "teeth_length": teeth_length, "teeth_shift": teeth_shift, "lips_length": lips_length, "lips_shift": lips_shift, "kernel": kernel})

    def vta_gmma_oscillator(self, gmma_type: str = 'guppy', smooth_length: int = 1, signal_length: int = 13, anchor_minutes: int = 0, interval_minutes: str | None = None, kernel: str | None = None, **kwargs):
        """`vector_ta.gmma_oscillator`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "gmma_oscillator", {"gmma_type": gmma_type, "smooth_length": smooth_length, "signal_length": signal_length, "anchor_minutes": anchor_minutes, "interval_minutes": interval_minutes, "kernel": kernel})

    def vta_gopalakrishnan_range_index(self, length: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.gopalakrishnan_range_index`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "gopalakrishnan_range_index", {"length": length, "kernel": kernel})

    def vta_highpass(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.highpass`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "highpass", {"period": period, "kernel": kernel})

    def vta_historical_volatility(self, lookback: int = 20, annualization_days: float = 250.0, kernel: str | None = None, **kwargs):
        """`vector_ta.historical_volatility`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "historical_volatility", {"lookback": lookback, "annualization_days": annualization_days, "kernel": kernel})

    def vta_historical_volatility_percentile(self, length: int = 14, annual_length: int = 252, kernel: str | None = None, **kwargs):
        """`vector_ta.historical_volatility_percentile`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "historical_volatility_percentile", {"length": length, "annual_length": annual_length, "kernel": kernel})

    def vta_hma(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.hma`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "hma", {"period": period, "kernel": kernel})

    def vta_impulse_macd(self, length_ma: int = 34, length_signal: int = 9, kernel: str | None = None, **kwargs):
        """`vector_ta.impulse_macd`（第三方库；3 条线）"""
        return _ext_apply(self, "vector_ta", "impulse_macd", {"length_ma": length_ma, "length_signal": length_signal, "kernel": kernel})

    def vta_intraday_momentum_index(self, length: int | None = None, length_ma: str | None = None, mult: str | None = None, length_bb: str | None = None, apply_smoothing: str | None = None, low_band: str | None = None, kernel: str | None = None, **kwargs):
        """`vector_ta.intraday_momentum_index`（第三方库；4 条线）"""
        return _ext_apply(self, "vector_ta", "intraday_momentum_index", {"length": length, "length_ma": length_ma, "mult": mult, "length_bb": length_bb, "apply_smoothing": apply_smoothing, "low_band": low_band, "kernel": kernel})

    def vta_jma(self, period: int = 14, phase: float = 50.0, power: int = 2, kernel: str | None = None, **kwargs):
        """`vector_ta.jma`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "jma", {"period": period, "phase": phase, "power": power, "kernel": kernel})

    def vta_jsa(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.jsa`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "jsa", {"period": period, "kernel": kernel})

    def vta_kairi_relative_index(self, length: int = 14, ma_type: str = 'SMA', kernel: str | None = None, **kwargs):
        """`vector_ta.kairi_relative_index`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "kairi_relative_index", {"length": length, "ma_type": ma_type, "kernel": kernel})

    def vta_kama(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.kama`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "kama", {"period": period, "kernel": kernel})

    def vta_kase_peak_oscillator_with_divergences(self, deviations: str | None = None, short_cycle: str | None = None, long_cycle: str | None = None, sensitivity: str | None = None, all_peaks_mode: str | None = None, lb_r: str | None = None, lb_l: str | None = None, range_upper: str | None = None, range_lower: str | None = None, plot_bull: str | None = None, plot_hidden_bull: str | None = None, plot_bear: str | None = None, plot_hidden_bear: str | None = None, kernel: str | None = None, **kwargs):
        """`vector_ta.kase_peak_oscillator_with_divergences`（第三方库；9 条线）"""
        return _ext_apply(self, "vector_ta", "kase_peak_oscillator_with_divergences", {"deviations": deviations, "short_cycle": short_cycle, "long_cycle": long_cycle, "sensitivity": sensitivity, "all_peaks_mode": all_peaks_mode, "lb_r": lb_r, "lb_l": lb_l, "range_upper": range_upper, "range_lower": range_lower, "plot_bull": plot_bull, "plot_hidden_bull": plot_hidden_bull, "plot_bear": plot_bear, "plot_hidden_bear": plot_hidden_bear, "kernel": kernel})

    def vta_kaufmanstop(self, period: int = 14, mult: float = 2.0, direction: str = 'long', ma_type: str = 'sma', kernel: str | None = None, **kwargs):
        """`vector_ta.kaufmanstop`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "kaufmanstop", {"period": period, "mult": mult, "direction": direction, "ma_type": ma_type, "kernel": kernel})

    def vta_kdj(self, fast_k_period: int = 9, slow_k_period: int = 3, slow_k_ma_type: str = 'sma', slow_d_period: int = 3, slow_d_ma_type: str = 'sma', kernel: str | None = None, **kwargs):
        """`vector_ta.kdj`（第三方库；3 条线）"""
        return _ext_apply(self, "vector_ta", "kdj", {"fast_k_period": fast_k_period, "slow_k_period": slow_k_period, "slow_k_ma_type": slow_k_ma_type, "slow_d_period": slow_d_period, "slow_d_ma_type": slow_d_ma_type, "kernel": kernel})

    def vta_keltner(self, period: int = 14, multiplier: float = 3.0, ma_type: str = 'ema', kernel: str | None = None, **kwargs):
        """`vector_ta.keltner`（第三方库；3 条线）"""
        return _ext_apply(self, "vector_ta", "keltner", {"period": period, "multiplier": multiplier, "ma_type": ma_type, "kernel": kernel})

    def vta_keltner_channel_width_oscillator(self, length: int = 14, multiplier: float = 3.0, use_exponential: bool = True, bands_style: str = 'Average True Range', atr_length: int = 10, kernel: str | None = None, **kwargs):
        """`vector_ta.keltner_channel_width_oscillator`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "keltner_channel_width_oscillator", {"length": length, "multiplier": multiplier, "use_exponential": use_exponential, "bands_style": bands_style, "atr_length": atr_length, "kernel": kernel})

    def vta_kst(self, sma_period1: str | None = None, sma_period2: str | None = None, sma_period3: str | None = None, sma_period4: str | None = None, roc_period1: str | None = None, roc_period2: str | None = None, roc_period3: str | None = None, roc_period4: str | None = None, signal_period: int | None = None, kernel: str | None = None, **kwargs):
        """`vector_ta.kst`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "kst", {"sma_period1": sma_period1, "sma_period2": sma_period2, "sma_period3": sma_period3, "sma_period4": sma_period4, "roc_period1": roc_period1, "roc_period2": roc_period2, "roc_period3": roc_period3, "roc_period4": roc_period4, "signal_period": signal_period, "kernel": kernel})

    def vta_kurtosis(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.kurtosis`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "kurtosis", {"period": period, "kernel": kernel})

    def vta_kvo(self, short_period: int | None = None, long_period: int | None = None, kernel: str | None = None, **kwargs):
        """`vector_ta.kvo`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "kvo", {"short_period": short_period, "long_period": long_period, "kernel": kernel})

    def vta_l1_ehlers_phasor(self, domestic_cycle_length: int = 15, kernel: str | None = None, **kwargs):
        """`vector_ta.l1_ehlers_phasor`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "l1_ehlers_phasor", {"domestic_cycle_length": domestic_cycle_length, "kernel": kernel})

    def vta_l2_ehlers_signal_to_noise(self, smooth_period: int = 10, kernel: str | None = None, **kwargs):
        """`vector_ta.l2_ehlers_signal_to_noise`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "l2_ehlers_signal_to_noise", {"smooth_period": smooth_period, "kernel": kernel})

    def vta_linear_correlation_oscillator(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.linear_correlation_oscillator`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "linear_correlation_oscillator", {"period": period, "kernel": kernel})

    def vta_linear_regression_intensity(self, lookback_period: int = 12, range_tolerance: float = 90.0, linreg_length: int = 90, kernel: str | None = None, **kwargs):
        """`vector_ta.linear_regression_intensity`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "linear_regression_intensity", {"lookback_period": lookback_period, "range_tolerance": range_tolerance, "linreg_length": linreg_length, "kernel": kernel})

    def vta_linearreg_angle(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.linearreg_angle`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "linearreg_angle", {"period": period, "kernel": kernel})

    def vta_linearreg_intercept(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.linearreg_intercept`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "linearreg_intercept", {"period": period, "kernel": kernel})

    def vta_linearreg_slope(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.linearreg_slope`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "linearreg_slope", {"period": period, "kernel": kernel})

    def vta_linreg(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.linreg`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "linreg", {"period": period, "kernel": kernel})

    def vta_maaq(self, period: int = 14, fast_period: int = 12, slow_period: int = 26, kernel: str | None = None, **kwargs):
        """`vector_ta.maaq`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "maaq", {"period": period, "fast_period": fast_period, "slow_period": slow_period, "kernel": kernel})

    def vta_mab(self, fast_period: int = 12, slow_period: int = 26, devup: float = 1.0, devdn: float = 1.0, fast_ma_type: str = 'sma', slow_ma_type: str = 'sma', kernel: str | None = None, **kwargs):
        """`vector_ta.mab`（第三方库；3 条线）"""
        return _ext_apply(self, "vector_ta", "mab", {"fast_period": fast_period, "slow_period": slow_period, "devup": devup, "devdn": devdn, "fast_ma_type": fast_ma_type, "slow_ma_type": slow_ma_type, "kernel": kernel})

    def vta_macd_wave_signal_pro(self, kernel: str | None = None, **kwargs):
        """`vector_ta.macd_wave_signal_pro`（第三方库；4 条线）"""
        return _ext_apply(self, "vector_ta", "macd_wave_signal_pro", {"kernel": kernel})

    def vta_market_meanness_index(self, length: int = 14, source_mode: str = 'Price', kernel: str | None = None, **kwargs):
        """`vector_ta.market_meanness_index`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "market_meanness_index", {"length": length, "source_mode": source_mode, "kernel": kernel})

    def vta_marketefi(self, kernel: str | None = None, **kwargs):
        """`vector_ta.marketefi`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "marketefi", {"kernel": kernel})

    def vta_mass(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.mass`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "mass", {"period": period, "kernel": kernel})

    def vta_mean_ad(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.mean_ad`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "mean_ad", {"period": period, "kernel": kernel})

    def vta_medium_ad(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.medium_ad`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "medium_ad", {"period": period, "kernel": kernel})

    def vta_medprice(self, kernel: str | None = None, **kwargs):
        """`vector_ta.medprice`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "medprice", {"kernel": kernel})

    def vta_midpoint(self, period: int | None = None, kernel: str | None = None, **kwargs):
        """`vector_ta.midpoint`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "midpoint", {"period": period, "kernel": kernel})

    def vta_midprice(self, period: int = 20, kernel: str | None = None, **kwargs):
        """`vector_ta.midprice`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "midprice", {"period": period, "kernel": kernel})

    def vta_mod_god_mode(self, n1: str | None = None, n2: str | None = None, n3: str | None = None, mode: str | None = None, use_volume: str | None = None, kernel: str | None = None, **kwargs):
        """`vector_ta.mod_god_mode`（第三方库；3 条线）"""
        return _ext_apply(self, "vector_ta", "mod_god_mode", {"n1": n1, "n2": n2, "n3": n3, "mode": mode, "use_volume": use_volume, "kernel": kernel})

    def vta_mom(self, period: int = 10, kernel: str | None = None, **kwargs):
        """`vector_ta.mom`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "mom", {"period": period, "kernel": kernel})

    def vta_momentum_ratio_oscillator(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.momentum_ratio_oscillator`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "momentum_ratio_oscillator", {"period": period, "kernel": kernel})

    def vta_msw(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.msw`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "msw", {"period": period, "kernel": kernel})

    def vta_mwdx(self, factor: float = 0.5, kernel: str | None = None, **kwargs):
        """`vector_ta.mwdx`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "mwdx", {"factor": factor, "kernel": kernel})

    def vta_nadaraya_watson_envelope(self, bandwidth: float = 8.0, multiplier: float = 3.0, lookback: int = 500, kernel: str | None = None, **kwargs):
        """`vector_ta.nadaraya_watson_envelope`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "nadaraya_watson_envelope", {"bandwidth": bandwidth, "multiplier": multiplier, "lookback": lookback, "kernel": kernel})

    def vta_nama(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.nama`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "nama", {"period": period, "kernel": kernel})

    def vta_natr(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.natr`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "natr", {"period": period, "kernel": kernel})

    def vta_nma(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.nma`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "nma", {"period": period, "kernel": kernel})

    def vta_nonlinear_regression_zero_lag_moving_average(self, zlma_period: int = 15, regression_period: int = 15, kernel: str | None = None, **kwargs):
        """`vector_ta.nonlinear_regression_zero_lag_moving_average`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "nonlinear_regression_zero_lag_moving_average", {"zlma_period": zlma_period, "regression_period": regression_period, "kernel": kernel})

    def vta_normalized_volume_true_range(self, true_range_style: str | None = None, outlier_range: str | None = None, atr_length: int | None = None, volume_length: int | None = None, **kwargs):
        """`vector_ta.normalized_volume_true_range`（第三方库；5 条线）"""
        return _ext_apply(self, "vector_ta", "normalized_volume_true_range", {"true_range_style": true_range_style, "outlier_range": outlier_range, "atr_length": atr_length, "volume_length": volume_length})

    def vta_nvi(self, kernel: str | None = None, **kwargs):
        """`vector_ta.nvi`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "nvi", {"kernel": kernel})

    def vta_obv(self, kernel: str | None = None, **kwargs):
        """`vector_ta.obv`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "obv", {"kernel": kernel})

    def vta_on_balance_volume_oscillator(self, obv_length: int = 20, ema_length: int = 9, kernel: str | None = None, **kwargs):
        """`vector_ta.on_balance_volume_oscillator`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "on_balance_volume_oscillator", {"obv_length": obv_length, "ema_length": ema_length, "kernel": kernel})

    def vta_ott(self, period: int = 14, percent: float = 0.1, ma_type: str = 'VAR', kernel: str | None = None, **kwargs):
        """`vector_ta.ott`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "ott", {"period": period, "percent": percent, "ma_type": ma_type, "kernel": kernel})

    def vta_parkinson_volatility(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.parkinson_volatility`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "parkinson_volatility", {"period": period, "kernel": kernel})

    def vta_percentile_nearest_rank(self, length: int = 14, percentage: float = 50.0, kernel: str | None = None, **kwargs):
        """`vector_ta.percentile_nearest_rank`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "percentile_nearest_rank", {"length": length, "percentage": percentage, "kernel": kernel})

    def vta_pivot(self, mode: int = 3, kernel: str | None = None, **kwargs):
        """`vector_ta.pivot`（第三方库；9 条线）"""
        return _ext_apply(self, "vector_ta", "pivot", {"mode": mode, "kernel": kernel})

    def vta_pma(self, kernel: str | None = None, **kwargs):
        """`vector_ta.pma`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "pma", {"kernel": kernel})

    def vta_possible_rsi(self, period: int = 14, rsi_mode: str = 'regular', norm_period: int = 100, normalization_mode: str = 'gaussian_fisher', normalization_length: int = 15, nonlag_period: int = 15, dynamic_zone_period: int = 20, buy_probability: float = 0.2, sell_probability: float = 0.2, signal_type: str = 'zeroline_crossover', run_highpass: bool = False, highpass_period: int = 15, kernel: str | None = None, **kwargs):
        """`vector_ta.possible_rsi`（第三方库；4 条线）"""
        return _ext_apply(self, "vector_ta", "possible_rsi", {"period": period, "rsi_mode": rsi_mode, "norm_period": norm_period, "normalization_mode": normalization_mode, "normalization_length": normalization_length, "nonlag_period": nonlag_period, "dynamic_zone_period": dynamic_zone_period, "buy_probability": buy_probability, "sell_probability": sell_probability, "signal_type": signal_type, "run_highpass": run_highpass, "highpass_period": highpass_period, "kernel": kernel})

    def vta_ppo(self, fast_period: int | None = None, slow_period: int | None = None, ma_type: str | None = None, kernel: str | None = None, **kwargs):
        """`vector_ta.ppo`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "ppo", {"fast_period": fast_period, "slow_period": slow_period, "ma_type": ma_type, "kernel": kernel})

    def vta_premier_rsi_oscillator(self, rsi_length: int | None = None, stoch_length: int | None = None, smooth_length: int | None = None, kernel: str | None = None, **kwargs):
        """`vector_ta.premier_rsi_oscillator`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "premier_rsi_oscillator", {"rsi_length": rsi_length, "stoch_length": stoch_length, "smooth_length": smooth_length, "kernel": kernel})

    def vta_pretty_good_oscillator(self, length: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.pretty_good_oscillator`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "pretty_good_oscillator", {"length": length, "kernel": kernel})

    def vta_price_density_market_noise(self, length: int = 14, eval_period: int = 200, kernel: str | None = None, **kwargs):
        """`vector_ta.price_density_market_noise`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "price_density_market_noise", {"length": length, "eval_period": eval_period, "kernel": kernel})

    def vta_projection_oscillator(self, length: int = 14, smooth_length: int = 4, kernel: str | None = None, **kwargs):
        """`vector_ta.projection_oscillator`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "projection_oscillator", {"length": length, "smooth_length": smooth_length, "kernel": kernel})

    def vta_psychological_line(self, length: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.psychological_line`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "psychological_line", {"length": length, "kernel": kernel})

    def vta_pvi(self, initial_value: str | None = None, kernel: str | None = None, **kwargs):
        """`vector_ta.pvi`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "pvi", {"initial_value": initial_value, "kernel": kernel})

    def vta_pwma(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.pwma`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "pwma", {"period": period, "kernel": kernel})

    def vta_qqe(self, rsi_period: int = 14, smoothing_factor: int = 5, fast_factor: float = 4.236, kernel: str | None = None, **kwargs):
        """`vector_ta.qqe`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "qqe", {"rsi_period": rsi_period, "smoothing_factor": smoothing_factor, "fast_factor": fast_factor, "kernel": kernel})

    def vta_qstick(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.qstick`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "qstick", {"period": period, "kernel": kernel})

    def vta_range_filter(self, range_size: float = 2.618, range_period: int = 14, smooth_range: bool = True, smooth_period: int = 27, kernel: str | None = None, **kwargs):
        """`vector_ta.range_filter`（第三方库；3 条线）"""
        return _ext_apply(self, "vector_ta", "range_filter", {"range_size": range_size, "range_period": range_period, "smooth_range": smooth_range, "smooth_period": smooth_period, "kernel": kernel})

    def vta_rank_correlation_index(self, length: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.rank_correlation_index`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "rank_correlation_index", {"length": length, "kernel": kernel})

    def vta_reflex(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.reflex`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "reflex", {"period": period, "kernel": kernel})

    def vta_roc(self, period: int = 10, kernel: str | None = None, **kwargs):
        """`vector_ta.roc`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "roc", {"period": period, "kernel": kernel})

    def vta_rocp(self, period: int = 10, kernel: str | None = None, **kwargs):
        """`vector_ta.rocp`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "rocp", {"period": period, "kernel": kernel})

    def vta_rocr(self, period: int = 10, kernel: str | None = None, **kwargs):
        """`vector_ta.rocr`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "rocr", {"period": period, "kernel": kernel})

    def vta_rogers_satchell_volatility(self, lookback: int = 8, signal_length: int = 8, kernel: str | None = None, **kwargs):
        """`vector_ta.rogers_satchell_volatility`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "rogers_satchell_volatility", {"lookback": lookback, "signal_length": signal_length, "kernel": kernel})

    def vta_rolling_skewness_kurtosis(self, length: int = 14, smooth_length: int = 3, kernel: str | None = None, **kwargs):
        """`vector_ta.rolling_skewness_kurtosis`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "rolling_skewness_kurtosis", {"length": length, "smooth_length": smooth_length, "kernel": kernel})

    def vta_rolling_z_score_trend(self, lookback_period: int = 20, kernel: str | None = None, **kwargs):
        """`vector_ta.rolling_z_score_trend`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "rolling_z_score_trend", {"lookback_period": lookback_period, "kernel": kernel})

    def vta_rsi(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.rsi`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "rsi", {"period": period, "kernel": kernel})

    def vta_rsx(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.rsx`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "rsx", {"period": period, "kernel": kernel})

    def vta_sar(self, acceleration: str | None = None, maximum: str | None = None, kernel: str | None = None, **kwargs):
        """`vector_ta.sar`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "sar", {"acceleration": acceleration, "maximum": maximum, "kernel": kernel})

    def vta_sgf(self, period: int = 14, poly_order: int = 2, kernel: str | None = None, **kwargs):
        """`vector_ta.sgf`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "sgf", {"period": period, "poly_order": poly_order, "kernel": kernel})

    def vta_sinwma(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.sinwma`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "sinwma", {"period": period, "kernel": kernel})

    def vta_sma(self, period: int = 20, kernel: str | None = None, **kwargs):
        """`vector_ta.sma`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "sma", {"period": period, "kernel": kernel})

    def vta_smma(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.smma`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "smma", {"period": period, "kernel": kernel})

    def vta_squeeze_momentum(self, length_bb: int = 20, mult_bb: float = 2.0, length_kc: int = 20, mult_kc: float = 1.5, kernel: str | None = None, **kwargs):
        """`vector_ta.squeeze_momentum`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "squeeze_momentum", {"length_bb": length_bb, "mult_bb": mult_bb, "length_kc": length_kc, "mult_kc": mult_kc, "kernel": kernel})

    def vta_sqwma(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.sqwma`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "sqwma", {"period": period, "kernel": kernel})

    def vta_srwma(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.srwma`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "srwma", {"period": period, "kernel": kernel})

    def vta_stc(self, fast_period: int = 12, slow_period: int = 26, k_period: int = 14, d_period: int = 3, fast_ma_type: str = 'ema', slow_ma_type: str = 'ema', kernel: str | None = None, **kwargs):
        """`vector_ta.stc`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "stc", {"fast_period": fast_period, "slow_period": slow_period, "k_period": k_period, "d_period": d_period, "fast_ma_type": fast_ma_type, "slow_ma_type": slow_ma_type, "kernel": kernel})

    def vta_stoch(self, fastk_period: int = 14, slowk_period: int = 3, slowk_ma_type: str = 'sma', slowd_period: int = 3, slowd_ma_type: str = 'sma', kernel: str | None = None, **kwargs):
        """`vector_ta.stoch`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "stoch", {"fastk_period": fastk_period, "slowk_period": slowk_period, "slowk_ma_type": slowk_ma_type, "slowd_period": slowd_period, "slowd_ma_type": slowd_ma_type, "kernel": kernel})

    def vta_stochastic_connors_rsi(self, stoch_length: int = 3, smooth_k: int = 3, smooth_d: int = 3, rsi_length: int = 3, updown_length: int = 2, roc_length: int = 100, kernel: str | None = None, **kwargs):
        """`vector_ta.stochastic_connors_rsi`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "stochastic_connors_rsi", {"stoch_length": stoch_length, "smooth_k": smooth_k, "smooth_d": smooth_d, "rsi_length": rsi_length, "updown_length": updown_length, "roc_length": roc_length, "kernel": kernel})

    def vta_stochastic_money_flow_index(self, stoch_k_length: int = 14, stoch_k_smooth: int = 3, stoch_d_smooth: int = 3, mfi_length: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.stochastic_money_flow_index`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "stochastic_money_flow_index", {"stoch_k_length": stoch_k_length, "stoch_k_smooth": stoch_k_smooth, "stoch_d_smooth": stoch_d_smooth, "mfi_length": mfi_length, "kernel": kernel})

    def vta_stochf(self, fastk_period: int | None = None, fastd_period: int | None = None, fastd_matype: str | None = None, kernel: str | None = None, **kwargs):
        """`vector_ta.stochf`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "stochf", {"fastk_period": fastk_period, "fastd_period": fastd_period, "fastd_matype": fastd_matype, "kernel": kernel})

    def vta_supersmoother(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.supersmoother`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "supersmoother", {"period": period, "kernel": kernel})

    def vta_supersmoother_3_pole(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.supersmoother_3_pole`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "supersmoother_3_pole", {"period": period, "kernel": kernel})

    def vta_supertrend(self, period: int = 14, factor: float = 0.5, kernel: str | None = None, **kwargs):
        """`vector_ta.supertrend`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "supertrend", {"period": period, "factor": factor, "kernel": kernel})

    def vta_swma(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.swma`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "swma", {"period": period, "kernel": kernel})

    def vta_tema(self, period: int = 20, kernel: str | None = None, **kwargs):
        """`vector_ta.tema`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "tema", {"period": period, "kernel": kernel})

    def vta_tilson(self, period: int = 14, volume_factor: str | None = None, kernel: str | None = None, **kwargs):
        """`vector_ta.tilson`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "tilson", {"period": period, "volume_factor": volume_factor, "kernel": kernel})

    def vta_trend_continuation_factor(self, length: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.trend_continuation_factor`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "trend_continuation_factor", {"length": length, "kernel": kernel})

    def vta_trend_direction_force_index(self, length: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.trend_direction_force_index`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "trend_direction_force_index", {"length": length, "kernel": kernel})

    def vta_trend_follower(self, matype: str = 'ema', trend_period: int = 20, ma_period: int = 20, channel_rate_percent: float = 1.0, use_linear_regression: bool = True, linear_regression_period: int = 5, kernel: str | None = None, **kwargs):
        """`vector_ta.trend_follower`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "trend_follower", {"matype": matype, "trend_period": trend_period, "ma_period": ma_period, "channel_rate_percent": channel_rate_percent, "use_linear_regression": use_linear_regression, "linear_regression_period": linear_regression_period, "kernel": kernel})

    def vta_trend_trigger_factor(self, length: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.trend_trigger_factor`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "trend_trigger_factor", {"length": length, "kernel": kernel})

    def vta_trendflex(self, period: int | None = None, kernel: str | None = None, **kwargs):
        """`vector_ta.trendflex`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "trendflex", {"period": period, "kernel": kernel})

    def vta_trima(self, period: int = 20, kernel: str | None = None, **kwargs):
        """`vector_ta.trima`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "trima", {"period": period, "kernel": kernel})

    def vta_trix(self, period: int = 10, kernel: str | None = None, **kwargs):
        """`vector_ta.trix`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "trix", {"period": period, "kernel": kernel})

    def vta_tsf(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.tsf`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "tsf", {"period": period, "kernel": kernel})

    def vta_tsi(self, long_period: int = 26, short_period: int = 12, kernel: str | None = None, **kwargs):
        """`vector_ta.tsi`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "tsi", {"long_period": long_period, "short_period": short_period, "kernel": kernel})

    def vta_ttm_squeeze(self, length: int = 14, bb_mult: float = 2.0, kc_mult_high: float = 1.0, kc_mult_mid: float = 1.5, kc_mult_low: float = 2.0, kernel: str | None = None, **kwargs):
        """`vector_ta.ttm_squeeze`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "ttm_squeeze", {"length": length, "bb_mult": bb_mult, "kc_mult_high": kc_mult_high, "kc_mult_mid": kc_mult_mid, "kc_mult_low": kc_mult_low, "kernel": kernel})

    def vta_ttm_trend(self, period: int = 14, kernel=None, **kwargs):
        """`vector_ta.ttm_trend`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "ttm_trend", {"period": period, "kernel": kernel})

    def vta_twiggs_money_flow(self, length: int = 14, smoothing_length: int = 14, ma_type: str = 'WMA', kernel: str | None = None, **kwargs):
        """`vector_ta.twiggs_money_flow`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "twiggs_money_flow", {"length": length, "smoothing_length": smoothing_length, "ma_type": ma_type, "kernel": kernel})

    def vta_ui(self, period: int = 14, scalar: float = 2.0, kernel: str | None = None, **kwargs):
        """`vector_ta.ui`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "ui", {"period": period, "scalar": scalar, "kernel": kernel})

    def vta_ultosc(self, timeperiod1: str | None = None, timeperiod2: str | None = None, timeperiod3: str | None = None, kernel: str | None = None, **kwargs):
        """`vector_ta.ultosc`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "ultosc", {"timeperiod1": timeperiod1, "timeperiod2": timeperiod2, "timeperiod3": timeperiod3, "kernel": kernel})

    def vta_var(self, period: int = 20, nbdev: float = 1.0, kernel: str | None = None, **kwargs):
        """`vector_ta.var`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "var", {"period": period, "nbdev": nbdev, "kernel": kernel})

    def vta_velocity(self, length: int = 14, smooth_length: int = 5, kernel: str | None = None, **kwargs):
        """`vector_ta.velocity`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "velocity", {"length": length, "smooth_length": smooth_length, "kernel": kernel})

    def vta_velocity_acceleration_convergence_divergence_indicator(self, length: int = 14, smooth_length: int = 5, kernel: str | None = None, **kwargs):
        """`vector_ta.velocity_acceleration_convergence_divergence_indicator`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "velocity_acceleration_convergence_divergence_indicator", {"length": length, "smooth_length": smooth_length, "kernel": kernel})

    def vta_vertical_horizontal_filter(self, length: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.vertical_horizontal_filter`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "vertical_horizontal_filter", {"length": length, "kernel": kernel})

    def vta_vlma(self, min_period: int = 5, max_period: int = 50, matype: str = 'sma', devtype: int = 0, kernel: str | None = None, **kwargs):
        """`vector_ta.vlma`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "vlma", {"min_period": min_period, "max_period": max_period, "matype": matype, "devtype": devtype, "kernel": kernel})

    def vta_volatility_quality_index(self, fast_length: int = 9, slow_length: int = 200, kernel: str | None = None, **kwargs):
        """`vector_ta.volatility_quality_index`（第三方库；3 条线）"""
        return _ext_apply(self, "vector_ta", "volatility_quality_index", {"fast_length": fast_length, "slow_length": slow_length, "kernel": kernel})

    def vta_volatility_ratio_adaptive_rsx(self, period: int = 14, speed: float = 0.5, kernel: str | None = None, **kwargs):
        """`vector_ta.volatility_ratio_adaptive_rsx`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "volatility_ratio_adaptive_rsx", {"period": period, "speed": speed, "kernel": kernel})

    def vta_volume_weighted_rsi(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.volume_weighted_rsi`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "volume_weighted_rsi", {"period": period, "kernel": kernel})

    def vta_volume_weighted_stochastic_rsi(self, rsi_length: int = 14, stoch_length: int = 14, k_length: int = 3, d_length: int = 3, ma_type: str = 'WSMA', kernel: str | None = None, **kwargs):
        """`vector_ta.volume_weighted_stochastic_rsi`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "volume_weighted_stochastic_rsi", {"rsi_length": rsi_length, "stoch_length": stoch_length, "k_length": k_length, "d_length": d_length, "ma_type": ma_type, "kernel": kernel})

    def vta_volume_zone_oscillator(self, length: int = 14, intraday_smoothing: bool = True, noise_filter: int = 4, kernel: str | None = None, **kwargs):
        """`vector_ta.volume_zone_oscillator`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "volume_zone_oscillator", {"length": length, "intraday_smoothing": intraday_smoothing, "noise_filter": noise_filter, "kernel": kernel})

    def vta_vosc(self, short_period: int = 12, long_period: int = 26, kernel: str | None = None, **kwargs):
        """`vector_ta.vosc`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "vosc", {"short_period": short_period, "long_period": long_period, "kernel": kernel})

    def vta_voss(self, period: int = 14, predict: int = 3, bandwidth: float = 0.25, kernel: str | None = None, **kwargs):
        """`vector_ta.voss`（第三方库；2 条线）"""
        return _ext_apply(self, "vector_ta", "voss", {"period": period, "predict": predict, "bandwidth": bandwidth, "kernel": kernel})

    def vta_vpt(self, kernel: str | None = None, **kwargs):
        """`vector_ta.vpt`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "vpt", {"kernel": kernel})

    def vta_wad(self, kernel: str | None = None, **kwargs):
        """`vector_ta.wad`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "wad", {"kernel": kernel})

    def vta_wclprice(self, kernel: str | None = None, **kwargs):
        """`vector_ta.wclprice`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "wclprice", {"kernel": kernel})

    def vta_wilders(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.wilders`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "wilders", {"period": period, "kernel": kernel})

    def vta_willr(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.willr`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "willr", {"period": period, "kernel": kernel})

    def vta_wma(self, period: int = 20, kernel: str | None = None, **kwargs):
        """`vector_ta.wma`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "wma", {"period": period, "kernel": kernel})

    def vta_zig_zag_channels(self, length: int = 14, extend: bool = True, kernel: str | None = None, **kwargs):
        """`vector_ta.zig_zag_channels`（第三方库；3 条线）"""
        return _ext_apply(self, "vector_ta", "zig_zag_channels", {"length": length, "extend": extend, "kernel": kernel})

    def vta_zlema(self, period: int = 14, kernel: str | None = None, **kwargs):
        """`vector_ta.zlema`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "zlema", {"period": period, "kernel": kernel})

    def vta_zscore(self, period: int = 14, ma_type: str = 'sma', nbdev: float = 1.0, devtype: int = 0, kernel: str | None = None, **kwargs):
        """`vector_ta.zscore`（第三方库；1 条线）"""
        return _ext_apply(self, "vector_ta", "zscore", {"period": period, "ma_type": ma_type, "nbdev": nbdev, "devtype": devtype, "kernel": kernel})

    def ferro_AC(self, fastperiod: int = 5, slowperiod: int = 34, smoothperiod: int = 5, **kwargs):
        """`ferro_ta.AC`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "AC", {"fastperiod": fastperiod, "slowperiod": slowperiod, "smoothperiod": smoothperiod})

    def ferro_ACOS(self, **kwargs):
        """`ferro_ta.ACOS`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "ACOS", {})

    def ferro_AD(self, **kwargs):
        """`ferro_ta.AD`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "AD", {})

    def ferro_ADD(self, real1=None, **kwargs):
        """`ferro_ta.ADD`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "ADD", {"real1": real1})

    def ferro_ADOSC(self, fastperiod: int = 3, slowperiod: int = 10, **kwargs):
        """`ferro_ta.ADOSC`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "ADOSC", {"fastperiod": fastperiod, "slowperiod": slowperiod})

    def ferro_ADX(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.ADX`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "ADX", {"timeperiod": timeperiod})

    def ferro_ADXR(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.ADXR`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "ADXR", {"timeperiod": timeperiod})

    def ferro_ALLIGATOR(self, jaw_period: int = 13, jaw_shift: int = 8, teeth_period: int = 8, teeth_shift: int = 5, lips_period: int = 5, lips_shift: int = 3, **kwargs):
        """`ferro_ta.ALLIGATOR`（第三方库；3 条线）"""
        return _ext_apply(self, "ferro_ta", "ALLIGATOR", {"jaw_period": jaw_period, "jaw_shift": jaw_shift, "teeth_period": teeth_period, "teeth_shift": teeth_shift, "lips_period": lips_period, "lips_shift": lips_shift})

    def ferro_ALMA(self, timeperiod: int = 14, offset: int = 0, sigma: float = 6.0, **kwargs):
        """`ferro_ta.ALMA`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "ALMA", {"timeperiod": timeperiod, "offset": offset, "sigma": sigma})

    def ferro_AO(self, fastperiod: int = 5, slowperiod: int = 34, **kwargs):
        """`ferro_ta.AO`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "AO", {"fastperiod": fastperiod, "slowperiod": slowperiod})

    def ferro_APO(self, fastperiod: int = 12, slowperiod: int = 26, matype: int = 0, **kwargs):
        """`ferro_ta.APO`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "APO", {"fastperiod": fastperiod, "slowperiod": slowperiod, "matype": matype})

    def ferro_AROON(self, timeperiod: int = 25, **kwargs):
        """`ferro_ta.AROON`（第三方库；2 条线）"""
        return _ext_apply(self, "ferro_ta", "AROON", {"timeperiod": timeperiod})

    def ferro_AROONOSC(self, timeperiod: int = 25, **kwargs):
        """`ferro_ta.AROONOSC`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "AROONOSC", {"timeperiod": timeperiod})

    def ferro_ASIN(self, **kwargs):
        """`ferro_ta.ASIN`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "ASIN", {})

    def ferro_ATAN(self, **kwargs):
        """`ferro_ta.ATAN`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "ATAN", {})

    def ferro_ATR(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.ATR`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "ATR", {"timeperiod": timeperiod})

    def ferro_AVGPRICE(self, **kwargs):
        """`ferro_ta.AVGPRICE`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "AVGPRICE", {})

    def ferro_BBANDS(self, timeperiod: int = 20, nbdevup: float = 2.0, nbdevdn: float = 2.0, matype: int = 0, **kwargs):
        """`ferro_ta.BBANDS`（第三方库；3 条线）"""
        return _ext_apply(self, "ferro_ta", "BBANDS", {"timeperiod": timeperiod, "nbdevup": nbdevup, "nbdevdn": nbdevdn, "matype": matype})

    def ferro_BBPERCENT(self, timeperiod: int = 14, nbdevup: float = 2.0, nbdevdn: float = 2.0, **kwargs):
        """`ferro_ta.BBPERCENT`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "BBPERCENT", {"timeperiod": timeperiod, "nbdevup": nbdevup, "nbdevdn": nbdevdn})

    def ferro_BBWIDTH(self, timeperiod: int = 14, nbdevup: float = 2.0, nbdevdn: float = 2.0, **kwargs):
        """`ferro_ta.BBWIDTH`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "BBWIDTH", {"timeperiod": timeperiod, "nbdevup": nbdevup, "nbdevdn": nbdevdn})

    def ferro_BETA(self, real1=None, timeperiod: int = 14, **kwargs):
        """`ferro_ta.BETA`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "BETA", {"real1": real1, "timeperiod": timeperiod})

    def ferro_BOP(self, **kwargs):
        """`ferro_ta.BOP`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "BOP", {})

    def ferro_CCI(self, timeperiod: int = 20, **kwargs):
        """`ferro_ta.CCI`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CCI", {"timeperiod": timeperiod})

    def ferro_CDL2CROWS(self, **kwargs):
        """`ferro_ta.CDL2CROWS`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDL2CROWS", {})

    def ferro_CDL3BLACKCROWS(self, **kwargs):
        """`ferro_ta.CDL3BLACKCROWS`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDL3BLACKCROWS", {})

    def ferro_CDL3INSIDE(self, **kwargs):
        """`ferro_ta.CDL3INSIDE`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDL3INSIDE", {})

    def ferro_CDL3LINESTRIKE(self, **kwargs):
        """`ferro_ta.CDL3LINESTRIKE`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDL3LINESTRIKE", {})

    def ferro_CDL3OUTSIDE(self, **kwargs):
        """`ferro_ta.CDL3OUTSIDE`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDL3OUTSIDE", {})

    def ferro_CDL3STARSINSOUTH(self, **kwargs):
        """`ferro_ta.CDL3STARSINSOUTH`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDL3STARSINSOUTH", {})

    def ferro_CDL3WHITESOLDIERS(self, **kwargs):
        """`ferro_ta.CDL3WHITESOLDIERS`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDL3WHITESOLDIERS", {})

    def ferro_CDLABANDONEDBABY(self, **kwargs):
        """`ferro_ta.CDLABANDONEDBABY`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLABANDONEDBABY", {})

    def ferro_CDLADVANCEBLOCK(self, **kwargs):
        """`ferro_ta.CDLADVANCEBLOCK`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLADVANCEBLOCK", {})

    def ferro_CDLBELTHOLD(self, **kwargs):
        """`ferro_ta.CDLBELTHOLD`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLBELTHOLD", {})

    def ferro_CDLBREAKAWAY(self, **kwargs):
        """`ferro_ta.CDLBREAKAWAY`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLBREAKAWAY", {})

    def ferro_CDLCLOSINGMARUBOZU(self, **kwargs):
        """`ferro_ta.CDLCLOSINGMARUBOZU`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLCLOSINGMARUBOZU", {})

    def ferro_CDLCONCEALBABYSWALL(self, **kwargs):
        """`ferro_ta.CDLCONCEALBABYSWALL`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLCONCEALBABYSWALL", {})

    def ferro_CDLCOUNTERATTACK(self, **kwargs):
        """`ferro_ta.CDLCOUNTERATTACK`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLCOUNTERATTACK", {})

    def ferro_CDLDARKCLOUDCOVER(self, **kwargs):
        """`ferro_ta.CDLDARKCLOUDCOVER`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLDARKCLOUDCOVER", {})

    def ferro_CDLDOJI(self, **kwargs):
        """`ferro_ta.CDLDOJI`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLDOJI", {})

    def ferro_CDLDOJISTAR(self, **kwargs):
        """`ferro_ta.CDLDOJISTAR`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLDOJISTAR", {})

    def ferro_CDLDRAGONFLYDOJI(self, **kwargs):
        """`ferro_ta.CDLDRAGONFLYDOJI`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLDRAGONFLYDOJI", {})

    def ferro_CDLENGULFING(self, **kwargs):
        """`ferro_ta.CDLENGULFING`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLENGULFING", {})

    def ferro_CDLEVENINGDOJISTAR(self, **kwargs):
        """`ferro_ta.CDLEVENINGDOJISTAR`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLEVENINGDOJISTAR", {})

    def ferro_CDLEVENINGSTAR(self, **kwargs):
        """`ferro_ta.CDLEVENINGSTAR`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLEVENINGSTAR", {})

    def ferro_CDLGAPSIDESIDEWHITE(self, **kwargs):
        """`ferro_ta.CDLGAPSIDESIDEWHITE`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLGAPSIDESIDEWHITE", {})

    def ferro_CDLGRAVESTONEDOJI(self, **kwargs):
        """`ferro_ta.CDLGRAVESTONEDOJI`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLGRAVESTONEDOJI", {})

    def ferro_CDLHAMMER(self, **kwargs):
        """`ferro_ta.CDLHAMMER`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLHAMMER", {})

    def ferro_CDLHANGINGMAN(self, **kwargs):
        """`ferro_ta.CDLHANGINGMAN`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLHANGINGMAN", {})

    def ferro_CDLHARAMI(self, **kwargs):
        """`ferro_ta.CDLHARAMI`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLHARAMI", {})

    def ferro_CDLHARAMICROSS(self, **kwargs):
        """`ferro_ta.CDLHARAMICROSS`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLHARAMICROSS", {})

    def ferro_CDLHIGHWAVE(self, **kwargs):
        """`ferro_ta.CDLHIGHWAVE`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLHIGHWAVE", {})

    def ferro_CDLHIKKAKE(self, **kwargs):
        """`ferro_ta.CDLHIKKAKE`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLHIKKAKE", {})

    def ferro_CDLHIKKAKEMOD(self, **kwargs):
        """`ferro_ta.CDLHIKKAKEMOD`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLHIKKAKEMOD", {})

    def ferro_CDLHOMINGPIGEON(self, **kwargs):
        """`ferro_ta.CDLHOMINGPIGEON`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLHOMINGPIGEON", {})

    def ferro_CDLIDENTICAL3CROWS(self, **kwargs):
        """`ferro_ta.CDLIDENTICAL3CROWS`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLIDENTICAL3CROWS", {})

    def ferro_CDLINNECK(self, **kwargs):
        """`ferro_ta.CDLINNECK`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLINNECK", {})

    def ferro_CDLINVERTEDHAMMER(self, **kwargs):
        """`ferro_ta.CDLINVERTEDHAMMER`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLINVERTEDHAMMER", {})

    def ferro_CDLKICKING(self, **kwargs):
        """`ferro_ta.CDLKICKING`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLKICKING", {})

    def ferro_CDLKICKINGBYLENGTH(self, **kwargs):
        """`ferro_ta.CDLKICKINGBYLENGTH`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLKICKINGBYLENGTH", {})

    def ferro_CDLLADDERBOTTOM(self, **kwargs):
        """`ferro_ta.CDLLADDERBOTTOM`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLLADDERBOTTOM", {})

    def ferro_CDLLONGLEGGEDDOJI(self, **kwargs):
        """`ferro_ta.CDLLONGLEGGEDDOJI`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLLONGLEGGEDDOJI", {})

    def ferro_CDLLONGLINE(self, **kwargs):
        """`ferro_ta.CDLLONGLINE`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLLONGLINE", {})

    def ferro_CDLMARUBOZU(self, **kwargs):
        """`ferro_ta.CDLMARUBOZU`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLMARUBOZU", {})

    def ferro_CDLMATCHINGLOW(self, **kwargs):
        """`ferro_ta.CDLMATCHINGLOW`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLMATCHINGLOW", {})

    def ferro_CDLMATHOLD(self, **kwargs):
        """`ferro_ta.CDLMATHOLD`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLMATHOLD", {})

    def ferro_CDLMORNINGDOJISTAR(self, **kwargs):
        """`ferro_ta.CDLMORNINGDOJISTAR`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLMORNINGDOJISTAR", {})

    def ferro_CDLMORNINGSTAR(self, **kwargs):
        """`ferro_ta.CDLMORNINGSTAR`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLMORNINGSTAR", {})

    def ferro_CDLONNECK(self, **kwargs):
        """`ferro_ta.CDLONNECK`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLONNECK", {})

    def ferro_CDLPIERCING(self, **kwargs):
        """`ferro_ta.CDLPIERCING`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLPIERCING", {})

    def ferro_CDLRICKSHAWMAN(self, **kwargs):
        """`ferro_ta.CDLRICKSHAWMAN`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLRICKSHAWMAN", {})

    def ferro_CDLRISEFALL3METHODS(self, **kwargs):
        """`ferro_ta.CDLRISEFALL3METHODS`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLRISEFALL3METHODS", {})

    def ferro_CDLSEPARATINGLINES(self, **kwargs):
        """`ferro_ta.CDLSEPARATINGLINES`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLSEPARATINGLINES", {})

    def ferro_CDLSHOOTINGSTAR(self, **kwargs):
        """`ferro_ta.CDLSHOOTINGSTAR`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLSHOOTINGSTAR", {})

    def ferro_CDLSHORTLINE(self, **kwargs):
        """`ferro_ta.CDLSHORTLINE`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLSHORTLINE", {})

    def ferro_CDLSPINNINGTOP(self, **kwargs):
        """`ferro_ta.CDLSPINNINGTOP`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLSPINNINGTOP", {})

    def ferro_CDLSTALLEDPATTERN(self, **kwargs):
        """`ferro_ta.CDLSTALLEDPATTERN`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLSTALLEDPATTERN", {})

    def ferro_CDLSTICKSANDWICH(self, **kwargs):
        """`ferro_ta.CDLSTICKSANDWICH`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLSTICKSANDWICH", {})

    def ferro_CDLTAKURI(self, **kwargs):
        """`ferro_ta.CDLTAKURI`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLTAKURI", {})

    def ferro_CDLTASUKIGAP(self, **kwargs):
        """`ferro_ta.CDLTASUKIGAP`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLTASUKIGAP", {})

    def ferro_CDLTHRUSTING(self, **kwargs):
        """`ferro_ta.CDLTHRUSTING`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLTHRUSTING", {})

    def ferro_CDLTRISTAR(self, **kwargs):
        """`ferro_ta.CDLTRISTAR`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLTRISTAR", {})

    def ferro_CDLUNIQUE3RIVER(self, **kwargs):
        """`ferro_ta.CDLUNIQUE3RIVER`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLUNIQUE3RIVER", {})

    def ferro_CDLUPSIDEGAP2CROWS(self, **kwargs):
        """`ferro_ta.CDLUPSIDEGAP2CROWS`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLUPSIDEGAP2CROWS", {})

    def ferro_CDLXSIDEGAP3METHODS(self, **kwargs):
        """`ferro_ta.CDLXSIDEGAP3METHODS`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CDLXSIDEGAP3METHODS", {})

    def ferro_CEIL(self, **kwargs):
        """`ferro_ta.CEIL`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CEIL", {})

    def ferro_CHAIKIN_VOL(self, timeperiod: int = 14, rocperiod: int = 10, **kwargs):
        """`ferro_ta.CHAIKIN_VOL`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CHAIKIN_VOL", {"timeperiod": timeperiod, "rocperiod": rocperiod})

    def ferro_CHANDELIER_EXIT(self, timeperiod: int = 14, multiplier: float = 3.0, **kwargs):
        """`ferro_ta.CHANDELIER_EXIT`（第三方库；2 条线）"""
        return _ext_apply(self, "ferro_ta", "CHANDELIER_EXIT", {"timeperiod": timeperiod, "multiplier": multiplier})

    def ferro_CHANDE_KROLL_STOP(self, timeperiod: int = 14, multiplier: float = 3.0, stop_period: int = 9, **kwargs):
        """`ferro_ta.CHANDE_KROLL_STOP`（第三方库；2 条线）"""
        return _ext_apply(self, "ferro_ta", "CHANDE_KROLL_STOP", {"timeperiod": timeperiod, "multiplier": multiplier, "stop_period": stop_period})

    def ferro_CHANGE(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.CHANGE`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CHANGE", {"timeperiod": timeperiod})

    def ferro_CHO(self, fastperiod: int = 3, slowperiod: int = 10, **kwargs):
        """`ferro_ta.CHO`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CHO", {"fastperiod": fastperiod, "slowperiod": slowperiod})

    def ferro_CHOPPINESS_INDEX(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.CHOPPINESS_INDEX`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CHOPPINESS_INDEX", {"timeperiod": timeperiod})

    def ferro_CMF(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.CMF`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CMF", {"timeperiod": timeperiod})

    def ferro_CMO(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.CMO`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CMO", {"timeperiod": timeperiod})

    def ferro_COPPOCK(self, wma_period: int = 10, roc1_period: int = 14, roc2_period: int = 11, **kwargs):
        """`ferro_ta.COPPOCK`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "COPPOCK", {"wma_period": wma_period, "roc1_period": roc1_period, "roc2_period": roc2_period})

    def ferro_CORREL(self, real1=None, timeperiod: int = 14, **kwargs):
        """`ferro_ta.CORREL`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CORREL", {"real1": real1, "timeperiod": timeperiod})

    def ferro_COS(self, **kwargs):
        """`ferro_ta.COS`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "COS", {})

    def ferro_COSH(self, **kwargs):
        """`ferro_ta.COSH`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "COSH", {})

    def ferro_CROSS(self, real1=None, **kwargs):
        """`ferro_ta.CROSS`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CROSS", {"real1": real1})

    def ferro_CROSSOVER(self, real1=None, **kwargs):
        """`ferro_ta.CROSSOVER`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CROSSOVER", {"real1": real1})

    def ferro_CROSSUNDER(self, real1=None, **kwargs):
        """`ferro_ta.CROSSUNDER`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CROSSUNDER", {"real1": real1})

    def ferro_CRSI(self, timeperiod: int = 14, streakperiod: int = 2, rankperiod: int = 100, **kwargs):
        """`ferro_ta.CRSI`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "CRSI", {"timeperiod": timeperiod, "streakperiod": streakperiod, "rankperiod": rankperiod})

    def ferro_DEMA(self, timeperiod: int = 20, **kwargs):
        """`ferro_ta.DEMA`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "DEMA", {"timeperiod": timeperiod})

    def ferro_DIV(self, real1=None, **kwargs):
        """`ferro_ta.DIV`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "DIV", {"real1": real1})

    def ferro_DMI(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.DMI`（第三方库；3 条线）"""
        return _ext_apply(self, "ferro_ta", "DMI", {"timeperiod": timeperiod})

    def ferro_DONCHIAN(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.DONCHIAN`（第三方库；3 条线）"""
        return _ext_apply(self, "ferro_ta", "DONCHIAN", {"timeperiod": timeperiod})

    def ferro_DPO(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.DPO`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "DPO", {"timeperiod": timeperiod})

    def ferro_DX(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.DX`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "DX", {"timeperiod": timeperiod})

    def ferro_ELDER_RAY(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.ELDER_RAY`（第三方库；2 条线）"""
        return _ext_apply(self, "ferro_ta", "ELDER_RAY", {"timeperiod": timeperiod})

    def ferro_EMA(self, timeperiod: int = 20, **kwargs):
        """`ferro_ta.EMA`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "EMA", {"timeperiod": timeperiod})

    def ferro_EMV(self, timeperiod: int = 14, divisor: float = 10000.0, **kwargs):
        """`ferro_ta.EMV`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "EMV", {"timeperiod": timeperiod, "divisor": divisor})

    def ferro_EXP(self, **kwargs):
        """`ferro_ta.EXP`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "EXP", {})

    def ferro_EXREM(self, secondary=None, **kwargs):
        """`ferro_ta.EXREM`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "EXREM", {"secondary": secondary})

    def ferro_FALLING(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.FALLING`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "FALLING", {"timeperiod": timeperiod})

    def ferro_FISHER(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.FISHER`（第三方库；2 条线）"""
        return _ext_apply(self, "ferro_ta", "FISHER", {"timeperiod": timeperiod})

    def ferro_FLIP(self, secondary=None, **kwargs):
        """`ferro_ta.FLIP`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "FLIP", {"secondary": secondary})

    def ferro_FLOOR(self, **kwargs):
        """`ferro_ta.FLOOR`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "FLOOR", {})

    def ferro_FORCE_INDEX(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.FORCE_INDEX`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "FORCE_INDEX", {"timeperiod": timeperiod})

    def ferro_FRAMA(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.FRAMA`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "FRAMA", {"timeperiod": timeperiod})

    def ferro_GATOR(self, jaw_period: int = 13, jaw_shift: int = 8, teeth_period: int = 8, teeth_shift: int = 5, lips_period: int = 5, lips_shift: int = 3, **kwargs):
        """`ferro_ta.GATOR`（第三方库；2 条线）"""
        return _ext_apply(self, "ferro_ta", "GATOR", {"jaw_period": jaw_period, "jaw_shift": jaw_shift, "teeth_period": teeth_period, "teeth_shift": teeth_shift, "lips_period": lips_period, "lips_shift": lips_shift})

    def ferro_HIGHEST(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.HIGHEST`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "HIGHEST", {"timeperiod": timeperiod})

    def ferro_HISTORICAL_VOLATILITY(self, timeperiod: int = 14, annual: float = 252.0, **kwargs):
        """`ferro_ta.HISTORICAL_VOLATILITY`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "HISTORICAL_VOLATILITY", {"timeperiod": timeperiod, "annual": annual})

    def ferro_HT_DCPERIOD(self, **kwargs):
        """`ferro_ta.HT_DCPERIOD`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "HT_DCPERIOD", {})

    def ferro_HT_DCPHASE(self, **kwargs):
        """`ferro_ta.HT_DCPHASE`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "HT_DCPHASE", {})

    def ferro_HT_PHASOR(self, **kwargs):
        """`ferro_ta.HT_PHASOR`（第三方库；2 条线）"""
        return _ext_apply(self, "ferro_ta", "HT_PHASOR", {})

    def ferro_HT_SINE(self, **kwargs):
        """`ferro_ta.HT_SINE`（第三方库；2 条线）"""
        return _ext_apply(self, "ferro_ta", "HT_SINE", {})

    def ferro_HT_TRENDLINE(self, **kwargs):
        """`ferro_ta.HT_TRENDLINE`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "HT_TRENDLINE", {})

    def ferro_HT_TRENDMODE(self, **kwargs):
        """`ferro_ta.HT_TRENDMODE`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "HT_TRENDMODE", {})

    def ferro_HULL_MA(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.HULL_MA`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "HULL_MA", {"timeperiod": timeperiod})

    def ferro_ICHIMOKU(self, tenkan_period: int = 9, kijun_period: int = 26, senkou_b_period: int = 52, displacement: int = 26, **kwargs):
        """`ferro_ta.ICHIMOKU`（第三方库；5 条线）"""
        return _ext_apply(self, "ferro_ta", "ICHIMOKU", {"tenkan_period": tenkan_period, "kijun_period": kijun_period, "senkou_b_period": senkou_b_period, "displacement": displacement})

    def ferro_KAMA(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.KAMA`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "KAMA", {"timeperiod": timeperiod})

    def ferro_KELTNER_CHANNELS(self, timeperiod: int = 14, atr_period: int = 10, multiplier: float = 3.0, **kwargs):
        """`ferro_ta.KELTNER_CHANNELS`（第三方库；3 条线）"""
        return _ext_apply(self, "ferro_ta", "KELTNER_CHANNELS", {"timeperiod": timeperiod, "atr_period": atr_period, "multiplier": multiplier})

    def ferro_KST(self, roc1: int = 10, roc2: int = 15, roc3: int = 20, roc4: int = 30, sma1: int = 10, sma2: int = 10, sma3: int = 10, sma4: int = 15, signalperiod: int = 9, **kwargs):
        """`ferro_ta.KST`（第三方库；2 条线）"""
        return _ext_apply(self, "ferro_ta", "KST", {"roc1": roc1, "roc2": roc2, "roc3": roc3, "roc4": roc4, "sma1": sma1, "sma2": sma2, "sma3": sma3, "sma4": sma4, "signalperiod": signalperiod})

    def ferro_KVO(self, fastperiod: int = 34, slowperiod: int = 55, signalperiod: int = 13, **kwargs):
        """`ferro_ta.KVO`（第三方库；2 条线）"""
        return _ext_apply(self, "ferro_ta", "KVO", {"fastperiod": fastperiod, "slowperiod": slowperiod, "signalperiod": signalperiod})

    def ferro_LINEARREG(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.LINEARREG`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "LINEARREG", {"timeperiod": timeperiod})

    def ferro_LINEARREG_ANGLE(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.LINEARREG_ANGLE`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "LINEARREG_ANGLE", {"timeperiod": timeperiod})

    def ferro_LINEARREG_INTERCEPT(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.LINEARREG_INTERCEPT`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "LINEARREG_INTERCEPT", {"timeperiod": timeperiod})

    def ferro_LINEARREG_SLOPE(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.LINEARREG_SLOPE`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "LINEARREG_SLOPE", {"timeperiod": timeperiod})

    def ferro_LN(self, **kwargs):
        """`ferro_ta.LN`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "LN", {})

    def ferro_LOG10(self, **kwargs):
        """`ferro_ta.LOG10`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "LOG10", {})

    def ferro_LOWEST(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.LOWEST`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "LOWEST", {"timeperiod": timeperiod})

    def ferro_MA(self, timeperiod: int = 14, matype: int = 0, **kwargs):
        """`ferro_ta.MA`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "MA", {"timeperiod": timeperiod, "matype": matype})

    def ferro_MACD(self, fastperiod: int = 12, slowperiod: int = 26, signalperiod: int = 9, **kwargs):
        """`ferro_ta.MACD`（第三方库；3 条线）"""
        return _ext_apply(self, "ferro_ta", "MACD", {"fastperiod": fastperiod, "slowperiod": slowperiod, "signalperiod": signalperiod})

    def ferro_MACDEXT(self, fastperiod: int = 12, fastmatype: int = 1, slowperiod: int = 26, slowmatype: int = 1, signalperiod: int = 9, signalmatype: int = 1, **kwargs):
        """`ferro_ta.MACDEXT`（第三方库；3 条线）"""
        return _ext_apply(self, "ferro_ta", "MACDEXT", {"fastperiod": fastperiod, "fastmatype": fastmatype, "slowperiod": slowperiod, "slowmatype": slowmatype, "signalperiod": signalperiod, "signalmatype": signalmatype})

    def ferro_MACDFIX(self, signalperiod: int = 9, **kwargs):
        """`ferro_ta.MACDFIX`（第三方库；3 条线）"""
        return _ext_apply(self, "ferro_ta", "MACDFIX", {"signalperiod": signalperiod})

    def ferro_MAMA(self, fastlimit: float = 0.5, slowlimit: float = 0.05, **kwargs):
        """`ferro_ta.MAMA`（第三方库；2 条线）"""
        return _ext_apply(self, "ferro_ta", "MAMA", {"fastlimit": fastlimit, "slowlimit": slowlimit})

    def ferro_MASS(self, timeperiod: int = 14, sumperiod: int = 25, **kwargs):
        """`ferro_ta.MASS`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "MASS", {"timeperiod": timeperiod, "sumperiod": sumperiod})

    def ferro_MAVP(self, minperiod: int = 2, maxperiod: int = 30, matype: int = 0, **kwargs):
        """`ferro_ta.MAVP`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "MAVP", {"minperiod": minperiod, "maxperiod": maxperiod, "matype": matype})

    def ferro_MAX(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.MAX`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "MAX", {"timeperiod": timeperiod})

    def ferro_MAXINDEX(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.MAXINDEX`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "MAXINDEX", {"timeperiod": timeperiod})

    def ferro_MA_ENVELOPES(self, timeperiod: int = 14, percent: float = 0.1, matype: int = 0, **kwargs):
        """`ferro_ta.MA_ENVELOPES`（第三方库；3 条线）"""
        return _ext_apply(self, "ferro_ta", "MA_ENVELOPES", {"timeperiod": timeperiod, "percent": percent, "matype": matype})

    def ferro_MCGINLEY(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.MCGINLEY`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "MCGINLEY", {"timeperiod": timeperiod})

    def ferro_MEDIAN(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.MEDIAN`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "MEDIAN", {"timeperiod": timeperiod})

    def ferro_MEDIAN_BANDS(self, timeperiod: int = 14, atr_period: int = 14, multiplier: float = 3.0, **kwargs):
        """`ferro_ta.MEDIAN_BANDS`（第三方库；4 条线）"""
        return _ext_apply(self, "ferro_ta", "MEDIAN_BANDS", {"timeperiod": timeperiod, "atr_period": atr_period, "multiplier": multiplier})

    def ferro_MEDPRICE(self, **kwargs):
        """`ferro_ta.MEDPRICE`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "MEDPRICE", {})

    def ferro_MFI(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.MFI`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "MFI", {"timeperiod": timeperiod})

    def ferro_MIDPOINT(self, timeperiod: int = 20, **kwargs):
        """`ferro_ta.MIDPOINT`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "MIDPOINT", {"timeperiod": timeperiod})

    def ferro_MIDPRICE(self, timeperiod: int = 20, **kwargs):
        """`ferro_ta.MIDPRICE`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "MIDPRICE", {"timeperiod": timeperiod})

    def ferro_MIN(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.MIN`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "MIN", {"timeperiod": timeperiod})

    def ferro_MININDEX(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.MININDEX`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "MININDEX", {"timeperiod": timeperiod})

    def ferro_MINUS_DI(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.MINUS_DI`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "MINUS_DI", {"timeperiod": timeperiod})

    def ferro_MINUS_DM(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.MINUS_DM`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "MINUS_DM", {"timeperiod": timeperiod})

    def ferro_MODE(self, timeperiod: int = 14, bins: int = 10, **kwargs):
        """`ferro_ta.MODE`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "MODE", {"timeperiod": timeperiod, "bins": bins})

    def ferro_MOM(self, timeperiod: int = 10, **kwargs):
        """`ferro_ta.MOM`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "MOM", {"timeperiod": timeperiod})

    def ferro_MULT(self, real1=None, **kwargs):
        """`ferro_ta.MULT`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "MULT", {"real1": real1})

    def ferro_NATR(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.NATR`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "NATR", {"timeperiod": timeperiod})

    def ferro_NVI(self, **kwargs):
        """`ferro_ta.NVI`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "NVI", {})

    def ferro_NVI_WITH_EMA(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.NVI_WITH_EMA`（第三方库；2 条线）"""
        return _ext_apply(self, "ferro_ta", "NVI_WITH_EMA", {"timeperiod": timeperiod})

    def ferro_OBV(self, **kwargs):
        """`ferro_ta.OBV`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "OBV", {})

    def ferro_OBV_SMOOTHED(self, timeperiod: int = 14, matype: int = 0, **kwargs):
        """`ferro_ta.OBV_SMOOTHED`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "OBV_SMOOTHED", {"timeperiod": timeperiod, "matype": matype})

    def ferro_PIVOT_POINTS(self, method: str = 'classic', **kwargs):
        """`ferro_ta.PIVOT_POINTS`（第三方库；5 条线）"""
        return _ext_apply(self, "ferro_ta", "PIVOT_POINTS", {"method": method})

    def ferro_PLUS_DI(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.PLUS_DI`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "PLUS_DI", {"timeperiod": timeperiod})

    def ferro_PLUS_DM(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.PLUS_DM`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "PLUS_DM", {"timeperiod": timeperiod})

    def ferro_PO(self, fastperiod: int = 10, slowperiod: int = 21, **kwargs):
        """`ferro_ta.PO`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "PO", {"fastperiod": fastperiod, "slowperiod": slowperiod})

    def ferro_PPO(self, fastperiod: int = 12, slowperiod: int = 26, signalperiod: int = 9, matype: int = 0, **kwargs):
        """`ferro_ta.PPO`（第三方库；3 条线）"""
        return _ext_apply(self, "ferro_ta", "PPO", {"fastperiod": fastperiod, "slowperiod": slowperiod, "signalperiod": signalperiod, "matype": matype})

    def ferro_PVI(self, **kwargs):
        """`ferro_ta.PVI`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "PVI", {})

    def ferro_PVI_WITH_SIGNAL(self, timeperiod: int = 14, matype: int = 0, **kwargs):
        """`ferro_ta.PVI_WITH_SIGNAL`（第三方库；2 条线）"""
        return _ext_apply(self, "ferro_ta", "PVI_WITH_SIGNAL", {"timeperiod": timeperiod, "matype": matype})

    def ferro_PVT(self, **kwargs):
        """`ferro_ta.PVT`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "PVT", {})

    def ferro_RISING(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.RISING`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "RISING", {"timeperiod": timeperiod})

    def ferro_ROC(self, timeperiod: int = 10, **kwargs):
        """`ferro_ta.ROC`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "ROC", {"timeperiod": timeperiod})

    def ferro_ROCP(self, timeperiod: int = 10, **kwargs):
        """`ferro_ta.ROCP`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "ROCP", {"timeperiod": timeperiod})

    def ferro_ROCR(self, timeperiod: int = 10, **kwargs):
        """`ferro_ta.ROCR`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "ROCR", {"timeperiod": timeperiod})

    def ferro_ROCR100(self, timeperiod: int = 10, **kwargs):
        """`ferro_ta.ROCR100`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "ROCR100", {"timeperiod": timeperiod})

    def ferro_RSI(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.RSI`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "RSI", {"timeperiod": timeperiod})

    def ferro_RVI(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.RVI`（第三方库；2 条线）"""
        return _ext_apply(self, "ferro_ta", "RVI", {"timeperiod": timeperiod})

    def ferro_RVOL(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.RVOL`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "RVOL", {"timeperiod": timeperiod})

    def ferro_RWI(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.RWI`（第三方库；2 条线）"""
        return _ext_apply(self, "ferro_ta", "RWI", {"timeperiod": timeperiod})

    def ferro_SAR(self, acceleration: float = 0.02, maximum: float = 0.2, **kwargs):
        """`ferro_ta.SAR`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "SAR", {"acceleration": acceleration, "maximum": maximum})

    def ferro_SAREXT(self, startvalue: float = 0.0, offsetonreverse: float = 0.0, accelerationinitlong: float = 0.02, accelerationlong: float = 0.02, accelerationmaxlong: float = 0.2, accelerationinitshort: float = 0.02, accelerationshort: float = 0.02, accelerationmaxshort: float = 0.2, **kwargs):
        """`ferro_ta.SAREXT`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "SAREXT", {"startvalue": startvalue, "offsetonreverse": offsetonreverse, "accelerationinitlong": accelerationinitlong, "accelerationlong": accelerationlong, "accelerationmaxlong": accelerationmaxlong, "accelerationinitshort": accelerationinitshort, "accelerationshort": accelerationshort, "accelerationmaxshort": accelerationmaxshort})

    def ferro_SIN(self, **kwargs):
        """`ferro_ta.SIN`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "SIN", {})

    def ferro_SINH(self, **kwargs):
        """`ferro_ta.SINH`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "SINH", {})

    def ferro_SMA(self, timeperiod: int = 20, **kwargs):
        """`ferro_ta.SMA`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "SMA", {"timeperiod": timeperiod})

    def ferro_SQRT(self, **kwargs):
        """`ferro_ta.SQRT`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "SQRT", {})

    def ferro_STARC(self, timeperiod: int = 14, atr_period: int = 15, multiplier: float = 3.0, **kwargs):
        """`ferro_ta.STARC`（第三方库；3 条线）"""
        return _ext_apply(self, "ferro_ta", "STARC", {"timeperiod": timeperiod, "atr_period": atr_period, "multiplier": multiplier})

    def ferro_STC(self, fastperiod: int = 23, slowperiod: int = 50, cycleperiod: int = 10, d1: int = 3, d2: int = 3, **kwargs):
        """`ferro_ta.STC`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "STC", {"fastperiod": fastperiod, "slowperiod": slowperiod, "cycleperiod": cycleperiod, "d1": d1, "d2": d2})

    def ferro_STDDEV(self, timeperiod: int = 20, nbdev: float = 1.0, **kwargs):
        """`ferro_ta.STDDEV`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "STDDEV", {"timeperiod": timeperiod, "nbdev": nbdev})

    def ferro_STOCH(self, fastk_period: int = 5, slowk_period: int = 3, slowk_matype: int = 0, slowd_period: int = 3, slowd_matype: int = 0, **kwargs):
        """`ferro_ta.STOCH`（第三方库；2 条线）"""
        return _ext_apply(self, "ferro_ta", "STOCH", {"fastk_period": fastk_period, "slowk_period": slowk_period, "slowk_matype": slowk_matype, "slowd_period": slowd_period, "slowd_matype": slowd_matype})

    def ferro_STOCHF(self, fastk_period: int = 5, fastd_period: int = 3, fastd_matype: int = 0, **kwargs):
        """`ferro_ta.STOCHF`（第三方库；2 条线）"""
        return _ext_apply(self, "ferro_ta", "STOCHF", {"fastk_period": fastk_period, "fastd_period": fastd_period, "fastd_matype": fastd_matype})

    def ferro_STOCHRSI(self, timeperiod: int = 14, fastk_period: int = 5, fastd_period: int = 3, fastd_matype: int = 0, **kwargs):
        """`ferro_ta.STOCHRSI`（第三方库；2 条线）"""
        return _ext_apply(self, "ferro_ta", "STOCHRSI", {"timeperiod": timeperiod, "fastk_period": fastk_period, "fastd_period": fastd_period, "fastd_matype": fastd_matype})

    def ferro_SUB(self, real1=None, **kwargs):
        """`ferro_ta.SUB`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "SUB", {"real1": real1})

    def ferro_SUM(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.SUM`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "SUM", {"timeperiod": timeperiod})

    def ferro_SUPERTREND(self, timeperiod: int = 14, multiplier: float = 3.0, **kwargs):
        """`ferro_ta.SUPERTREND`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "SUPERTREND", {"timeperiod": timeperiod, "multiplier": multiplier})

    def ferro_T3(self, timeperiod: int = 20, vfactor: float = 0.7, **kwargs):
        """`ferro_ta.T3`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "T3", {"timeperiod": timeperiod, "vfactor": vfactor})

    def ferro_TAN(self, **kwargs):
        """`ferro_ta.TAN`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "TAN", {})

    def ferro_TANH(self, **kwargs):
        """`ferro_ta.TANH`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "TANH", {})

    def ferro_TEMA(self, timeperiod: int = 20, **kwargs):
        """`ferro_ta.TEMA`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "TEMA", {"timeperiod": timeperiod})

    def ferro_TRANGE(self, **kwargs):
        """`ferro_ta.TRANGE`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "TRANGE", {})

    def ferro_TRIMA(self, timeperiod: int = 20, **kwargs):
        """`ferro_ta.TRIMA`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "TRIMA", {"timeperiod": timeperiod})

    def ferro_TRIX(self, timeperiod: int = 10, **kwargs):
        """`ferro_ta.TRIX`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "TRIX", {"timeperiod": timeperiod})

    def ferro_TSF(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.TSF`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "TSF", {"timeperiod": timeperiod})

    def ferro_TSI(self, longperiod: int = 25, shortperiod: int = 13, signalperiod: int = 13, **kwargs):
        """`ferro_ta.TSI`（第三方库；2 条线）"""
        return _ext_apply(self, "ferro_ta", "TSI", {"longperiod": longperiod, "shortperiod": shortperiod, "signalperiod": signalperiod})

    def ferro_TYPPRICE(self, **kwargs):
        """`ferro_ta.TYPPRICE`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "TYPPRICE", {})

    def ferro_ULCER_INDEX(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.ULCER_INDEX`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "ULCER_INDEX", {"timeperiod": timeperiod})

    def ferro_ULTOSC(self, timeperiod1: int = 7, timeperiod2: int = 14, timeperiod3: int = 28, **kwargs):
        """`ferro_ta.ULTOSC`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "ULTOSC", {"timeperiod1": timeperiod1, "timeperiod2": timeperiod2, "timeperiod3": timeperiod3})

    def ferro_VAR(self, timeperiod: int = 20, nbdev: float = 1.0, **kwargs):
        """`ferro_ta.VAR`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "VAR", {"timeperiod": timeperiod, "nbdev": nbdev})

    def ferro_VIDYA(self, timeperiod: int = 14, cmo_period: int = 9, **kwargs):
        """`ferro_ta.VIDYA`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "VIDYA", {"timeperiod": timeperiod, "cmo_period": cmo_period})

    def ferro_VOLOSC(self, fastperiod: int = 5, slowperiod: int = 10, **kwargs):
        """`ferro_ta.VOLOSC`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "VOLOSC", {"fastperiod": fastperiod, "slowperiod": slowperiod})

    def ferro_VORTEX(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.VORTEX`（第三方库；2 条线）"""
        return _ext_apply(self, "ferro_ta", "VORTEX", {"timeperiod": timeperiod})

    def ferro_VROC(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.VROC`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "VROC", {"timeperiod": timeperiod})

    def ferro_VWAP(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.VWAP`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "VWAP", {"timeperiod": timeperiod})

    def ferro_VWMA(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.VWMA`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "VWMA", {"timeperiod": timeperiod})

    def ferro_WCLPRICE(self, **kwargs):
        """`ferro_ta.WCLPRICE`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "WCLPRICE", {})

    def ferro_WILLIAMS_FRACTALS(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.WILLIAMS_FRACTALS`（第三方库；2 条线）"""
        return _ext_apply(self, "ferro_ta", "WILLIAMS_FRACTALS", {"timeperiod": timeperiod})

    def ferro_WILLR(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.WILLR`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "WILLR", {"timeperiod": timeperiod})

    def ferro_WMA(self, timeperiod: int = 20, **kwargs):
        """`ferro_ta.WMA`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "WMA", {"timeperiod": timeperiod})

    def ferro_ZLEMA(self, timeperiod: int = 14, **kwargs):
        """`ferro_ta.ZLEMA`（第三方库；1 条线）"""
        return _ext_apply(self, "ferro_ta", "ZLEMA", {"timeperiod": timeperiod})

    def tulip_AD(self, **kwargs):
        """`tulip_rs.AD`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "AD", {})

    def tulip_ADAPTIVEMSW(self, **kwargs):
        """`tulip_rs.ADAPTIVEMSW`（第三方库；2 条线）"""
        return _ext_apply(self, "tulip_rs", "ADAPTIVEMSW", {})

    def tulip_ADOSC(self, short_period: int = 12, long_period: int = 26, **kwargs):
        """`tulip_rs.ADOSC`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "ADOSC", {"short_period": short_period, "long_period": long_period})

    def tulip_ADX(self, period: int = 14, **kwargs):
        """`tulip_rs.ADX`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "ADX", {"period": period})

    def tulip_ADXR(self, period: int = 14, **kwargs):
        """`tulip_rs.ADXR`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "ADXR", {"period": period})

    def tulip_AO(self, **kwargs):
        """`tulip_rs.AO`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "AO", {})

    def tulip_APO(self, short_period: int = 12, long_period: int = 26, **kwargs):
        """`tulip_rs.APO`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "APO", {"short_period": short_period, "long_period": long_period})

    def tulip_AROON(self, period: int = 25, **kwargs):
        """`tulip_rs.AROON`（第三方库；2 条线）"""
        return _ext_apply(self, "tulip_rs", "AROON", {"period": period})

    def tulip_AROONOSC(self, period: int = 25, **kwargs):
        """`tulip_rs.AROONOSC`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "AROONOSC", {"period": period})

    def tulip_ATR(self, period: int = 14, **kwargs):
        """`tulip_rs.ATR`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "ATR", {"period": period})

    def tulip_AVGPRICE(self, **kwargs):
        """`tulip_rs.AVGPRICE`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "AVGPRICE", {})

    def tulip_BBANDS(self, period: int = 20, std_dev: int = 20, **kwargs):
        """`tulip_rs.BBANDS`（第三方库；3 条线）"""
        return _ext_apply(self, "tulip_rs", "BBANDS", {"period": period, "std_dev": std_dev})

    def tulip_BOP(self, **kwargs):
        """`tulip_rs.BOP`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "BOP", {})

    def tulip_CCI(self, period: int = 20, **kwargs):
        """`tulip_rs.CCI`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "CCI", {"period": period})

    def tulip_CHAIKINMF(self, period: int = 14, **kwargs):
        """`tulip_rs.CHAIKINMF`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "CHAIKINMF", {"period": period})

    def tulip_CHANDELIEREXIT(self, period: int = 14, step: int = 14, **kwargs):
        """`tulip_rs.CHANDELIEREXIT`（第三方库；2 条线）"""
        return _ext_apply(self, "tulip_rs", "CHANDELIEREXIT", {"period": period, "step": step})

    def tulip_CMO(self, period: int = 14, **kwargs):
        """`tulip_rs.CMO`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "CMO", {"period": period})

    def tulip_CVI(self, period: int = 14, **kwargs):
        """`tulip_rs.CVI`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "CVI", {"period": period})

    def tulip_DEMA(self, period: int = 20, **kwargs):
        """`tulip_rs.DEMA`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "DEMA", {"period": period})

    def tulip_DI(self, period: int = 14, **kwargs):
        """`tulip_rs.DI`（第三方库；2 条线）"""
        return _ext_apply(self, "tulip_rs", "DI", {"period": period})

    def tulip_DM(self, period: int = 14, **kwargs):
        """`tulip_rs.DM`（第三方库；2 条线）"""
        return _ext_apply(self, "tulip_rs", "DM", {"period": period})

    def tulip_DONCHIANCHANNEL(self, period: int = 14, **kwargs):
        """`tulip_rs.DONCHIANCHANNEL`（第三方库；3 条线）"""
        return _ext_apply(self, "tulip_rs", "DONCHIANCHANNEL", {"period": period})

    def tulip_DPO(self, period: int = 14, **kwargs):
        """`tulip_rs.DPO`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "DPO", {"period": period})

    def tulip_DX(self, period: int = 14, **kwargs):
        """`tulip_rs.DX`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "DX", {"period": period})

    def tulip_EF(self, period: int = 14, **kwargs):
        """`tulip_rs.EF`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "EF", {"period": period})

    def tulip_ELDERRAY(self, period: int = 14, **kwargs):
        """`tulip_rs.ELDERRAY`（第三方库；2 条线）"""
        return _ext_apply(self, "tulip_rs", "ELDERRAY", {"period": period})

    def tulip_EMA(self, period: int = 20, **kwargs):
        """`tulip_rs.EMA`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "EMA", {"period": period})

    def tulip_EMV(self, **kwargs):
        """`tulip_rs.EMV`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "EMV", {})

    def tulip_FISHER(self, period: int = 14, **kwargs):
        """`tulip_rs.FISHER`（第三方库；2 条线）"""
        return _ext_apply(self, "tulip_rs", "FISHER", {"period": period})

    def tulip_FOSC(self, period: int = 14, **kwargs):
        """`tulip_rs.FOSC`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "FOSC", {"period": period})

    def tulip_HIGHPASS(self, period: int = 14, **kwargs):
        """`tulip_rs.HIGHPASS`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "HIGHPASS", {"period": period})

    def tulip_HILBERTTRANSFORM(self, ss_period: int = 14, hp_period: int = 14, **kwargs):
        """`tulip_rs.HILBERTTRANSFORM`（第三方库；2 条线）"""
        return _ext_apply(self, "tulip_rs", "HILBERTTRANSFORM", {"ss_period": ss_period, "hp_period": hp_period})

    def tulip_HMA(self, period: int = 14, **kwargs):
        """`tulip_rs.HMA`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "HMA", {"period": period})

    def tulip_HOMODYNEDISCRIMINATOR(self, **kwargs):
        """`tulip_rs.HOMODYNEDISCRIMINATOR`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "HOMODYNEDISCRIMINATOR", {})

    def tulip_ICHIMOKU(self, short_period: int = 12, long_period: int = 26, **kwargs):
        """`tulip_rs.ICHIMOKU`（第三方库；4 条线）"""
        return _ext_apply(self, "tulip_rs", "ICHIMOKU", {"short_period": short_period, "long_period": long_period})

    def tulip_INSTANTANEOUSTRENDLINE(self, **kwargs):
        """`tulip_rs.INSTANTANEOUSTRENDLINE`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "INSTANTANEOUSTRENDLINE", {})

    def tulip_KAMA(self, period: int = 14, **kwargs):
        """`tulip_rs.KAMA`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "KAMA", {"period": period})

    def tulip_KELTNERCHANNEL(self, period: int = 14, step: int = 14, **kwargs):
        """`tulip_rs.KELTNERCHANNEL`（第三方库；3 条线）"""
        return _ext_apply(self, "tulip_rs", "KELTNERCHANNEL", {"period": period, "step": step})

    def tulip_KVO(self, short_period: int = 12, long_period: int = 26, **kwargs):
        """`tulip_rs.KVO`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "KVO", {"short_period": short_period, "long_period": long_period})

    def tulip_LINREG(self, period: int = 14, **kwargs):
        """`tulip_rs.LINREG`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "LINREG", {"period": period})

    def tulip_MACD(self, short_period: int = 12, long_period: int = 26, signal_period: int = 9, **kwargs):
        """`tulip_rs.MACD`（第三方库；3 条线）"""
        return _ext_apply(self, "tulip_rs", "MACD", {"short_period": short_period, "long_period": long_period, "signal_period": signal_period})

    def tulip_MARKETFI(self, **kwargs):
        """`tulip_rs.MARKETFI`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "MARKETFI", {})

    def tulip_MASS(self, period: int = 14, **kwargs):
        """`tulip_rs.MASS`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "MASS", {"period": period})

    def tulip_MAX(self, period: int = 14, **kwargs):
        """`tulip_rs.MAX`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "MAX", {"period": period})

    def tulip_MD(self, period: int = 14, **kwargs):
        """`tulip_rs.MD`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "MD", {"period": period})

    def tulip_MEDPRICE(self, **kwargs):
        """`tulip_rs.MEDPRICE`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "MEDPRICE", {})

    def tulip_MFI(self, period: int = 14, **kwargs):
        """`tulip_rs.MFI`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "MFI", {"period": period})

    def tulip_MIN(self, period: int = 14, **kwargs):
        """`tulip_rs.MIN`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "MIN", {"period": period})

    def tulip_MOM(self, period: int = 10, **kwargs):
        """`tulip_rs.MOM`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "MOM", {"period": period})

    def tulip_MSW(self, period: int = 14, **kwargs):
        """`tulip_rs.MSW`（第三方库；2 条线）"""
        return _ext_apply(self, "tulip_rs", "MSW", {"period": period})

    def tulip_NATR(self, period: int = 14, **kwargs):
        """`tulip_rs.NATR`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "NATR", {"period": period})

    def tulip_NVI(self, **kwargs):
        """`tulip_rs.NVI`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "NVI", {})

    def tulip_OBV(self, **kwargs):
        """`tulip_rs.OBV`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "OBV", {})

    def tulip_PIVOTPOINT(self, period: int = 14, **kwargs):
        """`tulip_rs.PIVOTPOINT`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "PIVOTPOINT", {"period": period})

    def tulip_PPO(self, short_period: int = 12, long_period: int = 26, **kwargs):
        """`tulip_rs.PPO`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "PPO", {"short_period": short_period, "long_period": long_period})

    def tulip_PSAR(self, acceleration_factor: float = 0.02, max_acceleration_factor: int = 14, **kwargs):
        """`tulip_rs.PSAR`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "PSAR", {"acceleration_factor": acceleration_factor, "max_acceleration_factor": max_acceleration_factor})

    def tulip_PVI(self, **kwargs):
        """`tulip_rs.PVI`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "PVI", {})

    def tulip_QSTICK(self, period: int = 14, **kwargs):
        """`tulip_rs.QSTICK`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "QSTICK", {"period": period})

    def tulip_ROC(self, period: int = 10, **kwargs):
        """`tulip_rs.ROC`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "ROC", {"period": period})

    def tulip_ROCR(self, period: int = 10, **kwargs):
        """`tulip_rs.ROCR`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "ROCR", {"period": period})

    def tulip_ROOFINGFILTER(self, ss_period: int = 14, hp_period: int = 14, **kwargs):
        """`tulip_rs.ROOFINGFILTER`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "ROOFINGFILTER", {"ss_period": ss_period, "hp_period": hp_period})

    def tulip_RSI(self, period: int = 14, **kwargs):
        """`tulip_rs.RSI`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "RSI", {"period": period})

    def tulip_SMA(self, period: int = 20, **kwargs):
        """`tulip_rs.SMA`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "SMA", {"period": period})

    def tulip_SMAENVELOPE(self, period: int = 14, percentage: int = 14, **kwargs):
        """`tulip_rs.SMAENVELOPE`（第三方库；3 条线）"""
        return _ext_apply(self, "tulip_rs", "SMAENVELOPE", {"period": period, "percentage": percentage})

    def tulip_STDDEV(self, period: int = 20, **kwargs):
        """`tulip_rs.STDDEV`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "STDDEV", {"period": period})

    def tulip_STOCH(self, k_period: int = 14, k_slow: int = 3, d_period: int = 3, **kwargs):
        """`tulip_rs.STOCH`（第三方库；2 条线）"""
        return _ext_apply(self, "tulip_rs", "STOCH", {"k_period": k_period, "k_slow": k_slow, "d_period": d_period})

    def tulip_STOCHRSI(self, period: int = 14, **kwargs):
        """`tulip_rs.STOCHRSI`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "STOCHRSI", {"period": period})

    def tulip_SUPERSMOOTHER(self, period: int = 14, **kwargs):
        """`tulip_rs.SUPERSMOOTHER`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "SUPERSMOOTHER", {"period": period})

    def tulip_SUPERTREND(self, period: int = 14, step: int = 14, **kwargs):
        """`tulip_rs.SUPERTREND`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "SUPERTREND", {"period": period, "step": step})

    def tulip_TEMA(self, period: int = 20, **kwargs):
        """`tulip_rs.TEMA`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "TEMA", {"period": period})

    def tulip_TR(self, **kwargs):
        """`tulip_rs.TR`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "TR", {})

    def tulip_TRIMA(self, period: int = 20, **kwargs):
        """`tulip_rs.TRIMA`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "TRIMA", {"period": period})

    def tulip_TRIX(self, period: int = 10, **kwargs):
        """`tulip_rs.TRIX`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "TRIX", {"period": period})

    def tulip_TRVI(self, period: int = 14, **kwargs):
        """`tulip_rs.TRVI`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "TRVI", {"period": period})

    def tulip_TSF(self, period: int = 14, **kwargs):
        """`tulip_rs.TSF`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "TSF", {"period": period})

    def tulip_TYPPRICE(self, **kwargs):
        """`tulip_rs.TYPPRICE`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "TYPPRICE", {})

    def tulip_VHF(self, period: int = 14, **kwargs):
        """`tulip_rs.VHF`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "VHF", {"period": period})

    def tulip_VOLATILITY(self, period: int = 14, **kwargs):
        """`tulip_rs.VOLATILITY`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "VOLATILITY", {"period": period})

    def tulip_VORTEX(self, period: int = 14, **kwargs):
        """`tulip_rs.VORTEX`（第三方库；2 条线）"""
        return _ext_apply(self, "tulip_rs", "VORTEX", {"period": period})

    def tulip_VOSC(self, short_period: int = 12, long_period: int = 26, **kwargs):
        """`tulip_rs.VOSC`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "VOSC", {"short_period": short_period, "long_period": long_period})

    def tulip_VWAP(self, **kwargs):
        """`tulip_rs.VWAP`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "VWAP", {})

    def tulip_VWMA(self, period: int = 14, **kwargs):
        """`tulip_rs.VWMA`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "VWMA", {"period": period})

    def tulip_WAD(self, **kwargs):
        """`tulip_rs.WAD`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "WAD", {})

    def tulip_WCPRICE(self, **kwargs):
        """`tulip_rs.WCPRICE`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "WCPRICE", {})

    def tulip_WILDERS(self, period: int = 14, **kwargs):
        """`tulip_rs.WILDERS`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "WILDERS", {"period": period})

    def tulip_WILLR(self, period: int = 14, **kwargs):
        """`tulip_rs.WILLR`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "WILLR", {"period": period})

    def tulip_WMA(self, period: int = 20, **kwargs):
        """`tulip_rs.WMA`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "WMA", {"period": period})

    def tulip_ZLEMA(self, period: int = 14, **kwargs):
        """`tulip_rs.ZLEMA`（第三方库；1 条线）"""
        return _ext_apply(self, "tulip_rs", "ZLEMA", {"period": period})
# <ext-libs:methods:end>

# <pta-rs:methods:begin>  ← gen_pta_rs.py 生成，勿手改

    def pta_rs_sma(self, length: int = 10, **kwargs):
        """简单移动平均（SMA）（pandas_ta 的 Rust 版）

        SMA = alpha.MA(close, length)

        参数：length: int = 10
        """
        from .ta_ import _LazyModule

        alpha = _LazyModule("alpha")
        rs = _pta_rs_arrays(self)
        index = rs["index"]
        close = rs.get("close")
        _unused_high = rs.get("high")
        _unused_low = rs.get("low")
        _volume = rs.get("volume")
        return pd.Series(alpha.MA(close, length), index=index)

    def pta_rs_ema(self, length: int = 10, **kwargs):
        """指数移动平均（EMA）（pandas_ta 的 Rust 版）

        EMA = SMA 种子 + α·x + (1-α)·EMA₋₁

        参数：length: int = 10
        """
        from .ta_ import _LazyModule

        _alpha = _LazyModule("alpha")
        rs = _pta_rs_arrays(self)
        index = rs["index"]
        close = rs.get("close")
        _unused_high = rs.get("high")
        _unused_low = rs.get("low")
        _volume = rs.get("volume")
        return pd.Series(_pta_rs_ema(close, length), index=index)

    def pta_rs_wma(self, length: int = 10, **kwargs):
        """加权移动平均（WMA）（pandas_ta 的 Rust 版）

        WMA = alpha.LWMA(close, length)

        参数：length: int = 10
        """
        from .ta_ import _LazyModule

        alpha = _LazyModule("alpha")
        rs = _pta_rs_arrays(self)
        index = rs["index"]
        close = rs.get("close")
        _unused_high = rs.get("high")
        _unused_low = rs.get("low")
        _volume = rs.get("volume")
        return pd.Series(alpha.LWMA(close, length), index=index)

    def pta_rs_rma(self, length: int = 10, **kwargs):
        """Wilder 平滑（RMA）（pandas_ta 的 Rust 版）

        RMA = alpha.SMA(close, length, 1)

        参数：length: int = 10
        """
        from .ta_ import _LazyModule

        _alpha = _LazyModule("alpha")
        rs = _pta_rs_arrays(self)
        index = rs["index"]
        close = rs.get("close")
        _unused_high = rs.get("high")
        _unused_low = rs.get("low")
        _volume = rs.get("volume")
        return pd.Series(_pta_rs_rma(close, length), index=index)

    def pta_rs_stdev(self, length: int = 20, **kwargs):
        """滚动标准差（总体口径）（pandas_ta 的 Rust 版）

        STDEV = alpha.STDDEV(close, n)（ddof=1 ✓）

        参数：length: int = 20
        """
        from .ta_ import _LazyModule

        alpha = _LazyModule("alpha")
        rs = _pta_rs_arrays(self)
        index = rs["index"]
        close = rs.get("close")
        _unused_high = rs.get("high")
        _unused_low = rs.get("low")
        _volume = rs.get("volume")
        return pd.Series(alpha.STDDEV(close, length), index=index)

    def pta_rs_bbands(self, length: int = 20, std: float = 2.0, **kwargs):
        """布林带（BBANDS）（pandas_ta 的 Rust 版）

        BBM = MA(close, n)；BBU/BBL = BBM ± k·STDDEV

        参数：length: int = 20, std: float = 2.0
        """
        from .ta_ import _LazyModule

        alpha = _LazyModule("alpha")
        rs = _pta_rs_arrays(self)
        index = rs["index"]
        close = rs.get("close")
        _unused_high = rs.get("high")
        _unused_low = rs.get("low")
        _volume = rs.get("volume")
        mid = alpha.MA(close, length)
        band = alpha.STDDEV(close, length) * float(std)
        return pd.DataFrame({'bbl': mid - band, 'bbm': mid,
                             'bbu': mid + band}, index=index)

    def pta_rs_macd(self, fast: int = 12, slow: int = 26, signal: int = 9, **kwargs):
        """MACD（12/26/9）（pandas_ta 的 Rust 版）

        MACD = EMA(close,f) - EMA(close,s)；MACDs = EMA(MACD, sig)；MACDh = MACD - MACDs

        参数：fast: int = 12, slow: int = 26, signal: int = 9
        """
        from .ta_ import _LazyModule

        _alpha = _LazyModule("alpha")
        rs = _pta_rs_arrays(self)
        index = rs["index"]
        close = rs.get("close")
        _unused_high = rs.get("high")
        _unused_low = rs.get("low")
        _volume = rs.get("volume")
        line = _pta_rs_ema(close, fast) - _pta_rs_ema(close, slow)
        # pandas_ta 的 MA 预热让 macd 前 slow-1 根是 NaN → 信号线从那里起算 ✓
        warm = np.where(np.arange(line.size) >= int(slow) - 1, line, np.nan)
        signal_line = _pta_rs_ema(warm, signal)
        return pd.DataFrame({'macd': line, 'macdh': line - signal_line,
                             'macds': signal_line}, index=index)

    def pta_rs_rsi(self, length: int = 14, **kwargs):
        """相对强弱（RSI）（pandas_ta 的 Rust 版）

        RSI = 100·RMA(gain,n)/(RMA(gain,n)+|RMA(loss,n)|)

        参数：length: int = 14
        """
        from .ta_ import _LazyModule

        _alpha = _LazyModule("alpha")
        rs = _pta_rs_arrays(self)
        index = rs["index"]
        close = rs.get("close")
        _unused_high = rs.get("high")
        _unused_low = rs.get("low")
        _volume = rs.get("volume")
        delta = close - _pta_rs_delay(close, 1)
        gain = _pta_rs_rma(np.maximum(delta, 0.0), length)
        loss = _pta_rs_rma(np.maximum(-delta, 0.0), length)
        total = gain + np.abs(loss)
        rsi = 100.0 * gain / np.where(total == 0, np.nan, total)
        return pd.Series(np.where(np.isfinite(gain), rsi, np.nan),
                         index=index)

    def pta_rs_atr(self, length: int = 14, **kwargs):
        """平均真实波幅（ATR）（pandas_ta 的 Rust 版）

        ATR = RMA(TR, n)

        参数：length: int = 14
        """
        from .ta_ import _LazyModule

        _alpha = _LazyModule("alpha")
        rs = _pta_rs_arrays(self)
        index = rs["index"]
        close = rs.get("close")
        high = rs.get("high")
        low = rs.get("low")
        _volume = rs.get("volume")
        return pd.Series(_pta_rs_atr(high, low, close, length),
                         index=index)

    def pta_rs_donchian(self, lower_length: int = 20, upper_length: int = 20, **kwargs):
        """唐奇安通道（DONCHIAN）（pandas_ta 的 Rust 版）

        DCU = HHV(high,u)；DCL = LLV(low,l)；DCM = (DCU+DCL)/2

        参数：lower_length: int = 20, upper_length: int = 20
        """
        from .ta_ import _LazyModule

        alpha = _LazyModule("alpha")
        rs = _pta_rs_arrays(self)
        index = rs["index"]
        _unused_close = rs.get("close")
        high = rs.get("high")
        low = rs.get("low")
        _volume = rs.get("volume")
        upper = alpha.HHV(high, upper_length)
        lower = alpha.LLV(low, lower_length)
        return pd.DataFrame({'dcl': lower, 'dcm': (upper + lower) / 2,
                             'dcu': upper}, index=index)

    def pta_rs_kc(self, length: int = 20, scalar: float = 2.0, **kwargs):
        """肯特纳通道（KC）（pandas_ta 的 Rust 版）

        KCB = EMA(close,n)；KCB ± k·EMA(TR,n)

        参数：length: int = 20, scalar: float = 2.0
        """
        from .ta_ import _LazyModule

        _alpha = _LazyModule("alpha")
        rs = _pta_rs_arrays(self)
        index = rs["index"]
        close = rs.get("close")
        high = rs.get("high")
        low = rs.get("low")
        _volume = rs.get("volume")
        basis = _pta_rs_ema(close, length)
        tr = _pta_rs_true_range(high, low, close)
        band = _pta_rs_ema(tr, length) * float(scalar)
        return pd.DataFrame({'kcl': basis - band, 'kcb': basis,
                             'kcu': basis + band}, index=index)

    def pta_rs_kdj(self, length: int = 9, signal: int = 3, **kwargs):
        """KDJ（pandas_ta 的 Rust 版）

        K = RMA(RSV, sig)；D = RMA(K, sig)；J = 3K - 2D

        参数：length: int = 9, signal: int = 3
        """
        from .ta_ import _LazyModule

        alpha = _LazyModule("alpha")
        rs = _pta_rs_arrays(self)
        index = rs["index"]
        close = rs.get("close")
        high = rs.get("high")
        low = rs.get("low")
        _volume = rs.get("volume")
        lowest = alpha.LLV(low, length)
        highest = alpha.HHV(high, length)
        span = np.where(highest == lowest, np.nan, highest - lowest)
        rsv = 100 * (close - lowest) / span
        k = _pta_rs_rma(rsv, signal)
        d = _pta_rs_rma(k, signal)
        return pd.DataFrame({'k': k, 'd': d, 'j': 3 * k - 2 * d},
                             index=index)

    def pta_rs_stoch(self, k: int = 14, d: int = 3, smooth_k: int = 3, **kwargs):
        """随机指标（STOCH）（pandas_ta 的 Rust 版）

        %K = 100(C-LLV)/(HHV-LLV)；K = SMA(%K,sm)；D = SMA(K,d)

        参数：k: int = 14, d: int = 3, smooth_k: int = 3
        """
        from .ta_ import _LazyModule

        alpha = _LazyModule("alpha")
        rs = _pta_rs_arrays(self)
        index = rs["index"]
        close = rs.get("close")
        high = rs.get("high")
        low = rs.get("low")
        _volume = rs.get("volume")
        lowest = alpha.LLV(low, int(k))
        highest = alpha.HHV(high, int(k))
        span = np.where(highest == lowest, np.nan, highest - lowest)
        fast = 100 * (close - lowest) / span
        stoch_k = alpha.MA(fast, int(smooth_k))
        stoch_d = alpha.MA(stoch_k, int(d))
        return pd.DataFrame({'stochk': stoch_k, 'stochd': stoch_d,
                             'stochh': stoch_k - stoch_d}, index=index)

    def pta_rs_obv(self, **kwargs):
        """能量潮（OBV）（pandas_ta 的 Rust 版）

        OBV = cumsum(sign(Δclose) * volume)

        参数：无
        """
        from .ta_ import _LazyModule

        _alpha = _LazyModule("alpha")
        rs = _pta_rs_arrays(self)
        index = rs["index"]
        close = rs.get("close")
        _unused_high = rs.get("high")
        _unused_low = rs.get("low")
        volume = rs.get("volume")
        sign = np.sign(close - _pta_rs_delay(close, 1))
        signed = np.where(np.isnan(sign), 0.0, sign) * volume
        values = np.cumsum(signed)
        values[0] = np.nan
        return pd.Series(values, index=index)

    def pta_rs_mfi(self, length: int = 14, **kwargs):
        """资金流量（MFI）（pandas_ta 的 Rust 版）

        MFI = 100·Σpos/(Σpos+Σneg)

        参数：length: int = 14
        """
        from .ta_ import _LazyModule

        alpha = _LazyModule("alpha")
        rs = _pta_rs_arrays(self)
        index = rs["index"]
        close = rs.get("close")
        high = rs.get("high")
        low = rs.get("low")
        volume = rs.get("volume")
        tp = (high + low + close) / 3.0
        rising = tp > _pta_rs_delay(tp, 1)
        direction = np.where(rising, 1.0, -1.0)
        direction[0] = np.nan
        flow = np.where(np.isnan(direction), 0.0, direction) * tp * volume
        gain = alpha.SUM(np.maximum(flow, 0.0), length)
        loss = alpha.SUM(np.maximum(-flow, 0.0), length)
        total = gain + loss
        ratio = np.where(total == 0, np.nan, 100 * gain / total)
        return pd.Series(ratio, index=index)

    def pta_rs_vwap(self, **kwargs):
        """成交量加权均价（VWAP）（pandas_ta 的 Rust 版）

        VWAP = Σ(tp·vol) / Σ(vol)（按日重置）

        参数：无
        """
        from .ta_ import _LazyModule

        _alpha = _LazyModule("alpha")
        rs = _pta_rs_arrays(self)
        index = rs["index"]
        close = rs.get("close")
        high = rs.get("high")
        low = rs.get("low")
        volume = rs.get("volume")
        tp = (high + low + close) / 3.0
        values = _pta_rs_vwap(tp, volume, _pta_rs_day_stamps(self))
        return pd.Series(values, index=index)

    def pta_rs_adx(self, length: int = 14, signal_length: int = 14, **kwargs):
        """趋向指标（ADX / DI）（pandas_ta 的 Rust 版）

        DI± = 100·RMA(DM±,n)/ATR；DX = 100·|DI+-DI-|/(DI++DI-)；ADX = RMA(DX,sig)

        参数：length: int = 14, signal_length: int = 14
        """
        from .ta_ import _LazyModule

        _alpha = _LazyModule("alpha")
        rs = _pta_rs_arrays(self)
        index = rs["index"]
        close = rs.get("close")
        high = rs.get("high")
        low = rs.get("low")
        _volume = rs.get("volume")
        prev_high = _pta_rs_delay(high, 1)
        prev_low = _pta_rs_delay(low, 1)
        up = high - prev_high
        down = prev_low - low
        pos = np.where((up > down) & (up > 0), up, 0.0)
        neg = np.where((down > up) & (down > 0), down, 0.0)
        atr = _pta_rs_atr(high, low, close, length)
        scale = 100.0 / np.where(atr == 0, np.nan, atr)
        dmp = scale * _pta_rs_rma(pos, length)
        dmn = scale * _pta_rs_rma(neg, length)
        total = dmp + dmn
        dx = 100.0 * np.abs(dmp - dmn) / np.where(total == 0, np.nan,
                                                     total)
        adx = _pta_rs_rma(dx, signal_length)
        return pd.DataFrame({'adx': adx, 'dmp': dmp, 'dmn': dmn},
                             index=index)

    def pta_rs_ao(self, fast: int = 5, slow: int = 34, **kwargs):
        """动量震荡（AO）（pandas_ta 的 Rust 版）

        AO = SMA((H+L)/2, fast) - SMA((H+L)/2, slow)

        参数：fast: int = 5, slow: int = 34
        """
        from .ta_ import _LazyModule

        alpha = _LazyModule("alpha")
        rs = _pta_rs_arrays(self)
        index = rs["index"]
        _unused_close = rs.get("close")
        high = rs.get("high")
        low = rs.get("low")
        _volume = rs.get("volume")
        median = (high + low) / 2.0
        return pd.Series(alpha.MA(median, fast) - alpha.MA(median, slow),
                         index=index)

    def pta_rs_roc(self, length: int = 10, **kwargs):
        """变动率（ROC）（pandas_ta 的 Rust 版）

        ROC = (close/REF(close,n) - 1) * 100

        参数：length: int = 10
        """
        from .ta_ import _LazyModule

        _alpha = _LazyModule("alpha")
        rs = _pta_rs_arrays(self)
        index = rs["index"]
        close = rs.get("close")
        _unused_high = rs.get("high")
        _unused_low = rs.get("low")
        _volume = rs.get("volume")
        base = _pta_rs_delay(close, length)
        return pd.Series((close / base - 1) * 100, index=index)

    def pta_rs_ts_rank(self, length: int = 20, **kwargs):
        """窗口排名百分比（TS_RANK）（pandas_ta 的 Rust 版）

        rank_pct = (min_rank + max_rank) / 2 / count

        参数：length: int = 20
        """
        from .ta_ import _LazyModule

        alpha = _LazyModule("alpha")
        rs = _pta_rs_arrays(self)
        index = rs["index"]
        close = rs.get("close")
        high = rs.get("high")
        low = rs.get("low")
        _volume = rs.get("volume")
        count = _pta_rs_count(close.size, length)
        low = alpha.RANK(close, int(length))
        high = count - alpha.RANK(np.ascontiguousarray(-close), int(length)) + 1
        return pd.Series((low + high) / 2.0 / count, index=index)

    def pta_rs_quantile(self, length: int = 20, q: float = 0.5, **kwargs):
        """窗口分位数（QUANTILE）（pandas_ta 的 Rust 版）

        quantile = alpha.QUANTILE(close, n, q)

        参数：length: int = 20, q: float = 0.5
        """
        from .ta_ import _LazyModule

        alpha = _LazyModule("alpha")
        rs = _pta_rs_arrays(self)
        index = rs["index"]
        close = rs.get("close")
        _unused_high = rs.get("high")
        _unused_low = rs.get("low")
        _volume = rs.get("volume")
        window = max(1, int(length))
        values = alpha.QUANTILE(close, window, float(q))
        return pd.Series(values, index=index)

    def pta_rs_skew(self, length: int = 20, **kwargs):
        """窗口偏度（SKEW）（pandas_ta 的 Rust 版）

        skew = n/((n-1)(n-2)) · (M3·n / std³)

        参数：length: int = 20
        """
        from .ta_ import _LazyModule

        _alpha = _LazyModule("alpha")
        rs = _pta_rs_arrays(self)
        index = rs["index"]
        close = rs.get("close")
        _unused_high = rs.get("high")
        _unused_low = rs.get("low")
        _volume = rs.get("volume")
        values = _pta_rs_skew(close, max(3, int(length)))
        return pd.Series(values, index=index)

    def pta_rs_kurtosis(self, length: int = 20, **kwargs):
        """窗口超额峰度（KURTOSIS）（pandas_ta 的 Rust 版）

        kurt = n(n+1)/((n-1)(n-2)(n-3))·(M4·n/std⁴) - 3(n-1)²/((n-2)(n-3))

        参数：length: int = 20
        """
        from .ta_ import _LazyModule

        _alpha = _LazyModule("alpha")
        rs = _pta_rs_arrays(self)
        index = rs["index"]
        close = rs.get("close")
        _unused_high = rs.get("high")
        _unused_low = rs.get("low")
        _volume = rs.get("volume")
        values = _pta_rs_skew(close, max(4, int(length)), fourth=True)
        return pd.Series(values, index=index)

    def pta_rs_linreg(self, length: int = 14, **kwargs):
        """线性回归终点（LINREG）（pandas_ta 的 Rust 版）

        LINREG = INTERCEPT(close,n) + SLOPE(close,n)·(n-1)

        参数：length: int = 14
        """
        from .ta_ import _LazyModule

        alpha = _LazyModule("alpha")
        rs = _pta_rs_arrays(self)
        index = rs["index"]
        close = rs.get("close")
        _unused_high = rs.get("high")
        _unused_low = rs.get("low")
        _volume = rs.get("volume")
        window = max(2, int(length))
        intercept = alpha.INTERCEPT(close, window)
        slope = alpha.SLOPE(close, window)
        return pd.Series(intercept + slope * (window - 1), index=index)

    def pta_rs_ts_argmax(self, length: int = 20, **kwargs):
        """最高点在窗口里的位置（TS_ARGMAX）（pandas_ta 的 Rust 版）

        ts_argmax = (count-1) - HHVBARS(close, n)

        参数：length: int = 20
        """
        from .ta_ import _LazyModule

        alpha = _LazyModule("alpha")
        rs = _pta_rs_arrays(self)
        index = rs["index"]
        close = rs.get("close")
        _unused_high = rs.get("high")
        _unused_low = rs.get("low")
        _volume = rs.get("volume")
        count = _pta_rs_count(close.size, length)
        bars = alpha.HHVBARS(close, int(length))
        return pd.Series((count - 1) - bars, index=index)

    def pta_rs_ts_argmin(self, length: int = 20, **kwargs):
        """最低点在窗口里的位置（TS_ARGMIN）（pandas_ta 的 Rust 版）

        ts_argmin = (count-1) - LLVBARS(close, n)

        参数：length: int = 20
        """
        from .ta_ import _LazyModule

        alpha = _LazyModule("alpha")
        rs = _pta_rs_arrays(self)
        index = rs["index"]
        close = rs.get("close")
        _unused_high = rs.get("high")
        _unused_low = rs.get("low")
        _volume = rs.get("volume")
        count = _pta_rs_count(close.size, length)
        bars = alpha.LLVBARS(close, int(length))
        return pd.Series((count - 1) - bars, index=index)

    def pta_rs_trix(self, length: int = 10, signal: int = 9, **kwargs):
        """三重指数平滑均线变动率（TRIX）（pandas_ta 的 Rust 版）

        TRIX = 100·(EMA₃/REF(EMA₃,1)-1)；TRIXs = SMA(TRIX,sig)

        参数：length: int = 10, signal: int = 9
        """
        from .ta_ import _LazyModule

        alpha = _LazyModule("alpha")
        rs = _pta_rs_arrays(self)
        index = rs["index"]
        close = rs.get("close")
        _unused_high = rs.get("high")
        _unused_low = rs.get("low")
        _volume = rs.get("volume")
        ema1 = _pta_rs_ema(close, length)
        ema2 = _pta_rs_ema(ema1, length)
        ema3 = _pta_rs_ema(ema2, length)
        trix = 100 * (ema3 / _pta_rs_delay(ema3, 1) - 1)
        return pd.DataFrame({'trix': trix,
                             'trixs': alpha.MA(trix, signal)},
                             index=index)
# <pta-rs:methods:end>

# <alpha101-191:methods:begin>  ← gen_alpha_factors.py 生成，勿手改

    def alpha101_alpha001(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #1

        (rank(Ts_ArgMax(SignedPower(((returns < 0) ? stddev(returns, 20) : close), 2.), 5)) -0.5)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 1)

    def alpha101_alpha002(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #2

        (-1 * correlation(rank(delta(log(volume), 2)), rank(((close - open) / open)), 6))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 2)

    def alpha101_alpha003(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #3

        (-1 * correlation(rank(open), rank(volume), 10))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 3)

    def alpha101_alpha004(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #4

        (-1 * Ts_Rank(rank(low), 9))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 4)

    def alpha101_alpha005(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #5

        (rank((open - (sum(vwap, 10) / 10))) * (-1 * abs(rank((close - vwap)))))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 5)

    def alpha101_alpha006(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #6

        (-1 * correlation(open, volume, 10))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 6)

    def alpha101_alpha007(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #7

        ((adv20 < volume) ? ((-1 * ts_rank(abs(delta(close, 7)), 60)) * sign(delta(close, 7))) : (-1* 1))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 7)

    def alpha101_alpha008(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #8

        (-1 * rank(((sum(open, 5) * sum(returns, 5)) - delay((sum(open, 5) * sum(returns, 5)),10))))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 8)

    def alpha101_alpha009(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #9

        ((0 < ts_min(delta(close, 1), 5)) ? delta(close, 1) : ((ts_max(delta(close, 1), 5) < 0) ?delta(close, 1) : (-1 * delta(close, 1))))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 9)

    def alpha101_alpha010(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #10

        rank(((0 < ts_min(delta(close, 1), 4)) ? delta(close, 1) : ((ts_max(delta(close, 1), 4) < 0)? delta(close, 1) : (-1 * delta(close, 1)))))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 10)

    def alpha101_alpha011(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #11

        ((rank(ts_max((vwap - close), 3)) + rank(ts_min((vwap - close), 3))) *rank(delta(volume, 3)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 11)

    def alpha101_alpha012(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #12

        (sign(delta(volume, 1)) * (-1 * delta(close, 1)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 12)

    def alpha101_alpha013(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #13

        (-1 * rank(covariance(rank(close), rank(volume), 5)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 13)

    def alpha101_alpha014(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #14

        ((-1 * rank(delta(returns, 3))) * correlation(open, volume, 10))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 14)

    def alpha101_alpha015(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #15

        (-1 * sum(rank(correlation(rank(high), rank(volume), 3)), 3))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 15)

    def alpha101_alpha016(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #16

        (-1 * rank(covariance(rank(high), rank(volume), 5)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 16)

    def alpha101_alpha017(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #17

        (((-1 * rank(ts_rank(close, 10))) * rank(delta(delta(close, 1), 1))) *rank(ts_rank((volume / adv20), 5)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 17)

    def alpha101_alpha018(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #18

        (-1 * rank(((stddev(abs((close - open)), 5) + (close - open)) + correlation(close, open,10))))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 18)

    def alpha101_alpha019(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #19

        ((-1 * sign(((close - delay(close, 7)) + delta(close, 7)))) * (1 + rank((1 + sum(returns,250)))))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 19)

    def alpha101_alpha020(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #20

        (((-1 * rank((open - delay(high, 1)))) * rank((open - delay(close, 1)))) * rank((open -delay(low, 1))))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 20)

    def alpha101_alpha021(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #21

        ((((sum(close, 8) / 8) + stddev(close, 8)) < (sum(close, 2) / 2)) ? (-1 * 1) : (((sum(close,2) / 2) < ((sum(close, 8) / 8) - stddev(close, 8))) ? 1 : (((1 < (volume / adv20)) || ((volume /adv20) == 1)) ? 1 : (-1 * 1))))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 21)

    def alpha101_alpha022(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #22

        (-1 * (delta(correlation(high, volume, 5), 5) * rank(stddev(close, 20))))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 22)

    def alpha101_alpha023(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #23

        (((sum(high, 20) / 20) < high) ? (-1 * delta(high, 2)) : 0)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 23)

    def alpha101_alpha024(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #24

        ((((delta((sum(close, 100) / 100), 100) / delay(close, 100)) < 0.05) ||((delta((sum(close, 100) / 100), 100) / delay(close, 100)) == 0.05)) ? (-1 * (close - ts_min(close,100))) : (-1 * delta(close, 3)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 24)

    def alpha101_alpha025(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #25

        rank(((((-1 * returns) * adv20) * vwap) * (high - close)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 25)

    def alpha101_alpha026(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #26

        (-1 * ts_max(correlation(ts_rank(volume, 5), ts_rank(high, 5), 5), 3))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 26)

    def alpha101_alpha027(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #27

        ((0.5 < rank((sum(correlation(rank(volume), rank(vwap), 6), 2) / 2.0))) ? (-1 * 1) : 1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 27)

    def alpha101_alpha028(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #28

        scale(((correlation(adv20, low, 5) + ((high + low) / 2)) - close))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 28)

    def alpha101_alpha029(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #29

        (min(product(rank(rank(scale(log(sum(ts_min(rank(rank((-1 * rank(delta((close - 1),5))))), 2), 1))))), 1), 5) + ts_rank(delay((-1 * returns), 6), 5))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 29)

    def alpha101_alpha030(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #30

        (((1.0 - rank(((sign((close - delay(close, 1))) + sign((delay(close, 1) - delay(close, 2)))) +sign((delay(close, 2) - delay(close, 3)))))) * sum(volume, 5)) / sum(volume, 20))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 30)

    def alpha101_alpha031(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #31

        ((rank(rank(rank(decay_linear((-1 * rank(rank(delta(close, 10)))), 10)))) + rank((-1 *delta(close, 3)))) + sign(scale(correlation(adv20, low, 12))))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 31)

    def alpha101_alpha032(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #32

        (scale(((sum(close, 7) / 7) - close)) + (20 * scale(correlation(vwap, delay(close, 5),230))))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 32)

    def alpha101_alpha033(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #33

        rank((-1 * ((1 - (open / close))^1)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 33)

    def alpha101_alpha034(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #34

        rank(((1 - rank((stddev(returns, 2) / stddev(returns, 5)))) + (1 - rank(delta(close, 1)))))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 34)

    def alpha101_alpha035(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #35

        ((Ts_Rank(volume, 32) * (1 - Ts_Rank(((close + high) - low), 16))) * (1 -Ts_Rank(returns, 32)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 35)

    def alpha101_alpha036(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #36

        (((((2.21 * rank(correlation((close - open), delay(volume, 1), 15))) + (0.7 * rank((open- close)))) + (0.73 * rank(Ts_Rank(delay((-1 * returns), 6), 5)))) + rank(abs(correlation(vwap,adv20, 6)))) + (0.6 * rank((((sum(close, 200) / 200) - open) * (close - open)))))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 36)

    def alpha101_alpha037(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #37

        (rank(correlation(delay((open - close), 1), close, 200)) + rank((open - close)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 37)

    def alpha101_alpha038(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #38

        ((-1 * rank(Ts_Rank(close, 10))) * rank((close / open)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 38)

    def alpha101_alpha039(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #39

        ((-1 * rank((delta(close, 7) * (1 - rank(decay_linear((volume / adv20), 9)))))) * (1 +rank(sum(returns, 250))))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 39)

    def alpha101_alpha040(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #40

        ((-1 * rank(stddev(high, 10))) * correlation(high, volume, 10))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 40)

    def alpha101_alpha041(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #41

        (((high * low)^0.5) - vwap)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 41)

    def alpha101_alpha042(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #42

        (rank((vwap - close)) / rank((vwap + close)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 42)

    def alpha101_alpha043(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #43

        (ts_rank((volume / adv20), 20) * ts_rank((-1 * delta(close, 7)), 8))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 43)

    def alpha101_alpha044(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #44

        (-1 * correlation(high, rank(volume), 5))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 44)

    def alpha101_alpha045(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #45

        (-1 * ((rank((sum(delay(close, 5), 20) / 20)) * correlation(close, volume, 2)) *rank(correlation(sum(close, 5), sum(close, 20), 2))))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 45)

    def alpha101_alpha046(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #46

        ((0.25 < (((delay(close, 20) - delay(close, 10)) / 10) - ((delay(close, 10) - close) / 10))) ?(-1 * 1) : (((((delay(close, 20) - delay(close, 10)) / 10) - ((delay(close, 10) - close) / 10)) < 0) ? 1 :((-1 * 1) * (close - delay(close, 1)))))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 46)

    def alpha101_alpha047(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #47

        ((((rank((1 / close)) * volume) / adv20) * ((high * rank((high - close))) / (sum(high, 5) /5))) - rank((vwap - delay(vwap, 5))))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 47)

    def alpha101_alpha048(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #48

        (indneutralize(((correlation(delta(close, 1), delta(delay(close, 1), 1), 250) *delta(close, 1)) / close), IndClass.subindustry) / sum(((delta(close, 1) / delay(close, 1))^2), 250))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 48)

    def alpha101_alpha049(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #49

        (((((delay(close, 20) - delay(close, 10)) / 10) - ((delay(close, 10) - close) / 10)) < (-1 *0.1)) ? 1 : ((-1 * 1) * (close - delay(close, 1))))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 49)

    def alpha101_alpha050(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #50

        (-1 * ts_max(rank(correlation(rank(volume), rank(vwap), 5)), 5))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 50)

    def alpha101_alpha051(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #51

        (((((delay(close, 20) - delay(close, 10)) / 10) - ((delay(close, 10) - close) / 10)) < (-1 *0.05)) ? 1 : ((-1 * 1) * (close - delay(close, 1))))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 51)

    def alpha101_alpha052(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #52

        ((((-1 * ts_min(low, 5)) + delay(ts_min(low, 5), 5)) * rank(((sum(returns, 240) -sum(returns, 20)) / 220))) * ts_rank(volume, 5))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 52)

    def alpha101_alpha053(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #53

        (-1 * delta((((close - low) - (high - close)) / (close - low)), 9))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 53)

    def alpha101_alpha054(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #54

        ((-1 * ((low - close) * (open^5))) / ((low - high) * (close^5)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 54)

    def alpha101_alpha055(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #55

        (-1 * correlation(rank(((close - ts_min(low, 12)) / (ts_max(high, 12) - ts_min(low,12)))), rank(volume), 6))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 55)

    def alpha101_alpha056(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #56

        (0 - (1 * (rank((sum(returns, 10) / sum(sum(returns, 2), 3))) * rank((returns * cap)))))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 56)

    def alpha101_alpha057(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #57

        (0 - (1 * ((close - vwap) / decay_linear(rank(ts_argmax(close, 30)), 2))))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 57)

    def alpha101_alpha058(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #58

        (-1 * Ts_Rank(decay_linear(correlation(IndNeutralize(vwap, IndClass.sector), volume,3.92795), 7.89291), 5.50322))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 58)

    def alpha101_alpha059(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #59

        (-1 * Ts_Rank(decay_linear(correlation(IndNeutralize(((vwap * 0.728317) + (vwap *(1 - 0.728317))), IndClass.industry), volume, 4.25197), 16.2289), 8.19648))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 59)

    def alpha101_alpha060(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #60

        (0 - (1 * ((2 * scale(rank(((((close - low) - (high - close)) / (high - low)) * volume)))) -scale(rank(ts_argmax(close, 10))))))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 60)

    def alpha101_alpha061(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #61

        (rank((vwap - ts_min(vwap, 16.1219))) < rank(correlation(vwap, adv180, 17.9282)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 61)

    def alpha101_alpha062(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #62

        ((rank(correlation(vwap, sum(adv20, 22.4101), 9.91009)) < rank(((rank(open) +rank(open)) < (rank(((high + low) / 2)) + rank(high))))) * -1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 62)

    def alpha101_alpha063(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #63

        ((rank(decay_linear(delta(IndNeutralize(close, IndClass.industry), 2.25164), 8.22237))- rank(decay_linear(correlation(((vwap * 0.318108) + (open * (1 - 0.318108))), sum(adv180,37.2467), 13.557), 12.2883))) * -1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 63)

    def alpha101_alpha064(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #64

        ((rank(correlation(sum(((open * 0.178404) + (low * (1 - 0.178404))), 12.7054),sum(adv120, 12.7054), 16.6208)) < rank(delta(((((high + low) / 2) * 0.178404) + (vwap * (1 -0.178404))), 3.69741))) * -1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 64)

    def alpha101_alpha065(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #65

        ((rank(correlation(((open * 0.00817205) + (vwap * (1 - 0.00817205))), sum(adv60,8.6911), 6.40374)) < rank((open - ts_min(open, 13.635)))) * -1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 65)

    def alpha101_alpha066(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #66

        ((rank(decay_linear(delta(vwap, 3.51013), 7.23052)) + Ts_Rank(decay_linear(((((low* 0.96633) + (low * (1 - 0.96633))) - vwap) / (open - ((high + low) / 2))), 11.4157), 6.72611)) * -1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 66)

    def alpha101_alpha067(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #67

        ((rank((high - ts_min(high, 2.14593)))^rank(correlation(IndNeutralize(vwap,IndClass.sector), IndNeutralize(adv20, IndClass.subindustry), 6.02936))) * -1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 67)

    def alpha101_alpha068(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #68

        ((Ts_Rank(correlation(rank(high), rank(adv15), 8.91644), 13.9333) <rank(delta(((close * 0.518371) + (low * (1 - 0.518371))), 1.06157))) * -1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 68)

    def alpha101_alpha069(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #69

        ((rank(ts_max(delta(IndNeutralize(vwap, IndClass.industry), 2.72412),4.79344))^Ts_Rank(correlation(((close * 0.490655) + (vwap * (1 - 0.490655))), adv20, 4.92416),9.0615)) * -1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 69)

    def alpha101_alpha070(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #70

        ((rank(delta(vwap, 1.29456))^Ts_Rank(correlation(IndNeutralize(close,IndClass.industry), adv50, 17.8256), 17.9171)) * -1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 70)

    def alpha101_alpha071(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #71

        max(Ts_Rank(decay_linear(correlation(Ts_Rank(close, 3.43976), Ts_Rank(adv180,12.0647), 18.0175), 4.20501), 15.6948), Ts_Rank(decay_linear((rank(((low + open) - (vwap +vwap)))^2), 16.4662), 4.4388))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 71)

    def alpha101_alpha072(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #72

        (rank(decay_linear(correlation(((high + low) / 2), adv40, 8.93345), 10.1519)) /rank(decay_linear(correlation(Ts_Rank(vwap, 3.72469), Ts_Rank(volume, 18.5188), 6.86671),2.95011)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 72)

    def alpha101_alpha073(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #73

        (max(rank(decay_linear(delta(vwap, 4.72775), 2.91864)),Ts_Rank(decay_linear(((delta(((open * 0.147155) + (low * (1 - 0.147155))), 2.03608) / ((open *0.147155) + (low * (1 - 0.147155)))) * -1), 3.33829), 16.7411)) * -1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 73)

    def alpha101_alpha074(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #74

        ((rank(correlation(close, sum(adv30, 37.4843), 15.1365)) <rank(correlation(rank(((high * 0.0261661) + (vwap * (1 - 0.0261661)))), rank(volume), 11.4791)))* -1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 74)

    def alpha101_alpha075(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #75

        (rank(correlation(vwap, volume, 4.24304)) < rank(correlation(rank(low), rank(adv50),12.4413)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 75)

    def alpha101_alpha076(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #76

        (max(rank(decay_linear(delta(vwap, 1.24383), 11.8259)),Ts_Rank(decay_linear(Ts_Rank(correlation(IndNeutralize(low, IndClass.sector), adv81,8.14941), 19.569), 17.1543), 19.383)) * -1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 76)

    def alpha101_alpha077(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #77

        min(rank(decay_linear(((((high + low) / 2) + high) - (vwap + high)), 20.0451)),rank(decay_linear(correlation(((high + low) / 2), adv40, 3.1614), 5.64125)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 77)

    def alpha101_alpha078(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #78

        (rank(correlation(sum(((low * 0.352233) + (vwap * (1 - 0.352233))), 19.7428),sum(adv40, 19.7428), 6.83313))^rank(correlation(rank(vwap), rank(volume), 5.77492)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 78)

    def alpha101_alpha079(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #79

        (rank(delta(IndNeutralize(((close * 0.60733) + (open * (1 - 0.60733))),IndClass.sector), 1.23438)) < rank(correlation(Ts_Rank(vwap, 3.60973), Ts_Rank(adv150,9.18637), 14.6644)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 79)

    def alpha101_alpha080(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #80

        ((rank(Sign(delta(IndNeutralize(((open * 0.868128) + (high * (1 - 0.868128))),IndClass.industry), 4.04545)))^Ts_Rank(correlation(high, adv10, 5.11456), 5.53756)) * -1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 80)

    def alpha101_alpha081(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #81

        ((rank(Log(product(rank((rank(correlation(vwap, sum(adv10, 49.6054),8.47743))^4)), 14.9655))) < rank(correlation(rank(vwap), rank(volume), 5.07914))) * -1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 81)

    def alpha101_alpha082(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #82

        (min(rank(decay_linear(delta(open, 1.46063), 14.8717)),Ts_Rank(decay_linear(correlation(IndNeutralize(volume, IndClass.sector), ((open * 0.634196) +(open * (1 - 0.634196))), 17.4842), 6.92131), 13.4283)) * -1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 82)

    def alpha101_alpha083(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #83

        ((rank(delay(((high - low) / (sum(close, 5) / 5)), 2)) * rank(rank(volume))) / (((high -low) / (sum(close, 5) / 5)) / (vwap - close)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 83)

    def alpha101_alpha084(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #84

        SignedPower(Ts_Rank((vwap - ts_max(vwap, 15.3217)), 20.7127), delta(close,4.96796))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 84)

    def alpha101_alpha085(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #85

        (rank(correlation(((high * 0.876703) + (close * (1 - 0.876703))), adv30,9.61331))^rank(correlation(Ts_Rank(((high + low) / 2), 3.70596), Ts_Rank(volume, 10.1595),7.11408)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 85)

    def alpha101_alpha086(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #86

        ((Ts_Rank(correlation(close, sum(adv20, 14.7444), 6.00049), 20.4195) < rank(((open+ close) - (vwap + open)))) * -1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 86)

    def alpha101_alpha087(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #87

        (max(rank(decay_linear(delta(((close * 0.369701) + (vwap * (1 - 0.369701))),1.91233), 2.65461)), Ts_Rank(decay_linear(abs(correlation(IndNeutralize(adv81,IndClass.industry), close, 13.4132)), 4.89768), 14.4535)) * -1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 87)

    def alpha101_alpha088(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #88

        min(rank(decay_linear(((rank(open) + rank(low)) - (rank(high) + rank(close))),8.06882)), Ts_Rank(decay_linear(correlation(Ts_Rank(close, 8.44728), Ts_Rank(adv60,20.6966), 8.01266), 6.65053), 2.61957))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 88)

    def alpha101_alpha089(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #89

        (Ts_Rank(decay_linear(correlation(((low * 0.967285) + (low * (1 - 0.967285))), adv10,6.94279), 5.51607), 3.79744) - Ts_Rank(decay_linear(delta(IndNeutralize(vwap,IndClass.industry), 3.48158), 10.1466), 15.3012))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 89)

    def alpha101_alpha090(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #90

        ((rank((close - ts_max(close, 4.66719)))^Ts_Rank(correlation(IndNeutralize(adv40,IndClass.subindustry), low, 5.38375), 3.21856)) * -1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 90)

    def alpha101_alpha091(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #91

        ((Ts_Rank(decay_linear(decay_linear(correlation(IndNeutralize(close,IndClass.industry), volume, 9.74928), 16.398), 3.83219), 4.8667) -rank(decay_linear(correlation(vwap, adv30, 4.01303), 2.6809))) * -1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 91)

    def alpha101_alpha092(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #92

        min(Ts_Rank(decay_linear(((((high + low) / 2) + close) < (low + open)), 14.7221),18.8683), Ts_Rank(decay_linear(correlation(rank(low), rank(adv30), 7.58555), 6.94024),6.80584))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 92)

    def alpha101_alpha093(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #93

        (Ts_Rank(decay_linear(correlation(IndNeutralize(vwap, IndClass.industry), adv81,17.4193), 19.848), 7.54455) / rank(decay_linear(delta(((close * 0.524434) + (vwap * (1 -0.524434))), 2.77377), 16.2664)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 93)

    def alpha101_alpha094(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #94

        ((rank((vwap - ts_min(vwap, 11.5783)))^Ts_Rank(correlation(Ts_Rank(vwap,19.6462), Ts_Rank(adv60, 4.02992), 18.0926), 2.70756)) * -1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 94)

    def alpha101_alpha095(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #95

        (rank((open - ts_min(open, 12.4105))) < Ts_Rank((rank(correlation(sum(((high + low)/ 2), 19.1351), sum(adv40, 19.1351), 12.8742))^5), 11.7584))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 95)

    def alpha101_alpha096(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #96

        (max(Ts_Rank(decay_linear(correlation(rank(vwap), rank(volume), 3.83878),4.16783), 8.38151), Ts_Rank(decay_linear(Ts_ArgMax(correlation(Ts_Rank(close, 7.45404),Ts_Rank(adv60, 4.13242), 3.65459), 12.6556), 14.0365), 13.4143)) * -1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 96)

    def alpha101_alpha097(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #97

        ((rank(decay_linear(delta(IndNeutralize(((low * 0.721001) + (vwap * (1 - 0.721001))),IndClass.industry), 3.3705), 20.4523)) - Ts_Rank(decay_linear(Ts_Rank(correlation(Ts_Rank(low,7.87871), Ts_Rank(adv60, 17.255), 4.97547), 18.5925), 15.7152), 6.71659)) * -1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 97)

    def alpha101_alpha098(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #98

        (rank(decay_linear(correlation(vwap, sum(adv5, 26.4719), 4.58418), 7.18088)) -rank(decay_linear(Ts_Rank(Ts_ArgMin(correlation(rank(open), rank(adv15), 20.8187), 8.62571),6.95668), 8.07206)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 98)

    def alpha101_alpha099(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #99

        ((rank(correlation(sum(((high + low) / 2), 19.8975), sum(adv60, 19.8975), 8.8136)) <rank(correlation(low, volume, 6.28259))) * -1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 99)

    def alpha101_alpha100(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #100

        (0 - (1 * (((1.5 * scale(indneutralize(indneutralize(rank(((((close - low) - (high -close)) / (high - low)) * volume)), IndClass.subindustry), IndClass.subindustry))) -scale(indneutralize((correlation(close, rank(adv20), 5) - rank(ts_argmin(close, 30))),IndClass.subindustry))) * (volume / adv20))))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 100)

    def alpha101_alpha101(self, **kwargs) -> pd.Series:
        """WQ Alpha101 #101

        ((close - open) / ((high - low) + .001))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "wq101", 101)

    def alpha191_alpha001(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #1

        (-1 * CORR(RANK(DELTA(LOG(VOLUME), 1)), RANK(((CLOSE - OPEN) / OPEN)), 6))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 1)

    def alpha191_alpha002(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #2

        (-1 * DELTA((((CLOSE - LOW) - (HIGH - CLOSE)) / (HIGH - LOW)), 1))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 2)

    def alpha191_alpha003(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #3

        SUM((CLOSE==DELAY(CLOSE,1)?0:CLOSE-(CLOSE>DELAY(CLOSE,1)?MIN(LOW,DELAY(CLOSE,1)):MAX(HIGH,DELAY(CLOSE,1)))),6)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 3)

    def alpha191_alpha004(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #4

        ((((SUM(CLOSE, 8) / 8) + STD(CLOSE, 8)) < (SUM(CLOSE, 2) / 2)) ? (-1 * 1) : (((SUM(CLOSE, 2) / 2) < ((SUM(CLOSE, 8) / 8) - STD(CLOSE, 8))) ? 1 : (((1 < (VOLUME / MEAN(VOLUME,20))) || ((VOLUME / MEAN(VOLUME,20)) == 1)) ? 1 : (-1 * 1))))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 4)

    def alpha191_alpha005(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #5

        (-1 * TSMAX(CORR(TSRANK(VOLUME, 5), TSRANK(HIGH, 5), 5), 3))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 5)

    def alpha191_alpha006(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #6

        (RANK(SIGN(DELTA((((OPEN * 0.85) + (HIGH * 0.15))), 4)))* -1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 6)

    def alpha191_alpha007(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #7

        ((RANK(MAX((VWAP - CLOSE), 3)) + RANK(MIN((VWAP - CLOSE), 3))) * RANK(DELTA(VOLUME, 3)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 7)

    def alpha191_alpha008(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #8

        RANK(DELTA(((((HIGH + LOW) / 2) * 0.2) + (VWAP * 0.8)), 4) * -1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 8)

    def alpha191_alpha009(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #9

        SMA(((HIGH+LOW)/2-(DELAY(HIGH,1)+DELAY(LOW,1))/2)*(HIGH-LOW)/VOLUME,7,2)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 9)

    def alpha191_alpha010(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #10

        RANK(TSMAX(((RET < 0) ? STD(RET, 20) : CLOSE)^2, 5))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 10)

    def alpha191_alpha011(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #11

        SUM(((CLOSE-LOW)-(HIGH-CLOSE))/(HIGH-LOW)*VOLUME,6)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 11)

    def alpha191_alpha012(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #12

        (RANK((OPEN - (SUM(VWAP, 10) / 10)))) * (-1 * (RANK(ABS((CLOSE - VWAP)))))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 12)

    def alpha191_alpha013(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #13

        (((HIGH * LOW)^0.5) - VWAP)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 13)

    def alpha191_alpha014(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #14

        CLOSE-DELAY(CLOSE,5)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 14)

    def alpha191_alpha015(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #15

        OPEN/DELAY(CLOSE,1)-1

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 15)

    def alpha191_alpha016(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #16

        (-1 * TSMAX(RANK(CORR(RANK(VOLUME), RANK(VWAP), 5)), 5))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 16)

    def alpha191_alpha017(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #17

        RANK((VWAP - MAX(VWAP, 15)))^DELTA(CLOSE, 5)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 17)

    def alpha191_alpha018(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #18

        CLOSE/DELAY(CLOSE,5)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 18)

    def alpha191_alpha019(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #19

        (CLOSE<DELAY(CLOSE,5)?(CLOSE-DELAY(CLOSE,5))/DELAY(CLOSE,5):(CLOSE==DELAY(CLOSE,5)?0:(CLOSE-DELAY(CLOSE,5))/CLOSE))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 19)

    def alpha191_alpha020(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #20

        (CLOSE-DELAY(CLOSE,6))/DELAY(CLOSE,6)*100

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 20)

    def alpha191_alpha021(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #21

        REGBETA(MEAN(CLOSE,6),SEQUENCE,6)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 21)

    def alpha191_alpha022(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #22

        SMA(((CLOSE-MEAN(CLOSE,6))/MEAN(CLOSE,6)-DELAY((CLOSE-MEAN(CLOSE,6))/MEAN(CLOSE,6),3)),12,1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 22)

    def alpha191_alpha023(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #23

        SMA((CLOSE>DELAY(CLOSE,1)?STD(CLOSE,20):0),20,1)/(SMA((CLOSE>DELAY(CLOSE,1)?STD(CLOSE,20):0),20,1 )+SMA((CLOSE<=DELAY(CLOSE,1)?STD(CLOSE,20):0),20,1))*100

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 23)

    def alpha191_alpha024(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #24

        SMA(CLOSE-DELAY(CLOSE,5),5,1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 24)

    def alpha191_alpha025(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #25

        ((-1 * RANK((DELTA(CLOSE, 7) * (1 - RANK(DECAYLINEAR((VOLUME / MEAN(VOLUME,20)), 9)))))) * (1 + RANK(SUM(RET, 250))))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 25)

    def alpha191_alpha026(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #26

        ((((SUM(CLOSE, 7) / 7) - CLOSE)) + ((CORR(VWAP, DELAY(CLOSE, 5), 230))))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 26)

    def alpha191_alpha027(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #27

        WMA((CLOSE-DELAY(CLOSE,3))/DELAY(CLOSE,3)*100+(CLOSE-DELAY(CLOSE,6))/DELAY(CLOSE,6)*100,12)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 27)

    def alpha191_alpha028(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #28

        3*SMA((CLOSE-TSMIN(LOW,9))/(TSMAX(HIGH,9)-TSMIN(LOW,9))*100,3,1)-2*SMA(SMA((CLOSE-TSMIN(LOW,9))/(MAX(HIGH,9)-TSMAX(LOW,9))*100,3,1),3,1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 28)

    def alpha191_alpha029(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #29

        (CLOSE-DELAY(CLOSE,6))/DELAY(CLOSE,6)*VOLUME

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 29)

    def alpha191_alpha030(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #30

        WMA((REGRESI(CLOSE/DELAY(CLOSE)-1,MKT,SMB,HML,60))^2,20)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 30)

    def alpha191_alpha031(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #31

        (CLOSE-MEAN(CLOSE,12))/MEAN(CLOSE,12)*100

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 31)

    def alpha191_alpha032(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #32

        (-1 * SUM(RANK(CORR(RANK(HIGH), RANK(VOLUME), 3)), 3))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 32)

    def alpha191_alpha033(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #33

        ((((-1 * TSMIN(LOW, 5)) + DELAY(TSMIN(LOW, 5), 5)) * RANK(((SUM(RET, 240) - SUM(RET, 20)) / 220))) * TSRANK(VOLUME, 5))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 33)

    def alpha191_alpha034(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #34

        MEAN(CLOSE,12)/CLOSE

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 34)

    def alpha191_alpha035(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #35

        (MIN(RANK(DECAYLINEAR(DELTA(OPEN, 1), 15)), RANK(DECAYLINEAR(CORR((VOLUME), ((OPEN * 0.65) + (OPEN *0.35)), 17),7))) * -1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 35)

    def alpha191_alpha036(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #36

        RANK(SUM(CORR(RANK(VOLUME), RANK(VWAP), 6), 2))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 36)

    def alpha191_alpha037(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #37

        (-1 * RANK(((SUM(OPEN, 5) * SUM(RET, 5)) - DELAY((SUM(OPEN, 5) * SUM(RET, 5)), 10))))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 37)

    def alpha191_alpha038(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #38

        (((SUM(HIGH, 20) / 20) < HIGH) ? (-1 * DELTA(HIGH, 2)) : 0)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 38)

    def alpha191_alpha039(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #39

        ((RANK(DECAYLINEAR(DELTA((CLOSE), 2),8)) - RANK(DECAYLINEAR(CORR(((VWAP * 0.3) + (OPEN * 0.7)), SUM(MEAN(VOLUME,180), 37), 14), 12))) * -1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 39)

    def alpha191_alpha040(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #40

        SUM((CLOSE>DELAY(CLOSE,1)?VOLUME:0),26)/SUM((CLOSE<=DELAY(CLOSE,1)?VOLUME:0),26)*100

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 40)

    def alpha191_alpha041(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #41

        (RANK(MAX(DELTA((VWAP), 3), 5))* -1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 41)

    def alpha191_alpha042(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #42

        ((-1 * RANK(STD(HIGH, 10))) * CORR(HIGH, VOLUME, 10))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 42)

    def alpha191_alpha043(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #43

        SUM((CLOSE>DELAY(CLOSE,1)?VOLUME:(CLOSE<DELAY(CLOSE,1)?-VOLUME:0)),6)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 43)

    def alpha191_alpha044(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #44

        (TSRANK(DECAYLINEAR(CORR(((LOW )), MEAN(VOLUME,10), 7), 6),4) + TSRANK(DECAYLINEAR(DELTA((VWAP), 3), 10), 15))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 44)

    def alpha191_alpha045(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #45

        (RANK(DELTA((((CLOSE * 0.6) + (OPEN *0.4))), 1)) * RANK(CORR(VWAP, MEAN(VOLUME,150), 15)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 45)

    def alpha191_alpha046(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #46

        (MEAN(CLOSE,3)+MEAN(CLOSE,6)+MEAN(CLOSE,12)+MEAN(CLOSE,24))/(4*CLOSE)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 46)

    def alpha191_alpha047(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #47

        SMA((TSMAX(HIGH,6)-CLOSE)/(TSMAX(HIGH,6)-TSMIN(LOW,6))*100,9,1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 47)

    def alpha191_alpha048(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #48

        (-1*((RANK(((SIGN((CLOSE - DELAY(CLOSE, 1))) + SIGN((DELAY(CLOSE, 1) - DELAY(CLOSE, 2)))) + SIGN((DELAY(CLOSE, 2) - DELAY(CLOSE, 3)))))) * SUM(VOLUME, 5)) / SUM(VOLUME, 20))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 48)

    def alpha191_alpha049(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #49

        SUM(((HIGH+LOW)>=(DELAY(HIGH,1)+DELAY(LOW,1))?0:MAX(ABS(HIGH-DELAY(HIGH,1)),ABS(LOW-DELAY(LOW,1)))),12)/(SUM(((HIGH+LOW)>=(DELAY(HIGH,1)+DELAY(LOW,1))?0:MAX(ABS(HIGH-DELAY(HIGH,1)),ABS(LOW-DELAY(LOW,1)))),12)+SUM(((HIGH+LOW)<=(DELAY(HIGH,1)+DELAY(LOW,1))?0:MAX(ABS(HIGH-DELAY(HIGH,1)),ABS(LOW-DELAY(LOW,1)))),12))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 49)

    def alpha191_alpha050(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #50

        SUM(((HIGH+LOW)<=(DELAY(HIGH,1)+DELAY(LOW,1))?0:MAX(ABS(HIGH-DELAY(HIGH,1)),ABS(LOW-DELAY(LOW,1)))),12)/(SUM(((HIGH+LOW)<=(DELAY(HIGH,1)+DELAY(LOW,1))?0:MAX(ABS(HIGH-DELAY(HIGH,1)),ABS(LOW-DELAY(LOW,1)))),12)+SUM(((HIGH+LOW)>=(DELAY(HIGH,1)+DELAY(LOW,1))?0:MAX(ABS(HIGH-DELAY(HIGH,1)),ABS(LOW-DELAY(LOW,1)))),12))-SUM(((HIGH+LOW)>=(DELAY(HIGH,1)+DELAY(LOW,1))?0:MAX(ABS(HIGH-DELAY(HIGH,1)),ABS(LOW-DELAY(LOW,1)))),12)/(SUM(((HIGH+LOW)>=(DELAY(HIGH,1)+DELAY(LOW,1))?0:MAX(ABS(HIGH-DELAY(HIGH,1)),ABS(LOW-DELAY(LOW,1)))),12)+SUM(((HIGH+LOW)<=(DELAY(HIGH,1)+DELAY(LOW,1))?0:MAX(ABS(HIGH-DELAY(HIGH,1)),ABS(LOW-DELAY(LOW,1)))),12))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 50)

    def alpha191_alpha051(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #51

        SUM(((HIGH+LOW)<=(DELAY(HIGH,1)+DELAY(LOW,1))?0:MAX(ABS(HIGH-DELAY(HIGH,1)),ABS(LOW-DELAY(LOW,1)))),12)/(SUM(((HIGH+LOW)<=(DELAY(HIGH,1)+DELAY(LOW,1))?0:MAX(ABS(HIGH-DELAY(HIGH,1)),ABS(LOW-DELAY(LOW,1)))),12)+SUM(((HIGH+LOW)>=(DELAY(HIGH,1)+DELAY(LOW,1))?0:MAX(ABS(HIGH-DELAY(HIGH,1)),ABS(LOW-DELAY(LOW,1)))),12))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 51)

    def alpha191_alpha052(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #52

        SUM(MAX(0,HIGH-DELAY((HIGH+LOW+CLOSE)/3,1)),26)/SUM(MAX(0,DELAY((HIGH+LOW+CLOSE)/3,1)-LOW),26)* 100

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 52)

    def alpha191_alpha053(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #53

        COUNT(CLOSE>DELAY(CLOSE,1),12)/12*100

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 53)

    def alpha191_alpha054(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #54

        (-1 * RANK((STD(ABS(CLOSE - OPEN), 10) + (CLOSE - OPEN)) + CORR(CLOSE, OPEN, 10)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 54)

    def alpha191_alpha055(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #55

        SUM(16*(CLOSE-DELAY(CLOSE,1)+(CLOSE-OPEN)/2+DELAY(CLOSE,1)-DELAY(OPEN,1))/((ABS(HIGH-DELAY(CLOSE,1))>ABS(LOW-DELAY(CLOSE,1)) && ABS(HIGH-DELAY(CLOSE,1))>ABS(HIGH-DELAY(LOW,1))?ABS(HIGH-DELAY(CLOSE,1))+ABS(LOW-DELAY(CLOSE,1))/2+ABS(DELAY(CLOSE,1)-DELAY(OPEN,1))/4:(ABS(LOW-DELAY(CLOSE,1))>ABS(HIGH-DELAY(LOW,1)) && ABS(LOW-DELAY(CLOSE,1))>ABS(HIGH-DELAY(CLOSE,1))?ABS(LOW-DELAY(CLOSE,1))+ABS(HIGH-DELAY(CLOSE,1))/2+ABS(DELAY(CLOSE,1)-DELAY(OPEN,1))/4:ABS(HIGH-DELAY(LOW,1))+ABS(DELAY(CLOSE,1)-DELAY(OPEN,1))/4)))*MAX(ABS(HIGH-DELAY(CLOSE,1)),ABS(LOW-DELAY(CLOSE,1))),20)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 55)

    def alpha191_alpha056(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #56

        (RANK((OPEN - TSMIN(OPEN, 12))) < RANK((RANK(CORR(SUM(((HIGH + LOW) / 2), 19), SUM(MEAN(VOLUME,40), 19), 13))^5)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 56)

    def alpha191_alpha057(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #57

        SMA((CLOSE-TSMIN(LOW,9))/(TSMAX(HIGH,9)-TSMIN(LOW,9))*100,3,1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 57)

    def alpha191_alpha058(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #58

        COUNT(CLOSE>DELAY(CLOSE,1),20)/20*100

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 58)

    def alpha191_alpha059(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #59

        SUM((CLOSE==DELAY(CLOSE,1)?0:CLOSE-(CLOSE>DELAY(CLOSE,1)?MIN(LOW,DELAY(CLOSE,1)):MAX(HIGH,DELAY(CLOSE,1)))),20)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 59)

    def alpha191_alpha060(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #60

        SUM(((CLOSE-LOW)-(HIGH-CLOSE))/(HIGH-LOW)*VOLUME,20)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 60)

    def alpha191_alpha061(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #61

        (MAX(RANK(DECAYLINEAR(DELTA(VWAP, 1), 12)), RANK(DECAYLINEAR(RANK(CORR((LOW),MEAN(VOLUME,80), 8)), 17))) * -1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 61)

    def alpha191_alpha062(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #62

        (-1 * CORR(HIGH, RANK(VOLUME), 5))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 62)

    def alpha191_alpha063(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #63

        SMA(MAX(CLOSE-DELAY(CLOSE,1),0),6,1)/SMA(ABS(CLOSE-DELAY(CLOSE,1)),6,1)*100

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 63)

    def alpha191_alpha064(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #64

        (MAX(RANK(DECAYLINEAR(CORR(RANK(VWAP), RANK(VOLUME), 4), 4)), RANK(DECAYLINEAR(MAX(CORR(RANK(CLOSE), RANK(MEAN(VOLUME,60)), 4), 13), 14))) * -1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 64)

    def alpha191_alpha065(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #65

        MEAN(CLOSE,6)/CLOSE

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 65)

    def alpha191_alpha066(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #66

        (CLOSE-MEAN(CLOSE,6))/MEAN(CLOSE,6)*100

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 66)

    def alpha191_alpha067(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #67

        SMA(MAX(CLOSE-DELAY(CLOSE,1),0),24,1)/SMA(ABS(CLOSE-DELAY(CLOSE,1)),24,1)*100

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 67)

    def alpha191_alpha068(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #68

        SMA(((HIGH+LOW)/2-(DELAY(HIGH,1)+DELAY(LOW,1))/2)*(HIGH-LOW)/VOLUME,15,2)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 68)

    def alpha191_alpha069(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #69

        (SUM(DTM,20)>SUM(DBM,20) ? (SUM(DTM,20)-SUM(DBM,20))/SUM(DTM,20) : (SUM(DTM,20)==SUM(DBM,20) ? 0:(SUM(DTM,20)-SUM(DBM,20))/SUM(DBM,20)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 69)

    def alpha191_alpha070(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #70

        STD(AMOUNT,6)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 70)

    def alpha191_alpha071(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #71

        (CLOSE-MEAN(CLOSE,24))/MEAN(CLOSE,24)*100

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 71)

    def alpha191_alpha072(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #72

        SMA((TSMAX(HIGH,6)-CLOSE)/(TSMAX(HIGH,6)-TSMIN(LOW,6))*100,15,1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 72)

    def alpha191_alpha073(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #73

        ((TSRANK(DECAYLINEAR(DECAYLINEAR(CORR((CLOSE), VOLUME, 10), 16), 4), 5) - RANK(DECAYLINEAR(CORR(VWAP, MEAN(VOLUME,30), 4),3))) * -1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 73)

    def alpha191_alpha074(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #74

        (RANK(CORR(SUM(((LOW * 0.35) + (VWAP * 0.65)), 20), SUM(MEAN(VOLUME,40), 20), 7)) + RANK(CORR(RANK(VWAP), RANK(VOLUME), 6)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 74)

    def alpha191_alpha075(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #75

        COUNT(CLOSE>OPEN && BANCHMARKINDEXCLOSE<BANCHMARKINDEXOPEN,50)/COUNT(BANCHMARKINDEXCLOSE<BANCHMARKINDEXOPEN,50)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 75)

    def alpha191_alpha076(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #76

        STD(ABS((CLOSE/DELAY(CLOSE,1)-1))/VOLUME,20)/MEAN(ABS((CLOSE/DELAY(CLOSE,1)-1))/VOLUME,20)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 76)

    def alpha191_alpha077(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #77

        MIN(RANK(DECAYLINEAR(((((HIGH + LOW) / 2) + HIGH) - (VWAP + HIGH)), 20)), RANK(DECAYLINEAR(CORR(((HIGH + LOW) / 2), MEAN(VOLUME,40), 3), 6)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 77)

    def alpha191_alpha078(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #78

        ((HIGH+LOW+CLOSE)/3-MA((HIGH+LOW+CLOSE)/3,12))/(0.015*MEAN(ABS(CLOSE-MEAN((HIGH+LOW+CLOSE)/3,12)),12))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 78)

    def alpha191_alpha079(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #79

        SMA(MAX(CLOSE-DELAY(CLOSE,1),0),12,1)/SMA(ABS(CLOSE-DELAY(CLOSE,1)),12,1)*100

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 79)

    def alpha191_alpha080(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #80

        (VOLUME-DELAY(VOLUME,5))/DELAY(VOLUME,5)*100

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 80)

    def alpha191_alpha081(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #81

        SMA(VOLUME,21,2)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 81)

    def alpha191_alpha082(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #82

        SMA((TSMAX(HIGH,6)-CLOSE)/(TSMAX(HIGH,6)-TSMIN(LOW,6))*100,20,1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 82)

    def alpha191_alpha083(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #83

        (-1 * RANK(COV(RANK(HIGH), RANK(VOLUME), 5)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 83)

    def alpha191_alpha084(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #84

        SUM((CLOSE>DELAY(CLOSE,1)?VOLUME:(CLOSE<DELAY(CLOSE,1)?-VOLUME:0)),20)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 84)

    def alpha191_alpha085(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #85

        (TSRANK((VOLUME / MEAN(VOLUME,20)), 20) * TSRANK((-1 * DELTA(CLOSE, 7)), 8))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 85)

    def alpha191_alpha086(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #86

        ((0.25 < (((DELAY(CLOSE, 20) - DELAY(CLOSE, 10)) / 10) - ((DELAY(CLOSE, 10) - CLOSE) / 10))) ? (-1 * 1) : (((((DELAY(CLOSE, 20) - DELAY(CLOSE, 10)) / 10) - ((DELAY(CLOSE, 10) - CLOSE) / 10)) < 0) ? 1 : ((-1 * 1) * (CLOSE - DELAY(CLOSE, 1)))))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 86)

    def alpha191_alpha087(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #87

        ((RANK(DECAYLINEAR(DELTA(VWAP, 4), 7)) + TSRANK(DECAYLINEAR(((((LOW * 0.9) + (LOW * 0.1)) - VWAP) / (OPEN - ((HIGH + LOW) / 2))), 11), 7)) * -1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 87)

    def alpha191_alpha088(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #88

        (CLOSE-DELAY(CLOSE,20))/DELAY(CLOSE,20)*100

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 88)

    def alpha191_alpha089(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #89

        2*(SMA(CLOSE,13,2)-SMA(CLOSE,27,2)-SMA(SMA(CLOSE,13,2)-SMA(CLOSE,27,2),10,2))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 89)

    def alpha191_alpha090(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #90

        (RANK(CORR(RANK(VWAP), RANK(VOLUME), 5)) * -1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 90)

    def alpha191_alpha091(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #91

        ((RANK((CLOSE - MAX(CLOSE, 5)))*RANK(CORR((MEAN(VOLUME,40)), LOW, 5))) * -1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 91)

    def alpha191_alpha092(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #92

        (MAX(RANK(DECAYLINEAR(DELTA(((CLOSE * 0.35) + (VWAP *0.65)), 2), 3)), TSRANK(DECAYLINEAR(ABS(CORR((MEAN(VOLUME,180)), CLOSE, 13)), 5), 15)) * -1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 92)

    def alpha191_alpha093(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #93

        SUM((OPEN>=DELAY(OPEN,1)?0:MAX((OPEN-LOW),(OPEN-DELAY(OPEN,1)))),20)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 93)

    def alpha191_alpha094(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #94

        SUM((CLOSE>DELAY(CLOSE,1)?VOLUME:(CLOSE<DELAY(CLOSE,1)?-VOLUME:0)),30)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 94)

    def alpha191_alpha095(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #95

        STD(AMOUNT,20)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 95)

    def alpha191_alpha096(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #96

        SMA(SMA((CLOSE-TSMIN(LOW,9))/(TSMAX(HIGH,9)-TSMIN(LOW,9))*100,3,1),3,1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 96)

    def alpha191_alpha097(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #97

        STD(VOLUME,10)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 97)

    def alpha191_alpha098(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #98

        ((((DELTA((SUM(CLOSE, 100) / 100), 100) / DELAY(CLOSE, 100)) < 0.05) || ((DELTA((SUM(CLOSE, 100) / 100), 100) / DELAY(CLOSE, 100)) == 0.05)) ? (-1 * (CLOSE - TSMIN(CLOSE, 100))) : (-1 * DELTA(CLOSE, 3)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 98)

    def alpha191_alpha099(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #99

        (-1 * RANK(COV(RANK(CLOSE), RANK(VOLUME), 5)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 99)

    def alpha191_alpha100(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #100

        STD(VOLUME,20)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 100)

    def alpha191_alpha101(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #101

        ((RANK(CORR(CLOSE, SUM(MEAN(VOLUME,30), 37), 15)) < RANK(CORR(RANK(((HIGH * 0.1) + (VWAP * 0.9))), RANK(VOLUME), 11))) * -1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 101)

    def alpha191_alpha102(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #102

        SMA(MAX(VOLUME-DELAY(VOLUME,1),0),6,1)/SMA(ABS(VOLUME-DELAY(VOLUME,1)),6,1)*100

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 102)

    def alpha191_alpha103(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #103

        ((20-LOWDAY(LOW,20))/20)*100

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 103)

    def alpha191_alpha104(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #104

        (-1 * (DELTA(CORR(HIGH, VOLUME, 5), 5) * RANK(STD(CLOSE, 20))))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 104)

    def alpha191_alpha105(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #105

        (-1 * CORR(RANK(OPEN), RANK(VOLUME), 10))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 105)

    def alpha191_alpha106(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #106

        CLOSE-DELAY(CLOSE,20)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 106)

    def alpha191_alpha107(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #107

        (((-1 * RANK((OPEN - DELAY(HIGH, 1)))) * RANK((OPEN - DELAY(CLOSE, 1)))) * RANK((OPEN - DELAY(LOW, 1))))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 107)

    def alpha191_alpha108(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #108

        ((RANK((HIGH - MIN(HIGH, 2)))^RANK(CORR((VWAP), (MEAN(VOLUME,120)), 6))) * -1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 108)

    def alpha191_alpha109(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #109

        SMA(HIGH-LOW,10,2)/SMA(SMA(HIGH-LOW,10,2),10,2)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 109)

    def alpha191_alpha110(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #110

        SUM(MAX(0,HIGH-DELAY(CLOSE,1)),20)/SUM(MAX(0,DELAY(CLOSE,1)-LOW),20)*100

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 110)

    def alpha191_alpha111(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #111

        SMA(VOLUME*((CLOSE-LOW)-(HIGH-CLOSE))/(HIGH-LOW),11,2)-SMA(VOLUME*((CLOSE-LOW)-(HIGH-CLOSE))/(HIGH-LOW),4,2)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 111)

    def alpha191_alpha112(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #112

        (SUM((CLOSE-DELAY(CLOSE,1)>0?CLOSE-DELAY(CLOSE,1):0),12)-SUM((CLOSE-DELAY(CLOSE,1)<0?ABS(CLOSE-DELAY(CLOSE,1)):0),12))/(SUM((CLOSE-DELAY(CLOSE,1)>0?CLOSE-DELAY(CLOSE,1):0),12)+SUM((CLOSE-DELAY(CLOSE,1)<0?ABS(CLOSE-DELAY(CLOSE,1)):0),12))*100

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 112)

    def alpha191_alpha113(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #113

        (-1 * ((RANK((SUM(DELAY(CLOSE, 5), 20) / 20)) * CORR(CLOSE, VOLUME, 2)) * RANK(CORR(SUM(CLOSE, 5), SUM(CLOSE, 20), 2))))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 113)

    def alpha191_alpha114(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #114

        ((RANK(DELAY(((HIGH - LOW) / (SUM(CLOSE, 5) / 5)), 2)) * RANK(RANK(VOLUME))) / (((HIGH - LOW) / (SUM(CLOSE, 5) / 5)) / (VWAP - CLOSE)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 114)

    def alpha191_alpha115(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #115

        (RANK(CORR(((HIGH * 0.9) + (CLOSE * 0.1)), MEAN(VOLUME,30), 10))^RANK(CORR(TSRANK(((HIGH + LOW) / 2), 4), TSRANK(VOLUME, 10), 7)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 115)

    def alpha191_alpha116(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #116

        REGBETA(CLOSE,SEQUENCE,20)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 116)

    def alpha191_alpha117(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #117

        ((TSRANK(VOLUME, 32) * (1 - TSRANK(((CLOSE + HIGH) - LOW), 16))) * (1 - TSRANK(RET, 32)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 117)

    def alpha191_alpha118(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #118

        SUM(HIGH-OPEN,20)/SUM(OPEN-LOW,20)*100

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 118)

    def alpha191_alpha119(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #119

        (RANK(DECAYLINEAR(CORR(VWAP, SUM(MEAN(VOLUME,5), 26), 5), 7)) - RANK(DECAYLINEAR(TSRANK(MIN(CORR(RANK(OPEN), RANK(MEAN(VOLUME,15)), 21), 9), 7), 8)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 119)

    def alpha191_alpha120(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #120

        (RANK((VWAP - CLOSE)) / RANK((VWAP + CLOSE)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 120)

    def alpha191_alpha121(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #121

        ((RANK((VWAP - MIN(VWAP, 12)))^TSRANK(CORR(TSRANK(VWAP, 20), TSRANK(MEAN(VOLUME,60), 2), 18), 3)) * -1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 121)

    def alpha191_alpha122(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #122

        (SMA(SMA(SMA(LOG(CLOSE),13,2),13,2),13,2)-DELAY(SMA(SMA(SMA(LOG(CLOSE),13,2),13,2),13,2),1))/DELAY(SMA(SMA(SMA(LOG(CLOSE),13,2),13,2),13,2),1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 122)

    def alpha191_alpha123(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #123

        ((RANK(CORR(SUM(((HIGH + LOW) / 2), 20), SUM(MEAN(VOLUME,60), 20), 9)) < RANK(CORR(LOW, VOLUME, 6))) * -1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 123)

    def alpha191_alpha124(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #124

        (CLOSE - VWAP) / DECAYLINEAR(RANK(TSMAX(CLOSE, 30)),2)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 124)

    def alpha191_alpha125(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #125

        (RANK(DECAYLINEAR(CORR((VWAP), MEAN(VOLUME,80),17), 20)) / RANK(DECAYLINEAR(DELTA(((CLOSE * 0.5) + (VWAP * 0.5)), 3), 16)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 125)

    def alpha191_alpha126(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #126

        (CLOSE+HIGH+LOW)/3

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 126)

    def alpha191_alpha127(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #127

        (MEAN((100*(CLOSE-TSMAX(CLOSE,12))/(TSMAX(CLOSE,12)))^2, 12))^(1/2)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 127)

    def alpha191_alpha128(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #128

        100-(100/(1+SUM(((HIGH+LOW+CLOSE)/3>DELAY((HIGH+LOW+CLOSE)/3,1)?(HIGH+LOW+CLOSE)/3*VOLUME:0),14)/SUM(((HIGH+LOW+CLOSE)/3<DELAY((HIGH+LOW+CLOSE)/3,1)?(HIGH+LOW+CLOSE)/3*VOLUME:0), 14)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 128)

    def alpha191_alpha129(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #129

        SUM((CLOSE-DELAY(CLOSE,1)<0?ABS(CLOSE-DELAY(CLOSE,1)):0),12)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 129)

    def alpha191_alpha130(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #130

        (RANK(DECAYLINEAR(CORR(((HIGH + LOW) / 2), MEAN(VOLUME,40), 9), 10)) / RANK(DECAYLINEAR(CORR(RANK(VWAP), RANK(VOLUME), 7),3)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 130)

    def alpha191_alpha131(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #131

        (RANK(DELTA(VWAP, 1))^TSRANK(CORR(CLOSE,MEAN(VOLUME,50), 18), 18))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 131)

    def alpha191_alpha132(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #132

        MEAN(AMOUNT,20)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 132)

    def alpha191_alpha133(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #133

        ((20-HIGHDAY(HIGH,20))/20)*100-((20-LOWDAY(LOW,20))/20)*100

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 133)

    def alpha191_alpha134(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #134

        (CLOSE-DELAY(CLOSE,12))/DELAY(CLOSE,12)*VOLUME

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 134)

    def alpha191_alpha135(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #135

        SMA(DELAY(CLOSE/DELAY(CLOSE,20),1),20,1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 135)

    def alpha191_alpha136(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #136

        ((-1 * RANK(DELTA(RET, 3))) * CORR(OPEN, VOLUME, 10))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 136)

    def alpha191_alpha137(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #137

        16*(CLOSE-DELAY(CLOSE,1)+(CLOSE-OPEN)/2+DELAY(CLOSE,1)-DELAY(OPEN,1))/((ABS(HIGH-DELAY(CLOSE, 1))>ABS(LOW-DELAY(CLOSE,1)) && ABS(HIGH-DELAY(CLOSE,1))>ABS(HIGH-DELAY(LOW,1))?ABS(HIGH-DELAY(CLOSE,1))+ABS(LOW-DELAY(CLOSE,1))/2+ABS(DELAY(CLOSE,1)-DELAY(OPEN,1))/4:(ABS(LOW-DELAY(CLOSE,1))>ABS(HIGH-DELAY(LOW,1)) && ABS(LOW-DELAY(CLOSE,1))>ABS(HIGH-DELAY(CLOSE,1))?ABS(LOW-DELAY(CLOSE,1))+ABS(HIGH-DELAY(CLOSE,1))/2+ABS(DELAY(CLOSE,1)-DELAY(OPEN,1))/4:ABS(HIGH-DELAY(LOW,1))+ABS(DELAY(CLOSE,1)-DELAY(OPEN,1))/4)))*MAX(ABS(HIGH-DELAY(CLOSE,1)),ABS(LOW-DELAY(CLOSE,1)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 137)

    def alpha191_alpha138(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #138

        ((RANK(DECAYLINEAR(DELTA((((LOW * 0.7) + (VWAP *0.3))), 3), 20)) - TSRANK(DECAYLINEAR(TSRANK(CORR(TSRANK(LOW, 8), TSRANK(MEAN(VOLUME,60), 17), 5), 19), 16), 7)) * -1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 138)

    def alpha191_alpha139(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #139

        (-1 * CORR(OPEN, VOLUME, 10))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 139)

    def alpha191_alpha140(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #140

        MIN(RANK(DECAYLINEAR(((RANK(OPEN) + RANK(LOW)) - (RANK(HIGH) + RANK(CLOSE))), 8)), TSRANK(DECAYLINEAR(CORR(TSRANK(CLOSE, 8), TSRANK(MEAN(VOLUME,60), 20), 8), 7), 3))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 140)

    def alpha191_alpha141(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #141

        (RANK(CORR(RANK(HIGH), RANK(MEAN(VOLUME,15)), 9))* -1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 141)

    def alpha191_alpha142(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #142

        (((-1 * RANK(TSRANK(CLOSE, 10))) * RANK(DELTA(DELTA(CLOSE, 1), 1))) * RANK(TSRANK((VOLUME /MEAN(VOLUME,20)), 5)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 142)

    def alpha191_alpha143(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #143

        CLOSE>DELAY(CLOSE,1)?(CLOSE-DELAY(CLOSE,1))/DELAY(CLOSE,1)*SELF:SELF

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 143)

    def alpha191_alpha144(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #144

        SUMIF(ABS(CLOSE/DELAY(CLOSE,1)-1)/AMOUNT,20,CLOSE<DELAY(CLOSE,1))/COUNT(CLOSE<DELAY(CLOSE, 1),20)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 144)

    def alpha191_alpha145(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #145

        (MEAN(VOLUME,9)-MEAN(VOLUME,26))/MEAN(VOLUME,12)*100

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 145)

    def alpha191_alpha146(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #146

        MEAN((CLOSE-DELAY(CLOSE,1))/DELAY(CLOSE,1)-SMA((CLOSE-DELAY(CLOSE,1))/DELAY(CLOSE,1),61,2),20)*(( CLOSE-DELAY(CLOSE,1))/DELAY(CLOSE,1)-SMA((CLOSE-DELAY(CLOSE,1))/DELAY(CLOSE,1),61,2))/SMA(((CLOSE-DELAY(CLOSE,1))/DELAY(CLOSE,1)-((CLOSE-DELAY(CLOSE,1))/DELAY(CLOSE,1)-SMA((CLOSE-DELAY(CLOSE, 1))/DELAY(CLOSE,1),61,2)))^2,60)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 146)

    def alpha191_alpha147(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #147

        REGBETA(MEAN(CLOSE,12),SEQUENCE,12)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 147)

    def alpha191_alpha148(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #148

        ((RANK(CORR((OPEN), SUM(MEAN(VOLUME,60), 9), 6)) < RANK((OPEN - TSMIN(OPEN, 14)))) * -1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 148)

    def alpha191_alpha149(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #149

        REGBETA(FILTER(CLOSE/DELAY(CLOSE,1)-1,BANCHMARKINDEXCLOSE<DELAY(BANCHMARKINDEXCLOSE,1) ),FILTER(BANCHMARKINDEXCLOSE/DELAY(BANCHMARKINDEXCLOSE,1)-1,BANCHMARKINDEXCLOSE<DELAY(BANCHMARKINDEXCLOSE,1)),252)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 149)

    def alpha191_alpha150(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #150

        (CLOSE+HIGH+LOW)/3*VOLUME

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 150)

    def alpha191_alpha151(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #151

        SMA(CLOSE-DELAY(CLOSE,20),20,1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 151)

    def alpha191_alpha152(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #152

        SMA(MEAN(DELAY(SMA(DELAY(CLOSE/DELAY(CLOSE,9),1),9,1),1),12)-MEAN(DELAY(SMA(DELAY(CLOSE/DELAY (CLOSE,9),1),9,1),1),26),9,1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 152)

    def alpha191_alpha153(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #153

        (MEAN(CLOSE,3)+MEAN(CLOSE,6)+MEAN(CLOSE,12)+MEAN(CLOSE,24))/4

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 153)

    def alpha191_alpha154(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #154

        (((VWAP - MIN(VWAP, 16))) < (CORR(VWAP, MEAN(VOLUME,180), 18)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 154)

    def alpha191_alpha155(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #155

        SMA(VOLUME,13,2)-SMA(VOLUME,27,2)-SMA(SMA(VOLUME,13,2)-SMA(VOLUME,27,2),10,2)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 155)

    def alpha191_alpha156(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #156

        (MAX(RANK(DECAYLINEAR(DELTA(VWAP, 5), 3)), RANK(DECAYLINEAR(((DELTA(((OPEN * 0.15) + (LOW *0.85)), 2) / ((OPEN * 0.15) + (LOW * 0.85))) * -1), 3))) * -1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 156)

    def alpha191_alpha157(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #157

        (MIN(PROD(RANK(RANK(LOG(SUM(TSMIN(RANK(RANK((-1 * RANK(DELTA((CLOSE - 1), 5))))), 2), 1)))), 1), 5) + TSRANK(DELAY((-1 * RET), 6), 5))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 157)

    def alpha191_alpha158(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #158

        ((HIGH-SMA(CLOSE,15,2))-(LOW-SMA(CLOSE,15,2)))/CLOSE

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 158)

    def alpha191_alpha159(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #159

        ((CLOSE-SUM(MIN(LOW,DELAY(CLOSE,1)),6))/SUM(MAX(HIGH,DELAY(CLOSE,1))-MIN(LOW,DELAY(CLOSE,1)),6) *12*24+(CLOSE-SUM(MIN(LOW,DELAY(CLOSE,1)),12))/SUM(MAX(HIGH,DELAY(CLOSE,1))-MIN(LOW,DELAY(CLOSE,1)),12)*6*24+(CLOSE-SUM(MIN(LOW,DELAY(CLOSE,1)),24))/SUM(MAX(HIGH,DELAY(CLOSE,1))-MIN(LOW,DELAY(CLOSE,1)),24)*6*24)*100/(6*12+6*24+12*24)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 159)

    def alpha191_alpha160(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #160

        SMA((CLOSE<=DELAY(CLOSE,1)?STD(CLOSE,20):0),20,1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 160)

    def alpha191_alpha161(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #161

        MEAN(MAX(MAX((HIGH-LOW),ABS(DELAY(CLOSE,1)-HIGH)),ABS(DELAY(CLOSE,1)-LOW)),12)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 161)

    def alpha191_alpha162(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #162

        (SMA(MAX(CLOSE-DELAY(CLOSE,1),0),12,1)/SMA(ABS(CLOSE-DELAY(CLOSE,1)),12,1)*100-MIN(SMA(MAX(CLOSE-DELAY(CLOSE,1),0),12,1)/SMA(ABS(CLOSE-DELAY(CLOSE,1)),12,1)*100,12))/(MAX(SMA(MAX(CLOSE-DELAY(CLOSE,1),0),12,1)/SMA(ABS(CLOSE-DELAY(CLOSE,1)),12,1)*100,12)-MIN(SMA(MAX(CLOSE-DELAY(CLOSE,1),0),12, 1)/SMA(ABS(CLOSE-DELAY(CLOSE,1)),12,1)*100,12))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 162)

    def alpha191_alpha163(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #163

        RANK(((((-1 * RET) * MEAN(VOLUME,20)) * VWAP) * (HIGH - CLOSE)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 163)

    def alpha191_alpha164(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #164

        SMA((((CLOSE>DELAY(CLOSE,1))?1/(CLOSE-DELAY(CLOSE,1)):1)-MIN(((CLOSE>DELAY(CLOSE,1))?1/(CLOSE-DELAY(CLOSE,1)):1),12))/(HIGH-LOW)*100,13,2)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 164)

    def alpha191_alpha165(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #165

        TSMAX(SUM(CLOSE-MEAN(CLOSE,48),48),48)-TSMIN(SUM(CLOSE-MEAN(CLOSE,48),48),48)/STD(CLOSE,48)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 165)

    def alpha191_alpha166(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #166

        -20* ( 20-1 ) ^1.5*SUM(CLOSE/DELAY(CLOSE,1)-1-MEAN(CLOSE/DELAY(CLOSE,1)-1,20),20)/((20-1)*(20-2)*(SUM(CLOSE/DELAY(CLOSE,1),20)^2))^1.5

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 166)

    def alpha191_alpha167(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #167

        SUM((CLOSE-DELAY(CLOSE,1)>0?CLOSE-DELAY(CLOSE,1):0),12)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 167)

    def alpha191_alpha168(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #168

        (-1*VOLUME/MEAN(VOLUME,20))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 168)

    def alpha191_alpha169(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #169

        SMA(MEAN(DELAY(SMA(CLOSE-DELAY(CLOSE,1),9,1),1),12)-MEAN(DELAY(SMA(CLOSE-DELAY(CLOSE,1),9,1),1), 26),10,1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 169)

    def alpha191_alpha170(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #170

        ((((RANK((1 / CLOSE)) * VOLUME) / MEAN(VOLUME,20)) * ((HIGH * RANK((HIGH - CLOSE))) / (SUM(HIGH, 5) / 5))) - RANK((VWAP - DELAY(VWAP, 5))))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 170)

    def alpha191_alpha171(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #171

        ((-1 * ((LOW - CLOSE) * (OPEN^5))) / ((CLOSE - HIGH) * (CLOSE^5)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 171)

    def alpha191_alpha172(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #172

        MEAN(ABS(SUM((LD>0 && LD>HD)?LD:0,14)*100/SUM(TR,14)-SUM((HD>0 && HD>LD)?HD:0,14)*100/SUM(TR,14))/(SUM((LD>0 && LD>HD)?LD:0,14)*100/SUM(TR,14)+SUM((HD>0 && HD>LD)?HD:0,14)*100/SUM(TR,14))*100,6)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 172)

    def alpha191_alpha173(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #173

        3*SMA(CLOSE,13,2)-2*SMA(SMA(CLOSE,13,2),13,2)+SMA(SMA(SMA(LOG(CLOSE),13,2),13,2),13,2)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 173)

    def alpha191_alpha174(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #174

        SMA((CLOSE>DELAY(CLOSE,1)?STD(CLOSE,20):0),20,1)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 174)

    def alpha191_alpha175(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #175

        MEAN(MAX(MAX((HIGH-LOW),ABS(DELAY(CLOSE,1)-HIGH)),ABS(DELAY(CLOSE,1)-LOW)),6)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 175)

    def alpha191_alpha176(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #176

        CORR(RANK(((CLOSE - TSMIN(LOW, 12)) / (TSMAX(HIGH, 12) - TSMIN(LOW,12)))), RANK(VOLUME), 6)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 176)

    def alpha191_alpha177(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #177

        ((20-HIGHDAY(HIGH,20))/20)*100

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 177)

    def alpha191_alpha178(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #178

        (CLOSE-DELAY(CLOSE,1))/DELAY(CLOSE,1)*VOLUME

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 178)

    def alpha191_alpha179(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #179

        (RANK(CORR(VWAP, VOLUME, 4)) *RANK(CORR(RANK(LOW), RANK(MEAN(VOLUME,50)), 12)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 179)

    def alpha191_alpha180(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #180

        ((MEAN(VOLUME,20) < VOLUME) ? ((-1 * TSRANK(ABS(DELTA(CLOSE, 7)), 60)) * SIGN(DELTA(CLOSE, 7))) : (-1 * VOLUME))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 180)

    def alpha191_alpha181(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #181

        SUM(((CLOSE/DELAY(CLOSE,1)-1)-MEAN((CLOSE/DELAY(CLOSE,1)-1),20))-(BANCHMARKINDEXCLOSE-MEAN(BANCHMARKINDEXCLOSE,20))^2,20)/SUM((BANCHMARKINDEXCLOSE-MEAN(BANCHMARKINDEXCLOSE,20))^3,20)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 181)

    def alpha191_alpha182(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #182

        COUNT((CLOSE>OPEN && BANCHMARKINDEXCLOSE>BANCHMARKINDEXOPEN) ||(CLOSE<OPEN && BANCHMARKINDEXCLOSE<BANCHMARKINDEXOPEN),20)/20

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 182)

    def alpha191_alpha183(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #183

        TSMAX(SUM(CLOSE-MEAN(CLOSE,24),24),24)-TSMIN(SUM(CLOSE-MEAN(CLOSE,24),24),24)/STD(CLOSE,24)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 183)

    def alpha191_alpha184(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #184

        (RANK(CORR(DELAY((OPEN - CLOSE), 1), CLOSE, 200)) + RANK((OPEN - CLOSE)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 184)

    def alpha191_alpha185(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #185

        RANK((-1 * ((1 - (OPEN / CLOSE))^2)))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 185)

    def alpha191_alpha186(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #186

        (MEAN(ABS(SUM((LD>0 && LD>HD)?LD:0,14)*100/SUM(TR,14)-SUM((HD>0 && HD>LD)?HD:0,14)*100/SUM(TR,14))/(SUM((LD>0 && LD>HD)?LD:0,14)*100/SUM(TR,14)+SUM((HD>0 && HD>LD)?HD:0,14)*100/SUM(TR,14))*100,6)+DELAY(MEAN(ABS(SUM((LD>0 && LD>HD)?LD:0,14)*100/SUM(TR,14)-SUM((HD>0 && HD>LD)?HD:0,14)*100/SUM(TR,14))/(SUM((LD>0 && LD>HD)?LD:0,14)*100/SUM(TR,14)+SUM((HD>0 && HD>LD)?HD:0,14)*100/SUM(TR,14))*100,6),6))/2

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 186)

    def alpha191_alpha187(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #187

        SUM((OPEN<=DELAY(OPEN,1)?0:MAX((HIGH-OPEN),(OPEN-DELAY(OPEN,1)))),20)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 187)

    def alpha191_alpha188(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #188

        ((HIGH - LOW - SMA(HIGH-LOW,11,2))/SMA(HIGH-LOW,11,2))*100

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 188)

    def alpha191_alpha189(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #189

        MEAN(ABS(CLOSE-MEAN(CLOSE,6)),6)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 189)

    def alpha191_alpha190(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #190

        LOG((COUNT(CLOSE/DELAY(CLOSE,1)-1>((CLOSE/DELAY(CLOSE,19))^(1/20)-1),20)-1)*(SUMIF(((CLOSE/DELAY(CLOSE,1)-1-(CLOSE/DELAY(CLOSE,19))^(1/20)-1))^2,20,CLOSE/DELAY(CLOSE,1)-1<(CLOSE/DELAY(CLOSE,19))^(1/20)-1))/((COUNT((CLOSE/DELAY(CLOSE,1)-1<(CLOSE/DELAY(CLOSE,19))^(1/20)-1),20))*(SUMIF((CLOSE/DELAY(CLOSE,1)-1-((CLOSE/DELAY(CLOSE,19))^(1/20)-1))^2,20,CLOSE/DELAY(CLOSE,1)-1>(CLOSE/DELAY(CLOSE,19))^(1/20)-1))))

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 190)

    def alpha191_alpha191(self, **kwargs) -> pd.Series:
        """GTJA Alpha191 #191

        ((CORR(MEAN(VOLUME,20), LOW, 5) + ((HIGH + LOW) / 2)) - CLOSE)

        args : self（IndFrame / K 线自身；横截面因子需要面板列）
        """
        return _alpha_factor_apply(self, "gtja191", 191)
# <alpha101-191:methods:end>

    # 无标签指标
    def pta_cum(self, length=10, **kwargs):
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        # pyright: ignore[reportUnknownArgumentType]
        return cum(*arg, **kwargs)

    # pyright: ignore[reportMissingTypeArgument]
    def pta_ZeroDivision(self, b=1., dtype=np.float64, fill_value=0.0, handle_inf=True, **kwargs) -> ndarray:
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        # pyright: ignore[reportUnknownVariableType]
        return ZeroDivision(*arg, **kwarg)

    # pyright: ignore[reportMissingTypeArgument]
    def pta_rolling_apply(self, func: Callable, window: int, prepend_nans: bool = True, n_jobs: int = 1, **kwargs) -> np.ndarray:
        # [修改] 原代码:
        #     return rolling_apply(self, func, window, prepend_nans, n_jobs, **kwargs)
        #
        # 问题: tobtind 包装层(base.py)会向 kwargs **注入/保留**一批框架内部参数 ——
        #   注入: `_source_for_ind`(base.py `kwargs.update(dict(_source_for_ind=...))`);
        #   保留: 仅用 `kwargs.get(...)` 读取、不会 pop 掉的配置项
        #         (isindicator / iscustom / linestyle / signalstyle / bandstyle /
        #          id / isresample / isreplay / light_chart 等)。
        #   而 ta.rolling_apply 会把**全部** kwargs 用 `partial(func, **kwargs)`
        #   绑进**用户回调** -> 用户回调(LOWESS 的 func、The_Price_Radio 的 test)
        #   不接受这些参数, 直接:
        #     TypeError: ... got an unexpected keyword argument '_source_for_ind'
        #   (库内 LOWESS / The_Price_Radio 因此一调用就报错。)
        #
        # 修法: 在进入 rolling_apply 之前剔除**框架内部参数** —— 与 core.py 中
        #   `btind_divergence` 的 `kwargs.pop("_source_for_ind", None)` 做法一致;
        #   下划线开头的透传参数统一按内部参数处理。
        #   **用户自己传入的普通 kwargs 仍原样向后传递给回调**, 行为不变。
        kwargs = {_k: _v for _k, _v in kwargs.items()
                  if not _k.startswith('_')
                  and _k not in ('isindicator', 'iscustom', 'linestyle',
                                 'signalstyle', 'bandstyle', 'spanstyle',
                                 'id', 'isresample', 'isreplay',
                                 'light_chart')}
        return rolling_apply(self, func, window, prepend_nans, n_jobs, **kwargs)

    def Linear_Regression_Candles(self, length=11, **kwargs):
        """# Linear_Regression_Candles
            Utilizing Linear Regression to Enhance Chart Interpretation in Trading
            In the world of trading, accurate interpretation of charts is paramount to making informed decisions. Among the plethora of tools and techniques available, linear regression stands out for its simplicity and efficacy.
            Linear regression, a fundamental statistical method, helps traders identify the underlying trend of a security’s price by fitting a straight line through the data points. This line, known as the regression line, represents the best estimate of the future price movement, providing a clearer picture of the trend’s direction, strength, and volatility.
            By reducing the noise in price data, linear regression makes it easier to spot trends and reversals, offering a solid foundation for both technical analysis and trading strategy development.
            Linear Regression Candles Indicator
            At its core, the indicator recalibrates standard candlestick data using linear regression, creating candles that better reflect the underlying trend’s direction.
            Its ability to filter out market noise and present a cleaner trend analysis can significantly enhance decision-making in various trading strategies, including:
            Trend Following: Traders can use the indicator to confirm the presence of a strong trend and enter trades in the direction of that trend.
            Reversal Detection: The crossover of candles with the signal line can indicate potential trend reversals, providing early entries for counter-trend strategies.
            Risk Management: By understanding the trend’s strength and direction, traders can set more informed stop-loss and take-profit levels, improving their risk-to-reward ratios.
            The Linear Regression Candles indicator exemplifies how statistical techniques like linear regression can be innovatively applied to enhance traditional trading tools.
            By offering a clearer view of the market trend and smoothing out price volatility, this indicator aids traders in navigating the complexities of the financial markets with greater confidence.
            Whether for trend identifica

            # Args:
                df (pd.DataFrame): K线数据
                length (int, optional): 长度. Defaults to 11.

            # Returns:
                >>> pd.DataFrame"""
        kwargs.update(dict(length=length))  # noqa
        # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        return Candles.Linear_Regression_Candles(get_data(self), **kwargs)

    def Heikin_Ashi_Candles(self, length=0, **kwargs):
        """# Heikin_Ashi_Candles
            Normal candlestick charts are composed of a series of open-high-low-close (OHLC) candles
            set apart by a time series. The Heikin-Ashi technique shares some characteristics with
            standard candlestick charts but uses a modified formula of close-open-high-low (COHL):

            >>> Close=1/4 * (Open+High+Low+Close)(The average price of the current bar)
                Open=1/2 * (Open of Prev. Bar+Close of Prev. Bar)(The midpoint of the previous bar)
                High=Max[High, Open, Close]
                Low=Min[Low, Open, Close]

            # Args:
                >>> df (pd.DataFrame): K线数据
                    length (int, optional): 长度. Defaults to 0.

            # Returns:
                >>> pd.DataFrame
            """
        kwargs.update(dict(length=length))  # noqa
        # pyright: ignore[reportUnknownMemberType]
        return Candles.Heikin_Ashi_Candles(get_data(self), **kwargs)

    def pta_line_trhend(self, length=1, **kwargs):
        return line_trhend(self._df, length, **kwargs)

    def pta_abc(self, lim: float = 5., **kwargs):
        kwargs.update(dict(lim=lim))  # noqa
        return abc(get_data(self), **kwargs)

    def pta_insidebar(self, length: int = 10, **kwargs):
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return insidebar(*arg, **kwarg)

    def time_to_datetime(self):
        data = self._df
        if not isinstance(data, pd.DataFrame):
            return data
        try:
            cols = list(data.columns)
            datetime_list = [
                col for col in cols if is_datetime64_any_dtype(data[col])]
            if datetime_list:
                for dt in datetime_list:
                    data[dt] = data[dt].apply(time_to_datetime)
        except:  # noqa
            ...
        return data
    # Public DataFrame Methods: Indicators and Utilities
    # pandas_ta指标
    # Candles

    def pta_cdl_pattern(self, name="all", scalar=None, offset=None, **kwargs):
        """args : open, high, low, close"""
        arg, _ = self._get_column_(locals(), *FILED.OHLC)
        result = pta.cdl_pattern(*arg, name=name, scalar=scalar, offset=offset)
        # 处理列名：去掉末尾参数数字后缀并转为小写，保留形态名称中的数字
        if isinstance(result, pd.DataFrame):
            result.columns = [
                re.sub(r'(?:_\d+(?:[._]\d+)*)+$', '', col).lower() for col in result.columns]
        return result

    def pta_cdl_z(self, length=30, full=False, ddof=1, offset=None, **kwargs):
        """args : open, high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.OHLC)
        return pta.cdl_z(*arg, **kwarg)

    def pta_ha(self, length=0, offset=None, **kwargs):
        """args : open, high, low, close"""
        # arg, kwarg = self._get_column_(locals(), *FILED.OHLC)
        # return pta.ha(*arg, **kwarg)
        df = get_data(self)
        length = length if length and length >= 0 else 0
        if length:
            df_ls = [df.shift(i).bfill()
                     if i else df for i in range(length+1)]
            _open = df_ls[-1].open
            _close = df.close
            _low = reduce(np.minimum, [data.low for data in df_ls])
            _high = reduce(np.maximum, [data.high for data in df_ls])
            dframe = pta.ha(_open, _high, _low, _close, offset, **kwargs)
        else:
            dframe = pta.ha(df.open, df.high, df.low,
                            df.close, offset, **kwargs)
        return dframe

    def pta_lrc(self, length=10, **kwargs):
        df = get_data(self)
        lr_open = pta.linreg(df.open, length)
        lr_high = pta.linreg(df.high, length)
        lr_low = pta.linreg(df.low, length)
        lr_close = pta.linreg(df.close, length)
        dframe = pd.DataFrame(
            dict(open=lr_open, high=lr_high, low=lr_low, close=lr_close))  # noqa
        dframe.loc[:length, FILED.OHLC] = df.loc[:length, FILED.OHLC]
        dframe.category = 'candles'
        return dframe

    def pta_cdl_doji(self,
                     length: int = 10, factor: int | float = 10,  # noqa
                     scalar: int | float = 100, asint: bool = True,  # noqa
                     offset: int = 0, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.OHLC)
        return pta.cdl_doji(*arg, **kwarg)

    def pta_cdl_inside(
        self,
        asbool: bool = False, scalar: int | float = 100,  # noqa
        offset: int = 0, **kwargs
    ):
        """args : open, high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.OHLC)
        return pta.cdl_inside(*arg, **kwarg)

    def pta_cdl(self, name="all", scalar=None, offset=None, **kwargs) -> pd.DataFrame:
        """args : open, high, low, close"""
        arg, _ = self._get_column_(locals(), *FILED.OHLC)
        result = pta.cdl(*arg, name=name, scalar=scalar, offset=offset)
        # 处理列名：去掉末尾参数数字后缀并转为小写，保留形态名称中的数字
        if isinstance(result, pd.DataFrame):
            result.columns = [
                re.sub(r'(?:_\d+(?:[._]\d+)*)+$', '', col).lower() for col in result.columns]
        return result

    # Cycles
    def pta_ebsw(self, length=None, bars=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.ebsw(*arg, **kwarg)

    def pta_reflex(
        self, length: int = 20,
        smooth: int = 20, alpha: int | float = 0.04,  # noqa
        pi: int | float = 3.14159, sqrt2: int | float = 1.414,  # noqa
        offset: int = 0, **kwargs
    ) -> pd.Series:
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.reflex(*arg, **kwarg)

    # Momentum
    def pta_ao(self, fast=None, slow=None, offset=None, **kwargs):
        """args : high, low"""
        arg, kwarg = self._get_column_(locals(), *FILED.HL)
        return pta.ao(*arg, **kwarg)

    def pta_apo(self, fast=None, slow=None, mamode=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.apo(*arg, **kwarg)

    def pta_bias(self, length=None, mamode=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.bias(*arg, **kwarg)

    def pta_bop(self,  scalar=None, talib=None, offset=None, **kwargs):
        """args : open, high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.OHLC)
        return pta.bop(*arg, **kwarg)

    def pta_brar(self, length=None, scalar=None, drift=None, offset=None, **kwargs):
        """args : open, high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.OHLC)
        return pta.brar(*arg, **kwarg)

    def pta_cci(self, length=None, c=None, offset=None, **kwargs):
        """args : high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return pta.cci(*arg, **kwarg)

    def pta_cfo(self, length=None, scalar=None, drift=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.cfo(*arg, **kwarg)

    def pta_cg(self, length=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.cg(*arg, **kwarg)

    def pta_cmo(self, length=None, scalar=None, talib=None, drift=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.cmo(*arg, **kwarg)

    def pta_coppock(self, length=None, fast=None, slow=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.coppock(*arg, **kwarg)

    def pta_cti(self, length=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.cti(*arg, **kwarg)

    def pta_dm(self, length=None, mamode=None, talib=None, drift=None, offset=None, **kwargs):
        """args : high, low"""
        arg, kwarg = self._get_column_(locals(), *FILED.HL)
        return pta.dm(*arg, **kwarg)

    def pta_er(self, length=None, drift=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.er(*arg, **kwarg)

    def pta_eri(self, length=None, offset=None, **kwargs):
        """args : high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return pta.eri(*arg, **kwarg)

    def pta_fisher(self, length=None, signal=None, offset=None, **kwargs):
        """args : high, low"""
        arg, kwarg = self._get_column_(locals(), *FILED.HL)
        return pta.fisher(*arg, **kwarg)

    def pta_inertia(self, length=None, rvi_length=None, scalar=None, refined=None, thirds=None, mamode=None, drift=None, offset=None, **kwargs):
        """args : close, high, low"""
        arg, kwarg = self._get_column_(locals(), 'close', 'high', 'low')
        return pta.inertia(*arg, **kwarg)

    def pta_kdj(self, length=None, signal=None, offset=None, **kwargs):
        """args : high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return pta.kdj(*arg, **kwarg)

    def pta_kst(self, roc1=None, roc2=None, roc3=None, roc4=None, sma1=None, sma2=None, sma3=None, sma4=None, signal=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.kst(*arg, **kwarg)

    def pta_macd(self, fast=None, slow=None, signal=None, talib=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.macd(*arg, **kwarg)

    def pta_mom(self, length=None, talib=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.mom(*arg, **kwarg)

    def pta_pgo(self, length=None, offset=None, **kwargs):
        """args : high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return pta.pgo(*arg, **kwarg)

    def pta_ppo(self, fast=None, slow=None, signal=None, scalar=None, mamode=None, talib=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.ppo(*arg, **kwarg)

    def pta_psl(self, open_=None, length=None, scalar=None, drift=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.psl(*arg, **kwarg)

    def pta_pvo(self, fast=None, slow=None, signal=None, scalar=None, offset=None, **kwargs):
        """args : volume"""
        arg, kwarg = self._get_column_(locals(), *FILED.V)
        return pta.pvo(*arg, **kwarg)

    def pta_qqe(self, length=None, smooth=None, factor=None, mamode=None, drift=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.qqe(*arg, **kwarg)

    def pta_roc(self, length=None, scalar=None, talib=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.roc(*arg, **kwarg)

    def pta_rsi(self, length=None, scalar=None, talib=None, drift=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.rsi(*arg, **kwarg)

    def pta_rsx(self, length=None, drift=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.rsx(*arg, **kwarg)

    def pta_rvgi(self, length=None, swma_length=None, offset=None, **kwargs):
        """args : open, high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.OHLC)
        return pta.rvgi(*arg, **kwarg)

    def pta_slope(self, length=None, as_angle=None, to_degrees=None, vertical=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.slope(*arg, **kwarg)

    def pta_smi(self, fast=None, slow=None, signal=None, scalar=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.smi(*arg, **kwarg)

    def pta_squeeze(self, bb_length=None, bb_std=None, kc_length=None, kc_scalar=None, mom_length=None, mom_smooth=None, use_tr=None, mamode=None, offset=None, **kwargs):
        """args : high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return pta.squeeze(*arg, **kwarg)

    def pta_squeeze_pro(self, bb_length=None, bb_std=None, kc_length=None, kc_scalar_wide=None, kc_scalar_normal=None, kc_scalar_narrow=None, mom_length=None, mom_smooth=None, use_tr=None, mamode=None, offset=None, **kwargs):
        """args : high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return pta.squeeze_pro(*arg, **kwarg)

    def pta_stc(self, tclength=None, fast=None, slow=None, factor=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.stc(*arg, **kwarg)

    def pta_stoch(self, k=None, d=None, smooth_k=None, mamode=None, offset=None, **kwargs):
        """args : high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return pta.stoch(*arg, **kwarg)

    def pta_stochrsi(self, length=None, rsi_length=None, k=None, d=None, mamode=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.stochrsi(*arg, **kwarg)

    # def pta_td_seq(self, asint=None, offset=None, show_all=None, **kwargs):
    #     """args : close"""
    #     arg, kwarg = self._get_column_(locals(), *FILED.C)
    #     return pta.td_seq(*arg, **kwarg)

    def pta_trix(self, length=None, signal=None, scalar=None, drift=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.trix(*arg, **kwarg)

    def pta_tsi(self, fast=None, slow=None, signal=None, scalar=None, mamode=None, drift=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.tsi(*arg, **kwarg)

    def pta_uo(self, fast=None, medium=None, slow=None, fast_w=None, medium_w=None, slow_w=None, talib=None, drift=None, offset=None, **kwargs):
        """args : high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return pta.uo(*arg, **kwarg)

    def pta_willr(self, length=None, talib=True, offset=None, **kwargs):
        """args : high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return pta.willr(*arg, **kwarg)

    def pta_crsi(
        self, rsi_length: int = 3, streak_length: int = 2,
        rank_length: int = 100, scalar: int | float = 100,  # noqa
        talib: bool = True, drift: int = 1,
        offset: int = 0, **kwargs,
    ) -> pd.Series:
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.crsi(*arg, **kwarg)

    def pta_exhc(
        self, length: int = 4, cap: int = 13,
        asint: bool = False, show_all: bool = False, nozeros: bool = False,
        offset: int = 0, **kwargs
    ) -> pd.DataFrame:
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.exhc(*arg, **kwarg)

    def pta_smc(
        self,
        abr_length: int = 14, close_length: int = 50, vol_length: int = 20,
        percent: int = 5, vol_ratio: int | float = 1.5, asint: bool = True,  # noqa
        mamode: str = "sma", talib: bool = True,
        offset: int = 0, **kwargs
    ) -> pd.DataFrame:
        """args : open,high,low,close"""
        arg, kwarg = self._get_column_(locals(), *FILED.OHLC)
        return pta.smc(*arg, **kwarg)

    def pta_stochf(
        self,
        k: int = 14, d: int = 3,
        mamode: str = "sma", talib: bool = True,
        offset: int = 0, **kwargs
    ) -> pd.DataFrame:
        """args : high,low,close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return pta.stochf(*arg, **kwarg)

    def pta_tmo(
        self, tmo_length: int = 14,
        calc_length: int = 5, smooth_length: int = 3,
        momentum: bool = False, normalize: bool = False, exclusive: bool = False,
        mamode: str = "ema", offset: int = 0, **kwargs,
    ) -> pd.DataFrame:
        """args : open,close"""
        arg, kwarg = self._get_column_(locals(), *FILED.OC)
        return pta.tmo(*arg, **kwarg)

    # Overlap
    def pta_alma(self, length=None, sigma=None, distribution_offset=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.alma(*arg, **kwarg)

    def pta_dema(self, length=None, talib=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.dema(*arg, **kwarg)

    def pta_ema(self, length=None, talib=None, presma: bool = None, offset=None, **kwargs):  # noqa
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.ema(*arg, **kwarg)

    def pta_fwma(self, length=None, asc=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.fwma(*arg, **kwarg)

    def pta_hilo(self, high_length=None, low_length=None, mamode=None, offset=None, **kwargs):
        """args : high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return pta.hilo(*arg, **kwarg)

    def pta_hl2(self, offset=None, **kwargs):
        """args : high, low"""
        arg, kwarg = self._get_column_(locals(), *FILED.HL)
        return pta.hl2(*arg, **kwarg)

    def pta_hlc3(self, talib=None, offset=None, **kwargs):
        """args : high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return pta.hlc3(*arg, **kwarg)

    def pta_hma(self, length=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.hma(*arg, **kwarg)

    def pta_hwma(self, na=None, nb=None, nc=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.hwma(*arg, **kwarg)

    def pta_jma(self, length=None, phase=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.jma(*arg, **kwarg)

    def pta_kama(self, length=None, fast=None, slow=None, drift=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.kama(*arg, **kwarg)

    def pta_ichimoku(self, tenkan=None, kijun=None, senkou=None, include_chikou=True, offset=None, **kwargs):
        """args : high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        result, _ = pta.ichimoku(*arg, **kwarg)
        return result

    def pta_linreg(self, length=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.linreg(*arg, **kwarg)

    def pta_mcgd(self, length=None, offset=None, c=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.mcgd(*arg, **kwarg)

    def pta_midpoint(self, length=None, talib=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.midpoint(*arg, **kwarg)

    def pta_midprice(self, length=None, talib=None, offset=None, **kwargs):
        """args : high, low"""
        arg, kwarg = self._get_column_(locals(), *FILED.HL)
        return pta.midprice(*arg, **kwarg)

    def pta_ohlc4(self, offset=None, **kwargs):
        """args : open, high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.OHLC)
        return pta.ohlc4(*arg, **kwarg)

    def pta_pwma(self, length=None, asc=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.pwma(*arg, **kwarg)

    def pta_ma(self, name: str = None, length: int = 10, **kwargs):  # noqa
        """args : close"""
        kwargs.update(dict(length=length))  # noqa
        locals().pop('length')
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        source = dict(source=arg[0])  # noqa
        return pta.ma(**{**source, **kwarg})

    def pta_rma(self, length=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.rma(*arg, **kwarg)

    def pta_sinwma(self, length=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.sinwma(*arg, **kwarg)

    def pta_sma(self, length=None, talib=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.sma(*arg, **kwarg)

    def pta_ssf(self, length=None, poles=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.ssf(*arg, **kwarg)

    def pta_supertrend(self, length=None, multiplier=None, offset=None, **kwargs):
        """args : high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return pta.supertrend(*arg, **kwarg)

    def pta_swma(self, length=None, asc=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.swma(*arg, **kwarg)

    def pta_t3(self, length=None, a=None, talib=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.t3(*arg, **kwarg)

    def pta_tema(self, length=None, talib=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.tema(*arg, **kwarg)

    def pta_trima(self, length=None, talib=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.trima(*arg, **kwarg)

    def pta_vidya(self, length=None, drift=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.vidya(*arg, **kwarg)

    def pta_vwma(self, length=None, offset=None, **kwargs):
        """args : close, volume"""
        arg, kwarg = self._get_column_(locals(), *FILED.CV)
        return pta.vwma(*arg, **kwarg)

    def pta_wcp(self, talib=None, offset=None, **kwargs):
        """args : high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return pta.wcp(*arg, **kwarg)

    def pta_wma(self, length=None, asc=None, talib=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.wma(*arg, **kwarg)

    def pta_zlma(self, length=None, mamode=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.zlma(*arg, **kwarg)

    def pta_alligator(
        self, jaw: int = 13, teeth: int = 8, lips: int = 5,
        talib: bool = True, offset: int = 0, **kwargs
    ) -> pd.DataFrame:
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.alligator(*arg, **kwarg)

    def pta_mama(
        self, fastlimit: int | float = 0.5, slowlimit: int | float = 0.05,  # noqa
        prenan: int = 3, talib: bool = True,
        offset: int = 0, **kwargs
    ) -> pd.Series:
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.mama(*arg, **kwarg)

    def pta_pivots(
        self,
        method: str = 'traditional', anchor: str = 'D',
        **kwargs
    ) -> pd.DataFrame:
        """args : open,high,low,close"""
        arg, kwarg = self._get_column_(locals(), *FILED.OHLC)
        # 设置datetime索引以满足pandas_ta.pivots的要求
        datetime = self._df.datetime
        for i in range(len(arg)):
            arg[i].index = datetime
        # 从kwarg中移除可能的重复参数
        kwarg.pop('method', None)
        kwarg.pop('anchor', None)
        return pta.pivots(*arg, method=method, anchor=anchor, **kwarg)

    def pta_smma(
        self, length: int = 10,
        mamode: str = "sma", talib: bool = True,
        offset: int = 0, **kwargs
    ) -> pd.Series:
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.smma(*arg, **kwarg)

    def pta_ssf3(
        self, length: int = 20,
        pi: int | float = 3.14159, sqrt3: int | float = 1.732,  # noqa
        offset: int = 0, **kwargs
    ) -> pd.Series:
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.ssf3(*arg, **kwarg)

    # Performance
    def pta_log_return(self, length=None, cumulative=False, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.log_return(*arg, **kwarg)

    def pta_percent_return(self, length=None, cumulative=False, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.percent_return(*arg, **kwarg)

    def pta_drawdown(
        self, offset: int = 0, **kwargs
    ) -> pd.DataFrame:
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.drawdown(*arg, **kwarg)

    # Statistics
    def pta_entropy(self, length=None, base=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.entropy(*arg, **kwarg)

    def pta_kurtosis_(self, length=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.kurtosis(*arg, **kwarg)

    def pta_mad(self, length=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.mad(*arg, **kwarg)

    def pta_median_(self, length=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.median(*arg, **kwarg)

    def pta_quantile_(self, length=None, q=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.quantile(*arg, **kwarg)

    def pta_skew_(self, length=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.skew(*arg, **kwarg)

    def pta_stdev(self, length=None, ddof=None, talib=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.stdev(*arg, **kwarg)

    def pta_tos_stdevall(self, length=None, stds=None, ddof=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.tos_stdevall(*arg, **kwarg)

    def pta_variance(self, length=None, ddof=None, talib=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.variance(*arg, **kwarg)

    def pta_zscore(self, length=None, std=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.zscore(*arg, **kwarg)

    # Trend
    def pta_adx(self, length=None, lensig=None, scalar=None, mamode=None, drift=None, offset=None, **kwargs):
        """args : high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return pta.adx(*arg, **kwarg)

    def pta_amat(self, fast=None, slow=None, lookback=None, mamode=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.amat(*arg, **kwarg)

    def pta_aroon(self, length=None, scalar=None, talib=None, offset=None, **kwargs):
        """args : high, low"""
        arg, kwarg = self._get_column_(locals(), *FILED.HL)
        return pta.aroon(*arg, **kwarg)

    def pta_chop(self, length=None, atr_length=None, ln=None, scalar=None, drift=None, offset=None, **kwargs):
        """args : high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return pta.chop(*arg, **kwarg)

    def pta_cksp(self, p=None, x=None, q=None, tvmode=None, offset=None, **kwargs):
        """args : high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return pta.cksp(*arg, **kwarg)

    def pta_decay(self, kind=None, length=None, mode=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.decay(*arg, **kwarg)

    def pta_decreasing(self, length=None, strict=None, asint=None, percent=None, drift=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.decreasing(*arg, **kwarg)

    def pta_dpo(self, length=None, centered=True, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.dpo(*arg, **kwarg)

    def pta_increasing(self, length=None, strict=None, asint=None, percent=None, drift=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.increasing(*arg, **kwarg)

    def pta_long_run(self, fast=None, slow=None, length=None, offset=None, **kwargs):
        """args : self"""
        if fast is None and slow is None:
            return self._df
        else:
            return pta.long_run(fast, slow, length, offset, **kwargs)

    def pta_psar(self, af0=None, af=None, max_af=None, offset=None, **kwargs):
        """args : high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return pta.psar(*arg, **kwarg)

    def pta_qstick(self, length=None, ma="sma", offset=None, **kwargs):
        """args : open, close"""
        kwargs.update(dict(ma=ma))  # noqa
        locals().pop("ma")
        arg, kwarg = self._get_column_(locals(), *FILED.OC)
        return pta.qstick(*arg, **kwarg)

    def pta_short_run(self, slow=None, length=None, offset=None, **kwargs):
        """args : self"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        # if fast is None and slow is None:
        #     return self._df
        # else:
        kwarg.pop("slow")
        return pta.short_run(*arg, slow, **kwarg)

    def pta_tsignals(self, trend=None, asbool=None, trend_reset=None, trade_offset=None, drift=None, offset=None, **kwargs):
        """args : self"""
        # if trend is None:
        #     return self._df
        # else:
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.tsignals(*arg,  **kwarg)

    def pta_ttm_trend(self, length=None, offset=None, **kwargs):
        """args : high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return pd.Series(pta.ttm_trend(*arg, **kwarg).values, name="ttm_trend")

    def pta_vhf(self, length=None, drift=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.vhf(*arg, **kwarg)

    def pta_vortex(self, length=None, drift=None, offset=None, **kwargs):
        """args : high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return pta.vortex(*arg, **kwarg)

    def pta_xsignals(self, xa=None, xb=None, above=None, long=None, asbool=None, trend_reset=None, trade_offset=None, offset=None, **kwargs):
        """args : self"""
        # if signal is None:
        #     return self._df
        # else:
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.xsignals(*arg, **kwarg)

    def pta_alphatrend(
            self,
            src: str = "close",
            length: int = 14, multiplier: int | float = 1,  # noqa
            threshold: int | float = 50, lag: int = 2,  # noqa
            mamode: str = "sma", talib: bool = True,
            offset: int = 0, **kwargs) -> pd.DataFrame:
        """args :open, high, low, close, volume"""
        arg, kwarg = self._get_column_(locals(), *FILED.OHLCV)
        return pta.alphatrend(*arg, **kwarg)

    def pta_ht_trendline(
        self, talib: bool = True,
        prenan: int = 63, offset: int = 0,
        **kwargs
    ) -> pd.Series:
        """args :close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.ht_trendline(*arg, **kwarg)

    def pta_rwi(
        self,
        length: int = 14, mamode: str = "rma", talib: bool = True,
        drift: int = 1, offset: int = 0, **kwargs
    ) -> pd.DataFrame:
        """args :high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return pta.rwi(*arg, **kwarg)

    def pta_trendflex(
        self, length: int = 20,
        smooth: int = 20, alpha: int | float = 0.04,  # noqa
        pi: int | float = 3.14159, sqrt2: int | float = 1.414,  # noqa
        offset: int = 0, **kwargs
    ) -> pd.Series:
        """args :close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.trendflex(*arg, **kwarg)

    def pta_zigzag(
        self,
        legs: int = 10, deviation: int | float = 5, backtest: bool = False,  # noqa
        offset: int = 0, **kwargs
    ) -> pd.DataFrame:
        """args :high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return pta.zigzag(*arg, **kwarg)

    # Utility

    def pta_above(self, b=None, asint=True, offset=None, **kwargs):
        """args : a(self),b"""
        # arg, kwarg = self._get_column_(locals(), *FILED.C)
        kwargs.update(dict(asint=asint, offset=offset))  # noqa
        a = self._get_data_(get_data(kwargs.pop('a', self)))
        b = get_data(b)
        a = try_to_series(a)
        b = try_to_series(b)
        if isinstance(b, (int, float)):
            return pta.above_value(a, b, **kwargs)
        else:
            return pta.above(a, b, **kwargs)

    def pta_below(self,  b=None, asint=True, offset=None, **kwargs):
        """args : a(self),b"""
        # arg, kwarg = self._get_column_(locals(), *FILED.C)
        kwargs.update(dict(asint=asint, offset=offset))  # noqa
        a = self._get_data_(get_data(kwargs.pop('a', self)))
        b = get_data(b)
        a = try_to_series(a)
        b = try_to_series(b)
        if isinstance(b, (int, float)):
            return pta.below_value(a, b, **kwargs)
        else:
            return pta.below(a, b, **kwargs)

    def pta_cross(self, b=None, above=True, asint=True, offset=None, **kwargs):
        """args : a(self),b"""
        # arg, kwarg = self._get_column_(locals(), *FILED.C)
        kwargs.update(dict(above=above, asint=asint, offset=offset))  # noqa
        a = self._get_data_(get_data(kwargs.pop('a', self)))
        if isinstance(a, str):
            _a_frame = get_data(self)
            if len(_a_frame.shape) > 1:
                assert a in list(
                    _a_frame.columns), f"{a}不在列表{list(_a_frame.columns)}中"
                a = _a_frame[a]
            else:
                a = _a_frame
        b = get_data(b)
        a = try_to_series(a)
        b = try_to_series(b)
        if isinstance(b, (int, float)):
            return pta.cross_value(a, float(b), **kwargs)
        else:
            return pta.cross(a, b, **kwargs)

    def pta_cross_up(self, b=None, asint=True, offset=None, **kwargs):
        """args : a(self),b"""
        # arg, kwarg = self._get_column_(locals(), *FILED.C)
        kwargs.update(dict(above=True, asint=asint, offset=offset))  # noqa
        a = self._get_data_(get_data(kwargs.pop('a', self)))
        if isinstance(a, str):
            _a_frame = get_data(self)
            if len(_a_frame.shape) > 1:
                assert a in list(
                    _a_frame.columns), f"{a}不在列表{list(_a_frame.columns)}中"
                a = _a_frame[a]
            else:
                a = _a_frame
        b = get_data(b)
        a = try_to_series(a)
        b = try_to_series(b)
        if isinstance(b, (int, float)):
            return pta.cross_value(a, b, **kwargs)
        else:
            return pta.cross(a, b, **kwargs)

    def pta_cross_down(self, b=None, asint=True, offset=None, **kwargs):
        """args : a(self),b"""
        # arg, kwarg = self._get_column_(locals(), *FILED.C)
        kwargs.update(dict(above=False, asint=asint, offset=offset))  # noqa
        a = self._get_data_(get_data(kwargs.pop('a', self)))
        if isinstance(a, str):
            _a_frame = get_data(self)
            if len(_a_frame.shape) > 1:
                assert a in list(
                    _a_frame.columns), f"{a}不在列表{list(_a_frame.columns)}中"
                a = _a_frame[a]
            else:
                a = _a_frame
        b = get_data(b)
        a = try_to_series(a)
        b = try_to_series(b)
        if isinstance(b, (int, float)):
            return pta.cross_value(a, b, **kwargs)
        else:
            return pta.cross(a, b, **kwargs)

    def pta_signals(
        self, xa: int | float = None, xb: int | float = None,  # noqa
        cross_values: bool = None, xseries: pd.Series = None,  # noqa
        xseries_a: pd.Series = None, xseries_b: pd.Series = None,
        cross_series: bool = None, offset: int = 0  # noqa
    ) -> pd.DataFrame:
        """args :close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.signals(*arg, **kwarg)

    # Volatility

    def pta_aberration(self, length=None, atr_length=None, offset=None, **kwargs):
        """args : high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return pta.aberration(*arg, **kwarg)

    def pta_accbands(self, length=None, c=None, drift=None, mamode=None, offset=None, **kwargs):
        """args : high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return pta.accbands(*arg, **kwarg)

    def pta_atr(self, length=None, mamode=None, talib=None, drift=None, offset=None, **kwargs):
        """args : high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return pta.atr(*arg, **kwarg)

    def pta_bbands(self, length=None, std=None, ddof=0, mamode=None, talib=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.bbands(*arg, **kwarg)

    def pta_donchian(self, lower_length=None, upper_length=None, offset=None, **kwargs):
        """args : high, low"""
        arg, kwarg = self._get_column_(locals(), *FILED.HL)
        return pta.donchian(*arg, **kwarg)

    def pta_hwc(self, na=None, nb=None, nc=None, nd=None, scalar=None, channel_eval=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.hwc(*arg, **kwarg)

    def pta_kc(self, length=None, scalar=None, mamode=None, offset=None, **kwargs):
        """args : high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return pta.kc(*arg, **kwarg)

    def pta_massi(self, fast=None, slow=None, offset=None, **kwargs):
        """args : high, low"""
        arg, kwarg = self._get_column_(locals(), *FILED.HL)
        return pta.massi(*arg, **kwarg)

    def pta_natr(self, length=None, scalar=None, mamode=None, talib=None, drift=None, offset=None, **kwargs):
        """args : high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return pta.natr(*arg, **kwarg)

    def pta_pdist(self, drift=None, offset=None, **kwargs):
        """args : open, high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.OHLC)
        return pta.pdist(*arg, **kwarg)

    def pta_rvi(self, length=None, scalar=None, refined=None, thirds=None, mamode=None, drift=None, offset=None, **kwargs):
        """args : high, low, close"""
        arg, kwarg = self._get_column_(locals(), 'close', 'high', 'low')
        return pta.rvi(*arg, **kwarg)

    def pta_thermo(self, length=None, long=None, short=None, mamode=None, drift=None, offset=None, **kwargs):
        """args : high, low"""
        arg, kwarg = self._get_column_(locals(), *FILED.HL)
        return pta.thermo(*arg, **kwarg)

    def pta_true_range(self, talib=None, drift=None, offset=None, **kwargs):
        """args : high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return pta.true_range(*arg, **kwarg)

    def pta_ui(self, length=None, scalar=None, offset=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pta.ui(*arg, **kwarg)

    def pta_atrts(
        self, length: int = 14,
        ma_length: int = 20, k: int | float = 3,  # noqa
        mamode: str = "ema", talib: bool = True, drift: int = 1,
        offset: int = 0, **kwargs
    ) -> pd.Series:
        """args : high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return pta.atrts(*arg, **kwarg)

    def pta_chandelier_exit(
        self,
        high_length: int = 22, low_length: int = 22,
        atr_length: int = 14, multiplier: int | float = 2.,  # noqa
        mamode: str = "rma", talib: bool = True, use_close: bool = False,
        drift: int = 1, offset: int = 0, **kwargs
    ) -> pd.DataFrame:
        """args : high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return pta.chandelier_exit(*arg, **kwarg)

    # Volume
    def pta_ad(self, open_=None, talib=None, offset=None, **kwargs):
        """args : high, low, close, volume"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLCV)
        return pta.ad(*arg, **kwarg)

    def pta_adosc(self, open_=None, fast=None, slow=None, talib=None, offset=None, **kwargs):
        """args : high, low, close, volume"""
        arg, kwarg = self._get_column_(
            locals(), *FILED.HLCV)
        return pta.adosc(*arg, **kwarg)

    def pta_aobv(self, fast=None, slow=None, max_lookback=None, min_lookback=None, mamode=None, offset=None, **kwargs):
        """args : close, volume"""
        arg, kwarg = self._get_column_(locals(), *FILED.CV)
        return pta.aobv(*arg, **kwarg)

    def pta_cmf(self, open_=None, length=None, offset=None, **kwargs):
        """args : high, low, close, volume"""
        arg, kwarg = self._get_column_(
            locals(), *FILED.HLCV)
        return pta.cmf(*arg, **kwarg)

    def pta_efi(self,  length=None, mamode=None, drift=None, offset=None, **kwargs):
        """args : close, volume"""
        arg, kwarg = self._get_column_(locals(), *FILED.CV)
        return pta.efi(*arg, **kwarg)

    def pta_eom(self, length=None, divisor=None, drift=None, offset=None, **kwargs):
        """args : high, low, close, volume"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLCV)
        return pta.eom(*arg, **kwarg)

    def pta_kvo(self, fast=None, slow=None, length_sig=None, signal=None, mamode=None, drift=None, offset=None, **kwargs):
        """args : high, low, close, volume"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLCV)
        return pta.kvo(*arg, **kwarg)

    def pta_mfi(self, length=None, talib=None, drift=None, offset=None, **kwargs):
        """args : high, low, close, volume"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLCV)
        return pta.mfi(*arg, **kwarg)

    def pta_nvi(self, length=None, initial=None, offset=None, **kwargs):
        """args : close, volume"""
        arg, kwarg = self._get_column_(locals(), *FILED.CV)
        return pta.nvi(*arg, **kwarg)

    def pta_obv(self, talib=None, offset=None, **kwargs):
        """args : close, volume"""
        arg, kwarg = self._get_column_(locals(), *FILED.CV)
        return pta.obv(*arg, **kwarg)

    def pta_pvi(self, length=None, initial=None, offset=None, **kwargs):
        """args : close, volume"""
        arg, kwarg = self._get_column_(locals(), *FILED.CV)
        return pta.pvi(*arg, **kwarg)

    def pta_pvol(self, offset=None, **kwargs):
        """args : close, volume"""
        arg, kwarg = self._get_column_(locals(), *FILED.CV)
        return pta.pvol(*arg, **kwarg)

    def pta_pvr(self, **kwargs):
        """args : close, volume"""
        arg, _ = self._get_column_(locals(), *FILED.CV)
        return pta.pvr(*arg)

    def pta_pvt(self, drift=None, offset=None, **kwargs):
        """args : close, volume"""
        arg, kwarg = self._get_column_(locals(), *FILED.CV)
        return pta.pvt(*arg, **kwarg)

    def pta_vp(self, width=None, **kwargs):
        """Volume Profile - 自定义实现修复pandas_ta的array_split问题
        args : close, volume"""
        arg, kwarg = self._get_column_(locals(), *FILED.CV)
        return pta.vp(*arg, **kwarg)

    def pta_tsv(
        self,
        length: int = 18, signal: int = 10,
        mamode: str = "sma", drift: int = 1,
        offset: int = 0, **kwargs
    ) -> pd.DataFrame:
        """args : close, volume"""
        arg, kwarg = self._get_column_(locals(), *FILED.CV)
        return pta.tsv(*arg, **kwarg)

    def pta_vhm(
        self, length: int = 610, std_length=610,
        mamode: str = "sma", offset: int = 0, **kwargs
    ) -> pd.Series:
        """args : volume"""
        arg, kwarg = self._get_column_(locals(), *FILED.V)
        return pta.vhm(*arg, **kwarg)

    def pta_vwap(
        self,
        anchor: str = "D", bands: list = [],  # noqa
        offset: int = 0, **kwargs
    ) -> pd.Series:
        """args : high, low, close, volume"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLCV)
        # 设置datetime索引以满足pandas_ta.vwap的要求
        datetime = self._df.datetime
        for i in range(len(arg)):
            arg[i].index = datetime
        # 从kwarg中移除可能的重复参数
        kwarg.pop('anchor', None)
        kwarg.pop('bands', None)
        kwarg.pop('offset', None)
        return pta.vwap(*arg, anchor=anchor, bands=bands, offset=offset, **kwarg)

    # TALIB
    # Cycle Indicator Functions
    def talib(cls) -> Talib:
        ...

    def talib_HT_DCPERIOD(self, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().HT_DCPERIOD(*arg)

    def talib_HT_DCPHASE(self, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().HT_DCPHASE(*arg)

    def talib_HT_PHASOR(self, **kwargs):
        """args:close
        lines=inphase, quadrature"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pd.concat(self.talib().HT_PHASOR(*arg), axis=1)

    def talib_HT_SINE(self, **kwargs):
        """args:close
        lines=sine, leadsine"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pd.concat(self.talib().HT_SINE(*arg), axis=1)

    def talib_HT_TRENDMODE(self, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().HT_TRENDMODE(*arg)

    # TALIB
    # Math Operator Functions
    def talib_ADD(self, b=None, **kwargs):
        """args:high,low"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().ADD(*arg, b)

    def talib_DIV(self, b=None, **kwargs):
        """args:high,low"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().DIV(*arg, b)

    def talib_MAX(self, timeperiod=30, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().MAX(*arg, timeperiod=timeperiod)

    def talib_MAXINDEX(self, timeperiod=30, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().MAXINDEX(*arg, timeperiod=timeperiod)

    def talib_MIN(self, timeperiod=30, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().MIN(*arg, timeperiod=timeperiod)

    def talib_MININDEX(self, timeperiod=30, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().MININDEX(*arg, timeperiod=timeperiod)

    def talib_MINMAX(self, timeperiod=30, **kwargs):
        """args:close
        lines:min , max"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pd.concat(self.talib().MINMAX(*arg, timeperiod=timeperiod), axis=1)

    def talib_MINMAXINDEX(self, timeperiod=30, **kwargs):
        """args:close
        lines:minidx , maxidx"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pd.concat(self.talib().MINMAXINDEX(*arg, timeperiod=timeperiod), axis=1)

    def talib_MULT(self, b=None, **kwargs):
        """args:high,low"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().MULT(*arg, b)

    def talib_SUB(self, b=None, **kwargs):
        """args:high,low"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().SUB(*arg, b)

    def talib_SUM(self, timeperiod=30, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().SUM(*arg, timeperiod=timeperiod)

    # TALIB
    # Math Transform Functions
    def talib_ACOS(self, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().ACOS(*arg)

    def talib_ASIN(self, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().ASIN(*arg)

    def talib_ATAN(self, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().ATAN(*arg)

    def talib_CEIL(self, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().CEIL(*arg)

    def talib_COS(self, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().COS(*arg)

    def talib_COSH(self, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().COSH(*arg)

    def talib_EXP(self, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().EXP(*arg)

    def talib_FLOOR(self, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().FLOOR(*arg)

    def talib_LN(self, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().LN(*arg)

    def talib_LOG10(self, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().LOG10(*arg)

    def talib_SIN(self, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().LOG10(*arg)

    def talib_SINH(self, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().SINH(*arg)

    def talib_SQRT(self, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().SQRT(*arg)

    def talib_TAN(self, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().TAN(*arg)

    def talib_TANH(self, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().TANH(*arg)

    # TALIB
    # Momentum Indicator Functions
    def talib_ADX(self, timeperiod=14, **kwargs):
        """args:high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return self.talib().ADX(*arg, timeperiod=timeperiod)

    def talib_ADXR(self, timeperiod=14, **kwargs):
        """args:high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return self.talib().ADXR(*arg, timeperiod=timeperiod)

    def talib_APO(self, fastperiod=12, slowperiod=26, matype=0, **kwargs):
        """args: close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().APO(*arg, fastperiod=fastperiod, slowperiod=slowperiod, matype=matype)

    def talib_AROON(self, timeperiod=14, **kwargs):
        """args:high, low
        lines:aroondown, aroonup"""
        arg, kwarg = self._get_column_(locals(), *FILED.HL)
        return pd.concat(self.talib().AROON(*arg, timeperiod=timeperiod), axis=1)

    def talib_AROONOSC(self, timeperiod=14, **kwargs):
        """args:high, low"""
        arg, kwarg = self._get_column_(locals(), *FILED.HL)
        return self.talib().AROONOSC(*arg, timeperiod=timeperiod)

    def talib_BOP(self, **kwargs):
        """args:open,high, low,close"""
        arg, kwarg = self._get_column_(locals(), *FILED.OHLC)
        return self.talib().BOP(*arg)

    def talib_CCI(self, timeperiod=14, **kwargs):
        """args:high, low,close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return self.talib().CCI(*arg, timeperiod=timeperiod)

    def talib_CMO(self, timeperiod=14, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().CMO(*arg, timeperiod=timeperiod)

    def talib_DX(self, timeperiod=14, **kwargs):
        """args:high, low,close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return self.talib().DX(*arg, timeperiod=timeperiod)

    def talib_MACD(self, fastperiod=12, slowperiod=26, signalperiod=9, **kwargs):
        """args:close
        lines:dif, dem, histogram"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pd.concat(self.talib().MACD(*arg, fastperiod=fastperiod, slowperiod=slowperiod, signalperiod=signalperiod), axis=1)

    def talib_MACDEXT(self, fastperiod=12, fastmatype=0, slowperiod=26, slowmatype=0, signalperiod=9, signalmatype=0, **kwargs):
        """args:close
        lines:dif, dem, histogram"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pd.concat(self.talib().MACDEXT(*arg, fastperiod=fastperiod, fastmatype=fastmatype, slowperiod=slowperiod, slowmatype=slowmatype, signalperiod=signalperiod, signalmatype=signalmatype), axis=1)

    def talib_MACDFIX(self, signalperiod=9, **kwargs):
        """args:close
        lines:dif, dem, histogram"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pd.concat(self.talib().MACDFIX(*arg, signalperiod), axis=1)

    def talib_MFI(self, timeperiod=14, **kwargs):
        """args:high, low,close,volume"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLCV)
        return self.talib().MFI(*arg, timeperiod=timeperiod)

    def talib_MINUS_DI(self, timeperiod=14, **kwargs):
        """args:high, low,close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return self.talib().MINUS_DI(*arg, timeperiod=timeperiod)

    def talib_MINUS_DM(self, timeperiod=14, **kwargs):
        """args:high, low"""
        arg, kwarg = self._get_column_(locals(), *FILED.HL)
        return self.talib().MINUS_DM(*arg, timeperiod=timeperiod)

    def talib_MOM(self, timeperiod=10, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().MOM(*arg, timeperiod=timeperiod)

    def talib_PLUS_DI(self, timeperiod=14, **kwargs):
        """args:high, low,close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return self.talib().PLUS_DI(*arg, timeperiod=timeperiod)

    def talib_PLUS_DM(self, timeperiod=14, **kwargs):
        """args:high, low"""
        arg, kwarg = self._get_column_(locals(), *FILED.HL)
        return self.talib().PLUS_DM(*arg, timeperiod=timeperiod)

    def talib_PPO(self, fastperiod=12, slowperiod=26, matype=0, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().PPO(*arg, fastperiod=fastperiod, slowperiod=slowperiod, matype=matype)

    def talib_ROC(self, timeperiod=10, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().ROC(*arg, timeperiod=timeperiod)

    def talib_ROCP(self, timeperiod=10, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().ROCP(*arg, timeperiod=timeperiod)

    def talib_ROCR(self, timeperiod=10, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().ROCR(*arg, timeperiod=timeperiod)

    def talib_ROCR100(self, timeperiod=10, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().ROCR100(*arg, timeperiod=timeperiod)

    def talib_RSI(self, timeperiod=14, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().RSI(*arg, timeperiod=timeperiod)

    def talib_STOCH(self, fastk_period=5, slowk_period=3, slowk_matype=0, slowd_period=3, slowd_matype=0, **kwargs):
        """args:high, low,close
        lines:slowk, slowd """
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return pd.concat(self.talib().STOCH(*arg, fastk_period=fastk_period, slowk_period=slowk_period, slowk_matype=slowk_matype, slowd_period=slowd_period, slowd_matype=slowd_matype), axis=1)

    def talib_STOCHF(self, fastk_period=5, fastd_period=3, fastd_matype=0, **kwargs):
        """args:high, low,close
        lines:fastk, fastd """
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return pd.concat(self.talib().STOCHF(*arg, fastk_period=fastk_period, fastd_period=fastd_period, fastd_matype=fastd_matype), axis=1)

    def talib_STOCHRSI(self, timeperiod=14, fastk_period=5, fastd_period=3, fastd_matype=0, **kwargs):
        """args:close
        lines:fastk, fastd """
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pd.concat(self.talib().STOCHRSI(*arg, timeperiod=timeperiod, fastk_period=fastk_period, fastd_period=fastd_period, fastd_matype=fastd_matype), axis=1)

    def talib_TRIX(self, timeperiod=30, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().TRIX(*arg, timeperiod=timeperiod)

    def talib_ULTOSC(self, timeperiod1=7, timeperiod2=14, timeperiod3=28, **kwargs):
        """args:high, low,close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return self.talib().ULTOSC(*arg, timeperiod1=timeperiod1, timeperiod2=timeperiod2, timeperiod3=timeperiod3)

    def talib_WILLR(self, timeperiod=14, **kwargs):
        """args:high, low,close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return self.talib().WILLR(*arg, timeperiod=timeperiod)

    # Overlap Studies Functions
    def talib_BBANDS(self, timeperiod=5, nbdevup=2, nbdevdn=2, matype=0, **kwargs):
        """args:close
        lines:upperband, middleband, lowerband"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return pd.concat(self.talib().BBANDS(*arg, timeperiod=timeperiod, nbdevup=nbdevup, nbdevdn=nbdevdn, matype=matype), axis=1)

    def talib_DEMA(self, timeperiod=30, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().DEMA(*arg, timeperiod=timeperiod)

    def talib_EMA(self, timeperiod=30, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().EMA(*arg, timeperiod=timeperiod)

    def talib_HT_TRENDLINE(self, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().HT_TRENDLINE(*arg)

    def talib_KAMA(self, timeperiod=30, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().KAMA(*arg, timeperiod=timeperiod)

    def talib_MA(self, timeperiod=30, matype=0, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().MA(*arg, timeperiod=timeperiod, matype=matype)

    def talib_MAMA(self, fastlimit=0.06185, slowlimit=0.6185, **kwargs):
        """args:close
        lines:mama, fama"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().MAMA(*arg, fastlimit=fastlimit, slowlimit=slowlimit)

    def talib_MAVP(self, periods=14., minperiod=2, maxperiod=30, matype=0, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        # 处理periods参数
        size = arg[0].size
        if periods is None:
            # 默认使用周期14
            periods_array = np.full(size, 14.0)
        elif isinstance(periods, (int, float)):
            # 标量值转换为数组
            periods_array = np.full(size, float(periods))
        elif hasattr(periods, 'values'):
            # Pandas Series或IndSeries
            periods_array = periods.values if len(
                periods) == size else np.full(size, float(periods.mean()))
        elif isinstance(periods, (list, np.ndarray)):
            # 列表或numpy数组
            periods_array = np.asarray(periods, dtype=np.float64)
            if len(periods_array) != size:
                # 长度不匹配，使用平均值填充
                avg_period = float(np.nanmean(periods_array))
                periods_array = np.full(size, avg_period)
        else:
            raise TypeError(f"不支持的periods类型: {type(periods)}")

        # 确保周期在[minperiod, maxperiod]范围内
        periods_array = np.clip(periods_array, minperiod, maxperiod)
        arg.append(periods_array)
        return self.talib().MAVP(*arg, minperiod=minperiod, maxperiod=maxperiod, matype=matype)

    def talib_MIDPOINT(self, timeperiod=14, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().MIDPOINT(*arg, timeperiod=timeperiod)

    def talib_MIDPRICE(self, timeperiod=14, **kwargs):
        """args:high, low,"""
        arg, kwarg = self._get_column_(locals(), *FILED.HL)
        return self.talib().MIDPRICE(*arg, timeperiod=timeperiod)

    def talib_SAR(self, acceleration=0, maximum=0, **kwargs):
        """args:high, low,"""
        arg, kwarg = self._get_column_(locals(), *FILED.HL)
        return self.talib().SAR(*arg, acceleration=acceleration, maximum=maximum)

    def talib_SAREXT(self, startvalue=0, offsetonreverse=0, accelerationinitlong=0, accelerationlong=0, accelerationmaxlong=0, accelerationinitshort=0, accelerationshort=0, accelerationmaxshort=0, **kwargs):
        """args:high, low,"""
        arg, kwarg = self._get_column_(locals(), *FILED.HL)
        return self.talib().SAREXT(*arg, startvalue=startvalue, offsetonreverse=offsetonreverse, accelerationinitlong=accelerationinitlong, accelerationlong=accelerationlong, accelerationmaxlong=accelerationmaxlong,
                                   accelerationinitshort=accelerationinitshort, accelerationshort=accelerationshort, accelerationmaxshort=accelerationmaxshort)

    def talib_SMA(self, timeperiod=30, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().SMA(*arg, timeperiod=timeperiod)

    def talib_T3(self, timeperiod=5, vfactor=0, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().T3(*arg, timeperiod=timeperiod, vfactor=vfactor)

    def talib_TEMA(self, timeperiod=30, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().TEMA(*arg, timeperiod=timeperiod)

    def talib_TRIMA(self, timeperiod=30, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().TRIMA(*arg, timeperiod=timeperiod)

    def talib_WMA(self, timeperiod=30, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().WMA(*arg, timeperiod=timeperiod)

    # Pattern Recognition Functions 形态识别
    def talib_PatternRecognition(self, name="CDL2CROWS", penetration=0, **kwargs):
        """args:open, high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.OHLC)
        ls = ["CDLDARKCLOUDCOVER", "CDLABANDONEDBABY", "CDLEVENINGDOJISTAR",
              "CDLEVENINGSTAR", "CDLMATHOLD", "CDLMORNINGDOJISTAR", "CDLMORNINGSTAR"]
        indfunc: Callable = getattr(self.talib(), name)
        return indfunc(*arg) if name not in ls else indfunc(*arg, penetration=penetration)

    # Price Transform Functions
    def talib_AVGPRICE(self, **kwargs):
        """args:open, high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.OHLC)
        return self.talib().AVGPRICE(*arg)

    def talib_MEDPRICE(self, **kwargs):
        """args:high, low,"""
        arg, kwarg = self._get_column_(locals(), *FILED.HL)
        return self.talib().MEDPRICE(*arg)

    def talib_TYPPRICE(self, **kwargs):
        """args:high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return self.talib().TYPPRICE(*arg)

    def talib_WCLPRICE(self, **kwargs):
        """args:high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return self.talib().WCLPRICE(*arg)

    # Statistic Functions 统计学指标
    def talib_BETA(self, timeperiod=5, **kwargs):
        """args:high, low"""
        arg, kwarg = self._get_column_(locals(), *FILED.HL)
        return self.talib().BETA(*arg, timeperiod=timeperiod)

    def talib_CORREL(self, timeperiod=30, **kwargs):
        """args:high, low"""
        arg, kwarg = self._get_column_(locals(), *FILED.HL)
        return self.talib().CORREL(*arg, timeperiod=timeperiod)

    def talib_LINEARREG(self, timeperiod=14, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().LINEARREG(*arg, timeperiod=timeperiod)

    def talib_LINEARREG_ANGLE(self, timeperiod=14, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().LINEARREG_ANGLE(*arg, timeperiod=timeperiod)

    def talib_LINEARREG_INTERCEPT(self, timeperiod=14, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().LINEARREG_INTERCEPT(*arg, timeperiod=timeperiod)

    def talib_LINEARREG_SLOPE(self, timeperiod=14, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().LINEARREG_SLOPE(*arg, timeperiod=timeperiod)

    def talib_STDDEV(self, timeperiod=5, nbdev=1, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().STDDEV(*arg, timeperiod=timeperiod, nbdev=nbdev)

    def talib_TSF(self, timeperiod=14, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().TSF(*arg, timeperiod=timeperiod)

    def talib_VAR(self, timeperiod=5, nbdev=1, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return self.talib().VAR(*arg, timeperiod=timeperiod, nbdev=nbdev)

    # Volatility Indicator Functions 波动率指标函数
    def talib_ATR(self, timeperiod=14, **kwargs):
        """args:high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return self.talib().ATR(*arg, timeperiod=timeperiod)

    def talib_NATR(self, timeperiod=14, **kwargs):
        """args:high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return self.talib().NATR(*arg, timeperiod=timeperiod)

    def talib_TRANGE(self, **kwargs):
        """args:high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return self.talib().TRANGE(*arg)

    # Volume Indicators 成交量指标
    def talib_AD(self, **kwargs):
        """args:high, low, close, volume"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLCV)
        return self.talib().AD(*arg)

    def talib_ADOSC(self, fastperiod=3, slowperiod=10, **kwargs):
        """args:high, low, close, volume"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLCV)
        return self.talib().ADOSC(*arg, fastperiod=fastperiod, slowperiod=slowperiod)

    def talib_OBV(self, **kwargs):
        """args:close, volume"""
        arg, kwarg = self._get_column_(locals(), *FILED.CV)
        return self.talib().OBV(*arg)

    # tulipy指标
    # https://tulipindicators.org/list
    # https://github.com/TulipCharts/tulipy
    # def tulipy(self) -> tulipy:
    #     ...
    def tulipy(cls) -> tulipy:
        ...

    def ti_abs(self, **kwargs):
        """Vector Absolute Value
        args:close"""
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        return pad_array_to_match(self.tulipy().abs(*arg), self.length)

    def ti_acos(self, **kwargs):
        """Vector Arccosine
        args:close"""
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        return pad_array_to_match(self.tulipy().acos(*arg), self.length)

    def ti_ad(self, **kwargs):
        """Accumulation/Distribution Line
        args:high, low, close, volume"""
        arg, kwarg = self._ti_get_data(locals(), *FILED.HLCV)
        return pad_array_to_match(self.tulipy().ad(*arg), self.length)

    def ti_add(self, series=None, **kwargs):
        """Vector Addition
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        if hasattr(series, "values"):
            series = series.values.astype(np.float64)
        if not ((isinstance(series, np.ndarray) and self.length == len(series)) or
                isinstance(series, (float, int))):
            return self
        arg.append(series)
        return pad_array_to_match(self.tulipy().add(*arg), self.length)

    def ti_adosc(self, short_period=10, long_period=10, **kwargs):
        """
        Accumulation/Distribution Oscillator
        args:high, low, close, volume
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.HLCV)
        arg.extend([short_period, long_period])
        return pad_array_to_match(self.tulipy().adosc(*arg), self.length)

    def ti_adx(self, period=10, **kwargs):
        """
        Average Directional Movement Index
        args:high, low, close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.HLC)
        arg.append(period)
        return pad_array_to_match(self.tulipy().adx(*arg), self.length)

    def ti_adxr(self, period=10, **kwargs):
        """
        Average Directional Movement Rating
        args:high, low, close"""
        arg, kwarg = self._ti_get_data(locals(), *FILED.HLC)
        arg.append(period)
        return pad_array_to_match(self.tulipy().adxr(*arg), self.length)

    def ti_ao(self, **kwargs):
        """
        Awesome Oscillator
        args:high, low"""
        arg, kwarg = self._ti_get_data(locals(), *FILED.HL)
        return pad_array_to_match(self.tulipy().ao(*arg), self.length)

    def ti_apo(self, short_period=12, long_period=26, **kwargs):
        """
        Absolute Price Oscillator
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        arg.extend([short_period, long_period])
        return pad_array_to_match(self.tulipy().apo(*arg), self.length)

    def ti_aroon(self, period=10, **kwargs):
        """
        Aroon
        args:high, low
        return:2 lines
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.HL)
        arg.append(period)
        return pad_array_to_match(self.tulipy().aroon(*arg), self.length)

    def ti_aroonosc(self, period=10, **kwargs):
        """
        Aroon Oscillator
        args:high, low
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.HL)
        arg.append(period)
        return pad_array_to_match(self.tulipy().aroonosc(*arg), self.length)

    def ti_asin(self, **kwargs):
        """
        Vector Arcsine
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        return pad_array_to_match(self.tulipy().asin(*arg), self.length)

    def ti_atan(self, **kwargs):
        """
        Vector Arctangent
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        return pad_array_to_match(self.tulipy().atan(*arg), self.length)

    def ti_atr(self, period=10, **kwargs):
        """
        Average True Range
        args:high, low, close"""
        arg, kwarg = self._ti_get_data(locals(), *FILED.HLC)
        arg.append(period)
        return pad_array_to_match(self.tulipy().atr(*arg), self.length)

    def ti_avgprice(self, **kwargs):
        """
        Average Price
        args:open, high, low, close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.OHLC)
        return pad_array_to_match(self.tulipy().avgprice(*arg), self.length)

    def ti_bbands(self, period=10, stddev=1., **kwargs):
        """
        Bollinger Bands
        args:close
        return:3 lines
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        arg.extend([period, stddev])
        return pad_array_to_match(self.tulipy().bbands(*arg), self.length)

    def ti_bop(self, **kwargs):
        """
        Balance of Power
        args:open, high, low, close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.OHLC)
        return pad_array_to_match(self.tulipy().bop(*arg), self.length)

    def ti_cci(self, period=10, **kwargs):
        """
        Commodity Channel Index
        args:high, low, close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.HLC)
        arg.append(period)
        return pad_array_to_match(self.tulipy().cci(*arg), self.length)

    def ti_ceil(self, **kwargs):
        """
        Vector Ceiling
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        return pad_array_to_match(self.tulipy().ceil(*arg), self.length)

    def ti_cmo(self, period=10, **kwargs):
        """
        Chande Momentum Oscillator
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        arg.append(period)
        return pad_array_to_match(self.tulipy().cmo(*arg), self.length)

    def ti_cos(self, **kwargs):
        """
        Vector Cosine
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        return pad_array_to_match(self.tulipy().cos(*arg), self.length)

    def ti_cosh(self, **kwargs):
        """
        Vector Hyperbolic Cosine
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        return pad_array_to_match(self.tulipy().cosh(*arg), self.length)

    def ti_crossany(self, series=None, **kwargs):
        """
        Crossany
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        if hasattr(series, "values"):
            series = series.values.astype(np.float64)
        if not ((isinstance(series, np.ndarray) and self.length == len(series)) or
                isinstance(series, (float, int))):
            return self
        arg.append(series)
        return pad_array_to_match(self.tulipy().crossany(*arg), self.length)

    def ti_crossover(self, series=None, **kwargs):
        """
        Crossover
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        if hasattr(series, "values"):
            series = series.values.astype(np.float64)
        if not ((isinstance(series, np.ndarray) and self.length == len(series)) or
                isinstance(series, (float, int))):
            return self
        arg.append(series)
        return pad_array_to_match(self.tulipy().crossover(*arg), self.length)

    def ti_cvi(self, period=10, **kwargs):
        """
        Chaikins Volatility
        args:high, low
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.HL)
        arg.append(period)
        return pad_array_to_match(self.tulipy().cvi(*arg), self.length)

    def ti_decay(self, period=10, **kwargs):
        """
        Linear Decay
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        arg.append(period)
        return pad_array_to_match(self.tulipy().decay(*arg), self.length)

    def ti_dema(self, period=10, **kwargs):
        """
        Double Exponential Moving Average
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        arg.append(period)
        return pad_array_to_match(self.tulipy().dema(*arg), self.length)

    def ti_di(self, period=10, **kwargs):
        """
        Directional Indicator
        args:high, low, close
        return:2 lines
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.HLC)
        arg.append(period)
        return pad_array_to_match(self.tulipy().di(*arg), self.length)

    def ti_div(self, series=None, **kwargs):
        """
        Vector Division
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        if hasattr(series, "values"):
            series = series.values.astype(np.float64)
        if not ((isinstance(series, np.ndarray) and self.length == len(series)) or
                isinstance(series, (float, int))):
            return self
        arg.append(series)
        return pad_array_to_match(self.tulipy().div(*arg), self.length)

    def ti_dm(self, period=10, **kwargs):
        """
        Directional Movement
        args:high, low
        return:2 lines
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.HL)
        arg.append(period)
        return pad_array_to_match(self.tulipy().dm(*arg), self.length)

    def ti_dpo(self, period=10, **kwargs):
        """
        Detrended Price Oscillator
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        arg.append(period)
        return pad_array_to_match(self.tulipy().dpo(*arg), self.length)

    def ti_dx(self, period=10, **kwargs):
        """
        Directional Movement Index
        args:high, low, close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.HLC)
        arg.append(period)
        return pad_array_to_match(self.tulipy().dx(*arg), self.length)

    def ti_edecay(self, period=10, **kwargs):
        """
        Exponential Decay
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        arg.append(period)
        return pad_array_to_match(self.tulipy().edecay(*arg), self.length)

    def ti_ema(self, period=10, **kwargs):
        """
        Exponential Moving Average
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        arg.append(period)
        return pad_array_to_match(self.tulipy().ema(*arg), self.length)

    def ti_emv(self, **kwargs):
        """
        Ease of Movement
        args:high, low, volume
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.HLV)
        return pad_array_to_match(self.tulipy().emv(*arg), self.length)

    def ti_exp(self, **kwargs):
        """
        Vector Exponential
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        return pad_array_to_match(self.tulipy().exp(*arg), self.length)

    def ti_fisher(self, period=10, **kwargs):
        """
        Fisher Transform
        args:high, low
        return:2 lines
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.HL)
        arg.append(period)
        return pad_array_to_match(self.tulipy().fisher(*arg), self.length)

    def ti_floor(self, **kwargs):
        """
        Vector Floor
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        return pad_array_to_match(self.tulipy().floor(*arg), self.length)

    def ti_fosc(self, period=10, **kwargs):
        """
        Forecast Oscillator
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        arg.append(period)
        return pad_array_to_match(self.tulipy().fosc(*arg), self.length)

    def ti_hma(self, period=10, **kwargs):
        """
        Hull Moving Average
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        arg.append(period)
        return pad_array_to_match(self.tulipy().hma(*arg), self.length)

    def ti_kama(self, period=10, **kwargs):
        """
        Kaufman Adaptive Moving Average
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        arg.append(period)
        return pad_array_to_match(self.tulipy().kama(*arg), self.length)

    def ti_kvo(self, short_period=10, long_period=10, **kwargs):
        """
        Klinger Volume Oscillator
        args:high, low, close, volume
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.HLCV)
        arg.extend([short_period, long_period])
        return pad_array_to_match(self.tulipy().kvo(*arg), self.length)

    def ti_lag(self, period=10, **kwargs):
        """
        Lag
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        arg.append(period)
        return pad_array_to_match(self.tulipy().lag(*arg), self.length)

    def ti_linreg(self, period=10, **kwargs):
        """
        Linear Regression
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        arg.append(period)
        return pad_array_to_match(self.tulipy().linreg(*arg), self.length)

    def ti_linregintercept(self, period=10, **kwargs):
        """
        Linear Regression Intercept
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        arg.append(period)
        return pad_array_to_match(self.tulipy().linregintercept(*arg), self.length)

    def ti_linregslope(self, period=10, **kwargs):
        """
        Linear Regression Slope
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        arg.append(period)
        return pad_array_to_match(self.tulipy().linregslope(*arg), self.length)

    def ti_ln(self, **kwargs):
        """
        Vector Natural Log
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        return pad_array_to_match(self.tulipy().ln(*arg), self.length)

    def ti_log10(self, **kwargs):
        """
        Vector Base-10 Log
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        return pad_array_to_match(self.tulipy().log10(*arg), self.length)

    def ti_macd(self, short_period=12, long_period=26, signal_period=9, **kwargs):
        """
        Moving Average Convergence/Divergence
        args:close
        return:3 lines
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        arg.extend([short_period, long_period, signal_period])
        return pad_array_to_match(self.tulipy().macd(*arg), self.length)

    def ti_marketfi(self, **kwargs):
        """
        Market Facilitation Index
        args:high, low, volume"""
        arg, kwarg = self._ti_get_data(locals(), *FILED.HLC)
        return pad_array_to_match(self.tulipy().marketfi(*arg), self.length)

    def ti_mass(self, period=10, **kwargs):
        """
        Mass Index
        args:high, low
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.HL)
        arg.append(period)
        return pad_array_to_match(self.tulipy().mass(*arg), self.length)

    def ti_max(self, period=10, **kwargs):
        """
        Maximum In Period
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        arg.append(period)
        return pad_array_to_match(self.tulipy().max(*arg), self.length)

    def ti_md(self, period=10, **kwargs):
        """
        Mean Deviation Over Period
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        arg.append(period)
        return pad_array_to_match(self.tulipy().md(*arg), self.length)

    def ti_medprice(self, **kwargs):
        """
        Median Price
        args:high, low
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.HL)
        return pad_array_to_match(self.tulipy().medprice(*arg), self.length)

    def ti_mfi(self, period=10, **kwargs):
        """
        Money Flow Index
        args:high, low, close, volume
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.HLCV)
        arg.append(period)
        return pad_array_to_match(self.tulipy().mfi(*arg), self.length)

    def ti_min(self, period=10, **kwargs):
        """
        Minimum In Period
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        arg.append(period)
        return pad_array_to_match(self.tulipy().min(*arg), self.length)

    def ti_mom(self, period=10, **kwargs):
        """
        Momentum
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        arg.append(period)
        return pad_array_to_match(self.tulipy().mom(*arg), self.length)

    def ti_msw(self, period=10, **kwargs):
        """
        Mesa Sine Wave
        args:close
        return:2 lines
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        arg.append(period)
        return pad_array_to_match(self.tulipy().msw(*arg), self.length)

    def ti_mul(self, series=None, **kwargs):
        """
        Vector Multiplication
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        if hasattr(series, "values"):
            series = series.values.astype(np.float64)
        if not ((isinstance(series, np.ndarray) and self.length == len(series)) or
                isinstance(series, (float, int))):
            return self
        arg.append(series)
        return pad_array_to_match(self.tulipy().mul(*arg), self.length)

    def ti_natr(self, period=10, **kwargs):
        """
        Normalized Average True Range
        args:high, low, close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.HLC)
        arg.append(period)
        return pad_array_to_match(self.tulipy().natr(*arg), self.length)

    def ti_nvi(self, **kwargs):
        """
        Negative Volume Index
        args:close, volume
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.CV)
        return pad_array_to_match(self.tulipy().nvi(*arg), self.length)

    def ti_obv(self, **kwargs):
        """
        On Balance Volume
        args:close, volume
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.CV)
        return pad_array_to_match(self.tulipy().obv(*arg), self.length)

    def ti_ppo(self, short_period=10, long_period=10, **kwargs):
        """
        Percentage Price Oscillator
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        arg.extend([short_period, long_period])
        return pad_array_to_match(self.tulipy().ppo(*arg), self.length)

    def ti_psar(self, acceleration_factor_step=0.06185, acceleration_factor_maximum=0.6185, **kwargs):
        """
        Parabolic SAR
        args:high, low
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.HL)
        arg.extend([acceleration_factor_step, acceleration_factor_maximum])
        return pad_array_to_match(self.tulipy().psar(*arg), self.length)

    def ti_qstick(self, period=10, **kwargs):
        """
        Qstick
        args:open, close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.OC)
        arg.append(period)
        return pad_array_to_match(self.tulipy().qstick(*arg), self.length)

    def ti_roc(self, period=10, **kwargs):
        """
        Rate of Change
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        arg.append(period)
        return pad_array_to_match(self.tulipy().roc(*arg), self.length)

    def ti_rocr(self, period=10, **kwargs):
        """
        Rate of Change Ratio
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        arg.append(period)
        return pad_array_to_match(self.tulipy().rocr(*arg), self.length)

    def ti_round(self, **kwargs):
        """
        Vector Round
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        return pad_array_to_match(self.tulipy().round(*arg), self.length)

    def ti_rsi(self, period=10, **kwargs):
        """
        Relative Strength Index
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        arg.append(period)
        return pad_array_to_match(self.tulipy().rsi(*arg), self.length)

    def ti_sin(self, **kwargs):
        """
        Vector Sine
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        return pad_array_to_match(self.tulipy().sin(*arg), self.length)

    def ti_sinh(self, **kwargs):
        """
        Vector Hyperbolic Sine
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        return pad_array_to_match(self.tulipy().sinh(*arg), self.length)

    def ti_sma(self, period=10, **kwargs):
        """
        Simple Moving Average
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        arg.append(period)
        return pad_array_to_match(self.tulipy().sma(*arg), self.length)

    def ti_sqrt(self, **kwargs):
        """
        Vector Square Root
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        return pad_array_to_match(self.tulipy().sqrt(*arg), self.length)

    def ti_stddev(self, period=10, **kwargs):
        """
        Standard Deviation Over Period
        args:close"""
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        arg.append(period)
        return pad_array_to_match(self.tulipy().stddev(*arg), self.length)

    def ti_stderr(self, period=10, **kwargs):
        """
        Standard Error Over Period
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        arg.append(period)
        return pad_array_to_match(self.tulipy().stderr(*arg), self.length)

    def ti_stoch(self, pct_k_period=3, pct_k_slowing_period=6, pct_d_period=3, **kwargs):
        """
        Stochastic Oscillator
        args:high, low, close
        retrun:2 lines
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.HLC)
        arg.extend([pct_k_period, pct_k_slowing_period, pct_d_period])
        return pad_array_to_match(self.tulipy().stoch(*arg), self.length)

    def ti_stochrsi(self, period=10, **kwargs):
        """
        Stochastic RSI
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        arg.append(period)
        return pad_array_to_match(self.tulipy().stochrsi(*arg), self.length)

    def ti_sub(self, series=None, **kwargs):
        """
        Vector Subtraction
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        if hasattr(series, "values"):
            series = series.values.astype(np.float64)
        if not ((isinstance(series, np.ndarray) and self.length == len(series)) or
                isinstance(series, (float, int))):
            return self
        arg.append(series)
        return pad_array_to_match(self.tulipy().sub(*arg), self.length)

    def ti_sum(self, period=10, **kwargs):
        """
        Sum Over Period
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        arg.append(period)
        return pad_array_to_match(self.tulipy().sum(*arg), self.length)

    def ti_tan(self, **kwargs):
        """
        Vector Tangent
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        return pad_array_to_match(self.tulipy().tan(*arg), self.length)

    def ti_tanh(self, **kwargs):
        """
        Vector Hyperbolic Tangent
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        return pad_array_to_match(self.tulipy().tanh(*arg), self.length)

    def ti_tema(self, period=10, **kwargs):
        """
        Triple Exponential Moving Average
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        arg.append(period)
        return pad_array_to_match(self.tulipy().tema(*arg), self.length)

    def ti_todeg(self, **kwargs):
        """
        Vector Degree Conversion
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        return pad_array_to_match(self.tulipy().todeg(*arg), self.length)

    def ti_torad(self, **kwargs):
        """
        Vector Radian Conversion
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        return pad_array_to_match(self.tulipy().torad(*arg), self.length)

    def ti_tr(self, **kwargs):
        """
        True Range
        args:high, low, close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.HLC)
        return pad_array_to_match(self.tulipy().tr(*arg), self.length)

    def ti_trima(self, period=10, **kwargs):
        """
        Triangular Moving Average
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        arg.append(period)
        return pad_array_to_match(self.tulipy().trima(*arg), self.length)

    def ti_trix(self, period=10, **kwargs):
        """
        Trix
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        arg.append(period)
        return pad_array_to_match(self.tulipy().trix(*arg), self.length)

    def ti_trunc(self, **kwargs):
        """
        Vector Truncate
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        return pad_array_to_match(self.tulipy().trunc(*arg), self.length)

    def ti_tsf(self, period=10, **kwargs):
        """
        Time Series Forecast
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        arg.append(period)
        return pad_array_to_match(self.tulipy().tsf(*arg), self.length)

    def ti_typprice(self, **kwargs):
        """
        Typical Price
        args:high, low, close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.HLC)
        return pad_array_to_match(self.tulipy().typprice(*arg), self.length)

    def ti_ultosc(self, short_period=10, medium_period=10, long_period=10, **kwargs):
        """
        Ultimate Oscillator
        args:high, low, close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.HLC)
        arg.extend([short_period, medium_period, long_period])
        return pad_array_to_match(self.tulipy().ultosc(*arg), self.length)

    def ti_var(self, period=10, **kwargs):
        """
        Variance Over Period
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        arg.append(period)
        return pad_array_to_match(self.tulipy().var(*arg), self.length)

    def ti_vhf(self, period=10, **kwargs):
        """
        Vertical Horizontal Filter
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        arg.append(period)
        return pad_array_to_match(self.tulipy().vhf(*arg), self.length)

    def ti_vidya(self, short_period=5, long_period=10, alpha=0.1, **kwargs):
        """
        Variable Index Dynamic Average
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        return pad_array_to_match(self.tulipy().vidya(arg[0], short_period, long_period, alpha), self.length)

    def ti_volatility(self, period=10, **kwargs):
        """
        Annualized Historical Volatility
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        arg.append(period)
        return pad_array_to_match(self.tulipy().volatility(*arg), self.length)

    def ti_vosc(self, short_period=10, long_period=10, **kwargs):
        """
        Volume Oscillator
        args:volume"""
        arg, kwarg = self._ti_get_data(locals(), *FILED.V)
        arg.extend([short_period, long_period])
        return pad_array_to_match(self.tulipy().vosc(*arg), self.length)

    def ti_vwma(self, period=10, **kwargs):
        """
        Volume Weighted Moving Average
        args:close, volume
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.CV)
        arg.append(period)
        return pad_array_to_match(self.tulipy().vwma(*arg), self.length)

    def ti_wad(self, **kwargs):
        """
        Williams Accumulation/Distribution
        args:high, low, close"""
        arg, kwarg = self._ti_get_data(locals(), *FILED.HLC)
        return pad_array_to_match(self.tulipy().wad(*arg), self.length)

    def ti_wcprice(self, **kwargs):
        """
        Weighted Close Price
        args:high, low, close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.HLC)
        return pad_array_to_match(self.tulipy().wcprice(*arg), self.length)

    def ti_wilders(self, period=10, **kwargs):
        """
        Wilders Smoothing
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        arg.append(period)
        return pad_array_to_match(self.tulipy().wilders(*arg), self.length)

    def ti_willr(self, period=10, **kwargs):
        """
        Williams %R
        args:high, low, close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.HLC)
        arg.append(period)
        return pad_array_to_match(self.tulipy().willr(*arg), self.length)

    def ti_wma(self, period=10, **kwargs):
        """
        Weighted Moving Average
        args:close
        """
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        arg.append(period)
        return pad_array_to_match(self.tulipy().wma(*arg), self.length)

    def ti_zlema(self, period=10, **kwargs):
        """
        Zero-Lag Exponential Moving Average
        args:close"""
        arg, kwarg = self._ti_get_data(locals(), *FILED.C)
        arg.append(period)
        return pad_array_to_match(self.tulipy().zlema(*arg), self.length)

    # finta指标
    def FinTa(cls) -> FinTa:
        ...

    def finta_SMA(self, period: int = 41, **kwargs):
        """args:close,kwargs:filed"""
        data = self._finta_get_data(**kwargs)
        return self.FinTa().SMA(data, period)

    def finta_SMM(self, period: int = 9, **kwargs):
        """args:close,kwargs:filed"""
        data = self._finta_get_data(**kwargs)
        return self.FinTa().SMM(data, period)

    def finta_SSMA(self, period: int = 9, adjust: bool = True, **kwargs):
        """args:close,kwargs:filed"""
        data = self._finta_get_data(**kwargs)
        return self.FinTa().SSMA(data, period, adjust=adjust)

    def finta_EMA(self, period: int = 9, adjust: bool = True, **kwargs):
        """args:close,kwargs:filed"""
        data = self._finta_get_data(**kwargs)
        return self.FinTa().EMA(data, period, adjust=adjust)

    def finta_DEMA(self, period: int = 9, adjust: bool = True, **kwargs):
        """args:close,kwargs:filed"""
        data = self._finta_get_data(**kwargs)
        return self.FinTa().DEMA(data, period, adjust=adjust)

    def finta_TEMA(self, period: int = 9, adjust: bool = True, **kwargs):
        """args:close,kwargs:filed"""
        data = self._finta_get_data(**kwargs)
        return self.FinTa().DEMA(data, period, adjust=adjust)

    def finta_TRIMA(self, period: int = 18, **kwargs):
        """args:close,kwargs:filed"""
        data = self._finta_get_data(**kwargs)
        return self.FinTa().TRIMA(data, period)

    def finta_TRIX(self, period: int = 20, adjust: bool = True, **kwargs):
        """args:close,kwargs:filed"""
        data = self._finta_get_data(**kwargs)
        return self.FinTa().TRIX(data, period, adjust=adjust)

    def finta_LWMA(self, period: int = 10, **kwargs):
        """args:close,kwargs:filed"""
        data = self._finta_get_data(**kwargs)
        return self.FinTa().LWMA(data, period)

    def finta_VAMA(self, period: int = 8, **kwargs):
        """args:ohlcv,kwargs:filed"""
        data = self._finta_get_data(**kwargs)
        return self.FinTa().VAMA(data, period)

    def finta_VIDYA(self, period: int = 9, smoothing_period: int = 12, **kwargs):
        """args:close,kwargs:filed"""
        data = self._finta_get_data(**kwargs)
        return self.FinTa().VIDYA(data, period, smoothing_period)

    def finta_ER(self, period: int = 10, **kwargs):
        """args:close,kwargs:filed"""
        data = self._finta_get_data(**kwargs)
        return self.FinTa().ER(data, period)

    def finta_KAMA(self, er: int = 10, ema_fast: int = 2, ema_slow: int = 30, period: int = 20, **kwargs):
        """args:close,kwargs:filed"""
        data = self._finta_get_data(**kwargs)
        return self.FinTa().KAMA(data, er, ema_fast, ema_slow, period)

    def finta_ZLEMA(self, period: int = 26, adjust: bool = True, **kwargs):
        """args:close,kwargs:filed"""
        data = self._finta_get_data(**kwargs)
        return self.FinTa().ZLEMA(data, period, adjust)

    def finta_WMA(self, period: int = 9, **kwargs):
        """args:close,kwargs:filed"""
        data = self._finta_get_data(**kwargs)
        return self.FinTa().WMA(data, period)

    def finta_HMA(self, period: int = 16, **kwargs):
        """args:close,kwargs:filed"""
        data = self._finta_get_data(**kwargs)
        return self.FinTa().HMA(data, period)

    def finta_EVWMA(self, period: int = 20, **kwargs):
        """args:ohlcv,kwargs:filed"""
        data = self._finta_get_data(**kwargs)
        return self.FinTa().EVWMA(data, period)

    def finta_VWAP(self, **kwargs):
        """args:ohlcv,kwargs:filed"""
        data = self._finta_get_data(**kwargs)
        return self.FinTa().VWAP(data)

    def finta_SMMA(self, period: int = 42, adjust: bool = True, **kwargs):
        """args:close,kwargs:filed"""
        data = self._finta_get_data(**kwargs)
        return self.FinTa().SMMA(data, period, adjust=adjust)

    def finta_ALMA(self, period: int = 9, sigma: int = 6, offset: int = 0.85, **kwargs):
        """args:close,kwargs:filed"""
        data = self._finta_get_data(**kwargs)
        return self.FinTa().ALMA(data, period, sigma, offset)

    def finta_MAMA(self, period: int = 16, **kwargs):
        """args:close,kwargs:filed"""
        data = self._finta_get_data(**kwargs)
        return self.FinTa().MAMA(data, period)

    def finta_FRAMA(self, period: int = 16, batch: int = 10, **kwargs):
        """args:close,kwargs:filed"""
        data = self._finta_get_data(**kwargs)
        return self.FinTa().FRAMA(data, period, batch)

    def finta_MACD(self, period_fast: int = 12, period_slow: int = 26, signal: int = 9, adjust: bool = True, **kwargs):
        """args:close,kwargs:filed"""
        data = self._finta_get_data(**kwargs)
        return self.FinTa().MACD(data, period_fast, period_slow, signal, adjust=adjust)

    def finta_PPO(self, period_fast: int = 12, period_slow: int = 26, signal: int = 9, adjust: bool = True, **kwargs):
        """args:close,kwargs:filed"""
        data = self._finta_get_data(**kwargs)
        return self.FinTa().PPO(data, period_fast, period_slow, signal, adjust=adjust)

    def finta_VW_MACD(self, period_fast: int = 12, period_slow: int = 26, signal: int = 9, adjust: bool = True, **kwargs):
        """args:close,kwargs:filed"""
        data = self._finta_get_data(**kwargs)
        return self.FinTa().VW_MACD(data, period_fast, period_slow, signal, adjust=adjust)

    def finta_EV_MACD(self, period_fast: int = 20, period_slow: int = 40, signal: int = 9, adjust: bool = True, **kwargs):
        """args:ohlcv,kwargs:filed"""
        data = self._finta_get_data(**kwargs)
        return self.FinTa().EV_MACD(data, period_fast, period_slow, signal, adjust=adjust)

    def finta_MOM(self, period: int = 10, **kwargs):
        """args:close,kwargs:filed"""
        data = self._finta_get_data(**kwargs)
        return self.FinTa().MOM(data, period)

    def finta_ROC(self, period: int = 12, **kwargs):
        """args:close,kwargs:filed"""
        data = self._finta_get_data(**kwargs)
        return self.FinTa().ROC(data, period)

    def finta_VBM(self, roc_period: int = 12, atr_period: int = 26, **kwargs):
        """args:close,kwargs:filed"""
        data = self._finta_get_data(**kwargs)
        return self.FinTa().VBM(data, roc_period, atr_period)

    def finta_RSI(self, period: int = 14, adjust: bool = True, **kwargs):
        """args:close,kwargs:filed"""
        data = self._finta_get_data(**kwargs)
        return self.FinTa().RSI(data, period, adjust=adjust)

    def finta_IFT_RSI(self, rsi_period: int = 5, wma_period: int = 9, **kwargs):
        """args:close,kwargs:filed"""
        data = self._finta_get_data(**kwargs)
        return self.FinTa().IFT_RSI(data, "close", rsi_period, wma_period)

    def finta_SWI(self, period: int = 16, **kwargs):
        """args:close,kwargs:filed"""
        data = self._finta_get_data(**kwargs)
        return self.FinTa().SWI(data, period)

    def finta_DYMI(self, adjust: bool = True, **kwargs):
        """args:close,kwargs:filed"""
        data = self._finta_get_data(**kwargs)
        return self.FinTa().DYMI(data, adjust=adjust)

    def finta_TR(self, **kwargs):
        """args:ohlcv,kwargs:filed"""
        data = self._finta_get_data(**kwargs)
        return self.FinTa().TR(data)

    def finta_ATR(self, period: int = 14, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().ATR(data, period)

    def finta_SAR(self, af: int = 0.02, amax: int = 0.2, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().SAR(data, af, amax)

    def finta_PSAR(self, iaf: int = 0.02, maxaf: int = 0.2, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().PSAR(data, iaf, maxaf)

    def finta_BBANDS(self, period: int = 20, MA: pd.Series = None, std_multiplier: float = 2, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().BBANDS(data, period, MA, std_multiplier=std_multiplier)

    def finta_MOBO(self, period: int = 10, std_multiplier: float = 0.8, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().MOBO(data, period, std_multiplier)

    def finta_BBWIDTH(self, period: int = 20, MA: pd.Series = None, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().BBWIDTH(data, period, MA)

    def finta_PERCENT_B(self, period: int = 20, MA: pd.Series = None, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().PERCENT_B(data, period, MA)

    def finta_KC(self, period: int = 20, atr_period: int = 10, MA: pd.Series = None, kc_mult: float = 2, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().KC(data, period, atr_period, MA, kc_mult)

    def finta_DO(self, upper_period: int = 20, lower_period: int = 5, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().DO(data, upper_period, lower_period)

    def finta_DMI(self, period: int = 14, adjust: bool = True, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().DMI(data, period, adjust)

    def finta_ADX(self, period: int = 14, adjust: bool = True, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().ADX(data, period, adjust)

    def finta_PIVOT(self, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().PIVOT(data)

    def finta_PIVOT_FIB(self, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().PIVOT_FIB(data)

    def finta_STOCH(self, period: int = 14, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().STOCH(data, period)

    def finta_STOCHD(self, period: int = 3, stoch_period: int = 14, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().STOCHD(data, period, stoch_period)

    def finta_STOCHRSI(self, rsi_period: int = 14, stoch_period: int = 14, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().STOCHRSI(data, rsi_period, stoch_period)

    def finta_WILLIAMS(self, period: int = 14, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().WILLIAMS(data, period)

    def finta_UO(self, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().UO(data)

    def finta_AO(self, slow_period: int = 34, fast_period: int = 5, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().AO(data, slow_period, fast_period)

    def finta_MI(self, period: int = 9, adjust: bool = True, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().MI(data, period, adjust)

    def finta_BOP(self, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().BOP(data)

    def finta_VORTEX(self, period: int = 14, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().VORTEX(data, period)

    def finta_KST(self, r1: int = 10, r2: int = 15, r3: int = 20, r4: int = 30, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().KST(data, r1, r2, r3, r4)

    def finta_TSI(self, long: int = 25, short: int = 13, signal: int = 13, adjust: bool = True, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().TSI(data, long, short, signal, adjust=adjust)

    def finta_TP(self, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().TP(data)

    def finta_ADL(self, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().ADL(data)

    def finta_CHAIKIN(self, adjust: bool = True, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().CHAIKIN(data, adjust)

    def finta_MFI(self, period: int = 14, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().CHAIKIN(data, period)

    def finta_OBV(self, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().OBV(data)

    def finta_WOBV(self, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().WOBV(data)

    def finta_VZO(self, period: int = 14, adjust: bool = True, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().VZO(data, period, adjust=adjust)

    def finta_PZO(self, period: int = 14, adjust: bool = True, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().PZO(data, period, adjust=adjust)

    def finta_EFI(self, period: int = 13, adjust: bool = True, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().EFI(data, period, adjust=adjust)

    def finta_CFI(self, adjust: bool = True, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().CFI(data, adjust=adjust)

    def finta_EBBP(self, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().EBBP(data)

    def finta_EMV(self, period: int = 14, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().EMV(data, period)

    def finta_CCI(self, period: int = 20, constant: float = 0.015, **kwargs):
        # finta 的 CCI 用 `rolling.apply(mad)` 逐窗口 Python 回调（10000 根 ~100ms）；
        # 这里等价向量化（min_periods=0 口径），实测 ~2ms。
        data = self._finta_get_data(**kwargs)
        if not isinstance(data, pd.DataFrame):
            return self.FinTa().CCI(data, period, constant)
        tp = (data['high'] + data['low'] + data['close']) / 3
        values = np.asarray(tp, dtype=float)
        mad = _rolling_mad(values, period, min_periods=0)
        ma = pd.Series(values, index=tp.index).rolling(
            period, min_periods=0).mean().to_numpy()
        with np.errstate(divide='ignore', invalid='ignore'):
            result = (values - ma) / (constant * mad)
        return pd.Series(result, index=tp.index,
                         name=f'{period} period CCI')

    def finta_COPP(self, adjust: bool = True, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().COPP(data, adjust)

    def finta_BASP(self, period: int = 40, adjust: bool = True, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().BASP(data, period, adjust)

    def finta_BASPN(self, period: int = 40, adjust: bool = True, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().BASPN(data, period, adjust)

    def finta_CMO(self, period: int = 9, factor: int = 100, adjust: bool = True, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().CMO(data, period, factor, adjust=adjust)

    def finta_CHANDELIER(self, short_period: int = 22, long_period: int = 22, k: int = 3, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().CHANDELIER(data, short_period, long_period, k)

    def finta_QSTICK(self, period: int = 14, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().QSTICK(data, period)

    def finta_TMF(self, period: int = 21, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().TMF(data, period)

    def finta_WTO(self, channel_length: int = 10, average_length: int = 21, adjust: bool = True, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().WTO(data, channel_length, average_length, adjust)

    def finta_FISH(self, period: int = 10, adjust: bool = True, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().FISH(data, period, adjust)

    def finta_ICHIMOKU(self, tenkan_period: int = 9, kijun_period: int = 26, senkou_period: int = 52, chikou_period: int = 26, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().ICHIMOKU(data, tenkan_period, kijun_period, senkou_period, chikou_period)

    def finta_APZ(self, period: int = 21, dev_factor: int = 2, MA: pd.Series = None, adjust: bool = True, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().APZ(data, period, dev_factor, MA, adjust)

    def finta_SQZMI(self, period: int = 20, MA: pd.Series = None, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().SQZMI(data, period, MA)

    def finta_VPT(self, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().SQZMI(data)

    def finta_FVE(self, period: int = 22, factor: int = 0.3, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().FVE(data, period, factor)

    def finta_VFI(self, period: int = 130, smoothing_factor: int = 3, factor: int = 0.2, vfactor: int = 2.5, adjust: bool = True, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().VFI(data, period, smoothing_factor, factor, vfactor, adjust)

    def finta_MSD(self, period: int = 21, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().MSD(data, period)

    def finta_STC(self, period_fast: int = 23, period_slow: int = 50, k_period: int = 10, d_period: int = 3, adjust: bool = True, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().STC(data, period_fast, period_slow, k_period, d_period, adjust=adjust)

    def finta_EVSTC(self, period_fast: int = 12, period_slow: int = 30, k_period: int = 10, d_period: int = 3, adjust: bool = True, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().EVSTC(data, period_fast, period_slow, k_period, d_period, adjust=adjust)

    def finta_WILLIAMS_FRACTAL(self, period: int = 2, **kwargs):
        data = self._finta_get_data(**kwargs)
        return self.FinTa().WILLIAMS_FRACTAL(data, period)

    def finta_VC(self, period: int = 5, **kwargs):
        ohlc = self._finta_get_data(**kwargs)
        float_axis = ((ohlc.high + ohlc.low) / 2).rolling(window=period).mean()
        vol_unit = (ohlc.high - ohlc.low).rolling(window=period).mean() * 0.2

        value_chart_high = pd.Series(
            (ohlc.high - float_axis) / vol_unit, name="Value Chart High")
        value_chart_low = pd.Series(
            (ohlc.low - float_axis) / vol_unit, name="Value Chart Low")
        value_chart_close = pd.Series(
            (ohlc.close - float_axis) / vol_unit, name="Value Chart Close")
        value_chart_open = pd.Series(
            (ohlc.open - float_axis) / vol_unit, name="Value Chart Open")
        return pd.concat([value_chart_open, value_chart_high, value_chart_low, value_chart_close], axis=1)

    def finta_WAVEPM(self, period: int = 14, lookback_period: int = 100, **kwargs):
        ohlc = self._finta_get_data(**kwargs)
        ma = ohlc['close'].rolling(window=period).mean()
        std = ohlc['close'].rolling(window=period).std(ddof=0)

        def tanh(x):
            two = np.where(x > 0, -2, 2)
            what = two * x
            ex = np.exp(what)
            j = 1 - ex
            k = ex - 1
            l = np.where(x > 0, j, k)
            output = l / (1 + ex)
            return output

        def osc(input_dev, mean, power):
            variance = pd.Series(power).rolling(
                window=lookback_period).sum() / lookback_period
            calc_dev = np.sqrt(variance) * mean
            y = (input_dev / calc_dev)
            oscLine = tanh(y)
            return oscLine

        dev = 3.2 * std
        power = np.power(dev / ma, 2)
        wavepm = osc(dev, ma, power)

        return pd.Series(wavepm, name="{0} period WAVEPM".format(period))  # noqa

    # 天勤函数
    def tqfunc_ref(self, length=10, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return TqFunc.ref(*arg, **kwarg)

    def tqfunc_std(self, length: int = 10, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return TqFunc.std(*arg, **kwarg)

    def tqfunc_ma(self, length: int = 10, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return TqFunc.ma(*arg, **kwarg)

    def tqfunc_sma(self, n: int = 10, m: int = 2, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return TqFunc.sma(*arg, **kwarg)

    def tqfunc_ema(self, length: int = 10, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return TqFunc.ema(*arg, **kwarg)

    def tqfunc_ema2(self, length: int = 10, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return TqFunc.ema2(*arg, **kwarg)

    def tqfunc_crossup(self, b=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        b = kwarg.pop('b')
        return TqFunc.crossup(*arg, b=b, **kwarg)

    def tqfunc_crossdown(self, b=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        b = kwarg.pop('b')
        return TqFunc.crossdown(*arg, b=b, **kwarg)

    def tqfunc_count(self, length: int = 10, **kwargs):
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return TqFunc.count(*arg, **kwarg)

    def tqfunc_trma(self, length: int = 10, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return TqFunc.trma(*arg, **kwarg)

    def tqfunc_harmean(self, length: int = 10, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return TqFunc.harmean(*arg, **kwarg)

    def tqfunc_numpow(self, n: int = 10, m: int = 2, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return TqFunc.numpow(*arg, **kwarg)

    def tqfunc_abs(self, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return TqFunc.abs(*arg, **kwarg)

    def tqfunc_min(self, b=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        a = kwarg.pop('a', arg[0])
        b = kwarg.pop('b')
        return TqFunc.min(a, b, **kwarg)

    def tqfunc_max(self, b=None, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        a = kwarg.pop('a', arg[0])
        b = kwarg.pop('b')
        return TqFunc.max(a, b, **kwarg)

    def tqfunc_median(self, length: int = 10, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return TqFunc.median(*arg, **kwarg)

    def tqfunc_exist(self, length: int = 10, **kwargs):
        arg, kwarg = self._get_column_(locals(), "close")
        return TqFunc.exist(*arg, **kwarg)

    def tqfunc_every(self, length: int = 10, **kwargs):
        arg, kwarg = self._get_column_(locals(), "close")
        arg.append(length)
        return TqFunc.every(*arg)

    def tqfunc_hhv(self, length: int = 10, **kwargs):
        """args : high"""
        arg, kwarg = self._get_column_(locals(), 'high')
        return TqFunc.hhv(*arg, **kwarg)

    def tqfunc_llv(self, length: int = 10, **kwargs):
        """args : low"""
        arg, kwarg = self._get_column_(locals(), 'low')
        return TqFunc.llv(*arg, **kwarg)

    def tqfunc_avedev(self, length: int = 10, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return TqFunc.avedev(*arg, **kwarg)

    def tqfunc_barlast(self, **kwargs):
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return TqFunc.barlast(*arg, **kwarg)

    def tqfunc_cum_counts(self, **kwargs):
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return TqFunc.cum_counts(*arg)

    def tqfunc_time_to_ns_timestamp(self, **kwargs):
        """args : datetime"""
        arg, kwarg = self._get_column_(locals(), *FILED.D)
        input_time = arg[0]
        return input_time.apply(TqFunc.tqfunc().time_to_ns_timestamp)

    def tqfunc_time_to_s_timestamp(self, **kwargs):
        """args : datetime"""
        arg, kwarg = self._get_column_(locals(), *FILED.D)
        input_time = arg[0]
        return input_time.apply(TqFunc.tqfunc().time_to_s_timestamp)

    def tqfunc_time_to_str(self, **kwargs):
        """args : datetime"""
        arg, kwarg = self._get_column_(locals(), *FILED.D)
        input_time = arg[0]
        return input_time.apply(TqFunc.tqfunc().time_to_str)

    def tqfunc_time_to_datetime(self, **kwargs):
        """args : datetime"""
        arg, kwarg = self._get_column_(locals(), *FILED.D)
        input_time = arg[0]
        return input_time.apply(TqFunc.tqfunc().time_to_datetime)

    # tqta:天勤指标
    def tqta_ATR(self, n=14, **kwargs) -> pd.DataFrame:
        # hlc,tr,atr
        return TqTa.ATR(get_tqta_dataframe(self, FILED.HLC, **kwargs), n)

    def tqta_BIAS(self, n=6, **kwargs) -> pd.Series:
        # c
        return TqTa.BIAS(get_tqta_dataframe(self, FILED.C, **kwargs), n)

    def tqta_BOLL(self, n=26, p=2, **kwargs) -> pd.DataFrame:
        # c,mid,top,bottom
        return TqTa.BOLL(get_tqta_dataframe(self, FILED.C, **kwargs), n, p)

    def tqta_DMI(self, n=14, m=6, **kwargs) -> pd.DataFrame:
        # hlc,atr,pdi,mdi,adx,adxr
        return TqTa.DMI(get_tqta_dataframe(self, FILED.HLC, **kwargs), n, m)

    def tqta_KDJ(self, n=9, m1=3, m2=3, **kwargs) -> pd.DataFrame:
        # hlc,k,d,j
        return TqTa.KDJ(get_tqta_dataframe(self, FILED.HLC, **kwargs), n, m1, m2)

    def tqta_MACD(self, short=12, long=26, m=9, **kwargs) -> pd.DataFrame:
        # c,diff,dea,bar
        return TqTa.MACD(get_tqta_dataframe(self, FILED.C, **kwargs), short, long, m)

    def tqta_SAR(self, n=4, step=0.02, max=0.2, **kwargs) -> pd.Series:
        # ohlc
        return TqTa.SAR(get_tqta_dataframe(self, FILED.OHLC, **kwargs), n, step, max)

    def tqta_WR(self, n=14, **kwargs) -> pd.Series:
        # hlc
        return TqTa.WR(get_tqta_dataframe(self, FILED.HLC, **kwargs), n)

    def tqta_RSI(self, n=7, **kwargs) -> pd.Series:
        # c
        return TqTa.RSI(get_tqta_dataframe(self, FILED.C, **kwargs), n)

    def tqta_ASI(self, **kwargs) -> pd.Series:
        # ohlc
        return TqTa.ASI(get_tqta_dataframe(self, FILED.OHLC, **kwargs))

    def tqta_VR(self, n=26, **kwargs) -> pd.Series:
        # cv
        return TqTa.VR(get_tqta_dataframe(self, FILED.CV, **kwargs), n)

    def tqta_ARBR(self, n=26, **kwargs) -> pd.DataFrame:
        # ohlc ,ar,br
        return TqTa.ARBR(get_tqta_dataframe(self, FILED.OHLC, **kwargs), n)

    def tqta_DMA(self, short=10, long=50, m=10, **kwargs) -> pd.DataFrame:
        # c,ddd,ama
        return TqTa.DMA(get_tqta_dataframe(self, FILED.C, **kwargs), short, long, m)

    def tqta_EXPMA(self, p1=5, p2=10, **kwargs) -> pd.DataFrame:
        # c,ma1,ma2
        return TqTa.EXPMA(get_tqta_dataframe(self, FILED.C, **kwargs), p1, p2)

    def tqta_CR(self, n=26, m=5, **kwargs) -> pd.DataFrame:
        # hlc,cr,crma
        return TqTa.CR(get_tqta_dataframe(self, FILED.HLC, **kwargs), n, m)

    def tqta_CCI(self, n=14, **kwargs):
        # hlc
        return TqTa.CCI(get_tqta_dataframe(self, FILED.HLC, **kwargs), n)

    def tqta_OBV(self, **kwargs) -> pd.Series:
        # cv
        return TqTa.OBV(get_tqta_dataframe(self, FILED.CV, **kwargs))

    def tqta_CDP(self, n=3, **kwargs) -> pd.DataFrame:
        # hlc,ah,al,nh,nl
        return TqTa.CDP(get_tqta_dataframe(self, FILED.HLC, **kwargs), n)

    def tqta_HCL(self, n=10, **kwargs) -> pd.DataFrame:
        # hlc,mah,mal,mac
        return TqTa.HCL(get_tqta_dataframe(self, FILED.HLC, **kwargs), n)

    def tqta_ENV(self, n=14, k=6, **kwargs) -> pd.DataFrame:
        # c,upper,lower
        return TqTa.ENV(get_tqta_dataframe(self, FILED.C, **kwargs), n, k)

    def tqta_MIKE(self, n=10, **kwargs) -> pd.DataFrame:
        # hlc,wr,mr,sr,ws,ms,ss
        return TqTa.MIKE(get_tqta_dataframe(self, FILED.HLC, **kwargs), n)

    def tqta_PUBU(self, m=4, **kwargs) -> pd.Series:
        # c
        return TqTa.PUBU(get_tqta_dataframe(self, FILED.C, **kwargs), m)

    def tqta_BBI(self, n1=3, n2=6, n3=12, n4=24, **kwargs) -> pd.Series:
        # c
        return TqTa.BBI(get_tqta_dataframe(self, FILED.C, **kwargs), n1, n2, n3, n4)

    def tqta_DKX(self, m=10, **kwargs) -> pd.DataFrame:
        # ohlc,b,d
        return TqTa.DKX(get_tqta_dataframe(self, FILED.OHLC, **kwargs), m)

    def tqta_BBIBOLL(self, n=10, m=3, **kwargs) -> pd.DataFrame:
        # close,bbiboll,upr,dwn
        return TqTa.BBIBOLL(get_tqta_dataframe(self, FILED.C, **kwargs), n, m)

    def tqta_ADTM(self, n=23, m=8, **kwargs) -> pd.DataFrame:
        # ohl,adtm,adtmma
        return TqTa.ADTM(get_tqta_dataframe(self, FILED.OHL, **kwargs), n, m)

    def tqta_B3612(self, **kwargs) -> pd.DataFrame:
        # c,b36,b612
        return TqTa.B3612(get_tqta_dataframe(self, FILED.C, **kwargs))

    def tqta_DBCD(self, n=5, m=16, t=76, **kwargs) -> pd.DataFrame:
        # c,dbcd,mm
        return TqTa.DBCD(get_tqta_dataframe(self, FILED.C, **kwargs), n, m, t)

    def tqta_DDI(self, n=13, n1=30, m=10, m1=5, **kwargs) -> pd.DataFrame:
        # hl,ddi,addi,ad
        return TqTa.DDI(get_tqta_dataframe(self, FILED.HL, **kwargs), n, n1, m, m1)

    def tqta_KD(self, n=9, m1=3, m2=3, **kwargs) -> pd.DataFrame:
        # hlc,k,d
        return TqTa.KD(get_tqta_dataframe(self, FILED.HLC, **kwargs), n, m1, m2)

    def tqta_LWR(self, n=9, m=3, **kwargs) -> pd.Series:
        # hlc
        return TqTa.LWR(get_tqta_dataframe(self, FILED.HLC, **kwargs), n, m)

    def tqta_MASS(self, n1=9, n2=25, **kwargs) -> pd.Series:
        # hl
        return TqTa.MASS(get_tqta_dataframe(self, FILED.HL, **kwargs), n1, n2)

    def tqta_MFI(self, n=14, **kwargs) -> pd.Series:
        # hlcv
        return TqTa.MFI(get_tqta_dataframe(self, FILED.HLCV, **kwargs), n)

    def tqta_MI(self, n=12, **kwargs) -> pd.DataFrame:
        # c,a,mi
        return TqTa.MI(get_tqta_dataframe(self, FILED.C, **kwargs), n)

    def tqta_MICD(self, n=3, n1=10, n2=20, **kwargs) -> pd.DataFrame:
        # c,dif,micd
        return TqTa.MICD(get_tqta_dataframe(self, FILED.C, **kwargs), n, n1, n2)

    def tqta_MTM(self, n=6, n1=6, **kwargs) -> pd.DataFrame:
        # c,mtm,mtmma
        return TqTa.MTM(get_tqta_dataframe(self, FILED.C, **kwargs), n, n1)

    def tqta_PRICEOSC(self, long=26, short=12, **kwargs) -> pd.Series:
        # close
        return TqTa.PRICEOSC(get_tqta_dataframe(self, FILED.C, **kwargs), long, short)

    def tqta_PSY(self, n=12, m=6, **kwargs) -> pd.DataFrame:
        # c,psy,psyma
        return TqTa.PSY(get_tqta_dataframe(self, FILED.C, **kwargs), n, m)

    def tqta_QHLSR(self, **kwargs) -> pd.DataFrame:
        # hlcv,qhl5,qhl10
        return TqTa.QHLSR(get_tqta_dataframe(self, FILED.HLCV, **kwargs))

    def tqta_RC(self, n=50, **kwargs) -> pd.Series:
        # c
        return TqTa.RC(get_tqta_dataframe(self, FILED.C, **kwargs), n)

    def tqta_RCCD(self, n=10, n1=21, n2=28, **kwargs) -> pd.DataFrame:
        # c,dif,rccd
        return TqTa.RCCD(get_tqta_dataframe(self, FILED.C, **kwargs), n, n1, n2)

    def tqta_ROC(self, n=24, m=20, **kwargs) -> pd.DataFrame:
        # c,roc,rocma
        return TqTa.ROC(get_tqta_dataframe(self, FILED.C, **kwargs), n, m)

    def tqta_SLOWKD(self, n=9, m1=3, m2=3, m3=3, **kwargs) -> pd.DataFrame:
        # hlc,k,d
        return TqTa.SLOWKD(get_tqta_dataframe(self, FILED.HLC, **kwargs), n, m1, m2, m3)

    def tqta_SRDM(self, n=30, **kwargs) -> pd.DataFrame:
        # hlc,srdm,asrdm
        return TqTa.SRDM(get_tqta_dataframe(self, FILED.HLC, **kwargs), n)

    def tqta_SRMI(self, n=9, **kwargs) -> pd.DataFrame:
        # c,a,mi
        return TqTa.SRMI(get_tqta_dataframe(self, FILED.C, **kwargs), n)

    def tqta_ZDZB(self, n1=50, n2=5, n3=20, **kwargs) -> pd.DataFrame:
        # c,b,d
        return TqTa.ZDZB(get_tqta_dataframe(self, FILED.C, **kwargs), n1, n2, n3)

    def tqta_DPO(self, **kwargs) -> pd.Series:
        # c
        return TqTa.DPO(get_tqta_dataframe(self, FILED.C, **kwargs))

    def tqta_LON(self, **kwargs) -> pd.DataFrame:
        # hlcv,lon,ma1
        return TqTa.LON(get_tqta_dataframe(self, FILED.HLCV, **kwargs))

    def tqta_SHORT(self, **kwargs) -> pd.DataFrame:
        # hlcv,short,ma1
        return TqTa.SHORT(get_tqta_dataframe(self, FILED.HLCV, **kwargs))

    def tqta_MV(self, n=10, m=20, **kwargs) -> pd.DataFrame:
        # v,mv1,mv2
        return TqTa.MV(get_tqta_dataframe(self, FILED.V, **kwargs), n, m)

    def tqta_WAD(self, n=10, m=30, **kwargs) -> pd.DataFrame:
        # hlc,a,b,e
        return TqTa.WAD(get_tqta_dataframe(self, FILED.HLC, **kwargs), n, m)

    def tqta_AD(self, **kwargs) -> pd.Series:
        # hlcv
        return TqTa.AD(get_tqta_dataframe(self, FILED.HLCV, **kwargs))

    def tqta_CCL(self, close_oi=None, **kwargs) -> pd.Series:
        # c
        return TqTa.CCL(get_tqta_dataframe(self, FILED.C, **kwargs))

    def tqta_CJL(self, close_oi=None, **kwargs) -> pd.DataFrame:
        # v,vol,opid
        return TqTa.CJL(get_tqta_dataframe(self, FILED.V, **kwargs))

    # def tqta_OPI(self, close_oi=None, **kwargs) -> pd.Series:
    #     return TqTa.OPI(get_tqta_dataframe(self, ["close_oi"], **kwargs))

    def tqta_PVT(self, **kwargs) -> pd.Series:
        # cv
        return TqTa.PVT(get_tqta_dataframe(self, FILED.CV, **kwargs))

    def tqta_VOSC(self, short=12, long=26, **kwargs) -> pd.Series:
        # v
        return TqTa.VOSC(get_tqta_dataframe(self, FILED.V, **kwargs), short, long)

    def tqta_VROC(self, n=12, **kwargs) -> pd.Series:
        # v
        return TqTa.VROC(get_tqta_dataframe(self, FILED.V, **kwargs), n)

    def tqta_VRSI(self, n=6, **kwargs) -> pd.Series:
        # v
        return TqTa.VRSI(get_tqta_dataframe(self, FILED.V, **kwargs), n)

    def tqta_WVAD(self, **kwargs) -> pd.Series:
        # ohlcv
        return TqTa.WVAD(get_tqta_dataframe(self, FILED.OHLCV, **kwargs))

    def tqta_MA(self, n=30, **kwargs) -> pd.Series:
        # c
        return TqTa.MA(get_tqta_dataframe(self, FILED.C, **kwargs), n)

    def tqta_SMA(self, n=5, m=2, **kwargs) -> pd.Series:
        # c
        return TqTa.SMA(get_tqta_dataframe(self, FILED.C, **kwargs), n, m)

    def tqta_EMA(self, n=10, **kwargs) -> pd.Series:
        # c
        return TqTa.EMA(get_tqta_dataframe(self, FILED.C, **kwargs), n)

    def tqta_EMA2(self, n=10, **kwargs) -> pd.Series:
        # c
        return TqTa.EMA2(get_tqta_dataframe(self, FILED.C, **kwargs), n)

    def tqta_TRMA(self, n=10, **kwargs) -> pd.Series:
        # c
        return TqTa.TRMA(get_tqta_dataframe(self, FILED.C, **kwargs), n)

    # 配对交易指标
    # def PairTrading(self):
    #     from .ta_ import PairTrading
    #     return PairTrading()

    def pair_bollinger_bands(self, window=60, num_std=2., **kwargs) -> pd.DataFrame:
        data = get_data(self)
        return PairTrading.bollinger_bands_strategy(data.astype(np.float64), window, num_std)

    def pair_percentage_deviation(self, window=60, threshold=0.1, **kwargs) -> pd.Series | pd.DataFrame:
        data = get_data(self)
        return PairTrading.percentage_deviation_strategy(data.astype(np.float64), window, threshold)

    def pair_rolling_quantile(self, window=60, upper_quantile=0.95, lower_quantile=0.05, **kwargs) -> pd.DataFrame:
        data = get_data(self)
        return PairTrading.rolling_quantile_strategy(data.astype(np.float64), window, upper_quantile, lower_quantile)

    def pair_z_score(self, window=60, z_threshold=2.0, **kwargs) -> pd.DataFrame | pd.Series:
        data = get_data(self)
        return PairTrading.z_score_strategy(data.astype(np.float64), window, z_threshold)

    def pair_hurst_filter(self, window=20, hurst_threshold=0.5, z_threshold=2.0, **kwargs) -> pd.DataFrame:
        data = get_data(self)
        return PairTrading.hurst_filter_strategy(data.astype(np.float64), window, hurst_threshold, z_threshold)

    def pair_kalman_filter(self, window=60, state_var_init=1e-4, obs_var=1e-2, **kwargs) -> pd.DataFrame:
        data = get_data(self)
        return PairTrading.kalman_filter(data.astype(np.float64), window, state_var_init, obs_var)

    def pair_garch_volatility_adjusted(self, z_threshold=2.0, **kwargs) -> pd.DataFrame:
        data = get_data(self)
        return PairTrading.garch_volatility_adjusted_signals(data.astype(np.float64), z_threshold)

    def pair_vecm_based(self, y_series=None, window=60, lag=2, **kwargs) -> pd.DataFrame | pd.Series:
        data = get_data(self)
        return PairTrading.vecm_based_signals(data.astype(np.float64), y_series, window, lag)

    def factor_single_asset_multi_factor_strategy(self, *factors: pd.DataFrame, window=10, top_pct=0.2, bottom_pct=0.2, isstand=True, **kwargs):
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        price = arg[0]
        factors_df = get_factors_df(*factors)
        return Factors.single_asset_multi_factor_strategy(price, factors_df, window=window, top_pct=top_pct, bottom_pct=bottom_pct, isstand=isstand)

    def factor_evaluate_factors(self, *factors: pd.DataFrame, window=20, **kwargs):
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        price = arg[0]
        factors_df = get_factors_df(*factors)
        return Factors.evaluate_factors(price, factors_df, window=window)

    def factor_pca_trend_indicator(self, *factors: pd.DataFrame, n_components=2,
                                   dynamic_sign=True, filter_low_variance=True):
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        price = arg[0]
        factors_df = get_factors_df(*factors)
        return Factors.pca_trend_indicator(price, factors_df, n_components, dynamic_sign, filter_low_variance)

    def factor_adaptive_weight_trend(self, windows=[5, 20, 50], lookback=10, **kwargs):  # noqa
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return Factors.adaptive_weight_trend(arg[0], windows=windows, lookback=lookback)

    def factor_factor_optimizer(self, *factors: pd.DataFrame,
                                max_weight: float = 0.8, l2_reg: float = 0.0001,
                                min_ic_abs: float = 0.03, n_init_points: int = 10,
                                optimization_model: str = "scipy", **kwargs):
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        price = arg[0]
        factors_df = get_factors_df(*factors)
        return Factors.FactorOptimizer(price,
                                       factors_df,
                                       max_weight=max_weight,
                                       l2_reg=l2_reg,
                                       min_ic_abs=min_ic_abs,
                                       n_init_points=n_init_points,
                                       optimization_model=optimization_model)
    # 自定义指标
    # btind

    def btind_smoothrng(self, length: int = 14, mult: float = 1., **kwargs) -> pd.Series:
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return BtFunc.smoothrng(*arg, **kwarg)

    def btind_rngfilt(self, r: pd.Series = None, **kwargs):
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return BtFunc.rngfilt(*arg, **kwarg)

    def btind_alerts(self, length=None, mult=None, **kwargs):
        """alerts指标,args : close
        https://cn.tradingview.com/script/ETB76oav/"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return BtFunc.alerts(*arg, **kwarg)

    # price density 价格密度函数

    def btind_noises_density(self, length: int = 10, **kwargs) -> pd.Series:
        """args : high, low"""
        arg, kwarg = self._get_column_(locals(), *FILED.HL)
        return BtFunc.noises_density(*arg, **kwarg)

    # ER效率系数

    def btind_noises_er(self, length: int = 10, **kwargs) -> pd.Series:
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return BtFunc.noises_er(*arg, **kwarg)

    # fractal dimension 分型维度

    def btind_noises_fd(self, length: int = 10, **kwargs) -> pd.Series:
        """args : high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return BtFunc.noises_fd(*arg, **kwarg)

    def btind_kama(self, length=None, fast=None, slow=None, drift=None, offset=None, **kwargs):
        """Indicator: Kaufman's Adaptive Moving Average (KAMA)
        args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return BtFunc.kama(*arg, **kwarg)

    def btind_mama(self, fastlimit=0.6185, slowlimit=0.06185, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return BtFunc.mama(*arg, **kwarg)

    def btind_pmax(self, length=14, mult=1.6185, mode='hma', dev='stdev', **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return BtFunc.pmax(*arg, **kwarg)

    def btind_pmax2(self, length=14, mult=1.6185, mode='hma', dev='stdev', **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return BtFunc.pmax2(*arg, **kwarg)

    def btind_pmax3(self, length=14, mult=1.6185, mode='hma', dev='stdev', **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return BtFunc.pmax3(*arg, **kwarg)

    def btind_pv(self, length=10, **kwargs):
        """args : close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return BtFunc.pv(*arg, **kwarg)

    def btind_realized(self, length: int = 10, **kwargs):
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return BtFunc.realized(*arg, **kwarg)

    def btind_rsrs(self, length: int = 10, method='r1', weights=True, **kwargs):
        arg, kwarg = self._get_column_(locals(), *FILED.HLV)
        return BtFunc.rsrs(*arg, **kwarg)

    def btind_savitzky_golay(self, window_length: int = 10, polyorder: int = 2, deriv: int = 0, delta: float = 1, axis: int = -1, mode: str = 'interp', cval: float = 0, **kwargs):
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return BtFunc.savitzky_golay(*arg, **kwarg)

    def btind_supertrend(self, length=14, multiplier=2., weights=2., **kwargs):
        """args:high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return BtFunc.supertrend(*arg, **kwarg)

    def btind_zigzag(self, up_thresh: float = 0., down_thresh: float = 0., multiplier: float = 1., **kwargs) -> pd.Series:
        """args : high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return ZigZag.zigzag(*arg, **kwarg)

    def btind_zigzag_full(self, up_thresh: float = 0., down_thresh: float = 0., multiplier: float = 1., **kwargs) -> pd.Series:
        """args : high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return ZigZag.zigzag_full(*arg, **kwarg)

    def btind_zigzag_modes(self, up_thresh: float = 0., down_thresh: float = 0., multiplier: float = 1., **kwargs) -> pd.Series:
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return ZigZag.zigzag_modes(*arg, **kwarg)

    def btind_zigzag_returns(self, up_thresh: float = 0., down_thresh: float = 0., multiplier: float = 1., limit: bool = True, **kwargs) -> pd.Series:
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return ZigZag.zigzag_returns(*arg, **kwarg)

    def btind_zigzag_support_resistance(self, up_thresh: float = 0., down_thresh: float = 0., multiplier: float = 1., **kwargs) -> pd.DataFrame:
        """ZigZag 支撑 / 阻力线（两列：support / resistance）✓

        args : high, low, close

        * 最近一个**低点**转折 → support = 该低点价格（直到下一个高点出现）
        * 最近一个**高点**转折 → resistance = 该高点价格（直到下一个低点出现）
        """
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return ZigZag.zigzag_support_resistance(*arg, **kwarg)

    def btind_AndeanOsc(self, length: int = 14, signal_length: int = 9, **kwargs) -> pd.DataFrame:
        """args :open,close"""
        arg, kwarg = self._get_column_(locals(), *FILED.OC)
        return BtFunc.AndeanOsc(*arg, **kwarg)

    def btind_Coral_Trend_Candles(self, smooth: int = 9., mult: float = .4, **kwargs) -> pd.Series:
        """args :close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return BtFunc.Coral_Trend_Candles(*arg, **kwarg)

    def btind_signal_returns_stats(self, close=None, n: int = 1, **kwargs):
        """args :close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return BtFunc.signal_returns_stats(*arg, **kwarg)

    def btind_calculate_trend_probabilities(self, window_length=60,
                                            up_threshold=0.001,
                                            down_threshold=-0.001, **kwargs):
        """args :close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return BtFunc.calculate_trend_probabilities(*arg, **kwarg)

    def btind_gap_ratio(self, length=20, **kwargs):
        "args:open,high,low,close"
        arg, kwarg = self._get_column_(locals(), *FILED.OHLC)
        return BtFunc.gap_ratio(*arg, **kwarg)

    def btind_vwap_window(self, window=20, offset=None, **kwargs):
        """args:high, low, close, volume"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLCV)
        return BtFunc.vwap_window(*arg, **kwarg)

    def btind_vwap_volume_based(self, volume_quantile=0.25, lookback=100, offset=None, **kwargs):
        """args:high, low, close, volume"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLCV)
        return BtFunc.vwap_volume_based(*arg, **kwarg)

    def btind_gaussian_smoothed(self, window: int = 11, **kwargs):
        """args:close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return BtFunc.gaussian_smoothed(*arg, **kwarg)

    def btind_varma(self, length: int = 10, var_length: int = 10, **kwargs):
        """args :close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return BtFunc.varma(*arg, **kwarg)

    def btind_rsswma(self, length: int = 10, **kwargs):
        """args :close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return BtFunc.rsswma(*arg, **kwarg)

    def btind_pivot_high(self, left: int = 5, right: int = 5, **kwargs):
        """args :high"""
        arg, kwarg = self._get_column_(locals(), *FILED.H)
        return BtFunc.pivot_high(*arg, **kwarg)

    def btind_pivot_low(self, left: int = 5, right: int = 5, **kwargs):
        """args :low"""
        arg, kwarg = self._get_column_(locals(), *FILED.L)
        return BtFunc.pivot_low(*arg, **kwarg)

    def btind_linreg_slope(self, length: int = 10, **kwargs):
        """args :close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return BtFunc.linreg_slope(*arg, **kwarg)

    def btind_vwap_high(self, length: int = 10, **kwargs):
        """args :high, close, volume"""
        arg, kwarg = self._get_column_(locals(), *FILED.HCV)
        return BtFunc.vwap_high(*arg, **kwarg)

    def btind_vwap_low(self, length: int = 10, **kwargs):
        """args :low, close, volume"""
        arg, kwarg = self._get_column_(locals(), *FILED.LCV)
        return BtFunc.vwap_low(*arg, **kwarg)

    def btind_divergence(self, kline: pd.DataFrame = None,
                         pivot_period: int = 5, div_type: str = 'Regular',
                         max_bars: int = 100, **kwargs):
        # 必须在 _get_column_ 之前取出: 否则 _source_for_ind 会被 get_data() 解包成 pandas
        source = kwargs.pop("_source_for_ind", None)
        arg, kwarg = self._get_column_(locals(), *FILED.C)

        name = ""
        if isminibtobject(source):
            # source 即内置指标对象(IndSeries/IndFrame/Line/KLine)
            if hasattr(source, "lines") and source.lines:
                name = getattr(source, "ind_name", "") or getattr(
                    source, "sname", "")
            elif getattr(self, "name", ""):
                name = getattr(source, "name", "") or ""
            # 取原始内置 K 线框架对象(用于 pivot 的 high/low)
            kobj = getattr(source, "kline", None)
            if kobj is None:
                kobj = getattr(source, "source_object", None)
            if kobj is not None:
                kline = kobj

        # _get_column_ 已把 kline 转成 pandas, 这里补回框架 KLine 对象
        kwarg["kline"] = kline
        data = BtFunc.divergence(*arg, **kwarg)

        if name:
            if "_" in name:
                name = "_".join(name.split("_")[1:])
            data = data.rename(columns={
                "ind_divergenc": f"{name}_divergenc",
                "ind_div": f"{name}_div",
            })
        return data

    def btind_markov_state(self, length: int = 20,
                           bull_thresh: float = 0.02,
                           bear_thresh: float = -0.02, **kwargs):
        """马尔可夫市场状态模型：1=看涨 / 0=震荡 / -1=看空

        所需字段：close
        底层：`BtFunc.markov_state`（滚动收益率阈值分类）
        """
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return BtFunc.markov_state(*arg, **kwarg)

    def btind_markov_transition(self, length: int = 20,
                                lookback: int = 252,
                                bull_thresh: float = 0.02,
                                bear_thresh: float = -0.02,
                                mult: float = 0.0, **kwargs):
        """马尔可夫转移矩阵：每 bar 的 p00…p22（所需字段：close）"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return BtFunc.markov_transition(*arg, **kwarg)

    def btind_markov_forecast(self, length: int = 20, lookback: int = 252,
                              steps: int = 1, bull_thresh: float = 0.02,
                              bear_thresh: float = -0.02,
                              mult: float = 0.0, **kwargs):
        """马尔可夫多步概率：bull_prob / bear_prob / sideways_prob（close）"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return BtFunc.markov_forecast(*arg, **kwarg)

    def btind_markov_stationary(self, length: int = 20,
                                lookback: int = 252,
                                bull_thresh: float = 0.02,
                                bear_thresh: float = -0.02,
                                mult: float = 0.0, **kwargs):
        """马尔可夫平稳分布：bull / bear / sideways（close）"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return BtFunc.markov_stationary(*arg, **kwarg)

    def btind_markov_signal(self, length: int = 20, lookback: int = 252,
                            bull_thresh: float = 0.02,
                            bear_thresh: float = -0.02,
                            mult: float = 0.0, **kwargs):
        """马尔可夫交易信号：signal / position（close）"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return BtFunc.markov_signal(*arg, **kwarg)

    def btind_hmm_state(self, n_states: int = 3, n_iter: int = 20,
                        max_bars: int = 2000, **kwargs):
        """高斯 HMM 隐藏状态：hmm_state + 三状态后验概率（close）"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return BtFunc.hmm_state(*arg, **kwarg)

    # Pine指标
    def pine_normalize(self, lo=0.0, hi=1.0, **kwargs):
        """MLExtensions normalize: 扩展窗口历史 min/max 归一化
        所需字段：close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return PineFunc.normalize(*arg,  **kwarg)

    def pine_cci(self, n: int = 10, **kwargs):
        """Pine ta.cci: (src - sma) / (0.015 * mean|src - sma|)
        所需字段：close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return PineFunc.cci(*arg, **kwarg)

    def pine_wavetrend(self, n1=10, n2=11, talib: bool | None = None, **kwargs):
        """Pine ta.wavetrend: 波形趋势
        所需字段：high,low,close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return PineFunc.wavetrend(*arg, **kwarg)

    def pine_rma(self, n=20, **kwargs):
        """Pine ta.rma: alpha=1/n, 以最初 n 个非NaN值的 SMA 播种, 之后递归
        所需字段：close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return PineFunc.rma(*arg, **kwarg)

    def pine_ema(self, n=20, **kwargs):
        """Pine ta.ema: 首值播种 EMA（alpha=2/(n+1)）
        所需字段：close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return PineFunc.ema(*arg, **kwarg)

    def pine_adx_wilder(self, n=20, **kwargs):
        """MLExtensions 风格的 Wilder ADX (累加器平滑 + rma)
        所需字段：high,low,close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return PineFunc.adx_wilder(*arg, **kwarg)

    def pine_barssince(self, **kwargs):
        """Pine ta.barssince: 距上次 cond 为 True 的 bar 数, 从未发生为 NaN
        所需字段：close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return PineFunc.barssince(*arg, **kwarg)

    def pine_rsi(self, n=20, **kwargs):
        """Pine ta.rsi: Wilder 平滑 RSI
        所需字段：close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return PineFunc.rsi(*arg, **kwarg)

    # ==================== Pine ta.* 全量补全 ====================
    # 约定：本段每个 pine_xxx 的参数名与 PineFunc.xxx 完全一致，
    # 这样 _get_column_(locals(), ...) 收集到的同名局部变量会作为关键字
    # 直接透传给 PineFunc，无需逐个映射。

    # ---- 均线 / 平滑 ----
    def pine_sma(self, length=10, **kwargs):
        """Pine ta.sma: 简单移动平均。所需字段：close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return PineFunc.sma(*arg, **kwarg)

    def pine_wma(self, length=10, **kwargs):
        """Pine ta.wma: 线性加权移动平均。所需字段：close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return PineFunc.wma(*arg, **kwarg)

    def pine_hma(self, length=10, **kwargs):
        """Pine ta.hma: Hull 移动平均。所需字段：close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return PineFunc.hma(*arg, **kwarg)

    def pine_vwma(self, length=20, **kwargs):
        """Pine ta.vwma: 成交量加权移动平均。所需字段：close, volume"""
        arg, kwarg = self._get_column_(locals(), *FILED.CV)
        return PineFunc.vwma(*arg, **kwarg)

    def pine_swma(self, **kwargs):
        """Pine ta.swma: 对称加权均线。所需字段：close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return PineFunc.swma(*arg, **kwarg)

    def pine_alma(self, length=9, offset=0.85, sigma=6.0, **kwargs):
        """Pine ta.alma: Arnaud Legoux 均线。所需字段：close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return PineFunc.alma(*arg, **kwarg)

    def pine_linreg(self, length=14, offset=0, **kwargs):
        """Pine ta.linreg: 线性回归末端值。所需字段：close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return PineFunc.linreg(*arg, **kwarg)

    def pine_median(self, length=10, **kwargs):
        """Pine ta.median: 滚动中位数。所需字段：close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return PineFunc.median(*arg, **kwarg)

    # ---- 变换 / 差分 ----
    def pine_cum(self, **kwargs):
        """Pine ta.cum: 累计和。所需字段：close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return PineFunc.cum(*arg, **kwarg)

    def pine_change(self, length=1, **kwargs):
        """Pine ta.change: source - source[length]。所需字段：close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return PineFunc.change(*arg, **kwarg)

    def pine_roc(self, length=1, **kwargs):
        """Pine ta.roc: 变动率（%）。所需字段：close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return PineFunc.roc(*arg, **kwarg)

    def pine_mom(self, length=1, **kwargs):
        """Pine ta.mom: 动量。所需字段：close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return PineFunc.mom(*arg, **kwarg)

    def pine_cog(self, length=10, **kwargs):
        """Pine ta.cog: 重心振荡器。所需字段：close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return PineFunc.cog(*arg, **kwarg)

    def pine_range(self, length=10, **kwargs):
        """Pine ta.range: highest - lowest。所需字段：close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return PineFunc.range(*arg, **kwarg)

    # ---- 波动率 / 统计 ----
    def pine_tr(self, handle_na=False, **kwargs):
        """Pine ta.tr: 真实波幅。所需字段：high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return PineFunc.tr(*arg, **kwarg)

    def pine_atr(self, length=14, handle_na=True, **kwargs):
        """Pine ta.atr: rma(tr(true), length)。所需字段：high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return PineFunc.atr(*arg, **kwarg)

    def pine_stdev(self, length=10, biased=True, **kwargs):
        """Pine ta.stdev: 标准差。所需字段：close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return PineFunc.stdev(*arg, **kwarg)

    def pine_variance(self, length=10, biased=True, **kwargs):
        """Pine ta.variance: 方差。所需字段：close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return PineFunc.variance(*arg, **kwarg)

    def pine_dev(self, length=10, **kwargs):
        """Pine ta.dev: 平均绝对偏差。所需字段：close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return PineFunc.dev(*arg, **kwarg)

    def pine_correlation(self, b=None, length=10, **kwargs):
        """Pine ta.correlation: 滚动皮尔逊相关。所需字段：close（b 为第二序列）"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        b = kwarg.pop('b', b)
        length = kwarg.pop('length', length)
        return PineFunc.correlation(arg[0], b, length, **kwarg)

    def pine_percentrank(self, length=10, **kwargs):
        """Pine ta.percentrank: 百分位排名。所需字段：close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return PineFunc.percentrank(*arg, **kwarg)

    def pine_percentile_nearest_rank(self, length=10, percentage=50.0, **kwargs):
        """Pine ta.percentile_nearest_rank: 最近秩百分位值。所需字段：close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return PineFunc.percentile_nearest_rank(*arg, **kwarg)

    # ---- 极值 ----
    def pine_highest(self, length=10, **kwargs):
        """Pine ta.highest: 窗口最高值。所需字段：close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return PineFunc.highest(*arg, **kwarg)

    def pine_lowest(self, length=10, **kwargs):
        """Pine ta.lowest: 窗口最低值。所需字段：close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return PineFunc.lowest(*arg, **kwarg)

    def pine_highestbars(self, length=10, **kwargs):
        """Pine ta.highestbars: 距最高值的 bar 数。所需字段：close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return PineFunc.highestbars(*arg, **kwarg)

    def pine_lowestbars(self, length=10, **kwargs):
        """Pine ta.lowestbars: 距最低值的 bar 数。所需字段：close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return PineFunc.lowestbars(*arg, **kwarg)

    def pine_max(self, b=None, **kwargs):
        """Pine ta.max: 逐点较大值。所需字段：close（b 为第二序列/标量）"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        b = kwarg.pop('b', b)
        return PineFunc.max(arg[0], b, **kwarg)

    def pine_min(self, b=None, **kwargs):
        """Pine ta.min: 逐点较小值。所需字段：close（b 为第二序列/标量）"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        b = kwarg.pop('b', b)
        return PineFunc.min(arg[0], b, **kwarg)

    # ---- 交叉 / 逻辑 ----
    def pine_cross(self, b=None, **kwargs):
        """Pine ta.cross: 双向穿越。所需字段：close（b 为第二序列）"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        b = kwarg.pop('b', b)
        return PineFunc.cross(arg[0], b, **kwarg)

    def pine_crossover(self, b=None, **kwargs):
        """Pine ta.crossover: 上穿。所需字段：close（b 为第二序列）"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        b = kwarg.pop('b', b)
        return PineFunc.crossover(arg[0], b, **kwarg)

    def pine_crossunder(self, b=None, **kwargs):
        """Pine ta.crossunder: 下穿。所需字段：close（b 为第二序列）"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        b = kwarg.pop('b', b)
        return PineFunc.crossunder(arg[0], b, **kwarg)

    def pine_rising(self, length=1, **kwargs):
        """Pine ta.rising: 连续上涨。所需字段：close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return PineFunc.rising(*arg, **kwarg)

    def pine_falling(self, length=1, **kwargs):
        """Pine ta.falling: 连续下跌。所需字段：close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return PineFunc.falling(*arg, **kwarg)

    def pine_valuewhen(self, cond=None, occurrence=0, **kwargs):
        """Pine ta.valuewhen: 条件成立时的 source（默认 close）。所需字段：close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        cond = kwarg.pop('cond', cond)
        return PineFunc.valuewhen(cond, arg[0], occurrence)

    def pine_pivothigh(self, leftbars=5, rightbars=5, **kwargs):
        """Pine ta.pivothigh: 摆动高点。所需字段：close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return PineFunc.pivothigh(*arg, **kwarg)

    def pine_pivotlow(self, leftbars=5, rightbars=5, **kwargs):
        """Pine ta.pivotlow: 摆动低点。所需字段：close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return PineFunc.pivotlow(*arg, **kwarg)

    # ---- 振荡器 ----
    def pine_cmo(self, length=14, **kwargs):
        """Pine ta.cmo: Chande 动量振荡器。所需字段：close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return PineFunc.cmo(*arg, **kwarg)

    def pine_wpr(self, length=14, **kwargs):
        """Pine ta.wpr: Williams %R。所需字段：high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return PineFunc.wpr(*arg, **kwarg)

    def pine_mfi(self, length=14, **kwargs):
        """Pine ta.mfi: 资金流量指标。所需字段：high, low, close, volume"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLCV)
        return PineFunc.mfi(*arg, **kwarg)

    def pine_rci(self, length=14, **kwargs):
        """Pine ta.rci: 秩相关指数。所需字段：close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return PineFunc.rci(*arg, **kwarg)

    def pine_tsi(self, short_length=13, long_length=25, **kwargs):
        """Pine ta.tsi: 真实强度指数。所需字段：close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return PineFunc.tsi(*arg, **kwarg)

    def pine_accdist(self, **kwargs):
        """Pine ta.accdist: 累积/派发线。所需字段：high, low, close, volume"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLCV)
        return PineFunc.accdist(*arg, **kwarg)

    def pine_vwap(self, **kwargs):
        """Pine ta.vwap: 成交量加权均价。所需字段：high, low, close, volume"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLCV)
        return PineFunc.vwap(*arg, **kwarg)

    def pine_stoch(self, length=14, **kwargs):
        """Pine ta.stoch: 随机指标 %K。所需字段：high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return PineFunc.stoch(*arg, **kwarg)

    def pine_bbw(self, length=20, mult=2.0, **kwargs):
        """Pine ta.bbw: 布林带宽度。所需字段：close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return PineFunc.bbw(*arg, **kwarg)

    # ---- 多输出 ----
    def pine_bb(self, length=20, mult=2.0, **kwargs):
        """Pine ta.bb: 布林带（mid/upper/lower）。所需字段：close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return PineFunc.bb(*arg, **kwarg)

    def pine_macd(self, fast=12, slow=26, signal=9, **kwargs):
        """Pine ta.macd: MACD（macd/signal/hist）。所需字段：close"""
        arg, kwarg = self._get_column_(locals(), *FILED.C)
        return PineFunc.macd(*arg, **kwarg)

    def pine_sar(self, start=0.02, inc=0.02, maximum=0.2, **kwargs):
        """Pine ta.sar: 抛物线 SAR。所需字段：high, low"""
        arg, kwarg = self._get_column_(locals(), *FILED.HL)
        return PineFunc.sar(*arg, **kwarg)

    def pine_dmi(self, di_length=14, adx_length=14, **kwargs):
        """Pine ta.dmi: 动向指标（+DI/-DI/ADX）。所需字段：high, low, close"""
        arg, kwarg = self._get_column_(locals(), *FILED.HLC)
        return PineFunc.dmi(*arg, **kwarg)


# setattr(AnalysisIndicators, 'btta', property(lambda self: self._df.ta))
# setattr(SeriesIndicators, 'btta', property(lambda self: self._df.ta))
for atrk, atrv in CoreFunc.__dict__.items():
    if not atrk.startswith('_') and isinstance(atrv, Callable):
        setattr(AnalysisIndicators, atrk, atrv)
        setattr(SeriesIndicators, atrk, atrv)

AnalysisIndicators.__name__ = 'DataFrameIndicators'
# AnalysisIndicators.__bases__ = (LazyImport,) + AnalysisIndicators.__bases__
for name, attr in LazyImport.__dict__.items():
    if isinstance(attr, classmethod):
        setattr(AnalysisIndicators, name, attr)
        setattr(SeriesIndicators, name, attr)
