"""P0-6 / 第 8 项：统一请求节流 + 失败退避（Talyx quota queue 简化版）。

交易所 / 数据源接口在断线、限流（429 / 418）或维护时会连续失败：
* 没有节流 → 每个 tick 继续打同一个接口，日志刷屏、恢复更慢；
* 有节流 → 失败后进入短冷却，期间直接跳过（主线程不等），下次恢复再试。

这里只做「每路数据源一个 Gate」的轻量实现（不引入线程池 / 队列）：
* `allow()`：当前是否允许发起请求（冷却期 / 最小间隔内返回 False）；
* `success()`：成功 → 重置连续失败计数 + 记录最小间隔；
* `failure(error)`：失败 → 指数退避（429/418/限流给更长冷却），最多 30s；
* `state()`：诊断快照（perf_report / --check 可看）。
"""
from __future__ import annotations

import threading
import time
from typing import Any, Optional


class RequestGate:
    """单路数据源的轻量令牌门（线程安全 ✓）"""

    def __init__(self, *, min_interval: float = 0.0,
                 base_cooldown: float = 0.5,
                 max_cooldown: float = 30.0):
        self.min_interval = max(0.0, float(min_interval or 0.0))
        self.base_cooldown = max(0.0, float(base_cooldown or 0.0))
        self.max_cooldown = max(self.base_cooldown,
                                float(max_cooldown or 30.0))
        self._lock = threading.Lock()
        self._next_at = 0.0
        self._cooldown_until = 0.0
        self._failures = 0
        self._last_error = ''
        self._skipped = 0

    def allow(self) -> bool:
        """当前能否发请求（不会等待！主线程 tick 不能被冷却拖住 ✓）"""
        now = time.monotonic()
        with self._lock:
            if now < self._cooldown_until or now < self._next_at:
                self._skipped += 1
                return False
            return True

    def success(self) -> None:
        with self._lock:
            self._failures = 0
            self._last_error = ''
            self._cooldown_until = 0.0
            if self.min_interval:
                self._next_at = time.monotonic() + self.min_interval

    def failure(self, error: Optional[BaseException] = None) -> None:  # noqa: UP045
        now = time.monotonic()
        text = repr(error) if error is not None else ''
        cooldown = self.base_cooldown
        low = text.lower()
        if any(token in low for token in ('429', '418', 'too many',
                                          'rate limit', '限流', '频繁')):
            cooldown = max(cooldown, 5.0)
        with self._lock:
            self._failures += 1
            self._last_error = text[:300]
            delay = min(self.max_cooldown,
                        cooldown * (2 ** max(0, self._failures - 1)))
            self._cooldown_until = now + delay
            self._next_at = self._cooldown_until

    def reset(self) -> None:
        with self._lock:
            self._next_at = 0.0
            self._cooldown_until = 0.0
            self._failures = 0
            self._last_error = ''
            self._skipped = 0

    def state(self) -> dict[str, Any]:
        now = time.monotonic()
        with self._lock:
            return {
                'failures': self._failures,
                'cooling_down': now < self._cooldown_until,
                'cooldown_ms': round(max(0.0, self._cooldown_until - now)
                                     * 1000.0, 1),
                'min_interval_ms': round(self.min_interval * 1000.0, 1),
                'last_error': self._last_error,
                'skipped': self._skipped,
            }
