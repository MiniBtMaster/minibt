# -*- coding: utf-8 -*-
"""编辑器 / 调试 / 检查点命令（P2-2 从 app.py 拆出的域 mixin）。"""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Any

from . import protocol as _protocol
from .app_helpers import _open_path, _pick_strategy_class
from .feeds import pick_feed
from .help_text import EDITOR_HELP_EN

__all__ = ['EditorCommands']


class EditorCommands:
    COMMANDS = {
        'editor_add_indicator': '_on_editor_add_indicator',
        'editor_help': '_on_editor_help',
        'editor_format': '_on_editor_format',
        'editor_dirty': '_on_editor_dirty',
        'editor_format_range': '_on_editor_format_range',
        'editor_list': '_on_editor_list',
        'editor_open': '_on_editor_open',
        'editor_open_external': '_on_editor_open_external',
        'editor_restore': '_on_editor_restore',
        'editor_check': '_on_editor_check',
        'editor_save': '_on_editor_save',
        'editor_apply_edits': '_on_editor_apply_edits',
        'editor_new': '_on_editor_new',
        'editor_delete': '_on_editor_delete',
        'editor_drafts': '_on_editor_drafts',
        'dev_tool': '_on_dev_tool',
        'checkpoint_list': '_on_checkpoint_list',
        'checkpoint_diff': '_on_checkpoint_diff',
        'checkpoint_restore': '_on_checkpoint_restore',
    }

    def _on_editor_help(self, payload=None) -> None:
        """编辑器「帮助」→ 指标 / 策略 / 回测 / 参数优化 的使用说明 ✓"""
        self.push({'type': 'editor_help', 'text': self.EDITOR_HELP,
                   'text_en': EDITOR_HELP_EN})


    def _editor_minibt_path(self) -> str:
        """设置 → 个性化 → 编辑器：**用户手填的 minibt 路径**（默认不启用）✓

        用途：没装 minibt、仓库又不在「被编辑文件的上级」时，编辑器（jedi）
        找不到 ``minibt`` → 悬停 / 补全没有注释。开启后就用这里的路径
        （仓库根 ``C:/.../owen`` 或包目录 ``C:/.../owen/minibt`` 都认 ✓）。
        """
        from . import user_prefs as _prefs
        try:
            values = _prefs.settings() or {}
        except Exception:                                    # noqa: BLE001
            return ''
        path = str(values.get('editor_minibt_path') or '').strip()
        # ★ 用户反馈「设置里填了 minibt 路径也不生效」：以前必须**另外勾选**
        #   `editor_minibt_path_enabled` 才认（默认关）→ 现在**填了就生效**，
        #   该开关只在显式 `false` 时用来关掉（想临时停用就取消勾选 ✓）
        if values.get('editor_minibt_path_enabled') is False:
            return ''
        return path


    def _on_editor_format(self, payload=None) -> None:
        """右键「格式化」（black / yapf → 保守清理 ✓）"""
        from . import explorer as _fs
        payload = payload or {}
        result = _fs.format_python(str(payload.get('text') or ''))
        self.push({'type': 'editor_formatted',
                   'path': str(payload.get('path') or ''),
                   'text': result.get('text') or '',
                   'tool': result.get('tool') or 'basic'})


    def _on_editor_dirty(self, payload=None) -> None:
        """记「还没保存的文件」（`DeskWindow` 关窗前用它弹确认 ✓ v1.3.7）"""
        payload = payload or {}
        files = []
        for raw in payload.get('files') or []:
            text = str(raw or '').strip()
            if text:
                files.append(text)
        self._dirty_files = files


    def _on_editor_format_range(self, payload=None) -> None:
        """格式化**选区**：去掉公共缩进 → 格式化 → 补回缩进 ✓"""
        from . import explorer as _fs
        payload = payload or {}
        text = str(payload.get('text') or '')
        indent = str(payload.get('indent') or '')
        body = text
        # 选区通常带着外层缩进 → 先按最小缩进 dedent（`ruff format` 才认）
        prefixes = [len(line) - len(line.lstrip()) for line in body.split('\n')
                    if line.strip()]
        cut = min(prefixes) if prefixes else 0
        if cut:
            body = '\n'.join(line[cut:] if line.strip() else line
                             for line in body.split('\n'))
        result = _fs.format_python(
            body if body.endswith('\n') else body + '\n')
        formatted = str(result.get('text') or body)
        if not formatted.endswith('\n'):
            formatted += '\n'
        # 补回原来的缩进（空格 / 制表符都按原前缀补 ✓）
        pad = indent or ' ' * cut
        if pad:
            formatted = '\n'.join(
                (pad + line) if line.strip() else line
                for line in formatted.split('\n'))
        self.push({'type': 'editor_formatted_range',
                   'path': str(payload.get('path') or ''),
                   'text': formatted.rstrip('\n'),
                   'tool': result.get('tool') or 'basic'})


    def _on_editor_list(self, _payload=None) -> None:
        """文件树：个人指标 / 个人策略 ✓"""
        from . import personal as _pi
        try:
            data = _pi.list_files()
        except Exception as error:                               # noqa: BLE001
            self.push_log(f'读取个人目录失败：{error!r}', 'error')
            data = {'root': _pi.PERSONAL_ROOT,
                    'indicators': [], 'strategies': [], 'error': repr(error)}
        self.push({'type': 'editor_files', **data})


    def _on_editor_open(self, payload) -> None:
        """打开一个文件（读源码 ✓）；顺便记住"上次打开的文件" ✓"""
        from . import personal as _pi
        from . import user_prefs as _prefs
        path = str(payload.get('path') or '')
        if path and os.path.isfile(path):
            _prefs.set_setting('editor_last_file', os.path.abspath(path))
        result = _pi.read_file(path)
        if not result.get('ok'):
            self.push(_protocol.patch_toast(
                str(result.get('error') or '打开失败'), 'warning'))
            return
        self._attach_editor_draft(result)
        self.push({'type': 'editor_file', 'file': result})


    def _on_editor_open_external(self, payload=None) -> None:
        """在 VS Code 中打开当前文件并定位到行列（找不到就回退系统默认）✓"""
        from . import external_editor as _external
        data = payload if isinstance(payload, dict) else {}
        path = str(data.get('path') or '').strip()
        if not path or not os.path.isfile(path):
            message = '文件不存在或还没保存，无法在外部编辑器打开'
            self.push(_protocol.patch_toast(message, 'warning'))
            self.push({'type': 'editor_external', 'ok': False,
                       'path': path, 'message': message,
                       'app': '', 'error': 'missing_file'})
            return
        result = _external.open_in_vscode(
            path, float(data.get('line') or 1),
            float(data.get('column') or 1))
        app_name = str(result.get('app') or '')
        if result.get('ok'):
            message = (f'已在 {app_name or "VS Code"} 中打开 '
                       f'{os.path.basename(path)}（第 '
                       f'{int(float(data.get("line") or 1))} 行）')
            self.push_log(message, 'info')
            self.push(_protocol.patch_toast(message, 'success'))
            self.push({'type': 'editor_external', 'ok': True,
                       'path': os.path.abspath(path), 'app': app_name,
                       'message': message, 'error': ''})
            return
        if str(result.get('code') or '') == 'not_found':
            # 没装 VS Code → 回退系统默认程序，同时把安装提示给用户 ✓
            error = _open_path(os.path.abspath(path))
            if not error:
                message = ('未找到 VS Code 命令行（code），已用系统默认程序打开'
                           '；想用 VS Code 请安装 Shell Command: Install '
                           '"code" command in PATH')
                self.push_log(message, 'warning')
                self.push(_protocol.patch_toast(message, 'info'))
                self.push({'type': 'editor_external', 'ok': True,
                           'path': os.path.abspath(path), 'app': 'system',
                           'message': message, 'error': ''})
                return
        message = str(result.get('message') or '打开外部编辑器失败')
        self.push_log(message, 'warning')
        self.push(_protocol.patch_toast(message, 'warning'))
        self.push({'type': 'editor_external', 'ok': False,
                   'path': os.path.abspath(path), 'app': app_name,
                   'message': message,
                   'error': str(result.get('error') or '')})


    def _on_editor_restore(self, payload=None) -> None:
        """恢复上次打开的文件（资源管理器根目录已由 `explorer_root` 恢复 ✓）

        前端在编辑器第一次显示时发这个命令；文件已经不在了就静默忽略，
        不会弹错误（用户可能删了/改名了 ✓）。
        """
        from . import user_prefs as _prefs         # noqa: I001
        from . import personal as _pi
        if (payload or {}).get('path'):
            stored = str(payload.get('path'))
        else:
            stored = str(_prefs.settings().get('editor_last_file') or '')
        if not stored or not os.path.isfile(stored):
            return
        result = _pi.read_file(stored)
        if result.get('ok'):
            self._attach_editor_draft(result)
            self.push({'type': 'editor_file', 'file': result})


    def _on_editor_check(self, payload) -> None:
        """只做语法检查（不写盘 ✓）"""
        from . import personal as _pi
        result = _pi.check_source(str(payload.get('text') or ''),
                                  str(payload.get('path') or '<editor>'))
        self.push({'type': 'editor_check', 'path': str(payload.get('path') or ''),
                   'result': result})


    def _on_editor_save(self, payload) -> None:
        """保存源码 → 校验 → **重扫个人目录**（指标立即可用 ✓）"""
        from . import personal as _pi
        path = str(payload.get('path') or '')
        text = str(payload.get('text') or '')
        # ★ D4：外部修改冲突检测（磁盘 mtime 变了且内容不同 → 不静默覆盖）
        if not payload.get('force') and payload.get('base_mtime'):
            try:
                from . import developer as _developer
                conflict = _developer.conflict_check(
                    path, float(payload.get('base_mtime') or 0), text)
            except Exception:                                    # noqa: BLE001
                conflict = None
            if conflict:
                self.push({'type': 'editor_conflict',
                           'path': os.path.abspath(path),
                           'name': os.path.basename(path),
                           'editor_text': text,
                           **conflict})
                return
        # ★ 保存时自动格式化（设置里打开才做；只对 .py 且只改空白，不改语义 ✓）
        if payload.get('format') and path.lower().endswith(('.py', '.pyi')):
            from . import explorer as _fs
            formatted = _fs.format_python(text)
            if formatted.get('ok'):
                text = str(formatted.get('text') or text)
        from . import checkpoints as _checkpoints
        path_exists = bool(path and os.path.isfile(path))
        before_text = _checkpoints.read_exact(path)
        can_checkpoint = (not path_exists) or before_text is not None
        result = _pi.write_file(path, text, root=self.explorer_root())
        if not result.get('ok'):
            self.push({'type': 'editor_check', 'path': path,
                       'result': {'ok': False,
                                  'line': int(result.get('line') or 0),
                                  'error': str(result.get('error') or '保存失败')}})
            self.push(_protocol.patch_toast(
                f'保存失败：{result.get("error")}', 'error'))
            return
        self.push({'type': 'editor_check', 'path': path,
                   'result': _pi.check_source(text, path)})
        checkpoint = None
        try:
            if can_checkpoint:
                checkpoint = _checkpoints.record_change(
                    result['path'],
                    before_text if path_exists else None,
                    text, source='editor', tool='editor_save',
                    root=self.explorer_root())
        except Exception:                                    # noqa: BLE001
            checkpoint = None
        try:
            from . import developer as _developer
            _developer.delete_draft(result['path'])
        except Exception:                                    # noqa: BLE001
            ...
        self.push({'type': 'editor_saved', 'path': result['path'],
                   'name': result.get('name') or '',
                   'mtime': result.get('mtime'),
                   'text': text,
                   'checkpoint': checkpoint or {},
                   # ★ 「另存」时前端传 `from`（临时文件路径）→ 回给它，
                   #   前端把那个页签换成新路径（之后就是普通覆盖保存 ✓）
                   'from': str(payload.get('from') or ''),
                   'temp': False})
        self._push_explorer(os.path.dirname(result['path']), fresh=True)
        self.push(_protocol.patch_toast(
            f'已保存 {result.get("name") or ""}', 'success'))
        # 现在任何打开过的文件都能保存（不只是个人目录里的）→ 日志别再说"个人源码" ✓
        self.push_log(f'已保存：{result["path"]}', 'success')
        self._refresh_personal()


    def _on_editor_apply_edits(self, payload=None) -> None:
        """批量应用重命名等 LSP TextEdit 到磁盘文件（两阶段 + 失败回滚 ✓ 2026-12-24）"""
        from . import editor_edits as _edits
        from . import personal as _pi
        from . import checkpoints as _checkpoints
        from . import developer as _developer
        data = payload if isinstance(payload, dict) else {}
        items = data.get('files') if isinstance(data.get('files'), list) else []
        results: list[dict[str, Any]] = [
            {'path': os.path.abspath(str(item.get('path') or ''))
             if isinstance(item, dict) and str(item.get('path') or '').strip()
             else '',
             'ok': False, 'changed': 0, 'text': '', 'error': ''}
            for item in items
        ]
        staged: list[dict[str, Any]] = []
        compute_error = ''
        for index, item in enumerate(items):
            result = results[index]
            if not isinstance(item, dict):
                compute_error = '无效的编辑项'
                continue
            raw_path = str(item.get('path') or '').strip()
            path = os.path.abspath(raw_path) if raw_path else ''
            edits = item.get('edits') if isinstance(item.get('edits'), list) else []
            if not path or not os.path.isfile(path) or not edits:
                result['error'] = '文件不存在或没有编辑'
                compute_error = compute_error or result['error']
                continue
            try:
                expected_fp = item.get('fingerprint')
                if expected_fp and not _edits.fingerprint_matches(
                        path, expected_fp):
                    raise RuntimeError(
                        '文件已被外部修改，请重新预览后再应用')
                with open(path, encoding='utf-8', errors='replace') as fh:
                    before = fh.read()
                after = _edits.apply_lsp_edits(before, edits)
                staged.append({
                    'index': index, 'path': path, 'before': before,
                    'after': after, 'edits': len(edits),
                })
            except Exception as error:                       # noqa: BLE001
                result['error'] = str(error)
                compute_error = compute_error or str(error)
        if compute_error:
            for index, result in enumerate(results):
                if not result.get('error'):
                    result['error'] = f'已取消（其他文件失败：{compute_error}）'
            self._push_edit_results(results)
            return
        written: list[tuple[str, str]] = []
        try:
            for entry in staged:
                if entry['before'] == entry['after']:
                    continue
                written_result = _pi.write_file(
                    entry['path'], entry['after'], root=self.explorer_root())
                if not written_result.get('ok'):
                    raise RuntimeError(str(written_result.get('error') or '写盘失败'))
                written.append((entry['path'], entry['before']))
        except Exception as error:                           # noqa: BLE001
            # 失败回滚：把已写入的文件恢复原内容（不再走语法预检）✓
            for path, before in reversed(written):
                try:
                    with open(path, 'w', encoding='utf-8', newline='') as fh:
                        fh.write(before)
                except OSError:
                    pass
            message = f'写入失败，已回滚：{error}'
            for result in results:
                result['ok'] = False
                result['error'] = message
            self._push_edit_results(results)
            return
        directories: set[str] = set()
        for entry in staged:
            index = entry['index']
            result = results[index]
            checkpoint = None
            if entry['before'] != entry['after']:
                try:
                    checkpoint = _checkpoints.record_change(
                        entry['path'], entry['before'], entry['after'],
                        source='editor', tool='editor_rename',
                        root=self.explorer_root())
                except Exception:                            # noqa: BLE001
                    checkpoint = None
                try:
                    _developer.delete_draft(entry['path'])
                except Exception:                            # noqa: BLE001
                    pass
                directories.add(os.path.dirname(entry['path']))
            result.update({
                'ok': True,
                'changed': entry['edits'] if entry['before'] != entry['after'] else 0,
                'text': entry['after'],
                'checkpoint': checkpoint or {},
                'error': '',
            })
        self._push_edit_results(results, directories)


    def _push_edit_results(self, results: list[dict[str, Any]],
                           directories: set[str] | None = None) -> None:
        """推送批量编辑结果并刷新目录 / 个人列表 ✓"""
        self.push({'type': 'editor_edits_applied', 'results': results})
        for folder in (directories or set()):
            try:
                self._push_explorer(folder, fresh=True)
            except Exception:                                # noqa: BLE001
                pass
        if results:
            ok_count = sum(1 for item in results if item.get('ok'))
            self.push_log(f'批量编辑：成功 {ok_count}/{len(results)} 个文件',
                          'info')
            if ok_count:
                try:
                    self._refresh_personal()
                except Exception:                            # noqa: BLE001
                    pass


    def _on_editor_new(self, payload) -> None:
        """按模板新建（指标 / 策略 ✓）"""
        from . import personal as _pi
        kind = 'strategy' if str(payload.get('kind')) == 'strategy' \
            else 'indicator'
        result = _pi.create_file(kind, str(payload.get('name') or ''),
                                 overwrite=bool(payload.get('overwrite')),
                                 template=str(payload.get('template') or ''))
        if not result.get('ok'):
            self.push(_protocol.patch_toast(
                str(result.get('error') or '新建失败'), 'warning'))
            return
        self.push({'type': 'editor_file', 'file': {
            'ok': True, 'path': result['path'], 'name': result['name'],
            'kind': result['kind'], 'text': result.get('text') or '',
            'mtime': 0.0, 'new': True}})
        self.push({'type': 'editor_saved', 'path': result['path'],
                   'name': result['name'], 'mtime': 0.0})
        self._push_explorer(os.path.dirname(result['path']), fresh=True)
        self._refresh_personal()


    def _on_editor_delete(self, payload) -> None:
        """删文件 ✓"""
        from . import personal as _pi
        result = _pi.delete_file(str(payload.get('path') or ''))
        if not result.get('ok'):
            self.push(_protocol.patch_toast(
                str(result.get('error') or '删除失败'), 'warning'))
            return
        self.push({'type': 'editor_deleted', 'path': result['path']})
        self._push_explorer(os.path.dirname(result['path']), fresh=True)
        self.push(_protocol.patch_toast('已删除', 'success'))
        self._on_editor_list({})
        self._refresh_personal()


    def _on_editor_drafts(self, payload=None) -> None:
        """未保存草稿：list / get / save / delete / clear（D4 恢复中心 ✓）"""
        from . import developer as _developer
        data = payload if isinstance(payload, dict) else {}
        action = str(data.get('action') or 'list').strip().lower()
        if action == 'save':
            item = _developer.save_draft(
                data.get('path'), data.get('text'),
                base_mtime=float(data.get('base_mtime') or 0),
                source=str(data.get('source') or 'editor'))
            self.push({'type': 'editor_drafts', 'action': 'save',
                       'path': str(data.get('path') or ''),
                       'item': item or {}})
            return
        if action == 'get':
            record = _developer.get_draft(data.get('path'))
            self.push({'type': 'editor_drafts', 'action': 'get',
                       'path': str(data.get('path') or ''),
                       'item': record or None})
            return
        if action == 'delete':
            deleted = _developer.delete_draft(
                data.get('path'), draft_id=str(data.get('id') or ''))
            self.push({'type': 'editor_drafts', 'action': 'delete',
                       'path': str(data.get('path') or ''),
                       'deleted': bool(deleted),
                       'items': _developer.list_drafts()})
            return
        if action == 'clear':
            cleared = _developer.clear_drafts()
            self.push({'type': 'editor_drafts', 'action': 'clear',
                       'cleared': cleared, 'items': []})
            return
        self.push({'type': 'editor_drafts', 'action': 'list',
                   'items': _developer.list_drafts(
                       int(data.get('limit') or 50))})


    def _on_dev_tool(self, payload=None) -> None:
        """开发者工具：模板目录 / 热重载 / VS Code attach 配置（D4 ✓）"""
        from . import developer as _developer
        data = payload if isinstance(payload, dict) else {}
        action = str(data.get('action') or '').strip().lower()
        if action == 'templates':
            self.push({'type': 'dev_tool', 'action': 'templates',
                       'items': _developer.templates(
                           str(data.get('kind') or ''))})
            return
        if action == 'attach_config':
            root = str(data.get('root') or self.explorer_root() or
                       os.getcwd())
            try:
                port = int(data.get('port') or 5678)
            except (TypeError, ValueError):
                port = 5678
            result = _developer.attach_config(
                root, port=port,
                name=str(data.get('name') or 'minibt desk: attach'))
            self.push({'type': 'dev_tool', 'action': 'attach_config',
                       **result})
            if result.get('ok'):
                self.push_log(f"已写入 VS Code 调试配置：{result.get('path')}",
                              'success')
                self.push(_protocol.patch_toast(
                    '已生成 VS Code attach 配置', 'success'))
            else:
                self.push(_protocol.patch_toast(
                    str(result.get('error') or '生成配置失败'), 'warning'))
            return
        if action == 'reload':
            from . import personal as _pi
            path = str(data.get('path') or '')
            result = _pi.reload_path(path)
            self._refresh_personal()
            self.push({'type': 'dev_tool', 'action': 'reload', **result})
            count = len(result.get('entries') or [])
            self.push(_protocol.patch_toast(
                f'已热重载：{os.path.basename(path) or path}'
                + (f'（{count} 项）' if count else ''), 'success'))
            return
        self.push({'type': 'dev_tool', 'action': action,
                   'ok': False, 'error': f'未知 action：{action}'})


    def _on_checkpoint_list(self, payload=None) -> None:
        """列出文件检查点（按路径 / 会话，只返回元数据）✓"""
        from . import checkpoints as _checkpoints
        data = payload if isinstance(payload, dict) else {}
        path = str(data.get('path') or '')
        session = str(data.get('session') or '')
        try:
            limit = int(data.get('limit') or 50)
        except (TypeError, ValueError):
            limit = 50
        items = _checkpoints.list_checkpoints(
            path=path, session_id=session, limit=limit)
        self.push({'type': 'checkpoints', 'path': path,
                   'session': session, 'items': items})


    def _on_checkpoint_diff(self, payload=None) -> None:
        """取某条检查点的 before / after 用于差异显示 ✓"""
        from . import checkpoints as _checkpoints
        data = payload if isinstance(payload, dict) else {}
        result = _checkpoints.diff_payload(data.get('id'))
        if not result:
            self.push(_protocol.patch_toast('检查点不存在或已清理', 'warning'))
            return
        self.push({'type': 'checkpoint_diff', **result})


    def _on_checkpoint_restore(self, payload=None) -> None:
        """把文件恢复到某条检查点的 before（回退本身也记一条检查点）✓"""
        from . import checkpoints as _checkpoints
        data = payload if isinstance(payload, dict) else {}
        result = _checkpoints.restore_checkpoint(
            data.get('id'), root=str(data.get('root') or self.explorer_root()))
        if not result:
            self.push(_protocol.patch_toast('回退失败：检查点不存在或文件不可写',
                                            'error'))
            return
        self.push({'type': 'checkpoint_restored', **result})
        path = str(result.get('path') or '')
        if path:
            self._push_explorer(os.path.dirname(path), fresh=True)
        try:
            self._refresh_personal()
        except Exception:                                    # noqa: BLE001
            ...
        self.push(_protocol.patch_toast(
            '已回退到检查点' + ('（文件已删除）' if result.get('deleted')
                              else ''), 'success'))

    def _on_editor_add_indicator(self, payload=None) -> None:
        """按**文件路径**把里面的指标加到图表（类 / 函数都认 ✓）

        分类名取自 `personal` 登记的目录；目录没登记就先登记一次（这样
        「打开任意文件夹 → 加指标」也能用 ✓）。
        """
        # ★ 用户主动重新「加到图表」→ 解除之前的超时暂停 ✓
        try:
            _path = str((payload or {}).get('path') or '')
            if _path and _path in getattr(self, '_strat_blocked', {}):
                self._strat_blocked.pop(_path, None)
                self.push_log(
                    f'策略 {os.path.basename(_path)} 已重新加载'
                    '（解除超时暂停）', 'info')
        except Exception:                                        # noqa: BLE001
            ...
        from . import personal as _pi
        from .app import (imported_indicator_entries, strategy_choices,
                          LOCAL_STRATEGY_REPLAY_BARS)
        payload_data = payload or {}
        strategy_params = (dict(payload_data.get('strategy_params'))
                           if isinstance(payload_data.get('strategy_params'),
                                         dict) else None)
        params_update = bool(payload_data.get('_params_update'))
        path = str(payload_data.get('path') or '')
        if not path or not os.path.isfile(path):
            self.push(_protocol.patch_toast('文件不存在', 'warning'))
            return
        # ★ A5：按文件路径加到图表前做预检（语法 / 危险调用 / 合成冒烟）；
        #   只是导入其它指标的文件没有自己的入口 → 只警告不拦 ✓
        # ★ 用户 2026-12-26：预检要 import 文件 + 合成数据跑一遍（cci.py 实测
        #   **3.4s**）→ 以前同步跑在 Qt 主线程 → 打开策略页「界面卡顿 3.5s」✗
        #   → 现在丢**后台线程**，预检通过后再把这条命令丢回主线程接着做 ✓
        #   （`_preflight_done` 标记 = 已经过检，别再跑一遍）
        if path.lower().endswith('.py') and not (payload or {}).get(
                '_preflight_done'):
            def preflight_work() -> None:
                try:
                    from . import indicator_preflight as _pf
                    smoke = True
                    if (payload or {}).get('local'):
                        try:
                            with open(path, encoding='utf-8') as _fh:
                                smoke = 'self.klines' not in _fh.read()
                        except Exception:                        # noqa: BLE001
                            smoke = True
                    pre = _pf.preflight_file(
                        path, kind='auto', smoke=smoke,
                        require_entry=False)
                except Exception as error:                   # noqa: BLE001
                    pre = {'ok': True, 'warning': f'预检跳过：{error!r}'}
                if not pre.get('ok'):
                    where = (f'（第 {pre.get("line")} 行）'
                             if pre.get('line') else '')
                    message = (f'{os.path.basename(path)} 预检未通过：'
                               f'{pre.get("error") or "脚本无效"}{where}')
                    self.push_log(message, 'error')
                    self.push(_protocol.patch_toast(message, 'warning'))
                    return
                follow = dict(payload or {})
                follow['_preflight_done'] = True
                submit = getattr(self, 'submit_command', None)
                if callable(submit):
                    submit({'cmd': 'editor_add_indicator', 'payload': follow})
                else:                                        # 没有命令队列 → 接着做
                    self._on_editor_add_indicator(follow)

            if os.environ.get('PYTEST_CURRENT_TEST'):
                preflight_work()      # 单测：同步（要立刻看到结果 ✓）
                return
            try:
                threading.Thread(target=preflight_work, name='desk-preflight',
                                 daemon=True).start()
                return
            except Exception:                                    # noqa: BLE001
                preflight_work()
                return
        folder = os.path.dirname(path)
        # ★ 策略固定合约 → 通知前端锁定商品搜索框（指标为空，不影响 ✓）
        try:
            _page = (str((payload or {}).get('page') or '')
                     or str(getattr(self, '_active_local_page', '') or ''))
            if _page:
                self.push({'type': 'tv_pinned', 'page': _page, 'path': path,
                           'pinned': self.strategy_pinned_contracts(path)})
        except Exception:                                    # noqa: BLE001
            ...
        # ★ 「只读叠加」：策略只算线、不交易（本地 / 实时图表都可叠多个 ✓）
        if payload.get('overlay'):
            if payload.get('local'):
                self._on_local_add_overlay(payload)
            else:
                self._on_realtime_add_overlay(payload)
            return
        # ★ 本地图表：指标走 `local_add_indicator`（按 CSV 重算 ✓）
        if payload.get('local'):
            name = str(payload.get('symbol') or '')
            cell = max(0, int(payload.get('cell') or 0))
            if not name:
                # ★ 空白本地图表页（`Gui.Desk` 里 `open_local_chart` 不指定
                #   CSV）也能「加到图表」：按策略里的本地合约名自动选一个 ✓
                try:
                    from .strategy_plan import analyze as _plan
                    contracts = [str(item) for item in
                                 (_plan(path).get('contracts') or [])
                                 if str(item)]
                except Exception:                            # noqa: BLE001
                    contracts = []
                known = {str(item.get('name') or '')
                         for item in self.local_store().items()}
                for item in contracts:
                    if item in known:
                        name = item
                        break
                if not name:
                    name = str(getattr(self, 'last_symbol', '') or '')
            module = _pi._import_file(path)
            if module is not None and name:
                from . import strategy_overlay as _overlay
                found = _overlay.classes_of(module)
                strategies = found.get('strategy') or []
                if strategies:
                    # ★ 本地图表也支持策略（用 CSV 的 frame 跑一遍 ✓）
                    cls = _pick_strategy_class(
                        strategies,
                        str((payload or {}).get('strategy') or ''))
                    # ★ 本页页签 id（策略 / 指标都按「页」存 ✓）
                    page = (str((payload or {}).get('page') or '')
                            or str(getattr(self, '_active_local_page', '')
                                   or ''))
                    # ★ 文件里有**多个策略**且用户没指定 → 弹窗让用户选 ✓
                    #   （以前默认用第一个，多策略文件没法选 ✗）
                    if len(strategies) > 1 and not str(
                            (payload or {}).get('strategy') or '').strip():
                        self.push({
                            'type': 'strategy_choice', 'path': path,
                            'mode': 'local', 'local': True,
                            'symbol': name, 'cell': cell, 'page': page,
                            'strategies': strategy_choices(strategies),
                        })
                        self.push_log(
                            f'{os.path.basename(path)} 里有 {len(strategies)} 个'
                            '策略，请选择要加到图表的那个', 'info')
                        return
                    # ★ 记下「本页现在有哪些 CSV」：自动布局会改写
                    #   `_local_cell_names` → 清上一个策略时要用**旧**的 ✓
                    page_names = set()
                    if name:
                        page_names.add(str(name))
                    page_names.update(
                        str(value) for value in
                        (getattr(self, '_local_cell_names', {}) or {}).values()
                        if value)
                    store = self.local_store()
                    # ★ **自动流程**：策略里 get_kline(LocalDatas.x) 写到的
                    #   本地 CSV → 自动选布局 + 按顺序装到各格，再运行策略 ✓
                    from .strategy_plan import analyze as _analyze_strategy
                    plan = _analyze_strategy(path)
                    contracts = [str(item) for item
                                 in (plan.get('contracts') or [])
                                 if str(item)]
                    if contracts:
                        # ★ 恢复已保存布局时，布局里的合约已经全部加载到
                        #   `_local_cell_names` → 不要再 `_auto_layout_local`
                        #   重推 layout / 重载数据。那会打断刚恢复的指标，
                        #   用户看到“指标闪一下又消失” ✗。
                        loaded_cells = {
                            str(value) for value in
                            (getattr(self, '_local_cell_names', {}) or {}).values()
                        }
                        already_loaded = set(contracts) <= loaded_cells
                        known = {str(item.get('name') or '')
                                 for item in store.items()}
                        missing = [item for item in contracts
                                   if item not in known]
                        if missing:
                            message = (f'策略里的本地合约找不到：'
                                       f'{"、".join(missing)}')
                            self.push_log(message, 'warning')
                            self.push_alert(
                                '策略合约不在本地数据里', message,
                                detail=f'本地数据：'
                                       f'{"、".join(sorted(known)) or "（空）"}',
                                level='warning')
                            return
                        if len(contracts) > 4:
                            message = (f'策略需要 {len(contracts)} 个本地合约；'
                                       '自动布局目前最多支持 4 个')
                            self.push_log(message, 'warning')
                            self.push_alert('合约数量太多', message,
                                            level='warning')
                            return
                        if not already_loaded:
                            # ★ 把策略的 `desk_layout` 交给自动布局 ✓
                            self._local_layout_source = cls
                            try:
                                self._auto_layout_local(contracts,
                                                        current=name,
                                                        strategy=cls)
                            finally:
                                self._local_layout_source = None
                            name = contracts[0]
                            cell = 0
                        else:
                            # 保持已恢复的布局 / 各格指标；策略仍按当前格跑 ✓
                            cell_names = getattr(
                                self, '_local_cell_names', {}) or {}
                            for index, cell_name in cell_names.items():
                                if str(cell_name) == str(name):
                                    cell = int(index)
                                    break
                    else:
                        preview = self._local_frames_for_strategy(name, cell)
                        need = max(1, int(plan.get('klines') or 1))
                        if need > len(preview):
                            message = (f'策略使用 klines1..klines{need} 写法'
                                       '（没有 get_kline 合约名）→ 必须先选好'
                                       '布局并加载本地合约；当前本地图表只有 '
                                       f'{len(preview)} 个合约')
                            self.push_log(message, 'warning')
                            self.push_alert(
                                '策略需要的K线数量不够', message,
                                detail='请先用「布局」切成对应格数，并在每格'
                                       '加载策略需要的本地 CSV，再加策略。',
                                level='warning')
                            return
                    try:
                        frame = store.frame(name)
                    except Exception:                        # noqa: BLE001
                        frame = None
                    if frame is None or len(frame) == 0:
                        message = f'本地数据 {name} 还没加载，先打开一次图表再试'
                        self.push_log(message, 'warning')
                        self.push_alert('本地图表没有数据', message,
                                        detail=name)
                        return
                    # ★ **多布局多合约**：把每个格子加载的 CSV 按格序一起交给
                    #   策略 → `self.klines1 / klines2 …` 分别对应格 1 / 格 2 ✓
                    frames = self._local_frames_for_strategy(name, cell)
                    # ★ 先校验 `klinesN` 数量（不通过就别跑，直接给出可读提示 ✓）
                    if not self._check_strategy_klines_usage(path, frames):
                        return
                    # 本地策略：逐根跑一遍，stop_price / target_price 才会
                    # 随策略回放产生历史值（BtStop 的止损线在主图显示）。
                    # ★ 只回放最近 LOCAL_STRATEGY_REPLAY_BARS 根：
                    #   指标 / 信号在最后一根仍按全量重算，历史线完整；
                    #   停止线保留最近 N 根。以前 replay_bars=0 会把 10000 根
                    #   全部逐根跑（CCI 每根全量重算 → 几分钟「未响应」✗）。
                    # ★ 一个页面只放一个策略：先把**本页所有格**上的上一个策略
                    #   清掉（布局 / 指标保留），再跑新策略 ✓
                    #   `page_names` 是**自动布局之前**取的旧格子名（自动布局
                    #   会改写 `_local_cell_names` → 不取旧的就清不到旧格子 ✗）
                    if not params_update:
                        self._clear_local_page_strategies(name, also=page_names,
                                                          page=page)
                    self._local_strategy_seq += 1
                    job = self._local_strategy_seq
                    job_key = self._local_strategy_job_key(name, page)
                    self._local_strategy_jobs[job_key] = job
                    replay_bars = LOCAL_STRATEGY_REPLAY_BARS or len(frame)
                    preview_mode = bool((payload or {}).get('preview'))
                    if preview_mode:
                        self.push_log(
                            f'正在加载策略 {cls.__name__}（预览模式：只算一次）…',
                            'info')
                    else:
                        self.push_log(
                            f'正在回放策略 {cls.__name__}'
                            f'（{min(len(frame), replay_bars)} 根，后台计算）…',
                            'info')
                    threading.Thread(
                        target=self._run_local_strategy_overlay,
                        args=(name, cell, path, cls, frames, job, page,
                              list(contracts or []),
                              bool((payload or {}).get('preview')),
                              strategy_params),
                        name=f'local-strategy-{name}', daemon=True).start()
                    return
                entries = [entry for entry in _pi.scan('indicator')
                           if os.path.abspath(str(entry.get('path'))) ==
                           os.path.abspath(path)]
                if not entries:
                    # 目录没登记 → 先登记（和实时图表一致 ✓）
                    result = _pi.add_directory(folder, kind='indicator')
                    entries = [entry for entry in _pi.scan('indicator')
                               if os.path.abspath(str(entry.get('path'))) ==
                               os.path.abspath(path)]
                    _ = result
                keys = []
                for entry in entries:
                    key = str(entry.get('key') or '')
                    if key:
                        keys.append(key)
                loaded, failed = [], []
                for key in keys:
                    ok = self._on_local_add_indicator(
                        {'symbol': name, 'key': key, 'params': {},
                         'cell': cell})
                    (loaded if ok else failed).append(key.split('/')[-1])
                # ★ 只有**真的加上图**才报成功；全都失败就只留上面的报错
                #   （用户实测 2026-10-31：脚本报错没加上，却提示「已加到本地图表」✗）
                if loaded:
                    self.push_log(f'已加到本地图表：{"、".join(loaded)}',
                                  'success')
                    self.push(_protocol.patch_toast(
                        f'已加指标：{"、".join(loaded)}', 'success'))
                elif failed:
                    self.push_log(
                        f'{"、".join(failed)} 都没能加到本地图表（原因见上面的报错）',
                        'error')
                else:
                    # ★ 文件里没**定义**指标，但**导入**了指标类（btplot 那种写法）
                    #   → 直接把导入的那个加到图表 ✓
                    imported = imported_indicator_entries(module)
                    loaded2 = []
                    for entry in imported:
                        if self._on_local_add_indicator(
                                {'symbol': name, 'key': entry['key'],
                                 'params': {}, 'cell': cell}):
                            loaded2.append(entry['name'])
                    if loaded2:
                        self.push_log(
                            '已按文件里的导入加到本地图表：'
                            + '、'.join(loaded2), 'success')
                        self.push(_protocol.patch_toast(
                            f'已加指标：{"、".join(loaded2)}', 'success'))
                        return
                    message = (f'{os.path.basename(path)} 里没有可用的指标：'
                               '文件里既没有定义指标类 / 函数，也没有导入'
                               '指标目录里的指标；如果指标是在 `__main__` 里'
                               '现算的，请改用 `btplot(gui="desk")`，'
                               '或直接在「指标」面板里选')
                    self.push_log(message, 'error')
                    self.push(_protocol.patch_toast(message, 'warning'))
                return
        requested = str((payload or {}).get('symbol') or '')
        target_cell = max(0, int((payload or {}).get('cell') or 0))
        if requested in self.tabs:
            symbol_of = requested
        else:
            symbol_of = (str(getattr(self, 'last_symbol', '') or '')
                         or next(iter(self.tabs), ''))
            if symbol_of not in self.tabs:
                symbol_of = next(iter(self.tabs), '')
        # ★ `page` = 页签 id：同一合约开多页时策略**只挂这一页** ✓
        tab_id = str((payload or {}).get('page') or '')
        # ★ 第 82 轮：延迟重试载荷带 `_retry_job`；期间删除 / 替换策略后
        #   `_strat_job` 已推进，旧重试直接丢弃，不能把已删除策略重挂回来 ✓
        retry_job_raw = payload_data.get('_retry_job')
        if retry_job_raw is not None:
            guard_info = (self._page_info(tab_id, symbol_of) if tab_id
                          else self.tabs.setdefault(symbol_of, {}))
            if int(guard_info.get('_strat_job') or 0) != int(retry_job_raw):
                return
        # ★ 先看这个文件里有什么类：**策略优先**（用户要求 ✓）
        module = _pi._import_file(path)
        if module is not None:
            from . import strategy_overlay as _overlay
            found = _overlay.classes_of(module)
            strategies = found.get('strategy') or []
            if strategies:
                # ★ 同本地图表：多策略先问用户，不再默认第一个 ✓
                if len(strategies) > 1 and not str(
                        (payload or {}).get('strategy') or '').strip():
                    self.push({
                        'type': 'strategy_choice', 'path': path,
                        'mode': 'realtime', 'local': False,
                        'symbol': symbol_of,
                        'cell': int((payload or {}).get('cell') or 0),
                        'page': tab_id,
                        'strategies': strategy_choices(strategies),
                    })
                    self.push_log(
                        f'{os.path.basename(path)} 里有 {len(strategies)} 个'
                        '策略，请选择要加到图表的那个', 'info')
                    return
                cls = _pick_strategy_class(
                    strategies,
                    str((payload or {}).get('strategy') or ''))
                # ★ 一个页面只放一个策略：换策略（同一个 / 另一个）先把**上一个**
                #   清掉（含所有布局格），布局 / 指标保留 ✓
                #   ⚠ 只清**这一页**（同合约多页互不影响）✓
                if not params_update:
                    self._remove_strategy_of(symbol_of, page=tab_id)
                info = (self._page_info(tab_id, symbol_of) if tab_id
                        else self.tabs.setdefault(symbol_of, {}))
                cycle = int(info.get('cycle') or 60)
                # ★ 实时图表：天勤已连接 → 真下单（模拟盘 / 实盘看账户）；
                #   **自动流程**：按策略需要选布局 / 选合约 / 载入 K 线，
                #   再运行策略（test_4 的真实合约会先到天勤报价里校验 ✓）
                live, api, account = self._strategy_live_context(cls,
                                                                 symbol_of)
                if live and account is not None:
                    self.push_log(
                        f'策略账户：{type(account).__name__}'
                        '（按这一页选择的账户；多账户请在该页账户下拉里切）',
                        'info')
                self.push_log(
                    f'正在加载策略 {cls.__name__}（取合约 K 线 + 计算，稍等）…',
                    'info')
                _t0 = time.monotonic()
                prepared = None
                if params_update:
                    prepared = self._reuse_realtime_strategy_prepared(
                        symbol_of, info, cycle, page=tab_id)
                if not prepared:
                    prepared = self._prepare_realtime_strategy(
                        symbol_of, info, path, cls, cycle, page=tab_id)
                _dt = time.monotonic() - _t0
                if _dt >= 1.0:
                    self.push_log(f'[性能] 策略取数 {_dt:.2f}s', 'info')
                if not prepared.get('ok'):
                    attempts = int((payload or {}).get('_retry') or 0)
                    if prepared.get('retry') and attempts < 4:
                        retry_payload = dict(payload or {})
                        retry_payload['_retry'] = attempts + 1
                        if tab_id:
                            retry_payload['page'] = tab_id
                        retry_job = int(info.get('_strat_job') or 0)
                        retry_payload['_retry_job'] = retry_job
                        self._strategy_retries.append({
                            'at': time.monotonic() + 2.0,
                            'payload': retry_payload,
                            'guard_info': info,
                            'guard_job': retry_job,
                        })
                        self.push_log(
                            f'策略 {cls.__name__} 需要等待 K 线历史加载，'
                            f'2 秒后自动重试（第 {attempts + 1}/4 次）…',
                            'info')
                        return
                    message = (f'策略 {cls.__name__} 加到图表失败：'
                               f'{prepared.get("error")}')
                    self.push_log(message, 'error')
                    detail = str(prepared.get('detail')
                                 or os.path.basename(path))
                    self.push_alert('策略合约无法加载',
                                    str(prepared.get('error')),
                                    detail=detail, level='warning')
                    return
                frames = prepared.get('frames') or []
                fetch = self._fetch_strategy_frame(
                    info, cycle) if live else None
                # ★ **计算放后台线程**（`KalmanFilter` 这种 Python 循环几秒~几十秒，
                #   以前在主线程里跑 → 整个界面卡住 ✗）。K 线 / 布局已经在
                #   `_prepare_realtime_strategy()` 里推上去了 → 图上先有数据，
                #   算完再把线推上去 ✓
                job = int(info.get('_strat_job') or 0) + 1
                info['_strat_job'] = job
                if getattr(self, '_strategy_sync', False):
                    # 测试 / 脚本：**同步**跑（不用等线程，结果立刻可断言 ✓）
                    with self._strat_lock:
                        self._strat_jobs[int(job)] = {
                            'started': time.monotonic(),
                            'symbol': str(symbol_of or ''),
                            'path': str(path or ''),
                            'cls': str(getattr(cls, '__name__', '') or ''),
                            'cycle': int(cycle or 60),
                        }
                    self._run_realtime_strategy_job(
                        job, symbol_of, path, cls, prepared, frames, live,
                        api, account, fetch, cycle,
                        {**dict(payload or {}), 'page': tab_id})
                    self._drain_strategy_results()
                    return
                self._heavy_jobs = int(getattr(self, '_heavy_jobs', 0)) + 1
                with self._strat_lock:
                    self._strat_jobs[int(job)] = {
                        'started': time.monotonic(),
                        'symbol': str(symbol_of or ''),
                        'path': str(path or ''),
                        'cls': str(getattr(cls, '__name__', '') or ''),
                        'cycle': int(cycle or 60),
                    }
                self.push_log(
                    f'策略 {cls.__name__} 正在后台计算（界面不卡，算完自动上图）…',
                    'info')
                threading.Thread(
                    target=self._run_realtime_strategy_job,
                    args=(job, symbol_of, path, cls, prepared, frames, live,
                          api, account, fetch, cycle,
                          {**dict(payload or {}), 'page': tab_id}),
                    name=f'desk-strategy-{symbol_of}', daemon=True).start()
                return
        entries = _pi.scan('indicator')
        category = ''
        for entry in _pi.directories():
            if entry.get('kind') != 'indicator':
                continue
            base = os.path.abspath(entry.get('path') or '')
            if os.path.abspath(path).startswith(base):
                category = str(entry.get('category') or '')
                break
        if not category:
            result = _pi.add_directory(folder, kind='indicator')
            category = str(result.get('category') or _pi.category_name(folder))
            entries = _pi.scan('indicator')
        name = os.path.splitext(os.path.basename(path))[0]
        keys = [entry['key'] for entry in entries
                if str(entry.get('path')) and
                os.path.abspath(str(entry['path'])) == os.path.abspath(path)]
        if not keys:
            # ★ 文件里没定义指标，但导入了指标类（`btplot.py` 那种）→ 直接加 ✓
            imported = imported_indicator_entries(module)
            loaded2 = []
            for entry in imported:
                if self._on_add_indicator({'key': entry['key'], 'params': {},
                                           'symbol': symbol_of,
                                           'cell': target_cell,
                                           'page': tab_id}):
                    loaded2.append(entry['name'])
            if loaded2:
                self.push_log('已按文件里的导入加到图表：'
                              + '、'.join(loaded2), 'success')
                self.push(_protocol.patch_toast(
                    f'已加指标：{"、".join(loaded2)}', 'success'))
                return
            message = (f'{name} 里没有可用的指标（函数或 BtIndicator 类）'
                       ' —— 检查是否有语法错误（编辑器「语法检查」）；'
                       '若指标是在 `__main__` 里现算的，请改用 '
                       '`btplot(gui="desk")`，或直接在「指标」面板里选')
            self.push_log(message, 'error')
            self.push(_protocol.patch_toast(message, 'warning'))
            return
        symbol = symbol_of
        loaded, failed = [], []
        for key in keys:
            ok = self._on_add_indicator({'key': key, 'params': {},
                                         'symbol': symbol,
                                         'cell': target_cell,
                                         'page': tab_id})
            (loaded if ok else failed).append(key.split('/')[-1])
        # ★ 同上：只有真的加上才报成功 ✓
        if loaded:
            added = ', '.join(loaded)
            self.push_log(f'已加到图表：{added}（分类 {category}）', 'success')
            self.push(_protocol.patch_toast(f'已加指标：{added}', 'success'))
        elif failed:
            self.push_log(
                f'{"、".join(failed)} 都没能加到图表（原因见上面的报错）',
                'error')

    def _preflight(self, symbol: str, wait: float = None) -> str:
        """开图 / 换合约前的**快速体检**：返回错误文案（空串 = 没问题 ✓）

        用户 2026-11-04：天勤服务器维护时点「实时图表」，`open_chart` 卡了
        **188 秒**、界面直接冻住。这里先花 **1 秒**确认行情到底能不能用：

        1. 行情源在不在（`available()`）；
        2. 驱动一拍 `pump()`（不阻塞），看这个合约有没有**拿到任何数据**
           （报价缓存 / 本地合约字典 / K 线表）；
        3. 拿不到就返回一句人话，调用方**不打开图表**（而不是卡死 ✗）。

        代价：正常情况下一拍就过（报价早就在缓存里了），几乎无感 ✓
        """
        feed = pick_feed(self.feeds, symbol)
        if feed is None:
            return ''
        if not getattr(feed, 'available', lambda: True)():
            return '行情源未连接（先登录期货 / 连接股票）'
        # ★ 股票：走 Short timeout probe，FutuOpenD 没开 / 断线不允许切换 ✓
        if str(getattr(feed, 'kind', '')) == 'stocks':
            probe = getattr(feed, 'probe', None)
            if callable(probe):
                try:
                    ok = bool(probe(symbol))
                except Exception:                                # noqa: BLE001
                    ok = False
                if not ok:
                    why = str(getattr(feed, 'last_slow_reason', '') or '')
                    if why == 'timeout':
                        why = 'FutuOpenD 无响应'
                    elif why:
                        why = f'FutuOpenD 错误：{why}'
                    else:
                        why = 'FutuOpenD 未连接 / 未登录'
                    return (f'{symbol} 无法获取股票行情（{why}）'
                            '，未切换；请先启动并登录 FutuOpenD')
            return ''
        # ★ 只对**天勤**做体检（有 `wait_update` 才是 tqsdk）：
        #   离线演示 / 测试桩没有这个函数 → 直接放行 ✓
        if not hasattr(getattr(feed, 'api', None), 'wait_update'):
            return ''
        span = self.PREFLIGHT_WAIT if wait is None else max(0.0, float(wait))
        deadline = time.monotonic() + span
        while True:
            try:
                self.pump(0.05)
            except Exception:                                    # noqa: BLE001
                ...
            if self._has_data(feed, symbol):
                return ''
            if time.monotonic() >= deadline:
                return (f'{symbol} 行情无响应（服务器维护 / 断线？）'
                        '——稍后重试，先不打开图表')
            time.sleep(0.05)

    def _preflight_personal_key(self, key: str,
                                kind: str = 'indicator') -> dict:
        """A5：加个人指标 / 策略前预检对应文件（按 路径 + mtime 缓存）✓"""
        text = str(key or '')
        if not text.startswith('pi:'):
            return {'ok': True}
        try:
            from . import personal as _pi
            from . import indicator_preflight as _pf
            # ★ 先按单个 key 直接定位目标脚本（只 import 那一个文件）：
            #   启动恢复本地图表个人指标时，全局 `scan()` 会把教程目录上百个
            #   脚本同步 import 一遍（数秒，还会触发脚本顶层副作用）→ 主线程
            #   被占住、K 线加载被判超时 ✗
            finder = getattr(_pi, 'entry_for_key', None)
            entry = finder(text, kind=kind) if callable(finder) else None
            if entry is None:
                entries = _pi.scan(kind)
                entry = next((item for item in entries
                              if str(item.get('key') or '') == text), None)
                if entry is None:
                    resolved = _pi.resolve_key(text, entries=entries)
                    entry = next((item for item in entries
                                  if str(item.get('key') or '') == resolved),
                                 None)
            path = str((entry or {}).get('path') or '')
            if not path:
                return {'ok': True}
            return _pf.preflight_file(path, kind=kind, smoke=True,
                                      require_entry=True)
        except Exception as error:                               # noqa: BLE001
            return {'ok': True, 'warning': f'预检跳过：{error!r}'}

    def _attach_editor_draft(self, result: dict[str, Any]) -> None:
        """编辑器打开文件时附带未保存草稿（D4 崩溃恢复 ✓）"""
        try:
            from . import developer as _developer
            path = str((result or {}).get('path') or '')
            if not path or (result or {}).get('kind') == 'image':
                return
            draft = _developer.get_draft(path)
            if not draft:
                return
            text = str(draft.get('text') or '')
            if text == str((result or {}).get('text') or ''):
                return
            result['draft'] = {
                'text': text,
                'updated': float(draft.get('updated') or 0),
                'base_mtime': float(draft.get('base_mtime') or 0),
                'id': str(draft.get('id') or ''),
            }
        except Exception:                                        # noqa: BLE001
            ...

    def choose_directory(self, title: str = '选择文件夹',
                         start: str = '') -> str:
        """**统一的系统文件夹选择框**（所有「选择目录」都走这里 ✓）

        ① Qt 桌面壳：`pick_directory` 由 `DeskWindow` 注入（原生框）；
        ② 浏览器壳 / VS Code 扩展：`tkinter` 弹本机原生框（不用手输路径 ✓）；
        ③ 都不行（无 GUI / 无 tkinter）：返回空串 → 前端只提示，不再要路径 ✓
        """
        picker = getattr(self, 'pick_directory', None)
        if callable(picker):
            # ★ 有系统框就用它；**用户取消 → 直接返回**（别再弹第二个框 ✗）
            try:
                return str(picker(title) or '')
            except Exception as error:                           # noqa: BLE001
                self.push_log(f'选择目录失败：{error!r}', 'warning')
                return ''
        from .app import _tk_choose_directory
        return _tk_choose_directory(title, start)

    def choose_file(self, title: str = '选择文件',
                    start: str = '') -> str:
        """**统一的系统文件选择框**（导入单个会话 / 导入配置都走这里 ✓）

        ① Qt 桌面壳：`pick_file` 由 `DeskWindow` 注入（原生框）；
        ② 浏览器壳 / VS Code 扩展：`tkinter` 弹本机原生框；
        ③ 都不行：返回空串（前端提示，不再要用户手输路径 ✓）
        """
        picker = getattr(self, 'pick_file', None)
        if callable(picker):
            try:
                return str(picker(title) or '')
            except Exception as error:                           # noqa: BLE001
                self.push_log(f'选择文件失败：{error!r}', 'warning')
                return ''
        from .app_helpers import _tk_choose_file_impl
        return _tk_choose_file_impl(title, start)

    def choose_save_file(self, title: str = '保存文件',
                         default_name: str = '',
                         start: str = '') -> str:
        """**统一的系统「另存为」框**（导出单个会话 → 单文件 ✓）"""
        picker = getattr(self, 'pick_save_file', None)
        if callable(picker):
            try:
                return str(picker(title, default_name) or '')
            except Exception as error:                           # noqa: BLE001
                self.push_log(f'保存文件失败：{error!r}', 'warning')
                return ''
        from .app_helpers import _tk_save_file_impl
        return _tk_save_file_impl(title, default_name, start)

    def _apply_editor_minibt_path(self) -> None:
        """改完设置立刻生效（LSP 的 sys.path 重建 + 回推状态 ✓）"""
        path = self._editor_minibt_path()
        if self._lsp is None:
            return
        info = self._lsp.set_minibt_path(path)
        self.push(info)
        if path:
            resolved = str(info.get('minibt_path') or '')
            self.push_log(
                f'编辑器 minibt 路径 → {resolved or path}'
                + ('（已生效 ✓）' if resolved else '（没找到 minibt/__init__.py，检查路径）'),
                'info' if resolved else 'warning')
        else:
            self.push_log('编辑器 minibt 路径：已关闭（自动识别）', 'info')

