# -*- coding: utf-8 -*-
"""终端命令处理（P2-2 从 Desk/app.py 拆出的域 mixin）。"""
from __future__ import annotations

from . import protocol as _protocol

__all__ = ['TerminalCommands']


class TerminalCommands:
    COMMANDS = {
        'terminal_open': '_on_terminal_open',
        'terminal_input': '_on_terminal_input',
        'terminal_signal': '_on_terminal_signal',
        'terminal_restart': '_on_terminal_restart',
        'terminal_close': '_on_terminal_close',
        'terminal_resize': '_on_terminal_resize',
        'terminal_paste': '_on_terminal_paste',
        'terminal_system': '_on_terminal_system',
    }

    def _on_terminal_open(self, payload=None) -> None:
        """打开终端（已有就复用）✓

        ★ v1.3.10：优先起**真 PTY**（`PtyTerminalSession` → xterm.js 渲染），
          装不上 `pywinpty` / spawn 失败 → `create_terminal` 自动退回管道版
          （前端跟着回到老的「行输入」UI，不崩不空白 ✓）
        """
        payload = payload or {}
        from .terminal import create_terminal
        session = getattr(self, '_terminal_session', None)
        if session is not None and session.alive():
            if payload.get('shell'):
                session.stop(quiet=True)
                self._terminal_session = None
            else:
                self.push({'type': 'terminal_output',
                           'text': f'$ cd {session.cwd}'})
                # ★ 真实 cwd 给前端（用户 2026-11：cd 之后输入框前面要跟着变 ✓）
                self.push({'type': 'terminal_cwd', 'cwd': session.cwd})
                # 尺寸也同步一次（面板可能变过 ✓）
                cols = int(payload.get('cols') or 0)
                rows = int(payload.get('rows') or 0)
                if cols and rows:
                    try:
                        session.resize(cols, rows)
                    except Exception:                            # noqa: BLE001
                        ...
                self._push_terminal_mode(str(payload.get('shell') or ''))
                return
        # shell 优先：命令参数 → 设置里的 `terminal_shell` → 系统默认 ✓
        from . import user_prefs as _prefs
        shell = str(payload.get('shell')
                    or _prefs.settings().get('terminal_shell') or '')
        cwd = str(payload.get('cwd') or self.explorer_root() or '')
        cols = int(payload.get('cols') or 80)
        rows = int(payload.get('rows') or 24)
        session, is_pty = create_terminal(self, cwd, shell, cols=cols, rows=rows)
        self._terminal_session = session
        self.push({'type': 'terminal_cwd', 'cwd': session.cwd})
        self._push_terminal_mode(shell)
        self.push_log(f'[终端] {session.cwd}'
                      f'{"（真终端）" if is_pty else "（兼容模式）"}', 'info')

    def _on_terminal_input(self, payload=None) -> None:
        """终端输入 ✓

        * PTY 模式：`text` 是 xterm 的**原始按键数据**（含 `\r` / `\x03` / 方向键序列）
        * 管道模式：一行文字（换行由后端补，和以前一样 ✓）
        """
        payload = payload or {}
        text = str(payload.get('text') or '')
        session = getattr(self, '_terminal_session', None)
        if session is None or not session.alive():
            self._on_terminal_open({})
            session = getattr(self, '_terminal_session', None)
        if session is None:
            return
        write = getattr(session, 'write', None)
        if callable(write):
            write(text)

    def _on_terminal_resize(self, payload=None) -> None:
        """前端 `fit()` 之后改 PTY 窗口尺寸（真终端排版靠它 ✓）"""
        payload = payload or {}
        session = getattr(self, '_terminal_session', None)
        if session is None or not session.alive():
            return
        resize = getattr(session, 'resize', None)
        if not callable(resize):
            return
        try:
            resize(int(payload.get('cols') or 0), int(payload.get('rows') or 0))
        except Exception:                                        # noqa: BLE001
            ...

    def _on_terminal_paste(self, payload=None) -> None:
        """读系统剪贴板 → 给终端粘贴（xterm 里 Ctrl+V 用 ✓）

        QtWebEngine 里 `navigator.clipboard.readText()` 读不到 → 交回后端
        （和 PI 输入框的 `pi_paste` 同一套取法 ✓）
        """
        from . import qt_clipboard as _clip

        def done(text: str, _ok: bool) -> None:
            self.push({'type': 'terminal_paste', 'text': text})

        # ★ 读剪贴板要从 JS 回调栈里挪出去（`QTimer` 回事件循环）✓ 用户 2026-12-25
        _clip.read_text(done)

    def _on_terminal_signal(self, payload=None) -> None:
        payload = payload or {}
        session = getattr(self, '_terminal_session', None)
        if session is not None:
            session.signal(str(payload.get('signal') or 'ctrl-c'))

    def _on_terminal_restart(self, payload=None) -> None:
        session = getattr(self, '_terminal_session', None)
        if session is None:
            self._on_terminal_open(payload or {})
            return
        session.restart()

    def _on_terminal_close(self, payload=None) -> None:
        session = getattr(self, '_terminal_session', None)
        self._terminal_session = None
        if session is not None:
            session.stop()
        self.push({'type': 'terminal_output', 'text': '（终端已关闭）'})

    def _on_terminal_system(self, payload=None) -> None:
        """用**系统终端**打开当前目录（需要真 TUI 时 ✓）"""
        from .terminal import open_system_terminal
        payload = payload or {}
        result = open_system_terminal(
            str(payload.get('cwd') or self.explorer_root() or ''),
            str(payload.get('shell') or ''))
        if not result.get('ok'):
            self.push(_protocol.patch_toast(
                f"打开系统终端失败：{result.get('error')}", 'warning'))

