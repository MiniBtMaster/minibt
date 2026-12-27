"""desk 性能探针（P0-4 / Talyx `scripts/perf.py` 同思路）。

记录每个关键步骤的耗时环（默认每项保留最近 1200 个样本），计算
p50 / p95 / p99 / max / avg（毫秒）；同时可用于测量 Qt / 浏览器事件循环
延迟（`event_loop.lag`）。

设计目标：**开销极小**（一次记录就是一次 deque append + 加锁），默认开启；
在 `Desk.perf_report()` / `perf_stats` 命令 / `_ab_shell/run_perf_probe.py`
里读取。
"""
from __future__ import annotations

import math
import threading
import time
from collections import deque
from typing import Any, Optional


def percentile(sorted_values: list[float], q: float) -> float:
    if not sorted_values:
        return 0.0
    index = min(len(sorted_values) - 1,
                max(0, int(math.ceil(len(sorted_values) * float(q))) - 1))
    return float(sorted_values[index])


class PerfMonitor:
    """按名称记录耗时（秒），输出毫秒级 p50/p95/p99/max ✓"""

    def __init__(self, maxlen: int = 1200):
        self.maxlen = max(16, int(maxlen or 1200))
        self._lock = threading.Lock()
        self._samples: dict[str, deque[float]] = {}
        self._counts: dict[str, int] = {}
        self._first: dict[str, float] = {}
        self._last: dict[str, float] = {}
        self._started = time.monotonic()

    def record(self, name: str, seconds: float) -> None:
        text = str(name or '').strip()
        if not text:
            return
        try:
            value = max(0.0, float(seconds))
        except (TypeError, ValueError):
            return
        with self._lock:
            bucket = self._samples.get(text)
            if bucket is None:
                bucket = deque(maxlen=self.maxlen)
                self._samples[text] = bucket
            bucket.append(value)
            self._counts[text] = int(self._counts.get(text, 0)) + 1
            self._first.setdefault(text, value)
            self._last[text] = value

    def count(self, name: str) -> int:
        with self._lock:
            return int(self._counts.get(str(name), 0) or 0)

    def reset(self) -> None:
        with self._lock:
            self._samples.clear()
            self._counts.clear()
            self._first.clear()
            self._last.clear()
            self._started = time.monotonic()

    @staticmethod
    def _stats(values: list[float], count: int, first: float,
               last: float) -> dict[str, Any]:
        ordered = sorted(values)
        total = sum(ordered)
        return {
            'count': int(count),
            'samples': len(ordered),
            'avg_ms': round(total / len(ordered) * 1000.0, 3)
            if ordered else 0.0,
            'p50_ms': round(percentile(ordered, 0.50) * 1000.0, 3),
            'p95_ms': round(percentile(ordered, 0.95) * 1000.0, 3),
            'p99_ms': round(percentile(ordered, 0.99) * 1000.0, 3),
            'max_ms': round((ordered[-1] if ordered else 0.0) * 1000.0, 3),
            'first_ms': round(float(first) * 1000.0, 3),
            'last_ms': round(float(last) * 1000.0, 3),
        }

    def snapshot(self, *, prefix: str = '',
                 limit: Optional[int] = None) -> dict[str, dict[str, Any]]:
        """{name: stats}；`prefix` 可只取某一类（`tick.` / `market_pump.`）✓"""
        with self._lock:
            rows = {
                name: (list(values), int(self._counts.get(name, 0)),
                       float(self._first.get(name, 0.0)),
                       float(self._last.get(name, 0.0)))
                for name, values in self._samples.items()
                if not prefix or name.startswith(prefix)
            }
        out = {name: self._stats(values, count, first, last)
               for name, (values, count, first, last) in rows.items()}
        if limit is not None:
            ordered = sorted(
                out.items(),
                key=lambda item: (item[1]['p99_ms'], item[1]['max_ms']),
                reverse=True)
            out = dict(ordered[:max(0, int(limit))])
        return out

    def report(self, *, limit: Optional[int] = None) -> dict[str, Any]:
        """结构化报告（可 JSON 序列化）✓"""
        return {
            'ok': True,
            'uptime_s': round(time.monotonic() - self._started, 3),
            'stats': self.snapshot(limit=limit),
        }
