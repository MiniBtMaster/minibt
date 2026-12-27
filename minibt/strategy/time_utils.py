# -*- coding: utf-8 -*-
"""数值时间戳 → 本地 naive datetime（从 strategy/base.py 拆出的纯工具）。"""
from __future__ import annotations

from datetime import datetime

import numpy as np
import pandas as pd

__all__ = ['_numeric_time_unit', '_numeric_to_datetime']

#: 数值时间戳的「量级 → pandas unit」（秒 / 毫秒 / 微秒 / 纳秒 ✓）
_NUMERIC_TIME_UNITS = ((1e17, 'ns'), (1e14, 'us'), (1e11, 'ms'))


def _numeric_time_unit(value) -> str:
    """数值时间戳 → ``pd.to_datetime(unit=...)`` 的单位 ✓

    * 天勤 / 本地 CSV 存纳秒 epoch（~1.7e18）；秒/毫秒/微秒/纳秒都按量级识别。
    """
    try:
        amount = abs(float(value))
    except (TypeError, ValueError):
        return 's'
    if not np.isfinite(amount) or amount == 0:
        return 's'
    for limit, unit in _NUMERIC_TIME_UNITS:
        if amount >= limit:
            return unit
    return 's'


def _numeric_to_datetime(values) -> pd.Series:
    """数值 epoch 列（秒 / 毫秒 / 微秒 / 纳秒）→ **本地时区的 naive datetime** ✓"""
    numeric = pd.to_numeric(values, errors='coerce')
    finite = numeric.dropna()
    unit = _numeric_time_unit(finite.iloc[0] if len(finite) else 0)
    utc = pd.to_datetime(numeric, unit=unit, utc=True)
    local = datetime.now().astimezone().tzinfo
    try:
        return utc.dt.tz_convert(local).dt.tz_localize(None)
    except Exception:                                        # noqa: BLE001
        return utc.dt.tz_localize(None)
