# -*- coding: utf-8 -*-
"""调试 / LSP / 日志 / 诊断 / 启动就绪命令（P2-2 从 app.py 拆出的域 mixin）。"""
from __future__ import annotations

import os
import time
from typing import Any

from . import protocol as _protocol

__all__ = ['DevCommands']


class DevCommands:
    COMMANDS = {
        'diagnostics_export': '_on_diagnostics_export',
        'ready': '_on_ready',
        'lsp_start': '_on_lsp_start',
        'lsp_stop': '_on_lsp_stop',
        'toast_local': '_on_toast_local',
        'set_adjust': '_on_set_adjust',
        'debug_breakpoints': '_on_debug_breakpoints',
        'debug_start': '_on_debug_start',
        'debug_cmd': '_on_debug_cmd',
        'debug_stop': '_on_debug_stop',
        'log_tail': '_on_log_tail',
        'reload_contracts': '_on_reload_contracts',
    }

    def _on_diagnostics_export(self, payload=None) -> None:
        """导出诊断包（版本 / 脱敏配置 / 数据源状态 / 最近日志 / 崩溃记录）✓"""
        from .diagnostics import export_bundle
        try:
            path = export_bundle(self, str((payload or {}).get('path') or ''))
        except Exception as error:                               # noqa: BLE001
            text = f'诊断包导出失败：{error!r}'
            self.push_log(text, 'error')
            self.push(_protocol.patch_toast(text, 'error'))
            return
        self.push_log(f'诊断包已导出：{path}', 'success')
        self.push(_protocol.patch_toast(
            '诊断包已导出', 'success',
            actions=[{'label': '打开文件', 'cmd': 'open_export',
                      'payload': {'path': path}},
                     {'label': '打开文件夹', 'cmd': 'open_export',
                      'payload': {'path': path, 'folder': True}}],
            detail=path))


    def _on_ready(self, _payload) -> None:
        self.flush()
        self._warm_web_cache()


    def _on_lsp_start(self, payload=None) -> None:
        """起一个**本地 jedi LSP**（`ws://127.0.0.1:<随机端口>`）✓

        编辑器用它做 补全 / 悬停 / 跳转定义 / 引用 / 签名 / 大纲 / 折叠 /
        格式化 / 重命名 / **语法 + ruff 诊断**。
        重复调用只会返回同一个服务（幂等 ✓）；jedi 缺失时返回 `status=missing`
        并带上安装提示，前端只在状态栏显示，不影响编辑 ✓
        """
        from . import lsp as _lsp
        if self._lsp is None:
            from . import personal as _pi
            try:
                _pi.ensure_directories()
            except Exception:                                # noqa: BLE001
                ...
            self._lsp = _lsp.LspService(
                root=_pi.PERSONAL_ROOT,
                minibt_path=self._editor_minibt_path())
        else:
            # 设置可能在 desk 启动之后才改 → 每次启动 LSP 都对一遍 ✓
            self._lsp.set_minibt_path(self._editor_minibt_path())
        # ★ 状态栏「重启 LSP」按钮 / 上一次启动失败（missing / error）→ 真重启 ✓
        restart = bool((payload or {}).get('restart'))
        if restart and self._lsp is not None:
            try:
                self._lsp.stop()
            except Exception:                                # noqa: BLE001
                ...
        info = self._lsp.start()
        if info.get('status') == 'ready':
            self.push_log(f'LSP 已启动：{info.get("url")}（jedi '
                          f'{info.get("jedi")}）', 'info')
        elif info.get('status') == 'missing':
            self.push_log(f'LSP 不可用：{info.get("error")}', 'warning')
        self.push(info)


    def _on_lsp_stop(self, payload=None) -> None:
        """关掉 LSP（编辑器关 / 应用退出时 ✓）"""
        if self._lsp is None:
            return
        self._lsp.stop()
        self.push(self._lsp.info())


    def _on_toast_local(self, payload) -> None:
        """前端本地提示（如指标没有可调参数 ✓）"""
        self.push(_protocol.patch_toast(
            str(payload.get('text') or ''), 'info'))


    def _on_set_adjust(self, payload) -> None:
        """K 线复权：股票走富途 AuType；本地 CSV 按除权因子本地重算 ✓"""
        payload = payload or {}
        from .adjust import normalize_mode
        mode = normalize_mode(payload.get('mode'))
        if str(payload.get('mode') or 'none').strip().lower() not in (
                'none', 'qfq', 'hfq'):
            self.push(_protocol.patch_toast('复权方式不合法', 'warning'))
            return
        label = {'none': '不复权', 'qfq': '前复权', 'hfq': '后复权'}[mode]
        if payload.get('local'):
            page = str(payload.get('page') or '')
            name = str(payload.get('name') or '')
            if name and not self.local_store().adjust_available(name):
                current = self._local_adjust_mode(page)
                message = ('该本地数据没有除权因子：CSV 需含 adj_factor 列'
                           ' 或同名 .adjust.json')
                self.push({'type': 'chart_adjust', 'mode': current,
                           'ok': False, 'error': message, 'local': True,
                           'page': page, 'name': name})
                self.push(_protocol.patch_toast(message, 'warning'))
                return
            self._chart_local_adjust = mode
            if page:
                self._local_adjust[page] = mode
            try:
                from . import user_prefs as _prefs
                _prefs.set_setting('chart_local_adjust', mode)
            except Exception:                                    # noqa: BLE001
                ...
            self.push({'type': 'chart_adjust', 'mode': mode, 'ok': True,
                       'error': '', 'local': True, 'page': page,
                       'name': name})
            mapping = (getattr(self, '_local_pages', {}) or {}).get(
                page) or {}
            if mapping:
                for cell, cell_name in sorted(mapping.items()):
                    self._on_local_load({
                        'name': str(cell_name), 'cell': int(cell),
                        'page': page, 'keep_indicators': True})
            elif name:
                self._on_local_load({
                    'name': name,
                    'cell': int(payload.get('cell') or 0),
                    'page': page, 'keep_indicators': True})
            self.push_log(f'本地 K 线复权 → {label}', 'info')
            self.push(_protocol.patch_toast(
                f'本地 K 线已切换为：{label}', 'success'))
            return
        self._chart_adjust = mode
        try:
            from . import user_prefs as _prefs
            _prefs.set_setting('chart_adjust', mode)
        except Exception:                                    # noqa: BLE001
            ...
        ok = False
        message = ''
        feed = self.stocks
        if feed is not None:
            setter = getattr(feed, 'set_adjust_type', None)
            if callable(setter):
                try:
                    value = setter(mode)
                    ok = value is not None
                except Exception as error:                   # noqa: BLE001
                    message = f'切换复权失败：{error!r}'
        else:
            message = '股票行情未连接：复权设置已保存，连接后生效'
        self.push({'type': 'chart_adjust', 'mode': mode, 'ok': ok,
                   'error': message})
        if ok:
            try:
                self._reload_klines()
            except Exception:                                # noqa: BLE001
                ...
            # 回放中切复权 → 用新数据重新进一次回放 ✓
            for replay_symbol in list(getattr(self, 'replay_symbols', set())):
                info = self.tabs.get(replay_symbol) or {}
                request = info.get('_replay_request')
                if isinstance(request, dict) and request:
                    try:
                        self._on_replay(dict(request))
                    except Exception:                        # noqa: BLE001
                        ...
            self.push_log(f'股票 K 线复权 → {label}', 'info')
            self.push(_protocol.patch_toast(
                f'股票 K 线已切换为：{label}', 'success'))
        elif message:
            self.push(_protocol.patch_toast(message, 'warning'))


    def _on_debug_breakpoints(self, payload=None) -> None:
        """记断点（前端也存一份；这里留底给 `debug_start` ✓）"""
        payload = payload or {}
        path = os.path.abspath(str(payload.get('path') or '') or '.')
        rows = []
        for raw in payload.get('lines') or []:
            try:
                rows.append(int(raw))
            except (TypeError, ValueError):
                continue
        store = getattr(self, '_breakpoints', None)
        if store is None:
            store = self._breakpoints = {}
        store[path] = sorted(set(rows))
        self.push_log(f'[调试] {os.path.basename(path)} 断点 '
                      f'{len(store[path])} 个', 'info')


    def _on_debug_start(self, payload=None) -> None:
        """起调试子进程（`minibt.desk.debugger.DebugSession` ✓）"""
        from .debugger import DebugSession
        payload = payload or {}
        path = os.path.abspath(str(payload.get('path') or '') or '.')
        if not path or not os.path.isfile(path):
            self.push(_protocol.patch_toast('调试：文件不存在（先保存 ✓）',
                                            'warning'))
            self.push({'type': 'debug_state', 'status': 'error', 'line': -1,
                       'output': '文件不存在：先 Ctrl+S 保存再调试'})
            return
        # ★ 编辑器里有未保存改动 → 不静默调试磁盘旧版本（断点会错位 ✗）
        text = payload.get('text')
        if isinstance(text, str):
            try:
                with open(path, encoding='utf-8', errors='replace') as handle:
                    disk = handle.read()
            except Exception:                                    # noqa: BLE001
                disk = ''
            if text != disk:
                self.push(_protocol.patch_toast(
                    '还有未保存的改动 → 先 Ctrl+S 保存，再点「调试」', 'warning'))
                self.push({'type': 'debug_state', 'status': 'error', 'line': -1,
                           'output': '⚠ 文件有未保存改动：保存后再调试'
                                     '（否则断点行号会和磁盘版本对不上）'})
                return
        self._on_debug_stop()
        lines = payload.get('lines')
        if lines is None:
            key = path.lower() if os.name == 'nt' else path
            lines = (getattr(self, '_breakpoints', {}) or {}).get(key, [])
        try:
            session = DebugSession(self, path, lines,
                                   os.path.dirname(path))
            session.start()
        except Exception as error:                               # noqa: BLE001
            self.push_log(f'[调试] 启动失败：{error!r}', 'error')
            self.push(_protocol.patch_toast(f'调试启动失败：{error!r}', 'error'))
            return
        self._debug_session = session
        self.push_log(f'[调试] 已启动 {path}（断点 '
                      f'{len(lines or [])} 个）', 'info')
        if not lines:
            self.push({'type': 'debug_state', 'status': 'running', 'line': -1,
                       'output': '⚠ 这个文件没有断点 → 会直接跑完；'
                                 '先点行号左侧打红点 ✓'})


    def _on_debug_cmd(self, payload=None) -> None:
        """continue / next / step / out / eval / stop ✓"""
        payload = payload or {}
        action = str(payload.get('action') or 'continue')
        arg = payload.get('arg')
        session = getattr(self, '_debug_session', None)
        if session is None:
            self.push({'type': 'debug_state', 'status': 'idle', 'line': -1})
            return
        if action == 'stop':
            session.stop()
            self._debug_session = None
            return
        session.command(action, arg)


    def _on_debug_stop(self, payload=None) -> None:
        session = getattr(self, '_debug_session', None)
        if session is not None:
            try:
                session.stop()
            except Exception:                                    # noqa: BLE001
                ...
            self._debug_session = None


    def _on_log_tail(self, payload=None) -> None:
        """把最近的运行日志交给前端（AI 页「运行日志」按钮 ✓）"""
        try:
            count = int((payload or {}).get('lines') or 60)
        except (TypeError, ValueError):
            count = 60
        rows = list(getattr(self, 'logs', None) or []
                    )[-max(5, min(400, count)):]
        texts = []
        for row in rows:
            if isinstance(row, dict):
                texts.append(str(row.get('text') or row.get('message') or ''))
            else:
                texts.append(str(row))
        joined, redacted = '', 0
        try:
            from . import developer as _developer
            joined, redacted = _developer.redact_text(chr(10).join(texts))
        except Exception:                                    # noqa: BLE001
            joined = chr(10).join(texts)
        self.push({'type': 'log_tail', 'text': joined,
                   'redacted': int(redacted)})


    def _on_reload_contracts(self, payload) -> None:
        """「刷新」：**绕过缓存**重新拉当前类型/交易所的合约 ✓"""
        self._cache_bust = True
        self._skip_markets.clear()          # 用户主动重试 → 允许再试一次 ✓
        reset = getattr(self.futures, 'reset_symbols', None)
        if callable(reset):
            try:
                reset(self.filter.get('type') or '',
                      self.filter.get('exchange') or '', force=True)
            except TypeError:
                try:
                    reset(self.filter.get('type') or '',
                          self.filter.get('exchange') or '')
                except Exception:                            # noqa: BLE001
                    ...
            except Exception:                                # noqa: BLE001
                ...
        self.reload_rows()

