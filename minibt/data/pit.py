# -*- coding: utf-8 -*-
"""P3-4：PIT / as-of 数据切帧工具（可复现研究防未来函数）。"""
from __future__ import annotations

from typing import Any

import pandas as pd

__all__ = ['as_of_frame', 'frame_time_bounds', 'assert_no_future']


def _time_column(frame, time_col: str | None = None) -> str:
    if time_col and time_col in frame.columns:
        return str(time_col)
    for candidate in ('datetime', 'time', 'timestamp', 'date', 'index'):
        if candidate in frame.columns:
            return candidate
    raise ValueError('frame 缺少时间列（datetime/time/timestamp/date）')


def _normalized_time(value: Any) -> pd.Timestamp:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        raw = float(value)
        if raw > 1e17:
            return pd.Timestamp(int(raw // 10 ** 9), unit='s')
        if raw > 1e14:
            return pd.Timestamp(int(raw // 10 ** 6), unit='s')
        if raw > 1e11:
            return pd.Timestamp(int(raw // 10 ** 3), unit='s')
        return pd.Timestamp(int(raw), unit='s')
    return pd.to_datetime(value)


def as_of_frame(frame, as_of: Any, *, time_col: str | None = None,
                inclusive: bool = True, copy: bool = True):
    """截取 ``time <= as_of``（或 ``< as_of``）的 PIT 数据帧 ✓"""
    if frame is None or not isinstance(frame, pd.DataFrame):
        return frame
    column = _time_column(frame, time_col)
    cutoff = _normalized_time(as_of)
    values = frame[column]
    if pd.api.types.is_numeric_dtype(values) and not isinstance(
            frame[column].dtype, pd.DatetimeTZDtype):
        stamps = pd.to_datetime(
            [_normalized_time(item) for item in values.tolist()])
        mask = stamps <= cutoff if inclusive else stamps < cutoff
    else:
        stamps = pd.to_datetime(values, errors='coerce')
        mask = stamps <= cutoff if inclusive else stamps < cutoff
    mask = mask.fillna(False)
    result = frame.loc[mask]
    return result.copy() if copy else result


def frame_time_bounds(frame, *, time_col: str | None = None) -> dict[str, Any]:
    """返回 DataFrame 时间范围（空表返回空值）✓"""
    if frame is None or not isinstance(frame, pd.DataFrame) or frame.empty:
        return {'rows': 0, 'start': None, 'end': None}
    column = _time_column(frame, time_col)
    first = frame[column].iloc[0]
    last = frame[column].iloc[-1]
    return {'rows': int(len(frame)), 'start': first, 'end': last}


def assert_no_future(frame, as_of: Any, *, time_col: str | None = None) -> bool:
    """断言 frame 中没有晚于 as_of 的行（违反抛 ValueError）✓"""
    if frame is None or not isinstance(frame, pd.DataFrame) or frame.empty:
        return True
    trimmed = as_of_frame(frame, as_of, time_col=time_col)
    if len(trimmed) != len(frame):
        raise ValueError(
            f'发现未来数据：cutoff={as_of} 只允许 {len(trimmed)} 行，'
            f'实际 {len(frame)} 行')
    return True
