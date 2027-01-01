"""指标实例共享注册表 + 慢指标 / 完整库计算任务进度（Wave 7）✓

* ``IndicatorInstanceRegistry``：按「指标类型 + 合约 + 周期 + 代码摘要 +
  参数 + 行情窗口」共享同一份计算结果；每个页面登记 owner，关页释放，
  无引用后延迟回收（与 ``FeedWindowRegistry`` 相同生命周期语义）；同一
  owner 行情窗口变化时自动回收旧窗口实例，条目总量另设 LRU 上限（可用
  环境变量 ``MINIBT_DESK_INDICATOR_INSTANCES`` 调整，默认 128）；
* ``IndicatorJobRegistry``：登记后台指标计算任务，记录排队 / 运行 / 进度 /
  取消 / 完成状态，供前端展示进度、取消与排队位置。
"""
from __future__ import annotations

import json
import os
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable


#: 指标实例缓存条目上限。实时行情每次价格变动都会产生新的「行情窗口」，
#: 若不封顶，旧窗口结果（每份都是整段指标序列）会随 tick 无限累积。
#: 可用环境变量 ``MINIBT_DESK_INDICATOR_INSTANCES`` 调整（默认 128）。
def _default_max_entries() -> int:
    raw = str(os.environ.get('MINIBT_DESK_INDICATOR_INSTANCES') or '').strip()
    if raw:
        try:
            return max(1, int(raw))
        except Exception:                                        # noqa: BLE001
            ...
    return 128


DEFAULT_MAX_ENTRIES = _default_max_entries()


def _json_key(value: Any) -> str:
    try:
        return json.dumps(value, sort_keys=True, ensure_ascii=False,
                          default=str)
    except Exception:                                            # noqa: BLE001
        return repr(value)


def _estimate_value_bytes(value: Any) -> int:
    """粗略估算共享实例内存（避免为统计序列化大对象）✓"""
    total = 0
    items = value if isinstance(value, (list, tuple)) else [value]
    for item in items:
        if isinstance(item, dict):
            total += 128
            data = item.get('data')
            if isinstance(data, (list, tuple)):
                total += len(data) * 16
            for key in ('vpMatrix', 'shapeRows', 'markers', 'shapes',
                        'vpTimes', 'vpLo', 'vpHi'):
                seq = item.get(key)
                if isinstance(seq, (list, tuple)):
                    total += len(seq) * 8
        elif isinstance(item, (bytes, bytearray)):
            total += len(item)
        elif isinstance(item, str):
            total += len(item)
        else:
            total += 8
    return max(64, total)


@dataclass
class _InstanceEntry:
    key: tuple
    value: Any
    refs: set[str] = field(default_factory=set)
    created: float = field(default_factory=time.monotonic)
    last_used: float = field(default_factory=time.monotonic)
    release_at: float | None = None
    hits: int = 0
    misses: int = 0


