"""数据平台命令处理器（从 `app.py` 拆出的第一个域）。

`Desk` 通过多继承混入本类；字段（`_datahub_*`）仍在 `Desk.__init__` 初始化。
拆分的目的是降低 `app.py` 的体量：以后按 quote / chart / trade / ops 继续拆。
"""
from __future__ import annotations

import os
import threading
import time
from typing import ClassVar

from . import protocol as _protocol
from .instruments import InstrumentConflictError, InstrumentError


def _policy():
    """按需导入 data_policy（顶层导入会连带拉起 pandas/numpy，拖慢启动）✓"""
    from . import data_policy
    return data_policy


class DataHubCommands:
    """数据平台命令（读全表很慢 → 全部后台线程 + 进度回推 ✓）"""

    def _datahub_snapshot(self, hub, *, busy: bool | None = None) -> dict:
        """B1：页面快照 = DataHub snapshot + 任务状态 / 上次估算 ✓"""
        snap = dict(hub.snapshot())
        snap['busy'] = (bool(getattr(self, '_datahub_busy', False))
                        if busy is None else bool(busy))
        snap['progress'] = dict(getattr(self, '_datahub_progress', None) or {})
        snap['last_job'] = dict(getattr(self, '_datahub_last_job', None) or {})
        snap['last_estimate'] = dict(
            getattr(self, '_datahub_last_estimate', None) or {})
        return snap

    def _datahub_job(self, kind: str, work) -> bool:
        """起一个数据平台后台任务（同一时间只跑一个 ✓）"""
        if getattr(self, '_datahub_busy', False):
            self.push(_protocol.patch_toast(
                '数据平台正在后台处理上一个任务，稍后再试', 'warning'))
            return False
        self._datahub_busy = True
        self._datahub_progress = {}
        self._datahub_progress_at = 0.0

        def run() -> None:
            patches: list = []
            logs: list = []
            error_text = ''
            try:
                result = work()
                if isinstance(result, tuple) and len(result) == 2:
                    patches, logs = result
                elif isinstance(result, dict):
                    patches = [result]
                elif result:
                    patches = list(result)
            except Exception as error:                           # noqa: BLE001
                error_text = f'{type(error).__name__}: {error}'
                patches = [_protocol.patch_toast(
                    f'数据平台任务失败：{error!r}', 'error')]
            self._datahub_last_job = {
                'kind': str(kind or ''), 'ok': not error_text,
                'error': error_text[:300], 'at': time.time(),
            }
            # 最终 datahub 快照补上本次任务结果（work 返回时 run 还没写 last_job）
            for patch in list(patches or []):
                if isinstance(patch, dict) and patch.get('type') == 'datahub':
                    patch['last_job'] = dict(self._datahub_last_job)
                    patch['busy'] = False
                    patch['progress'] = {}
            self._datahub_results.append({
                'patches': list(patches or []),
                'logs': list(logs or []),
            })
            self._datahub_busy = False
            self._datahub_progress = {}

        threading.Thread(target=run, name=f'desk-datahub-{kind}',
                         daemon=True).start()
        return True

    def _drain_datahub_results(self) -> None:
        results = getattr(self, '_datahub_results', None)
        if not results:
            return
        items = list(results)
        results.clear()
        for entry in items:
            if isinstance(entry, dict):
                patches = entry.get('patches') or []
                logs = entry.get('logs') or []
            elif isinstance(entry, (list, tuple)) and len(entry) == 2:
                patches, logs = entry
            else:
                continue
            for text, level in logs:
                self.push_log(str(text), str(level or 'info'))
            for patch in patches:
                self.push(patch)

    def _datahub_progress_step(self) -> None:
        if not getattr(self, '_datahub_busy', False):
            return
        progress = dict(getattr(self, '_datahub_progress', None) or {})
        if not progress:
            return
        now = time.monotonic()
        if now - float(getattr(self, '_datahub_progress_at', 0.0)) < 1.0:
            return
        self._datahub_progress_at = now
        self.push({'type': 'datahub_progress', **progress})

    def _datahub_progress_cb(self, done: int, total: int, name: str) -> None:
        self._datahub_progress = {'done': int(done), 'total': int(total),
                                  'name': str(name or '')}

    def _on_datahub(self, payload=None) -> None:
        hub = self.datahub_view()
        if hub is None:
            return
        # 先把手上的缓存秒开（避免空白页），后台再刷新 ✓
        self.push(self._datahub_snapshot(hub))

        def work():
            hub.refresh(on_progress=self._datahub_progress_cb)
            return [self._datahub_snapshot(hub, busy=False)], []

        self._datahub_job('refresh', work)

    def _on_datahub_refresh(self, payload=None) -> None:
        hub = self.datahub_view()
        if hub is None:
            return
        folder = str((payload or {}).get('folder') or '')
        if folder and hub.add_folder(folder):
            self.push_log(f'数据平台已添加目录：{folder}', 'info')

        def work():
            hub.refresh(force=True, on_progress=self._datahub_progress_cb)
            return ([self._datahub_snapshot(hub, busy=False),
                     _protocol.patch_toast(
                         f'行情库：{len(hub.items())} 个文件', 'info')],
                [(f'数据平台扫描完成：{len(hub.items())} 个文件', 'info')])

        self._datahub_job('refresh', work)

    def _on_datahub_quality(self, payload) -> None:
        hub = self.datahub_view()
        if hub is None:
            return
        name = str((payload or {}).get('name') or '')

        def work():
            report = hub.quality(name, force=True)
            return ([{'type': 'datahub_quality', 'name': name,
                      'report': report}, hub.snapshot()], [])

        self._datahub_job('quality', work)

    def _on_datahub_resample(self, payload) -> None:
        hub = self.datahub_view()
        if hub is None:
            return
        name = str((payload or {}).get('name') or '')
        rule = str((payload or {}).get('rule') or '5min')

        def work():
            frame = hub.resample(name, rule)
            bars = _protocol.bars_from_frame(frame)
            return ([{'type': 'datahub_result', 'name': name,
                      'action': 'resample', 'rule': rule, 'bars': bars,
                      'rows': len(bars)},
                     _protocol.patch_toast(
                         f'{name} → {rule}：{len(bars)} 根', 'success')], [])

        self._datahub_job('resample', work)

    def _on_datahub_roll(self, payload) -> None:
        hub = self.datahub_view()
        if hub is None:
            return
        names = (payload or {}).get('names') or []
        if isinstance(names, str):
            names = [item for item in names.replace(',', ' ').split() if item]
        mode = str((payload or {}).get('mode') or 'ratio')

        def work():
            frame = hub.roll(names, mode=mode)
            bars = _protocol.bars_from_frame(frame)
            return ([{'type': 'datahub_result', 'name': '+'.join(names),
                      'action': 'roll', 'mode': mode, 'bars': bars,
                      'rows': len(bars)},
                     _protocol.patch_toast(
                         f'换月拼接（{mode}）：{len(bars)} 根', 'success')], [])

        self._datahub_job('roll', work)

    def _on_datahub_ticks(self, payload) -> None:
        hub = self.datahub_view()
        if hub is None:
            return
        name = str((payload or {}).get('name') or '')
        seconds = int((payload or {}).get('seconds') or 60)

        def work():
            frame = hub.ticks(name, seconds=seconds)
            bars = _protocol.bars_from_frame(frame)
            return ([{'type': 'datahub_result', 'name': name,
                      'action': 'ticks', 'seconds': seconds, 'bars': bars,
                      'rows': len(bars)},
                     _protocol.patch_toast(
                         f'{name} Tick → {seconds}s：{len(bars)} 根',
                         'success')], [])

        self._datahub_job('ticks', work)

    def _on_datahub_query(self, payload) -> None:
        hub = self.datahub_view()
        if hub is None:
            return
        sql = str((payload or {}).get('sql') or '')
        limit = int((payload or {}).get('limit') or 2000)

        def work():
            rows = hub.query(sql, limit=limit)
            return ([{'type': 'datahub_query', 'ok': True, 'rows': rows,
                      'message': f'{len(rows)} 行'}], [])

        self._datahub_job('query', work)

    def _on_datahub_export(self, payload) -> None:
        hub = self.datahub_view()
        if hub is None:
            return
        name = str((payload or {}).get('name') or '')
        target = str((payload or {}).get('path') or '')
        if not target:
            target = os.path.join(self._export_dir(), f'{name}.parquet')

        def work():
            path = hub.export_parquet(name, target)
            patch = _protocol.patch_toast(
                f'Parquet 已导出：{os.path.basename(path)}', 'success',
                actions=[{'label': '打开文件夹', 'cmd': 'open_export',
                          'payload': {'path': path, 'folder': True}}],
                detail=path)
            return ([patch], [(f'Parquet 已导出：{path}', 'success')])

        self._datahub_job('export', work)

    def _on_datahub_coverage(self, payload) -> None:
        hub = self.datahub_view()
        if hub is None:
            return
        data = payload or {}
        name = str(data.get('name') or '')
        if not name:
            self.push(_protocol.patch_toast('需要选择数据集', 'warning'))
            return
        kwargs: dict = {}
        for key in ('period_seconds', 'expected_times', 'trading_days',
                    'source', 'revision', 'price_basis'):
            if data.get(key) not in (None, ''):
                kwargs[key] = data[key]
        if 'period_seconds' in kwargs:
            try:
                kwargs['period_seconds'] = float(kwargs['period_seconds'])
            except (TypeError, ValueError):
                kwargs.pop('period_seconds', None)

        def work():
            report = hub.coverage(name, **kwargs)
            gaps = len(report.get('gaps') or [])
            level = 'success' if report.get('complete') else 'warning'
            return ([{'type': 'datahub_coverage', 'name': name,
                      'report': report},
                     _protocol.patch_toast(
                         f'{name}：{report.get("rows", 0)} 行，'
                         f'缺口 {report.get("missing", 0)} 处（{gaps} 段）',
                         level)], [])

        self._datahub_job('coverage', work)

    def _plan_from_payload(self, payload) -> dict:
        data = payload or {}
        plan = data.get('plan')
        if isinstance(plan, dict):
            merged = dict(plan)
            for key, value in data.items():
                if key not in ('cmd', 'plan') and key not in merged:
                    merged[key] = value
            return merged
        out = dict(data)
        out.pop('cmd', None)
        return out

    def _on_datahub_estimate_fetch(self, payload) -> None:
        hub = self.datahub_view()
        if hub is None:
            return
        plan = self._plan_from_payload(payload)
        try:
            estimate = hub.estimate_fetch(plan)
        except Exception as error:                            # noqa: BLE001
            self.push(_protocol.patch_toast(
                f'取数估算失败：{error!r}', 'error'))
            return
        self._datahub_last_estimate = {
            'plan': dict(plan), 'estimate': dict(estimate),
            'at': time.time(),
        }
        self.push({'type': 'datahub_estimate', 'plan': plan,
                   'estimate': estimate})
        if estimate.get('status') == 'confirm_required':
            self.push(_protocol.patch_toast(
                f'{estimate.get("source")} 为付费源：约 '
                f'{estimate.get("estimated_rows")} 行 / '
                f'{estimate.get("estimated_cost")} '
                f'{estimate.get("currency")}，需确认（confirm_paid=true）',
                'warning'))
            return
        self.push(_protocol.patch_toast(
            f'{estimate.get("source")}：{estimate.get("status")}，'
            f'约 {estimate.get("estimated_rows")} 行', 'info'))

    def _push_governance(self, hub) -> None:
        self.push({'type': 'datahub_governance',
                   'snapshot': hub.governance.snapshot(),
                   'auto_update': bool(hub.auto_update)})

    def _on_datahub_register_source(self, payload) -> None:
        hub = self.datahub_view()
        if hub is None:
            return
        data = payload or {}
        source = str(data.get('source') or '').strip()
        if not source:
            self.push(_protocol.patch_toast('需要 source', 'warning'))
            return
        kwargs: dict = {'billing': str(data.get('billing') or 'free')}
        for key in ('cost_per_row', 'cost_per_gb', 'bytes_per_row'):
            if data.get(key) not in (None, ''):
                kwargs[key] = data[key]
        if data.get('currency'):
            kwargs['currency'] = data['currency']
        if data.get('note'):
            kwargs['note'] = data['note']
        try:
            info = hub.register_source(source, **kwargs)
        except Exception as error:                            # noqa: BLE001
            self.push(_protocol.patch_toast(
                f'登记数据源失败：{error}', 'error'))
            return
        self._push_governance(hub)
        self.push(_protocol.patch_toast(
            f'数据源已登记：{source}（{info.get("billing")}）', 'success'))

    def _on_datahub_set_source(self, payload) -> None:
        hub = self.datahub_view()
        if hub is None:
            return
        data = payload or {}
        name = str(data.get('name') or '').strip()
        source = str(data.get('source') or '').strip()
        if not name or not source:
            self.push(_protocol.patch_toast('需要 name 与 source', 'warning'))
            return
        kwargs: dict = {}
        if data.get('revision') not in (None, ''):
            kwargs['revision'] = data['revision']
        if data.get('price_basis'):
            kwargs['price_basis'] = data['price_basis']
        if data.get('allow_mix'):
            kwargs['allow_mix'] = True
        try:
            info = hub.register_dataset(name, source, **kwargs)
        except Exception as error:                            # noqa: BLE001
            self.push(_protocol.patch_toast(
                f'登记数据来源失败：{error}', 'error'))
            return
        self._push_governance(hub)
        prefix = '已登记' if not info.get('mixed') else '已登记（混合来源）'
        self.push(_protocol.patch_toast(
            f'{name}：{prefix} {info.get("source")}', 'success'))

    @staticmethod
    def _feed_source_of(feed) -> str:
        """行情源 → 治理 source 名（按 channel 归并：TQ / CTP 同 futures）✓"""
        return str(getattr(feed, 'channel', '')
                   or getattr(feed, 'kind', '') or 'feed').strip().lower()

    def _on_datahub_set_market(self, payload=None) -> None:
        """B2：跨市场交易日历 / 时区 / 日切 / 节假日设置 ✓"""
        data = payload or {}
        kwargs: dict = {}
        if data.get('market'):
            kwargs['market'] = data['market']
        if data.get('timezone'):
            kwargs['timezone'] = data['timezone']
        if data.get('day_start_hour') not in (None, ''):
            kwargs['day_start_hour'] = data['day_start_hour']
        if data.get('holidays') is not None:
            holidays = data.get('holidays')
            if isinstance(holidays, str):
                holidays = [item for item in
                            holidays.replace(',', '\n').splitlines()
                            if item.strip()]
            kwargs['holidays'] = holidays
        try:
            config = _policy().set_market_config(**kwargs)
        except Exception as error:                            # noqa: BLE001
            self.push(_protocol.patch_toast(
                f'设置市场配置失败：{error!r}', 'error'))
            return
        self.push({'type': 'datahub_market', 'market': config,
                   'config': config})
        hub = self.datahub_view()
        if hub is not None:
            self._push_governance(hub)
        self.push(_protocol.patch_toast(
            f'市场配置：{config.get("market")} · '
            f'{config.get("timezone")} · '
            f'日切 {config.get("day_start_hour")}:00', 'success'))

    def _on_datahub_resolve(self, payload=None) -> None:
        """B2：本地优先读取 + 缺口提示 + 显式补齐（Fill gaps）✓

        只有 ``fill_gaps=True`` 或显式/全局 ``auto_update`` 才会经
        ``guarded_fetch`` 调用行情源；默认仅提示缺口，不自动联网。
        """
        hub = self.datahub_view()
        if hub is None:
            return
        data = payload or {}
        name = str(data.get('name') or '').strip()
        if not name:
            self.push(_protocol.patch_toast('需要选择数据集', 'warning'))
            return
        period_seconds = data.get('period_seconds')
        if period_seconds in (None, ''):
            period_seconds = data.get('period')
        try:
            period_seconds = (float(period_seconds)
                              if period_seconds not in (None, '') else None)
        except (TypeError, ValueError):
            period_seconds = None
        if period_seconds is not None and period_seconds <= 0:
            period_seconds = None
        length = data.get('length')
        if length in (None, ''):
            length = data.get('bars')
        try:
            length = int(float(length)) if length not in (None, '') else 10000
        except (TypeError, ValueError):
            length = 10000
        length = max(1, min(20000, length))
        market = data.get('market') or None
        fill_gaps = _policy()._truthy(data.get('fill_gaps'))
        persist = _policy()._truthy(data.get('persist'))
        allow_mix = _policy()._truthy(data.get('allow_mix'))
        auto_update = data.get('auto_update')
        if auto_update not in (None, ''):
            auto_update = _policy()._truthy(auto_update)
        else:
            auto_update = None
        plan = dict(data.get('plan') or {})
        for key in ('source', 'symbols', 'kind', 'confirm_paid', 'start',
                    'end'):
            if data.get(key) not in (None, '') and key not in plan:
                plan[key] = data[key]
        plan.setdefault('name', name)
        plan.setdefault('kind', 'bars')
        plan.setdefault('bars', length)
        if period_seconds is not None:
            plan.setdefault('period_seconds', period_seconds)
            plan.setdefault('period', period_seconds)
        if market:
            plan.setdefault('market', market)
        if allow_mix:
            plan.setdefault('allow_mix', True)

        from .feeds import pick_feed
        feed = pick_feed(getattr(self, 'feeds', {}) or {}, name)
        source = str(plan.get('source') or '').strip()
        if not source and feed is not None:
            source = self._feed_source_of(feed)
            plan['source'] = source
        fetcher = None
        if feed is not None and getattr(feed, 'available',
                                        lambda: False)():
            def fetcher(item):
                cycle = int(round(float(item.get('period_seconds')
                                         or item.get('period') or 60)))
                bars = int(item.get('bars') or item.get('length') or length)
                frame = feed.klines(name, max(1, cycle), max(1, bars))
                if frame is None or len(frame) == 0:
                    raise RuntimeError(f'{name} 没有返回 K 线')
                return frame

        def work():
            result = hub.resolve(
                name, source=source, period_seconds=period_seconds,
                market=market, fetch_plan=plan, fetcher=fetcher,
                fill_gaps=fill_gaps, persist=persist,
                save_path=str(data.get('save_path') or ''),
                auto_update=auto_update, allow_mix=allow_mix)
            coverage = result.get('coverage') or None
            rows = int((coverage or {}).get('rows') or 0)
            patch = {
                'type': 'datahub_resolve', 'name': name,
                'ok': bool(result.get('ok')),
                'local_hit': bool(result.get('local_hit')),
                'path': str(result.get('path') or ''),
                'source': str(result.get('source') or ''),
                'needs_fill': bool(result.get('needs_fill')),
                'fetched': bool(result.get('fetched')),
                'persisted': bool(result.get('persisted')),
                'fetch_status': str(result.get('fetch_status') or ''),
                'fetch_result': result.get('fetch_result'),
                'gaps': result.get('gaps') or [],
                'missing': int(result.get('missing') or 0),
                'rows': rows,
                'coverage': coverage,
                'hint': str(result.get('hint') or ''),
                'reason': str(result.get('reason') or ''),
            }
            patches = [patch]
            if coverage:
                patches.append({'type': 'datahub_coverage',
                                'name': name, 'report': coverage})
            patches.append(self._datahub_snapshot(hub, busy=False))
            status = patch['fetch_status']
            if patch['fetched']:
                patches.append(_protocol.patch_toast(
                    f'{name}：已补齐（{rows} 行，缺口 {patch["missing"]}）',
                    'success'))
            elif status == 'confirm_required':
                patches.append(_protocol.patch_toast(
                    f'{name} 来源需付费确认（confirm_paid=true）',
                    'warning'))
            elif status == 'source_conflict':
                patches.append(_protocol.patch_toast(
                    f'{name}：{patch["reason"]}', 'warning'))
            elif patch['needs_fill']:
                patches.append(_protocol.patch_toast(
                    f'{name}：{patch["hint"] or "本地存在缺口"}', 'info'))
            else:
                patches.append(_protocol.patch_toast(
                    f'{name}：本地数据完整（{rows} 行）', 'info'))
            logs = [(f'数据解析：{name} → {status}（{rows} 行）', 'info')]
            return patches, logs

        self._datahub_job('resolve', work)

    # ------------------------------------------------------ B3 品种主数据
    def _instrument_registry(self):
        try:
            store = self.local_store()
            return store, store.instruments()
        except Exception:                                        # noqa: BLE001
            from .instruments import InstrumentRegistry
            return None, InstrumentRegistry()

    def _local_csv_names(self) -> list:
        try:
            store = self.local_store()
            return [str(item.get('name') or '') for item in store.items()
                    if item.get('name')]
        except Exception:                                        # noqa: BLE001
            return []

    def _push_instruments(self, registry, *, result=None, ok: bool = True,
                          message: str = '', level: str = 'info',
                          toast: bool = False) -> None:
        local_names = self._local_csv_names()
        try:
            snapshot = registry.snapshot(local_names=local_names)
        except Exception as error:                            # noqa: BLE001
            snapshot = {'instruments': [], 'count': 0,
                        'path': str(getattr(registry, 'path', '')),
                        'audit': {'ok': False, 'error': repr(error)}}
        patch = {
            'type': 'instruments', 'ok': bool(ok),
            'message': str(message or ''), 'snapshot': snapshot,
        }
        if result is not None:
            patch['result'] = result
        self.push(patch)
        if message and toast:
            self.push(_protocol.patch_toast(message, level))

    def _on_instruments(self, payload=None) -> None:
        """B3：品种主数据快照 + 查重 / 审计 ✓"""
        try:
            _store, registry = self._instrument_registry()
            self._push_instruments(registry)
        except Exception as error:                            # noqa: BLE001
            self.push(_protocol.patch_toast(
                f'读取品种主数据失败：{error!r}', 'error'))

    def _on_instrument_save(self, payload=None) -> None:
        """B3：新增 / 更新品种（别名 / 本地名 / 状态 / 改名目标）✓"""
        data = dict(payload or {})
        data.pop('cmd', None)
        if not any(data.get(key) for key in (
                'id', 'instrument_id', 'real_symbol', 'symbol',
                'aliases', 'local_names', 'name')):
            self.push(_protocol.patch_toast(
                '需要 id / 合约 / 别名 / 本地名 之一', 'warning'))
            return
        try:
            _store, registry = self._instrument_registry()
            record = registry.upsert(data)
        except InstrumentConflictError as error:
            try:
                _store, registry = self._instrument_registry()
                self._push_instruments(
                    registry,
                    result={'ok': False, 'error': str(error),
                            'conflicts': error.conflicts},
                    ok=False, message=str(error), level='warning',
                    toast=True)
            except Exception:                                    # noqa: BLE001
                self.push(_protocol.patch_toast(str(error), 'warning'))
            return
        except Exception as error:                            # noqa: BLE001
            self.push(_protocol.patch_toast(
                f'保存品种失败：{error}', 'error'))
            return
        self._push_instruments(
            registry, result={'ok': True, 'record': record}, ok=True,
            message=f'品种已保存：{record.get("id")}', level='success',
            toast=True)

    def _on_instrument_link_local(self, payload=None) -> None:
        """B3：绑定本地 CSV 名到品种（可自动建档）✓"""
        data = payload or {}
        local_name = str(data.get('local_name') or data.get('name')
                         or '').strip()
        if not local_name:
            self.push(_protocol.patch_toast('需要本地 CSV 名', 'warning'))
            return
        target = str(data.get('instrument_id') or data.get('symbol')
                     or data.get('real_symbol') or data.get('target')
                     or '').strip()
        replace = _policy()._truthy(data.get('replace'))
        create = _policy()._truthy(data.get('create')) or not target
        try:
            _store, registry = self._instrument_registry()
            if target and not create:
                record = registry.link_local(local_name, target,
                                             replace=replace)
            else:
                record = registry.bind_local(
                    local_name,
                    instrument_id=str(data.get('instrument_id') or ''),
                    symbol=target,
                    name=str(data.get('display_name')
                             or data.get('inst_name') or ''),
                    exchange=str(data.get('exchange') or ''),
                    code=str(data.get('code') or ''),
                    aliases=data.get('aliases'),
                    replace=replace)
        except InstrumentConflictError as error:
            try:
                _store, registry = self._instrument_registry()
                self._push_instruments(
                    registry,
                    result={'ok': False, 'error': str(error),
                            'conflicts': error.conflicts},
                    ok=False, message=str(error), level='warning',
                    toast=True)
            except Exception:                                    # noqa: BLE001
                self.push(_protocol.patch_toast(str(error), 'warning'))
            return
        except Exception as error:                            # noqa: BLE001
            self.push(_protocol.patch_toast(
                f'绑定本地数据失败：{error}', 'error'))
            return
        self._push_instruments(
            registry,
            result={'ok': True, 'record': record,
                    'local_name': local_name},
            ok=True,
            message=f'本地数据 {local_name} → {record.get("id")}',
            level='success', toast=True)

    def _on_instrument_rename(self, payload=None) -> None:
        """B3：改名连续性（旧 id / 别名 → 新 id）✓"""
        data = payload or {}
        old = str(data.get('old') or data.get('from')
                  or data.get('old_id') or '').strip()
        new = str(data.get('new') or data.get('to')
                  or data.get('new_id') or '').strip()
        if not old or not new:
            self.push(_protocol.patch_toast(
                '需要旧品种与新品种', 'warning'))
            return
        try:
            _store, registry = self._instrument_registry()
            result = registry.rename(
                old, new,
                effective_date=str(data.get('effective_date')
                                   or data.get('date') or ''))
        except Exception as error:                            # noqa: BLE001
            self.push(_protocol.patch_toast(
                f'改名失败：{error}', 'error'))
            return
        self._push_instruments(
            registry, result={'ok': True, **result}, ok=True,
            message=f'已改名：{old} → {result.get("id")}',
            level='success', toast=True)

    def _on_instrument_resolve(self, payload=None) -> None:
        """B3：任意写法（别名 / 旧代码 / 本地名）→ 当前品种 ✓"""
        data = payload or {}
        query = str(data.get('query') or data.get('name')
                    or data.get('symbol') or data.get('local_name')
                    or '').strip()
        if not query:
            self.push(_protocol.patch_toast('需要查询内容', 'warning'))
            return
        try:
            _store, registry = self._instrument_registry()
            result = registry.resolve(query)
            local_names = registry.local_names_for(query)
        except Exception as error:                            # noqa: BLE001
            self.push(_protocol.patch_toast(
                f'解析品种失败：{error}', 'error'))
            return
        existing = set(self._local_csv_names())
        found_local = [name for name in local_names if name in existing]
        payload_out = dict(result)
        payload_out['local_names'] = local_names
        payload_out['found_local'] = found_local
        if result.get('ok'):
            self._push_instruments(
                registry, result={'ok': True, **payload_out}, ok=True,
                message=f'{query} → {result.get("id")}', level='info',
                toast=False)
        else:
            self._push_instruments(
                registry, result={'ok': False, **payload_out}, ok=False,
                message=f'未找到品种：{query}', level='warning',
                toast=False)

    def _sidecar_status_patch(self, hub) -> dict:
        from . import derived as _derived
        folders = list(getattr(hub, 'folders', []) or [])
        return {'type': 'datahub_sidecar', 'action': 'status', 'ok': True,
                'folders': folders,
                'items': _derived.scan_sidecars(folders),
                'providers': _derived.providers()}

    @staticmethod
    def _sidecar_target(hub, payload: dict):
        from . import derived as _derived
        raw = str(payload.get('name') or payload.get('path') or '')
        if not raw:
            return '', ''
        folders = list(getattr(hub, 'folders', []) or [])
        for row in _derived.scan_sidecars(folders):
            if row['name'] == raw or row['path'] == raw:
                return str(row['path']), str(row['name'])
        finder = getattr(hub, 'find', None)
        item = finder(raw) if callable(finder) else None
        if isinstance(item, dict) and item.get('path'):
            return str(item.get('path') or ''), str(item.get('name') or raw)
        if os.path.isfile(raw):
            return raw, os.path.splitext(os.path.basename(raw))[0]
        return '', raw

    def _on_datahub_sidecar(self, payload=None) -> None:
        """派生数据 sidecar：status / import CSV / 外部 provider 生成 ✓"""
        from . import derived as _derived
        payload = payload or {}
        action = str(payload.get('action') or 'status').lower()
        hub = self.datahub_view()
        if hub is None:
            self.push({'type': 'datahub_sidecar', 'ok': False,
                       'action': action, 'items': [], 'providers': [],
                       'folders': [], 'error': '数据平台不可用'})
            return
        if action not in ('import', 'generate'):
            self.push(self._sidecar_status_patch(hub))
            return
        main_path, name = self._sidecar_target(hub, payload)
        field = str(payload.get('field') or 'open_interest')

        def fail(message: str) -> None:
            self.push({'type': 'datahub_sidecar_result', 'ok': False,
                       'action': action, 'name': name, 'field': field,
                       'error': message})
            self.push(_protocol.patch_toast(message, 'warning'))

        if not main_path:
            fail(f'找不到数据集：{payload.get("name") or payload.get("path") or ""}')
            return
        if action == 'import':
            source = str(payload.get('source') or payload.get('source_path') or '')
            if not source:
                fail('缺少导入源 CSV 路径')
                return

            def work_import():
                result = _derived.import_sidecar(main_path, field, source)
                return ([{
                    'type': 'datahub_sidecar_result',
                    'ok': bool(result.get('ok')), 'action': 'import',
                    'name': name, 'field': field,
                    'path': str(result.get('path') or ''),
                    'rows': int(result.get('rows') or 0),
                    'error': str(result.get('error') or ''),
                }, self._sidecar_status_patch(hub)], [])

            self._datahub_job('sidecar-import', work_import)
            return
        provider = str(payload.get('provider') or '').strip()
        if not provider:
            fail('缺少外部 provider')
            return
        allow_network = bool(payload.get('allow_network'))
        confirm_paid = bool(payload.get('confirm_paid'))
        symbol = str(payload.get('symbol') or name)
        start = str(payload.get('start') or '')
        end = str(payload.get('end') or '')

        def work_generate():
            result = _derived.generate_sidecar(
                main_path, field, provider, allow_network=allow_network,
                confirm_paid=confirm_paid, symbol=symbol, start=start,
                end=end)
            return ([{
                'type': 'datahub_sidecar_result',
                'ok': bool(result.get('ok')), 'action': 'generate',
                'name': name, 'field': field, 'provider': provider,
                'path': str(result.get('path') or ''),
                'rows': int(result.get('rows') or 0),
                'error': str(result.get('error') or ''),
                'need_network': bool(result.get('need_network')),
                'need_confirm_paid': bool(result.get('need_confirm_paid')),
            }, self._sidecar_status_patch(hub)], [])

        self._datahub_job('sidecar-generate', work_generate)

    COMMANDS: ClassVar[dict[str, str]] = {
        'datahub': '_on_datahub',
        'datahub_refresh': '_on_datahub_refresh',
        'datahub_sidecar': '_on_datahub_sidecar',
        'datahub_quality': '_on_datahub_quality',
        'datahub_coverage': '_on_datahub_coverage',
        'datahub_estimate_fetch': '_on_datahub_estimate_fetch',
        'datahub_register_source': '_on_datahub_register_source',
        'datahub_set_source': '_on_datahub_set_source',
        'datahub_set_market': '_on_datahub_set_market',
        'datahub_resolve': '_on_datahub_resolve',
        'instruments': '_on_instruments',
        'instrument_save': '_on_instrument_save',
        'instrument_link_local': '_on_instrument_link_local',
        'instrument_rename': '_on_instrument_rename',
        'instrument_resolve': '_on_instrument_resolve',
        'datahub_resample': '_on_datahub_resample',
        'datahub_roll': '_on_datahub_roll',
        'datahub_ticks': '_on_datahub_ticks',
        'datahub_query': '_on_datahub_query',
        'datahub_export': '_on_datahub_export',
    }

    def datahub_view(self):
        """本地数据平台（惰性；失败 → None ✓）"""
        if self._datahub is None:
            try:
                from .datahub import DataCatalog, default_folders
                folders = default_folders()
                # 本地图表里手动添加过的文件夹也一起扫 ✓
                store = getattr(self, '_local_store', None)
                for folder in list(getattr(store, 'folders', []) or []):
                    if str(folder) not in folders:
                        folders.append(str(folder))
                self._datahub = DataCatalog(folders)
            except Exception as error:                           # noqa: BLE001
                print(f'[desk] 数据平台不可用: {error!r}')
                return None
        return self._datahub

