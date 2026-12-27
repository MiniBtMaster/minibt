"""A8：告警评估门控（纯函数，可单测）✓

只基于 **live 已闭合 bar** 评估；回放 / 历史补齐 / 恢复期只建基线不触发；
同一 bar 的触发标记会随告警持久化，重启后不重复通知。
"""
from __future__ import annotations

import time
from typing import Any


def info_bar_time(info: dict[str, Any] | None) -> int:
    """当前图表最后一根 bar 的时间（unix 秒；没有 → 0）✓"""
    if not isinstance(info, dict):
        return 0
    try:
        value = int(info.get('_kline_time') or 0)
    except (TypeError, ValueError):
        value = 0
    if value > 0:
        return value
    for record in [info.get('_last_frame')] + list(
            (info.get('_cell_frames') or {}).values()):
        stamp = _record_bar_time(record)
        if stamp > 0:
            return stamp
    return 0


def _record_bar_time(record: Any) -> int:
    """`(symbol, cycle, frame)` 缓存 → 最后一根 bar 时间 ✓"""
    if not isinstance(record, (tuple, list)) or len(record) < 3:
        return 0
    frame = record[2]
    if frame is None:
        return 0
    try:
        if hasattr(frame, 'empty') and bool(frame.empty):
            return 0
        column = frame['datetime']
        raw = column.iloc[-1] if hasattr(column, 'iloc') else list(column)[-1]
    except Exception:                                        # noqa: BLE001
        return 0
    try:
        stamp = int(raw)
        if stamp > 10 ** 12:
            return stamp // 1_000_000_000
        if stamp > 0:
            return stamp
    except (TypeError, ValueError):
        pass
    try:
        value = int(getattr(raw, 'value', 0) or 0)
        if value > 0:
            return value // 1_000_000_000
    except (TypeError, ValueError):
        pass
    return 0


def closed_bar_time(info: dict[str, Any] | None) -> int:
    """最近一次**已闭合** bar 的时间（由刷新节拍在 bar 切换时记录 ✓）"""
    if not isinstance(info, dict):
        return 0
    for key in ('_last_closed_time', '_last_bar_change_from'):
        try:
            value = int(info.get(key) or 0)
        except (TypeError, ValueError):
            value = 0
        if value > 0:
            return value
    return 0


def make_bar_key(alert: dict[str, Any], bar_time: int, cycle: int) -> str:
    symbol = str(alert.get('symbol') or '')
    page = str(alert.get('page') or '')
    cell = alert.get('cell')
    try:
        cell_text = str(int(cell)) if cell is not None else '0'
    except (TypeError, ValueError):
        cell_text = '0'
    return f'{symbol}|{page}|{cell_text}|{int(bar_time)}|{int(cycle)}'


def alert_live_gate(alert: dict[str, Any], info: dict[str, Any] | None,
                    *, replay: bool = False, history_loading: bool = False,
                    recovery: bool = False,
                    now: float | None = None) -> dict[str, Any]:
    """判断这条告警此刻是否允许触发 ✓

    返回 ``{allow, reason, bar_key, primed}``：
    * ``allow=False, primed=True``：恢复期 / 初始基线，只更新 prev 不通知；
    * ``allow=False, primed=False``：回放 / 历史 / 未闭合 / 重复 bar，直接跳过；
    * ``allow=True``：live 闭合 bar，可以判定并触发。
    """
    moment = time.time() if now is None else float(now)
    if replay:
        return {'allow': False, 'reason': 'replay', 'bar_key': '',
                'primed': False, 'prime_key': ''}
    current_bar = info_bar_time(info)
    if current_bar <= 0:
        # 没有 bar 上下文（老测试 / 纯本地模拟价）→ 保持旧行为 ✓
        return {'allow': True, 'reason': '', 'bar_key': '', 'primed': False,
                'prime_key': ''}
    try:
        cycle = max(1, int((info or {}).get('cycle')
                           or alert.get('cycle') or 60))
    except (TypeError, ValueError):
        cycle = 60
    until = 0.0
    try:
        until = float((info or {}).get('_alert_recovery_until') or 0.0)
    except (TypeError, ValueError):
        until = 0.0
    stale = bool((info or {}).get('_market_stale'))
    if history_loading or bool((info or {}).get('_history_loading')):
        return {'allow': False, 'reason': 'history', 'bar_key': '',
                'primed': True, 'prime_key': 'history'}
    if recovery or stale or (until and moment < until):
        return {'allow': False, 'reason': 'recovery', 'bar_key': '',
                'primed': True, 'prime_key': 'recovery'}
    closed = closed_bar_time(info)
    if closed <= 0:
        # 初始段 / 重启后第一根 live bar 还没闭合 → 只建基线 ✓
        return {'allow': False, 'reason': 'no_closed_bar', 'bar_key': '',
                'primed': True,
                'prime_key': f'open:{current_bar}'}
    key = make_bar_key(alert, closed, cycle)
    if (not alert.get('repeat')
            and str(alert.get('triggered_bar') or '') == key):
        return {'allow': False, 'reason': 'duplicate_bar', 'bar_key': key,
                'primed': False, 'prime_key': ''}
    return {'allow': True, 'reason': '', 'bar_key': key, 'primed': False,
            'prime_key': ''}
