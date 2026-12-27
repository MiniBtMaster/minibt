"""LWC ``PriceScaleMode.Logarithmic`` 的 Python 重写。

对应 lightweight-charts 5.x 的 ``src/model/price-scale-conversions.ts``：

- ``toLog(price, logFormula)``       -> 价格轴坐标映射（显示层对数）
- ``fromLog(logical, logFormula)``   -> 逆映射
- ``logFormulaForPriceRange(range)`` -> 根据当前价格范围决定偏移量

注意：这和「实际对数」不同。这里的 ``to_log`` 是 LWC 显示层对数坐标
映射，**不会修改原始行情**；默认公式下 8000 -> 约 7.90309（log10+4），
而不是自然对数 ln(8000) ≈ 8.987。LWC 的坐标轴刻度显示仍通过
``from_log`` 还原成原始价格。
"""
from __future__ import annotations

from typing import Any, Iterable, Optional, Tuple

import numpy as np
import pandas as pd

#: lightweight-charts ``defLogFormula``
DEFAULT_LOGICAL_OFFSET = 4.0
DEFAULT_COORD_OFFSET = 0.0001

#: DataFrame 不传 columns 时，默认跳过这些非价格 / 元数据列
_NON_PRICE_COLUMNS = {
    'datetime', 'time', 'date', 'timestamp', 'symbol', 'duration',
    'volume', 'vol', 'price_tick', 'volume_multiple',
}


def log_formula_for_price_range(
        min_value: Optional[float],
        max_value: Optional[float],
) -> Tuple[float, float]:
    """LWC ``logFormulaForPriceRange`` 的等价实现。"""
    if min_value is None or max_value is None:
        return DEFAULT_LOGICAL_OFFSET, DEFAULT_COORD_OFFSET
    try:
        low = float(min_value)
        high = float(max_value)
    except (TypeError, ValueError):
        return DEFAULT_LOGICAL_OFFSET, DEFAULT_COORD_OFFSET
    if not (np.isfinite(low) and np.isfinite(high)):
        return DEFAULT_LOGICAL_OFFSET, DEFAULT_COORD_OFFSET
    diff = abs(high - low)
    if diff >= 1.0 or diff < 1e-15:
        return DEFAULT_LOGICAL_OFFSET, DEFAULT_COORD_OFFSET
    digits = int(np.ceil(abs(np.log10(diff))))
    logical_offset = DEFAULT_LOGICAL_OFFSET + digits
    coord_offset = 1.0 / (10.0 ** logical_offset)
    return float(logical_offset), float(coord_offset)


def to_log(
        price: Any,
        logical_offset: float = DEFAULT_LOGICAL_OFFSET,
        coord_offset: float = DEFAULT_COORD_OFFSET,
) -> Any:
    """LWC ``toLog``：``sign(p) * (log10(|p| + coordOffset) + logicalOffset)``。"""
    arr = np.asarray(price, dtype=np.float64)
    abs_value = np.abs(arr)
    safe = abs_value >= 1e-15
    result = np.zeros_like(abs_value, dtype=np.float64)
    # NaN 保持 NaN；0 / 极小值按 LWC 返回 0
    positive = safe & np.isfinite(abs_value)
    result[positive] = (
        np.log10(abs_value[positive] + float(coord_offset))
        + float(logical_offset)
    )
    result = np.where(arr < 0, -result, result)
    result = np.where(np.isnan(arr), np.nan, result)
    result = np.where(np.isinf(arr), arr, result)
    if np.isscalar(price):
        return float(result)
    return result


def from_log(
        logical: Any,
        logical_offset: float = DEFAULT_LOGICAL_OFFSET,
        coord_offset: float = DEFAULT_COORD_OFFSET,
) -> Any:
    """LWC ``fromLog``：``to_log`` 的逆映射。"""
    arr = np.asarray(logical, dtype=np.float64)
    abs_value = np.abs(arr)
    safe = abs_value >= 1e-15
    result = np.zeros_like(abs_value, dtype=np.float64)
    positive = safe & np.isfinite(abs_value)
    result[positive] = (
        np.power(10.0, abs_value[positive] - float(logical_offset))
        - float(coord_offset)
    )
    result = np.where(arr < 0, -result, result)
    result = np.where(np.isnan(arr), np.nan, result)
    result = np.where(np.isinf(arr), arr, result)
    if np.isscalar(logical):
        return float(result)
    return result


def _numeric_values(data: Any, columns: Optional[Iterable[str]] = None):
    if isinstance(data, pd.DataFrame):
        selected = list(columns) if columns is not None else [
            column for column in data.columns
            if str(column).lower() not in _NON_PRICE_COLUMNS
            and pd.api.types.is_numeric_dtype(data[column])
        ]
        return selected, data[selected].to_numpy(dtype=np.float64)
    if isinstance(data, pd.Series):
        return None, data.to_numpy(dtype=np.float64)
    return None, np.asarray(data, dtype=np.float64)


def lwc_log_transform(
        data: pd.Series | pd.DataFrame | np.ndarray,
        *,
        columns: Optional[Iterable[str]] = None,
        logical_offset: Optional[float] = None,
        coord_offset: Optional[float] = None,
) -> pd.Series | pd.DataFrame | np.ndarray:
    """把数据按 LWC ``PriceScaleMode.Logarithmic`` 的坐标映射变换。

    Parameters
    ----------
    data:
        ``pd.Series`` / ``pd.DataFrame`` / ``np.ndarray``。
    columns:
        DataFrame 要处理的列；None 时自动处理数值列，并跳过 datetime /
        volume / symbol 等非价格列。传入 OHLC 时推荐显式指定
        ``columns=['open', 'high', 'low', 'close']``。
    logical_offset, coord_offset:
        不传时按 LWC ``logFormulaForPriceRange`` 根据数据范围自动计算。

    Returns
    -------
    与输入同类型的数据；Series 保留 index/name，DataFrame 保留
    index/columns。只做数值映射，不修改输入。
    """
    selected, values = _numeric_values(data, columns)
    if values.size == 0:
        if isinstance(data, pd.DataFrame):
            return data.copy()
        if isinstance(data, pd.Series):
            return data.copy()
        return values

    if logical_offset is None or coord_offset is None:
        finite = values[np.isfinite(values)]
        if finite.size:
            lo, hi = float(np.nanmin(finite)), float(np.nanmax(finite))
            formula_logical, formula_coord = log_formula_for_price_range(lo, hi)
        else:
            formula_logical, formula_coord = log_formula_for_price_range(
                None, None)
        if logical_offset is None:
            logical_offset = formula_logical
        if coord_offset is None:
            coord_offset = formula_coord

    transformed = to_log(values, float(logical_offset), float(coord_offset))
    if isinstance(data, pd.DataFrame):
        out = data.copy()
        for index, column in enumerate(selected or []):
            out[column] = transformed[:, index]
        return out
    if isinstance(data, pd.Series):
        return pd.Series(transformed, index=data.index, name=data.name)
    return transformed
