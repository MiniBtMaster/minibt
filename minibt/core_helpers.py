# -*- coding: utf-8 -*-
"""core.py 纯辅助函数（P2-1 拆分；旧 core 仍 re-export 这些名字）。"""
from __future__ import annotations

from typing import Any, TYPE_CHECKING

import numpy as np
import pandas as pd

from .other import FILED

if TYPE_CHECKING:
    import pandas as _pd

    class BtObject(object):  # noqa
        _df: pd.DataFrame | pd.Series | None
        pandas_object: pd.DataFrame | pd.Series | None


def is_bt_ind_type(obj):
    """判断对象是否为BtIndType包含的类型"""
    type_name = type(obj).__name__
    return type_name in ['Line', 'IndFrame', 'IndSeries']


def isminibtobject(obj):
    type_name = type(obj).__name__
    return type_name in ["KLine", 'IndFrame', 'IndSeries', 'Line']


def get_factors_df(*factors):
    factors_df = pd.DataFrame()
    for factor in factors:
        if is_bt_ind_type(factor):
            lines = factor.lines
            if len(lines) == 1:
                factors_df[lines[0]] = factor.values
            else:
                factors_df = pd.concat([factors_df, factor], axis=1)
    return factors_df


def get_data(obj: BtObject | None = None) -> pd.Series | pd.DataFrame:
    # IndicatorClass->IndSeries,IndFrame
    if hasattr(obj, '_df'):
        # pyright: ignore[reportAssignmentType, reportOptionalMemberAccess]
        obj = obj._df
    # BtIndType,KLineType->pd.Series,pd.DataFrame
    if hasattr(obj, '_df'):
        # pyright: ignore[reportReturnType, reportOptionalMemberAccess]
        return obj._df
    elif hasattr(obj, 'pandas_object'):
        # pyright: ignore[reportReturnType, reportOptionalMemberAccess]
        return obj.pandas_object
    else:
        return obj  # pyright: ignore[reportReturnType]


def get_tqta_dataframe(obj: pd.Series | pd.DataFrame, columns: list[Any], **kwargs) -> pd.DataFrame:
    data = get_data(obj)  # pyright: ignore[reportArgumentType]
    if len(data.shape) > 1:
        data_cols = data.columns
        for col in columns:
            if col in data_cols:
                continue
            # 覆盖
            if col in kwargs:
                data[col] = list(kwargs.pop(col))
        assert set(data_cols).issuperset(
            columns), f"传入数据必须包含以下数据字段：{columns},或通过**kwargs进行传输。"
        return data  # pyright: ignore[reportReturnType]
    else:
        return pd.DataFrame(list(kwargs.pop(columns[0], data)), columns=columns)


# pyright: ignore[reportMissingTypeArgument]
def _get_column_(self, *args, source: bool = False) -> tuple[list[pd.Series], dict] | dict:
    """应用于pandas_ta

    参数:
        *args: (locals(), *默认字段) 或 (locals(),)
        source: 默认为 False; 为 True 时在返回的 kwarg 中附带原内置指标对象
                ``_source_for_ind``（框架对象 IndSeries/IndFrame/Line/KLine,
                不经 get_data() 解包）。这样调用方就能根据参数决定是否需要
                从生成该指标的框架对象上取数据。
    """
    local, *default_filed = args
    # pyright: ignore[reportMissingTypeArgument]
    kwargs: dict = local.pop('kwargs', {})
    # source=True: 先把原内置指标取出, 避免被 get_data() 解包成 pandas
    _source_for_ind = kwargs.pop('_source_for_ind', None) if source else None
    if 'open' in local:  # pandas_ta所有open参数都用open_
        local['open_'] = local.pop('open')
    if not default_filed:  # 没指定默认字段则返回
        out = {**local, **kwargs}
        if source:
            out['_source_for_ind'] = _source_for_ind
        return out
    data = kwargs.get('data', get_data(self))
    isdataframe = len(data.shape) > 1
    if not isdataframe and 'filed' not in kwargs:
        filed = default_filed
    else:
        filed = kwargs.pop('filed', default_filed)
        if isinstance(filed, str):
            filed = [filed,]
        assert len(filed) == len(
            default_filed), f"filed字段{filed}长度与默认字段{default_filed}长度不一致"

    # 优化：直接遍历字典，避免使用map和lambda函数
    for key, value in local.items():
        local[key] = get_data(value)
    for key, value in kwargs.items():
        kwargs[key] = get_data(value)

    args = {}
    for f in filed:
        args[f] = kwargs.pop(f, data[f] if isdataframe else data)

    # 优化：直接构建返回列表，避免使用列表推导式
    result = []
    for k, v in args.items():
        if k == "datetime":
            result.append(v)
        else:
            result.append(v.astype(np.float64))
    out = {**local, **kwargs}
    if source:
        out['_source_for_ind'] = _source_for_ind
    return result, out


# pyright: ignore[reportMissingTypeArgument]
def _ti_get_data(*args) -> tuple[list, dict]:
    values, kwargs = _get_column_(*args)
    values = [value.values.astype(np.float64) for value in values]
    return values, kwargs


def _get_data_(self, a) -> pd.Series:
    if isinstance(a, str):
        _a_frame = get_data(self)
        if len(_a_frame.shape) > 1:
            assert a in list(
                _a_frame.columns), f"{a}不在列表{list(_a_frame.columns)}中"
            a = _a_frame[a]
        else:
            a = _a_frame
    return a  # pyright: ignore[reportReturnType]


def _finta_get_data(self, **kwargs):
    if "filed" in kwargs:
        filed = kwargs.pop("filed")
        assert filed in FILED.OHLCV, f"{filed}字段不存在"
        data = self._df[:, filed].copy()
    else:
        data = kwargs.pop('close', self._df[FILED.OHLCV])
        data = data.copy()
    return data


