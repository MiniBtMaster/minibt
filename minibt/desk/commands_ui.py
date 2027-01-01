# -*- coding: utf-8 -*-
"""前端状态 / 性能 / worker 命令（P2-2 从 app.py 拆出的域 mixin）。"""
from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..packs import MissingPackError as _MissingPackError
from . import protocol as _protocol
from .app_helpers import _PROCESS_START, qt_argv
from .feeds import looks_like_contract

if TYPE_CHECKING:
    from .app import Desk

__all__ = ['UICommands']


class UICommands:
    COMMANDS = {
        'client_perf': '_on_client_perf',
        'perf_stats': '_on_perf_stats',
        'worker_status': '_on_worker_status',
        'worker_restart': '_on_worker_restart',
        'ui_state': '_on_ui_state',
        'ui_stall': '_on_ui_stall',
        'window_action': '_on_window_action',
    }

    def _on_window_action(self, payload=None) -> dict[str, Any]:
        """桌面窗口按钮（顶栏 最小化 / 最大化·还原 / 关闭 / 拖动 / 缩放）✓"""
        payload = payload if isinstance(payload, Mapping) else {}
        action = str(payload.get('action') or '').strip().lower()
        window = getattr(self, '_window', None)
        if window is None:
            return {'ok': False, 'reason': 'no-window'}
        try:
            if action == 'minimize':
                handled = window.minimize()
            elif action in ('toggle_maximize', 'maximize_or_restore'):
                handled = window.toggle_maximize()
            elif action == 'close':
                handled = window.request_close()
            elif action == 'drag':
                handled = window.begin_system_move()
            elif action == 'resize':
                handled = window.begin_system_resize(
                    str(payload.get('edge') or ''))
            else:
                return {'ok': False, 'reason': 'unknown-action'}
            return {'ok': True, 'action': action,
                    'handled': bool(handled)}
        except Exception as error:                           # noqa: BLE001
            return {'ok': False, 'reason': repr(error)}

    def _on_client_perf(self, payload=None):
        """前端端到端指标上报（longtask / rAF lag / source-to-screen）✓"""
        payload = payload if isinstance(payload, Mapping) else {}
        try:
            self._client_perf = {
                'longtask': dict(payload.get('longtask') or {}),
                'raf': dict(payload.get('raf') or {}),
                'patch': dict(payload.get('patch') or {}),
                # ★ 资源瀑布 / chunk 下载+执行耗时：诊断包 / perf_report 都要看 ✓
                'resources': list(payload.get('resources') or [])[:80],
                'chunks': list(payload.get('chunks') or [])[:80],
                'prefetch': dict(payload.get('prefetch') or {}),
                # ★ chunk 加载 / 工作区恢复失败（诊断包直接看 ✓）
                'failures': list(payload.get('failures') or [])[:40],
                'fcp_ms': payload.get('fcp_ms'),
                'window_s': payload.get('window_s'),
                'at': round(time.time(), 3),
            }
        except Exception:                                        # noqa: BLE001
            self._client_perf = {}
        # 真实桌面会话基线：可选把每次上报落盘（配合 collect_client_perf.py）✓
        perf_file = str(os.environ.get('MINIBT_DESK_CLIENT_PERF_FILE')
                        or '').strip()
        if perf_file:
            try:
                target = Path(perf_file)
                target.parent.mkdir(parents=True, exist_ok=True)
                temp = target.with_suffix(target.suffix + '.tmp')
                temp.write_text(json.dumps(
                    self._client_perf, ensure_ascii=False, indent=2),
                    encoding='utf-8')
                os.replace(temp, target)
            except Exception:                                    # noqa: BLE001
                ...
        return self._client_perf


    def _on_perf_stats(self, payload=None):
        report = self.perf_report()
        try:
            self.push({'type': 'perf_stats', 'report': report})
        except Exception:                                        # noqa: BLE001
            ...
        return report


    def _on_worker_status(self, payload=None) -> dict[str, Any]:
        del payload
        status = self.worker_pool_view()
        self.push({'type': 'worker_status', **status})
        return status


    def _on_worker_restart(self, payload=None) -> dict[str, Any]:
        """重启指标 worker（默认 compute；也可传 name）✓"""
        data = payload if isinstance(payload, Mapping) else {}
        raw_name = str(data.get('name') or 'compute').strip()
        names = (['compute', 'strategy']
                 if raw_name in ('', '*', 'all', 'pool')
                 else [raw_name or 'compute'])
        from .worker import restart_shared_worker
        restarted: list[str] = []
        failures: list[str] = []
        for name in names:
            if name == 'strategy':
                try:
                    from .worker import existing_shared_worker
                    if existing_shared_worker('strategy') is None:
                        continue
                except Exception:                                # noqa: BLE001
                    ...
            try:
                restart_shared_worker(name)
                restarted.append(name)
            except Exception as error:                           # noqa: BLE001
                failures.append(f'{name}: {type(error).__name__}: {error}')
        with self._compute_worker_lock:
            self._compute_worker = None
        if restarted:
            self.push_log(
                f'已重启指标进程：{"、".join(restarted)}', 'success')
        if failures:
            self.push_log(
                f'重启指标进程失败：{"；".join(failures)}', 'error')
            self.push(_protocol.patch_toast(
                '重启指标进程失败', 'error', detail='；'.join(failures)[:300]))
        elif restarted:
            self.push(_protocol.patch_toast(
                f'已重启指标进程：{"、".join(restarted)}', 'success'))
        status = self.worker_pool_view()
        self.push({'type': 'worker_status', **status})
        return status


    def _on_ui_state(self, payload) -> None:
        """前端上报**当前可见的页面**（首页 / 报价 / 看盘…）✓

        行情类页面（首页 / 行情报价）没打开时**不拉报价**：
        实盘 `query_quotes` 一次可能卡好几秒，后台空转会把界面拖住
        （用户反馈"登录时页面卡住"）✓
        """
        payload = payload or {}
        try:
            new_page = str(payload.get('page') or '')
            new_symbol = str(payload.get('symbol') or '')
            if not new_symbol and new_page.startswith('chart:'):
                new_symbol = new_page[len('chart:'):].split('~', 1)[0]
            prev = getattr(self, 'ui_state', None) or {}
            prev_page = str(prev.get('page') or '')
            prev_symbol = str(prev.get('symbol') or '')
            was_hidden = bool(prev.get('hidden'))
            hidden = bool(payload.get('hidden'))
            self.ui_state = {
                'home': bool(payload.get('home')),
                'quote': bool(payload.get('quote')),
                'chart': bool(payload.get('chart')),
                # ★ P0-4：当前激活页 / 激活图表合约（隐藏 tab 降频用）✓
                'page': str(payload.get('page') or ''),
                'symbol': str(payload.get('symbol') or ''),
                # ★ P1-5：窗口隐藏 / 最小化 → 暂停高频刷新；恢复时全量重推 ✓
                'hidden': hidden,
            }
            # ★ 启动首屏真正上报激活页（boot 补丁之后）→ 价格预警解禁计时 ✓
            if (getattr(self, '_booted', False) and not hidden
                    and str(payload.get('page') or '')
                    and not getattr(self, '_ui_ready_at', 0.0)):
                self._ui_ready_at = time.monotonic()
            # ★ 第 5 项：WS 服务端按订阅 scope 过滤了隐藏页补丁 → 切回时
            #   清掉该 tab 的 K 线 / 指标 / 格子指纹，下一拍强制全量重推 ✓
            page_changed = bool((prev_page or prev_symbol) and new_symbol and (
                new_symbol != prev_symbol or new_page != prev_page))
            if page_changed or (was_hidden and not hidden):
                self._resync_active_tab(new_page or prev_page or '',
                                        new_symbol or prev_symbol or '')
                if not hidden:
                    # 恢复可见 → 下一拍立即刷新（不等 500ms 定时器）✓
                    self._tick_at = 0.0
        except Exception:                                    # noqa: BLE001
            self.ui_state = {'home': False, 'quote': False,
                             'chart': False, 'page': '', 'symbol': '',
                             'hidden': False}


    def _on_ui_stall(self, payload) -> None:
        """前端心跳发现**主线程卡住** → 记一笔（排查界面卡死的唯一线索 ✓）

        前端 `requestAnimationFrame` 的间隔一旦超过 1.5 秒，就说明 JS 主线程
        被卡住了（WebSocket 堵 / 巨量补丁 / 同步渲染）。这里只记录，不做事 ✓
        """
        payload = payload or {}
        try:
            span = float(payload.get('ms') or 0.0) / 1000.0
        except (TypeError, ValueError):
            return
        if span < 1.5:
            return
        where = str(payload.get('page') or '') or '?'
        step = getattr(self, '_tick_step', '') or '?'
        # ★ 用户 2026-12-26：加两样线索 ——
        #   * 后端这段时间里跑过的**慢命令**（>0.3s，主线程同步做 = 界面停摆）
        #   * 前端这段时间里**最贵的补丁类型**（谁是主线程的元凶）
        extra = ''
        try:
            now = time.monotonic()
            window = max(1.5, span) + 1.0
            names = []
            for at, name, spent in reversed(
                    list(getattr(self, '_slow_commands', None) or [])):
                if now - float(at) <= window:
                    names.append(f'{name} {float(spent):.2f}s')
                if len(names) >= 3:
                    break
            if names:
                extra += f'；后端慢命令：{" / ".join(names)}'
        except Exception:                                    # noqa: BLE001
            ...
        patches = str(payload.get('patches') or '')
        if patches:
            extra += f'；前端最贵补丁：{patches}'
        self.push_log(
            f'[性能] 界面卡顿 {span:.1f}s（页面 {where}；后端最近一步：{step}'
            f'{extra}）', 'warning')

    def start_worker_warmup(self) -> None:
        """P0-4：后台预热 compute / strategy worker（首次回测不再等 3~4s）✓"""
        if getattr(self, '_worker_warm_started', False):
            return
        if str(os.environ.get('MINIBT_DESK_NO_WARMUP') or '').lower() in (
                '1', 'true', 'yes', 'on'):
            return
        self._worker_warm_started = True

        def work() -> None:
            try:
                from .worker import (
                    DEFAULT_PREWARM_MODULES, shared_worker,
                    start_worker_patrol,
                )

                def prewarm(name: str, modules: tuple, timeout: float) -> None:
                    try:
                        client = shared_worker(name)
                        client.call('prewarm',
                                    {'modules': list(modules)},
                                    timeout=timeout)
                        if name == 'compute':
                            warm_call = getattr(client, 'call_readonly', None)
                            if callable(warm_call):
                                # 首次指标计算预热：解码帧 + MA/MACD + 回包
                                rows = 128
                                warm_frame = {
                                    'columns': ['datetime', 'close'],
                                    'data': {
                                        'datetime': [
                                            1700000000 + i * 60
                                            for i in range(rows)],
                                        'close': [
                                            100.0 + i * 0.01
                                            for i in range(rows)],
                                    },
                                    'rows': rows,
                                }
                                warm_call('indicator_compute', {
                                    'frame': warm_frame,
                                    'frame_key': '__desk_warmup__',
                                    'frame_sig': 'warmup',
                                    'symbol': '__desk_warmup__',
                                    'selected': [
                                        {'key': 'MA',
                                         'params': {'length': 20}},
                                        {'key': 'MACD', 'params': {}},
                                    ],
                                    'limit': rows,
                                }, timeout=30.0)
                    except Exception:                            # noqa: BLE001
                        ...

                # compute worker：首帧指标 + 完整库（pta_ha 等走 numba/pandas_ta）
                # ★ scipy.linalg / numba / pandas_ta 必须在 worker 主线程预导入，
                #   否则 Windows 线程池首次加载会卡 20~60s ✓
                threading.Thread(
                    target=prewarm,
                    args=('compute', tuple(DEFAULT_PREWARM_MODULES), 60.0),
                    name='desk-warm-compute', daemon=True).start()

                # strategy worker：quantstats / scipy 较慢（~4s），延后再
                # 在后台预热，别和首屏 / compute 预热抢 CPU ✓
                try:
                    delay = float(os.environ.get(
                        'MINIBT_DESK_STRATEGY_WARM_DELAY') or 1.0)
                except (TypeError, ValueError):
                    delay = 1.0

                def strategy_warm() -> None:
                    if delay > 0:
                        time.sleep(delay)
                    if getattr(self, '_closed', False):
                        return
                    prewarm('strategy',
                            ('quantstats', 'scipy.stats', 'scipy.linalg'),
                            120.0)

                threading.Thread(
                    target=strategy_warm, name='desk-warm-strategy',
                    daemon=True).start()
                if (not os.environ.get('MINIBT_DESK_NO_PATROL')
                        and not os.environ.get('PYTEST_CURRENT_TEST')):
                    try:
                        start_worker_patrol()
                    except Exception:                                # noqa: BLE001
                        ...
            except Exception:                                    # noqa: BLE001
                ...

        threading.Thread(target=work, name='desk-worker-warmup',
                         daemon=True).start()

    def _worker_frame_call_async(self, client, op: str, frame,
                                 base_args: dict, *, frame_key: str,
                                 on_done, on_event=None):
        """异步版帧增量调用（replay_batch）；回调线程里处理 cache_miss ✓"""
        key = str(frame_key or op)
        lock = self._frame_send_key_lock(key)
        # 异步不阻塞调用方（主线程）：拿不到锁就整帧发，不更新增量基线 ✓
        got_lock = lock.acquire(blocking=False)
        finished = {'done': False}

        def finish(result, error, *, state=None, retry: bool = True):
            if finished['done']:
                return
            if (retry and error is None and isinstance(result, dict)
                    and result.get('cache_miss')):
                self._invalidate_frame_state(key)
                full_args, full_state = self._build_frame_request(
                    key, frame, base_args, force_full=True)
                try:
                    client.call_async(
                        op, full_args, on_event=on_event,
                        on_done=lambda res, err: finish(
                            res, err,
                            state=(full_state if got_lock else None),
                            retry=False))
                except Exception as exc:                         # noqa: BLE001
                    finish(None, exc, retry=False)
                return
            finished['done'] = True
            try:
                if got_lock:
                    if error is None and state is not None:
                        self._frame_send_state[key] = state
                    else:
                        self._invalidate_frame_state(key)
            finally:
                if got_lock:
                    try:
                        lock.release()
                    except RuntimeError:
                        ...
            try:
                on_done(result, error)
            except Exception:                                    # noqa: BLE001
                ...

        try:
            args, new_state = self._build_frame_request(
                key, frame, base_args, force_full=not got_lock)
            if not got_lock:
                new_state = None
            req = client.call_async(
                op, args, on_event=on_event,
                on_done=lambda res, err: finish(res, err, state=new_state))
            return req
        except Exception:
            self._invalidate_frame_state(key)
            if got_lock:
                try:
                    lock.release()
                except RuntimeError:
                    ...
            raise


    def _suite_tick(self) -> None:
        """每 1 秒：条件单触发 + 定时任务（都只在页面打开后才有对象）"""
        now = time.monotonic()
        if now - self._suite_at < 1.0:
            return
        self._suite_at = now
        bench = self._workbench
        if bench is not None and bench.conditional():
            prices = {}
            for symbol in {str(item.get('symbol') or '')
                           for item in bench.conditional()}:
                if not symbol:
                    continue
                row = (self._last_rows or {}).get(symbol) or {}
                value = row.get('last')
                if value is not None:
                    prices[symbol] = value
            try:
                fired = bench.check_conditions(prices)
            except Exception as error:                           # noqa: BLE001
                self.push_log(f'[工作台] 条件单检查失败：{error!r}', 'warning')
                fired = []
            for item in fired:
                self.push(_protocol.patch_toast(
                    str(item.get('text') or '条件单已触发'),
                    'success' if item.get('ok') else 'warning'))
            if fired:
                self.push(bench.snapshot())
                self.push(self._account_patch())
        ops = self._ops
        if ops is not None:
            try:
                # ★ v1.3.7-79：只**提交**，真正的执行在后台线程（AI 任务要跑几分钟，
                #   不能卡住这一拍 ✗）；结果由 on_result 推回来 ✓
                ops.submit_due()
            except Exception as error:                           # noqa: BLE001
                self.push_log(f'[运维] 定时任务提交失败：{error!r}', 'warning')
        tick_recorder = getattr(self, '_tick_recorder', None)
        if tick_recorder is not None and tick_recorder.running:
            try:
                targets = tick_recorder.target_symbols(
                    list(self.tabs.keys()))[:20]
                for symbol in targets:
                    rows = self._orderflow_ticks(symbol, limit=200)
                    if rows:
                        tick_recorder.capture(symbol, rows)
                    snap = self._quote_book_levels(symbol)
                    if snap:
                        self._record_book(symbol, snap[0], snap[1])
            except Exception as error:                           # noqa: BLE001
                self.push_log(f'[订单流] 逐笔录制失败：{error!r}', 'warning')

    def _index_step(self) -> None:
        if self._quotes_blocked():
            return
        """主线程：每次建一小批索引（`tick()` 里调用 ✓）"""
        if not getattr(self, '_symbol_building', False):
            return
        # ★ 用户正在操作 / 刚登录 → 先别建（建索引会同步碰 tqsdk，卡的是主线程 ✗）
        now = time.monotonic()
        if getattr(self, '_login_busy', False):
            return
        if not getattr(self, '_index_forced', False) and now - float(getattr(self, '_last_cmd_at', 0.0)) < 8.0:
            return
        if now < float(getattr(self, '_index_next_at', 0.0)):
            return
        # ★ 没连行情源时**不要**建索引（用户实测：离线也刷「共 5577 个」✗）：
        #   索引靠各行情源本地合约字典，没连接时只能拿到本地缓存，
        #   白跑一遍还占着 tick 的时间；连上以后搜索会再触发 ✓
        # ★ 不能只看 `current_feed()`：报价页筛选停在期货时，只登录了
        #   加密 / 股票的人也会被当成「没连行情源」→ 索引永远建不完 ✗
        feeds = list(getattr(self, 'feeds', []) or [])
        available = False
        for item in feeds:
            if getattr(item, 'kind', '') not in ('futures', 'ctp',
                                                  'stocks', 'crypto'):
                continue
            try:
                if getattr(item, 'available', lambda: False)():
                    available = True
                    break
            except Exception:                                    # noqa: BLE001
                continue
        if not available:
            self._symbol_building = False
            self._index_jobs = None
            self.push_log_once(
                'index-offline',
                '合约索引：没有连接行情源，先跳过（登录后自动建立 ✓）', 'info')
            return
        job = self._index_jobs
        try:
            label, rows = next(job)
        except StopIteration:
            from . import symbol_index as _index
            rows = self._symbol_rows or []
            _index.save(rows)
            self._symbol_building = False
            self._index_jobs = None
            self._index_forced = False
            self._symbol_rows = rows
            self.push_log(f'合约索引已更新：共 {len(rows)} 个', 'success')
            self.push({'type': 'symbol_index', 'count': len(rows),
                       'markets': _index.markets_payload()})
            return
        except Exception as error:                               # noqa: BLE001
            self._symbol_building = False
            self._index_jobs = None
            self.push_log(f'合约索引增量更新失败：{error!r}', 'warning')
            return
        # ★ 单批超过 1 秒 → 说明这一批很重，歇 3 拍再做（把卡顿摊开 ✓）
        spent = time.monotonic() - now
        if spent > 1.0:
            self._index_next_at = time.monotonic() + 1.5
            self.push_log(f'[性能] 索引·{label} 耗时 {spent:.1f}s，稍后再继续',
                          'warning')
        before = len(self._symbol_rows or [])
        self._symbol_rows = rows
        added = max(0, len(rows) - before)
        if added:
            self.push_log(
                f'索引·{label}：新增 {added} 个，累计 {len(rows)} 个', 'info')
        else:
            self.push_log(
                f'索引·{label}：无新增（已缓存 {len(rows)} 个）', 'info')

    def _favorite_entry_index(self) -> dict:
        """收藏用的轻量元数据索引（**不阻塞**构建完整指标目录 ✓）

        旧实现走 `picker_items()` → `indicator_catalog.catalog()`：首次冷缓存要
        反射全部指标库，实测 1.08~1.23s，会把 Qt 主线程和首屏 rAF 一起卡住。
        这里只取缓存 / 后台构建结果；建好后 `_on_catalog_ready` / 个人扫描回调
        会再补推一次 `favorites` ✓。
        """
        from . import indicator_catalog as _cat
        from . import personal as _pi

        index: dict[str, dict] = {}
        try:
            entries = _cat.catalog_async(
                on_ready=lambda _rows: self._on_favorites({}))
            for entry in entries:
                key = str(entry.get('key') or '')
                if key:
                    index[key] = {
                        'label': str(entry.get('label')
                                     or entry.get('name') or key),
                        'provider': str(entry.get('group') or ''),
                        'params': entry.get('params') or [],
                    }
        except Exception:                                        # noqa: BLE001
            ...
        for kind in ('indicator', 'strategy'):
            try:
                for entry in _pi.scan_async(
                        kind, on_ready=self._on_personal_scanned):
                    key = str(entry.get('key') or '')
                    if not key:
                        continue
                    item = dict(index.get(key) or {})
                    item['label'] = str(entry.get('label') or key)
                    item['provider'] = '个人'
                    item['params'] = (entry.get('params') or []
                                      if kind == 'indicator' else [])
                    if kind == 'strategy':
                        # ★ 必须用**完整路径**（`entry['path']`）：
                        #   前端「收藏策略 → 加到图表」把它当文件路径传给
                        #   `editor_add_indicator`；以前 `file` 在前 → 只给了
                        #   文件名 `S.py`（相对路径）→ 后端找不到文件，
                        #   点了菜单没反应 ✗（用户 2026-12-23）
                        item['desc'] = str(entry.get('path')
                                          or entry.get('file') or '')
                    index[key] = item
            except Exception:                                    # noqa: BLE001
                ...
        return index

    def _pump_error(self, error) -> None:
        """行情泵异常 → 清掉无效订阅，别让一次报错把整台泵打死 ✓"""
        # ★ TqSdk 对"不存在的合约"会抛 GraphQL 错误；如果只 catch
        #   不清理，这个订阅会每拍继续把行情泵打断 → 首页 / 报价全空 ✗
        text = str(error)
        try:
            local_names = set(self._local_dataset_names() or ())
        except Exception:                                        # noqa: BLE001
            local_names = set()
        noise: list[str] = []          # 本地数据集 / 非合约代码（不报 warning ✓）
        for bad in re.findall(r'\[([A-Za-z0-9_.]+)\]', text) + re.findall(r'instrument:\s*([A-Za-z0-9_.]+)', text):
            # ★ `PYSDK_api_...` / `PYSDK_realtime_...` 是 TqSdk 的 query/chart
            #   uuid，不是合约；不要当成无效合约去 drop / 清缓存 ✓
            if str(bad).startswith('PYSDK_'):
                continue
            # ★ 本地数据集名（`l2609_60` / `pp2609_60` / `test`）/ 不像合约的代码：
            #   天勤本来就查不到 → 安静地退订 + 清缓存，**不打 warning**
            #   （用户 2026-12-23：首页「最近打开」里的本地数据每拍刷这条告警 ✗）
            if str(bad) in local_names or not looks_like_contract(str(bad)):
                noise.append(str(bad))
                self._drop_bad_subscription(bad)
                continue
            # ★ 天勤的报错里经常只有**裸代码**（`ag2612` / `rb2701`）。
            #   先在服务端合约字典里查一下：这个品种真有该合约 →
            #   说明报错来自别处（例如拿裸代码建 TargetPosTask），
            #   **不能**把合法的 `SHFE.ag2612` 拉黑 / 从缓存删掉 ✗
            if '.' not in str(bad) and self._contract_exists(bad):
                continue
            self._drop_bad_subscription(bad)
        if noise and not self._pump_real_bad(text, local_names, noise):
            for bad in noise[:3]:
                self.push_log_once(
                    f'pump-local:{bad}',
                    f'行情泵：{bad} 是本地数据集（不是合约）→ 已跳过在线订阅；'
                    '本地数据只在「本地图表」里读，不用连行情 ✓',
                    'info')
            return
        # 同一条异常 60 秒内只提示一次（否则行情泵每拍一条 → 日志刷屏 ✗）
        now = time.monotonic()
        state = getattr(self, '_pump_warn_state', None)
        if (isinstance(state, tuple) and state[0] == text
                and now - float(state[1] or 0.0) < float(self.PUMP_WARN_GAP)):
            return
        self._pump_warn_state = (text, now)
        self.push_log(f'行情泵异常（已移除无效订阅，稍后重试）：{error!r}',
                      'warning')


    @staticmethod
    def _coalesce_outbox(patches: list) -> list:
        """合并同一会话连续的流式 delta / thinking 补丁 ✓

        模型逐 token 输出时后台线程会推几百上千条 pi_event；原来每条都单独
        runJavaScript 一次，QtWebEngine 里脚本调用次数过多既占内存又拖慢界面。
        同一 60ms 发件箱周期内的连续文本合并成一条补丁再发 ✓
        """
        out: list = []
        for patch in patches:
            # ★ 真终端输出很密（`dir /s` 能刷几千行）→ 同一 60ms 里的
            #   `terminal_data`（base64）合并成一条再发 ✓
            if (isinstance(patch, dict)
                    and patch.get('type') == 'terminal_data'
                    and patch.get('b64')):
                last = out[-1] if out else None
                if (isinstance(last, dict)
                        and last.get('type') == 'terminal_data'
                        and last.get('b64')):
                    try:
                        import base64 as _b64
                        merged = dict(last)
                        raw = (_b64.b64decode(str(last.get('b64')))
                               + _b64.b64decode(str(patch.get('b64'))))
                        merged['b64'] = _b64.b64encode(raw).decode('ascii')
                        merged['seq'] = patch.get('seq', last.get('seq'))
                        out[-1] = merged
                        continue
                    except Exception:                            # noqa: BLE001
                        ...
            if (isinstance(patch, dict)
                    and patch.get('type') in ('pi_event', 'ai_event')
                    and patch.get('event') in ('delta', 'thinking')):
                last = out[-1] if out else None
                if (isinstance(last, dict)
                        and last.get('type') == patch.get('type')
                        and last.get('event') == patch.get('event')
                        and str(last.get('id') or '')
                        == str(patch.get('id') or '')):
                    merged = dict(last)
                    merged['text'] = (str(last.get('text') or '')
                                      + str(patch.get('text') or ''))
                    out[-1] = merged
                    continue
            out.append(patch)
        return out

    def perf_report(self) -> dict[str, Any]:
        """读取性能探针（`perf_stats` 命令 / `_ab_shell/run_perf_probe.py`）✓"""
        report = self._perf.report()
        thread = getattr(self, '_market_pump_thread', None)
        report['market_pump'] = {
            'running': bool(thread is not None and thread.is_alive()),
            'calls': int(getattr(self, '_market_pump_calls', 0) or 0),
            'errors': int(getattr(self, '_market_pump_errors', 0) or 0),
        }
        try:
            from .worker import worker_health, worker_patrol_state
            report['workers'] = worker_health()
            report['worker_patrol'] = worker_patrol_state()
        except Exception:                                        # noqa: BLE001
            report['workers'] = {}
            report['worker_patrol'] = {}
        try:
            feeds = {}
            for feed in list(getattr(self, 'feeds', []) or []):
                getter = getattr(feed, 'gate_state', None)
                if callable(getter):
                    feeds[str(getattr(feed, 'kind', '') or len(feeds))] = \
                        getter()
            report['feeds'] = feeds
        except Exception:                                        # noqa: BLE001
            report['feeds'] = {}
        try:
            from . import web as _web
            report['web'] = _web.web_gate_state()
        except Exception:                                        # noqa: BLE001
            report['web'] = {}
        report['client'] = dict(getattr(self, '_client_perf', {}) or {})
        report['ws'] = dict(getattr(self, '_ws_stats', {}) or {})
        report['boot'] = dict(getattr(self, '_boot_marks', {}) or {})
        try:
            instances = getattr(self, '_indicator_instance_registry', None)
            summary = getattr(instances, 'summary', None)
            report['indicator_instances'] = (
                dict(summary()) if callable(summary) else {})
        except Exception:                                        # noqa: BLE001
            report['indicator_instances'] = {}
        try:
            jobs = getattr(self, '_indicator_job_registry', None)
            summary = getattr(jobs, 'summary', None)
            report['indicator_jobs'] = (
                dict(summary()) if callable(summary) else {})
        except Exception:                                        # noqa: BLE001
            report['indicator_jobs'] = {}
        return report

    def handle_payload(self, payload: dict) -> Any:
        """直接分发 dict（避免内部再 encode→decode 一次 JSON ✓）"""
        if not isinstance(payload, dict) or not payload:
            return None
        cmd = str(payload.get('cmd') or '')
        bus = self.command_bus()
        handler = (bus.resolve(cmd) if bus is not None else None)
        if handler is None:
            handler = self.commands().get(cmd)
        if handler is None:
            return None
        # ★ 记下"用户刚操作过"：后台重活（合约索引）要避开这段时间 ✓
        self._last_cmd_at = time.monotonic()
        started = time.perf_counter()
        # ★ 记下「现在跑的是哪条命令」：个别重命令要据此决定「丢后台」
        #   （比如 `local_add_indicator` 的指标重算 2.3s ✓ 用户 2026-12-26）
        _prev_cmd = getattr(self, '_in_command', '')
        self._in_command = cmd
        try:
            return handler(payload.get('payload') or {})
        except _MissingPackError as error:
            # ★ 精简安装的包缺了功能包（stats / rl）→ 一句人话 + 怎么装 ✓
            self.push_log(str(error), 'warning')
            try:
                self.push(_protocol.patch_toast(
                    error.toast(), 'warning', detail=str(error)))
            except Exception:                                # noqa: BLE001
                ...
            return None
        finally:
            self._in_command = _prev_cmd
            spent = time.perf_counter() - started
            try:
                self._perf.record('command', spent)
                if spent > 0.05:
                    self._perf.record(f'command.{cmd}', spent)
            except Exception:                                    # noqa: BLE001
                ...
            # ★ 慢命令（> 0.3s）→ 主动把事件循环跑一遍：QtWebEngine 才有机会
            #   合成新帧（启动动画的省略号不会"卡住"✓ 用户 2026-12-09）
            if spent > 0.3:
                pump = getattr(self, 'pump_events', None)
                if callable(pump):
                    try:
                        pump()
                    except Exception:                        # noqa: BLE001
                        ...
            # ★ 最近慢命令（>0.3s）留个底：界面卡顿时日志里能直接看到是谁 ✓
            if spent > 0.3:
                try:
                    rows = list(getattr(self, '_slow_commands', None) or [])
                    rows.append((time.monotonic(), cmd, float(spent)))
                    self._slow_commands = rows[-12:]
                except Exception:                                # noqa: BLE001
                    ...
            if spent > 1.0 and not os.environ.get('PYTEST_CURRENT_TEST'):
                # 命令处理里做重活 = 界面卡顿；记下来（含耗时 ✓）
                # （pytest 里不写：会给"取最后一条补丁"的测试添乱，也没意义 ✓）
                self.push_log(f'[性能] 命令 {cmd} 耗时 {spent:.2f}s', 'warning')


    def api_snapshot(self) -> dict[str, Any]:
        """REST / headless 用的只读快照（不主动创建重对象）✓"""
        payload: dict[str, Any] = {
            'status': self.status(),
            'markets': self.market_map(),
            'tabs': list(self.tabs),
            'alerts': list(self.alerts),
            'suite': {},
        }
        bench = getattr(self, '_workbench', None)
        if bench is not None:
            try:
                payload['suite']['workbench'] = bench.snapshot()
            except Exception as error:                           # noqa: BLE001
                payload['suite']['workbench'] = {'error': repr(error)}
        lab = getattr(self, '_research', None)
        if lab is not None:
            try:
                payload['suite']['research'] = lab.snapshot()
            except Exception as error:                           # noqa: BLE001
                payload['suite']['research'] = {'error': repr(error)}
        hub = getattr(self, '_datahub', None)
        if hub is not None:
            try:
                payload['suite']['datahub'] = hub.snapshot()
            except Exception as error:                           # noqa: BLE001
                payload['suite']['datahub'] = {'error': repr(error)}
        ops = getattr(self, '_ops', None)
        if ops is not None:
            try:
                payload['suite']['ops'] = ops.snapshot()
            except Exception as error:                           # noqa: BLE001
                payload['suite']['ops'] = {'error': repr(error)}
        # ★ 策略实验室端点（M2）：只列清单，不跑任何计算 ✓
        try:
            payload['suite']['lab'] = {'endpoints': self.lab_endpoints()}
        except Exception as error:                               # noqa: BLE001
            payload['suite']['lab'] = {'error': repr(error)}
        return payload


    def notify_lab_done(self, lab) -> None:
        """回测 / 参数优化跑完（或被取消 / 出错）→ 按告警规则推 ✓ v1.3.7-96"""
        ops = self.ops_view()
        if ops is None:
            return
        mode = str(getattr(lab, 'mode', '') or 'backtest')
        status = str(getattr(lab, 'status', '') or '')
        name = str(getattr(lab, 'file', '') or '')
        name = name.rsplit('/', 1)[-1].rsplit(chr(92), 1)[-1] or '策略'
        if status == 'error':
            ops.notify_rule('system_error', f'回测失败：{name}',
                            str(getattr(lab, 'error', '') or '回测出错'),
                            key=name)
            return
        if status != 'ready':
            return
        rule_id = 'optimize_done' if mode == 'optimize' else 'backtest_done'
        rows = list(getattr(lab, 'optimization_rows', None) or [])
        metrics = {}
        strategies = list(getattr(lab, 'strategies', None) or [])
        if strategies:
            metrics = dict(strategies[0].get('metrics') or {})
        detail = ''
        if rule_id == 'optimize_done' and rows:
            best = rows[0] if isinstance(rows[0], dict) else {}
            detail = (f'最优 {best.get("params") or best.get("name") or ""}'
                      f' · 共 {len(rows)} 组').strip()
        if not detail:
            parts = []
            for key in ('total_return', 'annual_return', 'sharpe_ratio',
                        'max_drawdown', 'trade_count', 'win_rate'):
                if key in metrics and metrics.get(key) not in (None, ''):
                    parts.append(f'{key}={metrics.get(key)}')
            detail = ' · '.join(parts[:4]) or ('完成' if rule_id ==                     # noqa: RUF034
                                               'backtest_done' else '完成')
        ops.notify_rule(rule_id,
                        ('参数优化完成：' if rule_id == 'optimize_done'
                         else '回测完成：') + name,
                        detail, key=name)


    def _compute_worker_client(self):
        """完整指标库的常驻子进程（首次用时启动；不可用返回 None 走线程）✓"""
        with self._compute_worker_lock:
            worker = getattr(self, '_compute_worker', None)
            if worker is not None and worker.alive():
                return worker
            if worker is not None:
                try:
                    worker.close()
                except Exception:                                # noqa: BLE001
                    ...
                self._compute_worker = None
            if self._offload_disabled():
                return None
            # ★ 首拍 / 预热期：后台 warmup 正在拉起 compute worker 时
            #   主线程**不阻塞等它 import pandas**（否则首拍冷启动 ~0.9s ✗）；
            #   这一拍先用进程内内置指标，下一拍 worker 就绪后再 offload ✓
            if getattr(self, '_worker_warm_started', False):
                try:
                    from .worker import existing_shared_worker
                    worker = existing_shared_worker('compute')
                except Exception:                            # noqa: BLE001
                    worker = None
                if worker is None:
                    return None
                self._compute_worker = worker
                return worker
            try:
                from .worker import shared_worker
                worker = shared_worker('compute')
            except Exception as error:                           # noqa: BLE001
                if not os.environ.get('PYTEST_CURRENT_TEST'):
                    print('[desk] 指标 worker 不可用，退回后台线程：%r' %
                          error, flush=True)
                return None
            self._compute_worker = worker
            return worker

    def run(self, *, as_json: bool = False) -> None:
        """阻塞运行（关窗 / Ctrl+C 结束 ✓）

        Args:
            as_json: ``True`` → 启动后先打一行 ``{"ready": true, "url": …}``
                的 JSON（浏览器壳），方便 VS Code 扩展 / 脚本读就绪信息 ✓

        Jupyter：**不开 Qt**（kernal 线程里 ``application.exec()`` 会卡死），
        自动降级到浏览器壳 + iframe 内嵌（由 :func:`minibt.desk.gui.
        show_in_notebook` 处理，并且**不阻塞** kernel ✓）。
        """
        if self.offline and not self.feeds:
            self.offline = True
        if not self.browser:
            try:
                from .gui import in_notebook
                notebook = in_notebook()
            except Exception:                                    # noqa: BLE001
                notebook = False
            if notebook:
                self.browser = True
                self.open_browser = False
                from . import gui as _gui
                _gui.show_in_notebook(self)   # 起服务 + display(IFrame) ✓
                return
        self.start_market_pump()
        self.start_worker_warmup()
        if self.browser:
            from .web import serve
            # `open_browser=False`：被 VS Code 扩展 / 自己的外壳托管时别再弹浏览器 ✓
            try:
                serve(self,
                      open_browser=bool(getattr(self, 'open_browser', True)),
                      as_json=as_json)
            finally:
                self.close()          # 关 tqsdk / futu 的 api，别留 pending 任务 ✓
        else:
            if as_json:
                import json as _json
                print(_json.dumps({'ready': True, 'shell': 'qt',
                                   'title': self.title, 'theme': self.theme},
                                  ensure_ascii=False), flush=True)
            try:
                self._run_qt()
            finally:
                self.close()


    def flush_outbox(self) -> None:
        """把后台线程产生的补丁发出去（**只能在主线程调用** ✓）"""
        # ★ P0-2：先处理 WS 线程排进来的界面命令（Qt 对话框 / 剪贴板要主线程 ✓）
        try:
            self._drain_commands()
        except Exception as error:                            # noqa: BLE001
            print(f'[desk] 处理外部命令失败: {error!r}', flush=True)
        # ★ 排队的「PI 任务完成」桌面提醒（Qt 窗口只能在主线程建 ✓）
        try:
            self._drain_task_notices()
        except Exception as error:                            # noqa: BLE001
            print(f'[desk] 任务提醒失败: {error!r}')
        # 可用内存偏低 → 提醒（自己节流；闪退高发 ✓）
        try:
            self._low_memory_notice()
        except Exception:                                     # noqa: BLE001
            ...
        lock = getattr(self, '_outbox_lock', None)
        if lock is None:
            lock = self._outbox_lock = threading.RLock()
        with lock:
            if not self._outbox:
                return
            pending = self._outbox
            self._outbox = []
        # ★ 流式 token 合并：减少 QtWebEngine runJavaScript 调用次数 ✓
        pending = self._coalesce_outbox(pending)
        for patch in pending:
            try:
                self._push_now(patch)
            except KeyboardInterrupt:
                # ★ Ctrl+C：把剩下的补丁放回去再往上抛（由 run/窗口层优雅退出），
                #   这里**不**吞掉，也不打印一长串 traceback ✓
                with lock:
                    self._outbox = (list(pending[pending.index(patch):])
                                    + list(self._outbox))
                raise
            except Exception as error:                           # noqa: BLE001
                print(f'[desk] 补丁发送失败: {error!r}')


    @staticmethod
    def _stamp_page(patch: dict[str, Any]) -> dict[str, Any]:
        """**安全网**：页面级补丁没带 `page` → 自动归到规范页 ✓

        为什么放在 `push()` 这一层：同合约多页（`chart:X` / `chart:X~2`）时，
        前端对**不带 `page`** 的补丁是"按合约广播"的 —— 只要有一条漏标，
        第二页就会收到第一页的策略 / 布局 / 格数据（用户 2026-11-20 反复踩到 ✗）。
        与其逐处补，这里统一兜底：

        * `indicator` / `layout`：内容里带**本页策略**，一律归规范页；
        * 带 `cell`（≥0 的整数）的 `kline` / `position` / `orders` / `book`：
          属于"拥有这份布局的页"，同样归规范页；
        * 其它（`kline` 无 `cell` / `book` / `trading_state` …）**保持不带**
          → 前端仍按合约广播给每一页（行情本来就该共享 ✓）

        已经带 `page` 的补丁原样返回（调用方更懂该给哪一页）✓
        """
        if not isinstance(patch, dict):
            return patch
        if str(patch.get('page') or ''):
            return patch
        kind = str(patch.get('type') or '')
        symbol = str(patch.get('symbol') or '')
        if not symbol:
            return patch
        page_level = kind in ('indicator', 'layout')
        if not page_level and kind in ('position', 'orders', 'book'):
            _cell = patch.get('cell')
            page_level = isinstance(_cell, int) and not isinstance(_cell, bool)
        # ⚠ `kline` **不**自动打标：格 1 正常就是"本 tab 合约"，要广播给同合约
        #   的每一页；只有"布局把格 1 换成别的合约"时才由 `_refresh_tabs`
        #   自己打 `page`（否则第二页连自己的 K 线都收不到 ✗）
        if page_level:
            patch['page'] = f'chart:{symbol}'
        return patch

    def _apply_ui_action(self, action: str, payload: dict) -> None:
        """界面动作 → 前端补丁 / 后端命令 ✓"""
        if action == 'open_local_chart':
            name = str(payload.get('name') or '')
            # ★ name='' 也要让前端开一个**空白本地图表页**（Gui.Desk 的策略
            #   先在空白页上自动选 CSV；以前这里直接 return → 后续 K 线 /
            #   策略补丁全打在还不存在的页面上，看起来“只打开图表、没加载”✗）
            self.push({'type': 'ui_action', 'action': 'open_local_chart',
                       'name': name,
                       'cell': int(payload.get('cell') or 0)})
        elif action == 'open_strategy_lab':
            file = str(payload.get('file') or '')
            if file:
                self.push({'type': 'ui_action',
                           'action': 'open_strategy_lab', 'file': file,
                           'mode': str(payload.get('mode') or 'backtest')})
        elif action == 'open_chart':
            symbol = str(payload.get('symbol') or '')
            if symbol:
                self._on_open_chart({'symbol': symbol,
                                     'name': str(payload.get('name') or ''),
                                     'cycle': payload.get('cycle')})
        elif action == 'local_load':
            self._on_local_load(payload)
        elif action == 'add_local_indicator':
            self._on_local_add_indicator(payload)
        elif action == 'add_strategy':
            self._on_editor_add_indicator(payload)
        elif action == 'push_plot_items':
            self.push_local_plot_items(str(payload.get('name') or ''),
                                       cell=int(payload.get('cell') or 0))
        else:
            self.push_log(f'未知的界面动作：{action}', 'warning')

    def push_log(self, text: str, level: str = 'info') -> None:
        """运行日志：**终端（stdout）+ 前端**都输出 ✓

        ⚠ 界面卡住时前端日志复制不了（用户实测）→ 这里一律再 `print` 一份到
        启动 `minibt desk` 的终端（`flush=True` 立刻可见）。
        `Desk(log_to_stdout=False)` 可关掉（`--quiet` ✓）。

        Jupyter 内嵌（``gui.show_in_notebook``）时标了 ``_notebook_quiet``：
        节拍线程持续往单元格 stdout 写，会在 IPython 收尾时把 kernel 卡住 ✗
        → 日志只进 desk 的「运行日志」页，不刷单元格（``log_to_ui`` 照旧）✓
        """
        stamp = time.strftime('%H:%M:%S')
        try:
            from . import developer as _developer
            text, _redacted = _developer.redact_text(text)
        except Exception:                                    # noqa: BLE001
            text = str(text)
        if (getattr(self, 'log_to_stdout', True)
                and not getattr(self, '_notebook_quiet', False)):
            try:
                print(f'[{stamp}] {str(level).upper():7s} {text}', flush=True)
            except Exception:                                    # noqa: BLE001
                ...
        try:
            history = getattr(self, '_log_lines', None)
            if history is not None:
                history.append(f'[{stamp}] {str(level).upper():7s} {text}')
        except Exception:                                    # noqa: BLE001
            ...
        if getattr(self, 'log_to_ui', True):
            self.push({'type': 'log', 'text': str(text),
                       'level': str(level), 'ts': stamp})


    def _run_qt(self) -> None:
        # ★ 绑定由 minibt.qt 选（PyQt6 优先，闭源发行只带 PySide6 也能跑 ✓）
        from ..qt import prepare as _prepare_qt
        _prepare_qt()
        from PyQt6.QtWidgets import QApplication

        from .app_window import DeskWindow

        # ★ argv 必须非空（否则 QtWebEngine 初始化失败，窗口白屏 ✓）
        application = QApplication.instance() or QApplication(qt_argv())
        try:
            application.setApplicationName('minibt desk')
        except Exception:                                        # noqa: BLE001
            ...
        window = DeskWindow(self)
        window.resize(*self.size)
        window.show()
        self._window = window
        self.start_timer()
        try:
            application.exec()
        except KeyboardInterrupt:                                # pragma: no cover
            # ★ 终端里按 Ctrl+C：安静退出，不打一长串 traceback ✓
            #   （Qt 事件循环里信号只会在下一次进 Python 回调时抛，这里再兜一层）
            try:
                print('[desk] 收到 Ctrl+C → 已退出', flush=True)
            except Exception:                                    # noqa: BLE001
                ...
        finally:
            self.close()


    def _notify_strategy(self, kind: str, live, status=None) -> None:
        """策略实盘启停 / 异常 → 走「告警规则」推手机 ✓ v1.3.7-94"""
        ops = self.ops_view()
        if ops is None:
            return
        data = dict(status or {})
        name = str(data.get('name') or '') or str(
            getattr(live, 'file', '') or '')
        try:
            if not name:
                name = str(live.status().get('name') or '策略')
        except Exception:                                    # noqa: BLE001
            name = name or '策略'
        if kind in ('start', 'stop'):
            running = bool(data.get('running'))
            detail = str(data.get('error') or '')
            if kind == 'start' and not running:
                ops.notify_rule('strategy_error', f'策略启动失败：{name}',
                                detail or '启动失败', key=name)
                return
            if kind == 'start' and not running:
                return
            ops.notify_rule('strategy_live',
                            f'策略{"启动" if kind == "start" else "停止"}：{name}',
                            (f"账户 {data.get('account') or ''}"
                             f"{'（实盘）' if data.get('account_real') else ''}"
                             ).strip(), key=name)
        elif kind == 'error':
            ops.notify_rule('strategy_error', f'策略异常：{name}',
                            str(data.get('error') or '策略子进程异常'), key=name)

    def _resync_active_tab(self, page: str, symbol: str) -> None:
        """隐藏页重新激活：清指纹让下一拍全量推送（防 WS 过滤后前端缺 K 线）✓"""
        symbol = str(symbol or '')
        if not symbol:
            return
        targets = []
        info = getattr(self, 'tabs', {}).get(symbol)
        if isinstance(info, dict):
            targets.append(info)
        if page and page != f'chart:{symbol}':
            try:
                page_info = self._page_info(page, symbol)
            except Exception:                                # noqa: BLE001
                page_info = None
            if isinstance(page_info, dict) and all(
                    page_info is not item for item in targets):
                targets.append(page_info)
        for item in targets:
            try:
                self._reset_kline_state(item)
            except Exception:                                # noqa: BLE001
                ...
            for key in ('_ind_bar', '_ind_at', '_ind_cache',
                        '_strat_bar', '_strat_at', '_strat_idle',
                        '_cell_state', '_cell_feed_ver', '_cell_cheap_state',
                        '_cell_checked_at', '_cell_frames', '_cell_pending',
                        '_cell_ind_at', '_cell_ind_dirty',
                        '_cell_full_items', '_cell_ind_key'):
                item.pop(key, None)

    def queue_ui(self, action: str, *, delay: float = 0.0,
                 **payload) -> Desk:
        """排队一个**界面动作**（前端 `ui_action` 补丁 ✓）

        典型用法（`Gui.Desk`）::

            desk.queue_ui('open_local_chart', name='pp2609_60')
            desk.queue_ui('open_strategy_lab', file=r'C:/x/s.py', mode='backtest')
            desk.queue_ui('open_chart', symbol='SHFE.ag2612')

        排队而不是立刻 push：页面是**前端**建的（`openLocalChart` /
        `openStrategyLab`），必须等它 boot 完、而且一次只做一个，否则
        K 线 / 指标补丁会打在还不存在的页面上（静默丢失 ✗）。
        """
        action = str(action or '').strip()
        if not action:
            return self
        queue = getattr(self, '_ui_queue', None)
        if queue is None:
            queue = self._ui_queue = []
        item = {'action': action, **payload}
        if float(delay or 0.0) > 0:
            item['_at'] = time.monotonic() + float(delay)
        queue.append(item)
        self._ui_next_at = 0.0            # 下一拍就可以执行 ✓
        return self


    def _patch_unchanged(self, patch: dict[str, Any]) -> bool:
        """高频补丁内容未变 → True（盘口 / 持仓 / 挂单每拍去重）✓"""
        try:
            if patch.get('force'):
                return False
            key = (
                str(patch.get('type') or ''),
                str(patch.get('page') or ''),
                str(patch.get('symbol') or ''),
                str(patch.get('cell') if patch.get('cell') is not None else ''),
                str(patch.get('account') or ''),
            )
            text = _protocol._dumps(patch)
            fingerprint = (len(text), hash(text))
            cache = getattr(self, '_patch_dedupe_cache', None)
            if cache is None:
                cache = self._patch_dedupe_cache = {}
            if cache.get(key) == fingerprint:
                return True
            cache[key] = fingerprint
            if len(cache) > 512:
                for stale in list(cache)[:-384]:
                    cache.pop(stale, None)
            return False
        except Exception:                                        # noqa: BLE001
            return False

    def push(self, patch: dict[str, Any]) -> None:
        """下发一个补丁（**线程安全** ✓）

        如果当前不在创建 desk 的那个线程（＝后台指标线程 / 索引线程），
        先用 ``dispatcher`` 切回主线程再真正发送 —— Qt WebEngine 的
        ``runJavaScript`` 只能在 GUI 线程调用，跨线程调用会**直接崩进程**
        且不打印任何 traceback（用户实测：点指标就闪退 ✗）
        """
        if isinstance(patch, dict):
            patch = self._stamp_page(patch)
        # ★ v1.3.8-8：PI 的流式事件（thinking / delta / tool …）顺手记进**环形缓冲**，
        #   让 VS Code 的「@minibt」对话页能像 desk 一样边跑边显示（它没有 SSE，
        #   走本机桥 `desk_pi{action:"events"}` 拉增量 ✓）
        try:
            if isinstance(patch, dict) and patch.get('type') == 'pi_event':
                self._record_pi_event(patch)
        except Exception:                                     # noqa: BLE001
            ...
        if threading.current_thread() is not self._main_thread:
            # 后台线程：放进发件箱，主线程下一拍统一发（线程安全 ✓）
            lock = getattr(self, '_outbox_lock', None)
            if lock is None:
                lock = self._outbox_lock = threading.RLock()
            with lock:
                self._outbox.append(patch)
            return
        self._push_now(patch)


    def _worker_frame_call(self, client, op: str, frame, base_args: dict,
                           *, frame_key: str, timeout: float = 180.0):
        """带帧增量缓存的只读 worker 调用；cache_miss 自动整帧重试一次 ✓"""
        key = str(frame_key or op)
        lock = self._frame_send_key_lock(key)
        with lock:
            args, new_state = self._build_frame_request(
                key, frame, base_args, force_full=False)
            try:
                result = client.call_readonly(op, args, timeout=timeout)
            except Exception:
                self._invalidate_frame_state(key)
                raise
            if isinstance(result, dict) and result.get('cache_miss'):
                args, new_state = self._build_frame_request(
                    key, frame, base_args, force_full=True)
                try:
                    result = client.call_readonly(op, args, timeout=timeout)
                except Exception:
                    self._invalidate_frame_state(key)
                    raise
                if isinstance(result, dict) and result.get('cache_miss'):
                    self._invalidate_frame_state(key)
                    raise RuntimeError(f'worker 帧缓存失效：{op}')
            if new_state is not None:
                self._frame_send_state[key] = new_state
            return result


    def _start_bridge(self) -> None:
        """起 127.0.0.1 的桥（`设置 → PI 操控 desk` 可以关 ✓）

        外部程序（MCP 客户端 / 脚本）通过 `~/.minibt/ai/bridge.json`
        里的端口 + token 调 `desk_*` 工具 → **动的是你眼前这个 desk** ✓
        """
        # 测试 / CI 里不要真的占端口、不要写 ~/.minibt/ai/bridge.json ✓
        if os.environ.get('MINIBT_DESK_NO_BRIDGE') or os.environ.get('PYTEST_CURRENT_TEST'):
            return
        try:
            from . import user_prefs as _prefs
            if _prefs.settings().get('ai_mcp_bridge') is False:
                return
            from . import bridge as _bridge
            self._bridge = _bridge.start(self)
            if self._bridge:
                self.push_log(
                    f"本机桥已启动：127.0.0.1:{self._bridge.get('port')}"
                    f"（外部程序 / MCP 可操控 desk ✓）", 'info')
        except Exception as error:                            # noqa: BLE001
            self._bridge = {}
            try:
                self.push_log(f'本机桥启动失败：{error!r}', 'warning')
            except Exception:                                  # noqa: BLE001
                ...

    def _refresh_docks(self) -> None:
        """有看盘 tab 才推账户面板（每 1 秒一次，别把 tqsdk 拉爆 ✓）"""
        if not self.tabs:
            return
        now = time.monotonic()
        if now - self._dock_at < 1.0:
            return
        self._dock_at = now
        state = getattr(self, 'ui_state', None) or {}
        active_page = str(state.get('page') or '')
        active_symbol = str(state.get('symbol') or '')
        if not active_page and active_symbol:
            active_page = f'chart:{active_symbol}'
        page_at = getattr(self, '_dock_page_at', None)
        if not isinstance(page_at, dict):
            page_at = self._dock_page_at = {}
        # ★ 每个页签按**自己的**账户 key 推（标题 / 数值都各归各 ✓）
        #   同合约多页（`chart:X~2`）也要逐页推，不能只推规范页 ✗
        #   非当前页最多 2.5 秒一轮、每拍最多补 3 页（避免 6 tab × 3 页
        #   每秒全量查账户表把 api 锁占满）✓
        budget = 3
        for symbol in list(self.tabs)[:6]:
            pages = [f'chart:{symbol}']
            try:
                pages += [str(item) for item in (self._pages_of(symbol) or [])
                          if str(item) != f'chart:{symbol}']
            except Exception:                                    # noqa: BLE001
                ...
            first_tab = symbol == next(iter(self.tabs), '')
            for page in pages[:3]:
                is_active = bool(
                    page == active_page
                    or (not active_page and first_tab
                        and page == f'chart:{symbol}'))
                last = float(page_at.get(page) or 0.0)
                if not is_active:
                    if now - last < 2.5:
                        continue
                    if budget <= 0:
                        continue
                    budget -= 1
                page_at[page] = now
                try:
                    payload = self._account_patch(
                        symbol, page, tables_ttl=3.0)
                except TypeError:
                    payload = self._account_patch(symbol, page)
                self.push(payload)
        # ★ 挂单线：当前页每秒；其余 tab 每 3 秒轮转（减少 api 锁占用 ✓）
        order_at = getattr(self, '_dock_order_at', None)
        if not isinstance(order_at, dict):
            order_at = self._dock_order_at = {}
        for symbol in list(self.tabs)[:6]:
            if symbol in self.replay_symbols:
                continue
            is_active = bool(active_symbol and symbol == active_symbol)
            last = float(order_at.get(symbol) or 0.0)
            if not is_active and now - last < 3.0:
                continue
            order_at[symbol] = now
            self._push_orders(symbol)


    def _run_ui_queue(self) -> None:
        """每拍执行**一条**排队的界面动作（前端 boot 完才开始 ✓）"""
        queue = getattr(self, '_ui_queue', None)
        if not queue or not getattr(self, '_booted', False):
            return
        now = time.monotonic()
        if now < float(getattr(self, '_ui_next_at', 0.0) or 0.0):
            return
        # 队首是延迟动作 → 等到时间；后面的动作也一起等，保证“先开完全部
        # 图表，再挂策略”的顺序 ✓
        head_at = float(queue[0].get('_at') or 0.0)
        if head_at and now < head_at:
            self._ui_next_at = head_at
            return
        item = dict(queue.pop(0))
        item.pop('_at', None)
        action = str(item.pop('action', ''))
        # 动作之间留一点时间给前端建页面 / 后端回填数据 ✓
        self._ui_next_at = time.monotonic() + 0.6
        try:
            self._apply_ui_action(action, item)
        except Exception as error:                               # noqa: BLE001
            self.push_log(f'界面动作 {action} 失败：{error!r}', 'warning')


    def _drain_task_notices(self) -> None:
        """把排队的「任务完成」提醒显示出来（**只能在主线程调用** ✓）"""
        queue = getattr(self, '_task_notices', None)
        if not queue:
            return
        pending, self._task_notices = list(queue), []
        try:
            from . import notify as _notify
        except Exception:                                     # noqa: BLE001
            return
        for payload in pending:
            try:
                result = _notify.notify_task_done(self, payload)
            except Exception as error:                        # noqa: BLE001
                print(f'[desk] 桌面提醒失败: {error!r}')
                continue
            try:
                if str(result.get('surface') or '') == 'desktop':
                    self.push_log(
                        f"[PI] 任务完成提醒（桌面）：{payload.get('title')}",
                        'info')
            except Exception:                                 # noqa: BLE001
                ...

    def _push_now(self, patch: dict[str, Any]) -> None:
        """真正发送（只允许在主线程 / HTTP 线程外被 dispatcher 调用 ✓）"""
        if isinstance(patch, dict):
            patch = self._stamp_page(patch)      # 安全网（见 `_stamp_page` ✓）
            if (self._booted
                    and not getattr(self, '_hub_dedupes_patches', False)
                    and str(patch.get('type') or '') in self._DEDUPE_PATCH_TYPES
                    and self._patch_unchanged(patch)):
                return
        if not self._booted:
            # ★ P0-2：WS 模式攒 patch（保留结构 → 可二进制）；旧模式仍攒脚本
            if self.patch_sender is not None and isinstance(patch, dict):
                self._pending.append(patch)
            else:
                self._pending.append(_protocol.encode_patch(patch))
            return
        if self.patch_sender is not None:
            self.patch_sender(patch)
            return
        script = _protocol.encode_patch(patch)
        if self.sender is not None:
            self.sender(script)


    def _session_step(self) -> None:
        """每 3 秒最多落盘一次（tab 变化时才写 ✓）"""
        now = time.monotonic()
        if now - float(getattr(self, '_session_at', 0.0)) < 3.0:
            return
        self._session_at = now
        record = self._session_record()
        fingerprint = tuple(
            (item['symbol'], item['cycle'], tuple(item['layout']))
            for item in record['tabs'])
        if fingerprint == getattr(self, '_session_fp', None):
            return
        self._session_fp = fingerprint
        from . import user_prefs as _prefs
        if not record['tabs']:
            if getattr(self, '_session_had_tabs', False):
                _prefs.clear_session()
                self._session_had_tabs = False
            return
        self._session_had_tabs = True
        _prefs.save_session(record)


    def pump(self, timeout: float = None) -> None:
        """驱动行情源内部 loop（**行情实时更新的前提** ✓）

        生产环境由后台 `desk-market-pump` 线程持续驱动（P0-4）；GUI 主线程
        的 `tick()` 调到这里只做一次非阻塞 kick。测试 / 没有后台泵时仍
        同步执行（旧行为兼容 ✓）。

        ⚠ ``deadline`` 是 **unix 时间戳**（``time.time()``），不是“等多少秒”！
        所以这里传 ``time.time() + PUMP_DEADLINE``（默认 50ms），
        给 socket 留一点收包窗口；不阻塞 UI，等价 miniqt 的 ``TqApiQTimer`` ✓
        """
        thread = getattr(self, '_market_pump_thread', None)
        if (thread is not None and thread.is_alive()
                and threading.current_thread() is not thread):
            wake = getattr(self, '_market_pump_wake', None)
            if wake is not None:
                wake.set()
            return
        span = self.PUMP_DEADLINE if timeout is None else float(timeout)
        self._pump_feeds(span)

    def _session_record(self) -> dict:
        """当前打开的图表 tab（只存实时图表；最多 12 个 ✓）"""
        tabs = []
        for key, info in list(getattr(self, 'tabs', {}).items())[:12]:
            info = info or {}
            symbol = str(info.get('symbol') or key or '')
            if not symbol or '.' not in symbol:
                continue
            layout = dict(info.get('layout') or {})
            tabs.append({
                'symbol': symbol,
                'name': self._name_of(symbol)
                        or str(info.get('name') or ''),
                'cycle': int(info.get('cycle') or 60),
                'layout': [str(item) for item
                           in (layout.get('symbols') or [])][:9],
            })
        return {'tabs': tabs,
                'at': time.strftime('%Y-%m-%d %H:%M:%S')}


    def _drain_commands(self) -> None:
        """主线程：处理 `submit_command` 排进来的命令 ✓"""
        with self._incoming_commands_lock:
            if not self._incoming_commands:
                return
            pending, self._incoming_commands = self._incoming_commands, []
        for message in pending:
            try:
                from .app import Desk
                # 兼容测试 / 子类 monkeypatch `desk.handle`；正常走直通 dict 路径 ✓
                if 'handle' in self.__dict__ or type(self).handle is not \
                        Desk.handle:
                    self.handle(_protocol.encode_command(message))
                else:
                    self.handle_payload(message)
            except Exception as error:                        # noqa: BLE001
                print(f'[desk] 命令 {message.get("cmd")} 失败: {error!r}',
                      flush=True)

    def code_info(self) -> str:
        """当前**实际运行**的代码路径 + 构建标记（排查「改了没生效」✓）"""
        try:
            import minibt as _minibt
            version = getattr(_minibt, '__version__', '?')
            root = getattr(_minibt, '__file__', '?')
        except Exception:                                        # noqa: BLE001
            version, root = '?', '?'
        try:
            build = os.path.abspath(__file__)
        except Exception:                                        # noqa: BLE001
            build = '?'
        return chr(10).join([
            f'minibt {version} · {root}',
            f'desk   {build}',
        ])


    def status(self) -> dict[str, Any]:
        """连接状态快照（`/healthz` 与 `--json` 共用 ✓）"""
        try:
            futures = bool(self.futures and self.futures.available())
        except Exception:                                        # noqa: BLE001
            futures = bool(self.futures)
        try:
            stocks = bool(self.stocks and self.stocks.available())
        except Exception:                                        # noqa: BLE001
            stocks = bool(self.stocks)
        return {'ready': True, 'title': self.title, 'theme': self.theme,
                'offline': bool(self.offline or self.no_service),
                'no_service': bool(self.no_service),
                'futures': futures, 'stocks': stocks,
                'tabs': list(self.tabs), 'python': sys.version.split()[0]}


    def worker_pool_view(self) -> dict[str, Any]:
        """A6：指标进程池健康状态（设置页 / 命令面板 / 诊断用 ✓）"""
        try:
            from .worker import worker_pool_status
            status = worker_pool_status(
                warm_started=bool(getattr(self, '_worker_warm_started', False)))
        except Exception as error:                               # noqa: BLE001
            status = {'overall': 'down', 'workers': {
                'compute': {'name': 'compute', 'status': 'down',
                            'reason': repr(error), 'alive': False,
                            'restarts': 0, 'pending': 0}},
                'patrol': {}}
        status['mode'] = ('thread' if self._offload_disabled()
                          else 'process')
        return status


    def push_log_once(self, key: str, text: str,
                      level: str = 'info') -> bool:
        """同一 key 只记一次（避免每拍刷屏 ✓）

        返回：这次真的记了吗（调用方据此决定要不要**同时弹窗** ✓）
        """
        seen = getattr(self, '_once_logs', None)
        if seen is None:
            seen = self._once_logs = set()
        if key in seen:
            return False
        seen.add(key)
        self.push_log(text, level)
        return True


    def _unique_page_tag(self, symbol: str) -> str:
        """算一个**空闲**的页签 id（同合约多开时用 ✓）

        `chart:X` 已存在 → `chart:X~2` → `~3` …（和前端 `_uniqueChartId` 同规则）
        """
        symbol = str(symbol or '')
        base = f'chart:{symbol}'
        if not self._page_exists(base, symbol):
            return base
        for seq in range(2, 100):
            page = f'{base}~{seq}'
            if not self._page_exists(page, symbol):
                return page
        return f'{base}~{int(time.time())}'


    @staticmethod
    def _frame_cache_sig(frame):
        if frame is None or len(frame) == 0:
            return None
        try:
            stamps = frame['datetime']
            first = stamps.iloc[0]
            last = stamps.iloc[-1]
            first_v = int(getattr(first, 'value', first))
            last_v = int(getattr(last, 'value', last))
            close = round(float(frame['close'].iloc[-1]), 6)
            return (len(frame), first_v, last_v, close)
        except Exception:                                    # noqa: BLE001
            try:
                return (len(frame),)
            except Exception:                                # noqa: BLE001
                return None


    def _encoded_frame(self, key: str, frame, sig: str):
        """整帧编码缓存：同一 frame_key + 签名不重复 encode_frame（主线程）✓"""
        from .worker import encode_frame
        cache = getattr(self, '_frame_encode_cache', None)
        if cache is None:
            cache = self._frame_encode_cache = {}
        entry = cache.get(str(key or ''))
        if entry is not None and entry[0] == sig:
            return entry[1]
        encoded = encode_frame(frame)
        cache[str(key or '')] = (sig, encoded)
        # ★ 整帧编码缓存只为 worker 增量传输服务，每帧可能数百 KB～几 MB；
        #   从 64 份收紧到 12 份（保留最近 8 份），不影响计算结果 ✓
        if len(cache) > 12:
            for stale in list(cache)[:-8]:
                cache.pop(stale, None)
        return encoded


    @staticmethod
    def _can_offload(module_name: str, func_name: str = 'compute') -> bool:
        """这个函数还是原版吗？（被测试 monkeypatch / 替换时走进程内 ✓）

        为什么要判：单测会把 ``catalog.compute`` 换成假实现 / 慢实现；
        子进程拿不到 monkeypatch，只能走原来的线程路径。
        """
        from .app import Desk as _Desk
        if _Desk._offload_disabled():
            return False
        try:
            module = __import__(module_name, fromlist=['_'])
            func = getattr(module, func_name)
        except Exception:                                        # noqa: BLE001
            return False
        return (getattr(func, '__module__', '') == module_name
                and getattr(func, '__name__', '') == func_name)


    def _shot_done(self, path: str) -> None:
        """截图回执：`desk_screenshot` 工具在等这个结果 ✓"""
        pending = getattr(self, '_shot_pending', None)
        if not pending:
            return
        pending['path'] = str(path or '')
        event = pending.get('event')
        if event is not None:
            try:
                event.set()
            except Exception:                                # noqa: BLE001
                ...

    def _warm_web_cache(self) -> None:
        """启动时在后台把**官网首页**抓进缓存（第一次点也秒开 ✓）"""
        import threading as _threading

        from . import web as _web

        def run() -> None:
            try:
                _web.page_html('https://www.minibt.cn')
            except Exception:                                # noqa: BLE001
                ...

        _threading.Thread(target=run, name='desk-web-warm',
                          daemon=True).start()


    def _push_terminal_mode(self, shell: str = '') -> None:
        """告诉前端：真终端 or 兼容模式（xterm / 老 UI ✓）"""
        session = getattr(self, '_terminal_session', None)
        exe = ''
        try:
            argv = getattr(session, 'argv', None) or []
            exe = str(argv[0] if argv else '')
        except Exception:                                        # noqa: BLE001
            exe = ''
        self.push({'type': 'terminal_mode', 'pty': self._terminal_is_pty(),
                   'shell': exe or str(shell or ''),
                   'cwd': str(getattr(session, 'cwd', '') or '')})


    def _frame_send_key_lock(self, key: str) -> threading.Lock:
        """同一个 frame_key 串行发送，避免增量基线互相踩 ✓"""
        with self._frame_send_guard:
            lock = self._frame_send_locks.get(key)
            if lock is None:
                lock = self._frame_send_locks[key] = threading.Lock()
                while len(self._frame_send_locks) > 256:
                    stale = next(iter(self._frame_send_locks))
                    if stale == key:
                        break
                    self._frame_send_locks.pop(stale, None)
            return lock


    def submit_command(self, message: dict) -> Any:
        """WS / 外部通道收到命令：**切回主线程**执行（Qt 对话框安全 ✓）"""
        if not isinstance(message, dict):
            return None
        if threading.current_thread() is self._main_thread:
            return self.handle(_protocol.encode_command(message))
        with self._incoming_commands_lock:
            if len(self._incoming_commands) >= 500:
                del self._incoming_commands[:100]
            self._incoming_commands.append(dict(message))
        return None


    def mark_boot(self, name: str, since: float | None = None) -> None:
        """记录启动阶段耗时（毫秒，相对于 app 导入或自定义 since）✓"""
        try:
            marks = getattr(self, '_boot_marks', None)
            if not isinstance(marks, dict):
                marks = self._boot_marks = {}
            base = _PROCESS_START if since is None else float(since)
            marks[str(name)] = round(
                (time.perf_counter() - base) * 1000.0, 2)
        except Exception:                                        # noqa: BLE001
            ...


    def _flush_pending_patches(self) -> None:
        """把 boot 之前攒下的补丁发出（scripts 兼容 / WS 走 patch_sender ✓）"""
        pending, self._pending = self._pending, []
        for item in pending:
            if isinstance(item, dict):
                if self.patch_sender is not None:
                    self.patch_sender(item)
                elif self.sender is not None:
                    self.sender(_protocol.encode_patch(item))
            elif self.sender is not None:
                self.sender(item)


    @staticmethod
    def _cell_layout_sig(info: dict) -> str:
        """多格布局的指纹（判断 bars → indicators 之间布局是否变过）✓"""
        layout = info.get('layout') or {}
        try:
            return json.dumps([
                [str(item or '') for item in (layout.get('symbols') or [])],
                [int(item or 0) for item in (layout.get('cycles') or [])],
                layout.get('cells') or [],
            ], sort_keys=True, ensure_ascii=False, default=str)
        except Exception:                                        # noqa: BLE001
            return ''

    def _terminal_is_pty(self) -> bool:
        session = getattr(self, '_terminal_session', None)
        if session is None:
            return False
        try:
            from .terminal import PtyTerminalSession
            return isinstance(session, PtyTerminalSession)
        except Exception:                                        # noqa: BLE001
            return False


    def _session_enabled(self) -> bool:
        try:
            from . import user_prefs as _prefs
            value = _prefs.settings().get('restore_session', True)
        except Exception:                                        # noqa: BLE001
            return True
        if isinstance(value, str):
            return value.strip().lower() not in ('0', 'off', 'false', 'no')
        return bool(value)


    def command_bus(self):
        """P2-2 命令总线（懒创建并缓存绑定结果）✓"""
        bus = getattr(self, '_command_bus', None)
        if bus is None:
            from .command_bus import CommandBus
            bus = CommandBus(self)
            self._command_bus = bus
        return bus


    def set_local_plot_items(self, name: str, items, cell: int = 0) -> None:
        """直接塞**算好的**指标线（`btplot(gui='Gui.Desk')` 用 ✓）

        desk 的本地图表平时按目录 key 重算指标；但 btplot / BtIndicator
        的线是**已经算好**的（还带 PlotInfo 的颜色 / 虚线 / 信号），
        所以这里按 (CSV, 格) 存一份，`_local_indicator_payload()` 会把它
        们一起推给前端 ✓
        """
        name = str(name or '')
        if not name:
            return
        store = getattr(self, '_local_plot_items', None)
        if store is None:
            store = self._local_plot_items = {}
        store[(name, max(0, int(cell or 0)))] = [
            dict(item) for item in (items or []) if isinstance(item, dict)]

    def handle(self, message: str) -> Any:
        """``desk_~_{…}`` → 分发（Qt 回调 / HTTP POST 都走这里 ✓）"""
        payload = _protocol.decode_command(message)
        if not payload:
            # ★ 命令解码失败（截断 / 超大 / 桥接丢包）以前**静默扔掉** →
            #   用户只看到「发了没反应」（2026-12-19：文字+图片卡在停止按钮 ✗）
            text = str(message or '')
            if text.startswith(_protocol.CALLBACK + '_~_'):
                try:
                    self.push_log(
                        f'命令解析失败（{len(text):,} 字符，可能被截断 / '
                        '数据过大）', 'warning')
                except Exception:                            # noqa: BLE001
                    ...
            return None
        return self.handle_payload(payload)

