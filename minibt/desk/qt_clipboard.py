# -*- coding: utf-8 -*-
"""系统剪贴板（Qt 优先 / tkinter 兜底）—— **不能在 JS 桥回调里直接动** ✓

用户 2026-12-25：PI 助手打开终端后，在大模型输出里点「复制」→ **闪退** ✗

原因：前端 `clipboard_set` 是通过 QWebChannel `pythonObject.callback(...)`
**同步**调进 Python 的（`app_window._on_command` → `Desk.handle_payload`）——
此时 WebEngine 还在 JS 调用栈上；Windows 的 `SetClipboardData` 会跑**嵌套消息
循环** → Qt6 WebEngine 直接崩（闪退）。读剪贴板（`pi_paste` / `terminal_paste`）
同一路径，一样危险。

修法：剪贴板操作一律用 `QTimer.singleShot(0, fn)` **丢回事件循环**里做
（GUI 线程 + 已经脱离 JS 回调栈）✓
没有 Qt（浏览器壳 / 单测）或不在 GUI 线程时 → 就地做（保持旧行为）✓
"""
import threading

__all__ = ['write_text', 'read_text']


def _main_thread() -> bool:
    try:
        return threading.current_thread() is threading.main_thread()
    except Exception:                                        # noqa: BLE001
        return True


def _defer(fn) -> bool:
    """把 `fn` 丢到 Qt 事件循环（脱离 JS 回调栈）→ 成功返回 True ✓"""
    try:
        from PyQt6.QtCore import QThread, QTimer
        from PyQt6.QtWidgets import QApplication
    except Exception:                                        # noqa: BLE001
        return False
    try:
        app = QApplication.instance()
        if app is None:
            return False
        # 不是 GUI 线程 → 别碰 Qt（调用方就地跑 / 兜底）✓
        if QThread.currentThread() is not app.thread():
            return False
        QTimer.singleShot(0, fn)
        return True
    except Exception:                                        # noqa: BLE001
        return False


def _tk_write(text: str) -> bool:
    if not _main_thread():
        return False
    try:
        import tkinter
        root = tkinter.Tk()
        root.withdraw()
        root.clipboard_clear()
        root.clipboard_append(text)
        root.update()
        root.destroy()
        return True
    except Exception:                                        # noqa: BLE001
        return False


def _tk_read() -> str:
    if not _main_thread():
        return ''
    try:
        import tkinter
        root = tkinter.Tk()
        root.withdraw()
        text = root.clipboard_get() or ''
        root.destroy()
        return str(text)
    except Exception:                                        # noqa: BLE001
        return ''


def _qt_write(text: str) -> bool:
    """用 Qt 写剪贴板（**必须在 GUI 线程 + 有 QApplication** ✓）"""
    try:
        from PyQt6.QtWidgets import QApplication
        if QApplication.instance() is None:
            return False
        board = QApplication.clipboard()
        if board is None:
            return False
        board.setText(text)
        return True
    except Exception:                                        # noqa: BLE001
        return False


def _qt_read() -> tuple[str, bool]:
    """用 Qt 读剪贴板 → `(text, ok)` ✓"""
    try:
        from PyQt6.QtWidgets import QApplication
        if QApplication.instance() is None:
            return '', False
        board = QApplication.clipboard()
        if board is None:
            return '', False
        return str(board.text() or ''), True
    except Exception:                                        # noqa: BLE001
        return '', False


def write_text(text: str, done=None) -> None:
    """写系统剪贴板；写完 `done(ok)` ✓（Qt 会 defer 到事件循环，见模块说明）"""
    value = str(text or '')
    if not value:
        if done:
            try:
                done(False)
            except Exception:                                # noqa: BLE001
                ...
        return

    def apply() -> None:
        ok = _qt_write(value)
        if not ok:
            ok = _tk_write(value)
        if done:
            try:
                done(ok)
            except Exception:                                # noqa: BLE001
                ...
    if not _defer(apply):
        apply()


def read_text(done) -> None:
    """读系统剪贴板；`done(text, ok)` ✓"""
    def apply() -> None:
        text, ok = _qt_read()
        if not ok:
            text = _tk_read()
            ok = bool(text)
        try:
            done(str(text or ''), bool(ok))
        except Exception:                                    # noqa: BLE001
            ...
    if not _defer(apply):
        apply()