class IndicatorInstanceRegistry:
    """指标结果实例共享 + owner 引用计数（线程安全）✓"""

    def __init__(self, release_delay: float = 5.0,
                 clock: Callable[[], float] | None = None,
                 max_entries: int = DEFAULT_MAX_ENTRIES) -> None:
        self.release_delay = max(0.0, float(release_delay))
        self.max_entries = max(1, int(max_entries or DEFAULT_MAX_ENTRIES))
        self._clock = clock or time.monotonic
        self._lock = threading.RLock()
        self._entries: dict[tuple, _InstanceEntry] = {}
        self._timers: dict[tuple, threading.Timer] = {}

    def _now(self) -> float:
        return float(self._clock())

    @staticmethod
    def make_key(kind: str, symbol: str, cycle: int, code_digest: str,
                 params: Any = None, window: Any = '') -> tuple:
        return (str(kind or ''), str(symbol or ''), int(cycle or 0),
                str(code_digest or ''), _json_key(params or {}),
                _json_key(window if isinstance(window, (list, tuple, dict))
                          else str(window or '')))

    def acquire(self, owner: str, key: tuple,
                loader: Callable[[], Any]) -> tuple[Any, dict[str, Any]]:
        """获取（或计算）共享指标实例；loader 只在缺失时调用 ✓"""
        who = str(owner or 'anonymous')
        with self._lock:
            self.sweep()
            entry = self._entries.get(key)
            if entry is not None:
                entry.refs.add(who)
                entry.last_used = self._now()
                entry.release_at = None
                entry.hits += 1
                self._cancel_timer(key)
                self._supersede_owner_windows_locked(who, key)
                return entry.value, {
                    'key': key, 'shared': True, 'cache_hit': True,
                    'hits': entry.hits, 'refs': len(entry.refs),
                }
        value = loader()
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                entry = _InstanceEntry(key=key, value=value)
                self._entries[key] = entry
            else:
                value = entry.value                   # 并发：保留先到结果
            entry.refs.add(who)
            entry.last_used = self._now()
            entry.release_at = None
            entry.misses += 1
            self._cancel_timer(key)
            self._supersede_owner_windows_locked(who, key)
            self._evict_locked()
            return value, {
                'key': key, 'shared': False, 'cache_hit': False,
                'hits': entry.hits, 'refs': len(entry.refs),
            }

    def get(self, key: tuple) -> Any:
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                return None
            entry.last_used = self._now()
            return entry.value

    def touch(self, owner: str, key: tuple) -> bool:
        """命中已有的共享实例，只登记引用 / 更新 LRU ✓"""
        who = str(owner or 'anonymous')
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                return False
            entry.refs.add(who)
            entry.last_used = self._now()
            entry.release_at = None
            entry.hits += 1
            self._cancel_timer(key)
            self._supersede_owner_windows_locked(who, key)
            return True

    def store(self, owner: str, key: tuple, value: Any) -> Any:
        """写入（或复用）共享实例并登记 owner 引用 ✓"""
        who = str(owner or 'anonymous')
        with self._lock:
            entry = self._entries.get(key)
            is_new = False
            if entry is None:
                entry = _InstanceEntry(key=key, value=value)
                self._entries[key] = entry
                is_new = True
            else:
                value = entry.value
            entry.refs.add(who)
            entry.last_used = self._now()
            entry.release_at = None
            entry.misses += 1
            self._cancel_timer(key)
            self._supersede_owner_windows_locked(who, key)
            if is_new:
                self._evict_locked()
            return value

    def release(self, owner: str, key: tuple) -> bool:
        who = str(owner or 'anonymous')
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                return False
            entry.refs.discard(who)
            return self._maybe_schedule_release_locked(entry)

    def release_owner(self, owner: str) -> int:
        who = str(owner or 'anonymous')
        removed = 0
        with self._lock:
            for entry in list(self._entries.values()):
                if who in entry.refs:
                    entry.refs.discard(who)
                    removed += 1
                    self._maybe_schedule_release_locked(entry)
        return removed

    def release_owner_prefix(self, prefix: str) -> int:
        head = str(prefix or '')
        if not head:
            return 0
        removed = 0
        colon_form = head.endswith(':') or head.endswith('#')
        with self._lock:
            for entry in list(self._entries.values()):
                matched = [who for who in entry.refs
                           if who == head
                           or (colon_form and who.startswith(head))
                           or who.startswith(head + ':')
                           or who.startswith(head + '#')
                           or who.startswith(head + '~')]
                if not matched:
                    continue
                for who in matched:
                    entry.refs.discard(who)
                removed += len(matched)
                self._maybe_schedule_release_locked(entry)
        return removed

    def _supersede_owner_windows_locked(self, owner: str, key: tuple) -> int:
        """同一 owner 的同一指标换了行情窗口后，解除旧窗口引用并回收。

        实时行情每个 tick 都会让 ``close`` 变化 → ``window`` 变化；旧窗口
        结果对当前 owner 已无用，若继续保留引用会随 tick 无限堆积（每条都是
        一整段指标数据）。其它 owner 仍在引用时只摘掉本 owner，不删条目。
        """
        if not owner or len(key) < 6:
            return 0
        identity = key[:5]
        removed = 0
        for other_key, entry in list(self._entries.items()):
            if other_key == key or other_key[:5] != identity:
                continue
            if owner not in entry.refs:
                continue
            entry.refs.discard(owner)
            removed += 1
            if not entry.refs:
                # 旧窗口已无人使用：立即释放（调用方已拿到自己的结果副本）
                self._drop_locked(other_key)
            else:
                entry.release_at = None
                self._cancel_timer(other_key)
        return removed

    def _evict_locked(self) -> int:
        """超过 `max_entries` 时按「无引用优先 + 最久没用」淘汰 ✓"""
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

    def invalidate_kind(self, kind: str = '', symbol: str = '') -> int:
        """使某类 / 某合约实例失效（脚本重载 / 关闭页面时清理）✓"""
        removed = 0
        with self._lock:
            for key in list(self._entries):
                if kind and key[0] != str(kind):
                    continue
                if symbol and key[1] != str(symbol):
                    continue
                self._drop_locked(key)
                removed += 1
        return removed

    def _maybe_schedule_release_locked(self, entry: _InstanceEntry) -> bool:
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
        return entry is not None

    def sweep(self, now: float | None = None) -> int:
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
                key = entry.key
                rows.append({
                    'key': list(key),
                    'kind': key[0] if len(key) > 0 else '',
                    'symbol': key[1] if len(key) > 1 else '',
                    'cycle': key[2] if len(key) > 2 else 0,
                    'digest': key[3] if len(key) > 3 else '',
                    'params': key[4] if len(key) > 4 else '',
                    'window': key[5] if len(key) > 5 else '',
                    'refs': len(entry.refs),
                    'owners': sorted(entry.refs),
                    'hits': entry.hits,
                    'misses': entry.misses,
                    'age': round(max(0.0, now - entry.created), 3),
                    'release_in': (round(max(0.0, entry.release_at - now), 3)
                                   if entry.release_at is not None else None),
                })
            rows.sort(key=lambda row: (row['kind'], row['symbol'],
                                       row['cycle'], row['digest']))
            return rows

    def summary(self) -> dict[str, Any]:
        """聚合统计（诊断包 / 性能报告 / Ops 页用）✓"""
        with self._lock:
            self.sweep()
            now = self._now()
            entries = len(self._entries)
            refs = 0
            hits = 0
            misses = 0
            total_bytes = 0
            by_kind: dict[str, dict[str, Any]] = {}
            top: list[dict[str, Any]] = []
            for entry in self._entries.values():
                refs += len(entry.refs)
                hits += entry.hits
                misses += entry.misses
                key = entry.key or ()
                kind = str(key[0] if key else '') or 'unknown'
                approx = _estimate_value_bytes(entry.value)
                total_bytes += approx
                row = by_kind.setdefault(kind, {
                    'entries': 0, 'refs': 0, 'hits': 0, 'misses': 0,
                    'hit_rate': 0.0, 'approx_bytes': 0,
                })
                row['entries'] += 1
                row['refs'] += len(entry.refs)
                row['hits'] += entry.hits
                row['misses'] += entry.misses
                row['approx_bytes'] += approx
                top.append({
                    'kind': kind,
                    'symbol': str(key[1] if len(key) > 1 else ''),
                    'cycle': int(key[2] if len(key) > 2 else 0),
                    'digest': str(key[3] if len(key) > 3 else '')[:80],
                    'refs': len(entry.refs),
                    'hits': entry.hits,
                    'misses': entry.misses,
                    'approx_bytes': approx,
                    'age': round(max(0.0, now - entry.created), 1),
                })
            for row in by_kind.values():
                total = row['hits'] + row['misses']
                row['hit_rate'] = round(row['hits'] / total, 3) \
                    if total else 0.0
            top.sort(key=lambda row: (row['approx_bytes'], row['hits']),
                     reverse=True)
            total = hits + misses
            return {
                'entries': entries,
                'max_entries': self.max_entries,
                'refs': refs,
                'hits': hits,
                'misses': misses,
                'hit_rate': round(hits / total, 3) if total else 0.0,
                'approx_bytes': total_bytes,
                'by_kind': by_kind,
                'top': top[:10],
            }

    def reset_stats(self) -> int:
        """只清零命中/未命中计数，保留实例值与引用 ✓"""
        with self._lock:
            count = len(self._entries)
            for entry in self._entries.values():
                entry.hits = 0
                entry.misses = 0
            return count

    def clear(self) -> None:
        with self._lock:
            for key in list(self._entries):
                self._cancel_timer(key)
            self._entries.clear()


