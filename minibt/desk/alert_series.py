"""A10：自选告警按周期追踪最新 K 线（最多 1 万根，重启不重复触发）✓

* ``AlertSeriesCache``：按 ``(symbol, cycle)`` 缓存行情帧；首次取 ``max_bars``
  根，之后只补尾部 ``tail_bars`` 根再合并裁剪，避免每拍都拉 1 万根；
* ``bar_context``：从行情帧里找出**最后一根已闭合**的 bar（open + duration
  <= now），供告警门控与价格判定使用；未闭合的当前 bar 不参与触发；
* 纯函数 + 可注入 ``now``，便于测试。
"""
from __future__ import annotations

import time
from typing import Any, Callable

DEFAULT_MAX_BARS = 10000
DEFAULT_TAIL_BARS = 500
DEFAULT_TTL = 2.0
# 自选告警上限 200 个标的（可能还有多周期），预留少量余量避免每拍抖动
DEFAULT_MAX_ENTRIES = 256


def _frame_columns(frame: Any) -> list[str]:
    raw = getattr(frame, 'columns', None)
    if raw is None:
        return []
    try:
        return [str(item) for item in raw]
    except TypeError:
        return []


def _time_column(frame: Any) -> str:
    columns = _frame_columns(frame)
    lowered = {name.lower(): name for name in columns}
    for wanted in ('datetime', 'time', 'timestamp', 'date'):
        if wanted in lowered:
            return lowered[wanted]
    for name in columns:
        if name.lower() == 'index':
            return name
    return ''


def _seconds(values: Any) -> list[int]:
    from .security import _seconds_list
    return _seconds_list(values)


def _frame_times(frame: Any) -> list[int]:
    if frame is None:
        return []
    try:
        if len(frame) == 0:
            return []
    except Exception:                                            # noqa: BLE001
        return []
    column = _time_column(frame)
    try:
        values = frame[column] if column else frame.index
    except Exception:                                            # noqa: BLE001
        return []
    return _seconds(values)


def _durations(frame: Any, cycle: int) -> list[int]:
    out: list[int] = []
    try:
        if 'duration' in _frame_columns(frame):
            for value in frame['duration'].tolist():
                try:
                    number = int(round(float(value)))
                except (TypeError, ValueError):
                    number = 0
                out.append(number if number > 0 else int(cycle or 0))
            return out
    except Exception:                                            # noqa: BLE001
        ...
    return [int(cycle or 0)] * (len(frame) if frame is not None else 0)


def _close_series(frame: Any):
    columns = _frame_columns(frame)
    lowered = {name.lower(): name for name in columns}
    column = lowered.get('close')
    if column is None:
        for candidate in ('last', 'price', 'value'):
            if candidate in lowered:
                column = lowered[candidate]
                break
    if column is None:
        return None
    try:
        return frame[column]
    except Exception:                                            # noqa: BLE001
        return None


def _number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number:                                         # NaN
        return None
    return number


def bar_context(frame: Any, cycle: int, now: float | None = None) -> dict | None:
    """返回最后已闭合 bar / 当前 bar 的时间与收盘价（无未来数据 ✓）"""
    if frame is None:
        return None
    times = _frame_times(frame)
    if not times:
        return None
    count = len(times)
    durations = _durations(frame, int(cycle or 0))
    stamp = time.time() if now is None else float(now)
    closed_index = -1
    for index in range(count - 1, -1, -1):
        duration = durations[index] if index < len(durations) else 0
        if duration <= 0:
            duration = int(cycle or 0)
        if duration <= 0:
            # 没有周期也没有 duration → 不能判断是否闭合，保守认为都已闭合
            closed_index = index
            break
        if times[index] + duration <= stamp + 1e-6:
            closed_index = index
            break
    closes = _close_series(frame)
    live_close = None
    closed_close = None
    if closes is not None:
        try:
            live_close = _number(closes.iloc[-1])
            if closed_index >= 0:
                closed_close = _number(closes.iloc[closed_index])
        except Exception:                                        # noqa: BLE001
            live_close = None
            closed_close = None
    return {
        'bars': count,
        'first_time': int(times[0]),
        'live_time': int(times[-1]),
        'live_close': live_close,
        'closed_index': closed_index,
        'closed_time': int(times[closed_index]) if closed_index >= 0 else 0,
        'closed_close': closed_close,
        'as_of': stamp,
    }


