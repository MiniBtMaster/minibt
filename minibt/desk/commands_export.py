# -*- coding: utf-8 -*-
"""导出历史 / 打开目录命令（P2-2 从 app.py 拆出的域 mixin）。"""
from __future__ import annotations

import os
from typing import Any

from . import protocol as _protocol
from .app_helpers import _open_path

__all__ = ['ExportCommands']


class ExportCommands:
    COMMANDS = {
        'export_csv': '_on_export_csv',
        'open_export': '_on_open_export',
        'exports': '_on_exports',
        'export_remove': '_on_export_remove',
        'exports_clear': '_on_exports_clear',
    }

    def _on_open_export(self, payload) -> None:
        """打开导出的文件 / 所在文件夹 / 复制路径（支持只传文件名）✓"""
        payload = payload or {}
        path = str(payload.get('path') or '')
        folder = bool(payload.get('folder'))
        copy = bool(payload.get('copy'))
        if path and not os.path.exists(path):
            name = os.path.basename(path)
            for item in self._export_items():
                candidate = str(item.get('path') or '')
                if candidate and (os.path.basename(candidate) == name
                                  or str(item.get('name') or '') == name):
                    path = candidate
                    break
        if not path:
            items = self._export_items()
            if not items:
                self.push(_protocol.patch_toast('还没有导出过文件', 'warning'))
                return
            path = items[0]['path']          # 没给 → 打开最近那个 ✓
        if copy:
            setter = getattr(self, '_on_clipboard_set', None)
            if callable(setter):
                setter({'text': path})
            return
        target = os.path.dirname(path) if folder else path
        if not os.path.exists(target):
            self.push(_protocol.patch_toast(f'文件不存在：{target}', 'warning'))
            return
        error = _open_path(target)
        if error:
            self.push(_protocol.patch_toast(f'打开失败：{error}', 'warning'))
        else:
            self.push_log(f'已打开：{target}', 'success')


    def _exports_payload(self) -> dict:
        """exports 补丁：items（含 exists/size）+ 失效文件计数 stale ✓"""
        items = self._export_items()
        stale = sum(1 for row in items if not row.get('exists'))
        return {'type': 'exports', 'items': items, 'stale': stale}


    def _on_exports(self, payload=None) -> None:
        """导出历史（最近 20 条 ✓）"""
        self.push(self._exports_payload())


    def _on_export_remove(self, payload=None) -> None:
        """删掉一条导出**记录**（文件保留 ✓）；missing_only 清理失效记录"""
        payload = payload or {}
        from . import user_prefs as _prefs
        if payload.get('missing_only'):
            removed = 0
            for item in list(_prefs.exports()):
                path = str(item.get('path') or '')
                if path and not os.path.exists(path):
                    _prefs.remove_export(path)
                    removed += 1
            self.push(self._exports_payload())
            self.push(_protocol.patch_toast(
                f'已清理 {removed} 条失效导出记录', 'info'))
            return
        path = str(payload.get('path') or '')
        if path and not os.path.exists(path):
            name = os.path.basename(path)
            for item in self._export_items():
                candidate = str(item.get('path') or '')
                if candidate and (os.path.basename(candidate) == name
                                  or str(item.get('name') or '') == name):
                    path = candidate
                    break
        _prefs.remove_export(path)
        self.push(self._exports_payload())
        self.push(_protocol.patch_toast(
            f'已删除记录：{os.path.basename(path) or path}', 'info'))


    def _on_exports_clear(self, payload=None) -> None:
        """清空导出历史（**文件保留** ✓）"""
        from . import user_prefs as _prefs
        _prefs.clear_exports()
        self.push(self._exports_payload())
        self.push(_protocol.patch_toast('已清空导出历史（文件还在）', 'info'))

    def _on_export_csv(self, payload=None) -> None:
        """前端导出的数据 → 落盘到 ``~/.minibt/exports/`` 并回报**绝对路径** ✓

        Qt（QWebEngine）里 ``<a download>`` 会落到一个看不见的默认下载目录
        （用户反馈“导出点了没反应”✗），所以**统一走后端落盘**：
        路径在 toast / 运行日志里都会显示，直接双击就能打开 ✓

        A9 起支持 CSV / JSON / Parquet：CSV/JSON 由前端组好文本，Parquet
        由后端用 pandas + pyarrow 写入（缺失 pyarrow 时给明确提示）✓
        """
        from .app import (_safe_filename, _write_export,
                          _write_export_binary)
        payload = payload or {}
        if bool(payload.get('retry')) and isinstance(
                getattr(self, '_last_export_payload', None), dict):
            payload = dict(self._last_export_payload)
        else:
            try:
                self._last_export_payload = dict(payload)
            except Exception:                                # noqa: BLE001
                ...
        fmt = str(payload.get('format') or '').strip().lower()
        name = str(payload.get('name') or '')
        if not fmt:
            suffix = os.path.splitext(name.lower())[1]
            fmt = ('json' if suffix == '.json'
                   else ('parquet' if suffix == '.parquet' else 'csv'))
        if fmt not in ('csv', 'json', 'parquet'):
            fmt = 'csv'
        raw_count = payload.get('rowsCount')
        if raw_count is None and isinstance(
                payload.get('rows'), (int, float, str)):
            raw_count = payload.get('rows')
        try:
            rows_count = max(0, int(raw_count or 0))
        except (TypeError, ValueError):
            rows_count = 0
        if fmt == 'parquet':
            columns = [str(col) for col in (payload.get('columns') or [])]
            values = payload.get('rows')
            if (not columns and isinstance(values, list) and values
                    and isinstance(values[0], dict)):
                columns = [str(key) for key in values[0].keys()]
                values = [[row.get(key) for key in columns] for row in values]
            if not columns or not isinstance(values, list) or not values:
                self.push(_protocol.patch_toast('导出失败：内容为空', 'warning'))
                return
            matrix = []
            for row in values:
                if isinstance(row, dict):
                    matrix.append([row.get(col) for col in columns])
                elif isinstance(row, (list, tuple)):
                    matrix.append(list(row))
                else:
                    matrix.append([row])
            try:
                import importlib.util
                if importlib.util.find_spec('pyarrow') is None:
                    self.push(_protocol.patch_toast(
                        '导出失败：Parquet 需要安装 pyarrow', 'warning'))
                    return
                import io
                import pandas as pd
                frame = pd.DataFrame({
                    column: [row[index] if index < len(row) else None
                             for row in matrix]
                    for index, column in enumerate(columns)
                })
                buffer = io.BytesIO()
                frame.to_parquet(buffer, index=False)
                raw = buffer.getvalue()
            except Exception as error:                           # noqa: BLE001
                self.push_log(f'导出 Parquet 失败：{error!r}', 'warning')
                self.push(_protocol.patch_toast(
                    f'导出失败：{type(error).__name__}: {error}',
                    'warning'))
                return
            file_name = _safe_filename(name or f'export.{fmt}',
                                       f'export.{fmt}')
            if not file_name.lower().endswith(f'.{fmt}'):
                file_name = (os.path.splitext(file_name)[0] or 'export')
                file_name += f'.{fmt}'
            path = _write_export_binary(file_name, raw)
            rows_count = rows_count or len(matrix)
            if path is None:
                self.push(_protocol.patch_toast(
                    '导出失败：写文件出错', 'warning',
                    actions=[{'label': '重试', 'cmd': 'export_csv',
                              'payload': {'retry': True}}]))
                return
        else:
            text = str(payload.get('text') or '')
            if not text:
                self.push(_protocol.patch_toast('导出失败：内容为空', 'warning'))
                return
            file_name = _safe_filename(name or f'export.{fmt}',
                                       f'export.{fmt}')
            if not file_name.lower().endswith(f'.{fmt}'):
                file_name = (os.path.splitext(file_name)[0] or 'export')
                file_name += f'.{fmt}'
            encoding = 'utf-8' if fmt == 'json' else 'utf-8-sig'
            path = _write_export(file_name, text, encoding=encoding)
            if path is None:
                self.push(_protocol.patch_toast(
                    '导出失败：写文件出错', 'warning',
                    actions=[{'label': '重试', 'cmd': 'export_csv',
                              'payload': {'retry': True}}]))
                return
            if not rows_count:
                rows_count = (max(0, len(text.splitlines()) - 1)
                              if fmt == 'csv' else 0)
        actual = os.path.basename(path)
        from . import user_prefs as _prefs
        items = _prefs.record_export(path, actual, rows_count, format=fmt)
        self.push_log(f'已导出 {rows_count} 行（{fmt.upper()}）：{path}',
                      'success')
        self.push(_protocol.patch_toast(
            f'已导出 {rows_count} 行：{actual}', 'success',
            actions=[{'label': '打开文件', 'cmd': 'open_export',
                      'payload': {'path': path}},
                     {'label': '打开文件夹', 'cmd': 'open_export',
                      'payload': {'path': path, 'folder': True}},
                     {'label': '复制路径', 'cmd': 'clipboard_set',
                      'payload': {'text': path}}],
            detail=path))
        self.push({'type': 'exports', 'items': items})
        if bool(payload.get('open_folder')):
            folder = os.path.dirname(path)
            if folder:
                try:
                    from .app_helpers import _open_path
                    error = _open_path(folder)
                    if error:
                        self.push(_protocol.patch_toast(
                            f'打开导出目录失败：{error}', 'warning'))
                    else:
                        self.push_log(f'已打开导出目录：{folder}',
                                      'info')
                except Exception:                            # noqa: BLE001
                    ...

    def export_static(self, target: str, *, config: bool = True) -> str:
        """把 desk 前端**导出成静态目录**（供 minibt-charts / 自己的后端嵌入 ✓）

        产物::

            <target>/desk.html     宿主页（transport 由调用方注入）
            <target>/desk.js       TS 应用（IIFE，全局 ``Desk``）
            <target>/desk.css      首屏/通用样式
            <target>/desk-pages.css 懒加载页面样式（按需）
            <target>/styles.css    pylightcharts 图表样式
            <target>/lightweight-charts.js
            <target>/config.json   {transport, theme, title}（可选）

        嵌入方式（minibt-charts）：页面里加载 ``desk.js``，然后
        ``window.__deskConfig = {transport: 'rest', endpoint: '/api/desk'}``，
        再实现 ``DeskTransport`` 的后端即可（详见文档 13.1 第 7 节）。
        """
        import json as _json
        import shutil

        from .app import DESK_HTML

        source = os.path.dirname(DESK_HTML)
        os.makedirs(target, exist_ok=True)
        copied = []
        for name in ('desk.html', 'desk.js', 'desk.css', 'desk-pages.css',
                     'styles.css',
                     'lightweight-charts.js', 'desk-lab.js',
                     'desk-strategy.js', 'desk-suite.js', 'desk-info.js',
                     'desk-screener.js',
                     'desk-settings.js', 'desk-tv.js', 'desk-pi.js',
                     'desk-aux.js', 'desk-overlays.js',
                     'desk-editor-panel.js', 'desk-chart-core.js',
                     'desk-chart-dialogs.js',
                     'desk-chart-toolbox.js',
                     'desk-chart-dock.js', 'desk-chart-book.js',
                     'desk-chart-compare.js', 'desk-chart-vp.js',
                     'desk-chart-settings.js', 'desk-chart-layout.js',
                     'desk-chart-extras.js',
                     'desk-local-chart.js', 'desk-chart.js',
                     'desk-editor.js', 'desk-editor-langs.js',
                     'desk-editor-lsp.js', 'desk-editor-merge.js',
                     'desk-xterm.js', 'desk-xterm.css'):
            origin = os.path.join(source, name)
            if not os.path.isfile(origin):
                continue
            shutil.copyfile(origin, os.path.join(target, name))
            copied.append(name)
        if not os.path.isfile(os.path.join(target, 'desk.html')):
            raise FileNotFoundError(
                f'没找到 desk 前端产物（{DESK_HTML}）；先在 jslib 执行 '
                '`npm run build`')
        if config:
            with open(os.path.join(target, 'config.json'), 'w',
                      encoding='utf-8') as handle:
                _json.dump({'transport': 'rest', 'theme': self.theme,
                            'title': self.title}, handle, ensure_ascii=False,
                           indent=2)
            copied.append('config.json')
        return target

    @staticmethod
    def _export_items() -> list:
        from . import user_prefs as _prefs
        out = []
        for item in list(_prefs.exports()):
            row = dict(item)
            path = str(row.get('path') or '')
            exists = False
            size = 0
            try:
                if path and os.path.exists(path):
                    exists = True
                    size = int(os.path.getsize(path))
            except OSError:
                exists = False
            row['exists'] = exists
            row['size'] = size
            out.append(row)
        return out

