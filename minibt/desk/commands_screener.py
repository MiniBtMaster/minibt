"""筛选器命令（S1 / S2）：报价字段筛选 / 历史字段 / 公式 / 预设 / 导出 ✓

字段仍在 `Desk.__init__` / 各域模块；这里负责候选池合并、范围过滤、
历史 K 线后台扫描（进度 + 取消）与补丁下发。
"""
from __future__ import annotations

import threading
import time
from typing import Any, ClassVar

from . import protocol as _protocol
from .feeds import pick_feed


class ScreenerCommands:
    """独立「筛选」页：报价 + 历史字段 / 公式筛选 ✓"""

    def _screener_merged_rows(self) -> list[dict[str, Any]]:
        """合并最新报价 + 报价缓存 + 当前合约缓存（只读，不触发网络）✓"""
        merged: dict[str, dict[str, Any]] = {}

        def add(row: Any, *, overwrite: bool = True) -> None:
            if not isinstance(row, dict):
                return
            symbol = str(row.get('symbol') or '').strip()
            if not symbol:
                return
            current = merged.setdefault(symbol, {'symbol': symbol})
            for key, value in row.items():
                if value is None:
                    continue
                if overwrite or key not in current or current.get(key) is None:
                    current[key] = value

        for row in (getattr(self, '_quote_cache', {}) or {}).values():
            add(row)
        for row in (getattr(self, '_last_rows', {}) or {}).values():
            add(row)
        # ★ 全球（Yahoo）静态目录也进候选池：不用先报价过也能筛 ✓
        #   ⚠ 只在**全球源可用**时才并（离线 / 关闭时不污染池子 ✓）
        try:
            feed = getattr(self, 'globals', None)
            if feed is not None and getattr(feed, 'available', lambda: False)():
                from .global_market import catalog_rows as _global_rows
                for row in _global_rows():
                    add(row, overwrite=False)
        except Exception:                                        # noqa: BLE001
            ...
        for row in (getattr(self, '_heatmap_last_rows', {}) or {}).values():
            add(row, overwrite=False)
        try:
            for row in self._cached_rows(allow_stale=True) or []:
                add(row, overwrite=False)
        except Exception:                                        # noqa: BLE001
            ...
        return list(merged.values())

    def _screener_filter_rows(
            self, rows: list[dict[str, Any]],
            spec: dict[str, Any]) -> list[dict[str, Any]]:
        """按 universe / 交易所过滤候选池（A 股 / 期货 / 加密 / 自选）✓"""
        from . import symbols as _symbols
        universe = str(spec.get('universe') or 'all')
        exchange = str(spec.get('exchange') or '').strip().upper()
        owner = ''
        if universe in ('futures', 'stocks', 'crypto', 'global'):
            owner = universe
        elif universe == 'filter':
            current = dict(getattr(self, 'filter', {}) or {})
            market = str(current.get('market') or '').lower()
            if market in ('futures', 'stocks', 'crypto', 'global'):
                owner = market
            else:
                owner = _symbols.owner_of_type(
                    str(current.get('type') or 'FUT'))
            exchange = exchange or str(current.get('exchange') or '').upper()
        if owner:
            rows = [row for row in rows
                    if _symbols.owner_of(str(row.get('symbol') or ''))
                    == owner]
        if exchange:
            rows = [row for row in rows
                    if str(row.get('symbol') or '').split('.')[0].upper()
                    == exchange]
        if universe == 'watch':
            wanted: set[str] = set()
            try:
                from . import user_prefs as _prefs
                watch = _prefs.watch() or {}
                for item in (watch.get('favorites') or []):
                    if str(item or '').strip():
                        wanted.add(str(item))
                for group in (watch.get('groups') or []):
                    if not isinstance(group, dict):
                        continue
                    for item in (group.get('symbols') or []):
                        if str(item or '').strip():
                            wanted.add(str(item))
                for values in (watch.get('pins') or {}).values():
                    for item in (values or []):
                        if str(item or '').strip():
                            wanted.add(str(item))
            except Exception:                                    # noqa: BLE001
                wanted = set()
            rows = [row for row in rows
                    if str(row.get('symbol') or '') in wanted]
        symbols = spec.get('symbols')
        if isinstance(symbols, list) and symbols:
            wanted_symbols = {str(item) for item in symbols if str(item)}
            rows = [row for row in rows
                    if str(row.get('symbol') or '') in wanted_symbols]
        return rows

    # ------------------------------------------------------------ 历史 K 线
    def _screener_history_frame(self, symbol: str, cycle: int = 60,
                                length: int = 80):
        """取一只合约的历史 K 线（测试可注入 `_screener_test_frames`）✓"""
        symbol = str(symbol or '').strip()
        if not symbol:
            return None
        injected = getattr(self, '_screener_test_frames', None)
        if isinstance(injected, dict) and symbol in injected:
            return injected.get(symbol)
        cache = getattr(self, '_screener_frame_cache', None)
        key = None
        now = time.monotonic()
        if cache is None:
            cache = self._screener_frame_cache = {}
        try:
            key = (symbol, int(cycle or 60), int(length or 80))
            hit = cache.get(key)
            if (isinstance(hit, tuple) and len(hit) == 2
                    and now - float(hit[0]) < 60.0):
                return hit[1]
        except Exception:                                        # noqa: BLE001
            cache, key = None, None
        frame = None
        try:
            frame = self.local_store().frame(symbol)
        except Exception:                                        # noqa: BLE001
            frame = None
        if frame is None or len(frame) == 0:
            frame = None
            try:
                feed = pick_feed(self.feeds, symbol) or self.current_feed()
                if feed is not None and getattr(
                        feed, 'available', lambda: False)():
                    # ★ 缓存型源（加密 / 全球）第一次 `klines()` 是空的 →
                    #   有 `ensure_klines()` 就用它（最多等 3 秒）✓
                    ensure = getattr(feed, 'ensure_klines', None)
                    if callable(ensure):
                        frame = ensure(symbol, int(cycle or 60),
                                       int(length or 80), timeout=3.0)
                    else:
                        frame = feed.klines(
                            symbol, int(cycle or 60), int(length or 80))
            except Exception:                                    # noqa: BLE001
                frame = None
        if frame is None or not len(frame):
            return None
        try:
            if hasattr(frame, 'tail'):
                frame = frame.tail(int(length or 80))
        except Exception:                                        # noqa: BLE001
            ...
        try:
            if cache is not None and key is not None:
                cache[key] = (now, frame)
                if len(cache) > 200:
                    cache.pop(next(iter(cache)), None)
        except Exception:                                        # noqa: BLE001
            ...
        return frame

    def _screener_start_history_job(
            self, candidates: list[dict[str, Any]],
            spec: dict[str, Any], requirements: dict[str, Any]) -> int:
        """后台扫描历史字段（同一时间只保留最新任务；可取消）✓"""
        from . import screener as _screener
        total = len(candidates)
        cycle = int(spec.get('cycle') or 60)
        lookback = int(requirements.get('lookback') or 0)
        length = max(60, lookback + 20)
        wanted = set(requirements.get('fields') or [])
        old = getattr(self, '_screener_cancel_event', None)
        if old is not None:
            try:
                old.set()
            except Exception:                                    # noqa: BLE001
                ...
        job_id = int(getattr(self, '_screener_job_id', 0) or 0) + 1
        self._screener_job_id = job_id
        event = threading.Event()
        self._screener_cancel_event = event
        self._screener_busy = True
        if wanted:
            phase = '历史扫描'
        elif spec.get('mode') == 'script':
            phase = '脚本扫描'
        else:
            phase = '扫描'
        self._screener_progress = {
            'job_id': job_id, 'done': 0, 'total': total,
            'matched': 0, 'phase': phase, 'finished': False,
        }
        self._screener_progress_at = 0.0
        results = getattr(self, '_screener_results', None)
        if results is None:
            results = self._screener_results = []
        if spec.get('mode') == 'script' and spec.get('script_kind') != 'formula':
            matcher = None
        else:
            matcher = _screener.matcher_for(spec)

        def current_job() -> bool:
            return int(getattr(self, '_screener_job_id', 0) or 0) == job_id

        def note_progress(done: int, matched: int, *,
                          finished: bool = False) -> None:
            if not current_job():
                return
            self._screener_progress = {
                'job_id': job_id, 'done': int(done), 'total': total,
                'matched': int(matched), 'phase': phase,
                'finished': bool(finished),
            }

        def work() -> None:
            prepared: list[dict[str, Any]] = []
            matched_count = 0
            scanned = 0
            cancelled = False
            step = max(1, total // 100) if total else 1
            try:
                for index, row in enumerate(candidates):
                    if event.is_set():
                        cancelled = True
                        break
                    enriched = _screener.enrich_row(row)
                    symbol = str(enriched.get('symbol') or '')
                    history: dict[str, Any] = {}
                    if symbol and wanted:
                        try:
                            frame = self._screener_history_frame(
                                symbol, cycle, length)
                            history = _screener.compute_history_fields(
                                frame, wanted)
                        except Exception:                        # noqa: BLE001
                            history = {}
                    enriched.update(history)
                    prepared.append(enriched)
                    if matcher is not None and matcher(enriched):
                        matched_count += 1
                    scanned = index + 1
                    if index % step == 0 or scanned == total:
                        note_progress(scanned, matched_count)
                if not current_job():
                    return
                result = _screener.run_screen(prepared, spec=spec)
                result['n_scanned'] = scanned
                result['cancelled'] = bool(cancelled)
                if cancelled:
                    result.setdefault('warnings', []).append(
                        '已取消筛选（显示已扫描部分结果）')
                if not candidates:
                    result.setdefault('warnings', []).append(
                        '行情缓存为空：请先打开行情报价或登录行情源')
                note_progress(scanned, result.get('n_matched', 0),
                              finished=True)
                results.append({
                    'patches': [{
                        'type': 'screener', 'cmd': 'screener_run',
                        'result': {'ok': True, **result},
                    }],
                    'logs': [],
                })
            except Exception as error:                           # noqa: BLE001
                if not current_job():
                    return
                message = f'{type(error).__name__}: {error}'
                note_progress(scanned, matched_count, finished=True)
                results.append({
                    'patches': [
                        _protocol.patch_toast(
                            f'筛选器失败：{message}', 'warning'),
                        {'type': 'screener', 'cmd': 'screener_run',
                         'result': {'ok': False, 'error': message}},
                    ],
                    'logs': [(f'[screener] 历史扫描失败：{message}',
                              'warning')],
                })
            finally:
                if current_job():
                    self._screener_busy = False

        threading.Thread(target=work, name=f'desk-screener-{job_id}',
                         daemon=True).start()
        return job_id

    def _screener_progress_step(self) -> None:
        progress = getattr(self, '_screener_progress', None)
        if not isinstance(progress, dict) or not progress:
            return
        now = time.monotonic()
        if now - float(getattr(self, '_screener_progress_at', 0.0)
                       or 0.0) < 0.15:
            return
        if int(progress.get('job_id') or 0) != int(
                getattr(self, '_screener_job_id', 0) or 0):
            return
        self._screener_progress_at = now
        self.push({'type': 'screener_progress', **progress})
        if progress.get('finished'):
            self._screener_progress = {}

    def _drain_screener_results(self) -> None:
        results = getattr(self, '_screener_results', None)
        if not results:
            return
        items = list(results)
        results.clear()
        for entry in items:
            if not isinstance(entry, dict):
                continue
            for text, level in (entry.get('logs') or []):
                self.push_log(str(text), str(level or 'info'))
            for patch in (entry.get('patches') or []):
                if (isinstance(patch, dict)
                        and patch.get('type') == 'screener'
                        and patch.get('cmd') == 'screener_run'):
                    result = patch.get('result') or {}
                    if isinstance(result, dict) and result.get('ok'):
                        self._screener_last = result
                self.push(patch)

    # ------------------------------------------------------------ 命令入口
    def _on_screener(self, payload=None) -> dict[str, Any]:
        """筛选器命令：fields / run / cancel / export / presets / save / delete ✓"""
        from . import screener as _screener
        payload = dict(payload or {})
        action = str(payload.get('action') or 'fields').strip().lower()
        try:
            if action == 'fields':
                data = _screener.catalog()
            elif action in ('presets', 'list_presets'):
                data = {'items': _screener.list_presets()}
            elif action in ('save', 'save_preset'):
                data = _screener.save_preset(payload)
            elif action in ('delete', 'delete_preset'):
                data = _screener.delete_preset(payload)
            elif action == 'cancel':
                event = getattr(self, '_screener_cancel_event', None)
                if event is not None:
                    event.set()
                data = {'cancelling': True,
                        'job_id': int(getattr(self, '_screener_job_id', 0)
                                      or 0)}
            elif action in ('run', 'screen'):
                spec = _screener.normalize_spec(payload)
                candidates = self._screener_filter_rows(
                    self._screener_merged_rows(), spec)
                requirements = _screener.history_requirements(spec)
                need_job = bool(requirements.get('fields')) or (
                    spec.get('mode') == 'script'
                    and spec.get('script_kind') != 'formula')
                if need_job:
                    job_id = self._screener_start_history_job(
                        candidates, spec, requirements)
                    data = {
                        'started': True, 'job_id': job_id,
                        'n_total': len(candidates),
                        'fields': _screener._result_fields(spec),
                    }
                else:
                    data = _screener.run_screen(candidates, spec=spec)
                    if not candidates:
                        data.setdefault('warnings', []).append(
                            '行情缓存为空：请先打开行情报价或登录行情源')
                    self._screener_last = data
            elif action == 'export':
                last = getattr(self, '_screener_last', None)
                if not isinstance(last, dict) or not last.get('rows'):
                    raise ValueError('先运行筛选再导出')
                fields = payload.get('fields')
                data = {
                    'csv': _screener.csv_text(
                        last, fields if isinstance(fields, list) else None),
                    'filename': str(payload.get('filename')
                                    or 'screener.csv'),
                    'n': len(last.get('rows') or []),
                }
            else:
                raise ValueError(
                    f'未知 screener 动作：{action!r}'
                    '（fields / run / cancel / export / presets / save / delete）')
        except Exception as error:                               # noqa: BLE001
            message = (str(error) if isinstance(error, ValueError)
                       else f'{type(error).__name__}: {error}')
            self.push_log(f'[screener] {action} 失败：{message}', 'warning')
            try:
                self.push(_protocol.patch_toast(
                    f'筛选器：{message}', 'warning'))
            except Exception:                                    # noqa: BLE001
                ...
            result: dict[str, Any] = {'ok': False, 'error': message}
            self.push({'type': 'screener', 'cmd': f'screener_{action}',
                       'result': result})
            return result
        result = {'ok': True, **data}
        self.push({'type': 'screener', 'cmd': f'screener_{action}',
                   'result': result})
        return result

    COMMANDS: ClassVar[dict[str, str]] = {
        'screener': '_on_screener',
    }
