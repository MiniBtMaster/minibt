# coding: utf-8
"""断线恢复后的补偿刷新与可观测性记录。

当行情源从异常状态（failed / recovering / connecting / degraded）恢复为
``live`` 时：

1. **记录断线事件**：开始时间、最近原因 / 错误、重试次数、恢复时间、持续
   时长、错误历史 → 写运行日志 + 持久化到 ``~/.minibt/desk_feed_events.jsonl``
   （诊断包直接读取，自动脱敏）。
2. **补偿刷新**：为受影响且仍打开的实时图表页排队，逐个处理（每拍最多
   1 页，避免主线程尖峰）：
   * 全量重拉 K 线（复用 ``Desk._reload_tab_klines``）；
   * 计算补齐根数、前后缺口数量 / 缺失根数、数据质量是否恢复完整；
   * 刷新该页盘口 / 持仓 / 挂单（复用 ``Desk._push_watch_payloads``）。

事件只记录元数据，不包含账户 / 密码；错误文本做基础脱敏。
"""
from __future__ import annotations

import copy
import json
import os
import re
import time
from typing import Any

from .data_quality import _frame_times, quality_for

#: 默认事件持久化文件（JSONL，最后 200 条快照）
DEFAULT_EVENTS_FILE = os.path.join(
    os.path.expanduser('~'), '.minibt', 'desk_feed_events.jsonl')
MAX_EVENTS = 200
MAX_ERROR_LEN = 500


def _events_path() -> str:
    env = os.environ.get('MINIBT_DESK_FEED_EVENTS_FILE', '').strip()
    return env or DEFAULT_EVENTS_FILE


def _redact(text: Any) -> str:
    value = str(text or '')
    value = re.sub(
        r'(?i)(password|passwd|token|secret|auth_code|trade_password)'
        r'(\s*[=:]\s*)([^\s,;]+)', r'\1\2***', value)
    if len(value) > MAX_ERROR_LEN:
        value = value[:MAX_ERROR_LEN] + '…'
    return value


