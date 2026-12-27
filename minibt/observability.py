# -*- coding: utf-8 -*-
"""库侧轻量可观测性：``PerfMonitor`` 计时探针（P1-11 起步）。

默认零开销开关：只在显式开启 / 采样时记录阶段耗时；不依赖 desk。
"""
from __future__ import annotations

import contextlib
import os
import time
from collections import defaultdict

__all__ = ['PerfMonitor', 'get_monitor', 'reset_monitor']


class PerfMonitor:
    def __init__(self, *, enabled: bool = True):
        self.enabled = bool(enabled)
        self.samples: dict[str, list[float]] = defaultdict(list)

    @contextlib.contextmanager
    def section(self, name: str):
        if not self.enabled:
            yield
            return
        start = time.perf_counter()
        try:
            yield
        finally:
            self.samples[str(name)].append((time.perf_counter() - start) * 1000.0)

    def record(self, name: str, elapsed_ms: float) -> None:
        if self.enabled:
            self.samples[str(name)].append(float(elapsed_ms))

    def reset(self) -> None:
        self.samples.clear()

    def summary(self) -> dict[str, dict]:
        import math
        out = {}
        for name, values in self.samples.items():
            if not values:
                continue
            ordered = sorted(values)
            n = len(ordered)
            p95 = ordered[min(n - 1, math.ceil(n * 0.95) - 1)]
            p99 = ordered[min(n - 1, math.ceil(n * 0.99) - 1)]
            out[name] = {
                'count': n,
                'min_ms': round(ordered[0], 3),
                'median_ms': round(ordered[n // 2], 3),
                'p95_ms': round(p95, 3),
                'p99_ms': round(p99, 3),
                'max_ms': round(ordered[-1], 3),
            }
        return out


_MONITOR = PerfMonitor(
    enabled=str(os.environ.get('MINIBT_PERF_MONITOR', '')).strip().lower()
    in ('1', 'true', 'yes', 'on'))


def _env_enabled() -> bool:
    return str(os.environ.get('MINIBT_PERF_MONITOR', '')).strip().lower() in (
        '1', 'true', 'yes', 'on')


def get_monitor() -> PerfMonitor:
    # 允许进程运行期后设 MINIBT_PERF_MONITOR=1 也生效（显式关掉不覆盖）
    if not _MONITOR.enabled and _env_enabled():
        _MONITOR.enabled = True
    return _MONITOR


def reset_monitor() -> None:
    _MONITOR.reset()
