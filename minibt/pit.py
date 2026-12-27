# -*- coding: utf-8 -*-
"""**point-in-time（防未来函数）** 统一入口 —— 行情切帧 + 基本面披露日 ✓

两类 PIT 都在这里：

| 用途 | 函数 |
| --- | --- |
| 行情：只取 `time <= as_of` 的 bar | :func:`as_of_frame` / :func:`frame_time_bounds` / :func:`assert_no_future`（来自 `minibt.data.pit`）|
| 基本面：只取 `as_of` 当天**已经披露**的财报期次 | :func:`financials` / :func:`disclosure` |

回测里直接这么写（`as_of` 自动 = 当前这根 bar 的日期）::

    from minibt import Bt, Strategy, pit

    class MyStrategy(Strategy):
        def next(self):
            info = pit.financials('SSE.600519')   # ✅ 不会看到「当时还没公布」的财报
            ...

也可以自己给日期（复盘 / 手工核对）::

    pit.financials('SSE.600519', as_of='2026-06-30')

实现要点：

* `Bt` 在某条策略的循环**开始处**调 :func:`bind` 把这条策略绑进来
  （**线程本地** `threading.local` → 多线程跑不同策略不会串 ✓）；
* 每根 bar **零额外开销**：日期是**按需要值**的（只有真的问 `as_of` 才去读
  `btindex`）✓；
* 不在回测里又不传 `as_of` → **不过滤**，但会在结果里写 `pit_warning`
  （不默默当成已做 PIT ✓）。
"""
from __future__ import annotations

import datetime as _dt
import threading
from typing import Any

from .data.pit import (as_of_frame, assert_no_future,  # noqa: F401
                       frame_time_bounds)

__all__ = ['financials', 'disclosure', 'clock', 'active', 'bind', 'unbind',
           'day_of', 'as_of_frame', 'frame_time_bounds', 'assert_no_future']

#: 当前线程正在跑的策略（`Bt` 在循环开始处绑定 ✓）
_LOCAL = threading.local()


# ---------------------------------------------------------------- 时钟
def bind(strategy: Any) -> None:
    """把「当前正在跑的策略」绑进来（`Bt` 自动调；一般不用自己调）✓"""
    _LOCAL.strategy = strategy


def unbind() -> None:
    """解绑（回测结束后）✓"""
    _LOCAL.strategy = None


def active() -> Any:
    """当前线程绑的策略（没有 → None）✓"""
    return getattr(_LOCAL, 'strategy', None)


def clock() -> str:
    """当前 bar 的日期（`YYYY-MM-DD`）；没绑策略 / 拿不到 → 空串 ✓"""
    strategy = active()
    if strategy is None:
        return ''
    getter = getattr(strategy, '_pit_now', None)
    if not callable(getter):
        return ''
    try:
        return str(getter() or '')
    except Exception:                                            # noqa: BLE001
        return ''


# ---------------------------------------------------------------- 时间归一
def day_of(value: Any) -> str:
    """任意时间值 → `YYYY-MM-DD`（认不出 → 空串）✓

    支持 `datetime` / `date` / pandas `Timestamp` / `numpy.datetime64` /
    unix 秒·毫秒·微秒·纳秒 / `YYYY-MM-DD` 字符串。
    """
    if value is None:
        return ''
    if isinstance(value, _dt.datetime):
        return value.strftime('%Y-%m-%d')
    if isinstance(value, _dt.date):
        return value.isoformat()
    text = str(value).strip()
    if not text or text.lower() in ('nan', 'nat', 'none'):
        return ''
    head = text[:10]                       # 字符串 / numpy datetime64 ✓
    if len(head) == 10 and head[4] == '-' and head[7] == '-':
        return head
    try:
        number = float(text)
    except (TypeError, ValueError):
        return ''
    if number != number or number <= 0:                          # NaN / 负数
        return ''
    unit = ('s' if number < 1e11 else 'ms' if number < 1e14 else
            'us' if number < 1e17 else 'ns')
    try:
        import pandas as _pd
        return _pd.Timestamp(number, unit=unit).strftime('%Y-%m-%d')
    except Exception:                                            # noqa: BLE001
        return ''


# ---------------------------------------------------------------- 基本面
def financials(symbol: str, as_of: Any = None, limit: int = 8
               ) -> dict[str, Any]:
    """**point-in-time** 财务摘要 ✓

    * `as_of` 不传 → 用当前 bar 的日期（回测里就是「当时」）；
    * 传 `as_of='2026-06-30'` → 只用**披露日 <= 那天**的报告期；
    * 结果里的 `pit{kept, dropped, estimated, unknown}` 可审计；
    * 没绑策略又没传 `as_of` → 不过滤，但给一条 `pit_warning`。
    """
    from .desk.info import providers

    day = day_of(as_of) if as_of not in (None, '') else clock()
    payload = providers.financials_as_of(symbol, as_of=day or '', limit=limit)
    if not day and isinstance(payload, dict):
        payload = dict(payload)
        payload['pit_warning'] = (
            '没有 as_of（也不在回测循环里）→ **未做 point-in-time 过滤**；'
            "回测里请在 next() 里调用，或显式传 as_of='YYYY-MM-DD'")
    return payload


def disclosure(symbol: str, periods: Any = None, limit: int = 8
               ) -> dict[str, dict[str, Any]]:
    """每个报告期的**披露日**：`{期间: {'date', 'estimated', 'source'}}` ✓

    `periods` 不传 → 先取财务摘要里的期次列表。
    """
    from .desk.info import providers

    rows = [str(item) for item in (periods or []) if str(item)]
    if not rows:
        payload = providers.fetch_stock_financials(symbol, limit=limit)
        rows = [str(item) for item in (payload.get('periods') or [])]
    if not rows:
        return {}
    return providers.fetch_disclosure_dates(symbol, rows)
