# coding: utf-8
"""行情源健康状态机（Talyx 风格统一管理）—— G / 稳定性改造。

把原来散在 `Desk` 里的：
* 行情源状态 / 历史 / 最近错误（failed / recovering / connecting / live）
* capped backoff（5/10/20/40 秒、最多 4 次、最长 5 分钟）
* 自动重试调度（主线程 tick 一次一个源）
* 手动暂停自动重试 / 强制刷新
* 单源失败 vs 多源同时失败的 scope 区分
* 源快照（状态条 / 右侧面板 / 登录提示共用）

统一收口到一个可测试的 `FeedHealthManager`。Desk 只保留薄转发方法
（保持既有测试 / 调用方兼容）。管理器不自己持有 socket / api，只读写
`Desk._feed_health` / `Desk.feeds`，由 Desk 决定实际重连动作。
"""
from __future__ import annotations

import time
from typing import Any


class FeedHealthManager:
    BACKOFFS = (5.0, 10.0, 20.0, 40.0)
    MAX_AUTO_RETRIES = 4
    MAX_RETRY_DURATION = 300.0
    LABELS = {
        'futures': '期货（天勤）', 'stocks': '股票（FutuOpenD）',
        'crypto': '加密行情', 'ctp': '期货（CTP）', 'xtp': 'XTP 交易',
        # ★ 用户 2026-12-25：外盘三类源的断流标签（以前只显示英文 kind ✗）
        'global': '全球（Yahoo · 延迟）',
        'fx': '外汇（Swissquote）',
        'mt5': 'MT5（券商）',
        'ib': 'IB（Interactive Brokers）',
    }

    def __init__(self, desk: Any):
        self.desk = desk

    # ------------------------------------------------------------ 存储
    def _store(self) -> dict[str, dict[str, Any]]:
        store = getattr(self.desk, '_feed_health', None)
        if not isinstance(store, dict):
            store = {}
            try:
                self.desk._feed_health = store
            except Exception:                                    # noqa: BLE001
                ...
        return store

    @staticmethod
    def _kind(feed: Any) -> str:
        return str(getattr(feed, 'kind', feed) or 'feed')

    def label(self, kind: Any) -> str:
        key = self._kind(kind)
        return str(self.LABELS.get(key, key))

    def get(self, feed: Any) -> dict[str, Any]:
        if feed is None:
            return {}
        kind = self._kind(feed)
        row = self._store().get(kind)
        return dict(row) if isinstance(row, dict) else {}

    # ------------------------------------------------------------ 开关
    def auto_retry_paused(self) -> bool:
        try:
            from . import user_prefs as _prefs
            return bool((_prefs.settings() or {}).get(
                'feed_auto_retry_paused'))
        except Exception:                                        # noqa: BLE001
            return False

    # ------------------------------------------------------------ 状态迁移
    def note(self, feed: Any, state: str, reason: str = '',
             remedy: str = '', retry_at: float | None = None,
             scope: str = 'source', error: str = '',
             attempt: int | None = None,
             auto_retry: bool | None = None,
             restart_retry: bool = False) -> dict[str, Any]:
        store = self._store()
        kind = self._kind(feed)
        old = store.get(kind) if isinstance(store.get(kind), dict) else {}
        state_text = str(state or 'live')
        history = list(old.get('history') or []) if isinstance(
            old.get('history'), list) else []
        last_error = str(old.get('last_error') or '')
        recovered_at = old.get('recovered_at')
        retry_started_at = None if restart_retry else old.get('retry_started_at')
        appended: dict[str, Any] | None = None
        if state_text in ('failed', 'recovering', 'connecting', 'degraded'):
            if not retry_started_at:
                retry_started_at = time.time()
            reason_text = str(reason or '')
            event = {
                'at': time.time(), 'state': state_text,
                'reason': reason_text, 'error': str(error or ''),
                'retry_at': float(retry_at) if retry_at else None,
            }
            if reason_text or str(error or ''):
                last_error = reason_text or str(error or '')
            if not history or (
                    str(history[-1].get('state') or '') != state_text
                    or str(history[-1].get('reason') or '') != reason_text):
                history.append(event)
                history = history[-5:]
                appended = event
        elif state_text == 'live':
            retry_started_at = None
            if str(old.get('state') or '') in (
                    'failed', 'recovering', 'connecting', 'degraded'):
                recovered_at = time.time()
                event = {
                    'at': recovered_at, 'state': 'live',
                    'reason': '已恢复', 'error': '',
                }
                history.append(event)
                history = history[-5:]
                appended = event
        if attempt is None:
            if state_text == 'live':
                attempt = 0
            else:
                attempt = int(old.get('attempt') or 0)
        if auto_retry is None:
            auto_retry = (False if state_text == 'live'
                          else bool(old.get('auto_retry')))
        row = {
            'state': state_text, 'reason': str(reason or ''),
            'remedy': str(remedy or ''),
            'retry_at': float(retry_at) if retry_at else None,
            'scope': str(scope or 'source'), 'error': str(error or ''),
            'attempt': int(attempt), 'auto_retry': bool(auto_retry),
            'history': history, 'last_error': last_error,
            'recovered_at': recovered_at,
            'retry_started_at': retry_started_at,
            'at': time.time(),
        }
        store[kind] = row
        # ★ 断线事件记录 + 恢复补偿刷新（FeedRecoveryManager；无回调时跳过 ✓）
        transition = getattr(self.desk, '_on_feed_health_transition', None)
        if callable(transition):
            try:
                transition(kind, str(old.get('state') or ''),
                           state_text, row, appended)
            except Exception:                                    # noqa: BLE001
                ...
        if appended is not None:
            try:
                log = getattr(self.desk, 'push_log', None)
                if callable(log):
                    label = self.label(kind)
                    if appended.get('state') == 'live':
                        log(f'[行情源] {label} 已恢复', 'success')
                    else:
                        log(f"[行情源] {label} {appended.get('state')}: "
                            f"{appended.get('reason') or '连接异常'}",
                            'warning' if appended.get('state') == 'failed'
                            else 'info')
            except Exception:                                    # noqa: BLE001
                ...
        # 清掉每页状态签名 → 下一拍一定重推（状态变化不延迟）✓
        for info in list(getattr(self.desk, 'tabs', {}).values()):
            if isinstance(info, dict):
                info.pop('_market_status_sig', None)
        pages = getattr(self.desk, '_page_infos', None)
        if isinstance(pages, dict):
            for info in pages.values():
                if isinstance(info, dict):
                    info.pop('_market_status_sig', None)
        return row

    # ------------------------------------------------------------ backoff
    def schedule_retry(self, feed: Any, reason: str = '',
                       remedy: str = '', error: str = '',
                       scope: str = 'source') -> dict[str, Any]:
        old = self.get(feed)
        # ★ 上一轮自动重试已耗尽（failed / auto_retry=False 且已跑满次数）后，
        #   看门狗再次发现长时间无行情时开启**新一轮**重试周期（不再永久放弃）✓
        restart = (str(old.get('state') or '') == 'failed'
                   and not bool(old.get('auto_retry'))
                   and int(old.get('attempt') or 0) >= self.MAX_AUTO_RETRIES)
        if restart:
            attempt = 1
            elapsed = 0.0
        else:
            attempt = int(old.get('attempt') or 0) + 1
            started = old.get('retry_started_at')
            elapsed = (time.time() - float(started)) if started else 0.0
        if attempt > self.MAX_AUTO_RETRIES \
                or elapsed >= float(self.MAX_RETRY_DURATION):
            why = (f'已自动重试 {self.MAX_AUTO_RETRIES} 次'
                   if attempt > self.MAX_AUTO_RETRIES
                   else f'自动重连已超过 {int(self.MAX_RETRY_DURATION)} 秒')
            return self.note(
                feed, 'failed',
                reason=f'{reason}（{why}仍失败，请手动重试 / 重新连接）',
                remedy=remedy, retry_at=None, scope=scope, error=error,
                attempt=self.MAX_AUTO_RETRIES, auto_retry=False)
        delay = float(self.BACKOFFS[min(attempt - 1, len(self.BACKOFFS) - 1)])
        return self.note(
            feed, 'recovering', reason=reason, remedy=remedy,
            retry_at=time.time() + delay, scope=scope, error=error,
            attempt=attempt, auto_retry=True, restart_retry=restart)

    # ------------------------------------------------------------ 调度
    def process_retries(self) -> None:
        desk = self.desk
        paused = self.auto_retry_paused()
        forced = getattr(desk, '_feed_force_retry', None)
        if not isinstance(forced, set):
            forced = set()
            try:
                desk._feed_force_retry = forced
            except Exception:                                    # noqa: BLE001
                ...
        if paused and not forced:
            return
        now = time.time()
        for feed in list(getattr(desk, 'feeds', None) or []):
            kind = str(getattr(feed, 'kind', '') or '')
            row = self.get(feed)
            if not row or not row.get('auto_retry'):
                continue
            is_forced = kind in forced
            if paused and not is_forced:
                continue
            retry_at = row.get('retry_at')
            if not retry_at or float(retry_at) > now:
                continue
            if str(row.get('state') or '') not in (
                    'recovering', 'failed', 'connecting'):
                continue
            if getattr(desk, '_login_busy', False) or getattr(
                    desk, '_connect_pending', None):
                continue
            forced.discard(kind)
            self.note(
                feed, 'connecting',
                reason=str(row.get('reason') or '正在自动重连行情源…'),
                remedy=str(row.get('remedy') or '正在自动重连'),
                retry_at=None,
                scope=str(row.get('scope') or 'network'),
                error=str(row.get('error') or ''),
                attempt=int(row.get('attempt') or 0), auto_retry=True)
            began = False
            try:
                if kind == 'futures':
                    reconnect = getattr(desk, '_reconnect_feed', None)
                    if callable(reconnect):
                        result = reconnect(feed)
                        # 兼容旧实现：返回 None 视为已受理 ✓
                        began = result is not False
                        if result is False:
                            cur = self.get(feed)
                            if (str(cur.get('state') or '') == 'failed'
                                    and not cur.get('auto_retry')):
                                # 缺少账号 / 密码等必须用户处理：不要自动复活
                                break
                    else:
                        raise RuntimeError('reconnect_feed missing')
                elif kind in ('stocks', 'crypto', 'ctp', 'xtp'):
                    reconnect = getattr(desk, '_on_reconnect_source', None)
                    if callable(reconnect):
                        reconnect({'kind': kind})
                        began = True
                    else:
                        raise RuntimeError('reconnect source handler missing')
                else:
                    self.note(
                        feed, 'failed',
                        reason=str(row.get('reason') or '行情源不可用'),
                        remedy=str(row.get('remedy')
                                   or '请在登录面板重新连接'),
                        retry_at=None,
                        scope=str(row.get('scope') or 'source'),
                        error=str(row.get('error') or ''),
                        attempt=int(row.get('attempt') or 0),
                        auto_retry=False)
                    continue
            except Exception as error:                           # noqa: BLE001
                log = getattr(desk, 'push_log', None)
                if callable(log):
                    log(f'自动重连行情源失败：{error!r}', 'warning')
                try:
                    self.schedule_retry(
                        feed, reason='自动重连发起失败，稍后再试…',
                        remedy=str(row.get('remedy') or '请在登录面板重新连接'),
                        scope=str(row.get('scope') or 'network'),
                        error=str(error))
                except Exception:                            # noqa: BLE001
                    ...
                break
            if not began:
                # 重连没有真正排入（例如凭据临时读取失败）→ 不能停在
                # connecting + retry_at=None；立刻按退避排下一次 ✓
                try:
                    self.schedule_retry(
                        feed, reason='自动重连未能发起，稍后再试…',
                        remedy=str(row.get('remedy') or '请在登录面板重新连接'),
                        scope=str(row.get('scope') or 'network'),
                        error='reconnect not queued')
                except Exception:                            # noqa: BLE001
                    ...
            break

    # ------------------------------------------------------------ 快照
    #: 5 个登录入口接口：左侧（未登录）也要固定显示在右侧「行情源状态」✓
    LOGIN_FEED_KINDS = ('futures', 'stocks', 'crypto', 'ctp', 'xtp')

    def snapshot(self) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        seen: set[str] = set()

        def append_feed(feed: Any, kind: str) -> None:
            health = self.get(feed)
            try:
                available = bool(feed.available())
            except Exception:                                    # noqa: BLE001
                available = False
            state = str(health.get('state') or (
                'live' if available else 'unavailable'))
            rows.append({
                'kind': kind,
                'label': self.label(kind),
                'state': state,
                'available': available,
                'reason': str(health.get('reason') or ''),
                'retry_at': health.get('retry_at'),
                'attempt': int(health.get('attempt') or 0),
                'auto_retry': bool(health.get('auto_retry')),
                'scope': str(health.get('scope') or 'source'),
                'history': list(health.get('history') or [])[-5:],
                'last_error': str(health.get('last_error') or ''),
                'recovered_at': health.get('recovered_at'),
                'retry_started_at': health.get('retry_started_at'),
                'retry_elapsed_seconds': (
                    round(time.time() - float(health['retry_started_at']), 1)
                    if health.get('retry_started_at') else 0.0),
                'login_entry': kind in self.LOGIN_FEED_KINDS,
            })

        feeds_by_kind: dict[str, Any] = {}
        for feed in list(getattr(self.desk, 'feeds', None) or []):
            kind = str(getattr(feed, 'kind', '') or '')
            if kind and kind not in feeds_by_kind:
                feeds_by_kind[kind] = feed
        # 先按固定顺序放 5 个登录接口；没有 feed（未登录 / 未连接）也补一行
        for kind in self.LOGIN_FEED_KINDS:
            seen.add(kind)
            feed = feeds_by_kind.get(kind)
            if feed is not None:
                append_feed(feed, kind)
                continue
            # 没有 feed（如 XTP 只有交易通道 / 未登录）→ 有健康记录就沿用，
            # 登录成功后立刻变成 live，右侧栏按钮同步显示「刷新」✓
            health = self.get(kind)
            state = str(health.get('state') or 'unavailable')
            rows.append({
                'kind': kind,
                'label': self.label(kind),
                'state': state,
                'available': state == 'live',
                'reason': str(health.get('reason')
                              or ('已连接' if state == 'live'
                                  else '未登录 / 未连接')),
                'retry_at': health.get('retry_at'),
                'attempt': int(health.get('attempt') or 0),
                'auto_retry': bool(health.get('auto_retry')),
                'scope': str(health.get('scope') or 'source'),
                'history': list(health.get('history') or [])[-5:],
                'last_error': str(health.get('last_error') or ''),
                'recovered_at': health.get('recovered_at'),
                'retry_started_at': health.get('retry_started_at'),
                'retry_elapsed_seconds': (
                    round(time.time() - float(health['retry_started_at']), 1)
                    if health.get('retry_started_at') else 0.0),
                'login_entry': True,
            })
        # 其余行情源（全球 / 外汇 / MT5 / IB …）按原有顺序追加 ✓
        for kind, feed in feeds_by_kind.items():
            if kind in seen:
                continue
            seen.add(kind)
            append_feed(feed, kind)
        return rows

    def outage_scope(self, feed: Any, health: dict | None = None
                     ) -> tuple[str, str]:
        kind = str(getattr(feed, 'kind', '') or '')
        label = self.label(kind)
        health = dict(health or {})
        scope = str(health.get('scope') or 'source')
        if scope != 'network':
            return scope, ''
        feeds = list(getattr(self.desk, 'feeds', None) or [])
        peers_healthy = 0
        peers_total = 0
        for other in feeds:
            if other is feed:
                continue
            peers_total += 1
            try:
                ok = bool(other.available())
            except Exception:                                    # noqa: BLE001
                ok = False
            h = self.get(other)
            state = str(h.get('state') or ('live' if ok else 'unavailable'))
            if ok and state not in ('failed', 'recovering', 'connecting'):
                peers_healthy += 1
        if peers_healthy > 0:
            return 'source', f'{label} 网络连接异常'
        if peers_total > 0:
            return 'network', '网络连接异常（多个行情源不可用）'
        return 'network', '网络 / 行情延迟'


__all__ = ['FeedHealthManager']
