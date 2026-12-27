# -*- coding: utf-8 -*-
"""画线同步命令（P2-2 从 app.py 拆出的域 mixin）。"""
from __future__ import annotations

import json
import os
from typing import Any

from . import protocol as _protocol

__all__ = ['DrawingCommands']


class DrawingCommands:
    COMMANDS = {
        'drawings': '_on_drawings',
        'save_drawings': '_on_save_drawings',
        'clear_drawings': '_on_clear_drawings',
    }

    def _on_drawings(self, payload=None) -> None:
        """前端要某个键的画线（`合约|周期`）→ 推 `{type:'drawings'}` ✓

        `payload.key` 为空时把**全部**推一遍（切布局 / 重连后兜底 ✓）。
        """
        payload = payload or {}
        from . import drawings as _drawings
        try:
            if _drawings.consume_recovery_notice():
                self.push(_protocol.patch_toast(
                    '画线主文件损坏，已从备份自动恢复（请检查是否有少量丢失）',
                    'warning'))
                self.push_log('[画线] 主文件损坏 → 已从 .bak 备份恢复',
                              'warning')
        except Exception:                                        # noqa: BLE001
            ...
        key = str(payload.get('key') or '')
        if payload.get('browser'):
            rows = _drawings.browser_rows()
            alert_counts: dict[str, int] = {}
            try:
                for alert in self.alerts:
                    did = str(alert.get('drawing_id') or '')
                    if did and not alert.get('paused'):
                        alert_counts[did] = alert_counts.get(did, 0) + 1
            except Exception:                                        # noqa: BLE001
                ...
            for row in rows:
                row['alertCount'] = alert_counts.get(
                    str(row.get('id') or ''), 0)
            self.push({'type': 'drawings_browser', 'rows': rows})
            return
        if payload.get('sync_export'):
            keys = payload.get('keys')
            pkg = _drawings.sync_export(
                keys if isinstance(keys, list) else None)
            self.push({'type': 'drawings_sync_export', 'package': pkg})
            return
        if payload.get('save_strategy'):
            info = payload.get('save_strategy') or {}
            try:
                import re as _re
                name = _re.sub(r'[^\w一-龥]+', '_',
                               str(info.get('name') or 'drawing_strategy'))
                code = str(info.get('code') or '')
                if code.strip():
                    folder = os.path.join(os.path.expanduser('~'), '.minibt',
                                          'personal', 'strategies')
                    os.makedirs(folder, exist_ok=True)
                    target = os.path.join(folder, f'{name}.py')
                    tmp = target + '.tmp'
                    with open(tmp, 'w', encoding='utf-8') as handle:
                        handle.write(code)
                    os.replace(tmp, target)
                    self.push(_protocol.patch_toast(
                        f'策略已保存：{target}', 'success'))
                    self.push_log(f'[画线策略] 已保存 {target}', 'success')
                    self.push({'type': 'drawings_strategy_saved',
                               'path': target, 'name': name})
                    run_mode = str(info.get('run_mode') or '').strip().lower()
                    if run_mode in ('backtest', 'optimize'):
                        self.push({'type': 'ui_action',
                                   'action': 'open_strategy_lab',
                                   'file': target, 'mode': run_mode})
            except Exception as error:                            # noqa: BLE001
                self.push(_protocol.patch_toast(
                    f'保存策略失败：{error}', 'warning'))
            return
        if payload.get('sync_import'):
            result = _drawings.sync_import(
                payload.get('sync_import') or {},
                str(payload.get('mode') or 'merge'),
                payload.get('keys') if isinstance(
                    payload.get('keys'), list) else None,
                str(payload.get('conflict_mode') or 'merge'))
            if not result.get('conflicts') and result.get('summary'):
                result['conflicts'] = [row.get('key') for row in
                                       result.get('summary') or []
                                       if row.get('conflict')]
            self.push({'type': 'drawings_sync_import',
                       'result': result})
            for row in result.get('summary') or []:
                key = str(row.get('key') or '')
                if row.get('action') in ('unchanged', ''):
                    continue
                doc = _drawings.document(key)
                self.push({'type': 'drawings', 'key': key,
                           'items': doc['items'],
                           'version': doc['version']})
            if result.get('ok'):
                self.push_log(
                    f"画线同步完成：{len(result.get('summary') or [])} 个键",
                    'success')
            else:
                self.push_log(
                    f"画线同步失败：{result.get('error') or ''}", 'warning')
            return
        if key:
            doc = _drawings.document(key)
            self.push({'type': 'drawings', 'key': key,
                       'items': doc['items'], 'version': doc['version'],
                       'document': doc})
            if payload.get('history'):
                self.push({'type': 'drawings_history', 'key': key,
                           'history': _drawings.history_of(key, 50)})
            if payload.get('diff'):
                info = payload.get('diff') or {}
                try:
                    from_v = int(info.get('from') or 0)
                    to_v = int(info.get('to') or doc['version'])
                except (TypeError, ValueError):
                    from_v, to_v = 0, doc['version']
                self.push({'type': 'drawings_diff', 'key': key,
                           'from': from_v, 'to': to_v,
                           'diff': _drawings.diff_versions(key, from_v,
                                                           to_v)})
            if payload.get('prune_history') is not None:
                _drawings.prune_history(key,
                    int(payload.get('prune_history') or 10))
                self.push({'type': 'drawings_history', 'key': key,
                           'history': _drawings.history_of(key, 50)})
            if payload.get('snapshots'):
                self.push({'type': 'drawings_snapshots', 'key': key,
                           'snapshots': _drawings.list_snapshots(key)})
            if payload.get('version_tree'):
                self.push({'type': 'drawings_version_tree', 'key': key,
                           'tree': _drawings.version_tree(key)})
            if payload.get('create_snapshot') is not None:
                _drawings.create_snapshot(
                    key, str(payload.get('create_snapshot') or ''))
                self.push({'type': 'drawings_snapshots', 'key': key,
                           'snapshots': _drawings.list_snapshots(key)})
                self.push({'type': 'drawings_version_tree', 'key': key,
                           'tree': _drawings.version_tree(key)})
            if payload.get('delete_snapshot'):
                _drawings.delete_snapshot(
                    key, str(payload.get('delete_snapshot') or ''))
                self.push({'type': 'drawings_snapshots', 'key': key,
                           'snapshots': _drawings.list_snapshots(key)})
            if payload.get('restore_snapshot'):
                result = _drawings.restore_snapshot(
                    key, str(payload.get('restore_snapshot') or ''))
                doc = _drawings.document(key)
                self.push({'type': 'drawings', 'key': key,
                           'items': doc['items'],
                           'version': doc['version']})
                try:
                    self._sync_drawing_alerts_after_save(
                        key, doc['items'])
                except Exception:                            # noqa: BLE001
                    ...
                if not result.get('ok'):
                    self.push_log(
                        f"恢复快照失败：{result.get('reason') or ''}",
                        'warning')
            return
        for name, items in _drawings.all_drawings().items():
            doc = _drawings.document(name)
            self.push({'type': 'drawings', 'key': name, 'items': items,
                       'version': doc['version'], 'document': doc})


    def _on_save_drawings(self, payload=None) -> None:
        """前端画完 / 删完一条 → 存盘（键 = 合约|周期，空列表 = 删掉 ✓）"""
        payload = payload or {}
        from . import drawings as _drawings
        key = str(payload.get('key') or '')
        if not key:
            return
        restore_drawing_id = str(payload.get('restore_drawing_id') or '')
        if restore_drawing_id:
            result = _drawings.restore_drawing(
                key, restore_drawing_id,
                int(payload.get('restore_version') or 0))
            if result:
                saved = list(result.get('items') or [])
                doc = _drawings.document(key)
                self.push({'type': 'drawings', 'key': key, 'items': saved,
                           'version': doc['version']})
                try:
                    self._sync_drawing_alerts_after_save(key, saved)
                except Exception:                            # noqa: BLE001
                    ...
                return
        restore_version = payload.get('restore_version')
        if restore_version is not None and str(restore_version) != '':
            result = _drawings.restore_version(
                key, int(restore_version))
            saved = list(result.get('items') or [])
            doc = _drawings.document(key)
            self.push({'type': 'drawings', 'key': key, 'items': saved,
                       'version': doc['version']})
            try:
                self._sync_drawing_alerts_after_save(key, saved)
            except Exception:                                # noqa: BLE001
                ...
            return
        ops = payload.get('ops')
        if isinstance(ops, list):
            if payload.get('merge'):
                result = _drawings.rebase_patch(
                    key, ops, payload.get('base_version'))
            else:
                result = _drawings.apply_patch(
                    key, ops, payload.get('base_version'))
            saved = list(result.get('items') or [])
            doc = _drawings.document(key)
            patch = {'type': 'drawings_patch', 'key': key,
                     'version': int(result.get('version') or doc['version']),
                     'ops': ops, 'applied': int(result.get('applied') or 0),
                     'conflict': bool(result.get('conflict')),
                     'merged': bool(result.get('merged')),
                     'skipped': result.get('skipped') or [],
                     'reason': result.get('reason') or ''}
            # Item 12：成功时只下发 ops（不再带完整 items）；冲突时附带
            # 当前最新 items 让客户端重载 ✓
            if result.get('conflict'):
                patch['items'] = doc['items']
            self.push(patch)
            if result.get('conflict'):
                self.push({'type': 'drawings', 'key': key,
                           'items': doc['items'],
                           'version': doc['version'], 'conflict': True})
        else:
            items = payload.get('items')
            saved = _drawings.save(key, items if isinstance(items, list) else [])
            # ★ 广播给所有已连接窗口 / 页面：多格同键、多窗口实时同步 ✓
            self.push({'type': 'drawings', 'key': key, 'items': saved,
                       'version': _drawings.version_of(key)})
        # ★ 画线移动 / 删除 → 联动预警跟随 / 暂停 ✓
        try:
            self._sync_drawing_alerts_after_save(key, saved)
        except Exception:                                    # noqa: BLE001
            ...
        self.push_log_once(f'drawings-saved:{key}',
                           f'画线已保存：{key}（{len(saved)} 个）')


    def _on_clear_drawings(self, payload=None) -> None:
        """「清除画线」→ 删这个键（同键的图都会清 ✓）"""
        payload = payload or {}
        from . import drawings as _drawings
        key = str(payload.get('key') or '')
        _drawings.clear(key)
        self.push({'type': 'drawings', 'key': key, 'items': [],
                   'version': _drawings.version_of(key)})
        try:
            self._sync_drawing_alerts_after_save(key, [])
        except Exception:                                    # noqa: BLE001
            ...
        if key:
            self.push_log(f'已清除画线：{key}', 'info')

