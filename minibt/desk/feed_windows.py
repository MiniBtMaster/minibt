"""共享行情窗口 / feed 生命周期（Wave 4 / A4）✓

* 以 `(symbol, cycle, window)` 为键缓存行情窗口（DataFrame）；
* 同一窗口被多个页面 / 指标 / 告警引用时共享同一份数据；
* 每个引用方登记 owner；无引用后延迟 `release_delay` 秒（默认 5s）释放；
* 滚动回看后的独立窗口使用不同 `window` 键（如 ``hist:700``），不会污染其它页面；
* 支持 `stats()` / `sweep()` / `release_owner()` / `clear()`，便于诊断与测试。
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass
class _Entry:
    key: tuple[str, int, str]
    symbol: str
    cycle: int
    window: str
    value: Any
    refs: set[str] = field(default_factory=set)
    created: float = field(default_factory=time.monotonic)
    loaded: float = field(default_factory=time.monotonic)
    last_used: float = field(default_factory=time.monotonic)
    release_at: float | None = None
    hits: int = 0
    misses: int = 0


def _cacheable(value: Any) -> bool:
    """空值 / 空帧不能占着缓存（否则行情源晚到时图表永远空白）✓"""
    if value is None:
        return False
    try:
        return len(value) > 0
    except TypeError:
        return True


def make_window_key(symbol: str, cycle: int, window: Any = 'latest') -> tuple:
    return (str(symbol or ''), int(cycle or 0), str(window or 'latest'))


class FeedWindowRegistry:
    """行情窗口共享与引用计数管理（线程安全）✓"""

    #: 最多留多少个窗口（DataFrame）；超了按「无引用优先 + 最久没用」淘汰 ✓
    MAX_ENTRIES = 64

    def __init__(self, release_delay: float = 5.0,
                 clock: Callable[[], float] | None = None,
                 max_entries: int = MAX_ENTRIES) -> None:
        self.release_delay = max(0.0, float(release_delay))
        self.max_entries = max(1, int(max_entries or self.MAX_ENTRIES))
        self._clock = clock or time.monotonic
        self._lock = threading.RLock()
        self._entries: dict[tuple, _Entry] = {}
        self._timers: dict[tuple, threading.Timer] = {}

    def _now(self) -> float:
        return float(self._clock())

    def acquire(self, owner: str, symbol: str, cycle: int, window: Any,
                loader: Callable[[], Any], *, replace_name: str = '',
                ttl: float | None = None
                ) -> tuple[Any, dict[str, Any]]:
        """获取（或创建）共享窗口；`loader` 只在缓存缺失 / 过期时调用 ✓

        返回 ``(value, info)``，`info` 包含 `shared / hits / refs` 等诊断字段。
        ``ttl`` 不为 None 时，超过该秒数的窗口会重新调用 loader 刷新（
        用于实时 K 线窗口，避免缓存住旧快照或空帧）。
        """
        key = make_window_key(symbol, cycle, window)
        who = str(owner or 'anonymous')
        refresh = False
        with self._lock:
            self.sweep()
            if replace_name:
                self._release_owner_window_locked(who, key[0], key[1],
                                                  replace_name)
            entry = self._entries.get(key)
            if entry is not None:
                if (ttl is not None and ttl >= 0
                        and self._now() - entry.loaded >= ttl):
                    refresh = True
                else:
                    entry.refs.add(who)
                    entry.last_used = self._now()
                    entry.release_at = None
                    entry.hits += 1
                    self._cancel_timer(key)
                    return entry.value, {
                        'key': key, 'shared': True, 'cache_hit': True,
                        'hits': entry.hits, 'refs': len(entry.refs),
                    }
        # loader 在锁外执行，避免长时间行情取数阻塞其它窗口
        value = loader()
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                if not _cacheable(value):
                    return value, {
                        'key': key, 'shared': False, 'cache_hit': False,
                        'hits': 0, 'refs': 0, 'cache_skipped': True,
                    }
                entry = _Entry(key=key, symbol=key[0], cycle=key[1],
                               window=key[2], value=value,
                               loaded=self._now())
                self._entries[key] = entry
                entry.misses += 1
                shared = False
            else:
                if _cacheable(value):
                    entry.value = value
                if refresh:
                    entry.loaded = self._now()
                    entry.hits += 1
                else:
                    # 并发加载竞争：保留先到的那份，后到只登记引用
                    entry.misses += 1
                value = entry.value
                shared = True
            entry.refs.add(who)
            entry.last_used = self._now()
            entry.release_at = None
            self._cancel_timer(key)
            # ★ 窗口总量封顶（否则每加载一个新合约就多留一份 1MB 的 K 线）✓
            self._evict_locked()
            return value, {
                'key': key, 'shared': shared, 'cache_hit': shared,
                'hits': entry.hits, 'refs': len(entry.refs),
                **({'refreshed': True} if refresh else {}),
            }

    def get(self, symbol: str, cycle: int, window: Any = 'latest') -> Any:
        key = make_window_key(symbol, cycle, window)
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                return None
            entry.last_used = self._now()
            return entry.value

    def release(self, owner: str, symbol: str, cycle: int,
                window: Any = 'latest') -> bool:
        key = make_window_key(symbol, cycle, window)
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                return False
            entry.refs.discard(str(owner or 'anonymous'))
            return self._maybe_schedule_release_locked(entry)

    def release_owner(self, owner: str) -> int:
        """解除一个 owner 在所有窗口上的引用；返回解除的引用数 ✓"""
        who = str(owner or 'anonymous')
        removed = 0
        with self._lock:
            for key, entry in list(self._entries.items()):
                if who in entry.refs:
                    entry.refs.discard(who)
                    removed += 1
                    self._maybe_schedule_release_locked(entry)
        return removed

    def release_owner_prefix(self, prefix: str) -> int:
        """按 owner 前缀解除引用（关闭图表页时用）；返回解除的引用数 ✓"""
        head = str(prefix or '')
        if not head:
            return 0
        removed = 0
        colon_form = head.endswith(':') or head.endswith('#')
        with self._lock:
            for key, entry in list(self._entries.items()):
                matched = [who for who in entry.refs
                           if who == head
                           or (colon_form and who.startswith(head))
                           or who.startswith(head + ':')
                           or who.startswith(head + '#')]
                if not matched:
                    continue
                for who in matched:
                    entry.refs.discard(who)
                removed += len(matched)
                self._maybe_schedule_release_locked(entry)
        return removed

    def _release_owner_window_locked(self, owner: str, symbol: str,
                                     cycle: int, prefix: str) -> None:
        for key, entry in list(self._entries.items()):
            if key[0] != symbol or key[1] != cycle:
                continue
            if not str(key[2]).startswith(prefix):
                continue
            if owner in entry.refs:
                entry.refs.discard(owner)
                self._maybe_schedule_release_locked(entry)

    def _maybe_schedule_release_locked(self, entry: _Entry) -> bool:
        if entry.refs:
            entry.release_at = None
            self._cancel_timer(entry.key)
            return False
        entry.release_at = self._now() + self.release_delay
        self._cancel_timer(entry.key)
        if self.release_delay <= 0:
            self._drop_locked(entry.key)
            return True
        timer = threading.Timer(self.release_delay,
                                self._timer_release, args=(entry.key,))
        timer.daemon = True
        self._timers[entry.key] = timer
        timer.start()
        return False

    def _timer_release(self, key: tuple) -> None:
        with self._lock:
            self._timers.pop(key, None)
            entry = self._entries.get(key)
            if entry is None:
                return
            if entry.refs:
                return
            if entry.release_at is not None and self._now() < entry.release_at:
                # Timer 提前了一丁点：按剩余时间重排，避免窗口永远留着
                delay = max(0.001, entry.release_at - self._now())
                timer = threading.Timer(delay, self._timer_release,
                                        args=(entry.key,))
                timer.daemon = True
                self._timers[entry.key] = timer
                timer.start()
                return
            self._drop_locked(key)

    def _cancel_timer(self, key: tuple) -> None:
        timer = self._timers.pop(key, None)
        if timer is not None:
            try:
                timer.cancel()
            except Exception:                                    # noqa: BLE001
                ...

    def _drop_locked(self, key: tuple) -> bool:
        entry = self._entries.pop(key, None)
        self._cancel_timer(key)
        if entry is None:
            return False
        return True

    def _evict_locked(self) -> int:
        """超过 `max_entries` → 淘汰最久没用的窗口（**没引用的先淘汰**）✓

        10000 行 K 线一份 ~1MB：只进不出的窗口注册表会把内存钉在高位
        （用户 2026-12-26）。
        """
        if len(self._entries) <= self.max_entries:
            return 0
        rows = sorted(
            self._entries.items(),
            key=lambda item: (len(item[1].refs) > 0, item[1].last_used))
        removed = 0
        for key, _entry in rows:
            if len(self._entries) <= self.max_entries:
                break
            if self._drop_locked(key):
                removed += 1
        return removed

    def sweep(self, now: float | None = None) -> int:
        """清理已到期且无引用的窗口 ✓"""
        stamp = self._now() if now is None else float(now)
        removed = 0
        with self._lock:
            for key, entry in list(self._entries.items()):
                if entry.refs:
                    entry.release_at = None
                    continue
                if entry.release_at is not None and entry.release_at <= stamp:
                    if self._drop_locked(key):
                        removed += 1
        return removed

    def stats(self) -> list[dict[str, Any]]:
        now = self._now()
        with self._lock:
            self.sweep(now)
            rows = []
            for entry in self._entries.values():
                rows.append({
                    'key': list(entry.key),
                    'symbol': entry.symbol,
                    'cycle': entry.cycle,
                    'window': entry.window,
                    'refs': len(entry.refs),
                    'owners': sorted(entry.refs),
                    'hits': entry.hits,
                    'misses': entry.misses,
                    'age': round(max(0.0, now - entry.created), 3),
                    'release_in': (round(max(0.0, entry.release_at - now), 3)
                                   if entry.release_at is not None else None),
                    'rows': _row_count(entry.value),
                })
            rows.sort(key=lambda row: (row['symbol'], row['cycle'],
                                       row['window']))
            return rows

    def clear(self) -> None:
        with self._lock:
            for key in list(self._entries):
                self._cancel_timer(key)
            self._entries.clear()


def _row_count(value: Any) -> int:
    try:
        return int(len(value))
    except Exception:                                        # noqa: BLE001
        return 0


__all__ = ['FeedWindowRegistry', 'make_window_key']