class FeedRecoveryManager:
    """断线事件记录 + 恢复后补偿刷新。（由 `Desk` 持有，可单元测试）"""

    def __init__(self, desk: Any, events_path: str | None = None):
        self.desk = desk
        self.events_path = events_path or _events_path()
        self._events: list[dict[str, Any]] = []
        self._by_id: dict[str, dict[str, Any]] = {}
        self._active: dict[str, dict[str, Any]] = {}
        self._queue: list[dict[str, Any]] = []
        self._counter = 0
        self._load()

    # ------------------------------------------------------------ 持久化
    @staticmethod
    def _is_default_path(path: str) -> bool:
        try:
            return os.path.abspath(path) == os.path.abspath(DEFAULT_EVENTS_FILE)
        except Exception:                                        # noqa: BLE001
            return False

    def _pytest_default_guard(self) -> bool:
        # pytest 默认不读写真实用户目录；测试显式传 events_path / 环境变量
        return bool(os.environ.get('PYTEST_CURRENT_TEST')
                    and self._is_default_path(self.events_path)
                    and not os.environ.get(
                        'MINIBT_DESK_FEED_EVENTS_FILE', '').strip())

    def _load(self) -> None:
        path = self.events_path
        if self._pytest_default_guard():
            return
        if not path or not os.path.isfile(path):
            return
        try:
            with open(path, encoding='utf-8') as handle:
                for line in handle:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        event = json.loads(line)
                    except Exception:                            # noqa: BLE001
                        continue
                    if isinstance(event, dict) and event.get('id'):
                        self._remember(event, save=False)
        except Exception:                                        # noqa: BLE001
            ...
        self._events = self._events[-MAX_EVENTS:]
        self._by_id = {str(item.get('id')): item for item in self._events}

    def _remember(self, event: dict[str, Any], save: bool = True) -> None:
        event_id = str(event.get('id') or '')
        existing = self._by_id.get(event_id) if event_id else None
        if existing is not None:
            target = existing
            if existing is not event:
                existing.clear()
                existing.update(event)
            if not any(item is target for item in self._events):
                self._events.append(target)
        else:
            if event_id:
                self._by_id[event_id] = event
            self._events.append(event)
        if len(self._events) > MAX_EVENTS:
            dropped = self._events[:-MAX_EVENTS]
            self._events = self._events[-MAX_EVENTS:]
            for item in dropped:
                self._by_id.pop(str(item.get('id') or ''), None)
        if save:
            self._save()

    def _save(self) -> None:
        path = self.events_path
        if not path or self._pytest_default_guard():
            return
        try:
            folder = os.path.dirname(os.path.abspath(path))
            if folder:
                os.makedirs(folder, exist_ok=True)
            temp = f'{path}.tmp.{os.getpid()}'
            with open(temp, 'w', encoding='utf-8') as handle:
                for event in self._events[-MAX_EVENTS:]:
                    handle.write(json.dumps(event, ensure_ascii=False,
                                            default=str) + '\n')
            os.replace(temp, path)
        except Exception:                                        # noqa: BLE001
            ...

    # ------------------------------------------------------------ 查询
    def events(self) -> list[dict[str, Any]]:
        return copy.deepcopy(self._events)

    def recent(self, limit: int = 20) -> list[dict[str, Any]]:
        return copy.deepcopy(self._events[-max(1, int(limit)):])

    def active_outages(self) -> dict[str, dict[str, Any]]:
        out: dict[str, dict[str, Any]] = {}
        for kind, active in self._active.items():
            out[str(kind)] = {
                'kind': str(active.get('kind') or kind),
                'event_id': str(active.get('event_id') or ''),
                'started_at': active.get('started_at'),
                'attempts': int(active.get('attempts') or 0),
                'errors': copy.deepcopy(active.get('errors') or []),
                'tabs': [
                    {
                        'symbol': str(item.get('symbol') or ''),
                        'page': str(item.get('page') or ''),
                        'before': copy.deepcopy(item.get('before') or {}),
                    }
                    for item in (active.get('tabs') or [])
                    if isinstance(item, dict)
                ],
            }
        return out

    def queue_size(self) -> int:
        return len(self._queue)

    def status(self) -> dict[str, Any]:
        comp = []
        for event in self._events:
            c = event.get('compensation')
            if isinstance(c, dict):
                comp.append({
                    'event_id': event.get('id'),
                    'kind': event.get('kind'),
                    'status': c.get('status'),
                    'pages': c.get('pages'),
                    'filled_bars': c.get('filled_bars', 0),
                    'gap_before': c.get('gap_before', 0),
                    'gap_after': c.get('gap_after', 0),
                })
        return {
            'at': time.time(),
            'events_path': self.events_path,
            'events_count': len(self._events),
            'active': self.active_outages(),
            'queue': len(self._queue),
            'compensation': comp[-20:],
            'last_events': self.recent(5),
        }

    # ------------------------------------------------------------ 内部
    def _label(self, kind: str) -> str:
        try:
            manager = self.desk.feed_health
            return manager.label(kind)
        except Exception:                                        # noqa: BLE001
            try:
                from .feed_health import FeedHealthManager
                return FeedHealthManager.LABELS.get(kind, kind)
            except Exception:                                    # noqa: BLE001
                return kind or '行情源'

    def _log(self, text: str, level: str = 'info') -> None:
        try:
            logger = getattr(self.desk, 'push_log', None)
            if callable(logger):
                logger(text, level)
        except Exception:                                        # noqa: BLE001
            ...

    def _feed_of_tab(self, symbol: str, info: dict, kind: str):
        feed = info.get('feed')
        if feed is not None:
            return feed if str(getattr(feed, 'kind', '') or '') == kind \
                else None
        feeds = list(getattr(self.desk, 'feeds', None) or [])
        try:
            from .feeds import pick_feed
            picked = pick_feed(feeds, symbol)
        except Exception:                                        # noqa: BLE001
            picked = None
        if picked is None:
            return None
        return picked if str(getattr(picked, 'kind', '') or '') == kind \
            else None

    def _affected_tabs(self, kind: str) -> list[tuple[str, dict, Any]]:
        out: list[tuple[str, dict, Any]] = []
        tabs = getattr(self.desk, 'tabs', None) or {}
        for symbol, info in list(tabs.items()):
            if not isinstance(info, dict):
                continue
            feed = self._feed_of_tab(str(symbol), info, kind)
            if feed is None:
                continue
            out.append((str(symbol), info, feed))
        return out

    def _quality_snapshot(self, symbol: str, info: dict, feed: Any) -> dict:
        frame = None
        cached = info.get('_last_frame')
        if isinstance(cached, (tuple, list)) and len(cached) >= 3:
            frame = cached[2]
        try:
            q = quality_for(symbol, info=info, frame=frame, feed=feed)
        except Exception:                                        # noqa: BLE001
            q = {}
        return {
            'bars': int(q.get('bars') or 0),
            'last_bar_ts': q.get('last_bar_ts'),
            'gap_count': int(q.get('gap_count') or 0),
            'missing_bars': int(q.get('missing_bars') or 0),
            'complete': bool(q.get('complete')),
        }

    def _snapshot_tabs(self, kind: str) -> list[dict[str, Any]]:
        result = []
        for symbol, info, feed in self._affected_tabs(kind):
            result.append({
                'symbol': symbol,
                'page': str(info.get('_page') or f'chart:{symbol}'),
                'before': self._quality_snapshot(symbol, info, feed),
                'info': info,
                'feed': feed,
            })
        return result

    # ------------------------------------------------------------ 状态监听
    def observe(self, kind: str, prev_state: str, state: str,
                row: dict | None = None, appended: dict | None = None
                ) -> None:
        """由 `FeedHealthManager.note` 在每次状态变化时调用 ✓"""
        kind = str(kind or '')
        if not kind:
            return
        state = str(state or '')
        row = dict(row or {})
        label = self._label(kind)
        abnormal = state in ('failed', 'recovering', 'connecting',
                             'degraded')
        if abnormal:
            now = time.time()
            active = self._active.get(kind)
            if active is None:
                self._counter += 1
                event_id = f'{kind}-{int(now * 1000)}-{self._counter}'
                event: dict[str, Any] = {
                    'id': event_id,
                    'kind': kind,
                    'label': label,
                    'started_at': now,
                    'recovered_at': None,
                    'duration_seconds': None,
                    'state': state,
                    'reason': _redact(row.get('reason') or ''),
                    'error': _redact(row.get('error') or ''),
                    'last_error': _redact(row.get('last_error') or ''),
                    'attempts': int(row.get('attempt') or 0),
                    'retry_at': row.get('retry_at'),
                    'errors': [],
                    'status': 'active',
                    'compensation': {
                        'status': 'pending', 'pages': 0, 'tabs': [],
                        'filled_bars': 0, 'gap_before': 0, 'gap_after': 0,
                        'book_refreshed_pages': 0,
                        'started_at': None, 'done_at': None,
                    },
                }
                active = {
                    'kind': kind,
                    'event_id': event_id,
                    'started_at': now,
                    'attempts': int(row.get('attempt') or 0),
                    'errors': [],
                    'tabs': self._snapshot_tabs(kind),
                }
                self._active[kind] = active
                self._remember(event)
                self._log(
                    f'[行情源] {label} 断线开始：'
                    f"{row.get('reason') or row.get('error') or '连接异常'}"
                    + (f"（第 {active['attempts']} 次重试）"
                       if active['attempts'] else ''),
                    'warning')
                return
            event = self._by_id.get(str(active.get('event_id')))
            if event is None:
                return
            attempts = max(int(active.get('attempts') or 0),
                           int(row.get('attempt') or 0))
            reason = _redact(row.get('reason') or '')
            error = _redact(row.get('error') or '')
            changed = False
            if attempts != int(active.get('attempts') or 0):
                active['attempts'] = attempts
                changed = True
                self._log(
                    f'[行情源] {label} 第 {attempts} 次重试：'
                    f"{reason or error or '连接异常'}", 'info')
            if reason and reason != event.get('reason'):
                event['reason'] = reason
                changed = True
            if error and error != event.get('error'):
                event['error'] = error
                changed = True
            last_error = _redact(row.get('last_error') or '')
            if last_error:
                event['last_error'] = last_error
            event['state'] = state
            event['attempts'] = attempts
            event['retry_at'] = row.get('retry_at')
            if reason or error:
                entry = {
                    'at': time.time(), 'state': state,
                    'reason': reason, 'error': error,
                }
                rows = active.setdefault('errors', [])
                if not rows or rows[-1].get('reason') != reason \
                        or rows[-1].get('error') != error:
                    rows.append(entry)
                    rows = rows[-20:]
                    active['errors'] = rows
                    event['errors'] = copy.deepcopy(rows)
                    changed = True
            if changed:
                self._remember(event)
            return

        if state != 'live':
            return
        active = self._active.pop(kind, None)
        if active is None:
            # normal connect or recovered without tracked outage → nothing
            if prev_state in ('failed', 'recovering', 'connecting',
                              'degraded'):
                active = {
                    'kind': kind,
                    'event_id': '',
                    'started_at': time.time(),
                    'attempts': 0,
                    'errors': [],
                    'tabs': self._snapshot_tabs(kind),
                }
            else:
                return
        now = time.time()
        event_id = str(active.get('event_id') or '')
        event = self._by_id.get(event_id) if event_id else None
        if event is None:
            self._counter += 1
            event_id = f'{kind}-{int(now * 1000)}-{self._counter}'
            event = {
                'id': event_id, 'kind': kind, 'label': label,
                'started_at': float(active.get('started_at') or now),
                'recovered_at': None, 'duration_seconds': None,
                'state': prev_state or 'live', 'reason': '',
                'error': '', 'last_error': '', 'attempts': 0,
                'retry_at': None, 'errors': [], 'status': 'active',
                'compensation': {
                    'status': 'pending', 'pages': 0, 'tabs': [],
                    'filled_bars': 0, 'gap_before': 0, 'gap_after': 0,
                    'book_refreshed_pages': 0,
                    'started_at': None, 'done_at': None,
                },
            }
            self._by_id[event_id] = event
            self._events.append(event)
        started = float(event.get('started_at') or active.get('started_at')
                        or now)
        duration = round(max(0.0, now - started), 1)
        attempts = max(int(event.get('attempts') or 0),
                       int(active.get('attempts') or 0),
                       int(row.get('attempt') or 0))
        event['recovered_at'] = now
        event['duration_seconds'] = duration
        event['status'] = 'recovered'
        event['attempts'] = attempts
        event['state'] = 'live'
        event['retry_at'] = None
        previous_by_symbol = {
            str(item.get('symbol') or ''): item
            for item in (active.get('tabs') or [])
            if isinstance(item, dict)
        }
        snapshots = []
        for symbol, info, feed in self._affected_tabs(kind):
            prev = previous_by_symbol.get(symbol)
            if prev is not None and prev.get('info') is info:
                before = prev.get('before') or {}
            else:
                before = self._quality_snapshot(symbol, info, feed)
            snapshots.append({
                'symbol': symbol,
                'page': str(info.get('_page') or f'chart:{symbol}'),
                'before': before,
                'info': info,
                'feed': feed,
            })
        compensation = event.setdefault('compensation', {
            'status': 'pending', 'pages': 0, 'tabs': [],
            'filled_bars': 0, 'gap_before': 0, 'gap_after': 0,
            'book_refreshed_pages': 0,
            'started_at': None, 'done_at': None,
        })
        compensation['pages'] = len(snapshots)
        compensation['tabs'] = []
        compensation['filled_bars'] = 0
        compensation['gap_before'] = sum(
            int((item.get('before') or {}).get('gap_count') or 0)
            for item in snapshots)
        compensation['gap_after'] = 0
        compensation['book_refreshed_pages'] = 0
        compensation['started_at'] = now
        compensation['done_at'] = None
        if not snapshots:
            compensation['status'] = 'done'
            compensation['done_at'] = now
            self._log(
                f'[行情源] {label} 已恢复（中断 {duration} 秒，'
                f'重试 {attempts} 次），没有需要补偿的图表页', 'success')
        else:
            compensation['status'] = 'running'
            for item in snapshots:
                self._queue.append({
                    'event_id': event_id, 'kind': kind,
                    'symbol': item.get('symbol'),
                    'page': item.get('page'),
                    'info': item.get('info'),
                    'before': item.get('before') or {},
                    'feed': item.get('feed'),
                })
            self._log(
                f'[行情源] {label} 已恢复（中断 {duration} 秒，'
                f'重试 {attempts} 次），开始补偿刷新 '
                f'{len(snapshots)} 个图表页', 'success')
        self._remember(event)
        self._emit_event(event)

    def _emit_event(self, event: dict[str, Any]) -> None:
        try:
            push = getattr(self.desk, 'push', None)
            if callable(push):
                push({
                    'type': 'feed_recovery', 'event': copy.deepcopy(event),
                    'at': time.time(),
                })
        except Exception:                                        # noqa: BLE001
            ...

    # ------------------------------------------------------------ 补偿执行
    def _finalize_if_done(self, event_id: str) -> None:
        if any(item.get('event_id') == event_id for item in self._queue):
            return
        event = self._by_id.get(event_id)
        if event is None:
            return
        compensation = event.get('compensation')
        if not isinstance(compensation, dict):
            return
        if compensation.get('status') == 'running':
            compensation['status'] = 'done'
        compensation['done_at'] = time.time()
        pages = int(compensation.get('pages') or 0)
        filled = int(compensation.get('filled_bars') or 0)
        gap_before = int(compensation.get('gap_before') or 0)
        gap_after = int(compensation.get('gap_after') or 0)
        label = str(event.get('label') or event.get('kind') or '行情源')
        self._log(
            f'[行情源] {label} 补偿刷新完成：'
            f'{pages} 个图表页，补齐 {filled} 根 K 线，'
            f'缺口 {gap_before} → {gap_after}，'
            f'盘口刷新 {int(compensation.get("book_refreshed_pages") or 0)} 页',
            'success')
        self._remember(event)
        self._emit_event(event)

    def process_one(self) -> bool:
        """处理队首一个补偿页（由 tick 每拍调用，非阻塞）✓"""
        if not self._queue:
            return False
        if getattr(self.desk, '_login_busy', False):
            return False
        item = self._queue.pop(0)
        event_id = str(item.get('event_id') or '')
        event = self._by_id.get(event_id)
        if event is None:
            return True
        symbol = str(item.get('symbol') or '')
        kind = str(item.get('kind') or '')
        info = item.get('info')
        feed = item.get('feed')
        before = dict(item.get('before') or {})
        compensation = event.setdefault('compensation', {})
        entry: dict[str, Any] = {
            'symbol': symbol, 'status': 'done', 'error': '',
            'filled_bars': 0, 'gap_before': int(before.get('gap_count') or 0),
            'gap_after': 0, 'missing_before': int(
                before.get('missing_bars') or 0),
            'missing_after': 0, 'complete_after': None,
            'book_refreshed': False,
        }
        tabs = getattr(self.desk, 'tabs', None) or {}
        live_info = tabs.get(symbol)
        if live_info is not info or live_info is None:
            entry['status'] = 'skipped'
            entry['error'] = '页面已关闭或已更换'
        else:
            current_feed = self._feed_of_tab(symbol, live_info, kind)
            if current_feed is not None:
                feed = current_feed
            available = False
            try:
                available = bool(feed is not None and feed.available())
            except Exception:                                    # noqa: BLE001
                available = False
            if not available:
                entry['status'] = 'skipped'
                entry['error'] = '行情源当前不可用'
            else:
                try:
                    reloader = getattr(self.desk, '_reload_tab_klines', None)
                    if callable(reloader):
                        reloader(symbol, live_info)
                    else:
                        entry['status'] = 'failed'
                        entry['error'] = '_reload_tab_klines missing'
                except Exception as error:                       # noqa: BLE001
                    entry['status'] = 'failed'
                    entry['error'] = _redact(repr(error))
                # 补齐根数 / 缺口变化
                try:
                    new_frame = None
                    cached = live_info.get('_last_frame')
                    if isinstance(cached, (tuple, list)) and len(cached) >= 3:
                        new_frame = cached[2]
                    newq = quality_for(symbol, info=live_info,
                                       frame=new_frame, feed=feed)
                    old_ts = before.get('last_bar_ts')
                    filled = 0
                    if new_frame is not None and old_ts:
                        times = _frame_times(new_frame)
                        filled = sum(1 for ts in times
                                     if ts is not None and ts > float(old_ts))
                    elif new_frame is not None and not old_ts:
                        filled = int(newq.get('bars') or 0)
                    entry['filled_bars'] = filled
                    entry['gap_after'] = int(newq.get('gap_count') or 0)
                    entry['missing_after'] = int(
                        newq.get('missing_bars') or 0)
                    entry['complete_after'] = bool(newq.get('complete'))
                except Exception:                                # noqa: BLE001
                    ...
                # 刷新盘口 / 持仓 / 挂单（补偿“盘口”部分）
                try:
                    cell0 = symbol
                    layout = dict(live_info.get('layout') or {})
                    layout_symbols = layout.get('symbols') or []
                    if layout_symbols:
                        cell0 = str(layout_symbols[0] or symbol)
                    pusher = getattr(self.desk, '_push_watch_payloads', None)
                    if callable(pusher) and feed is not None:
                        pusher(symbol, cell0, feed, None)
                        entry['book_refreshed'] = True
                    else:
                        book_fn = getattr(self.desk, 'book_payload', None)
                        push = getattr(self.desk, 'push', None)
                        if callable(book_fn) and callable(push):
                            push(book_fn(symbol, feed))
                            entry['book_refreshed'] = True
                except Exception as error:                       # noqa: BLE001
                    entry['book_error'] = _redact(repr(error))
        # 写入事件汇总
        tabs_list = compensation.get('tabs')
        if not isinstance(tabs_list, list):
            tabs_list = compensation['tabs'] = []
        tabs_list.append(entry)
        compensation['filled_bars'] = int(
            compensation.get('filled_bars') or 0) + int(
                entry.get('filled_bars') or 0)
        compensation['gap_after'] = int(
            compensation.get('gap_after') or 0) + int(
                entry.get('gap_after') or 0)
        if entry.get('book_refreshed'):
            compensation['book_refreshed_pages'] = int(
                compensation.get('book_refreshed_pages') or 0) + 1
        label = str(event.get('label') or kind or '行情源')
        if entry.get('status') == 'done':
            tail = '，盘口已刷新' if entry.get('book_refreshed') else ''
            self._log(
                f'[行情源] {label} 补偿刷新 {symbol}：'
                f"补齐 {entry.get('filled_bars', 0)} 根，"
                f"缺口 {entry.get('gap_before', 0)} → "
                f"{entry.get('gap_after', 0)}{tail}",
                'info')
        elif entry.get('status') == 'failed':
            self._log(
                f'[行情源] {label} 补偿刷新 {symbol} 失败：'
                f"{entry.get('error') or '未知错误'}", 'warning')
        self._remember(event)
        self._finalize_if_done(event_id)
        return True

    def process_pending(self, limit: int = 1) -> int:
        done = 0
        for _ in range(max(0, int(limit))):
            if not self.process_one():
                break
            done += 1
        return done


__all__ = ['FeedRecoveryManager', 'DEFAULT_EVENTS_FILE']
