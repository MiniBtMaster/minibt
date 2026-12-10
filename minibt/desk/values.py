"""数值 / 字段读取小工具（app / commands_trade 共用）。"""
from __future__ import annotations

import math
from typing import Any


def _num_local(value):
    """安全转 float：None / 非法 / **NaN** → None ✓（NaN 会让 int() 抛异常 ✗）"""
    try:
        if value is None:
            return None
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _field_local(item, key, default=None):
    if isinstance(item, dict):
        return item.get(key, default)
    return getattr(item, key, default)


def _field_any_local(item, names, default=None):
    """按**多个别名**取字段（天勤 pos_long / volume_long 都认 ✓）"""
    for name in names:
        value = _field_local(item, name)
        if value is not None:
            return value
    return default



def _book_pair(price, volume) -> dict[str, Any]:
    return {'price': _num_local(price), 'volume': _num_local(volume)}


def _book_info(quote) -> dict[str, Any]:
    """12 个字段（与 `quote-panel.ts` 的 INFO_FIELDS 对齐 ✓）"""
    last = _num_local(getattr(quote, 'last_price', None))
    pre_settle = _num_local(getattr(quote, 'pre_settlement', None))
    pre_close = _num_local(getattr(quote, 'pre_close', None))
    base = pre_settle if pre_settle else pre_close
    chg = (last - base) if (last is not None and base) else None
    return {
        'last': last, 'chg': chg,
        'chg_pct': (chg / base * 100.0) if (chg is not None and base) else None,
        'pre_settlement': pre_settle,
        'settlement': _num_local(getattr(quote, 'settlement', None)),
        'open': _num_local(getattr(quote, 'open', None)),
        'high': _num_local(getattr(quote, 'highest', None)),
        'low': _num_local(getattr(quote, 'lowest', None)),
        'volume': _num_local(getattr(quote, 'volume', None)),
        'open_interest': _num_local(getattr(quote, 'open_interest', None)),
        'amount': _num_local(getattr(quote, 'amount', None)),
    }
