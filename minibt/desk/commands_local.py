# -*- coding: utf-8 -*-
"""本地数据目录 / TDX 根目录命令（P2-2 从 app.py 拆出的域 mixin）。"""
from __future__ import annotations

import glob
import json
import os
import threading
import time
from collections.abc import Mapping
from typing import Any

from . import protocol as _protocol
from .commands_indicator import IndicatorCommands as _IndicatorCommands
from . import data_quality as _data_quality
from .app_helpers import (
    _as_params, _indicator_split, _safe_filename, _decimals_from_tick,
    _same_indicator_key, _merge_indicator_entry, _update_indicator_entry,
    _apply_indicator_styles, _apply_overlay_override, _attach_indicator_errors,
    _pick_strategy_class)
from .feeds import pick_feed
from .values import _field_local, _num_local
from .kline_utils import (
    frame_looks_incomplete as _frame_looks_incomplete,
    kline_signature as _kline_signature)

__all__ = ['LocalDataCommands']


#: 在线静态取数：等天勤序列把占位表填好的最长时间（秒）
def _own_frame(frame, feed=None):
    """把行情源给的 frame 变成**我们自己的**一份（并且转换期间不和行情泵抢）✓

    见 `_on_local_load_symbol` 的说明：tqsdk 的 serial 是后台线程原地改写的，
    浅拷贝共享 numpy 数组 → 并发读会访问冲突（闪退）。

    ★ 用项目规定的 `api_locked()`（主线程 non-blocking guard）——
      `tests/test_minibt_desk_main_thread_guard.py` 明确禁止 feeds 之外出现裸
      `api_lock(...)`；抢不到锁（行情节拍正忙）就退化成不加锁直接拷贝 ✓
    """
    if frame is None:
        return None
    api = getattr(feed, 'api', None)
    guard = None
    if api is not None:
        try:
            from .feeds import api_locked
            guard = api_locked(api, timeout=0.8)
            guard.__enter__()
        except Exception:                                        # noqa: BLE001
            guard = None                 # 忙 / 没有 api → 直接拷贝（不卡主线程）
    try:
        try:
            return frame.copy(deep=True)
        except Exception:                                        # noqa: BLE001
            return frame
    finally:
        if guard is not None:
            try:
                guard.__exit__(None, None, None)
            except Exception:                                    # noqa: BLE001
                ...


ONLINE_READY_SECONDS = 3.0


