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


class DataHubCommands:
    """数据平台命令（读全表很慢 → 全部后台线程 + 进度回推 ✓）"""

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
            try:
                result = work()
                if isinstance(result, tuple) and len(result) == 2:
                    patches, logs = result
                elif isinstance(result, dict):
                    patches = [result]
                elif result:
                    patches = list(result)
            except Exception as error:                           # noqa: BLE001
                patches = [_protocol.patch_toast(
                    f'数据平台任务失败：{error!r}', 'error')]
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
        self.push(hub.snapshot())

        def work():
            hub.refresh(on_progress=self._datahub_progress_cb)
            return [hub.snapshot()], []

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
            return ([hub.snapshot(), _protocol.patch_toast(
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

    COMMANDS: ClassVar[dict[str, str]] = {
        'datahub': '_on_datahub',
        'datahub_refresh': '_on_datahub_refresh',
        'datahub_quality': '_on_datahub_quality',
        'datahub_resample': '_on_datahub_resample',
        'datahub_roll': '_on_datahub_roll',
        'datahub_ticks': '_on_datahub_ticks',
        'datahub_query': '_on_datahub_query',
        'datahub_export': '_on_datahub_export',
    }
