# -*- coding: utf-8 -*-
"""core.py alpha 辅助函数（P2-1 拆分；旧 core 仍 re-export）。"""
from __future__ import annotations

import inspect as _inspect

import numpy as np
import pandas as pd

from ..core_helpers import _get_column_, get_data
from ..other import FILED
from ..ta_ import _LazyModule

_ALPHA_SIGNATURE_CACHE: dict = {}


def alpha_apply(core, name: str, local: dict, **kwargs):
    """调用 `alpha.<NAME>`（数据源 = `FILED.C`，和 `pta_*` 完全一致）✓

    * 第一个数组参数（alpha 的 `input` / `price` / `a` / `y` …）**固定取
      `close`**：`_get_column_(locals(), *FILED.C)`（KLine → `close`，
      IndSeries → 它自己），所以方法签名里没有 `input='close'` 这种参数 ✓
    * 其余数组参数（`benchmark` / `dividend` / `b` …）由调用方传
      `pd.Series` / `np.ndarray`；标量参数按 alpha 签名决定是否广播；
    * 返回 `pd.Series`（对齐源数据索引）✓
    """
    alpha = _LazyModule("alpha")
    try:
        func = getattr(alpha, name)
    except Exception as error:                                   # noqa: BLE001
        raise RuntimeError(
            "Alpha 指标需要安装 py-alpha-lib："
            "py -3.12 -m pip install py-alpha-lib") from error
    arg, kwarg = _get_column_(core, dict(local or {}), *FILED.C)
    merged = {**(kwarg or {}), **(kwargs or {})}
    annotations = _alpha_signature(name)
    try:
        index = get_data(core).index
    except Exception:                                            # noqa: BLE001
        index = None
    params: dict = {}
    first = True
    size = 0
    window_names = {'periods', 'period', 'ns', 'weight', 'n', 'm', 'k',
                    'bins', 'q', 'amount'}
    for param, annotation in annotations.items():
        value = merged.get(param)
        wants_array = not _alpha_is_scalar(annotation)
        if first and wants_array:
            # 第一个数组参数 ← FILED.C（close）✓
            arrays = arg if isinstance(arg, (list, tuple)) else [arg]
            params[param] = _alpha_array(arrays[0])
            size = int(len(params[param]))
            first = False
            continue
        if wants_array:
            if value is None:
                raise ValueError(
                    f'alpha.{name} 需要参数 {param}（pd.Series / np.ndarray）')
            # ★ 窗口类参数（`MA_V(periods)` / `DMA_V(weight)` …）alpha 要**数组**：
            #   传标量时按长度广播（int → uint64，float → float64）✓
            if param in window_names and isinstance(
                    value, (int, float)) and not isinstance(value, bool):
                dtype = np.uint64 if isinstance(value, int) else np.float64
                params[param] = np.full(max(1, size), value, dtype=dtype)
                continue
            params[param] = _alpha_array(value)
            continue
        # ---- 标量参数 ----
        if isinstance(value, (pd.Series, np.ndarray, list, tuple)):
            flat = np.asarray(value).ravel()
            value = flat[0] if flat.size else value
        if value is None:
            continue
        params[param] = value
    values = np.asarray(func(**params))
    if values.dtype == np.bool_:
        values = values.astype(np.float64)
    if index is not None and len(values) == len(index):
        return pd.Series(values, index=index)
    return pd.Series(values)

def _alpha_array(value) -> np.ndarray:
    """任意序列 → `np.ndarray(float64)` ✓"""
    data = value.to_numpy() if hasattr(value, "to_numpy") else value
    return np.asarray(data, dtype=np.float64)

def _alpha_is_scalar(annotation: str) -> bool:
    """注解是不是标量（`int` / `float` / `bool` / `str`）✓

    `inspect` 拿到的既可能是字符串 `'int'`，也可能是 `<class 'int'>`。
    """
    text = str(annotation or '').strip().rstrip('>').strip()
    return text in ('int', 'float', 'bool', 'str') or text.endswith(
        ("'int'", "'float'", "'bool'", "'str'"))

def _alpha_signature(name: str) -> dict:
    """`alpha.<NAME>` 每个参数的注解串（`'A'` / `'int'` / `'float'`）✓"""
    cached = _ALPHA_SIGNATURE_CACHE.get(name)
    if cached is not None:
        return cached
    out: dict = {}
    try:
        import inspect as _inspect

        from ..ta_ import _LazyModule
        func = getattr(_LazyModule('alpha'), name)
        for param in _inspect.signature(func).parameters.values():
            out[param.name] = str(param.annotation)
    except Exception:                                            # noqa: BLE001
        out = {}
    _ALPHA_SIGNATURE_CACHE[name] = out
    return out

