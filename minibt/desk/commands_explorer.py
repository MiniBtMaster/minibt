# -*- coding: utf-8 -*-
"""资源管理器 / 个人目录 / REPL / 网页命令（P2-2 从 app.py 拆出的域 mixin）。"""
from __future__ import annotations

import json
import os
import threading
import time
from typing import Any

from . import protocol as _protocol
from .app_helpers import _open_path

__all__ = ['ExplorerCommands']


class ExplorerCommands:
    COMMANDS = {
        'open_url': '_on_open_url',
        'open_data_dir': '_on_open_data_dir',
        'clipboard_set': '_on_clipboard_set',
        'clipboard_read': '_on_clipboard_read',
        'web_page': '_on_web_page',
        'fs_list': '_on_fs_list',
        'explorer_list': '_on_explorer_list',
        'explorer_pick': '_on_explorer_pick',
        'explorer_system_dir': '_on_explorer_system_dir',
        'explorer_set_root': '_on_explorer_set_root',
        'explorer_op': '_on_explorer_op',
        'explorer_check_personal': '_on_explorer_check_personal',
        'repl_eval': '_on_repl_eval',
        'repl_restart': '_on_repl_restart',
        'personal_menu': '_on_personal_menu',
        'pick_personal': '_on_pick_personal',
        'personal_package': '_on_personal_package',
        'personal_add_dir': '_on_personal_add_dir',
        'drop_personal': '_on_drop_personal',
    }

    def _on_open_url(self, payload) -> None:
        """用系统浏览器打开一个网址（Qt / 浏览器壳都走 `_open_path` ✓）"""
        url = str(payload.get('url') or '').strip() or self.HOME_URL
        if not url.startswith(('http://', 'https://')):
            url = 'https://' + url
        error = _open_path(url)
        if error:
            self.push_log(f'打开网页失败：{url}', 'warning')
            self.push(_protocol.patch_toast(f'打开网页失败：{url}', 'warning'))


    def _on_open_data_dir(self, payload) -> None:
        """打开 minibt 的本地数据目录（`~/.minibt`，没有就建 ✓）"""
        folder = str(payload.get('path') or '').strip()
        if not folder:
            folder = os.path.join(os.path.expanduser('~'), '.minibt')
        try:
            os.makedirs(folder, exist_ok=True)
        except Exception as error:                               # noqa: BLE001
            self.push_log(f'创建数据目录失败：{error!r}', 'warning')
        error = _open_path(folder)
        if error:
            self.push(_protocol.patch_toast(f'数据目录：{folder}（{error}）', 'info'))
        else:
            self.push(_protocol.patch_toast(f'已打开数据目录：{folder}', 'success'))
        self.push_log(f'数据目录：{folder}', 'info')


    def _on_clipboard_set(self, payload=None) -> None:
        """把文本写进系统剪贴板（编辑器「复制地址」/ PI 回答「复制」等 ✓）

        Qt 壳是 `file://`，浏览器里 `navigator.clipboard` 需要安全上下文 →
        经常直接 reject（用户实测「复制地址不可用」✗），所以走后端剪贴板 ✓

        ★ 用户 2026-12-25：这一步在 **JS 回调栈里**（QWebChannel 同步调过来）——
        直接 `QApplication.clipboard().setText()` 会在 WebEngine 还在 JS 里时跑
        嵌套消息循环 → 闪退 ✗ → 交给 `qt_clipboard.write_text()`（`QTimer` 丢回
        事件循环再写）✓
        """
        from . import qt_clipboard as _clip
        text = str((payload or {}).get('text') or '')
        if not text:
            return

        def done(ok: bool) -> None:
            self.push({'type': 'clipboard', 'ok': bool(ok), 'text': text})
            if not ok:
                self.push_log('复制失败：系统剪贴板不可用', 'warning')

        _clip.write_text(text, done)


    def _on_clipboard_read(self, payload=None) -> None:
        """系统剪贴板**有没有文字**（PI 右键菜单的「粘贴」能不能点 ✓）

        用户 2026-12-26：右键菜单要「剪贴板里有内容，粘贴才可用」——
        QtWebEngine 是 ``file://``，`navigator.clipboard.readText()` 读不到 →
        由后端读；这里**只回 has_text / length**（不回内容，别把剪贴板文本
        回灌进界面 ✓）。同样走 `qt_clipboard.read_text`（脱离 JS 回调栈，
        避免嵌套消息循环闪退 ✓）。
        """
        from . import qt_clipboard as _clip
        payload = payload or {}
        token = str(payload.get('token') or '')

        def done(text: str, ok: bool) -> None:
            body = str(text or '')
            self.push({'type': 'clipboard_state', 'token': token,
                       'ok': bool(ok), 'has_text': bool(body.strip()),
                       'length': len(body)})

        _clip.read_text(done)

    def _on_web_page(self, payload=None) -> None:
        """「网页 tab」：后端抓 HTML 再塞给 iframe（**绕开 X-Frame-Options** ✓）

        * 官网 / 文档站点常带 `X-Frame-Options: SAMEORIGIN` 或 CDN 的
          「禁止嵌入」策略 → 直接 `<iframe src>` 会被拦（用户实测：首页能开、
          点进文档页就被拦 ✗）；
        * 后端 `urllib` 抓成 HTML（带浏览器 UA），补 `<base>` + 站内链接钩子，
          前端用 `srcdoc` 显示 —— 静态文档站完全够用 ✓
        * 抓取放在**后台线程**做（最长 12 秒），不阻塞节拍 ✓
        """
        import threading as _threading

        from . import web as _web
        payload = payload or {}
        url = str(payload.get('url') or '')
        tab_id = str(payload.get('id') or '')

        def run() -> None:
            # `page_html` 自带缓存（同一 URL 10 分钟内**秒开** ✓）
            result = _web.page_html(url)
            patch = {'type': 'web_page', 'id': tab_id, 'url': url}
            if result.get('ok'):
                patch.update({
                    'ok': True,
                    'final': str(result.get('url') or url),
                    'cached': bool(result.get('cached')),
                    'html': str(result.get('html') or ''),
                })
            else:
                patch.update({'ok': False,
                              'error': str(result.get('error') or '抓取失败')})
            self.push(patch)

        _threading.Thread(target=run, name='desk-web-page',
                          daemon=True).start()


    def _on_personal_scanned(self, items=None) -> None:
        """个人脚本**后台**扫描完成 → 补推一次收藏 / 指标菜单 ✓

        启动时 `scan_async()` 先给缓存（首帧就返回，界面不卡 ✓），这几秒里
        用户可以正常操作；扫完这里再推一次，个人指标 / 策略才出现在列表里。
        以前是**同步**扫（实测 4.6s）→ Qt 主线程被占满 → 启动动画停住、
        鼠标一直转圈（用户 2026-12-09 ✗）
        """
        for handler, payload in ((self._on_favorites, {}),
                                 (self._on_indicator_menu, {'open': False})):
            try:
                handler(payload)
            except Exception:                                    # noqa: BLE001
                ...


    def _on_fs_list(self, payload=None) -> None:
        """「另存为」对话框：列任意目录（可进文件夹 / 改文件名 ✓）"""
        from . import explorer as _fs
        path = str((payload or {}).get('path') or '')
        self.push({'type': 'fs_list', **_fs.browse(path)})


    def _on_explorer_list(self, payload=None) -> None:
        payload = payload or {}
        # ★ 后台线程 + 2s 缓存（见 `_push_explorer`）；`refresh` 强制重建 ✓
        self._push_explorer(str(payload.get('path') or ''),
                            fresh=bool(payload.get('refresh')))


    def _on_explorer_pick(self, payload=None) -> None:
        """选文件夹作为新的根目录（Qt 弹原生对话框；浏览器壳 → 提示 ✓）

        `pi=true` → 只改 **PI 独立界面**的目录（`pi_root`），不动全局 ✓
        """
        path = self.choose_directory('选择要打开的文件夹')
        if not path:
            self.push_log('已取消选择目录', 'info')
            return
        self.push(_protocol.patch_toast(f'已切换到：{path}', 'success'))
        self._apply_explorer_root(path, pi_only=bool(
            (payload or {}).get('pi')))


    def _on_explorer_system_dir(self, payload=None) -> None:
        """「系统目录 ▾」→ 个人指标 / 策略目录，或它们的**根目录** ✓

        ``kind``：``indicator``（默认）/ ``strategy`` / ``all``
        —— ``all`` 打开 ``~/.minibt/personal``，指标和策略两个子目录一起看 ✓
        """
        from . import personal as _pi
        raw = str((payload or {}).get('kind') or '').strip().lower()
        kind = raw if raw in ('indicator', 'strategy', 'all') else 'indicator'
        dirs = _pi.ensure_directories()          # 两个子目录都建好（幂等 ✓）
        if kind == 'all':
            path = _pi.PERSONAL_ROOT
            try:
                os.makedirs(path, exist_ok=True)
            except OSError:
                path = ''
        else:
            path = dirs.get(kind) or ''
        if not path:
            self.push(_protocol.patch_toast('系统目录创建失败', 'error'))
            return
        self._apply_explorer_root(path,
                                  pi_only=bool((payload or {}).get('pi')))


    def _on_explorer_set_root(self, payload=None) -> None:
        """按路径指定根目录（**命令行 / 脚本调用**用；界面一律系统对话框 ✓）"""
        path = str((payload or {}).get('path') or '').strip()
        if not path:
            return
        self._apply_explorer_root(
            path, pi_only=bool((payload or {}).get('pi')))


    def _on_explorer_op(self, payload=None) -> None:
        """右键操作：new_file / new_folder / rename / delete / copy / cut / paste"""
        from . import explorer as _fs
        payload = payload or {}
        root = self.explorer_root()
        result = _fs.operate(str(payload.get('action') or ''),
                             payload, root)
        if not result.get('ok'):
            self.push(_protocol.patch_toast(
                str(result.get('error') or '操作失败'), 'warning'))
        else:
            self.push_log(f'[资源管理器] {payload.get("action")} → '
                          f'{result.get("path") or ""}', 'info')
            if payload.get('action') in ('delete', 'rename', 'paste'):
                self._on_editor_list({})
                self._refresh_personal()
        self.push({'type': 'explorer_op', 'action': str(payload.get('action')),
                   'result': result})
        self._push_explorer(str(payload.get('refresh')
                                or os.path.dirname(
                                    str(result.get('path')
                                        or payload.get('path') or ''))
                                or root), fresh=True)


    def _on_explorer_check_personal(self, payload=None) -> None:
        """当前目录是不是「我的脚本 / 我的策略」→ 告诉前端按钮是否可用 ✓"""
        from . import explorer as _fs
        path = str((payload or {}).get('path') or '') or self.explorer_root()
        kind = _fs.is_personal(path) or ''
        self.push({'type': 'explorer_personal', 'path': path, 'kind': kind})
        if kind:
            self.push_log(f'当前目录是「{"我的脚本" if kind == "indicator" else "我的策略"}」'
                          '（可点「刷新指标策略」）', 'info')


    def _on_repl_eval(self, payload=None) -> None:
        """REPL 执行（**后台线程**，首次启动会先回一句「正在启动」✓）"""
        from .repl import ReplSession
        payload = payload or {}
        code = str(payload.get('code') or '')
        session = getattr(self, '_repl_session', None)
        if session is None:
            session = self._repl_session = ReplSession(self.explorer_root())
        if not session.alive():
            # 冷启动 `import minibt` 要 1~3 秒 → 先给用户一句反馈 ✓
            self.push({'type': 'repl_result', 'ok': True,
                       'output': '（正在启动解释器，首次约 1~3 秒…）'})
        lock = getattr(self, '_repl_lock', None)
        if lock is None:
            lock = self._repl_lock = threading.Lock()

        def worker() -> None:
            with lock:
                result = session.run(code)
            self.push({'type': 'repl_result',
                       'output': result.get('output') or '',
                       'ok': bool(result.get('ok'))})

        threading.Thread(target=worker, daemon=True).start()


    def _on_repl_restart(self, payload=None) -> None:
        session = getattr(self, '_repl_session', None)
        if session is not None:
            try:
                session.restart()
            except Exception:                                    # noqa: BLE001
                ...
        self.push({'type': 'repl_result', 'output': '（REPL 已重启）',
                   'ok': True})


    def _on_personal_menu(self, payload) -> None:
        """个人指标/策略的目录列表（前端「管理」用 ✓）"""
        from . import personal as _pi           # noqa: I001
        from . import explorer as _fs
        roots = {_fs._norm(item) for item in
                 (_pi.ensure_directories() or {}).values() if item}
        self.push({'type': 'personal_menu', 'items': [
            {'category': entry['category'], 'path': entry['path'],
             'kind': entry['kind'],
             'default': _fs._norm(entry['path']) in roots}
            for entry in _pi.directories()]})
        self._push_module_sdk()


    def _on_pick_personal(self, payload) -> None:
        """选目录（Qt 弹系统对话框；浏览器壳 → 提示用 CLI ✓）"""
        from . import personal as _pi
        kind = 'strategy' if str(payload.get('kind')) == 'strategy' \
            else 'indicator'
        path = self.choose_directory(
            f'选择{"策略" if kind == "strategy" else "指标"}目录')
        if not path:
            self.push_log('已取消选择目录', 'info')
            return
        result = _pi.add_directory(path, kind)
        if not result.get('ok'):
            self.push_log(f'导入目录失败：{result.get("error")}', 'error')
            self.push(_protocol.patch_toast(
                str(result.get('error') or '导入失败'), 'warning'))
            return
        self.push_log(f'已导入{("策略" if kind == "strategy" else "指标")}目录：'
                      f'{result["category"]} ({result["path"]})', 'success')
        self.push(_protocol.patch_toast(
            f'已导入 {result["category"]}（下次启动自动加载 ✓）', 'success'))
        self._on_personal_menu({})
        self._on_indicator_menu({'symbol': next(iter(self.tabs), '')})


    def _on_personal_package(self, payload=None) -> None:
        """个人指标/策略包：list / install / enable / disable /
        uninstall / export ✓"""
        from . import packages as _pkg
        data = payload or {}
        action = str(data.get('action') or 'list').lower()
        root = str(data.get('root') or '')

        def _push_list() -> None:
            try:
                self.push({'type': 'personal_package',
                           **_pkg.list_packages(root=root)})
            except Exception:                                    # noqa: BLE001
                ...
            self._push_module_sdk(root=root)

        def _refresh() -> None:
            try:
                self._on_personal_menu({})
                self._on_indicator_menu(
                    {'symbol': next(iter(self.tabs or {}), '')})
            except Exception:                                    # noqa: BLE001
                ...

        if action in ('list', 'status'):
            _push_list()
            return
        if action == 'install':
            result = _pkg.install_package(
                str(data.get('path') or ''),
                overwrite=bool(data.get('overwrite')),
                dry_run=bool(data.get('dry_run')), root=root)
            if not result.get('ok'):
                message = str(result.get('error') or '安装失败')
                self.push_log(f'安装个人包失败：{message}', 'warning')
                self.push(_protocol.patch_toast(message, 'warning'))
                return
            package = result.get('package') or {}
            name = str(package.get('name') or '')
            if result.get('dry_run'):
                self.push({'type': 'personal_package_inspect',
                           'ok': True, 'package': package,
                           'files': result.get('files') or []})
                self.push(_protocol.patch_toast(
                    f'安装包校验通过：{name}', 'success'))
                return
            _push_list()
            self.push_log(f'已安装个人包：{name}（{package.get("version")}）',
                          'success')
            self.push(_protocol.patch_toast(f'已安装个人包：{name}',
                                            'success'))
            _refresh()
            return
        name = str(data.get('name') or '')
        if action == 'reload':
            record = _pkg._package_record(name, root=root)
            if not record:
                message = f'包不存在：{name}'
                self.push_log(f'个人包 reload 失败：{message}', 'warning')
                self.push(_protocol.patch_toast(message, 'warning'))
                return
            try:
                from . import personal as _pi
                _pi.reload_path(str(record.get('path') or ''))
            except Exception:                                    # noqa: BLE001
                ...
            _push_list()
            self.push_log(f'已重新加载个人包 / 模块：{name}', 'info')
            self.push(_protocol.patch_toast(f'已重新加载：{name}', 'success'))
            _refresh()
            return
        if action == 'enable':
            result = _pkg.enable_package(name, root=root)
        elif action == 'disable':
            result = _pkg.disable_package(name, root=root)
        elif action == 'uninstall':
            result = _pkg.uninstall_package(name, root=root)
        elif action == 'export':
            result = _pkg.export_package(
                name, str(data.get('out') or data.get('path') or ''),
                root=root)
            if result.get('ok'):
                self.push({'type': 'personal_package_export',
                           'name': name, 'path': result.get('path')})
                self.push(_protocol.patch_toast(
                    f'已导出安装包：{result.get("path")}', 'success'))
                return
            self.push(_protocol.patch_toast(
                str(result.get('error') or '导出失败'), 'warning'))
            return
        else:
            _push_list()
            return
        if not result.get('ok'):
            message = str(result.get('error') or '操作失败')
            self.push_log(f'个人包操作失败：{message}', 'warning')
            self.push(_protocol.patch_toast(message, 'warning'))
            return
        _push_list()
        self.push_log(f'个人包 {action}：{name}', 'info')
        self.push(_protocol.patch_toast(f'个人包 {action}：{name}',
                                        'success'))
        _refresh()


    def _on_personal_add_dir(self, payload=None) -> None:
        """按**路径**导入个人指标 / 策略目录（浏览器壳兜底 ✓）"""
        from . import personal as _pi
        payload = payload or {}
        kind = 'strategy' if str(payload.get(
            'kind')) == 'strategy' else 'indicator'
        result = _pi.add_directory(str(payload.get('path') or ''), kind=kind)
        if not result.get('ok'):
            self.push_log(f'导入目录失败：{result.get("error")}', 'error')
            self.push(_protocol.patch_toast(
                str(result.get('error') or '导入失败'), 'warning'))
            return
        scanned = _pi.scan(kind)
        self.push_log(f'已收录目录 {result["category"]}：扫到 {len(scanned)} 个'
                      f'{"策略" if kind == "strategy" else "指标"}', 'info')
        self.push_log(f'已导入目录：{result["category"]} ({result["path"]})',
                      'success')
        self.push(_protocol.patch_toast(
            f'已导入 {result["category"]}（下次启动自动加载 ✓）', 'success'))
        self._on_personal_menu({})
        self._on_indicator_menu({'symbol': next(iter(self.tabs), '')})


    def _on_drop_personal(self, payload) -> None:
        """删除一个个人目录（按 category 或 path ✓）"""
        from . import personal as _pi
        key = str(payload.get('category') or payload.get('path') or '')
        if not key or not _pi.remove_directory(key):
            self.push(_protocol.patch_toast(f'没找到 {key}', 'warning'))
            return
        self.push_log(f'已移除个人脚本：{key}', 'warning')
        self.push(_protocol.patch_toast(f'已移除 {key}', 'success'))
        self._on_personal_menu({})

    def _apply_explorer_root(self, path: str, pi_only: bool = False) -> None:
        """资源管理器 + PI 会话**同时**切到 `path`（双向同步的核心 ✓）

        用户 2026-11-08：PI 里切目录 → 资源管理器跟着切；资源管理器切了 →
        PI 会话列表也切。两处都走这里，所以永远一致 ✓
        """
        from . import personal as _pi
        from . import user_prefs as _prefs
        target = os.path.abspath(os.path.expanduser(str(path or '')))
        if not target or not os.path.isdir(target):
            self.push(_protocol.patch_toast(f'目录不存在：{path}', 'warning'))
            return
        if pi_only:
            # ★ PI 独立界面：只记「它自己的目录」→ 不影响图表页的资源管理器 ✓
            _prefs.set_setting('pi_root', target)
            self.push_log(f'PI 目录 → {target}', 'info')
            self._push_explorer(target, fresh=True)
            self._push_pi_sessions(target)
            return
        _prefs.set_setting('explorer_root', target)
        rows = [item for item in self._recent_dirs()
                if os.path.normcase(item) != os.path.normcase(target)]
        rows.insert(0, target)
        _prefs.set_setting('explorer_recent', rows[:self.RECENT_DIRS_MAX])
        self.push_log(f'目录 → {target}', 'info')
        self._push_explorer(target, fresh=True)
        # ★ PI 会话列表跟着切（含 default / recent，前端画下拉菜单 ✓）
        #   但**没装 pi 时不同步**（用户 2026-11-08：同步切换可能会出问题 ✗）
        from . import pi as _pimod
        if _pimod.install_status().get('installed'):
            # ★ 必须带 target：以前 `_push_pi_sessions()` 走 `_pi_root()`，
            #   只要 PI 独立界面切过一次目录，`pi_root` 就一直是那个旧目录 →
            #   资源管理器这边的会话列表照旧目录过滤（用户 2026-12-25 ✗）
            self._push_pi_sessions(target)
        else:
            self.push_log('PI 未安装：目录不同步到 PI 会话', 'info')
        self.push({'type': 'explorer_root', 'path': target,
                   'default': _pi.PERSONAL_ROOT,
                   'recent': self._recent_dirs()})