class LocalDataCommands:
    COMMANDS = {
        'local_order': '_on_local_order',
        'local_add_indicator': '_on_local_add_indicator',
        'local_load_symbol': '_on_local_load_symbol',
        'local_load': '_on_local_load',
        'local_remove_indicator': '_on_local_remove_indicator',
        'local_active': '_on_local_active',
        'local_layout': '_on_local_layout',
        'local_switch': '_on_local_switch',
        'local_cells': '_on_local_cells',
        'local_list': '_on_local_list',
        'local_tdx_list': '_on_local_tdx_list',
        'local_tdx_root': '_on_local_tdx_root',
        'local_add_folder': '_on_local_add_folder',
        'local_remove_folder': '_on_local_remove_folder',
        'local_account': '_on_local_account',
        'local_reset': '_on_local_reset',
    }

    def _on_local_list(self, payload=None) -> None:
        self.push(self._local_list_payload())


    def _on_local_tdx_list(self, payload) -> None:
        """**分页**查通达信代码（`offset/limit`，选中才读文件 ✓）"""
        data = payload or {}
        try:
            result = self.local_store().tdx_list(
                str(data.get('text') or ''), str(data.get('period') or 'day'),
                int(data.get('offset') or 0), int(data.get('limit') or 50))
        except Exception as error:                               # noqa: BLE001
            self.push_log(f'通达信查询失败：{error!r}', 'error')
            self.push(_protocol.patch_toast(f'通达信查询失败：{error}', 'error'))
            return
        self.push(result)


    def _on_local_tdx_root(self, payload) -> None:
        """设置 / 清除**通达信数据根目录**（本地图表搜索自动读 ✓）"""
        from . import user_prefs as _prefs

        data = payload or {}
        path = str(data.get('path') or '').strip()
        if not path and not data.get('clear'):
            path = self.choose_directory('选择通达信安装目录（含 vipdoc）',
                                         str((_prefs.settings() or {})
                                             .get('tdx_root') or ''))
        if data.get('clear'):
            _prefs.set_setting('tdx_root', '')
            self.push_log('已清除通达信数据目录', 'info')
        elif not path:
            self.push_log('未选择通达信目录（没有系统对话框时可手动填路径）',
                          'info')
            return
        else:
            from ..data import tdx as _tdx
            roots = _tdx.roots_from([path])
            if not roots:
                self.push_log(f'不是通达信目录（找不到 vipdoc/ 或 .day 文件）：'
                              f'{path}', 'warning')
                self.push(_protocol.patch_toast('目录不合法：找不到通达信数据',
                                                'warning'))
                return
            _prefs.set_setting('tdx_root', roots[0])
            self.push_log(f'通达信数据目录：{roots[0]}', 'info')
        self.push(_prefs.set_setting('tdx_root',
                                     str((_prefs.settings() or {})
                                         .get('tdx_root') or '')))
        self.push(self._local_list_payload())


    def _on_local_add_folder(self, payload) -> None:
        path = str((payload or {}).get('path') or '').strip()
        if not path:
            path = self.choose_directory('选择 K 线 CSV 文件夹')
        if not path:
            self.push_log('未选择数据文件夹（没有系统对话框时可改用桌面版）',
                          'info')
            return
        try:
            self.local_store().add_folder(path)
        except Exception as error:                               # noqa: BLE001
            self.push(_protocol.patch_toast(f'添加文件夹失败：{error}', 'error'))
            return
        self.push(self._local_list_payload())
        self.push(_protocol.patch_toast(f'已添加数据文件夹：{path}', 'success'))
        self.push_log(f'本地图表：添加数据文件夹 {path}', 'info')


    def _on_local_remove_folder(self, payload) -> None:
        path = str((payload or {}).get('path') or '')
        self.local_store().remove_folder(path)
        self.push(self._local_list_payload())


    def _on_local_account(self, payload=None) -> None:
        symbol = str((payload or {}).get('symbol') or '')
        self.push(self.local_account_payload(symbol))


    def _on_local_reset(self, payload=None) -> None:
        self.local_sim().reset()
        self.push(self.local_sim().payload(''))
        name = str((payload or {}).get('symbol') or '')
        if name:
            self._push_orders(name, local=True)
        self.push_log('本地模拟账户已重置', 'info')

    def _compute_custom(self, symbol: str, info: dict, frame, custom: list,
                        payload: dict[str, Any], errors=None,
                        frame_key: str = '', owner: str = '') -> None:
        """完整指标库：后台线程算，算完再推一次（带 generation 防过期 ✓）

        算失败（如 TradingView 指标需要 KLine / 参数非法）→ 把该指标从
        图表上撤掉 + 弹窗提醒（用户要求：**指标不留在图上** ✓）
        """
        from . import indicator_catalog as _cat
        from .app import _attach_indicator_params, _CacheHit
        from .feeds import desk_print

        keys = [str(item.get('key')) for item in custom]
        params = {str(item.get('key')): (item.get('params') or {})
                  for item in custom}
        if frame is None or len(frame) == 0:
            return
        # 过期判断用**签名**（选了哪些指标 / 参数），不用自增代数 ——
        # 否则「同一根 K 线每秒重算」会把还在算的结果全丢掉
        try:
            from . import feeds as _feeds
            transform = 'log' if _feeds.price_transform_enabled() else 'raw'
        except Exception:                                        # noqa: BLE001
            transform = ''
        signature = json.dumps([keys, params, transform], sort_keys=True,
                               ensure_ascii=False, default=str)
        # ★ 同一格同一批指标已经在算 → 不再起第二个线程 / 第二个任务
        #   （用户 2026-12-28：实时图表通过键盘精灵加载 pta_ha 时右下角
        #   出现 2 个「完整指标库 · 0/1 · 开始计算」，两个都在重复等）
        busy = info.get('_custom_busy')
        if not isinstance(busy, dict):
            busy = info['_custom_busy'] = {}
        busy_key = 'cell0'
        if busy.get(busy_key) == signature:
            return
        generation = int(info.get('_ind_gen') or 0) + 1
        info['_ind_gen'] = generation
        info['_ind_sig'] = signature
        snapshot = frame.copy()
        compute_limit = max(600, len(snapshot))
        states, missing_states, inst_registry, inst_owner = \
            self._prepare_indicator_instances(
                'catalog', symbol, int(info.get('cycle') or 0), custom,
                str(owner or f'chart:{symbol}'), snapshot,
                extra_digest=f'limit={int(compute_limit)}')
        entry_pairs = [
            (str(state.get('base') or ''), str(state.get('uid') or ''),
             state.get('params') or {})
            for state in missing_states
        ]
        busy[busy_key] = signature

        failed: dict[str, str] = {}
        # ★ P0-1：重计算放子进程（不抢 GUI 的 GIL）；被 monkeypatch 时走线程
        offload = self._can_offload('minibt.desk.indicator_catalog')
        cache_key = (self._ind_result_key(
            'catalog', snapshot, [symbol, keys, params, transform])
            if offload else '')
        job_registry = None
        job_id = ''
        try:
            job_registry = self.indicator_jobs()
            job_id = job_registry.begin(
                'catalog', owner=str(owner or f'chart:{symbol}'),
                symbol=str(symbol or ''), cycle=int(info.get('cycle') or 0),
                cell=0, label='完整指标库', keys=keys, total=len(keys))
            self._push_indicator_jobs()
        except Exception:                                        # noqa: BLE001
            job_registry = None

        def work():
            cancelled = False
            error_text = ''
            items: list = []
            job_finished = False
            try:
                total_missing = len(entry_pairs)
                if job_registry is not None:
                    job_registry.start(job_id)
                    job_registry.progress(
                        job_id, 0, max(1, total_missing),
                        '缓存命中' if not total_missing else '开始计算')
                    self._push_indicator_jobs()
                try:
                    if not total_missing:
                        raise _CacheHit([])
                    cached = (self._ind_cache_lookup(cache_key)
                              if cache_key else None)
                    if cached is not None:
                        raw_cached = list(cached.get('items') or [])
                        failed.update(cached.get('errors') or {})
                        items = [item for item in raw_cached if any(
                            self._indicator_item_matches(
                                item, st.get('base') or '',
                                st.get('uid') or '')
                            for st in missing_states)]
                        worker = None
                        raise _CacheHit(items)
                    items = []
                    worker = (self._compute_worker_client()
                              if offload else None)
                    if worker is not None:
                        entries = [
                            {'key': base, 'uid': uid, 'params': entry_params}
                            for base, uid, entry_params in entry_pairs]
                        try:
                            result = self._worker_frame_call(
                                worker, 'catalog_compute', snapshot,
                                {'entries': entries,
                                 'limit': max(600, len(snapshot)),
                                 'cache_file': str(
                                     getattr(_cat, 'CACHE_FILE', '') or '')},
                                frame_key=str(frame_key
                                              or f'catalog:{symbol}'),
                                timeout=180.0)
                            items = list((result or {}).get('items') or [])
                            failed.update((result or {}).get('errors') or {})
                            if job_registry is not None:
                                job_registry.progress(
                                    job_id, total_missing,
                                    max(1, total_missing), 'worker 完成')
                        except Exception as worker_error:        # noqa: BLE001
                            desk_print('[desk] 完整指标 worker 失败，'
                                       f'降级进程内：{worker_error!r}')
                            worker = None
                    if worker is None:
                        for index, (base, uid, entry_params) in enumerate(
                                entry_pairs):
                            if job_registry is not None and \
                                    job_registry.is_cancelled(job_id):
                                cancelled = True
                                break
                            try:
                                part = _cat.compute(
                                    snapshot, [base], {base: entry_params},
                                    limit=max(600, len(snapshot)),
                                    errors=failed)
                            except Exception as error:           # noqa: BLE001
                                failed.setdefault(
                                    str(base),
                                    f'{type(error).__name__}: {error}')
                                continue
                            finally:
                                if job_registry is not None:
                                    job_registry.progress(
                                        job_id, index + 1,
                                        max(1, total_missing),
                                        str(base or ''))
                                    self._push_indicator_jobs(force=False)
                            for item in part or []:
                                if uid:
                                    item = dict(item)
                                    item['key'] = (
                                        f"{item.get('key')}#{uid}")
                                    item['uid'] = uid
                                items.append(item)
                except _CacheHit as hit:
                    items = hit.items
                except Exception as error:                       # noqa: BLE001
                    desk_print(f'[desk] 完整指标计算失败：{error!r}')
                    error_text = f'{type(error).__name__}: {error}'
                    items = []
                if not cancelled:
                    items = self._finish_indicator_instances(
                        states, items, inst_registry, inst_owner)
                if job_registry is not None:
                    if cancelled or job_registry.is_cancelled(job_id):
                        job_registry.finish(job_id, 'cancelled')
                    else:
                        job_registry.finish(
                            job_id, 'error' if error_text else 'done',
                            error_text)
                    job_finished = True
                    self._push_indicator_jobs()
                if cancelled:
                    return
                if cache_key and not failed:
                    self._ind_cache_store(cache_key, items, failed)
                if info.get('_ind_sig') != signature:
                    return                # 期间又改了指标 → 丢掉这批 ✓
                if not self._info_is_active(info):
                    return                # 页面已关闭 / 重建 → 不再推幽灵补丁 ✓
                if failed:
                    self._drop_failed_indicators(symbol, info, failed)
                if errors is not None:
                    errors.update(failed)
                merged = dict(payload)
                async_items = {'items': items}
                _attach_indicator_params(async_items, custom)
                # ★ 策略可能在算的过程中才加上（P66）：这里**重新读一次**，
                #   否则这份旧快照会把策略的线和策略名一起冲掉 ✗
                latest = self.tabs.get(symbol) or {}
                strategy_items = list(latest.get('strategy_items') or [])
                strategy_name = (latest.get('strategy') or {}).get('name', '')
                merged['items'] = strategy_items + list(
                    payload.get('items') or []) + list(
                        async_items['items'] or [])
                # ★ 后台算完了就不再是 pending：否则 `_push_indicator` 永远
                #   不更新全量基线 → 每秒整份 6×3000 点重推 + 前端 apply 卡死 ✗
                merged['pending'] = False
                merged.pop('pending_keys', None)
                _attach_indicator_errors(merged, failed, custom)
                if strategy_name:
                    merged['strategy'] = strategy_name
                else:
                    merged.pop('strategy', None)
                try:
                    info['_ind_cache'] = {
                        'sig': self._indicator_sig(
                            info.get('indicators') or []),
                        'time': self._frame_stamp(snapshot),
                        'first': self._frame_first_stamp(snapshot),
                        'length': len(snapshot),
                        'close': float(snapshot['close'].iloc[-1]),
                        'cycle': int(info.get('cycle') or 0),
                        'items': list(merged.get('items') or []),
                    }
                except Exception:                            # noqa: BLE001
                    ...
                # ★ 后台全量算完 → 只变最后几根时压成 `mode='last'`（不闪 ✓）
                self._push_indicator(merged, info)
            except Exception as outer_error:                     # noqa: BLE001
                if not error_text:
                    error_text = (f'{type(outer_error).__name__}: '
                                  f'{outer_error}')
                desk_print(f'[desk] 完整指标后台线程异常：{outer_error!r}')
            finally:
                # ★ 任何异常（包括 _finish_indicator_instances 抛错）都必须
                #   结束任务 + 释放 busy，否则右下角「指标计算」永远卡在 0/1 ✗
                if job_registry is not None and not job_finished:
                    try:
                        if cancelled or job_registry.is_cancelled(job_id):
                            job_registry.finish(job_id, 'cancelled')
                        else:
                            job_registry.finish(
                                job_id, 'error' if error_text else 'done',
                                error_text)
                        self._push_indicator_jobs()
                    except Exception:                            # noqa: BLE001
                        ...
                busy_now = info.get('_custom_busy')
                if isinstance(busy_now, dict) and \
                        busy_now.get(busy_key) == signature:
                    busy_now.pop(busy_key, None)

        try:
            threading.Thread(target=work, daemon=True,
                             name=f'desk-ind-{symbol}').start()
        except Exception as error:                               # noqa: BLE001
            busy_now = info.get('_custom_busy')
            if isinstance(busy_now, dict) and \
                    busy_now.get(busy_key) == signature:
                busy_now.pop(busy_key, None)
            if job_registry is not None:
                job_registry.finish(job_id, 'error', repr(error))
                self._push_indicator_jobs()
            raise

    def _info_is_active(self, info) -> bool:
        """该页 / tab 状态对象是否仍挂在 Desk 上（关页 / 重建后后台结果丢弃）✓"""
        if not isinstance(info, dict):
            return False
        try:
            if any(value is info
                   for value in (getattr(self, 'tabs', None) or {}).values()):
                return True
        except Exception:                                        # noqa: BLE001
            ...
        try:
            if any(value is info for value in
                   (getattr(self, '_page_infos', None) or {}).values()):
                return True
        except Exception:                                        # noqa: BLE001
            ...
        return False

    @staticmethod
    def _builtin_async_enabled() -> bool:
        """内置指标 stale-while-refresh 是否启用（生产默认开，测试默认关）✓"""
        raw = str(os.environ.get('MINIBT_DESK_BUILTIN_ASYNC') or '').strip()
        if raw:
            return raw.lower() not in ('0', 'false', 'off', 'no')
        return not os.environ.get('PYTEST_CURRENT_TEST')

    @staticmethod
    def _builtin_first_async_enabled() -> bool:
        """内置指标首次 miss 是否也走后台（生产默认开，测试默认关）✓

        首次计算仍要在 worker 里算几百 ms；放到后台后主线程先返回
        ``pending``，结果由 ``_drain_builtin_results`` 唤醒下一拍补推，
        添加指标 / 首屏恢复不再阻塞主线程。
        """
        raw_async = str(os.environ.get('MINIBT_DESK_BUILTIN_ASYNC') or '').strip()
        if raw_async:
            if raw_async.lower() in ('0', 'false', 'off', 'no'):
                return False
        elif os.environ.get('PYTEST_CURRENT_TEST'):
            return False
        raw = str(os.environ.get('MINIBT_DESK_BUILTIN_FIRST_ASYNC')
                  or '').strip()
        if raw:
            return raw.lower() not in ('0', 'false', 'off', 'no')
        return not os.environ.get('PYTEST_CURRENT_TEST')

    @staticmethod
    def _builtin_copy_payload(payload) -> dict[str, Any]:
        source = dict(payload) if isinstance(payload, dict) else {}
        items = source.get('items')
        if isinstance(items, list):
            source['items'] = [dict(item) if isinstance(item, dict) else item
                               for item in items]
        return source

    @staticmethod
    def _builtin_frame_sig(frame):
        """内置指标缓存签（含最后一根 OHLCV，KDJ 需要 high/low）✓"""
        if frame is None:
            return None
        try:
            if len(frame) == 0:
                return (0,)
            stamps = frame['datetime']
            values = [int(getattr(stamps.iloc[0], 'value', stamps.iloc[0])),
                      int(getattr(stamps.iloc[-1], 'value', stamps.iloc[-1]))]
            for column in ('open', 'high', 'low', 'close', 'volume'):
                try:
                    values.append(round(float(frame[column].iloc[-1]), 6))
                except Exception:                                # noqa: BLE001
                    values.append(None)
            return (len(frame), *values)
        except Exception:                                        # noqa: BLE001
            try:
                return (len(frame),)
            except Exception:                                    # noqa: BLE001
                return None

    @staticmethod
    def _builtin_bar_key(sig):
        """内置指标缓存签的前 3 项 =（长度, 首时间, 尾时间）→ 哪一根 K 线 ✓"""
        if isinstance(sig, tuple) and len(sig) >= 3:
            return sig[:3]
        return None

    def _builtin_cache_get(self, key, sig):
        cache = getattr(self, '_builtin_async_cache', None)
        if not isinstance(cache, dict):
            return None
        entry = cache.get(key)
        if not isinstance(entry, dict) or entry.get('sig') != sig:
            return None
        return entry

    def _builtin_cache_store(self, key, sig, result) -> None:
        if not key or not isinstance(result, dict):
            return
        if not result.get('ok', True):
            return
        cache = getattr(self, '_builtin_async_cache', None)
        if not isinstance(cache, dict):
            cache = self._builtin_async_cache = {}
        cache[key] = {
            'sig': sig,
            # ★ 记录「哪一根 K 线」（长度 + 首尾时间戳）：
            #   同一根 K 线内报价跳动 → 允许返回旧值（stale-while-refresh）；
            #   新 K 线 / 跨根滑动 → 旧值会少最新一根（前端 MACD 落后一根，
            #   压缩时间轴下还会让指标 / K 线错位）。这种必须算新值 ✓
            'bar': self._builtin_bar_key(sig),
            'result': {
                'ok': True,
                'payload': self._builtin_copy_payload(
                    result.get('payload') or {}),
                'errors': dict(result.get('errors') or {}),
            },
        }
        while len(cache) > 96:
            cache.pop(next(iter(cache)), None)

    def _builtin_schedule_refresh(self, client, worker_key, cache_key, sig,
                                  symbol, frame, missing, limit, tail_rows,
                                  owner_info=None, owner_cell=None) -> bool:
        """后台刷新内置指标缓存（不阻塞主线程；完成由主线程 drain ✓）"""
        if client is None or not cache_key:
            return False
        inflight = getattr(self, '_builtin_async_inflight', None)
        if not isinstance(inflight, dict):
            inflight = self._builtin_async_inflight = {}
        current = inflight.get(cache_key)
        if current is not None and current.get('sig') == sig:
            return True
        token = (sig, time.monotonic())
        inflight[cache_key] = {'sig': sig, 'token': token}

        base_args = {'symbol': str(symbol or ''), 'selected': missing,
                     'limit': int(limit or 600)}
        if tail_rows > 0:
            base_args['tail_rows'] = int(tail_rows)

        def done(result, error):
            try:
                state = inflight.get(cache_key)
                if isinstance(state, dict) and state.get('token') != token:
                    return            # 已有更新的请求 → 旧结果丢弃 ✓
                if error is None and isinstance(result, dict):
                    if result.get('cache_miss'):
                        try:
                            self._invalidate_frame_state(worker_key)
                        except Exception:                    # noqa: BLE001
                            ...
                        return
                    if result.get('ok', True):
                        self._builtin_cache_store(cache_key, sig, result)
                inflight.pop(cache_key, None)
                if error is None and isinstance(result, dict)                         and result.get('ok', True) and isinstance(
                            owner_info, dict):
                    queue = getattr(self, '_builtin_async_done', None)
                    lock = getattr(self, '_builtin_async_lock', None)
                    if isinstance(queue, list):
                        item = (cache_key, owner_info, owner_cell)
                        if lock is not None:
                            with lock:
                                queue.append(item)
                        else:
                            queue.append(item)
            except Exception:                                # noqa: BLE001
                ...

        try:
            self._worker_frame_call_async(
                client, 'indicator_compute', frame, base_args,
                frame_key=worker_key, on_done=done)
            return True
        except Exception:                                    # noqa: BLE001
            inflight.pop(cache_key, None)
            return False

    def _drain_builtin_results(self) -> None:
        """主线程：内置指标后台结果已写入缓存 → 让对应页下一拍刷新 ✓"""
        queue = getattr(self, '_builtin_async_done', None)
        if not queue:
            return
        lock = getattr(self, '_builtin_async_lock', None)
        if lock is not None:
            with lock:
                pending = list(queue)
                queue.clear()
        else:
            pending = list(queue)
            queue.clear()
        for item in pending:
            try:
                _cache_key, info, owner_cell = (
                    item if isinstance(item, tuple) and len(item) >= 3
                    else (item[0], item[1], None))
            except Exception:                                # noqa: BLE001
                continue
            if not isinstance(info, dict):
                continue
            try:
                info.pop('_ind_cache', None)
                info.pop('_ind_bar', None)
                info.pop('_kline_cheap_state', None)
                # 多格：作废节拍缓存，下一拍按新上下文重算（会直接命中缓存）
                for name in ('_cell_cheap_state', '_cell_ind_key',
                             '_cell_ind_at', '_cell_prefetch_memo'):
                    value = info.get(name)
                    if isinstance(value, dict):
                        value.clear()
                    else:
                        info.pop(name, None)
                if owner_cell is not None:
                    cell_index = int(owner_cell)
                    checked = info.get('_cell_checked_at')
                    if isinstance(checked, dict):
                        checked.pop(cell_index, None)
                    info.setdefault('_cell_ind_dirty', {})[cell_index] = True
            except Exception:                                # noqa: BLE001
                ...

    def _compute_builtin(self, symbol: str, frame, builtin: list,
                         limit: int = 600, errors=None,
                         frame_key: str = '',
                         tail_rows: int = 0,
                         owner: str = '', cycle: int = 0,
                         async_owner: dict | None = None,
                         async_cell: int | None = None) -> dict[str, Any]:
        """内置常用指标：P0-1 优先放 compute worker，失败回退进程内 ✓

        订单流（CVD / DELTA）需要逐笔 tick，不进 worker（worker 只拿到 frame）；
        这里在常规内置指标结果上追加计算（数据源不支持时给「不可用」表格）✓
        """
        from . import indicators as _ind
        from . import orderflow as _orderflow
        all_builtin = list(builtin or [])
        orderflow_entries = [
            item for item in all_builtin
            if _indicator_split(str(item.get('key') or ''))[0].upper()
            in _orderflow.KEYS]
        builtin = [item for item in all_builtin
                   if item not in orderflow_entries]

        def with_orderflow(payload):
            if not orderflow_entries:
                return payload
            payload = (dict(payload) if isinstance(payload, dict) else {
                'type': 'indicator', 'symbol': symbol, 'items': []})
            try:
                items = self._orderflow_items(
                    symbol, frame, orderflow_entries,
                    limit=limit, tail_rows=tail_rows)
            except Exception as error:                           # noqa: BLE001
                if errors is not None:
                    for entry in orderflow_entries:
                        errors[str(entry.get('key') or '').upper()] = (
                            f'{type(error).__name__}: {error}')
                items = []
            if items:
                payload['items'] = list(payload.get('items') or []) + \
                    list(items)
            return payload

        frame_empty = frame is None or (
            hasattr(frame, '__len__') and len(frame) == 0)
        if frame_empty:
            if tail_rows > 0:
                return _ind.compute(symbol, frame, builtin, limit=limit,
                                    errors=errors, tail_rows=tail_rows)
            return _ind.compute(symbol, frame, builtin, limit=limit,
                                errors=errors)
        if not builtin:
            return with_orderflow({'type': 'indicator', 'symbol': symbol,
                                   'items': []})
        states, missing_states, registry, inst_owner = \
            self._prepare_indicator_instances(
                'builtin', symbol, int(cycle or 0), builtin,
                str(owner or frame_key or f'builtin:{symbol}'), frame,
                extra_digest=f'tail={int(tail_rows)}|limit={int(limit)}')
        missing = [state['entry'] for state in missing_states]

        def finish_builtin(payload):
            source = (dict(payload) if isinstance(payload, dict) else
                      {'type': 'indicator', 'symbol': symbol, 'items': []})
            source['items'] = self._finish_indicator_instances(
                states, source.get('items') or [], registry, inst_owner)
            return source

        if not missing:
            return with_orderflow(finish_builtin(
                {'type': 'indicator', 'symbol': symbol, 'items': []}))
        if not self._can_offload('minibt.desk.indicators'):
            if tail_rows > 0:
                return with_orderflow(finish_builtin(_ind.compute(
                    symbol, frame, missing, limit=limit,
                    errors=errors, tail_rows=tail_rows)))
            return with_orderflow(finish_builtin(_ind.compute(
                symbol, frame, missing, limit=limit, errors=errors)))
        worker_key = str(frame_key or f'builtin:{symbol}')
        prefetch = getattr(self, '_builtin_prefetch', None)
        if isinstance(prefetch, dict):
            result = prefetch.get(self._builtin_prefetch_key(
                worker_key, symbol, missing, limit, tail_rows))
            if isinstance(result, dict) and result.get('ok', True):
                failed = dict(result.get('errors') or {})
                if errors is not None:
                    errors.update(failed)
                payload = dict(result.get('payload') or {})
                if isinstance(payload, dict):
                    payload.setdefault('type', 'indicator')
                    payload.setdefault('symbol', symbol)
                    payload.setdefault('items', [])
                    return with_orderflow(finish_builtin(payload))
        client = self._compute_worker_client()
        if client is not None:
            cache_key = self._builtin_prefetch_key(
                worker_key, symbol, missing, limit, tail_rows)
            frame_sig = self._builtin_frame_sig(frame)
            use_async = self._builtin_async_enabled()
            if use_async:
                entry = self._builtin_cache_get(cache_key, frame_sig)
                if entry is not None:
                    result = dict(entry.get('result') or {})
                    failed = dict(result.get('errors') or {})
                    if errors is not None:
                        errors.update(failed)
                    payload = self._builtin_copy_payload(
                        result.get('payload') or {})
                    payload.setdefault('type', 'indicator')
                    payload.setdefault('symbol', symbol)
                    payload.setdefault('items', [])
                    return with_orderflow(finish_builtin(payload))
                # 有旧缓存（上一根 / 上一拍）→ 先返回旧值，后台算新值；
                # 没有旧缓存（首次加载）仍同步算一次，避免指标空白 ✓
                stale = None
                cache = getattr(self, '_builtin_async_cache', None)
                if isinstance(cache, dict):
                    stale = cache.get(cache_key)
                # ★ 只有**同一根 K 线**（长度 + 首尾时间戳相同）才能返回旧值；
                #   新 K 线 / 窗口滑动时旧值会缺最新一根 → 尾巴增量把旧行当新行
                #   推给前端，MACD 副图落后一根甚至整段消失（Value is null）✗
                same_bar_stale = bool(
                    isinstance(stale, dict)
                    and isinstance(stale.get('result'), dict)
                    and stale.get('bar') is not None
                    and stale.get('bar') == self._builtin_bar_key(frame_sig))
                if same_bar_stale:
                    self._builtin_schedule_refresh(
                        client, worker_key, cache_key, frame_sig, symbol,
                        frame, missing, limit, tail_rows,
                        owner_info=async_owner, owner_cell=async_cell)
                    result = dict(stale.get('result') or {})
                    failed = dict(result.get('errors') or {})
                    if errors is not None:
                        errors.update(failed)
                    payload = self._builtin_copy_payload(
                        result.get('payload') or {})
                    payload.setdefault('type', 'indicator')
                    payload.setdefault('symbol', symbol)
                    payload.setdefault('items', [])
                    return with_orderflow(finish_builtin(payload))
                # ★ 首次 miss（完全没有缓存）：生产环境也不在主线程等
                #   worker；先返回 ``pending``，算完由 `_drain_builtin_results`
                #   标记脏页，下一拍直接命中缓存补推（首屏 / 添加指标不卡）✓
                # ★ 已有旧缓存但 K 线换了（新 K 线 / 窗口滑动 / 换周期）：
                #   必须同步算新值（不能返回 pending 让前端等下一拍，更不能
                #   返回旧值缺最新一根）——一次新 K 线约十几 ms，可接受 ✓
                has_old_cache = isinstance(stale, dict) and isinstance(
                    stale.get('result'), dict)
                if not has_old_cache and self._builtin_first_async_enabled():
                    owner_info = async_owner if isinstance(
                        async_owner, dict) else None
                    scheduled = self._builtin_schedule_refresh(
                        client, worker_key, cache_key, frame_sig, symbol,
                        frame, missing, limit, tail_rows,
                        owner_info=owner_info, owner_cell=async_cell)
                    if scheduled:
                        pending = {
                            'type': 'indicator', 'symbol': symbol,
                            'items': [], 'pending': True,
                            'pending_keys': [
                                str(entry.get('key') or '')
                                for entry in all_builtin
                                if str(entry.get('key') or '')],
                        }
                        return with_orderflow(finish_builtin(pending))
            base_args = {'symbol': str(symbol or ''), 'selected': missing,
                         'limit': int(limit or 600)}
            if tail_rows > 0:
                base_args['tail_rows'] = int(tail_rows)
            try:
                result = self._worker_frame_call(
                    client, 'indicator_compute', frame, base_args,
                    frame_key=worker_key, timeout=180.0)
                if isinstance(result, dict) and result.get('ok', True):
                    self._builtin_cache_store(cache_key, frame_sig, result)
                    failed = dict(result.get('errors') or {})
                    if errors is not None:
                        errors.update(failed)
                    payload = dict(result.get('payload') or {})
                    if isinstance(payload, dict):
                        payload.setdefault('type', 'indicator')
                        payload.setdefault('symbol', symbol)
                        payload.setdefault('items', [])
                        return with_orderflow(finish_builtin(payload))
            except Exception as error:                           # noqa: BLE001
                if not os.environ.get('PYTEST_CURRENT_TEST'):
                    print(f'[desk] 内置指标 worker 失败，回退进程内：'
                          f'{error!r}', flush=True)
        if tail_rows > 0:
            return with_orderflow(finish_builtin(_ind.compute(
                symbol, frame, missing, limit=limit, errors=errors,
                tail_rows=tail_rows)))
        return with_orderflow(finish_builtin(_ind.compute(
            symbol, frame, missing, limit=limit, errors=errors)))


    def _compute_personal(self, frame, personal: list, errors=None,
                          frame_key: str = '', symbol: str = '',
                          cycle: int = 0, owner: str = '') -> list:
        """个人指标（用户脚本）：实例共享 + worker + 结果 LRU ✓

        实例键 = 代码摘要（脚本内容哈希）+ 参数 + 行情窗口；同一指标在多个
        页面 / 多个格子被请求时共享同一份结果，关页按 owner 释放 ✓。
        """
        import copy as _copy
        from . import personal as _pi
        entries = []
        for entry in personal or []:
            raw_key = str(entry.get('key') or '')
            key, uid = _indicator_split(raw_key)
            entries.append({
                'raw': raw_key, 'key': key, 'uid': uid,
                'params': dict(entry.get('params') or {}),
            })
        registry = None
        instance_owner = str(owner or frame_key or f'chart:{symbol}')
        if entries and frame is not None and len(frame):
            try:
                registry = self.indicator_instances()
                window = self._frame_cache_sig(frame) or ''
                digest_getter = getattr(_pi, 'digest_for', None)
                for entry in entries:
                    digest = str(entry.get('key') or '')
                    if callable(digest_getter):
                        try:
                            digest = str(digest_getter(entry['key']) or digest)
                        except Exception:                    # noqa: BLE001
                            ...
                    # 同一个指标的多个实例（#2 / #3）分开缓存
                    digest = f"{digest}|{entry.get('raw') or ''}"
                    entry['_instance_key'] = registry.make_key(
                        'personal', symbol, cycle, digest,
                        entry['params'], window)
            except Exception:                                    # noqa: BLE001
                registry = None
        cached_items: list = []
        if registry is not None:
            remaining = []
            for entry in entries:
                key = entry.get('_instance_key')
                value = registry.get(key) if key else None
                if value is not None:
                    registry.touch(instance_owner, key)
                    try:
                        cached_items.extend(_copy.deepcopy(list(value)))
                    except Exception:                            # noqa: BLE001
                        cached_items.extend(list(value))
                else:
                    remaining.append(entry)
            entries = remaining
        if not entries:
            return list(cached_items)

        def finish(result_items):
            result_items = list(result_items or [])
            if registry is not None:
                for entry in entries:
                    key = entry.get('_instance_key')
                    base = str(entry.get('key') or '')
                    if not key or not base:
                        continue
                    part = [item for item in result_items
                            if str(item.get('key') or '').startswith(
                                base + ':')]
                    if part:
                        registry.store(instance_owner, key, part)
            return list(cached_items) + result_items

        offload = self._can_offload('minibt.desk.personal')
        # 测试 monkeypatch 了 personal.directories / compute → 走进程内原路径
        dirs_fn = getattr(_pi, 'directories', None)
        if getattr(dirs_fn, '__module__', '') != 'minibt.desk.personal':
            offload = False
        # A7：用到 request.security 的脚本留在主进程（才能拿到实时 feed）✓
        if offload and entries:
            try:
                checker = getattr(_pi, 'uses_security', None)
                if callable(checker) and any(
                        checker(entry['key']) for entry in entries
                        if entry['key']):
                    offload = False
            except Exception:                                    # noqa: BLE001
                ...
        if offload and frame is not None and len(frame)                 and entries:
            cache_key = self._ind_result_key(
                'personal', frame,
                [[e['raw'], e['params']] for e in entries])
            cached = self._ind_cache_lookup(cache_key)
            if cached is not None:
                if errors is not None:
                    errors.update(cached.get('errors') or {})
                return finish(cached.get('items') or [])
            client = self._compute_worker_client()
            if client is not None:
                try:
                    result = self._worker_frame_call(
                        client, 'personal_compute', frame,
                        {'entries': [{'key': e['key'], 'uid': e['uid'],
                                      'params': e['params']}
                                     for e in entries if e['key']],
                         'limit': max(600, len(frame)),
                         'personal_root': str(
                             getattr(_pi, 'PERSONAL_ROOT', '') or ''),
                         'config_file': str(
                             getattr(_pi, 'CONFIG_FILE', '') or ''),
                         'symbol': str(symbol or ''),
                         'cycle': int(cycle or 0)},
                        frame_key=str(frame_key or 'personal'),
                        timeout=180.0)
                    items = list((result or {}).get('items') or [])
                    failed = dict((result or {}).get('errors') or {})
                    if errors is not None:
                        errors.update(failed)
                    self._ind_cache_store(cache_key, items, failed)
                    return finish(items)
                except Exception as error:                   # noqa: BLE001
                    if not os.environ.get('PYTEST_CURRENT_TEST'):
                        print(f'[desk] 个人指标 worker 失败，回退进程内：'
                              f'{error!r}', flush=True)
        # 进程内原路径（/ 回退）
        items = []
        failed: dict = {}
        for entry in entries:
            key = entry['key']
            uid = entry['uid']
            try:
                computed = _pi.compute(
                    frame, key, entry['params'],
                    limit=max(600, len(frame) if frame is not None else 600),
                    errors=errors, symbol=str(symbol or ''),
                    cycle=int(cycle or 0),
                    security_provider=self._security_provider())
                for item in computed or []:
                    if uid:
                        item = dict(item)
                        item['key'] = f"{item.get('key')}#{uid}"
                        item['uid'] = uid
                    items.append(item)
            except Exception as error:                       # noqa: BLE001
                print(f'[desk] 个人指标 {key} 失败: {error!r}')
                failed[key] = f'{type(error).__name__}: {error}'
                if errors is not None:
                    errors[key] = failed[key]
        if offload and frame is not None and len(frame) and entries:
            cache_key = self._ind_result_key(
                'personal', frame,
                [[e['raw'], e['params']] for e in entries])
            self._ind_cache_store(cache_key, items, failed)
        return finish(items)


    def _prefetch_cell_builtins(self, symbol: str, info: dict,
                                frames: dict,
                                force_all: bool = False) -> dict | None:
        """一格一拍的 worker 请求批量合并（含首次全量 / 布局同步）✓"""
        if self._offload_disabled() or not self._can_offload(
                'minibt.desk.indicators'):
            return None
        # ★ 首次 miss 已改为后台异步：多格不再同步等批量 IPC（9 格不卡主线程）
        if self._builtin_first_async_enabled():
            return None
        layout = info.get('layout') or {}
        symbols = layout.get('symbols') or []
        if len(symbols) <= 1:
            return None
        add_busy = info.get('_ind_add_busy')
        add_busy = add_busy if isinstance(add_busy, dict) else {}
        cycles = [int(item or 0) for item in (layout.get('cycles') or [])]
        base_cycle = int(info.get('cycle') or 60)
        layout_cells = layout.get('cells') or []
        state = info.get('_cell_state') or {}
        ind_at = info.get('_cell_ind_at') or {}
        ind_dirty = info.get('_cell_ind_dirty') or {}
        ind_interval = self._chart_update_interval_ms() / 1000.0
        cell_versions = info.get('_cell_feed_ver') or {}
        cell_cheap = info.get('_cell_cheap_state') or {}
        cell_keys = info.get('_cell_ind_key') or {}
        cell_pending = info.get('_cell_pending') or {}
        now = time.monotonic()
        # 只有一个合约+周期在算 → 并行无收益，直接走原有顺序路径（免预扫开销）✓
        unique_sources = set()
        for index, cell_symbol in enumerate(symbols[1:], start=1):
            if add_busy.get(index):
                continue
            record = (layout_cells[index]
                      if index < len(layout_cells) else {})
            selected = list((record or {}).get('indicators') or [])
            if not selected:
                continue
            if not force_all:
                force_ind = bool(ind_dirty.get(index))
                if not (force_ind or now - float(ind_at.get(index) or 0.0)
                        >= ind_interval):
                    continue
            cell_cycle = (cycles[index] if index < len(cycles)
                          and cycles[index] else base_cycle)
            unique_sources.add((str(cell_symbol), int(cell_cycle)))
        # ★ 同合约 / 同周期多格但指标选择不同时，也应批量一次 IPC 算完
        #   （帧只传一次，其余 task 用 frame_unchanged 复用缓存 ✓）
        if not unique_sources:
            return None
        try:
            client = self._compute_worker_client()
        except Exception:                                        # noqa: BLE001
            return None
        if client is None:
            return None
        try:
            from . import indicators as _ind
            known = _ind.known_keys()
        except Exception:                                        # noqa: BLE001
            return None
        length = self.tab_length(info)
        tasks: dict = {}
        for index, cell_symbol in enumerate(symbols[1:], start=1):
            if add_busy.get(index):
                continue
            record = (layout_cells[index]
                      if index < len(layout_cells) else {})
            selected = list((record or {}).get('indicators') or [])
            if not selected:
                continue
            force_ind = bool(ind_dirty.get(index))
            if not force_all and not (
                    force_ind or now - float(ind_at.get(index) or 0.0)
                    >= ind_interval):
                continue
            builtin = [item for item in selected
                       if str(item.get('key') or '').upper() in known]
            try:
                from . import orderflow as _orderflow
                orderflow_keys = set(_orderflow.KEYS)
            except Exception:                                    # noqa: BLE001
                orderflow_keys = set()
            builtin = [item for item in builtin
                       if _indicator_split(
                           str(item.get('key') or ''))[0].upper()
                       not in orderflow_keys]
            if not builtin:
                continue
            cell_cycle = (cycles[index] if index < len(cycles)
                          and cycles[index] else base_cycle)
            feed = pick_feed(self.feeds, cell_symbol) or self.current_feed()
            if feed is None:
                continue
            wait = info.get('_cycle_wait')
            wait_this_cell = (isinstance(wait, dict)
                              and int(wait.get('cell') or 0) == index)
            if wait_this_cell:
                continue
            version_getter = getattr(feed, 'symbol_version', None)
            feed_version = (version_getter(cell_symbol)
                            if callable(version_getter)
                            else getattr(feed, 'update_version', None))
            ver_sig = ((str(cell_symbol), int(cell_cycle), int(feed_version))
                       if feed_version is not None else None)
            if (not force_all and ver_sig is not None
                    and cell_versions.get(index) == ver_sig
                    and (index in state or index in cell_cheap)):
                continue
            cache_key = (id(feed), str(cell_symbol), int(cell_cycle))
            frame = frames.get(cache_key)
            if frame is None:
                try:
                    frame = feed.klines(cell_symbol, cell_cycle, length)
                except Exception:                                # noqa: BLE001
                    frame = None
                if frame is not None:
                    frames[cache_key] = frame
            if frame is None or len(frame) == 0:
                continue
            try:
                stamps = frame['datetime']
                cheap = (
                    len(frame), int(stamps.iloc[0]),
                    int(stamps.iloc[-1]),
                    round(float(frame['open'].iloc[-1]), 6),
                    round(float(frame['high'].iloc[-1]), 6),
                    round(float(frame['low'].iloc[-1]), 6),
                    round(float(frame['close'].iloc[-1]), 6),
                    round(float(frame['volume'].iloc[-1]), 6),
                    str(cell_symbol), int(cell_cycle),
                )
            except Exception:                                    # noqa: BLE001
                cheap = None
            if (not force_all and cheap is not None
                    and cell_cheap.get(index) == cheap):
                continue
            tail_rows = 0
            if not force_all:
                try:
                    count, first_time, last_time = _kline_signature(frame)
                except Exception:                                    # noqa: BLE001
                    continue
                if not count or _frame_looks_incomplete(frame, count):
                    continue
                before = state.get(index)
                try:
                    if before == self._cell_kline_key(
                            frame, count, first_time, last_time):
                        continue
                except Exception:                                    # noqa: BLE001
                    continue
                if (not force_ind and before is not None
                        and not info.get('strategy')
                        and not info.get('strategy_groups')
                        and not bool(cell_pending.get(index))
                        and all(str(item.get('key') or '').upper() in known
                                for item in selected)):
                    try:
                        ind_key = (
                            str(cell_symbol), int(cell_cycle),
                            json.dumps(selected, sort_keys=True,
                                       ensure_ascii=False, default=str))
                    except Exception:                                # noqa: BLE001
                        ind_key = None
                    if (ind_key is not None
                            and cell_keys.get(index) == ind_key):
                        tail_rows = self._cell_indicator_tail_rows(
                            info, index, count, first_time, before)
            limit = max(1, len(frame))
            cell_frame_key = (
                f'cell:{symbol}:{cell_symbol}:{int(cell_cycle or 0)}')
            task_key = self._builtin_prefetch_key(
                cell_frame_key, cell_symbol, builtin, limit, tail_rows)
            if task_key in tasks:
                continue
            tasks[task_key] = (cell_symbol, cell_frame_key, builtin,
                               int(limit), int(tail_rows), frame)
        if len(tasks) <= 1:
            return None
        batch_tasks: list[dict] = []
        batch_meta: list[tuple] = []
        frame_sigs: dict = {}
        needed_columns: dict = {}
        for _task_key, task in tasks.items():
            _cell_symbol, cell_frame_key, builtin, _limit, _tail, _frame = task
            transport_key = f'{cell_frame_key}|builtin'
            need = needed_columns.setdefault(transport_key, set())
            need.update(self._indicator_required_columns(builtin))
        for task_key, task in tasks.items():
            cell_symbol, cell_frame_key, builtin, limit, tail_rows, frame = task
            transport_key = f'{cell_frame_key}|builtin'
            base_args = {'symbol': str(cell_symbol or ''),
                         'selected': builtin, 'limit': limit}
            if tail_rows > 0:
                base_args['tail_rows'] = int(tail_rows)
            # ★ 同一帧的后续 task 不再重复发 frame：复用首 task 的缓存签名
            if transport_key in frame_sigs:
                sig = frame_sigs[transport_key]
                reuse_args = dict(base_args)
                reuse_args.update({
                    'frame_key': transport_key,
                    'frame_sig': sig,
                    'frame_base': sig,
                    'frame_unchanged': True,
                })
                batch_tasks.append(reuse_args)
                batch_meta.append((task_key, transport_key, None, None))
                continue
            lock = self._frame_send_key_lock(transport_key)
            if not lock.acquire(blocking=False):
                continue
            send_frame = frame
            try:
                need = needed_columns.get(transport_key) or set()
                columns = [col for col in (
                    'datetime', 'open', 'high', 'low', 'close', 'volume')
                    if col in frame.columns and col in need]
                if (columns and 'datetime' in columns and 'close' in columns
                        and len(columns) < len(frame.columns)):
                    send_frame = frame[columns]
            except Exception:                                    # noqa: BLE001
                send_frame = frame
            try:
                args, new_state = self._build_frame_request(
                    transport_key, send_frame, base_args, force_full=False)
            except Exception:                                    # noqa: BLE001
                try:
                    lock.release()
                except RuntimeError:
                    ...
                continue
            sig = str((new_state or {}).get('sig') or '')
            if sig:
                frame_sigs[transport_key] = sig
            batch_tasks.append(args)
            batch_meta.append((task_key, transport_key, lock, new_state))
        if len(batch_tasks) <= 1:
            for _key, _transport_key, lock, _state in batch_meta:
                if lock is None:
                    continue
                try:
                    lock.release()
                except RuntimeError:
                    ...
            return None
        results: dict = {}
        try:
            response = client.call_readonly(
                'indicator_compute_batch', {'tasks': batch_tasks},
                timeout=180.0)
        except Exception:                                        # noqa: BLE001
            response = None
        if not isinstance(response, dict) or not response.get('ok', True):
            response = None
        rows = (response or {}).get('results') or []
        for pos, (task_key, transport_key, lock, new_state) in enumerate(
                batch_meta):
            try:
                item = rows[pos] if pos < len(rows) else None
                if not isinstance(item, dict):
                    self._invalidate_frame_state(transport_key)
                    continue
                if item.get('cache_miss'):
                    self._invalidate_frame_state(transport_key)
                    continue
                if not item.get('ok', True):
                    self._invalidate_frame_state(transport_key)
                    continue
                if new_state is not None:
                    self._frame_send_state[transport_key] = new_state
                results[task_key] = item
            finally:
                if lock is not None:
                    try:
                        lock.release()
                    except RuntimeError:
                        ...
        return results or None


    def _spawn_cell_custom(self, tab_symbol: str, cell_symbol: str,
                           cell: int, frame, custom: list,
                           payload: dict, limit: int = 600,
                           errors=None, frame_key: str = '',
                           owner: str = '') -> None:
        """**后台线程**算某一格的完整库指标（TradingView / TA-Lib…）✓

        * 主线程只推内置 / 个人指标（很快）+ `pending=True`；
        * 算完检查「这一格选的指标没变」再推合并补丁（过期直接丢掉 ✓）；
        * 同一格同一批指标已经在算 → 不重复起线程 ✓
        """
        from . import indicator_catalog as _cat
        from .app import _attach_indicator_params, _CacheHit
        info = self.tabs.get(tab_symbol) or {}
        try:
            cycle = int(payload.get('cycle') or 0)
        except (TypeError, ValueError):
            cycle = 0
        keys = [str(item.get('key')) for item in custom]
        params = {str(item.get('key')): (item.get('params') or {})
                  for item in custom}

        def cell_entries_now() -> list[dict]:
            """当前这格的最新指标配置快照（含内置 / 个人 / 完整库）"""
            live = self.tabs.get(tab_symbol) or {}
            lay_live = live.get('layout') or {}
            cells_live = lay_live.get('cells') or []
            if int(cell) < len(cells_live) and isinstance(
                    cells_live[int(cell)], dict):
                return [dict(row) for row in
                        (cells_live[int(cell)].get('indicators') or [])
                        if isinstance(row, dict)]
            if int(cell) == 0:
                return [dict(row) for row in
                        (live.get('indicators') or [])
                        if isinstance(row, dict)]
            return [dict(row) for row in (custom or [])
                    if isinstance(row, dict)]

        def entries_sig(rows: list[dict]) -> str:
            return json.dumps(rows or [], sort_keys=True, default=str,
                              ensure_ascii=False)

        # ★ 发起时的完整配置快照：算完必须与当前一致才推送。
        #   以前只拿 custom 的 keys 和 **整格所有指标** 比较：
        #   格里有内置 / 个人指标时永远不相等 → 后台结果每次被丢弃 →
        #   `_cell_pending` 永远 True → 格 2..N 指标永久停更（只有 K 线动 ✗）
        initial_entries_sig = entries_sig(cell_entries_now())
        # ★ 周期也要进签名：同一指标从 2 分钟切到 5 分钟后必须重新算，
        #   不能被旧周期正在跑的后台任务挡住（否则指标一直是旧周期密度 ✗）
        signature = json.dumps([keys, params, int(cycle or 0)], sort_keys=True,
                               ensure_ascii=False, default=str)
        busy = info.setdefault('_cell_custom_busy', {})
        if busy.get(cell) == signature:
            return
        busy[cell] = signature
        snapshot = frame.copy() if hasattr(frame, 'copy') else frame
        base_items = list(payload.get('items') or [])
        states, missing_states, inst_registry, inst_owner = \
            self._prepare_indicator_instances(
                'catalog', str(cell_symbol or tab_symbol or ''),
                int(cycle or 0), custom,
                str(owner or f'chart:{tab_symbol}'), snapshot,
                extra_digest=f'limit={int(limit)}')
        entry_pairs = [
            (str(state.get('base') or ''), str(state.get('uid') or ''),
             state.get('params') or {})
            for state in missing_states
        ]

        offload = self._can_offload('minibt.desk.indicator_catalog')
        cell_cache_key = (self._ind_result_key(
            'catalog', snapshot,
            [tab_symbol, cell_symbol, int(cell), int(cycle or 0),
             keys, params])
            if offload else '')
        job_registry = None
        job_id = ''
        try:
            job_registry = self.indicator_jobs()
            job_id = job_registry.begin(
                'catalog', owner=str(owner or f'chart:{tab_symbol}'),
                symbol=str(cell_symbol or tab_symbol or ''),
                cycle=int(cycle or 0), cell=int(cell),
                label=f'完整指标库 · 格 {int(cell) + 1}',
                keys=keys, total=len(custom))
            self._push_indicator_jobs()
        except Exception:                                        # noqa: BLE001
            job_registry = None

        def work() -> None:
            failed: dict[str, str] = {}
            cancelled = False
            error_text = ''
            total_missing = len(entry_pairs)
            if job_registry is not None:
                job_registry.start(job_id)
                job_registry.progress(
                    job_id, 0, max(1, total_missing),
                    '缓存命中' if not total_missing else '开始计算')
                self._push_indicator_jobs()
            try:
                if not total_missing:
                    raise _CacheHit([])
                cached = (self._ind_cache_lookup(cell_cache_key)
                          if cell_cache_key else None)
                if cached is not None:
                    raw_cached = list(cached.get('items') or [])
                    failed.update(cached.get('errors') or {})
                    extra = [item for item in raw_cached if any(
                        self._indicator_item_matches(
                            item, st.get('base') or '',
                            st.get('uid') or '')
                        for st in missing_states)]
                    worker = None
                    raise _CacheHit(extra)
                worker = (self._compute_worker_client()
                          if offload else None)
                if worker is not None:
                    try:
                        result = self._worker_frame_call(
                            worker, 'catalog_compute', snapshot,
                            {'entries': [
                                {'key': base, 'uid': uid, 'params': params}
                                for base, uid, params in entry_pairs],
                             'limit': limit,
                             'cache_file': str(getattr(_cat, 'CACHE_FILE', '')
                                               or '')},
                            frame_key=str(
                                frame_key
                                or f'custom:{tab_symbol}:{cell_symbol}:{cell}'),
                            timeout=180.0)
                        extra = list((result or {}).get('items') or [])
                        failed.update((result or {}).get('errors') or {})
                        if job_registry is not None:
                            job_registry.progress(
                                job_id, total_missing,
                                max(1, total_missing), 'worker 完成')
                    except Exception as worker_error:            # noqa: BLE001
                        print(f'[desk] 格 {cell + 1} 完整库 worker 失败，'
                              f'降级进程内：{worker_error!r}')
                        worker = None
                if worker is None:
                    extra = []
                    for index, (base, uid, entry_params) in enumerate(
                            entry_pairs):
                        if job_registry is not None and \
                                job_registry.is_cancelled(job_id):
                            cancelled = True
                            break
                        try:
                            part = _cat.compute(
                                snapshot, [base], {base: entry_params},
                                limit=limit, errors=failed)
                        except Exception as error:               # noqa: BLE001
                            failed.setdefault(base,
                                              f'{type(error).__name__}: {error}')
                            continue
                        finally:
                            if job_registry is not None:
                                job_registry.progress(
                                    job_id, index + 1,
                                    max(1, total_missing),
                                    str(base or ''))
                                self._push_indicator_jobs(force=False)
                        for item in part or []:
                            if uid:
                                item = dict(item)
                                item['key'] = f"{item.get('key')}#{uid}"
                                item['uid'] = uid
                            extra.append(item)
            except _CacheHit as hit:
                extra = list(hit.items)
            except Exception as error:                           # noqa: BLE001
                print(f'[desk] 格 {cell + 1} 完整库指标失败：{error!r}')
                error_text = f'{type(error).__name__}: {error}'
                extra = []
            if not cancelled:
                extra = self._finish_indicator_instances(
                    states, extra, inst_registry, inst_owner)
            if job_registry is not None:
                if cancelled or job_registry.is_cancelled(job_id):
                    job_registry.finish(job_id, 'cancelled')
                else:
                    job_registry.finish(
                        job_id, 'error' if error_text else 'done',
                        error_text)
                self._push_indicator_jobs()
            if cancelled:
                busy_now = (self.tabs.get(tab_symbol) or {}).get(
                    '_cell_custom_busy') or {}
                if busy_now.get(cell) == signature:
                    busy_now.pop(cell, None)
                return
            if cell_cache_key and not failed:
                self._ind_cache_store(cell_cache_key, extra, failed)
            busy_now = (self.tabs.get(tab_symbol) or {}).get(
                '_cell_custom_busy') or {}
            if busy_now.get(cell) == signature:
                busy_now.pop(cell, None)
            if errors is not None:
                errors.update(failed)
            latest_info = self.tabs.get(tab_symbol) or {}
            latest = latest_info.get('layout') or {}
            cells = latest.get('cells') or []
            record = cells[cell] if cell < len(cells) else {}
            current = [str(item.get('key'))
                       for item in ((record or {}).get('indicators') or [])]
            # ★ 与发起时的**完整配置快照**比较（键 + 参数），顺带兼容
            #   了带内置 / 个人指标混排的格；不一致 = 期间改过指标或参数 → 丢弃 ✓
            if entries_sig(cell_entries_now()) != initial_entries_sig:
                return
            # 兜底：布局里取不到记录时仍按 custom keys 校验（旧测试桩 / 异常布局）
            if not record and keys != current:
                return
            if cycle:
                latest_cycles = [int(item or 0) for item in
                                 (latest.get('cycles') or [])]
                latest_cycle = (latest_cycles[cell]
                                if cell < len(latest_cycles) else 0)
                if latest_cycle and int(latest_cycle) != int(cycle):
                    return                   # 期间换了周期 → 旧结果丢弃 ✓
            if not self._info_is_active(latest_info):
                return                       # 页面已关闭 / 重建 → 不再推 ✓
            holder = {'items': list(extra)}
            _attach_indicator_params(holder, custom)
            merged = dict(payload)
            merged['items'] = base_items + list(holder.get('items') or [])
            merged['pending'] = False
            merged['symbol'] = tab_symbol
            merged['cell'] = int(cell)
            _attach_indicator_errors(merged, failed, custom)
            if cycle:
                merged['cycle'] = int(cycle)
            # ★ 本函数是 `_indicator_payload_for()` 内部调用的，拿到的 payload
            #   **还没有策略线**（策略线由 `_cell_indicator_payload()` 补）→
            #   这里不补的话，后台算完的合并补丁会把策略线清掉，主图均线和
            #   ADX 就会「轮流消失 / 出现」（用户 2026-10-30 实测 ✗）
            latest_info = self.tabs.get(tab_symbol) or {}
            group, strat_name, contracts = self._cell_strategy_group(
                latest_info, int(cell), cell_symbol)
            merged['items'] = list(group) + list(merged['items'])
            merged['strategy'] = strat_name
            merged['strategyContracts'] = contracts
            # 写回这一格的指标线缓存（去掉策略线）：否则下一拍策略补丁
            # （`_push_strategy_cells`）还会用「没有完整库指标」的旧缓存 ✗
            latest_info.setdefault('_cell_items', {})[int(cell)] = [
                item for item in merged['items']
                if not str(item.get('key') or '').startswith(
                    ('editor:', 'st:'))]
            latest_info.setdefault('_cell_pending', {})[int(cell)] = False
            latest_info.setdefault('_cell_ind_dirty', {}).pop(int(cell), None)
            self.push(merged)

        threading.Thread(target=work, daemon=True,
                         name=f'desk-cell-ind-{tab_symbol}-{cell}').start()


    def _on_local_cells(self, payload=None) -> None:
        """前端切到某个本地图表页 → 报一次「第几格 → 哪个 CSV」✓

        后端只有一份 `_local_cell_names`（活动页）。多开本地图表后，切页
        必须同步：否则策略线 / 回放补丁会按**上一页**的格号推 ✗

        `payload = {page, cells: ['pta', 'ma']}`（cells 下标 = 格号 ✓）
        """
        payload = payload or {}
        page = str(payload.get('page') or '')
        cells = payload.get('cells') or []
        mapping: dict[int, str] = {}
        if isinstance(cells, dict):
            for key, value in cells.items():
                if value:
                    mapping[int(key)] = str(value)
        else:
            for index, value in enumerate(cells):
                if value:
                    mapping[index] = str(value)
        self._local_cell_names = mapping
        pages = getattr(self, '_local_pages', None)
        if pages is None:
            pages = self._local_pages = {}
        if payload.get('closed'):
            pages.pop(page, None)
            if getattr(self, '_active_local_page', '') == page:
                self._active_local_page = ''
            # ★ 这一页关了 → 它的策略 / 指标记录一起清（不然策略管理里会
            #   留下删不掉的「幽灵」行 ✗）
            if page:
                self._invalidate_overlay_jobs(page)
                getattr(self, '_local_overlays', {}).pop(page, None)
                getattr(self, '_local_research_layers', {}).pop(page, None)
                notified = getattr(self, '_local_research_notified', {})
                if isinstance(notified, dict):
                    for item_key in list(notified):
                        if str(item_key).startswith(f'{page}:'):
                            notified.pop(item_key, None)
                self._local_indicators.pop(page, None)
                record = (getattr(self, '_local_strategies', {}) or {}).pop(
                    page, None) or {}
                getattr(self, '_local_strategy_of', {}).pop(page, None)
                label = str((record or {}).get('name') or '')
                if label and not any(
                        str((item or {}).get('name') or '') == label
                        for item in (self._local_strategies or {}).values()):
                    getattr(self, '_local_runners', {}).pop(label, None)
            return
        if page:
            pages[page] = dict(mapping)
            self._active_local_page = page
            # ★ 只是**切到已存在的页签**（前端 `activate: true`）：图表 / 指标
            #   都还在 DOM 里，只需更新活动页 / 格映射 → 不再重算重发整份
            #   指标（10000 根 × 多条线 setData 会让切页卡 3~4s ✗ 用户 2026-12-26）
            if payload.get('activate') is True:
                return
            # ★ 换布局 / 重建格子后 → 指标 + 策略线按新的「第几格 → 哪个 CSV」
            #   重推一次（以前换布局后线全没了 ✗）
            for index, name in sorted(mapping.items()):
                self.push(self._local_indicator_payload(
                    str(name), int(index), page=page))


    def _on_local_switch(self, payload=None) -> None:
        """本地图表换数据集（CSV → CSV，走 `local_kline` 补丁 ✓）

        以前前端发的是 `switch_symbol`（那是**实时行情**的路径：要连行情源
        取 K 线）→ 本地 CSV 名查不到行情 → 报「切换合约失败」
        （用户 2026-11-08 实测 ✗）。现在单独一条命令：只换这一页的数据。
        """
        payload = payload or {}
        name = str(payload.get('to') or payload.get('name') or '')
        page = str(payload.get('page') or '')
        if not name:
            return
        old = str(payload.get('from') or '')
        cell = max(0, int(payload.get('cell') or 0))
        # ★ 策略写死了合约（`get_kline('DCE.pp2609')` / `LocalDatas.x`）
        #   → 不允许换本地数据；`self.kline` / `self.klines1` 没写合约则放行 ✓
        record = (getattr(self, '_local_strategies', {}) or {}).get(page) or {}
        if record.get('path') and self.block_switch_for_pinned_strategy(
                str(record.get('path') or ''), str(record.get('name') or ''),
                name):
            return
        # 记住页面的所属关系（`_local_pages` / `_local_cell_names`）
        self._on_local_load({'name': name, 'page': page, 'cell': cell,
                             'keep_indicators': True})
        if page:
            self.push({'type': 'switch_symbol', 'from': old, 'to': name,
                       'page': page, 'local': True,
                       'name': str(payload.get('title') or '')})
        self.push_log(f'本地图表：{old or "?"} → {name}', 'info')


    def _on_local_layout(self, payload=None) -> None:
        """本地图表：按**指定数据集**组布局（左右两图 / 四图 ✓）

        `payload = {page?, symbols: ['test', 'l2609_60'], cols?, rows?}`：
        先推 `layout` 补丁让前端重建格子，再逐格 `_on_local_load` 载入对应 CSV。

        用户 2026-11-08：MCP 说「打开左右布局，格1 test、格2 l2609_60」时，
        以前只调 `set_layout`（那是**实时图表**的 tab 布局）→ 本地图表没反应 ✗。
        """
        payload = payload or {}
        symbols = [str(item) for item in (payload.get('symbols') or [])
                   if str(item)]
        if not symbols:
            self.push(_protocol.patch_toast('本地布局需要 symbols 列表',
                                            'warning'))
            return
        page = str(payload.get('page') or '') or str(
            getattr(self, '_active_local_page', '') or '')
        count = max(1, len(symbols))
        cols = int(payload.get('cols') or 0) or (2 if count >= 2 else 1)
        rows = int(payload.get('rows') or 0) or (
            2 if count >= 3 else 1)
        # 记住「第几格 → 哪个 CSV」+ 先推布局（前端会重建格子）
        pages = getattr(self, '_local_pages', None)
        if pages is None:
            pages = self._local_pages = {}
        if page:
            pages[page] = {index: name for index, name in enumerate(symbols)}
            self._active_local_page = page
        # ★ 同数据集多格只读一次 CSV / 转一次 bars，并共享同一份 bars 引用：
        #   WS 合帧层可把它们合并成 `cells` 补丁（只编码一次，见 ws.py）✓
        # ★ 必须在推 `layout` 前读完整：否则 source timestamp 会包含读 CSV 的
        #   阻塞时间，前端 client-perf 的 source-to-screen 会被拉成 5~7s ✗
        preload = {}
        try:
            mode = self._local_adjust_mode(page)
            for name in dict.fromkeys(symbols):
                try:
                    info = self.local_store().info(name)
                    bars = self.local_store().bars(name, adjust=mode)
                    frame = None
                    try:
                        frame = self.local_store().frame(name, adjust=mode)
                    except Exception:                            # noqa: BLE001
                        frame = None
                    try:
                        adjust_available = bool(
                            self.local_store().adjust_available(name))
                    except Exception:                            # noqa: BLE001
                        adjust_available = False
                    preload[(name, mode)] = {
                        'info': info, 'bars': bars, 'frame': frame,
                        'adjust_available': adjust_available,
                    }
                except Exception:                                # noqa: BLE001
                    continue
        except Exception:                                        # noqa: BLE001
            preload = {}
        patch = {'type': 'layout', 'local': True, 'symbols': symbols,
                 'count': count, 'cols': cols, 'rows': rows,
                 'key': str(payload.get('key') or '')}
        if page:
            patch['page'] = page
        self.push(patch)
        previous_preload = getattr(self, '_local_preload_cache', None)
        self._local_preload_cache = preload
        collected = []
        original_push = self.push

        def _collect(patch):
            collected.append(patch)

        try:
            self.push = _collect                     # type: ignore[method-assign]
            # 逐格载入对应数据集（保留各格已有指标 ✓；同数据集重复格
            # 只登记一次合约 / 模拟账户，避免 9 × sqlite 落盘阻塞主线程）
            seen_names: set[str] = set()
            for index, name in enumerate(symbols):
                duplicate = name in seen_names
                seen_names.add(name)
                self._on_local_load({'name': name, 'cell': index,
                                     'page': page,
                                     'keep_indicators': True,
                                     '_layout_duplicate': duplicate})
        finally:
            self.push = original_push                # type: ignore[method-assign]
            self._local_preload_cache = previous_preload
        # ★ 把所有 `local_kline` 连续先推（同 bars 引用）→ WS 合帧层可合并成
        #   一个 `cells` 补丁（bars 只编码 / 下发一次）；日志 / 指标 / 账户在后 ✓
        klines = [item for item in collected
                  if isinstance(item, dict)
                  and item.get('type') == 'local_kline']
        rest = [item for item in collected
                if not (isinstance(item, dict)
                        and item.get('type') == 'local_kline')]
        for item in klines:
            self.push(item)
        for item in rest:
            self.push(item)
        self.push_log('本地布局：' + ' / '.join(symbols)
                      + f'（{cols}x{rows}）', 'info')


    def _on_local_order(self, payload) -> None:
        payload = payload or {}
        # ★ 只有**手动**下单才拦：策略回放的成交内部也走这个入口
        #   （`auto=True` / `internal=True`）→ 拦了策略就完全无法成交 ✗
        if not (payload.get('auto') or payload.get('internal')):
            if self._block_manual_order():
                return
        name = str(payload.get('symbol') or '')
        # ★ 快期四按钮：`offset`（open / close）+ 明确方向 ✓
        close = (str(payload.get('offset') or '').lower() == 'close'
                 or bool(payload.get('close')))
        qty = payload.get('volume') or payload.get('qty') or 0
        price = payload.get('price') or 0
        try:
            price = float(price)
        except (TypeError, ValueError):
            price = 0.0
        if price <= 0:
            # ★ 价格框留空 = 对手价：回放里就是**当前那根 K 线的收盘价** ✓
            #   以前直接把 0 交给账户 → "下单参数不合法"（回放完全没法下单 ✗）
            price = float(self.local_sim()._price(name) or 0.0)
            if price <= 0:
                price = float((self._last_rows.get(name) or {})
                              .get('last') or 0.0)
        result = self.local_sim().order(
            name, str(payload.get('side') or ''), qty, price, close,
            auto=bool(payload.get('auto')))
        alert_id = payload.get('alert_id')
        if not result.get('ok'):
            error_text = f"下单失败：{result.get('error')}"
            self.push(_protocol.patch_toast(error_text, 'warning'))
            if alert_id is not None and alert_id != '':
                self.push({'type': 'alert_order_result', 'id': alert_id,
                           'symbol': name, 'ok': False,
                           'text': error_text, 'side': str(
                               payload.get('side') or ''),
                           'qty': int(qty or 0), 'price': price})
            return
        self.push(self.local_account_payload(name))
        self._push_sim_position(name, local=True)
        self._push_orders(name, local=True)
        self._push_sim_analysis()
        order_text = (
            f"本地下单：{name} {'平仓' if close else '开仓'} "
            f"{result['order']['qty']:g} @ {result['order']['price']:g}")
        self.push_log(order_text, 'success')
        if alert_id is not None and alert_id != '':
            self.push({'type': 'alert_order_result', 'id': alert_id,
                       'symbol': name, 'ok': True, 'text': order_text,
                       'side': str(payload.get('side') or ''),
                       'qty': int(result['order'].get('qty') or qty or 0),
                       'price': result['order'].get('price')})

    def _local_indicator_payload(self, name: str, cell: int = 0,
                                 errors=None, page: str = '') -> dict[str, Any]:
        """按本地 CSV 重算指标（常用 6 个 + 完整库 + 个人 ✓）"""
        from . import indicator_catalog as _cat
        from . import indicators as _ind
        from .app import _attach_indicator_params
        store = self.local_store()
        cell = max(0, int(cell or 0))
        raw_selected = self._local_items(name, cell, page)
        # 布局保存的是线条 key；先还原为目录 key 再计算，避免 `entry()` 找不到
        selected = self._base_indicator_entries(raw_selected)
        payload: dict[str, Any] = {'type': 'local_indicator', 'symbol': name,
                                   'cell': cell, 'items': []}
        # ★ 这份 CSV 只在一个本地图表页上 → 补丁带 `page`，前端就不会画到
        #   别的页面上（策略线 / 回放这种异步补丁也准 ✓）
        # ★ 调用方给了页签 id 就用它（多开 / 指标和策略页；以前只按 CSV 反查，
        #   多开时反查不到 → 补丁没 `page`，前端路由不到那一页 → 策略线不显示 ✗）
        page_id = str(page or '') or self._local_page_of(name)
        if page_id:
            payload['page'] = page_id
        strategies = getattr(self, '_local_strategies', {}) or {}
        strategy = strategies.get(self._local_state_key(name, page))
        if strategy is None:
            # 兼容老记录（按 CSV 名存的）：只有没绑定页面时才用 ✓
            legacy = strategies.get(str(name or ''))
            if isinstance(legacy, dict) and not legacy.get('page'):
                strategy = legacy
        if strategy is None:
            # ★ 同一个策略可能同时画在多个合约格（配对交易）→ 记录存在**主
            #   合约**的 key 上；这里按「哪条记录的 groups 里有这个 CSV」找 ✓
            #   ⚠ 但**不能跨页**：别的页面的策略记录不算（多开时要独立 ✗）
            current_page = str(page or '')
            for candidate in strategies.values():
                candidate = candidate or {}
                owner = str(candidate.get('page') or '')
                if owner and current_page and owner != current_page:
                    continue
                if name in (candidate.get('groups') or {}):
                    strategy = candidate
                    break
        if strategy:
            # 菜单显示**策略类名**（`editor.CMOStrategy` ✓）；
            # 「加到图表」时**策略优先**：文件里同时有 Strategy 和 BtIndicator
            # 就走策略路径（`_on_editor_add_indicator` 里的 strategies 分支 ✓）
            label = str(strategy.get('name') or 'strategy')
            payload['strategy'] = {'name': label}
            payload['strategyPath'] = str(strategy.get('path') or '')
            payload['strategyParams'] = dict(strategy.get('params') or {})
            payload['strategyParamMeta'] = dict(
                strategy.get('paramMeta') or {})
            payload['strategyContracts'] = [
                str(item) for item in (strategy.get('contracts') or [])]
            # ★ 给每条线打上 `source = 'editor:<类名>'`：
            #   删除菜单据此把**同一指标的所有线**归到一条 `editor.CMO` 上
            #   （以前没有 source，前端只能按 key 前缀猜，菜单里就成了 5 条 ✗）
            groups = strategy.get('groups') or {}
            if groups:
                lines = groups.get(name) or []
            else:
                lines = strategy.get('items') or []
            # ★ 策略合约数 < 格数时，多出来的格子**不画策略线**（用户要求 ✓）
            contracts = [str(item) for item in
                         (strategy.get('contracts') or [])]
            if contracts and cell >= len(contracts):
                lines = []
            payload['items'] = [
                {**item, 'source': f'editor:{label}',
                 'strategyOwner': label}
                for item in lines]
            strategy_lines = list(payload['items'])
        else:
            # 没策略也要**显式清掉**（前端页签标签 / 菜单据此复位 ✓）
            strategy_lines = []
            payload['strategy'] = ''
            payload['strategyContracts'] = []
        # ★ 只读叠加（可以多个；只算线、不交易 ✓）
        overlay_lines: list = []
        overlays = (getattr(self, '_local_overlays', {}) or {}).get(
            self._local_state_key(name, page)) or []
        for record in overlays:
            groups = record.get('groups') or {}
            if groups:
                lines = groups.get(name) or []
            elif str(record.get('symbol') or '') == str(name):
                lines = record.get('items') or []
            else:
                lines = []
            overlay_name = str(record.get('name') or '')
            overlay_key = str(record.get('key') or overlay_name)
            overlay_lines += [
                {**item, 'source': f'editor:{overlay_name}',
                 'strategyOwner': overlay_name,
                 'strategyOverlayKey': overlay_key}
                for item in lines]
        payload['overlays'] = [
            {'name': str(item.get('name') or ''),
             'key': str(item.get('key') or item.get('name') or ''),
             'path': str(item.get('path') or ''),
             'params': dict(item.get('params') or {}),
             'paramMeta': dict(item.get('paramMeta') or {}),
             'overlay': True}
            for item in overlays]
        # ★ 研究图层（M4）：只读快照图层（标的不匹配时 items 为空 ✓）
        research_items, research_desc = self._research_for_local_cell(
            name, cell, page, name)
        payload['researchLayers'] = research_desc
        # ★ 没有普通指标时也要带上策略线 / 只读叠加（否则「只读叠加」看不到 ✗）
        payload['items'] = list(strategy_lines) + list(overlay_lines) + \
            list(research_items)
        if not selected and not (getattr(self, '_local_plot_items', {})
                                 or {}).get((name, cell)):
            return payload
        # ★ 数据还没加载（或 CSV 被删）→ 只推策略线 / 外部线，别抛异常
        #   （以前这里 `store.frame()` 一抛整包补丁就没了 → 图上什么都没有 ✗）
        frame = None
        # ★ 本地收藏 / 自选里静态加载的在线合约 → 用缓存的在线 K 线算指标 ✓
        page_id = str(page or page_id or '')
        resampled = (getattr(self, '_local_resampled_frames', {})
                     or {}).get((page_id, cell))
        if (isinstance(resampled, dict)
                and str(resampled.get('name') or '') == str(name)
                and resampled.get('frame') is not None):
            frame = resampled['frame'].copy()
        online_frames = getattr(self, '_local_online_frames', None) or {}
        live = online_frames.get((page_id, cell))
        # ★ 「指标和策略」页换成在线合约时，数据不在本地 CSV 里 →
        #   用后端缓存的 K 线（`tv_live` 存进来的 ✓）
        if live is None:
            live = (getattr(self, '_tv_frames', {}) or {}).get(
                self._local_state_key(name, page))
        if frame is None and live is not None:
            frame = live
        if frame is None:
            try:
                frame = store.frame(
                    name, adjust=self._local_adjust_mode(
                        page_id or page or self._local_page_of(name)))
            except Exception:                                # noqa: BLE001
                frame = None
        if frame is None or len(frame) == 0:
            return payload
        known = _ind.known_keys()

        def _sel_base(item) -> str:
            return _indicator_split(str(item.get('key') or ''))[0]

        builtin = [item for item in selected
                   if _sel_base(item).upper() in known]
        personal = [item for item in selected
                    if _sel_base(item).startswith('pi:')]
        custom = [item for item in selected
                  if _sel_base(item).upper() not in known
                  and not _sel_base(item).startswith('pi:')]
        local_frame_key = f'local:{page_id or name}:{cell}:{name}'
        try:
            base = self._compute_builtin(
                name, frame, builtin, limit=max(1, len(frame)),
                errors=errors, frame_key=local_frame_key,
                owner=str(page_id or f'local:{name}'), cycle=0)
            items = list(base.get('items') or [])
        except Exception as error:                               # noqa: BLE001
            items = []
            self.push_log(f'本图指标计算失败：{error!r}', 'error')
        items += self._compute_personal(
            frame, personal, errors, frame_key=local_frame_key,
            symbol=str(name or ''), cycle=60)
        # ★ 只用**这一格**的策略线（以前这里又把整条策略的全部线加一遍 →
        #   l2609_60 的均线跑到 pp2609_60 图上，重复出现 ✗）
        if overlay_lines:
            items = list(overlay_lines) + items
        if strategy_lines:
            items = list(strategy_lines) + items
        # ★ 外部脚本（btplot / Gui.Desk）给的**算好的**指标线 ✓
        plot_items = (getattr(self, '_local_plot_items', {}) or {}).get(
            (name, cell)) or []
        if plot_items:
            items = list(plot_items) + items
        if custom:
            try:
                extra = self._catalog_compute_shared(
                    frame, custom, symbol=str(name or ''), cycle=0,
                    owner=str(page_id or f'local:{name}'),
                    limit=max(1, len(frame)), errors=errors)
                _attach_indicator_params({'items': extra}, custom)
                items += extra
            except Exception as error:                           # noqa: BLE001
                self.push_log(f'本图完整库指标计算失败：{error!r}', 'error')
        if research_items:
            items = list(items) + list(research_items)
        payload['items'] = items
        payload['researchLayers'] = research_desc
        _attach_indicator_params(payload, self._with_saved_params(selected))
        _attach_indicator_errors(payload, errors,
                                 self._with_saved_params(selected))
        _apply_overlay_override(payload, raw_selected + selected)
        _apply_indicator_styles(payload, raw_selected + selected)
        return payload


    def _on_local_active(self, payload=None) -> None:
        """多布局：点哪一格 → **交易面板 / 商品搜索**切到那一格的合约 ✓

        `payload = {cell, symbol, name}`：
        * 记住 `last_symbol`（下单 / 搜索默认用的合约）；
        * 把该合约的模拟账户推给前端 → 交易面板显示它的持仓 / 可买手数；
        * 顺手把持仓线也刷一次 ✓
        """
        payload = payload or {}
        name = str(payload.get('name') or payload.get('symbol') or '')
        if not name:
            return
        self.last_symbol = name
        try:
            payload_out = self.local_sim().payload(name)
            # ★ 带上 `symbol` / `最新价` / `active` → 前端交易面板的**搜索框**
            #   与**价格框**一起切到这个合约（用户要求 ✓）
            payload_out['type'] = 'local_account'   # ← 没 type 前端直接丢弃 ✗
            payload_out['symbol'] = name
            payload_out['active'] = True
            price_now = float(self.local_sim()._price(name) or 0.0)
            if price_now > 0:
                payload_out['last_price'] = price_now
            self.push(payload_out)
            self._push_sim_position(name, local=True)
            # 鼠标每点一次图表都会触发；日志会刷屏，按用户要求注释 ✓
            # self.push_log(f'当前交易合约：{name}', 'info')
        except Exception as error:                               # noqa: BLE001
            self.push_log(f'切换交易合约失败：{error!r}', 'warning')


    def _on_local_remove_indicator(self, payload) -> None:
        name = str((payload or {}).get('symbol') or '')
        key = str((payload or {}).get('key') or '')
        if not name:
            return
        key_text = str(payload.get('key') or '')
        cell_now = max(0, int(payload.get('cell') or 0))
        page_now = str(payload.get('page') or '')
        if key_text.startswith(('rl:', 'research:')):
            parts = key_text.split(':')
            snapshot_id = parts[1] if len(parts) >= 2 else ''
            if not self._drop_local_research_entry(
                    name, cell_now, page_now, snapshot_id):
                self._drop_local_research_entry(name, cell_now, page_now)
            self.push(self._local_indicator_payload(
                name, cell_now, page=page_now))
            self.push_log(f'已移除研究图层：{key_text}', 'info')
            return
        if key_text.upper() in ('*', 'ALL'):
            self._drop_local_research_entry(name, cell_now, page_now)
        # ★ 「🗑」菜单里那条「策略 · xxx（删除）」= 只删策略（指标保留 ✓）
        #   等效于「策略管理」里的删除按钮
        if str((payload or {}).get('kind') or '') == 'overlay':
            # 「只读叠加」：按名字删（`key` = 叠加名 ✓）
            self._remove_local_overlay(
                str((payload or {}).get('key') or ''),
                str((payload or {}).get('page') or ''))
            return
        if str((payload or {}).get('kind') or '') == 'strategy':
            # ★ 记录是按**页签 id** 存的 → 先按 page 找（其次才是 CSV 名）✓
            target = str((payload or {}).get('page') or '') or name
            if self._remove_local_strategy(target):
                self.push_log(f'已删除本地图表策略：{target}', 'info')
            self.push(self._local_indicator_payload(
                name, int((payload or {}).get('cell') or 0),
                page=str((payload or {}).get('page') or '')))
            return
        # ★ 「加到图表」的策略线（`_local_strategies`）也要能删：
        #   以前只从 `local_store` 里删指标 → payload 又把策略线加回来，
        #   删完立刻"复活"（用户实测 ✗）
        # ★ 「删除全部指标」（工具栏）默认**不动策略**；
        #   右键「删除指标策略」才连策略一起删（前端传 `strategy: true`）✓
        all_strategy = bool((payload or {}).get('strategy'))
        state_key = self._local_state_key(
            name, str((payload or {}).get('page') or ''))
        strategy = (getattr(self, '_local_strategies', {})
                    or {}).get(state_key)
        if strategy and key.upper() in ('*', 'ALL') and not all_strategy:
            strategy = None
        # ★ 菜单给的是**策略级** key（`editor:CMOStrategy`），而每条线的 key 是
        #   `editor:cmo:line:0` → 直接比对策略名，命中就整条删掉 ✓
        drop_strategy = False
        if strategy and key.startswith('editor:'):
            name_only = key.split(':', 1)[1]
            if name_only and name_only == str(strategy.get('name') or ''):
                drop_strategy = True
        if strategy:
            items = list(strategy.get('items') or [])
            if key.upper() in ('*', 'ALL'):
                kept = []
            else:
                # 菜单只会给出「指标」这一级（`editor:cmo` / `pi:xxx`），
                # 而每条线的 key 更长（`editor:cmo:line:1`）→ **前缀匹配** ✓
                def _same(item) -> bool:
                    item_key = str(item.get('key') or '')
                    return (item_key == key or item_key.startswith(key + ':')          # noqa: PIE810
                            or item_key.startswith(key))
                kept = [item for item in items if not _same(item)]
            if drop_strategy:
                kept = []
            if (drop_strategy
                    or (all_strategy and key.upper() in ('*', 'ALL'))):
                # ★ 同一策略可能同时挂在多个合约格（配对交易）→ 全部删掉 ✓
                self._remove_local_strategy(name)
                self.push_log(f'已从本地图表删除策略：{key}', 'info')
            elif len(kept) != len(items):
                if kept:
                    strategy['items'] = kept
                else:
                    self._local_strategies.pop(state_key, None)
                    # ★ 策略整条删掉 → 停止它的回放下单（不然删了还在交易 ✗）
                    strategy_label = str(strategy.get('name') or '')
                    if strategy_label:
                        getattr(self, '_local_runners', {}).pop(
                            strategy_label, None)
                        self._local_strategy_of.pop(state_key, None)
                self.push_log(f'已从本地图表删除：{key}', 'info')
        cell = max(0, int((payload or {}).get('cell') or 0))
        page = str((payload or {}).get('page') or '')
        if key.upper() in ('*', 'ALL'):
            selected: list = []
        else:
            selected = [item for item in self._local_items(name, cell, page)
                        if not _same_indicator_key(item.get('key'), key)]
        self._local_set_items(name, cell, selected, page)
        self.push(self._local_indicator_payload(name, cell, page=page))

    def _on_local_load(self, payload) -> None:
        payload = payload or {}
        name = str(payload.get('name') or '')
        if not name:
            return
        page = str(payload.get('page')
                   or getattr(self, '_active_local_page', '') or '')
        mode = self._local_adjust_mode(page)
        duplicate = bool(payload.get('_layout_duplicate'))
        preload = getattr(self, '_local_preload_cache', None)
        cached = (preload.get((name, mode))
                  if isinstance(preload, dict) else None)
        try:
            if isinstance(cached, dict):
                info = dict(cached.get('info') or {})
                bars = cached.get('bars') or []
            else:
                info = self.local_store().info(name)
                bars = self.local_store().bars(name, adjust=mode)
        except Exception as error:                               # noqa: BLE001
            message = f'加载本地数据失败：{error}'
            self.push(_protocol.patch_toast(message, 'error'))
            self.push({'type': 'market_status', 'local': True,
                       'page': page, 'symbol': name, 'status': 'failed',
                       'reason': message, 'remedy': '检查本地文件后点重试',
                       'retry': True})
            return
        if not bars:
            message = f'{name} 没有可用的 K 线'
            self.push(_protocol.patch_toast(message, 'warning'))
            self.push({'type': 'market_status', 'local': True,
                       'page': page, 'symbol': name, 'status': 'failed',
                       'reason': message, 'remedy': '检查本地 CSV 后点重试',
                       'retry': True})
            return
        last = bars[-1]
        decimals = 2
        price_tick = 0.0
        volume_multiple = 1.0
        frame = None
        try:
            frame = cached.get('frame') if isinstance(cached, dict) else None
            if frame is None:
                frame = self.local_store().frame(name, adjust=mode)
            # ★ CSV 里带 `price_tick` 就用它（转 KLine 时一般会自动带，
            #   股票默认 0.01 ✓）；没有才按小数位推 ✓
            price_tick = float(frame['price_tick'].iloc[0])
            decimals = _decimals_from_tick(price_tick)
            try:
                volume_multiple = float(frame['volume_multiple'].iloc[0])
            except Exception:                                    # noqa: BLE001
                volume_multiple = 1.0
        except Exception:                                        # noqa: BLE001
            price_tick = 0.0
        if price_tick <= 0:
            price_tick = 10 ** -max(0, int(decimals))
        # ★ 期货本地模拟账户必须乘合约乘数；否则 pp/l 的盈亏会少 5 倍 ✗
        # ★ `alias=info['symbol']`：CSV 名（`l2609_60`）和真实合约
        #   （`DCE.l2609`）指向**同一份持仓 / 规格** ✓
        # ★ 同一布局里同数据集多格（9 格同 CSV）：合约登记 / 价格 / 持仓线
        #   只做一次（每次 set_contract 都会 sqlite 落盘 ~10ms × 9）✓
        if not duplicate:
            self.local_sim().set_contract(name, volume_multiple, decimals,
                                          price_tick=price_tick, source='desk',
                                          alias=info.get('symbol'))
        try:
            cache = getattr(self, '_decimals_cache', None)
            if cache is None:
                cache = self._decimals_cache = {}
            cache[name] = int(decimals)
        except Exception:                                        # noqa: BLE001
            ...
        if not duplicate:
            self.local_sim().set_price(name, float(last.get('close') or 0),
                                       decimals)
            self._push_sim_position(name, local=True)   # 本地持仓线 ✓
        cell = int(payload.get('cell') or 0)
        # ★ 这一格切回本地 CSV → 丢掉之前静态加载的在线 K 线缓存 ✓
        online_frames = getattr(self, '_local_online_frames', None)
        if isinstance(online_frames, dict):
            online_frames.pop((str(page or ''), cell), None)
        # ★ 重新加载 CSV = 回到数据文件的原始周期 → 丢掉重采样缓存 ✓
        resampled = getattr(self, '_local_resampled_frames', None)
        if isinstance(resampled, dict):
            resampled.pop((str(page or ''), cell), None)
        # ★ 发起加载的**本地图表页**（多开时按 CSV 名找不到它：这页还没加载过
        #   这份数据 ✗）→ 补丁带上 `page`，前端按页签路由 ✓
        # ★ 没带 `page` 的加载（自动布局 / 策略）→ 发给**当前活动**的本地页
        #   （`local_cells` 记下来的）✓
        # ★ 记住「第几格 → 哪个 CSV」，策略多合约时要把指标落到对的格 ✓
        if not hasattr(self, '_local_cell_names'):
            self._local_cell_names = {}
        # ★ 这一格原来加载的是哪份数据（换数据时要把指标带过去 → 先取再覆盖 ✓）
        prev_name = str((getattr(self, '_local_pages', {}) or {})
                        .get(page, {}).get(cell) or '') if page else ''
        switching = bool(prev_name and prev_name != name)
        # ★ 这一页的策略**固定了合约** → 换数据直接拦下并提醒（用户 2026-11-27）
        if switching:
            record = (getattr(self, '_local_strategies', {}) or {}).get(
                page) or {}
            if record.get('path') and self.block_switch_for_pinned_strategy(
                    str(record.get('path') or ''),
                    str(record.get('name') or ''), name):
                return
        self._local_cell_names[cell] = name
        if page:
            pages = getattr(self, '_local_pages', None)
            if pages is None:
                pages = self._local_pages = {}
            pages.setdefault(page, {})[cell] = name
        if switching:
            state_key = self._local_state_key(name, page)
            bucket = (getattr(self, '_local_research_layers', {}) or {}).get(
                state_key)
            entry = bucket.get(cell) if isinstance(bucket, dict) else None
            if isinstance(entry, dict):
                self._notify_research_mismatch(
                    entry, name, notify_key=f'{state_key}:{cell}')
        if isinstance(cached, dict) and 'adjust_available' in cached:
            adjust_available = bool(cached.get('adjust_available'))
        else:
            adjust_available = False
            try:
                adjust_available = bool(
                    self.local_store().adjust_available(name))
            except Exception:                                    # noqa: BLE001
                adjust_available = False
        try:
            local_quality = _data_quality.quality_for(
                info.get('symbol') or name, info=info, frame=frame,
                bars=bars, local=True, source='local')
        except Exception:                                        # noqa: BLE001
            local_quality = {}
        try:
            data_tz = ('UTC' if self.local_store().time_is_numeric(name)
                       else 'wall')
        except Exception:                                    # noqa: BLE001
            data_tz = 'UTC'
        patch = {'type': 'local_kline', 'name': name,
                 'symbol': info.get('symbol') or name,
                 'duration': int(info.get('duration') or 60),
                 'data_timezone': data_tz,
                 'base_duration': int(info.get('duration') or 60),
                 'decimals': decimals,
                 'price_tick': price_tick,
                 'volume_multiple': volume_multiple,
                 'bars': bars,
                 'adjust': mode,
                 'adjust_available': adjust_available,
                 'cell': cell}
        if local_quality:
            patch['data_quality'] = local_quality
        if page:
            patch['page'] = page
        self.push(patch)
        # ★ A8 前半：本地数据加载成功 → 清掉失败 / 加载中状态条 ✓
        status_payload = {'type': 'market_status', 'local': True,
                          'page': page,
                          'symbol': info.get('symbol') or name,
                          'status': 'live', 'reason': '', 'remedy': '',
                          'retry': False}
        if local_quality:
            status_payload['data_quality'] = local_quality
            status_payload['source'] = 'local'
        self.push(status_payload)
        # ★ 加载数据 = **只要 K 线**（用户 2026-10-30 要求）：
        #   重新打开本地数据时不要再把上次加过的指标带出来 ✗
        #   指标 / 策略要单独「加到图表」或用指标模板 ✓
        # ⚠ 但**自动布局**（加策略时把合约装进格子）不能清：
        #   用户先加的指标会凭空消失（2026-11-02 用户实测 ✗）
        if not bool((payload or {}).get('keep_indicators')):
            # ★ 换数据保留**指标**（key + 参数），按新 CSV 重算：
            #   以前这里一律清空 → 换个合约指标就没了，还得重新加 ✗
            #   （用户 2026-11-27：应当"先删旧的、再按新数据重新加载指标/策略"）
            carry = []
            if prev_name and prev_name != name:
                carry = self._local_items(prev_name, cell, page)
                if not carry and page:
                    carry = self._local_items(prev_name, cell, '')
            self._local_set_items(name, cell, carry, page)
            if carry:
                self.push_log(
                    f'换数据：已按 {name} 重新加载 {len(carry)} 个指标', 'info')
        elif prev_name and prev_name != name:
            # ★ 切换合约（keep_indicators）也兜底一次：若换名前按旧名存过
            #   指标、而新名/页还空着，把旧参数搬过来按新数据重算 ✓
            existing = self._local_items(name, cell, page)
            if not existing:
                carry = self._local_items(prev_name, cell, page)
                if not carry and page:
                    carry = self._local_items(prev_name, cell, '')
                if carry:
                    self._local_set_items(name, cell, carry, page)
        # ★ 换本地数据 / 打开本地数据：指标重算（个人脚本 / 完整库 / worker）
        #   可能很慢；从前端命令进来的 `local_load` / `local_switch` 放后台线程，
        #   否则 Qt 主线程被 `_local_indicator_payload` 卡住 → 界面直接假死 ✗
        #   （用户 2026-12-28 实测：切换本地数据时界面卡死）
        #   测试 / 内部调用仍同步（pytest 里 `PYTEST_CURRENT_TEST` 存在）。
        background = (
            str(getattr(self, '_in_command', '') or '') in (
                'local_load', 'local_switch', 'editor_add_indicator')
            and not os.environ.get('PYTEST_CURRENT_TEST'))
        if background:
            try:
                import threading as _threading

                def _push_local_indicators(_name=name, _cell=cell,
                                           _page=page) -> None:
                    try:
                        pages = getattr(self, '_local_pages', {}) or {}
                        if _page and _page in pages:
                            now = str((pages.get(_page) or {}).get(_cell) or '')
                        else:
                            now = str((getattr(self, '_local_cell_names', {})
                                       or {}).get(_cell) or '')
                        if now and now != _name:
                            return          # 期间又换数据了 → 旧结果作废 ✓
                        payload_out = self._local_indicator_payload(
                            _name, _cell, page=_page)
                        if _page:
                            payload_out['page'] = _page
                        self.push(payload_out)
                    except Exception as error:                   # noqa: BLE001
                        self.push_log(
                            f'本地指标后台计算失败（{_name}）：{error!r}',
                            'warning')

                _threading.Thread(target=_push_local_indicators,
                                  name=f'local-ind-{name}-{cell}',
                                  daemon=True).start()
            except Exception:                                    # noqa: BLE001
                payload_out = self._local_indicator_payload(
                    name, cell, page=page)
                if page:
                    payload_out['page'] = page
                self.push(payload_out)
        else:
            payload_out = self._local_indicator_payload(name, cell, page=page)
            if page:
                payload_out['page'] = page
            self.push(payload_out)
        # ★ 换数据（同一格换成另一份 CSV）→ 策略按新数据**重新加载** ✓
        #   没固定合约才会走到这里（固定了上面已经拦掉了）
        if switching and page:
            record = (getattr(self, '_local_strategies', {}) or {}).get(
                page) or {}
            path = str(record.get('path') or '')
            if path and os.path.isfile(path):
                try:
                    self.push_log(
                        f'换数据：正在按 {name} 重新加载策略 '
                        f'{record.get("name") or os.path.basename(path)}…',
                        'info')
                    self._on_editor_add_indicator({
                        'path': path, 'symbol': name, 'cell': cell,
                        'local': True, 'page': page,
                        'strategy': str(record.get('name') or ''),
                    })
                except Exception as error:                       # noqa: BLE001
                    self.push_log(
                        f'换数据后重新加载策略失败：{error!r}', 'warning')
        if not duplicate:
            self.push(self.local_account_payload(name))
        # ★ 切换 CSV 后：本页已有的只读叠加按新数据重算（不跑 next）✓
        if page and (getattr(self, '_local_overlays', None) or {}).get(page):
            try:
                self._refresh_local_overlays(page)
            except Exception as error:                       # noqa: BLE001
                self.push_log(f'只读叠加刷新失败：{error!r}', 'warning')
        self.push_log(f'本地图表：{name}（{len(bars)} 根）', 'info')


    def _on_local_load_symbol(self, payload=None) -> None:
        """本地图表自选 / 本地收藏点击在线合约 → 静态取 K 线（不实时更新）✓

        按「本地收藏设置」的周期 / 长度（默认 60 秒 × 10000 根）从行情源取
        一次数据，只推这一次 `local_kline`，之后不跟进实时更新。
        """
        payload = payload or {}
        symbol = str(payload.get('symbol') or '').strip()
        if not symbol:
            return
        page = str(payload.get('page')
                   or getattr(self, '_active_local_page', '') or '')
        try:
            cell = max(0, int(payload.get('cell') or 0))
        except (TypeError, ValueError):
            cell = 0
        try:
            cycle = int(round(float(payload.get('cycle') or 60)))
        except (TypeError, ValueError):
            cycle = 60
        if cycle <= 0:
            cycle = 60
        try:
            length = int(round(float(payload.get('length') or 10000)))
        except (TypeError, ValueError):
            length = 10000
        length = max(1, min(30000, length if length > 0 else 10000))
        # ★ 这一页挂了固定合约的策略 → 不允许换数据（和 tv_live / local_switch 一致）
        record = (getattr(self, '_local_strategies', {}) or {}).get(page) or {}
        if record.get('path') and self.block_switch_for_pinned_strategy(
                str(record.get('path') or ''), str(record.get('name') or ''),
                symbol):
            return
        # ★ 切换合约：把这一格已有的指标参数带过来（不是旧数值，是新数据重算）✓
        prev_name = str((getattr(self, '_local_pages', {}) or {})
                        .get(page, {}).get(cell) or '') if page else ''
        if prev_name and prev_name != symbol:
            existing = self._local_items(symbol, cell, page)
            if not existing:
                carry = self._local_items(prev_name, cell, page)
                if not carry and page:
                    carry = self._local_items(prev_name, cell, '')
                if carry:
                    self._local_set_items(symbol, cell, carry, page)
        feed = pick_feed(getattr(self, 'feeds', {}) or {}, symbol)
        available = bool(feed is not None and getattr(
            feed, 'available', lambda: False)())
        if not available:
            message = f'未连接 {symbol} 的行情数据源，无法加载静态数据'
            self.push(_protocol.patch_toast(message, 'warning'))
            self.push_log(f'本地图表：{message}', 'warning')
            self.push({'type': 'market_status', 'local': True,
                       'page': page, 'symbol': symbol, 'status': 'failed',
                       'reason': message,
                       'remedy': '登录对应行情源后点重试', 'retry': True})
            return
        # ★ B2：真实取数走 guarded_fetch（单序列单源 + 付费源确认）✓
        source = str(getattr(feed, 'channel', '')
                     or getattr(feed, 'kind', '') or 'futures').strip().lower()
        allow_mix = bool(payload.get('allow_mix'))
        plan = {
            'name': symbol, 'dataset': symbol, 'source': source,
            'symbols': [symbol], 'kind': 'bars',
            'bars': length, 'period_seconds': cycle, 'period': cycle,
            'allow_mix': allow_mix,
        }
        if payload.get('confirm_paid'):
            plan['confirm_paid'] = True

        def _fetch_frame(_plan):
            # ★ 天勤 `get_kline_serial` 刚建好时给的是一张**定长占位表**
            #   （`datetime = 0` / OHLC 空）→ 必须等它填好再取。
            #   以前不等 → 推了一张全 0 时间戳的占位表 → 图上只剩一根 K 线、
            #   时间轴 1970（用户 2026-12-26 实测 ✗）
            def _loader():
                frame = None
                deadline = time.monotonic() + ONLINE_READY_SECONDS
                while True:
                    try:
                        frame = feed.klines(symbol, cycle, length)
                    except Exception:                            # noqa: BLE001
                        frame = None
                    if _protocol.valid_bars(frame) > 0:
                        return frame
                    if time.monotonic() >= deadline:
                        return frame
                    time.sleep(0.2)

            # ★ 这一格换合约 → 先把**旧合约**的静态窗口放掉（owner 按格唯一）✓
            #   否则每换一次合约就多一份 10000 行 DataFrame 常驻（用户 2026-12-26）
            owner = f'{page or "local"}#{cell}:local-online'
            try:
                self.feed_windows().release_owner(owner)
            except Exception:                                    # noqa: BLE001
                ...
            # ★ A4：同一 (symbol, cycle, length) 多页/多格共享静态行情窗口 ✓
            frame = self._window_klines(
                feed, symbol, cycle, length,
                owner=owner, window='local-online', loader=_loader)
            if frame is None or len(frame) == 0:
                raise RuntimeError(f'{symbol} 没有可用的 K 线')
            return frame

        try:
            hub = self.datahub_view()
            result = (hub.guarded_fetch(plan, _fetch_frame)
                      if hub is not None
                      else {'ok': True, 'status': 'done',
                            'result': _fetch_frame(plan)})
        except Exception as error:                               # noqa: BLE001
            result = {'ok': False, 'status': 'error',
                      'error': f'{type(error).__name__}: {error}'}
        if not result.get('ok'):
            status = str(result.get('status') or '')
            if status == 'source_conflict':
                message = ('换源被拒绝：'
                           f'{result.get("reason") or "单序列单源约束"}')
            elif status == 'confirm_required':
                estimate = result.get('estimate') or {}
                message = (f'{source} 需付费确认：约 '
                           f'{estimate.get("estimated_rows")} 行 / '
                           f'{estimate.get("estimated_cost")} '
                           f'{estimate.get("currency")}')
            else:
                message = ('在线取数失败：'
                           f'{result.get("error") or result.get("reason") or "未知错误"}')
            self.push(_protocol.patch_toast(message, 'error'))
            self.push_log(f'本地图表：{message}',
                          'warning' if status != 'error' else 'error')
            remedy = ('检查数据源后点重试' if status == 'error' else
                      ('允许混合来源后重试' if status == 'source_conflict' else
                       '确认付费（confirm_paid）后重试'))
            self.push({'type': 'market_status', 'local': True,
                       'page': page, 'symbol': symbol, 'status': 'failed',
                       'reason': message, 'remedy': remedy,
                       'retry': True})
            return
        frame = result.get('result')
        if isinstance(frame, dict) and 'frame' in frame:
            frame = frame.get('frame')
        if frame is None or len(frame) == 0:
            message = f'{symbol} 没有可用的 K 线'
            self.push(_protocol.patch_toast(message, 'warning'))
            self.push({'type': 'market_status', 'local': True,
                       'page': page, 'symbol': symbol, 'status': 'failed',
                       'reason': message, 'remedy': '换个周期或稍后重试',
                       'retry': True})
            return
        try:
            hub = self.datahub_view()
            if hub is not None and source:
                hub.register_dataset(symbol, source, allow_mix=allow_mix)
        except Exception:                                        # noqa: BLE001
            ...
        # ★ 别和行情泵抢 tqsdk serial 的 numpy 数组（用户 2026-12-26 闪退）：
        #   `feed.klines()` 给的 frame 是 serial 的**浅拷贝**（`shift_timezone`
        #   只是 `assign` 了新 datetime 列），OHLC 那几列和 `serial["df"]` 同一块
        #   内存；后台泵线程在 `wait_update` 里原地改写它们 →
        #   这边（界面线程）同时读就会 access violation（fatal.log 崩在
        #   `tqsdk/api.py::_process_serial_extra_array`）✗
        #   → ① 转 bars / 拷贝都在 tqsdk 的 `api_lock` 里做（和行情泵互斥）
        #     ② 之后只用**独立副本**（不再引用 serial 的数组）✓
        frame = _own_frame(frame, feed)
        bars = _protocol.bars_from_frame(frame)
        if not bars:
            # ★ 占位行（预热中 / 无成交）全被滤掉 → 当失败处理 ✓
            #   以前照样推 `bars: []` 还弹「已加载静态数据」→ 图上什么都没有 ✗
            message = (f'{symbol} 的 K 线还没就绪'
                       f'（行情源还在预热占位数据）→ 稍后重试')
            self.push(_protocol.patch_toast(message, 'warning'))
            self.push_log(f'本地图表：{message}', 'warning')
            self.push({'type': 'market_status', 'local': True,
                       'page': page, 'symbol': symbol, 'status': 'failed',
                       'reason': message, 'remedy': '稍后点重试', 'retry': True})
            return
        # 静态数据只缓存这一格的一份，不参与任何实时推送 ✓
        frames = getattr(self, '_local_online_frames', None)
        if frames is None:
            frames = self._local_online_frames = {}
        frames[(page, cell)] = frame
        if not hasattr(self, '_local_cell_names'):
            self._local_cell_names = {}
        self._local_cell_names[cell] = symbol
        if page:
            pages = getattr(self, '_local_pages', None)
            if pages is None:
                pages = self._local_pages = {}
            pages.setdefault(page, {})[cell] = symbol
        try:
            decimals = int(self.decimals_of(symbol, 2))
        except Exception:                                        # noqa: BLE001
            decimals = 2
        try:
            price_tick = float(self.local_price_tick(symbol) or 0.0)
        except Exception:                                        # noqa: BLE001
            price_tick = 0.0
        if price_tick <= 0:
            price_tick = 10 ** -max(0, decimals)
        try:
            static_quality = _data_quality.quality_for(
                symbol, info={'cycle': cycle, 'history_only': True},
                frame=frame, bars=bars, local=False, source=source,
                feed=feed)
        except Exception:                                        # noqa: BLE001
            static_quality = {}
        patch = {
            'type': 'local_kline', 'name': symbol, 'symbol': symbol,
            'duration': cycle, 'base_duration': cycle,
            'decimals': decimals,
            'price_tick': price_tick, 'volume_multiple': 1.0,
            'bars': bars, 'cell': cell, 'adjust': 'none',
            'adjust_available': False, 'online': True, 'static': True,
        }
        if static_quality:
            patch['data_quality'] = static_quality
        if page:
            patch['page'] = page
        self.push(patch)
        status_payload = {'type': 'market_status', 'local': True,
                          'page': page, 'symbol': symbol, 'status': 'live',
                          'reason': '', 'remedy': '', 'retry': False}
        if static_quality:
            status_payload['data_quality'] = static_quality
            status_payload['source'] = source
        self.push(status_payload)
        try:
            out = self._local_indicator_payload(symbol, cell, page=page)
            if page:
                out['page'] = page
            self.push(out)
        except Exception as error:                               # noqa: BLE001
            self.push_log(f'重新计算指标失败：{error!r}', 'warning')
        self.push_log(
            f'本地图表：静态加载在线合约 {symbol}'
            f'（{len(bars)} 根 · {cycle}s × {length}）', 'info')
        self.push(_protocol.patch_toast(
            f'已加载静态数据：{symbol}（{cycle}秒 × {length} 根）',
            'success'))


    def _on_local_add_indicator(self, payload) -> bool:
        """本地图表加指标；**返回是否真的加上**（失败已回滚 + 弹窗）✓"""
        name = str((payload or {}).get('symbol') or '')
        key = str((payload or {}).get('key') or '')
        if not name or not key:
            return False
        # ★ A5：本地图表加个人指标前同样先预检（失败不改动本格指标 ✓）
        if key.startswith('pi:'):
            pre = self._preflight_personal_key(key, kind='indicator')
            if not pre.get('ok'):
                where = (f'（第 {pre.get("line")} 行）'
                         if pre.get('line') else '')
                message = (f'指标加不上图：{key.split(":")[0]} 预检未通过：'
                           f'{pre.get("error") or "脚本无效"}{where}')
                self.push_log(message, 'error')
                self.push(_protocol.patch_toast(
                    f'指标加不上图：{key.split(":")[0]}', 'error',
                    detail=str(message)[:300]))
                return False
        cell = max(0, int((payload or {}).get('cell') or 0))
        page = str((payload or {}).get('page') or '')
        # ★ 按「页 + 格」读写：多布局里格 1 / 格 2 是两份独立指标；
        #   多开本地图表时，两份副本加载同一份 CSV 也各存各的 ✓
        #   （以前按 CSV 名存 → 页面之间会串 ✗）
        # 旧布局存的是 `pta_adx:adxx` 线条 key；添加时统一成基础 key，
        # 避免同一指标出现“线条 key + 基础 key”两份。
        selected = list(self._base_indicator_entries(
            self._local_items(name, cell, page)))
        # ★ 参数记忆（本地图表同样适用 ✓ 用户 2026-11-19）：
        #   没传的参数用上次保存的；传了就记住这次的
        passed = _as_params((payload or {}).get('params'))
        merged_params = {**self.saved_indicator_params(key), **passed}
        if passed:
            self.remember_indicator_params(key, passed)
        # ★ 设置页「应用」= 更新这一条实例；指标菜单添加 = 永远新实例
        if (payload or {}).get('update'):
            selected, _found = _update_indicator_entry(
                selected, key, merged_params,
                str(payload.get('instance') or payload.get('key') or ''),
                payload.get('overlay'))
            if not _found:
                selected = _merge_indicator_entry(
                    selected, key, merged_params, payload.get('overlay'))
        else:
            selected = _merge_indicator_entry(
                selected, key, merged_params, (payload or {}).get('overlay'))
        self._local_set_items(name, cell, selected, page)

        # ★ 算不出来（脚本报错 / 数据不够 / 参数非法）→ **不加载上图表**：
        #   撤掉刚加的那条 + 弹窗提醒（用户要求 ✓）
        # ★ 用户 2026-12-26：这一步 = 10k 根 × 多条线的重算（实测 **2.3s**）→
        #   从前端命令（`local_add_indicator`）进来时丢**后台线程**；
        #   内部调用 / 单测（`_in_command` 不是这条 / pytest）仍然同步返回 bool ✓
        def compute() -> bool:
            errors: dict[str, str] = {}
            payload_out = self._local_indicator_payload(
                name, cell, errors=errors, page=page)
            reason = errors.get(key) or errors.get(str(key).upper())
            if reason:
                reverted = [item for item in selected
                            if str(item.get('key')) != key]
                self._local_set_items(name, cell, reverted, page)
                self.push_log(f'指标 {key.split(":")[0]} 加不上图：{reason}',
                              'error')
                self.push(_protocol.patch_toast(
                    f'指标加不上图：{key.split(":")[0]}', 'error',
                    detail=str(reason)[:300]))
                reverted_payload = self._local_indicator_payload(
                    name, cell, page=page)
                if page:
                    reverted_payload['page'] = page
                self.push(reverted_payload)
                return False
            if page:
                payload_out['page'] = page
            self.push(payload_out)
            return True

        background = (
            str(getattr(self, '_in_command', '') or '') in (
                'local_add_indicator', 'editor_add_indicator')
            and not os.environ.get('PYTEST_CURRENT_TEST'))
        if background:
            try:
                threading.Thread(target=compute, name=f'local-ind-{name}',
                                 daemon=True).start()
                return True
            except Exception:                                    # noqa: BLE001
                ...
        return compute()

    def _local_strategy_replay_step(self, symbol: str, price=None,
                                    time_value=None, index=None,
                                    advance=True, reset=False) -> None:
        """本地回放：把策略推进到**当前回放那一根**，并在多合约上成交 ✓

        * 不再用「自己数了几步」当进度（那会和图表脱节：seek 到 30% 时
          策略还在第 1 根 ✗）；现在按前端传来的 `index` 对齐；
        * `reset=True`（进入回放 / 换时间段）→ 策略内部账户归零，历史
          `orders` / `targets` 丢弃，**不产生任何成交**；
        * 只有 `advance=True`（播放 / 前进一根）才运行 `next()`；
        * `set_target_size` 按**目标手数**和本地账户净仓的差额成交，
          成交价用**下单那根 K 线**的收盘价 ✓
        """
        stores = getattr(self, '_local_runners', None) or {}
        if not stores:
            return
        sim = self.local_sim()
        for info in stores.values():
            runner = info.get('runner')
            if runner is None:
                continue
            frames = info.get('frames') or []
            if not frames:
                continue
            target = self._runner_bar_index(info, symbol, index, time_value)
            if target is None:
                continue
            if reset or info.get('replay_index') is None:
                # ★ 进入回放只对齐，不交易（用户要求：点回放不能成交 ✓）
                self._reset_local_runner(info, target)
                continue
            if not advance:
                # 暂停 / 重绘：同一根什么都不用做；如果**位置变了**（seek /
                # 拖动时间轴）则把策略重新对齐到新位置，不补做中间的成交 ✓
                try:
                    current = info.get('replay_index')
                except Exception:                                # noqa: BLE001
                    current = None
                if current is not None and int(current) != target:
                    self._reset_local_runner(info, target)
                    self._prepare_replay_account(info.get('runner'))
                continue
            try:
                previous = int(info.get('replay_index') or 0)
            except (TypeError, ValueError):
                previous = 0
            if target <= previous:
                # ★ 播到末尾后再点 ▶：`Replay.start()` 会直接跳回 30%
                #   （不经过 load → 没有 reset 标记）。这里把"往回跳"也当成
                #   重新开始：策略账户归零，之后从新位置继续交易 ✓
                if target < previous:
                    self._reset_local_runner(info, target)
                    self._prepare_replay_account(info.get('runner'))
                continue
            # ★ 一次播放一根；如果跳了几根（高倍速丢帧 / 前进多根），逐根
            #   补齐 —— 每根仍然只跑一次 next，成交价分别取各自 K 线 ✓
            for bar in range(previous + 1, target + 1):
                runner._replay_index = bar - 1
                try:
                    runner.step_one()
                except Exception as error:                       # noqa: BLE001
                    self.push_log(f'策略回放步进失败：{error!r}', 'warning')
                    break
                info['replay_index'] = bar
                info['steps'] = bar
            orders = list(getattr(runner, 'orders', None) or [])
            # 上一步已经应用过的条数（确定性重放 → 直接切片 ✓）
            applied = int(info.get('orders') or 0)
            if applied > len(orders):
                applied = 0
            for order in orders[applied:]:
                csv_name = str(order.get('symbol') or '')
                side = str(order.get('side') or 'buy')
                size = float(order.get('size') or 0)
                if not csv_name or size <= 0:
                    continue
                fill_price = order.get('price')
                if fill_price is None:
                    fill_price = self._runner_fill_price(
                        info, csv_name, order.get('index'))
                if not fill_price:
                    fill_price = float(sim._price(csv_name) or 0.0)
                if not fill_price:
                    fill_price = float(price or 0)
                try:
                    self._on_local_order({
                        'symbol': csv_name, 'side': side, 'qty': size,
                        'price': float(fill_price), 'auto': True})
                    self.push_log(
                        f'策略回放成交：{csv_name} {side} {size:g} 手',
                        'success')
                except Exception as error:                       # noqa: BLE001
                    self.push_log(
                        f'策略下单失败（{csv_name} {side} {size}）：'
                        f'{error!r}', 'warning')
            info['orders'] = len(orders)
            # ★ `set_target_size()` 写法：目标手数 → 与当前持仓的**差额**下单 ✓
            targets = list(getattr(runner, 'targets', None) or [])
            applied_targets = int(info.get('targets') or 0)
            if applied_targets > len(targets):
                applied_targets = 0
            for target in targets[applied_targets:]:
                csv_name = str(target.get('symbol') or '')
                if not csv_name:
                    continue
                try:
                    want = float(target.get('target') or 0)
                except (TypeError, ValueError):
                    want = 0.0
                # ★ 成交价按**下单那根 K 线**的收盘价（不是"当前价"）：
                #   同一批里可能跨了几根（开仓 / 平仓不在同一根），
                #   用当前价会让开平价相同 → 平仓盈亏恒为 0 ✗
                bar_index = int(target.get('index') or -1)
                fill_price = self._runner_fill_price(
                    info, csv_name, bar_index)
                book = sim.book(csv_name)
                net = (float(book.get('long') or 0.0)
                       - float(book.get('short') or 0.0))
                delta = want - net
                if abs(delta) < 1e-9:
                    continue
                side = 'buy' if delta > 0 else 'sell'
                # ★ 反手/平仓：目标是**减小**持仓 → 用 `close=True`（先平旧仓，
                #   否则本地账户会同时挂多空两边 ✗ 实测 124 多 + 124 空）
                reducing = ((net > 0 and delta < 0) or (net < 0 and delta > 0))
                # 没有持仓时**绝不能**按"平仓"下单（否则只扣手续费、
                # 不产生持仓 / 盈亏 ✗ 用户实测「只有手续费在统计」）
                if abs(net) < 1e-9:
                    reducing = False
                self.push_log(
                    f'策略目标 {want:g} 手 / 当前 {net:g} 手 → '
                    f'{side} {abs(delta):g} 手'
                    f'{"（平旧仓）" if reducing else ""}', 'info')
                # ★ 优先用**下单那根 K 线**的收盘价（一批里有跨根也不会串价 ✓）
                price_now = float(fill_price or 0.0) or float(
                    sim._price(csv_name) or 0.0)
                # ★ 走**统一的下单入口** `_on_local_order`：
                #   持仓列表 / 委托 / 账户动态 / 图表持仓线 都会一起刷新
                #   （以前直接调 `sim.order` + 手工 push → 只有设置页有数据 ✗）
                try:
                    if abs(delta) > abs(net) and abs(net) > 1e-9:
                        self._on_local_order({
                            'symbol': csv_name, 'side': side,
                            'qty': abs(net), 'price': price_now,
                            'close': True, 'auto': True})
                        rest = abs(delta) - abs(net)
                        if rest > 1e-9:
                            self._on_local_order({
                                'symbol': csv_name, 'side': side,
                                'qty': rest, 'price': price_now,
                                'auto': True})
                    else:
                        self._on_local_order({
                            'symbol': csv_name, 'side': side,
                            'qty': abs(delta), 'price': price_now,
                            'close': reducing, 'auto': True})
                    self.push_log(
                        f"策略回放成交：{csv_name} {side} {abs(delta):g} 手"
                        f"（目标 {want:g}）", 'success')
                except Exception as error:                       # noqa: BLE001
                    self.push_log(
                        f'策略目标手数下单失败（{csv_name} {want}）：'
                        f'{error!r}', 'warning')
            info['targets'] = len(targets)


    def _run_local_strategy_overlay(self, name: str, cell: int, path: str,
                                    cls, frames, job: int,
                                    page: str = '',
                                    contracts=None,
                                    preview: bool = False,
                                    strategy_params=None) -> None:
        """后台跑本地图表策略（`replay` 很重，不能占主线程 ✓）

        `preview=True`（「指标和策略」卡片自动打开）→ **不逐根回放**：
        只算一次（指标线 / 信号都在），加载快得多；止损线按最后一根显示 ✓
        """
        from . import strategy_overlay as _overlay
        main_frame = None
        job_key = self._local_strategy_job_key(name, page)
        try:
            with self._local_strategy_worker:
                if self._local_strategy_jobs.get(job_key) != job:
                    return
                if isinstance(frames, list) and frames:
                    main_frame = frames[0][1]
                    payload_frames = frames
                else:
                    main_frame, payload_frames = frames, [(name, frames)]
                self._pending_strategy_frames = list(payload_frames or [])
                from .app import LOCAL_STRATEGY_REPLAY_BARS
                result = _overlay.run_overlay(
                    main_frame, cls, name, 60,
                    replay=not preview,
                    replay_bars=LOCAL_STRATEGY_REPLAY_BARS,
                    frames=payload_frames,
                    params=(dict(strategy_params)
                            if isinstance(strategy_params, dict) else None))
        except Exception as error:                               # noqa: BLE001
            result = {'ok': False, 'items': [],
                      'error': f'{type(error).__name__}: {error}'}
        # 同一张图又加了新策略 → 丢掉旧结果，避免旧线把新线覆盖 ✓
        if self._local_strategy_jobs.get(job_key) != job:
            return
        if not result.get('ok'):
            raw_error = str(result.get('error') or '')
            none_type = ('NoneType' in raw_error and 'attribute' in raw_error)
            if none_type:
                raw_error += (
                    ' · 提示：策略里用到的 `self.klinesN` 超出了图表数量'
                    '（多出来的格子没有数据 → None）')
            message = (f'策略 {cls.__name__} 加到图表失败：{raw_error}')
            self.push_log(message, 'error')
            self.push_alert('策略加到图表失败', str(result.get('error')),
                            detail=os.path.basename(path), level='error')
            return
        # ★ 校验策略里写的**数据名**是否存在（`LocalDatas.pp2609_600` 这种
        #   手误也能被 `get_kline` 兜底跑通 → 指标仍会画出来）
        #   这里明确提示，避免"以为在用 pp2609_600" ✗
        self._check_strategy_data_names(result.get('runner'), result)
        # ★ 写法 2（`self.klines1 / klines2 …`）：用到的个数**不能超过**
        #   已加载的图表数，多出来的其实是 `None` → `.close` 会报
        #   `'NoneType' object has no attribute 'close'` ✗
        self._check_strategy_klines_usage(path, frames, result)
        # ★ 多周期（`resample()` 出来的 K 线）：注册虚拟数据 + 别名，
        #   这样它的指标会被分到**自己的那一格**，而不是堆到主图副图上 ✗
        extra_contracts: list[str] = []
        runner_obj = result.get('runner')
        if runner_obj is not None:
            try:
                extra_contracts = self._register_derived_periods(
                    runner_obj, name,
                    list(getattr(self, '_pending_strategy_frames', []) or []))
            except Exception as error:                           # noqa: BLE001
                self.push_log(f'多周期数据注册失败：{error!r}', 'warning')
        # ★ 一个图表只放**一个策略**（换策略 = 替换 ✓）
        strategy_name = result.get('name') or cls.__name__
        groups = result.get('groups') or {}
        if extra_contracts and runner_obj is not None and main_frame is not None:
            # 别名是在第一次 collect 之后才设的 → 用别名重新分组一次：
            #   这样多周期那条 K 线的指标落在 `<源CSV>#<周期>` 那一组（= 它自己
            #   那一格），而不是堆在主图的副图里 ✓
            try:
                from . import strategy_overlay as _overlay2
                fresh = _overlay2.collect_chart_model(runner_obj, main_frame, cls)
                if fresh.get('groups'):
                    groups = fresh['groups']
            except Exception as error:                           # noqa: BLE001
                self.push_log(f'多周期指标分组失败：{error!r}', 'warning')
        if not groups:
            groups = {name: list(result['items'])}
        # ★ 按「页」存策略：多开本地图表时，两份副本加载同一份 CSV 的
        #   策略也各自独立（以前按 CSV 名存 → 一个页面加策略另一个也跟着有 ✗）
        page_key = self._local_state_key(name, page)
        # 先把这一页的旧分组清掉（同一策略重加 → 不残留旧的第二个合约 ✓）
        for old_key in list(getattr(self, '_local_strategy_of', {})):
            if (old_key == page_key
                    or self._local_strategy_of.get(old_key) == strategy_name
                    and not str(old_key).startswith('local:')):
                self._local_strategies.pop(old_key, None)
        if not hasattr(self, '_local_strategy_of'):
            self._local_strategy_of = {}
        # ★ 回放时要靠 runner 逐步推进 `next()` → 记下来（按策略名 ✓）
        runner = result.get('runner')
        if runner is not None:
            if not hasattr(self, '_local_runners'):
                self._local_runners = {}
            self._local_runners[strategy_name] = {
                'runner': runner, 'orders': 0, 'steps': 0,
                'frames': list(getattr(self, '_pending_strategy_frames', [])
                               or []), 'name': name,
            }
        total = 0
        targets = []
        page_groups: dict[str, list] = {}
        for source, group in groups.items():
            if not group:
                continue
            target = str(source or name)
            # 名字对不上 CSV（例如策略写了别的合约）→ 落到当前图 ✓
            store_names = {item['name'] for item in self.local_store().items()}
            store_names |= set(self.local_store().virtual_names())
            if target not in store_names:
                target = name
            try:
                self.local_store().set_strategy(
                    target, {'name': strategy_name, 'path': path})
            except Exception:                                # noqa: BLE001
                ...
            page_groups[target] = list(group)
            total += len(group)
            targets.append(target)
        # ★ 一条记录 = 一页（`groups` 里按 CSV 分线，图 / 回放按格取 ✓）
        strat_params = (result.get('params')
                        or (dict(strategy_params)
                            if isinstance(strategy_params, dict) else None)
                        or _overlay.strategy_params_dict(None, cls))
        strat_meta = (result.get('paramMeta')
                      or _overlay.strategy_param_meta(cls, strat_params))
        self._local_strategies[page_key] = {
            'items': [line for group in page_groups.values() for line in group],
            'groups': page_groups,
            'name': strategy_name,
            'path': path,
            'params': dict(strat_params or {}),
            'paramMeta': dict(strat_meta or {}),
            'symbol': str(name or ''),
            'page': page,
            # ★ 策略需要的合约（布局菜单：格数 < 这个数就禁用 ✓）
            'contracts': [str(item) for item in
                          (list(contracts or []) + extra_contracts)],
        }
        self._local_strategy_of[page_key] = strategy_name
        # ★ 多周期：需要**多布局**（一格一条 K 线）→ 自动切布局 + 按序载入 ✓
        if extra_contracts:
            try:
                wanted = [str(item) for item in
                          (list(contracts or []) + extra_contracts)]
                have = getattr(self, '_local_cell_names', {}) or {}
                missing = [item for item in wanted
                           if item not in {str(v) for v in have.values()}]
                if len(wanted) > len(have) or missing:
                    self._auto_layout_local(
                        wanted, current=name,
                        strategy=getattr(self, '_local_layout_source', None))
            except Exception as error:                           # noqa: BLE001
                self.push_log(f'多周期布局失败：{error!r}', 'warning')
        # 每个数据名对应的格子（多布局时可能有多格 ✓）
        cells = getattr(self, '_local_cell_names', {}) or {}
        pushed = set()
        # ★ **每一格都要推**（哪怕这一格没有策略线）：
        #   改完代码重加策略时（比如把某条线 `isplot=False`），
        #   只推"有分组"的格子 → 其它格子的旧策略线**删不掉**（用户实测 ✗）
        for cell_index, cell_name in list(cells.items()):
            if cell_index in pushed:
                continue
            pushed.add(cell_index)
            self.push(self._local_indicator_payload(cell_name, cell_index,
                                                    page=page))
        if cell not in pushed:
            self.push(self._local_indicator_payload(name, cell, page=page))
        detail = '、'.join(f'{item}({len(groups.get(item) or [])} 线)'
                          for item in targets)
        # ★ 本地模拟账户已有持仓 → 策略加载后立刻把各格持仓线补上 ✓
        try:
            self._push_all_sim_positions()
        except Exception:                                    # noqa: BLE001
            ...
        self.push_log(
            f'已把策略 {strategy_name} 加到本地图表：{total} 条线'
            f'（{detail}）', 'success')
        self.push(_protocol.patch_toast(
            f'已加策略：{strategy_name}', 'success'))
        if hasattr(self, '_push_strategy_manage_rows'):
            self._push_strategy_manage_rows()

    def _push_cell_indicators(self, symbol: str, info: dict,
                              page: str = '') -> None:
        """多格：每格自己的指标（第 2 格起带 `cell` ✓，**含策略线** ✓）

        ``page``：页签 id。带上后补丁只喂这一页（同合约多页互不干扰 ✓）
        """
        cells = (info.get('layout') or {}).get('cells') or []
        cycles_now = [int(item or 0) for item in
                      ((info.get('layout') or {}).get('cycles') or [])]
        frames: dict = {}
        prefetch = None
        pushed: set = set()
        used_handoff = False
        memo = info.get('_cell_prefetch_memo')
        if isinstance(memo, dict):
            info.pop('_cell_prefetch_memo', None)
            try:
                fresh = (
                    memo.get('info_id') == id(info)
                    and memo.get('layout_id') == id(info.get('layout'))
                    and time.monotonic() - float(memo.get('time') or 0.0)
                    <= 2.0
                    and memo.get('state') == dict(
                        info.get('_cell_state') or {})
                    and memo.get('layout_sig') == self._cell_layout_sig(
                        info))
            except Exception:                                    # noqa: BLE001
                fresh = False
            if fresh:
                used_handoff = True
                frames = dict(memo.get('frames') or {})
                prefetch = memo.get('prefetch')
                pushed = set(memo.get('indices') or ())
        if not used_handoff:
            try:
                prefetch = self._prefetch_cell_builtins(
                    symbol, info, frames, force_all=True)
            except Exception:                                    # noqa: BLE001
                prefetch = None
        skip_pushed = bool(
            used_handoff
            and (not page or str(page) == f'chart:{symbol}'))
        previous = getattr(self, '_builtin_prefetch', None)
        self._builtin_prefetch = prefetch
        try:
            indicator_cache: dict = {}
            add_busy = info.get('_ind_add_busy')
            add_busy = add_busy if isinstance(add_busy, dict) else {}
            strategy_flags = info.get('_cell_strategy')
            strategy_flags = (strategy_flags
                              if isinstance(strategy_flags, dict) else {})
            for index, cell in enumerate(cells):
                if index == 0 or add_busy.get(index):
                    continue
                items = cell.get('indicators') or []
                cell_symbol = str(cell.get('symbol') or symbol)
                group, _name, _contracts = self._cell_strategy_group(
                    info, index, cell_symbol)
                research_items, _research_desc = self._research_for_info_cell(
                    info, index, cell_symbol)
                page_key = str(page or f'chart:{symbol}')
                cell_overlays = self._realtime_overlay_records(
                    symbol, page_key)
                has_overlay = any(
                    self._overlay_lines_for(rec, symbol, cell_symbol)
                    for rec in cell_overlays)
                # 一格只有策略线 / 只读叠加（没加指标）时也要推 ✓
                # ★ 第 80 轮：上一份策略曾在本格画过线（`_cell_strategy`）→
                #   替换成不覆盖本格的新策略时也要推一次空策略补丁清线 ✓
                if (not items and not group and not research_items
                        and not has_overlay and not strategy_flags.get(index)):
                    continue
                # ★ _push_cell_bars 刚在同一拍推过（布局应用 / 退出回放）→
                #   同页补丁完全一致，别再重推 1MB / 重画一遍 ✓
                if skip_pushed and index in pushed:
                    continue
                cell_cycle = (cycles_now[index]
                              if index < len(cycles_now)
                              and cycles_now[index]
                              else int(info.get('cycle') or 60))
                ind_key = None
                if not group and not _name and not research_items \
                        and not has_overlay:
                    try:
                        ind_key = (
                            str(cell_symbol), int(cell_cycle),
                            json.dumps(items, sort_keys=True,
                                       ensure_ascii=False, default=str))
                    except Exception:                        # noqa: BLE001
                        ind_key = None
                cached_ind = (indicator_cache.get(ind_key)
                              if ind_key is not None else None)
                if cached_ind is not None:
                    payload = dict(cached_ind)
                    payload['cell'] = index
                    info.setdefault('_cell_items', {})[index] = list(
                        payload.get('items') or [])
                    info.setdefault('_cell_pending', {})[index] = bool(
                        payload.get('pending'))
                else:
                    feed = (pick_feed(self.feeds, cell_symbol)
                            or self.current_feed())
                    frame = frames.get(
                        (id(feed), str(cell_symbol), int(cell_cycle)))
                    payload = self._cell_indicator_payload(
                        symbol, info, index, cell_symbol, items,
                        frame=frame, thrift=frame is not None,
                        page=str(page or f'chart:{symbol}'))
                    if (ind_key is not None
                            and not payload.get('pending')
                            and not str(payload.get('strategy') or '')):
                        indicator_cache[ind_key] = dict(payload)
                # ★ 完整库指标后台还在算 → 这份 pending 快照缺项，别推给前端
                #   （否则与后台完整版交替到达 → 副图一闪一闪 ✗）
                if payload.get('pending'):
                    continue
                # 完整格补丁已带本格最新策略线 → 消费掉本拍暂存的策略格补丁 ✓
                pending_cells = info.get('_cell_strategy_pending')
                if isinstance(pending_cells, dict):
                    pending_cells.pop(index, None)
                info.setdefault('_cell_strategy', {})[index] = bool(group)
                self.push({**payload, **self._page_tag(page)})
        finally:
            self._builtin_prefetch = previous

    def _cell_indicator_tail(self, symbol: str, info: dict, index: int,
                             cell_symbol: str, selected: list, frame,
                             cell_cycle: int, tail_rows: int,
                             tail_cache: dict,
                             page: str = '') -> dict[str, Any] | None:
        """内置指标同根 K 线增量：worker 只回尾部 1~2 根并合并进完整缓存 ✓

        ``page``：第 55 轮，第 2 页多格布局的尾增量也必须带本页 layout / cycle /
        缓存归属和 `page` 标签（以前硬编码规范页，且读不到本页 layout）✓
        """
        if frame is None or len(frame) == 0:
            return None
        page_key = str(page or f'chart:{symbol}')
        try:
            cache_key = (
                str(cell_symbol), int(cell_cycle), int(tail_rows), page_key,
                json.dumps(selected, sort_keys=True, ensure_ascii=False,
                           default=str))
        except Exception:                                        # noqa: BLE001
            cache_key = None
        payload_items = (tail_cache.get(cache_key)
                         if cache_key is not None else None)
        if payload_items is None:
            payload = self._indicator_payload_for(
                cell_symbol, selected, frame=frame, thrift=True,
                tab_symbol=symbol, cell=index, tail_rows=int(tail_rows),
                owner=page_key, page_info=info)
            if payload.get('pending') or str(payload.get('strategy') or ''):
                return None
            payload_items = list(payload.get('items') or [])
            if cache_key is not None:
                tail_cache[cache_key] = payload_items
        if not payload_items:
            return None
        cached = (info.get('_cell_items') or {}).get(int(index)) or []
        cached_by = {str(item.get('key') or ''): item for item in cached}
        if not cached or len(cached_by) != len(payload_items):
            return None
        updates: list[dict[str, Any]] = []
        replaced: dict[str, dict] = {}
        for item in payload_items:
            key = str(item.get('key') or '')
            old = cached_by.get(key)
            if not isinstance(old, dict) or not isinstance(old.get('data'), list):
                return None
            kind = str(item.get('kind') or 'line')
            if str(old.get('kind') or 'line') != kind:
                return None
            rows = item.get('data') or []
            if not isinstance(rows, list) or not rows:
                continue
            # ★ 第 52 轮：复制 rows/item 再合并，避免原地修改与
            #   `_cell_full_items` 共享的缓存（统一差分才能看到变化）✓
            old_rows = [list(row) if isinstance(row, (list, tuple)) else row
                        for row in (old.get('data') or [])]
            merged: list[list] = []
            for row in rows:
                if not isinstance(row, (list, tuple)) or len(row) < 2:
                    continue
                row = list(row)
                if old_rows and old_rows[-1] and old_rows[-1][0] == row[0]:
                    old_rows[-1] = row
                elif not old_rows or row[0] > old_rows[-1][0]:
                    old_rows.append(row)
                else:
                    found = False
                    for pos in range(len(old_rows) - 1, -1, -1):
                        if old_rows[pos] and old_rows[pos][0] == row[0]:
                            old_rows[pos] = row
                            found = True
                            break
                    if not found:
                        return None
                merged.append(row)
            if not merged:
                continue
            updated_item = dict(old)
            updated_item['data'] = old_rows
            replaced[key] = updated_item
            updates.append({
                'key': key, 'kind': kind, 'data': merged,
                'color': item.get('color'), 'base': item.get('base'),
                'upColor': item.get('upColor'),
                'downColor': item.get('downColor'),
            })
        if not updates:
            return None
        new_cached = [
            replaced.get(str(item.get('key') or ''), item)
            if isinstance(item, dict) else item
            for item in cached]
        info.setdefault('_cell_items', {})[int(index)] = new_cached
        info.setdefault('_cell_full_items', {})[int(index)] = list(new_cached)
        info.setdefault('_cell_pending', {})[int(index)] = False
        return {
            'type': 'indicator', 'symbol': symbol,
            'page': page_key, 'mode': 'last',
            'items': updates, 'cell': int(index),
            'cycle': int(cell_cycle), 'strategy': '',
            'strategyContracts': [],
        }


    def _cell_indicator_payload(self, symbol: str, info: dict, index: int,
                                cell_symbol: str, indicators: list,
                                *, errors=None, frame=None, thrift=False,
                                defer_custom: bool = True,
                                page: str = '') -> dict[str, Any]:
        """格 2..N 的**完整**补丁：这一格的指标 + **策略线**（一次推完 ✓）

        以前格 2..N 有两路补丁：指标补丁只带指标线、策略补丁
        （`_push_strategy_cells`）只带策略线，两者每拍互相覆盖 →
        **主图均线和 ADX 副图轮流消失 / 出现**（用户 2026-10-30 实测 ✗）。
        现在所有格 2..N 的指标补丁都走这里：`items = 策略线 + 指标线`，
        前端一次 `setData` 同时更新两边的线 ✓
        """
        # ★ 没传 frame（加指标 / 改参数 / 应用模板 / 切合约 / 换周期重算）→
        #   必须按**这一格自己的合约 + 周期**取 K 线；以前 `_indicator_payload_for`
        #   回退读 tab 的 `info['cycle']` → 格 4 是 2 分钟 / 5 分钟，指标却按
        #   1 分钟数据算，K 线间隔处冒出指标 / 数值也错（用户 2026-12-17 实测）✗
        layout_now = info.get('layout') or {}
        layout_syms = [str(item or '') for item in
                       (layout_now.get('symbols') or [])]
        layout_cycles = [int(item or 0) for item in
                         (layout_now.get('cycles') or [])]
        if not cell_symbol and index < len(layout_syms):
            cell_symbol = layout_syms[index]
        cell_cycle = (layout_cycles[index]
                      if index < len(layout_cycles)
                      and layout_cycles[index] else
                      int(info.get('cycle') or 60))
        if frame is None:
            cell_feed = (pick_feed(self.feeds, cell_symbol)
                         or info.get('feed') or self.current_feed())
            if cell_feed is not None and cell_symbol:
                try:
                    tab_len = (self.tab_length(info)
                               if hasattr(self, 'tab_length') else 500)
                    frame = cell_feed.klines(
                        cell_symbol, cell_cycle, tab_len)
                except Exception:                                # noqa: BLE001
                    frame = None
        page_key = str(page or f'chart:{symbol}')
        payload = self._indicator_payload_for(
            cell_symbol, indicators, errors=errors, frame=frame,
            thrift=thrift, defer_custom=defer_custom,
            tab_symbol=symbol, cell=index, owner=page_key,
            page_info=info)
        group, name, contracts = self._cell_strategy_group(
            info, index, cell_symbol)
        research_items, research_desc = self._research_for_info_cell(
            info, index, cell_symbol)
        cell_overlay_records = self._realtime_overlay_records(
            symbol, page_key)
        cell_overlay_items: list = []
        for record in cell_overlay_records:
            cell_overlay_items += self._overlay_lines_for(
                record, symbol, cell_symbol)
        indicator_items = list(payload.get('items') or [])
        if research_items:
            indicator_items = indicator_items + list(research_items)
        payload['items'] = list(group) + cell_overlay_items + indicator_items
        payload['overlays'] = self._overlay_metadata(cell_overlay_records)
        payload['researchLayers'] = research_desc
        # ★ `symbol` 用**主 tab**（前端按它找 page）；`cell` 指定格子 ✓
        #   以前用 cell_symbol → 前端 pages.get('chart:cell') 找不到 ✗
        payload['symbol'] = symbol
        payload['cell'] = index
        # 始终带 strategy（空字符串 = 清掉旧策略图例 ✓）
        payload['strategy'] = name
        payload['strategyContracts'] = contracts
        # ★ 带上该格周期：前端收到指标补丁也能确认 / 对齐这一格的周期 ✓
        if cell_cycle > 0:
            payload['cycle'] = int(cell_cycle)
        # ★ 默认归到**规范页**：不带 page 的补丁会被前端按合约广播给同合约的
        #   每一页 → 第二页也"长出"第一页的策略线 ✗（用户 2026-11-20）
        payload.setdefault('page', page_key)
        # 缓存这一格的**指标线** + `pending`：策略补丁（`_push_strategy_cells`）
        # 要拿它拼完整补丁，否则策略补丁会把刚加的指标线清掉 ✗
        info.setdefault('_cell_items', {})[index] = indicator_items
        info.setdefault('_cell_pending', {})[index] = bool(
            payload.get('pending'))
        return payload


    def _catalog_compute_shared(self, frame, entries: list, *,
                                symbol: str, cycle: int, owner: str,
                                limit: int, errors=None,
                                extra_digest: str = '') -> list:
        """完整指标库同步计算：按实例共享 + 只算缺失 + 写回 ✓"""
        from . import indicator_catalog as _cat
        if frame is None or len(frame) == 0 or not entries:
            return []
        states, missing, registry, who = self._prepare_indicator_instances(
            'catalog', symbol, cycle, entries, owner, frame,
            extra_digest=f'limit={int(limit)}|{extra_digest}')
        if not missing:
            return self._finish_indicator_instances(
                states, [], registry, who)
        computed: list = []
        bases = [str(state.get('base') or '') for state in missing]
        unique = len({base.lower() for base in bases}) == len(bases)
        if unique:
            params_map = {str(state.get('base') or ''):
                          (state.get('params') or {}) for state in missing}
            try:
                part = _cat.compute(frame, bases, params_map,
                                    limit=limit, errors=errors) or []
            except Exception as error:                           # noqa: BLE001
                if errors is not None:
                    for state in missing:
                        errors.setdefault(
                            str(state.get('base') or state.get('raw') or ''),
                            f'{type(error).__name__}: {error}')
                part = []
            by_base = {str(state.get('base') or '').upper(): state
                       for state in missing}
            for item in part:
                if not isinstance(item, dict):
                    continue
                src = str(item.get('source') or '').upper()
                state = by_base.get(src)
                if state is None:
                    head = str(item.get('key') or '').split(':', 1)[0]
                    if '#' in head:
                        head = head.rsplit('#', 1)[0]
                    state = by_base.get(head.upper())
                uid = str((state or {}).get('uid') or '')
                if uid:
                    item = dict(item)
                    item['key'] = f"{item.get('key')}#{uid}"
                    item['uid'] = uid
                computed.append(item)
        else:
            for state in missing:
                base = str(state.get('base') or '')
                uid = str(state.get('uid') or '')
                try:
                    part = _cat.compute(frame, [base],
                                        {base: (state.get('params') or {})},
                                        limit=limit, errors=errors) or []
                except Exception as error:                       # noqa: BLE001
                    if errors is not None:
                        errors.setdefault(
                            str(state.get('raw') or base),
                            f'{type(error).__name__}: {error}')
                    part = []
                for item in part:
                    if not isinstance(item, dict):
                        continue
                    if uid:
                        item = dict(item)
                        item['key'] = f"{item.get('key')}#{uid}"
                        item['uid'] = uid
                    computed.append(item)
        return self._finish_indicator_instances(
            states, computed, registry, who)

    def _auto_layout_local(self, contracts: list[str],
                           current: str = '',
                           strategy=None) -> None:
        """本地图表：自动切布局 + 把策略里的本地合约按顺序载入各格 ✓"""
        contracts = [str(item) for item in (contracts or []) if str(item)]
        if not contracts:
            return
        # ★ 策略合约数 ≤ 现有格数 → **保持当前布局**，只把合约装进现有格子
        #   （多余格不关，用户可以继续看别的 CSV ✓）
        existing = dict(getattr(self, '_local_cell_names', {}) or {})
        if existing and len(contracts) <= len(existing):
            try:
                from .strategy_runner import _same_contract as _same
            except Exception:                                # noqa: BLE001
                def _same(a, b): return str(a) == str(b)        # type: ignore
            used = set()
            placements: list[tuple] = []
            for name in contracts:
                index = None
                for i in sorted(existing):
                    if i in used:
                        continue
                    try:
                        hit = _same(str(existing[i]), name)
                    except Exception:                        # noqa: BLE001
                        hit = str(existing[i]) == name
                    if hit:
                        index = i
                        break
                if index is None:
                    for i in sorted(existing):
                        if i not in used:
                            index = i
                            break
                if index is None:
                    break
                used.add(index)
                placements.append((index, name))
            if len(placements) == len(contracts):
                page = str(getattr(self, '_active_local_page', '') or '')
                for index, name in placements:
                    # ★ 旧格 → 新格：把该 CSV 的指标一起搬过去（不然自动布局
                    #   挪了格，用户之前加的指标就"消失"了 ✗）
                    old_index = next(
                        (i for i, value in existing.items()
                         if str(value) == str(name)), None)
                    items = (self._local_items(name, int(old_index), page)
                             if old_index is not None else [])
                    self._on_local_load({'name': name, 'cell': index,
                                         'page': page,
                                         'keep_indicators': True})
                    if items and old_index is not None and int(old_index) != index:
                        self._local_set_items(name, index, items, page)
                        # 老格清空（否则同名 CSV 在两个格都挂着指标 ✗）
                        self._local_set_items(name, int(old_index), [], page)
                        self.push(self._local_indicator_payload(
                            name, index, page=page))
                    self.push_log(
                        f'策略需要本地合约 {name} → 加载到第 {index + 1} 格',
                        'info')
                self.last_symbol = contracts[0]
                return
        # ★ 策略里声明了 `desk_layout` 且格数对得上 → 用它摆图 ✓
        override = self._layout_override(strategy, len(contracts))
        if override is None:
            key, cols, rows = self._layout_for_count(len(contracts))
        else:
            key, cols, rows = override
            self.push_log(f'策略指定布局 {key}（{cols}×{rows}，'
                          f'{len(contracts)} 个合约）', 'info')
        symbol = str(current or contracts[0] or '')
        # 前端本地图表：`layout` 补丁（`local:true`）→ 选对应预设布局 ✓
        patch = {'type': 'layout', 'local': True, 'symbol': symbol,
                 'count': len(contracts), 'key': key,
                 'cols': cols, 'rows': rows,
                 'symbols': list(contracts)}
        # ★ 自定义布局（策略里给的 `DeskLayout`）：把每格位置一起下发 ✓
        try:
            from ..utils import desk_layout as _desk_layout
            want = _desk_layout(key)
            if want is not None and want.cells and (
                    want.key not in ('single', 'h2', 'v2', 't1b2', 't2b1',
                                     'h3', 'v3', 'v4', 'grid4', 'grid6',
                                     'grid9', 'h5', 'h6')):
                patch['cells'] = [list(cell) for cell in want.cells]
        except Exception:                                        # noqa: BLE001
            ...
        self.push(patch)
        page = str(getattr(self, '_active_local_page', '') or '')
        for index, name in enumerate(contracts):
            # 同上：保留这一格已有的指标，并把旧格的指标搬过来 ✓
            old_index = next(
                (i for i, value in existing.items()
                 if str(value) == str(name)), None)
            items = (self._local_items(name, int(old_index), page)
                     if old_index is not None else [])
            self._on_local_load({'name': name, 'cell': index,
                                 'page': page, 'keep_indicators': True})
            if items and old_index is not None and int(old_index) != index:
                self._local_set_items(name, index, items, page)
                self._local_set_items(name, int(old_index), [], page)
                self.push(self._local_indicator_payload(
                    name, index, page=page))
            self.push_log(
                f'策略需要本地合约 {name} → 自动加载到第 {index + 1} 格',
                'info')
        self.last_symbol = contracts[0]


    # ------------------------------------------------------ 只读叠加（本地 / 实时）
    @staticmethod
    def _overlay_lines_for(record: dict, symbol: str = '',
                           cell_symbol: str = '') -> list:
        """某只读叠加在指定格/合约上的线（tag source/strategyOverlayKey）✓"""
        target = str(cell_symbol or symbol or '')
        groups = record.get('groups') or {}
        lines = []
        if groups:
            if target in groups:
                lines = groups.get(target) or []
            else:
                try:
                    from .strategy_runner import (_same_contract,
                                                  _same_underlying)
                    for key, value in groups.items():
                        if (_same_contract(str(key), target)
                                or _same_underlying(str(key), target)):
                            lines = value or []
                            break
                except Exception:                                # noqa: BLE001
                    ...
        elif (not symbol or str(record.get('symbol') or '') in
              ('', str(symbol))):
            lines = record.get('items') or []
        overlay_name = str(record.get('name') or '')
        overlay_key = str(record.get('key') or overlay_name)
        return [
            {**item,
             'source': f'editor:{overlay_name}',
             'strategyOwner': overlay_name,
             'strategyOverlayKey': overlay_key,
             'strategyOverlay': True}
            for item in lines or [] if isinstance(item, dict)
        ]

    @staticmethod
    def _overlay_metadata(records: list) -> list[dict]:
        return [
            {'name': str(item.get('name') or ''),
             'key': str(item.get('key') or item.get('name') or ''),
             'path': str(item.get('path') or ''),
             'params': dict(item.get('params') or {}),
             'paramMeta': dict(item.get('paramMeta') or {}),
             'overlay': True}
            for item in (records or [])
        ]

    def _realtime_overlay_records(self, symbol: str = '',
                                  page: str = '') -> list[dict]:
        """实时页的只读叠加（按页隔离；page 缺省 = 规范页 chart:symbol）✓"""
        key = str(page or '') or f'chart:{str(symbol or "")}'
        return list((getattr(self, '_realtime_overlays', None)
                     or {}).get(key) or [])

    def _overlay_result_lock(self):
        lock = getattr(self, '_overlay_results_lock', None)
        if lock is None:
            import threading as _threading
            lock = self._overlay_results_lock = _threading.Lock()
        return lock

    def _invalidate_overlay_jobs(self, page: str = '', key: str = '') -> None:
        """关页 / 删除叠加后让该页 / 该叠加的旧后台结果全部失效 ✓"""
        jobs = getattr(self, '_overlay_jobs', None)
        if not isinstance(jobs, dict) or not jobs:
            return
        page = str(page or '')
        key = str(key or '')
        for job_key in list(jobs):
            text = str(job_key or '')
            same_page = (not page) or (
                text.startswith(f'local:{page}:')
                or text.startswith(f'realtime:{page}:')
                or text.startswith(f'local-refresh:{page}:'))
            if not same_page:
                continue
            if key and key not in text:
                continue
            try:
                jobs[job_key] = int(jobs.get(job_key) or 0) + 1
            except Exception:                                    # noqa: BLE001
                jobs.pop(job_key, None)

    def _invalidate_overlay_job_keys(self, keys) -> None:
        """只失效指定 job key（删除单个叠加时不影响同页其它叠加加载）✓"""
        jobs = getattr(self, '_overlay_jobs', None)
        if not isinstance(jobs, dict) or not jobs:
            return
        for job_key in keys or ():
            if job_key not in jobs:
                continue
            try:
                jobs[job_key] = int(jobs.get(job_key) or 0) + 1
            except Exception:                                    # noqa: BLE001
                jobs.pop(job_key, None)

    def _queue_overlay_result(self, item: dict) -> None:
        queue = getattr(self, '_overlay_results', None)
        if not isinstance(queue, list):
            queue = self._overlay_results = []
        lock = self._overlay_result_lock()
        with lock:
            queue.append(item)

    def _drain_overlay_results(self, _defer: bool = False) -> None:
        """主线程：应用后台算好的只读叠加结果（本地 / 实时 / 实时刷新）✓

        ``_defer``（tick 开头）：实时刷新结果先只写回记录，由本拍随后
        的主指标 / 策略 / 格子刷新合并推送；避免“叠加更新补丁 + 主刷新补丁”
        同一拍推两条 ✓
        """
        queue = getattr(self, '_overlay_results', None)
        if not queue:
            return
        lock = self._overlay_result_lock()
        with lock:
            pending = list(queue)
            queue.clear()
        for item in pending:
            try:
                kind = str(item.get('kind') or '')
                if kind == 'local':
                    self._apply_local_overlay_result(item)
                elif kind == 'realtime':
                    self._apply_realtime_overlay_result(item)
                elif kind == 'realtime_update':
                    self._apply_realtime_overlay_update(
                        item, defer_push=bool(_defer))
                elif kind == 'local_update':
                    self._apply_local_overlay_update(item)
            except Exception as error:                           # noqa: BLE001
                self.push_log(f'只读叠加结果应用失败：{error!r}', 'warning')

    def _flush_deferred_overlay_pushes(self) -> None:
        """tick 末尾兜底：本拍主刷新没覆盖到的实时叠加更新才单独推一次 ✓"""
        pending = getattr(self, '_overlay_deferred_pages', None)
        if not isinstance(pending, dict) or not pending:
            return
        self._overlay_deferred_pages = {}
        for page, entry in list(pending.items()):
            try:
                symbol, info = entry
            except Exception:                                    # noqa: BLE001
                continue
            if not isinstance(info, dict) or not info.get(
                    '_overlay_pending_push'):
                continue
            info.pop('_overlay_pending_push', None)
            try:
                self._push_indicator(
                    self.indicator_payload(symbol, page=page), info)
                self._push_cell_indicators(symbol, info, page=page)
            except Exception as error:                           # noqa: BLE001
                self.push_log(f'只读叠加延迟推送失败：{error!r}', 'warning')

    def _apply_local_overlay_result(self, item: dict) -> None:
        from . import strategy_overlay as _overlay
        job_key = str(item.get('job_key') or '')
        job = int(item.get('job') or 0)
        jobs = getattr(self, '_overlay_jobs', None) or {}
        if job_key and jobs.get(job_key) != job:
            return                          # 期间又加了一次 → 旧结果作废 ✓
        result = dict(item.get('result') or {})
        cls = item.get('cls')
        path = str(item.get('path') or '')
        name = str(item.get('symbol') or '')
        cell = max(0, int(item.get('cell') or 0))
        page = str(item.get('page') or '')
        strategy_params = item.get('strategy_params')
        if not result.get('ok'):
            message = (f'只读叠加 {getattr(cls, "__name__", "策略")} 失败：'
                       f'{result.get("error")}')
            self.push_log(message, 'error')
            self.push(_protocol.patch_toast(message, 'warning'))
            return
        runner_obj = result.get('runner')
        if runner_obj is not None and callable(
                getattr(runner_obj, 'dispose', None)):
            try:
                runner_obj.dispose()
            except Exception:                                    # noqa: BLE001
                ...
        class_name = str(getattr(cls, '__name__', '') or
                         (item.get('class_name') or '策略'))
        abs_path = os.path.abspath(path)
        ov_params = (result.get('params')
                     or strategy_params
                     or _overlay.strategy_params_dict(None, cls))
        ov_meta = (result.get('paramMeta')
                   or _overlay.strategy_param_meta(cls, ov_params))
        record = {
            'name': str(result.get('name') or class_name),
            'class': class_name,
            'key': f'{abs_path}|{class_name}',
            'path': path,
            'cls': cls,
            'items': list(result.get('items') or []),
            'groups': dict(result.get('groups') or {}),
            'params': dict(ov_params or {}),
            'paramMeta': dict(ov_meta or {}),
            'symbol': name,
            'page': page,
        }
        overlays = getattr(self, '_local_overlays', None)
        if overlays is None:
            overlays = self._local_overlays = {}
        before = list(overlays.get(page) or [])

        def _same(entry: dict) -> bool:
            stored = str((entry or {}).get('key') or '')
            if stored:
                return stored == record['key']
            item_path = str((entry or {}).get('path') or '')
            item_name = str((entry or {}).get('class')
                            or (entry or {}).get('name') or '')
            return (item_name == class_name and bool(item_path)
                    and os.path.abspath(item_path) == abs_path)

        reloaded = any(_same(entry) for entry in before)
        store = [entry for entry in before if not _same(entry)]
        store.append(record)
        overlays[page] = store
        cells = dict((getattr(self, '_local_pages', {}) or {}).get(page)
                     or getattr(self, '_local_cell_names', {}) or {})
        for index, csv_name in sorted(cells.items()):
            self.push(self._local_indicator_payload(str(csv_name), int(index),
                                                    page=page))
        if not cells:
            self.push(self._local_indicator_payload(name, cell, page=page))
        verb = '已重新加载只读叠加' if reloaded else '已加只读叠加'
        self.push_log(
            f'{verb}：{record["name"]}（{len(record["items"])} 条线，'
            '只算不交易）', 'success')
        self.push(_protocol.patch_toast(
            ('只读叠加已重新加载：' if reloaded else '只读叠加：')
            + str(record['name']), 'success'))
        if hasattr(self, '_push_strategy_manage_rows'):
            self._push_strategy_manage_rows()

    def _apply_local_overlay_update(self, item: dict) -> None:
        """主线程：本地数据切换 / 重采样后叠加重算结果回写 ✓"""
        job_key = str(item.get('job_key') or '')
        job = int(item.get('job') or 0)
        jobs = getattr(self, '_overlay_jobs', None) or {}
        if job_key and jobs.get(job_key) != job:
            return
        page = str(item.get('page') or '')
        key = str(item.get('key') or '')
        overlays = getattr(self, '_local_overlays', None) or {}
        records = list(overlays.get(page) or [])
        target = None
        for entry in records:
            if str((entry or {}).get('key') or '') == key:
                target = entry
                break
        if not isinstance(target, dict):
            return
        result = dict(item.get('result') or {})
        if not result.get('ok'):
            self.push_log(
                f'只读叠加刷新失败（{target.get("name") or key}）：'
                f'{result.get("error")}', 'warning')
            return
        target['items'] = list(result.get('items') or [])
        target['groups'] = dict(result.get('groups') or {})
        if result.get('params') is not None:
            target['params'] = dict(result.get('params') or {})
        if result.get('paramMeta') is not None:
            target['paramMeta'] = dict(result.get('paramMeta') or {})
        pages = getattr(self, '_local_pages', {}) or {}
        cells = dict(pages.get(page)
                     or getattr(self, '_local_cell_names', {}) or {})
        if cells:
            for index, csv_name in sorted(cells.items()):
                self.push(self._local_indicator_payload(
                    str(csv_name), int(index), page=page))
        else:
            self.push(self._local_indicator_payload(
                str(target.get('symbol') or item.get('symbol') or ''), 0,
                page=page))

    def _local_overlay_frames(self, page: str = '', *,
                              fallback_name: str = '',
                              fallback_cell: int = 0) -> list:
        """本页 / 指定本地 CSV 的最新 frame 列表（优先重采样帧）✓"""
        page = str(page or getattr(self, '_active_local_page', '') or '')
        pages = getattr(self, '_local_pages', {}) or {}
        cells = dict(pages.get(page)
                     or getattr(self, '_local_cell_names', {}) or {})
        store = None
        try:
            store = self.local_store()
        except Exception:                                        # noqa: BLE001
            store = None
        resampled_store = getattr(self, '_local_resampled_frames', None) or {}
        frames: list = []
        if fallback_name and not cells:
            cells = {int(fallback_cell or 0): str(fallback_name)}
        for index, csv_name in sorted(cells.items()):
            csv_name = str(csv_name or '')
            if not csv_name:
                continue
            frame = None
            resampled = resampled_store.get((page, int(index)))
            if isinstance(resampled, dict) and str(
                    resampled.get('name') or '') == csv_name:
                frame = resampled.get('frame')
            if frame is None and store is not None:
                try:
                    frame = store.frame(csv_name)
                except Exception:                                # noqa: BLE001
                    frame = None
            if frame is not None and len(frame):
                frames.append((csv_name, frame))
        if not frames and fallback_name:
            resampled = resampled_store.get((page, int(fallback_cell or 0)))
            if isinstance(resampled, dict) and str(
                    resampled.get('name') or '') == str(fallback_name):
                frame = resampled.get('frame')
                if frame is not None and len(frame):
                    frames.append((str(fallback_name), frame))
            if not frames and store is not None:
                try:
                    frame = store.frame(str(fallback_name))
                except Exception:                                # noqa: BLE001
                    frame = None
                if frame is not None and len(frame):
                    frames.append((str(fallback_name), frame))
        if not frames:
            try:
                frames = list(self._local_frames_for_strategy(
                    str(fallback_name or ''), int(fallback_cell or 0)))
            except Exception:                                    # noqa: BLE001
                frames = []
        return frames

    def _refresh_local_overlays(self, page: str = '') -> None:
        """本地数据切换 / 重采样后，后台按新 frame 重算本页只读叠加 ✓"""
        from . import personal as _pi
        from . import strategy_overlay as _overlay
        page = str(page or getattr(self, '_active_local_page', '') or '')
        records = list((getattr(self, '_local_overlays', None)
                        or {}).get(page) or [])
        if not records:
            return
        frames: list = self._local_overlay_frames(page)
        if not frames:
            for record in records:
                name = str(record.get('symbol') or '')
                if not name:
                    continue
                frames = self._local_overlay_frames(
                    page, fallback_name=name)
                if frames:
                    break
        if not frames:
            return
        jobs = getattr(self, '_overlay_jobs', None)
        if not isinstance(jobs, dict):
            jobs = self._overlay_jobs = {}
        raw_bg = str(os.environ.get(
            'MINIBT_DESK_OVERLAY_REFRESH_ASYNC') or '').strip()
        if raw_bg:
            background = raw_bg.lower() not in ('0', 'false', 'off', 'no')
        else:
            background = not os.environ.get('PYTEST_CURRENT_TEST')
        ran_sync = False
        for record in records:
            key = str(record.get('key') or '')
            path = str(record.get('path') or '')
            if not key or not path or not os.path.isfile(path):
                continue
            cls = record.get('cls')
            if cls is None:
                try:
                    module = _pi._import_file(path)
                    classes = (_overlay.classes_of(module).get('strategy')
                               or [] if module is not None else [])
                    cls = _pick_strategy_class(
                        classes, str(record.get('class') or ''))
                except Exception:                                # noqa: BLE001
                    cls = None
            if cls is None:
                continue
            target_name = str(record.get('symbol') or '')
            pair = next((item for item in frames
                         if str(item[0]) == target_name), frames[0])
            main_symbol, main_frame = str(pair[0]), pair[1]
            job_key = f'local-refresh:{page}:{key}'
            job = int(jobs.get(job_key) or 0) + 1
            jobs[job_key] = job
            params = dict(record.get('params') or {}) or None

            def work(_record=record, _cls=cls, _frames=frames,
                     _main_frame=main_frame, _main_symbol=main_symbol,
                     _params=params, _key=key, _job=job,
                     _job_key=job_key) -> None:
                try:
                    result = _overlay.run_overlay(
                        _main_frame, _cls, _main_symbol, 60, replay=False,
                        overlay=True, frames=_frames, params=_params)
                except Exception as error:                   # noqa: BLE001
                    result = {'ok': False, 'error': repr(error)}
                self._queue_overlay_result({
                    'kind': 'local_update', 'page': page, 'key': _key,
                    'job_key': _job_key, 'job': _job,
                    'symbol': _main_symbol, 'cls': _cls,
                    'result': result,
                })

            if background:
                try:
                    threading.Thread(
                        target=work,
                        name=f'local-overlay-refresh-{page}',
                        daemon=True).start()
                    continue
                except Exception:                            # noqa: BLE001
                    ...
            work()
            ran_sync = True
        if ran_sync:
            self._drain_overlay_results()

    def _on_local_add_overlay(self, payload=None) -> None:
        """把策略以**只读叠加**的方式加进来（同一个页面可以叠多个 ✓）

        只重跑 `__init__`（纯指标线），**不跑 `next()`、不碰账户**；
        后台线程计算，结果交回主线程应用（不卡 GUI 主线程）✓
        """
        from . import personal as _pi
        from . import strategy_overlay as _overlay
        payload = payload or {}
        path = str(payload.get('path') or '')
        name = str(payload.get('symbol') or '')
        cell = max(0, int(payload.get('cell') or 0))
        page = (str(payload.get('page') or '')
                or str(getattr(self, '_active_local_page', '') or ''))
        if not path or not os.path.isfile(path):
            self.push(_protocol.patch_toast('文件不存在', 'warning'))
            return
        if not name:
            self.push(_protocol.patch_toast('先选择本地数据再加只读叠加',
                                            'warning'))
            return
        module = _pi._import_file(path)
        classes = (_overlay.classes_of(module).get('strategy') or []
                   if module is not None else [])
        if not classes:
            message = ('这个文件里没有 Strategy 类（只读叠加只认策略）'
                       ' —— 普通指标请用「加到图表」')
            self.push_log(message, 'warning')
            self.push(_protocol.patch_toast(message, 'warning'))
            return
        cls = _pick_strategy_class(classes,
                                   str(payload.get('strategy') or ''))
        strategy_params = (dict(payload.get('strategy_params'))
                           if isinstance(payload.get('strategy_params'), dict)
                           else None)
        frames = self._local_overlay_frames(
            page, fallback_name=name, fallback_cell=cell)
        # 指定格对应帧优先作为主 frame ✓
        frame = None
        resampled = (getattr(self, '_local_resampled_frames', None)
                     or {}).get((page, int(cell)))
        if isinstance(resampled, dict) and str(
                resampled.get('name') or '') == name:
            frame = resampled.get('frame')
        if frame is None:
            for pair in frames:
                if str(pair[0]) == str(name):
                    frame = pair[1]
                    break
        if frame is None and frames:
            frame = frames[0][1]
        if frame is None or len(frame) == 0:
            self.push(_protocol.patch_toast(f'{name} 还没加载，先打开一次图表',
                                            'warning'))
            return
        class_name = str(getattr(cls, '__name__', '') or '策略')
        job_key = f'local:{page}:{os.path.abspath(path)}|{class_name}'
        jobs = getattr(self, '_overlay_jobs', None)
        if not isinstance(jobs, dict):
            jobs = self._overlay_jobs = {}
        job = int(jobs.get(job_key) or 0) + 1
        jobs[job_key] = job

        def work() -> None:
            try:
                result = _overlay.run_overlay(
                    frame, cls, name, 60, replay=False, overlay=True,
                    frames=frames or None, params=strategy_params)
            except Exception as error:                           # noqa: BLE001
                result = {'ok': False, 'error': repr(error)}
            self._queue_overlay_result({
                'kind': 'local', 'job_key': job_key, 'job': job,
                'page': page, 'symbol': name, 'cell': cell, 'path': path,
                'cls': cls, 'class_name': class_name,
                'strategy_params': strategy_params, 'result': result,
            })

        background = not os.environ.get('PYTEST_CURRENT_TEST')
        if background:
            try:
                threading.Thread(target=work, name=f'local-overlay-{class_name}',
                                 daemon=True).start()
                self.push_log(
                    f'只读叠加 {class_name} 正在后台计算（不跑 next，界面不卡）…',
                    'info')
                return
            except Exception:                                    # noqa: BLE001
                ...
        work()
        self._drain_overlay_results()

    def _on_realtime_add_overlay(self, payload=None) -> None:
        """实时图表只读叠加（像指标一样只算线 → 后台算 + 随 K 线刷新）✓"""
        from . import personal as _pi
        from . import strategy_overlay as _overlay
        payload = payload or {}
        path = str(payload.get('path') or '')
        if not path or not os.path.isfile(path):
            self.push(_protocol.patch_toast('文件不存在', 'warning'))
            return
        symbol = str(payload.get('symbol') or '')
        if symbol not in self.tabs:
            symbol = (str(getattr(self, 'last_symbol', '') or '')
                      or next(iter(self.tabs or {}), ''))
        if not symbol and self.tabs:
            symbol = next(iter(self.tabs), '')
        if not symbol:
            self.push(_protocol.patch_toast('先打开实时图表再加只读叠加',
                                            'warning'))
            return
        page = str(payload.get('page') or '') or f'chart:{symbol}'
        info = (self._page_info(page, symbol) if page
                else self.tabs.setdefault(symbol, {}))
        cycle = int(info.get('cycle') or 60)
        module = _pi._import_file(path)
        classes = (_overlay.classes_of(module).get('strategy') or []
                   if module is not None else [])
        if not classes:
            message = ('这个文件里没有 Strategy 类（只读叠加只认策略）'
                       ' —— 普通指标请用「加到图表」')
            self.push_log(message, 'warning')
            self.push(_protocol.patch_toast(message, 'warning'))
            return
        cls = _pick_strategy_class(classes,
                                   str(payload.get('strategy') or ''))
        strategy_params = (dict(payload.get('strategy_params'))
                           if isinstance(payload.get('strategy_params'), dict)
                           else None)
        # 在主线程取帧（tqsdk 不在后台线程碰）→ 后台只做纯计算 ✓
        frames = self._strategy_frames_for_chart(symbol, info, cls, path)
        if not frames:
            frame = self._strategy_frame(symbol, info, cycle)
            if frame is not None:
                frames = [(symbol, frame)]
        try:
            from .strategy_plan import analyze as _plan
            contracts = [str(item) for item in
                         (_plan(path).get('contracts') or []) if str(item)]
        except Exception:                                        # noqa: BLE001
            contracts = []
        known = {str(name) for name, _frame in frames}
        for contract in contracts:
            if contract in known:
                continue
            try:
                real = self._resolve_realtime_contract(contract, info)
            except Exception:                                    # noqa: BLE001
                real = contract
            frame = self._strategy_frame(real, info, cycle)
            if frame is not None:
                frames.append((real, frame))
                known.add(real)
        if not frames:
            self.push_log(f'只读叠加 {cls.__name__}：当前图表还没有可用 K 线',
                          'warning')
            self.push(_protocol.patch_toast('当前图表没有 K 线数据', 'warning'))
            return
        main_symbol, main_frame = str(frames[0][0] or symbol), frames[0][1]
        class_name = str(getattr(cls, '__name__', '') or '策略')
        key_id = f'{os.path.abspath(path)}|{class_name}'
        job_key = f'realtime:{page}:{key_id}'
        jobs = getattr(self, '_overlay_jobs', None)
        if not isinstance(jobs, dict):
            jobs = self._overlay_jobs = {}
        job = int(jobs.get(job_key) or 0) + 1
        jobs[job_key] = job

        def work() -> None:
            try:
                result = _overlay.run_overlay(
                    main_frame, cls, main_symbol, cycle, replay=False,
                    overlay=True, frames=frames, params=strategy_params)
            except Exception as error:                           # noqa: BLE001
                result = {'ok': False, 'error': repr(error)}
            self._queue_overlay_result({
                'kind': 'realtime', 'job_key': job_key, 'job': job,
                'page': page, 'symbol': symbol, 'main_symbol': main_symbol,
                'cycle': cycle, 'path': path, 'cls': cls,
                'class_name': class_name,
                'strategy_params': strategy_params, 'result': result,
            })

        background = not os.environ.get('PYTEST_CURRENT_TEST')
        if background:
            try:
                threading.Thread(
                    target=work, name=f'realtime-overlay-{class_name}',
                    daemon=True).start()
                self.push_log(
                    f'只读叠加 {class_name} 正在后台计算（不跑 next，界面不卡）…',
                    'info')
                return
            except Exception:                                    # noqa: BLE001
                ...
        work()
        self._drain_overlay_results()

    def _apply_realtime_overlay_result(self, item: dict) -> None:
        from . import strategy_overlay as _overlay
        job_key = str(item.get('job_key') or '')
        job = int(item.get('job') or 0)
        jobs = getattr(self, '_overlay_jobs', None) or {}
        if job_key and jobs.get(job_key) != job:
            return
        result = dict(item.get('result') or {})
        cls = item.get('cls')
        path = str(item.get('path') or '')
        page = str(item.get('page') or '')
        symbol = str(item.get('symbol') or '')
        main_symbol = str(item.get('main_symbol') or symbol)
        cycle = int(item.get('cycle') or 60)
        if not result.get('ok'):
            message = (f'只读叠加 {getattr(cls, "__name__", "策略")} 失败：'
                       f'{result.get("error")}')
            self.push_log(message, 'error')
            self.push(_protocol.patch_toast(message, 'warning'))
            return
        class_name = str(getattr(cls, '__name__', '') or
                         (item.get('class_name') or '策略'))
        abs_path = os.path.abspath(path)
        strategy_params = item.get('strategy_params')
        ov_params = (result.get('params') or strategy_params
                     or _overlay.strategy_params_dict(None, cls))
        ov_meta = (result.get('paramMeta')
                   or _overlay.strategy_param_meta(cls, ov_params))
        record = {
            'name': str(result.get('name') or class_name),
            'class': class_name,
            'key': f'{abs_path}|{class_name}',
            'path': path,
            'items': list(result.get('items') or []),
            'groups': dict(result.get('groups') or {}),
            'params': dict(ov_params or {}),
            'paramMeta': dict(ov_meta or {}),
            'symbol': main_symbol,
            'page_symbol': symbol,
            'page': page,
            'cycle': cycle,
            'runner': result.get('runner'),
            '_gen': 0,
            '_seq': 0,
            '_bar_key': None,
            '_at': 0.0,
        }
        store = getattr(self, '_realtime_overlays', None)
        if not isinstance(store, dict):
            store = self._realtime_overlays = {}
        before = list(store.get(page) or [])
        kept = [entry for entry in before
                if str((entry or {}).get('key') or '') != record['key']]
        reloaded = len(kept) != len(before)
        kept.append(record)
        store[page] = kept
        info = (self._page_info(page, symbol) if page
                else self.tabs.setdefault(symbol, {}))
        self._push_indicator(self.indicator_payload(symbol, page=page), info)
        self._push_cell_indicators(symbol, info, page=page)
        verb = '已重新加载只读叠加' if reloaded else '已加只读叠加'
        self.push_log(
            f'{verb}：{record["name"]}（{len(record["items"])} 条线，'
            '后台只算不交易）', 'success')
        self.push(_protocol.patch_toast(
            ('只读叠加已重新加载：' if reloaded else '只读叠加：')
            + str(record['name']), 'success'))
        if hasattr(self, '_push_strategy_manage_rows'):
            self._push_strategy_manage_rows()

    def _apply_realtime_overlay_update(self, item: dict,
                                       defer_push: bool = False) -> None:
        page = str(item.get('page') or '')
        key = str(item.get('key') or '')
        runner = item.get('runner')
        record = None
        store = getattr(self, '_realtime_overlays', None) or {}
        for entry in store.get(page) or []:
            if str((entry or {}).get('key') or '') == key:
                record = entry
                break
        if not isinstance(record, dict) or record.get('runner') is not runner:
            return
        if int(record.get('_gen') or 0) != int(item.get('gen') or 0):
            return
        outcome = item.get('outcome') or {}
        if not outcome.get('ok'):
            return
        result = outcome.get('result')
        if not isinstance(result, dict):
            return
        record['items'] = list(result.get('items') or [])
        record['groups'] = dict(result.get('groups') or {})
        if result.get('params') is not None:
            record['params'] = dict(result.get('params') or {})
        if result.get('paramMeta') is not None:
            record['paramMeta'] = dict(result.get('paramMeta') or {})
        symbol = str(item.get('symbol') or record.get('page_symbol') or '')
        info = (self._page_info(page, symbol) if page
                else self.tabs.setdefault(symbol, {}))
        if defer_push:
            # ★ 第 78 轮：tick 开头先写回记录，等本拍 `_refresh_tabs` /
            #   `_refresh_page_cell0_sidecars` 的常规补丁把新叠加线一起
            #   推出去；避免同拍叠加补丁 + 主刷新补丁两条 ✓
            info['_overlay_pending_push'] = True
            deferred = getattr(self, '_overlay_deferred_pages', None)
            if not isinstance(deferred, dict):
                deferred = self._overlay_deferred_pages = {}
            deferred[page or f'chart:{symbol}'] = (symbol, info)
            return
        self._push_indicator(self.indicator_payload(symbol, page=page), info)
        self._push_cell_indicators(symbol, info, page=page)

    def _update_realtime_overlays(self, symbol: str, info: dict, frame,
                                  main_symbol: str = '',
                                  only_page: str = '') -> None:
        """实时只读叠加随行情在后台刷新（和指标同频率；不占 GUI 主线程）✓

        覆盖规范页 `chart:X` 与同合约追加页 `chart:X~2`（按页各自维护叠加）✓
        """
        store = getattr(self, '_realtime_overlays', None) or {}
        if not store or frame is None:
            return
        now = time.monotonic()
        interval = self._chart_update_interval_ms() / 1000.0
        base_page = f'chart:{symbol}'
        only_page = str(only_page or '')
        if only_page:
            # ★ 第 65 轮：早停分支只刷新发生变化的那一页（第 2 页 cell0 独立
            #   合约 / 周期）→ 不重复碰规范页与其它页 ✓
            pages = [only_page] if store.get(only_page) else []
        else:
            try:
                pages = [p for p in self._pages_of(symbol)
                         if store.get(p)] or [base_page]
            except Exception:                                # noqa: BLE001
                pages = [base_page]
            if base_page not in pages and store.get(base_page):
                pages.insert(0, base_page)
        for page in pages:
            records = store.get(page)
            if not records:
                continue
            page_info = (info if page == base_page
                         else self._page_info(page, symbol))
            page_layout = (page_info.get('layout') or {}) if isinstance(
                page_info, dict) else {}
            layout_syms = [str(item or '') for item in
                           (page_layout.get('symbols') or [])]
            page_main = layout_syms[0] if layout_syms and layout_syms[0] \
                else str(main_symbol or symbol or '')
            focus = str(page_main or symbol or '')
            canonical_main = str(main_symbol or symbol or '')
            # ★ 第 64 轮：第 2 页 cell0 换了别的合约时，不能拿规范页 K 线
            #   给本页只读叠加做更新（图上是 l2705，叠加却按 l2701 算 ✗）✓
            try:
                from .strategy_runner import _same_contract
            except Exception:                                    # noqa: BLE001
                def _same_contract(left, right):
                    return str(left or '') == str(right or '')
            page_uses_own_frame = bool(
                page != base_page and page_main and canonical_main
                and not _same_contract(page_main, canonical_main))
            for record in list(records):
                runner = record.get('runner')
                if runner is None or getattr(runner, '_disposed', False):
                    continue
                if now - float(record.get('_at') or 0.0) < interval:
                    continue
                rec_symbol = str(record.get('symbol') or focus)
                use_frame = frame
                same = _same_contract(rec_symbol, focus)
                if not same or page_uses_own_frame:
                    use_frame = self._strategy_frame(
                        rec_symbol, page_info,
                        int(record.get('cycle') or
                            page_info.get('cycle') or info.get('cycle') or 60))
                if use_frame is None or len(use_frame) == 0:
                    continue
                try:
                    stamp = int(use_frame['datetime'].iloc[-1])
                    close = round(float(use_frame['close'].iloc[-1]), 6)
                    bar_key = (stamp, close, len(use_frame))
                except Exception:                            # noqa: BLE001
                    continue
                if record.get('_bar_key') == bar_key:
                    record['_at'] = now
                    continue
                record['_bar_key'] = bar_key
                record['_at'] = now
                try:
                    frames = self._strategy_update_frames(
                        runner, rec_symbol, page_info, use_frame)
                except Exception:                            # noqa: BLE001
                    continue
                gen = int(record.get('_gen') or 0) + 1
                record['_gen'] = gen
                key = str(record.get('key') or '')
                tab_symbol = str(record.get('page_symbol') or symbol)

                def done(outcome, page_ref=page, key_ref=key, run=runner,
                         gen_ref=gen, symbol_ref=tab_symbol,
                         rec_symbol_ref=rec_symbol):
                    self._queue_overlay_result({
                        'kind': 'realtime_update', 'page': page_ref,
                        'key': key_ref, 'runner': run, 'gen': gen_ref,
                        'symbol': symbol_ref, 'rec_symbol': rec_symbol_ref,
                        'outcome': outcome,
                    })

                try:
                    seq = runner.submit_live_update(frames, done)
                except Exception:                            # noqa: BLE001
                    seq = 0
                if seq:
                    record['_seq'] = int(seq)

    def _remove_realtime_overlay(self, name: str = '', page: str = '') -> bool:
        store = getattr(self, '_realtime_overlays', None) or {}
        pages = [str(page)] if page else list(store)
        removed = False
        touched = []
        removed_jobs = []
        for key in pages:
            records = list(store.get(key) or [])
            kept = []
            for item in records:
                same = bool(name) and (
                    str(item.get('key') or '') == name
                    or (not item.get('key')
                        and str(item.get('name') or '') == name))
                if same:
                    removed = True
                    rec_key = str(item.get('key') or '')
                    if rec_key:
                        removed_jobs.append(
                            f'realtime:{key}:{rec_key}')
                    runner = item.get('runner')
                    if runner is not None and callable(
                            getattr(runner, 'dispose', None)):
                        try:
                            runner.dispose()
                        except Exception:                    # noqa: BLE001
                            ...
                else:
                    kept.append(item)
            if kept:
                store[key] = kept
            else:
                store.pop(key, None)
            if len(kept) != len(records):
                touched.append(key)
        if not removed:
            return False
        for key in touched:
            if not removed_jobs:
                self._invalidate_overlay_jobs(key)
            else:
                self._invalidate_overlay_job_keys(
                    [item for item in removed_jobs
                     if item.startswith(f'realtime:{key}:')])
            symbol = key[len('chart:'):] if key.startswith('chart:') else ''
            if symbol:
                try:
                    info = self._page_info(key, symbol)
                    # 第 79 轮：已删的叠加不再参与本拍延迟兜底推送 ✓
                    if isinstance(info, dict):
                        info.pop('_overlay_pending_push', None)
                except Exception:                                # noqa: BLE001
                    ...
            self.push(self.indicator_payload(symbol, page=key))
            if symbol:
                try:
                    info = self._page_info(key, symbol)
                    self._push_cell_indicators(symbol, info, page=key)
                except Exception:                                # noqa: BLE001
                    ...
        if hasattr(self, '_push_strategy_manage_rows'):
            self._push_strategy_manage_rows()
        return True

    def _security_provider_frame(self, target: str, cycle: int,
                                 length: int, field: str):
        """A7：实时 feed 优先，缺字段 / 无行情时回退本地 CSV（含 sidecar / 重采样）✓"""
        frame = None
        feed = None
        try:
            feed = pick_feed(getattr(self, 'feeds', None) or [], target)
        except Exception:                                        # noqa: BLE001
            feed = None
        if feed is not None:
            try:
                available = getattr(feed, 'available', None)
                ok = bool(available()) if callable(available) else True
            except Exception:                                    # noqa: BLE001
                ok = False
            if ok:
                try:
                    frame = feed.klines(target, int(cycle or 60),
                                        int(length or 500))
                except Exception:                                # noqa: BLE001
                    frame = None
        need_local = frame is None or len(frame) == 0
        if not need_local:
            try:
                from . import security as _security
                wanted = _security.canonical_field(field)
                cols = {_security.canonical_field(item)
                        for item in getattr(frame, 'columns', [])}
                if wanted not in cols and wanted in (
                        'open_interest', 'funding_rate',
                        'mark_price', 'index_price'):
                    need_local = True
            except Exception:                                    # noqa: BLE001
                ...
        if need_local:
            try:
                from . import security as _security
                local_frame = _security._default_local_provider(
                    target, int(cycle or 60), int(length or 500),
                    field=str(field or 'close'))
                if local_frame is not None and len(local_frame):
                    frame = local_frame
            except Exception:                                    # noqa: BLE001
                ...
        return frame


    def _security_provider(self):
        """A7：个人指标 / 策略运行时 request.security 的 Desk provider ✓

        增加短 TTL 帧缓存（重复 request_security 不重复拉取）、异常隔离（取数失败
        不中断指标 / 刷新）、慢 provider 降频 + 耗时日志，以及可选的单次计算时间
        预算（``MINIBT_SECURITY_TIMEOUT`` 秒；仅阻止后续取数）。
        """
        started = time.monotonic()
        budget = 0.0
        raw_budget = getattr(self, '_security_timeout', None)
        if raw_budget is None:
            try:
                raw_budget = os.environ.get('MINIBT_SECURITY_TIMEOUT')
            except Exception:                                    # noqa: BLE001
                raw_budget = ''
        try:
            budget = max(0.0, float(raw_budget or 0))
        except (TypeError, ValueError):
            budget = 0.0
        cache_limit = 128

        def provider(symbol, cycle=60, length=500, field='close',
                     provider_key=''):
            target = str(symbol or '')
            if not target:
                return None
            try:
                cycle_i = max(1, int(cycle or 60))
                length_i = max(1, int(length or 500))
            except (TypeError, ValueError):
                cycle_i, length_i = 60, 500
            field_name = str(field or 'close')
            key = (target, cycle_i, length_i, field_name)
            cache = getattr(self, '_security_frame_cache', None)
            if cache is None:
                cache = self._security_frame_cache = {}
            now = time.monotonic()
            entry = cache.get(key)
            if isinstance(entry, dict):
                ttl = float(entry.get('ttl') or 0.0)
                if now - float(entry.get('at') or 0.0) < ttl:
                    cache.pop(key, None)
                    cache[key] = entry                   # LRU：命中移到末尾
                    return entry.get('frame')
            if budget and now - started > budget:
                logged = getattr(self, '_security_budget_logged', None)
                if logged is None:
                    logged = self._security_budget_logged = set()
                if key not in logged and len(logged) < 200:
                    logged.add(key)
                    try:
                        self.push_log(
                            f'[security] 取数超过时间预算，已跳过 '
                            f'{target}/{cycle_i}s/{field_name}', 'warning')
                    except Exception:                            # noqa: BLE001
                        ...
                return entry.get('frame') if isinstance(entry, dict) else None
            t0 = time.monotonic()
            try:
                frame = self._security_provider_frame(
                    target, cycle_i, length_i, field_name)
            except Exception as error:                           # noqa: BLE001
                frame = None
                try:
                    self.push_log(
                        f'[security] {target} 取数失败：{error!r}', 'warning')
                except Exception:                                # noqa: BLE001
                    ...
            elapsed = time.monotonic() - t0
            ttl = 2.0
            if elapsed >= 0.25:
                ttl = min(10.0, 2.0 + elapsed * 2.0)
                slow_log = getattr(self, '_security_slow_log', None)
                if slow_log is None:
                    slow_log = self._security_slow_log = {}
                if now - float(slow_log.get(key) or 0.0) >= 30.0:
                    slow_log[key] = now
                    while len(slow_log) > 256:
                        slow_log.pop(next(iter(slow_log)), None)
                    try:
                        self.push_log(
                            f'[security] {target}/{cycle_i}s 取数耗时 '
                            f'{elapsed * 1000:.0f}ms，已降频缓存', 'warning')
                    except Exception:                            # noqa: BLE001
                        ...
            cache.pop(key, None)
            cache[key] = {'frame': frame, 'at': time.monotonic(), 'ttl': ttl}
            while len(cache) > cache_limit:
                cache.pop(next(iter(cache)), None)
            return frame
        return provider

    def _local_strategy_job_key(self, name: str, page: str = '') -> str:
        """本地策略后台任务 key：有页签 id 就用页签 id，否则退回 CSV 名 ✓

        多开本地图表加载同一份 CSV 时，各页任务互不覆盖；旧调用方（page=''）
        仍用 CSV 名，保持兼容 ✓
        """
        return str(page or name or '')

    def _cancel_local_strategy_jobs(self, *keys) -> None:
        """作废本地策略后台任务 + 清理完成标记（删除 / 换策略 / 清页时调用）✓"""
        jobs = getattr(self, '_local_strategy_jobs', None)
        done = getattr(self, '_local_strategy_done', None)
        for raw in keys:
            key = str(raw or '')
            if not key:
                continue
            if isinstance(jobs, dict):
                jobs.pop(key, None)
            if isinstance(done, dict):
                done.pop(key, None)

    def _remove_local_strategy(self, target: str) -> bool:
        """删本地图表策略：**同一策略的所有合约格**一起删（指标保留）✓"""
        target = str(target or '')
        strategies = getattr(self, '_local_strategies', {}) or {}
        record = strategies.get(target) or {}
        # ★ 第 83 轮：即使策略还没算完（`_local_strategies` 无记录），
        #   删除也要先作废该页 / 该 CSV 的后台任务，避免删完又被回调加回来 ✓
        self._cancel_local_strategy_jobs(
            target, self._local_page_of(target) if target else '')
        if not record:
            # ★ 老行 / 直接传 CSV 名或策略名：按记录内容找一条 ✓
            for candidate in strategies.values():
                candidate = candidate or {}
                groups = candidate.get('groups') or {}
                if target and (target in (
                        str(candidate.get('symbol') or ''),
                        str(candidate.get('name') or ''),
                        str(candidate.get('path') or ''))
                        or target in groups):
                    record = candidate
                    break
        label = str(record.get('name') or '')
        path = str(record.get('path') or '')
        if not label and not path:
            return False
        removed = []
        removed_pages: dict[str, str] = {}
        csv_names: list[str] = []
        for key, item in list(strategies.items()):
            item = item or {}
            if ((label and str(item.get('name') or '') == label)
                    or (path and str(item.get('path') or '') == path)):
                strategies.pop(key, None)
                removed.append(str(key))
                removed_pages[str(key)] = str((item or {}).get('page') or '')
                for csv_name in list((item or {}).get('groups') or {}):
                    if csv_name and csv_name not in csv_names:
                        csv_names.append(str(csv_name))
                symbol = str((item or {}).get('symbol') or '')
                if symbol and symbol not in csv_names:
                    csv_names.append(symbol)
                getattr(self, '_local_strategy_of', {}).pop(key, None)
        runners = getattr(self, '_local_runners', {}) or {}
        if label:
            runners.pop(label, None)
        # 作废还在后台计算的「加到图表」任务，避免删完又被回调加回来 ✓
        cancel_keys = list(csv_names) + list(removed)
        cancel_keys.extend(p for p in removed_pages.values() if p)
        self._cancel_local_strategy_jobs(*cancel_keys)
        for name in csv_names:
            try:
                self.local_store().set_strategy(name, None)
            except Exception:                                # noqa: BLE001
                ...
        if not removed:
            return False
        # 所有加载过的格子都重推（策略线在 payload 里，删掉后自然消失 ✓）
        cells = getattr(self, '_local_cell_names', {}) or {}
        pushed = set()
        for index, cell_name in cells.items():
            self.push(self._local_indicator_payload(
                cell_name, int(index),
                page=removed_pages.get(str(removed[0])) or ''))
            pushed.add(str(cell_name))
        for name in csv_names:
            if name not in pushed:
                self.push(self._local_indicator_payload(
                    name, 0, page=removed_pages.get(str(removed[0])) or ''))
        self.push_log(f'已删除本地图表策略：{label or target}', 'info')
        if hasattr(self, '_push_strategy_manage_rows'):
            self._push_strategy_manage_rows()
        return True

    @staticmethod
    def _base_indicator_entries(entries: list) -> list:
        """布局里存的是**指标级 / 线条级 key**，统一还原成目录基础 key。

        * 同一指标的多条线（`pta_adx:adxx / pta_adx:adxr` 或内置
          `KDJ_K / KDJ_D / KDJ_J`）合并成一份配置；
        * **同名同参数的多实例**（如 3 根 `kand.sma`，第 2/3 个带
          `uid=2/3` 或旧布局里重复的同一个 key）必须全部保留，不能
          去重成 1 个 —— 保存布局要按原图表的每个指标实例完整保存 ✓
        """
        from . import indicators as _ind
        builtin = _ind.known_keys()
        parsed = []
        for entry in entries or []:
            if not isinstance(entry, dict):
                continue
            raw = str(entry.get('key') or '')
            if not raw:
                continue
            if raw.startswith(('editor:', 'st:', 'rl:', 'research:')):
                continue
            key, uid = _indicator_split(raw)
            # 前端布局保存会单独带 uid（key 只存基础 key）；优先取它 ✓
            if not uid:
                uid = str(entry.get('uid') or '').strip()
            if key.startswith('tv:'):
                base = ':'.join(key.split(':')[:2])
            elif key.startswith('pi:'):
                # `pi:cat/name` 本身只有一个冒号，不能误剥成 `pi` ✓
                base = (key.rsplit(':', 1)[0]
                        if key.count(':') >= 2 else key)
            else:
                base = key.split(':', 1)[0]
                line_base, line_params = _IndicatorCommands._builtin_line_key(
                    base, builtin)
                if line_base:
                    base = line_base
                    if line_params and not (entry.get('params') or {}):
                        record_params = dict(entry.get('params') or {})
                        record_params.update(line_params)
                        entry = {**entry, 'params': record_params}
            parsed.append({
                'base': base,
                'uid': str(uid or ''),
                'raw': raw.strip().lower(),
                'entry': entry,
            })
        used_uids: dict[str, set] = {}
        for item in parsed:
            base, uid = item['base'], item['uid']
            bucket = used_uids.setdefault(base, set())
            if uid:
                bucket.add(uid)
        out = []
        seen: set = set()
        raw_seen: dict[str, set] = {}
        for item in parsed:
            base, uid, raw = item['base'], item['uid'], item['raw']
            record = dict(item['entry'])
            if uid:
                ident = (base, uid)
                if ident in seen:
                    continue
                seen.add(ident)
                record['key'] = f'{base}#{uid}'
                record['uid'] = uid
                out.append(record)
                continue
            raws = raw_seen.setdefault(base, set())
            if raw in raws:
                # 同一个 key 重复出现 = 同名同参数的另一个实例：
                # 按原图表的实例顺序补上 #2 / #3 …，不能丢掉 ✓
                bucket = used_uids.setdefault(base, set())
                number = 2
                while str(number) in bucket:
                    number += 1
                new_uid = str(number)
                bucket.add(new_uid)
                seen.add((base, new_uid))
                record['key'] = f'{base}#{new_uid}'
                record['uid'] = new_uid
                out.append(record)
                continue
            if raws:
                # 同一指标的其它**线条** key（如 MACD_DIF / MACD_DEA）：
                # 配置合并成一份，样式仍由原始 entry 处理（沿用旧行为）✓
                continue
            raws.add(raw)
            seen.add((base, ''))
            record['key'] = base
            record.pop('uid', None)
            out.append(record)
        return out


    def local_price_tick(self, symbol: str):
        """合约最小变动价位（**只读本地缓存，绝不发请求** ✓）

        来源（按顺序，全部本地）：
        1. 最近报价行 `_last_rows`（有行就有 tick）；
        2. tqsdk **已经下载好的**合约字典 `api._data['symbols'] / ['quotes']`
           （`query_symbol_info` 自带 `price_tick`）。

        为什么要看第 2 个：以前只认报价行 → **不在自选 / 没订阅的合约**
        （实盘持仓最常见）拿不到 tick → 小数位一律退回 2 位 →
        持仓 / 委托 / 成交表里 `ag2612` 显示 `13974.00`，而报价页是 `13974`
        （用户实测：同一个合约，表格和报价页小数位不一样 ✗）。
        实盘里 `get_quote()` 会阻塞几十秒甚至弄坏 `ins_query` 通道，所以
        **不能**为了几个小数位联网 —— 读 `api._data` 是零成本、零请求 ✓。
        """
        symbol = str(symbol or '')
        if not symbol:
            return None
        tick = _num_local(
            (self._last_rows.get(symbol) or {}).get('price_tick'))
        if tick:
            return tick
        bare = symbol.split('.')[-1]
        # ① 报价行里找同合约（持仓给的是 `rb2610`，报价行键是 `SHFE.rb2610` ✓）
        for key, item in list(self._last_rows.items()):
            if key == symbol or str(key).split('.')[-1] == bare:
                tick = _num_local((item or {}).get('price_tick'))
                if tick:
                    return tick
        # ② tqsdk 本地合约字典（不联网）：先精确，再按裸代码扫一遍
        api = getattr(getattr(self, 'futures', None), 'api', None)
        data = getattr(api, '_data', None)
        if not isinstance(data, Mapping):
            return None
        for bucket in ('symbols', 'quotes'):
            table = data.get(bucket)
            if not isinstance(table, Mapping):
                continue
            item = table.get(symbol)
            if item is None:
                for key, value in list(table.items()):
                    if str(key).split('.')[-1] == bare:
                        item = value
                        break
            tick = _num_local(_field_local(item, 'price_tick'))
            if tick:
                return tick
        return None


    def _clear_local_page_strategies(self, name: str, also=None,
                                     page: str = '') -> list[str]:
        """清掉**当前本地图表页**上的策略（布局 / 指标保留 ✓）

        「一个页面只放一个策略」：重新「加到图表」（同一个或另一个策略）时
        先把上一个策略的线 / runner / 落盘记录清掉。以前只清「与新策略同名」
        的记录 → 多合约策略的画在别的格子 / 别的 CSV 上时，旧线会残留 ✗

        `also`：额外的数据名（自动布局会改写 `_local_cell_names`，所以调用方
        要先把**旧**格子名传进来，否则旧格子的策略清不到 ✓）
        """
        names = {str(name or '')}
        source = (also if also is not None
                  else (getattr(self, '_local_cell_names', {}) or {}).values())
        names.update(str(item) for item in source if item)
        if page:
            names.add(str(page))          # 按「页」存的策略记录 ✓
        # ★ 第 83 轮：清页 / 换策略时先作废本页后台任务（即使旧策略还没
        #   算完、`_local_strategies` 无记录，也要作废）✓
        cancel_keys = set(names)
        if page:
            cancel_keys.add(self._local_strategy_job_key(name, page))
        self._cancel_local_strategy_jobs(*cancel_keys)
        strategies = getattr(self, '_local_strategies', {}) or {}
        removed = [item for item in names if item in strategies]
        if not removed:
            return []
        for item in removed:
            record = strategies.pop(item, None) or {}
            getattr(self, '_local_strategy_of', {}).pop(item, None)
            getattr(self, '_local_strategy_jobs', {}).pop(item, None)
            getattr(self, '_local_strategy_done', {}).pop(item, None)
            label = str(record.get('name') or '')
            if label:
                getattr(self, '_local_runners', {}).pop(label, None)
            try:
                self.local_store().set_strategy(item, None)
            except Exception:                                # noqa: BLE001
                ...
        # 所有格重推一次（策略线在 payload 里，清掉后自然消失 ✓）
        cells = getattr(self, '_local_cell_names', {}) or {}
        pushed = set()
        for index, cell_name in list(cells.items()):
            self.push(self._local_indicator_payload(str(cell_name),
                                                    int(index), page=page))
            pushed.add(str(cell_name))
        for item in removed:
            if item not in pushed:
                self.push(self._local_indicator_payload(
                    name, 0, page=page))
        self.push_log('已清除上一个策略：' + '、'.join(removed), 'info')
        return removed

    def _local_page_restore(self, snapshot: dict) -> None:
        """回滚：把快照写回去并**重新推补丁**（界面还原到加载前 ✓）"""
        if not isinstance(snapshot, dict):
            return
        key = str(snapshot.get('page') or '')
        store = getattr(self, '_local_indicators', None)
        if store is None:
            store = self._local_indicators = {}
        store[key] = {int(cell): [dict(row) for row in (rows or [])]
                      for cell, rows in (snapshot.get('items') or {}).items()}
        strategies = getattr(self, '_local_strategies', None)
        if strategies is None:
            strategies = self._local_strategies = {}
        if snapshot.get('strategy'):
            strategies[key] = dict(snapshot['strategy'])
        else:
            strategies.pop(key, None)
        research_store = getattr(self, '_local_research_layers', None)
        if not isinstance(research_store, dict):
            research_store = self._local_research_layers = {}
        snapshot_research = snapshot.get('research') or {}
        if isinstance(snapshot_research, dict) and snapshot_research:
            research_store[key] = {int(cell): dict(entry) for cell, entry in
                                   snapshot_research.items()
                                   if isinstance(entry, dict)}
        else:
            research_store.pop(key, None)
        self._local_cell_names = dict(snapshot.get('cells') or {})
        for cell, name in sorted((snapshot.get('cells') or {}).items()):
            if not name:
                continue
            try:
                self.push(self._local_indicator_payload(str(name), int(cell),
                                                        page=key))
            except Exception:                                    # noqa: BLE001
                continue
        try:
            self._on_local_layout({'key': '', 'local': True})
        except Exception:                                        # noqa: BLE001
            pass
        self.push_log('布局加载失败：已回滚到加载前的界面', 'warning')
        self.push(_protocol.patch_toast('布局加载失败，已回滚 ✓', 'warning'))


    def _guess_local_strategy(self, symbols: list[str]) -> str:
        """旧布局只存了 `editor:` 线、没存策略路径 → 按合约静态匹配策略文件 ✓

        只读 AST（`strategy_plan.analyze`），不 import / 不运行用户代码。
        """
        wanted = {str(item) for item in (symbols or []) if str(item)}
        if not wanted:
            return ''
        try:
            from . import personal as _pi
            from .strategy_plan import analyze as _analyze
            folders = [str(item.get('path') or '')
                       for item in _pi.directories() if item.get('path')]
        except Exception:                                        # noqa: BLE001
            return ''
        best: list[tuple] = []
        home = os.path.expanduser('~/.minibt')
        for folder in folders:
            for path in glob.glob(os.path.join(folder, '**', '*.py'),
                                  recursive=True):
                try:
                    contracts = {str(item) for item in
                                 (_analyze(path).get('contracts') or [])}
                except Exception:                                # noqa: BLE001 S112
                    continue
                score = len(wanted & contracts)
                if not score:
                    continue
                # ★ 优先用户自己的 personal 策略，其次按修改时间（最新优先）：
                #   tutorials / 示例目录里常有很多同合约的演示策略，
                #   不能让它们和用户的 test_2.py 打平导致猜不出来 ✓
                personal = os.path.abspath(path).startswith(
                    os.path.abspath(home))
                try:
                    mtime = os.path.getmtime(path)
                except OSError:
                    mtime = 0.0
                best.append((score, personal, mtime, path))
        if not best:
            return ''
        best.sort(key=lambda item: (-item[0], -int(item[1]), -item[2]))
        return best[0][3]

    def _prepare_indicator_instances(self, kind: str, symbol: str,
                                     cycle: int, entries: list,
                                     owner: str, frame,
                                     extra_digest: str = ''):
        """按条目查共享实例：返回 states / 缺失 states / registry / owner ✓"""
        states: list[dict[str, Any]] = []
        try:
            registry = self.indicator_instances()
        except Exception:                                        # noqa: BLE001
            registry = None
        window: Any = ''
        if registry is not None:
            try:
                sig = self._frame_cache_sig(frame)
                window = sig if sig is not None else ''
            except Exception:                                    # noqa: BLE001
                window = ''
        for entry in entries or []:
            raw = str(entry.get('key') or '')
            base, uid = _indicator_split(raw)
            params = dict(entry.get('params') or {})
            ikey = None
            if registry is not None:
                digest = f'{base.upper()}|{uid}'
                if extra_digest:
                    digest = f'{digest}|{extra_digest}'
                ikey = registry.make_key(
                    kind, symbol, int(cycle or 0), digest, params, window)
            states.append({
                'raw': raw, 'base': base, 'uid': uid, 'params': params,
                'key': ikey, 'items': None, 'entry': entry,
            })
        who = str(owner or f'{kind}:{symbol}')
        missing: list[dict[str, Any]] = []
        for state in states:
            if registry is not None and state.get('key') is not None:
                value = registry.get(state['key'])
                if value is not None:
                    registry.touch(who, state['key'])
                    state['items'] = self._copy_indicator_items(value)
                    continue
            missing.append(state)
        return states, missing, registry, who

    def _resolve_realtime_contract(self, name: str, info: dict) -> str:
        """本地名 / 真实代码 → 实时图表里的真实合约 ✓"""
        from .strategy_runner import _same_contract, _same_underlying
        text = str(name or '').strip()
        if not text:
            return ''
        candidates: list[str] = []
        layout = dict((info or {}).get('layout') or {})
        for item in list(layout.get('symbols') or []):
            item = str(item or '')
            if item and item not in candidates:
                candidates.append(item)
        for key in list(getattr(self, 'tabs', {}) or {}):
            key = str(key or '')
            if key and key not in candidates:
                candidates.append(key)
        for item in candidates:
            if _same_contract(item, text):
                return item
        for item in candidates:
            if _same_underlying(item, text):
                return item
        if '.' in text:
            return text                   # 已经是真实合约代码 ✓
        # `pp2609_60` 这种本地名 → 在天勤**本地合约字典**里按品种找 ✓
        feed = getattr(self, 'futures', None)
        if feed is not None:
            for exchange in ('SHFE', 'DCE', 'CZCE', 'CFFEX', 'INE', 'GFEX'):
                try:
                    symbols = feed.contracts_local('FUT', exchange) or []
                except Exception:                            # noqa: BLE001
                    symbols = []
                for symbol in symbols:
                    if _same_underlying(symbol, text):
                        return str(symbol)
        return text

    def _local_page_clear(self, page: str = '') -> None:
        """应用新布局前**清空**这一页：指标 / 策略 / 每格数据名 ✓"""
        key = str(page or '') or str(getattr(self, '_active_local_page', '')
                                     or '')
        names = dict(getattr(self, '_local_cell_names', {}) or {})
        store = getattr(self, '_local_indicators', None)
        if store is None:
            store = self._local_indicators = {}
        cells = store.setdefault(key, {})
        for cell in list(cells.keys()):
            cells[cell] = []
        strategies = getattr(self, '_local_strategies', None)
        if isinstance(strategies, dict):
            strategies.pop(key, None)
        research_store = getattr(self, '_local_research_layers', None)
        if isinstance(research_store, dict):
            research_store.pop(key, None)
        notified = getattr(self, '_local_research_notified', None)
        if isinstance(notified, dict):
            for item_key in list(notified):
                if str(item_key).startswith(f'{key}:'):
                    notified.pop(item_key, None)
        self._local_cell_names = {}
        # 前端也要清（否则旧指标线留在图上 → "两套布局两套指标" ✗）
        for cell, name in names.items():
            if not name:
                continue
            self.push({'type': 'local_indicator', 'symbol': str(name),
                       'cell': int(cell), 'items': [], 'page': key,
                       'strategy': '', 'strategyContracts': []})

    def _local_frames_for_strategy(self, name: str, cell: int = 0):
        """策略要用的 `[(CSV名, frame), …]`（按**格序**，格 1 在最前 ✓）

        * 只有一格 → 就是它自己；
        * 多布局多合约（配对交易）→ 每格一份，`self.klines1/2/…` 依次对应 ✓
        * 某个格子还没加载数据 → 跳过（不影响其它格）
        """
        store = self.local_store()
        cells = getattr(self, '_local_cell_names', {}) or {}
        order = []
        for index in sorted(cells):
            csv_name = str(cells[index] or '')
            if csv_name and csv_name not in order:
                order.append(csv_name)
        if name and name not in order:
            order.append(name)
        out = []
        for csv_name in order:
            try:
                csv_frame = store.frame(csv_name)
            except Exception:                                    # noqa: BLE001
                csv_frame = None
            if csv_frame is not None and len(csv_frame):
                out.append((csv_name, csv_frame))
        return out or [(name, store.frame(name))]


    def _local_dataset_names(self) -> set[str]:
        """本地数据集名称集合（缓存 5 秒，避免频繁扫描 CSV 表头 ✓）"""
        store = getattr(self, '_local_store', None)
        if store is None:
            return set()
        now = time.monotonic()
        cached = getattr(self, '_local_names_cache', None)
        at = float(getattr(self, '_local_names_at', 0.0) or 0.0)
        if isinstance(cached, set) and now - at < 5.0:
            return cached
        names: set[str] = set()
        try:
            names = {str(item.get('name') or '')
                     for item in (store.items() or [])}
            try:
                names |= {str(name) for name
                          in (store.virtual_names() or [])}
            except Exception:                                    # noqa: BLE001
                ...
        except Exception:                                        # noqa: BLE001
            ...
        names.discard('')
        self._local_names_cache = names
        self._local_names_at = now
        return names

    def _finish_indicator_instances(self, states: list,
                                    computed_items, registry,
                                    owner: str) -> list:
        """按原顺序合并缓存 / 新算结果，并把新结果写回共享实例 ✓"""
        pool = list(computed_items or [])
        result: list = []
        for state in states:
            if state.get('items') is not None:
                result.extend(state['items'])
                continue
            part: list = []
            remaining: list = []
            for item in pool:
                if self._indicator_item_matches(
                        item, state.get('base') or '',
                        state.get('uid') or ''):
                    part.append(item)
                else:
                    remaining.append(item)
            pool = remaining
            if part and registry is not None and state.get('key') is not None:
                registry.store(owner, state['key'],
                               self._copy_indicator_items(part))
            result.extend(part)
        if pool:
            result.extend(pool)
        return result


    def _remove_local_overlay(self, name: str = '', page: str = '') -> bool:
        """删只读叠加（`name` 空 = 清掉这一页的全部 ✓）"""
        store_all = getattr(self, '_local_overlays', {}) or {}
        targets = [str(page)] if page else list(store_all)
        removed = False
        removed_jobs = []
        for key in targets:
            records = list(store_all.get(key) or [])
            kept = []
            for item in records:
                same = bool(name) and (
                    str(item.get('key') or '') == name
                    or (not item.get('key')
                        and str(item.get('name') or '') == name))
                if same:
                    removed = True
                    path = str(item.get('path') or '')
                    cls = str(item.get('class') or item.get('name') or '')
                    raw_paths = {path, os.path.abspath(path)} \
                        if path else set()
                    for path_value in raw_paths:
                        removed_jobs.append(
                            f'local:{key}:{path_value}|{cls}')
                    rec_key = str(item.get('key') or '')
                    if rec_key:
                        removed_jobs.append(
                            f'local-refresh:{key}:{rec_key}')
                else:
                    kept.append(item)
            if len(kept) != len(records):
                removed = True
            if kept:
                store_all[key] = kept
            else:
                store_all.pop(key, None)
        if not removed:
            return False
        if removed_jobs:
            self._invalidate_overlay_job_keys(removed_jobs)
        else:
            for key in targets:
                self._invalidate_overlay_jobs(key)
        cells = dict(getattr(self, '_local_cell_names', {}) or {})
        for index, csv_name in sorted(cells.items()):
            self.push(self._local_indicator_payload(str(csv_name), int(index),
                                                    page=page))
        if hasattr(self, '_push_strategy_manage_rows'):
            self._push_strategy_manage_rows()
        return True

    def _local_page_snapshot(self, page: str = '') -> dict:
        """记下**本地图表页**当前的指标 / 策略 / 每格数据名（回滚用 ✓）"""
        key = str(page or '') or str(getattr(self, '_active_local_page', '')
                                     or '')
        items = dict((getattr(self, '_local_indicators', {}) or {})
                      .get(key) or {})
        items = {cell: [dict(row) for row in (rows or [])]
                 for cell, rows in items.items()}
        strategy = ((getattr(self, '_local_strategies', {}) or {}).get(key))
        research = ((getattr(self, '_local_research_layers', {}) or {})
                    .get(key))
        return {'page': key, 'items': items,
                'strategy': dict(strategy) if isinstance(strategy, dict)
                else None,
                'research': ({int(cell): dict(entry) for cell, entry in
                              (research or {}).items()
                              if isinstance(entry, dict)}
                             if isinstance(research, dict) else {}),
                'cells': dict(getattr(self, '_local_cell_names', {}) or {})}


    @staticmethod
    def _cell_indicator_tail_rows(info: dict, index: int, count: int,
                                  first_time: int, before) -> int:
        """这一拍格 2..N 的指标可以只算尾部几根吗？（0 = 需要完整算）✓"""
        if before is None:
            return 0
        try:
            old_count = int(before[0])
            old_first = int(before[1])
        except Exception:                                        # noqa: BLE001
            return 0
        if int(first_time) != old_first:
            return 0
        delta = int(count) - old_count
        if delta == 0:
            return 1
        if delta == 1:
            return 2
        return 0


    def _local_market_price(self, symbol: str) -> float:
        """本地模拟账户的**市价**（现价 → 最新报价 → 0 ✓）"""
        try:
            price = float(self.local_sim()._price(symbol) or 0.0)
        except Exception:                                        # noqa: BLE001
            price = 0.0
        if price > 0:
            return price
        for name in (symbol, self.local_sim().resolve(symbol)):
            try:
                price = float((self._last_rows.get(name) or {})
                              .get('last') or 0.0)
            except Exception:                                    # noqa: BLE001
                price = 0.0
            if price > 0:
                return price
        return 0.0

    def _cell_symbol(self, page: str, cell) -> str:
        """某页第 N 格的合约（没有布局 / 越界 → 页签合约 ✓）"""
        tab_symbol = self._page_symbol(page)
        # ★ 第 70 轮：同合约多页各自有自己的布局 —— 以前只读规范页
        #   `tabs[tab]` 的单格布局，第 2 页左右布局取 cell1 也拿到主合约 ✗
        page = str(page or '')
        if page and page != f'chart:{tab_symbol}':
            info = self._page_info(page, tab_symbol) or {}
        else:
            info = self.tabs.get(tab_symbol) or {}
        symbols = [str(item or '')
                   for item in ((info.get('layout') or {}).get('symbols') or [])]
        try:
            index = int(cell)
        except (TypeError, ValueError):
            index = 0
        if 0 <= index < len(symbols) and symbols[index]:
            return symbols[index]
        return tab_symbol


    def _pages_of_symbol(self, symbol: str) -> list:
        """某合约当前**开了几页**（`chart:X` / `chart:X~2` …；规范页在最前）"""
        symbol = str(symbol or '')
        if not symbol:
            return []
        base = f'chart:{symbol}'
        pages = [page for page in (getattr(self, '_page_infos', {}) or {})
                 if page.startswith(base + '~')]
        if str(symbol) in (getattr(self, 'tabs', {}) or {}):
            pages.insert(0, base)          # 规范页 = `tabs[symbol]` ✓
        pages.sort(key=lambda page: (page != base, page))
        return pages


    def local_account_payload(self, symbol: str = '') -> dict[str, Any]:
        """本地模拟账户补丁（**只发给本地图表页** ✓）

        统一在这里贴上 `type='local_account'` / `kind='local'`，前端就会把
        它路由到本地图表，绝不会盖到实盘 / 快期模拟的图表页上 ✓
        """
        payload = self.local_sim().payload(symbol)
        payload['type'] = 'local_account'
        payload['kind'] = 'local'
        payload['local'] = True
        payload['labels'] = ['本地模拟（回放）']
        return payload


    def _local_strategy_replaying(self) -> bool:
        """本地图表是不是"带策略的回放"（策略自动成交 → 手动下单要拦住 ✓）

        用户要求（2026-11-21）：**策略回放**保持不可下单；**指标回放 /
        纯 K 线回放**可以在本地模拟账户里正常下单 ✓
        """
        if not getattr(self, '_local_replay_active', False):
            return False
        for info in (getattr(self, '_local_runners', {}) or {}).values():
            if info and info.get('runner') is not None:
                return True
        return False


    def _local_list_payload(self) -> dict[str, Any]:
        store = self.local_store()
        self._invalidate_local_names_cache()
        payload: dict[str, Any] = {'type': 'local_data', 'items': store.items(),
                                   'folders': list(store.folders)}
        try:
            payload['tdx'] = store.tdx_payload()   # 通达信：只给数量 ✓
        except Exception as error:                               # noqa: BLE001
            self.push_log(f'通达信目录扫描失败：{error!r}', 'warning')
            payload['tdx'] = {'roots': [], 'counts': {}, 'periods': []}
        return payload


    def local_store(self):
        if self._local_store is None:
            lock = getattr(self, '_local_store_lock', None)
            if lock is None:
                lock = self._local_store_lock = threading.Lock()
            with lock:
                if self._local_store is None:
                    from .local_data import LocalStore
                    self._local_store = LocalStore()
        return self._local_store

    def _local_state_key(self, name: str = '', page: str = '') -> str:
        """本地图表的「文档 key」：有页签 id 就用它，否则退回数据名 ✓

        ★ 多开本地图表：两个页面加载**同一份 CSV** 时，指标 / 策略必须各存
        各的（以前都按 CSV 名存 → 一个页面加指标，另一个也跟着出现 ✗）
        """
        page = str(page or '')
        if page:
            return page
        return self._local_page_of(name) or str(name or '')


    def _local_set_items(self, name: str, cell: int, items: list,
                         page: str = '') -> None:
        """写某一页某一格的指标 ✓"""
        key = self._local_state_key(name, page)
        store = getattr(self, '_local_indicators', None)
        if store is None:
            store = self._local_indicators = {}
        cells = store.setdefault(key, {})
        cells[max(0, int(cell))] = [dict(item) for item in (items or [])
                                    if isinstance(item, dict)]


    def local_account_kind_payload(self) -> dict[str, Any]:
        """本地图表的账户目录：**只有一个**「本地模拟（回放）」✓"""
        return {'type': 'account_kind',
                'items': [{'key': 'local', 'label': '本地模拟（回放）',
                           'kind': 'local', 'available': True}],
                'labels': ['本地模拟（回放）'],
                'available': {'local': True},
                'active': 'local',
                'local': True}


    def _local_page_of(self, name: str) -> str:
        """这份 CSV 只在一个本地图表页上 → 返回页签 id（多开时返回 '' ✓）"""
        name = str(name or '')
        if not name:
            return ''
        pages = getattr(self, '_local_pages', {}) or {}
        hits = [key for key, cells in pages.items()
                if name in (cells or {}).values()]
        return str(hits[0]) if len(hits) == 1 else ''


    def is_local_page(self, page: str = '') -> bool:
        """这个页签是不是**本地图表**（`local:1` / 已登记的本地页 ✓）"""
        page = str(page or '')
        if not page:
            return False
        if page.startswith('local:'):
            return True
        return page in (getattr(self, '_local_pages', {}) or {})


    def _local_adjust_mode(self, page: str = '') -> str:
        """本地图表页当前复权方式（默认读全局 `chart_local_adjust`）✓"""
        from .adjust import normalize_mode
        key = str(page or '')
        if key and key in (getattr(self, '_local_adjust', {}) or {}):
            return normalize_mode(self._local_adjust[key])
        return normalize_mode(getattr(self, '_chart_local_adjust', 'none'))


    def _cell_index_of(self, page: str, symbol: str) -> int:
        """某合约在**这一页的第几格**（多布局；找不到 → 0）✓"""
        tab_symbol = self._page_symbol(page)
        # ★ 第 70 轮：第 2 页左右布局的焦点格索引要按**该页布局**取；
        #   以前读规范页单格布局 → 焦点切到 cell1 后 `_account_patch` 仍算
        #   cell=0 → 前端多格路由丢弃该补丁（退出回放后账户卡恢复不了 ✗）✓
        page = str(page or '')
        if page and page != f'chart:{tab_symbol}':
            info = self._page_info(page, tab_symbol) or {}
        else:
            info = self.tabs.get(tab_symbol) or {}
        layout = info.get('layout') or {}
        symbols = [str(item or '') for item in (layout.get('symbols') or [])]
        return symbols.index(symbol) if symbol in symbols else 0