class IndicatorJobRegistry:
    """慢指标 / 完整库计算任务进度 + 取消 + 排队位置 ✓"""

    def __init__(self, max_finished: int = 60,
                 clock: Callable[[], float] | None = None) -> None:
        self.max_finished = max(1, int(max_finished))
        self._clock = clock or time.monotonic
        self._lock = threading.RLock()
        self._seq = 0
        self._jobs: dict[str, dict[str, Any]] = {}

    def _now(self) -> float:
        return float(self._clock())

    def begin(self, kind: str, *, owner: str = '', symbol: str = '',
              cycle: int = 0, cell: int = 0, label: str = '',
              keys: Any = None, total: int = 0) -> str:
        with self._lock:
            self._seq += 1
            job_id = f'ind-{self._seq}'
            key_list = [str(item) for item in (keys or []) if str(item or '')]
            job = {
                'id': job_id,
                'seq': self._seq,
                'kind': str(kind or 'indicator'),
                'owner': str(owner or ''),
                'symbol': str(symbol or ''),
                'cycle': int(cycle or 0),
                'cell': int(cell or 0),
                'label': str(label or kind or '指标计算'),
                'keys': key_list,
                'status': 'queued',
                'progress_current': 0,
                'progress_total': max(int(total or 0), len(key_list), 1),
                'progress_label': '',
                'error': '',
                'created': self._now(),
                'started': 0.0,
                'finished': 0.0,
                'cancel_event': threading.Event(),
            }
            self._jobs[job_id] = job
            self._prune_locked()
            return job_id

    def _job(self, job_id: str) -> dict[str, Any] | None:
        return self._jobs.get(str(job_id or ''))

    def start(self, job_id: str) -> bool:
        with self._lock:
            job = self._job(job_id)
            if job is None or job['status'] not in ('queued',):
                return False
            job['status'] = 'running'
            job['started'] = self._now()
            return True

    def progress(self, job_id: str, current: int | None = None,
                 total: int | None = None, label: str = '') -> bool:
        with self._lock:
            job = self._job(job_id)
            if job is None or job['status'] in ('done', 'error', 'cancelled'):
                return False
            if current is not None:
                job['progress_current'] = max(0, int(current))
            if total is not None:
                job['progress_total'] = max(1, int(total))
            if label:
                job['progress_label'] = str(label)[:200]
            if job['status'] == 'queued':
                job['status'] = 'running'
                job['started'] = job['started'] or self._now()
            return True

    def cancel(self, job_id: str) -> bool:
        with self._lock:
            job = self._job(job_id)
            if job is None:
                return False
            if job['status'] in ('done', 'error', 'cancelled'):
                return False
            job['cancel_event'].set()
            job['status'] = 'cancelled'
            job['finished'] = self._now()
            return True

    def cancel_owner_prefix(self, prefix: str) -> int:
        head = str(prefix or '')
        if not head:
            return 0
        count = 0
        with self._lock:
            for job in self._jobs.values():
                owner = str(job.get('owner') or '')
                if owner == head or owner.startswith(head + ':') \
                        or owner.startswith(head + '#') \
                        or owner.startswith(head + '~'):
                    if job['status'] in ('queued', 'running'):
                        job['cancel_event'].set()
                        job['status'] = 'cancelled'
                        job['finished'] = self._now()
                        count += 1
        return count

    def is_cancelled(self, job_id: str) -> bool:
        with self._lock:
            job = self._job(job_id)
            if job is None:
                return False
            return bool(job['cancel_event'].is_set()
                        or job['status'] == 'cancelled')

    def finish(self, job_id: str, status: str = 'done',
               error: str = '') -> bool:
        with self._lock:
            job = self._job(job_id)
            if job is None:
                return False
            if job['cancel_event'].is_set() or job['status'] == 'cancelled':
                job['status'] = 'cancelled'
                job['finished'] = job['finished'] or self._now()
                return True
            job['status'] = 'error' if status == 'error' else 'done'
            job['error'] = str(error or '')[:500]
            job['finished'] = self._now()
            if job['progress_total'] > 0 and job['status'] == 'done':
                job['progress_current'] = job['progress_total']
            return True

    def active(self) -> list[dict[str, Any]]:
        with self._lock:
            return [self._view(job) for job in self._jobs.values()
                    if job['status'] in ('queued', 'running')]

    def snapshot(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._lock:
            self._prune_locked()
            ordered = sorted(self._jobs.values(),
                             key=lambda row: int(row.get('seq') or 0))
            positions: dict[str, int] = {}
            queued_seen = 0
            for job in ordered:
                if job['status'] == 'queued':
                    queued_seen += 1
                    positions[str(job['id'])] = queued_seen
            views = []
            for job in reversed(ordered[-max(1, int(limit or 20)):]):
                view = self._view(job)
                view['queue_position'] = positions.get(str(job['id']), 0)
                views.append(view)
            return views

    @staticmethod
    def _view(job: dict[str, Any]) -> dict[str, Any]:
        return {
            'id': job['id'],
            'kind': job['kind'],
            'owner': job['owner'],
            'symbol': job['symbol'],
            'cycle': int(job.get('cycle') or 0),
            'cell': int(job.get('cell') or 0),
            'label': job['label'],
            'keys': list(job.get('keys') or []),
            'status': job['status'],
            'progress_current': int(job.get('progress_current') or 0),
            'progress_total': int(job.get('progress_total') or 0),
            'progress_label': str(job.get('progress_label') or ''),
            'error': str(job.get('error') or ''),
            'created': float(job.get('created') or 0.0),
            'started': float(job.get('started') or 0.0),
            'finished': float(job.get('finished') or 0.0),
        }

    def _prune_locked(self) -> None:
        finished = [job for job in self._jobs.values()
                    if job['status'] in ('done', 'error', 'cancelled')]
        if len(finished) <= self.max_finished:
            return
        finished.sort(key=lambda row: float(row.get('finished') or 0.0))
        for job in finished[:len(finished) - self.max_finished]:
            self._jobs.pop(str(job.get('id') or ''), None)

    def summary(self, limit: int = 8) -> dict[str, Any]:
        """任务状态聚合（诊断包 / 性能报告 / Ops 页用）✓"""
        with self._lock:
            self._prune_locked()
            counts = {'queued': 0, 'running': 0, 'done': 0,
                      'error': 0, 'cancelled': 0}
            for job in self._jobs.values():
                status = str(job.get('status') or 'queued')
                counts[status] = int(counts.get(status, 0)) + 1
            total = len(self._jobs)
        recent = self.snapshot(limit=limit)
        return {
            'total': total,
            'queued': counts['queued'],
            'running': counts['running'],
            'done': counts['done'],
            'error': counts['error'],
            'cancelled': counts['cancelled'],
            'active': counts['queued'] + counts['running'],
            'recent': recent,
        }

    def reset_stats(self) -> int:
        """清掉已结束任务历史，保留 queued / running ✓"""
        with self._lock:
            finished = [jid for jid, job in self._jobs.items()
                        if job.get('status') in ('done', 'error', 'cancelled')]
            for jid in finished:
                self._jobs.pop(jid, None)
            return len(finished)

    def clear(self) -> None:
        with self._lock:
            for job in self._jobs.values():
                job['cancel_event'].set()
            self._jobs.clear()


__all__ = ['IndicatorInstanceRegistry', 'IndicatorJobRegistry']