def _merge_frames(old: Any, new: Any, max_bars: int):
    if new is None or len(new) == 0:
        return old
    if old is None or len(old) == 0:
        try:
            return new.tail(max_bars).reset_index(drop=True)
        except Exception:                                        # noqa: BLE001
            return new
    try:
        import pandas as pd
        column = _time_column(new) or _time_column(old)
        columns = _frame_columns(new)
        # 保留 old 中的已有列（缺失列用 NaN 补齐）
        for name in _frame_columns(old):
            if name not in columns:
                new = new.assign(**{name: None})
                columns = _frame_columns(new)
        combined = pd.concat([old, new], ignore_index=True)
        if column and column in combined.columns:
            combined = combined.drop_duplicates(subset=[column], keep='last')
            combined = combined.sort_values(column)
        else:
            combined = combined.drop_duplicates(keep='last')
        return combined.tail(int(max_bars)).reset_index(drop=True)
    except Exception:                                            # noqa: BLE001
        return new


class AlertSeriesCache:
    """按 (symbol, cycle) 缓存行情帧；首次 1 万根 + 尾部增量合并 ✓"""

    def __init__(self, *, max_bars: int = DEFAULT_MAX_BARS,
                 tail_bars: int = DEFAULT_TAIL_BARS,
                 ttl: float = DEFAULT_TTL,
                 max_entries: int = DEFAULT_MAX_ENTRIES,
                 clock: Callable[[], float] | None = None) -> None:
        self.max_bars = max(1, int(max_bars))
        self.tail_bars = max(1, min(int(tail_bars), self.max_bars))
        self.ttl = max(0.0, float(ttl))
        self.max_entries = max(1, int(max_entries))
        self._clock = clock or time.monotonic
        self._entries: dict[tuple[str, int], dict[str, Any]] = {}

    def _now(self) -> float:
        return float(self._clock())

    def __len__(self) -> int:
        return len(self._entries)

    def keys(self) -> list[tuple[str, int]]:
        return list(self._entries.keys())

    def stats(self) -> dict[str, Any]:
        return {
            'entries': len(self._entries),
            'max_entries': self.max_entries,
            'max_bars': self.max_bars,
            'tail_bars': self.tail_bars,
            'ttl': self.ttl,
        }

    def frame(self, symbol: str, cycle: int,
              loader: Callable[[int], Any]) -> Any:
        key = (str(symbol or ''), int(cycle or 0))
        now = self._now()
        entry = self._entries.get(key)
        if entry is not None and now - float(entry.get('at') or 0.0) < self.ttl:
            entry['at'] = now
            return entry.get('frame')
        if entry is None or entry.get('frame') is None:
            frame = loader(self.max_bars)
            result = _merge_frames(None, frame, self.max_bars)
        else:
            try:
                tail = loader(self.tail_bars)
            except Exception:                                    # noqa: BLE001
                tail = None
            result = (_merge_frames(entry.get('frame'), tail, self.max_bars)
                      if tail is not None else entry.get('frame'))
        self._entries[key] = {'frame': result, 'at': now}
        self._prune()
        return result

    def store(self, symbol: str, cycle: int, frame: Any) -> Any:
        """后台补齐行情帧（不阻塞主线程；已有缓存则合并尾部）✓"""
        if frame is None or len(frame) == 0:
            return self._entries.get((str(symbol or ''), int(cycle or 0)),
                                     {}).get('frame')
        key = (str(symbol or ''), int(cycle or 0))
        entry = self._entries.get(key)
        old = entry.get('frame') if isinstance(entry, dict) else None
        result = _merge_frames(old, frame, self.max_bars)
        self._entries[key] = {'frame': result, 'at': self._now()}
        self._prune()
        return result

    def _prune(self) -> None:
        if len(self._entries) <= self.max_entries:
            return
        ordered = sorted(self._entries.items(),
                         key=lambda pair: float(pair[1].get('at') or 0.0))
        for key, _entry in ordered[:len(self._entries) - self.max_entries]:
            self._entries.pop(key, None)

    def prune_to(self, keys: Any) -> int:
        """只保留给定 ``(symbol, cycle)`` 集合内的缓存（删除 / 暂停 / 清空 / 改周期后释放）✓"""
        keep = {(str(symbol or ''), int(cycle or 0)) for symbol, cycle in keys}
        removed = 0
        for key in list(self._entries):
            if key not in keep:
                self._entries.pop(key, None)
                removed += 1
        return removed

    def invalidate(self, symbol: str = '', cycle: int | None = None) -> None:
        if not symbol:
            self._entries.clear()
            return
        if cycle is None:
            for key in list(self._entries):
                if key[0] == str(symbol):
                    self._entries.pop(key, None)
            return
        self._entries.pop((str(symbol), int(cycle)), None)

    def clear(self) -> None:
        self._entries.clear()


__all__ = [
    'AlertSeriesCache', 'bar_context', 'DEFAULT_MAX_BARS',
    'DEFAULT_TAIL_BARS', 'DEFAULT_TTL',
]
