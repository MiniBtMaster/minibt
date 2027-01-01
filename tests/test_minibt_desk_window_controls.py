# -*- coding: utf-8 -*-
"""桌面窗口控制：隐藏原生标题栏 + 顶栏按钮命令（最小化 / 最大化还原 / 关闭 / 拖动缩放）✓"""
from __future__ import annotations

from minibt.desk.app import Desk
from minibt.desk.app_window import DeskWindow


class _Signal:
    def __init__(self):
        self.callbacks = []

    def connect(self, fn):
        self.callbacks.append(fn)

    def emit(self, *args):
        for fn in list(self.callbacks):
            fn(*args)


class _Handle:
    def __init__(self):
        self.move = 0
        self.resize_calls = []
        self.windowStateChanged = _Signal()

    def startSystemMove(self):
        self.move += 1
        return True

    def startSystemResize(self, edges):
        self.resize_calls.append(edges)
        return True


class _Web:
    def __init__(self):
        self.flags = 0
        self.maximized = False
        self.minimized = 0
        self.maxed = 0
        self.normal = 0
        self.closed = 0
        self.handle = _Handle()

    def windowFlags(self):
        return self.flags

    def setWindowFlags(self, flags):
        self.flags = flags

    def isMaximized(self):
        return self.maximized

    def showMinimized(self):
        self.minimized += 1

    def showMaximized(self):
        self.maxed += 1
        self.maximized = True

    def showNormal(self):
        self.normal += 1
        self.maximized = False

    def close(self):
        self.closed += 1

    def windowHandle(self):
        return self.handle


class _Desk:
    def __init__(self):
        self.patches = []

    def push(self, patch):
        self.patches.append(dict(patch))


def _window():
    win = DeskWindow.__new__(DeskWindow)
    win.webview = _Web()
    win.desk = _Desk()
    win._js_alive = True
    return win


def test_desk_window_hides_native_titlebar():
    from PyQt6.QtCore import Qt

    win = _window()
    win._apply_frameless()
    assert win._frameless is True
    assert win.webview.flags & Qt.WindowType.FramelessWindowHint


def test_desk_window_minimize_maximize_restore_and_state_patch():
    win = _window()
    assert win.minimize() is True
    assert win.webview.minimized == 1
    assert win.toggle_maximize() is True
    assert win.webview.maxed == 1
    assert win.desk.patches[-1] == {'type': 'window_state', 'maximized': True}
    assert win.toggle_maximize() is True
    assert win.webview.normal == 1
    assert win.desk.patches[-1] == {'type': 'window_state', 'maximized': False}
    # 没变化时不重复推同状态；force 可强制重发 ✓
    count = len(win.desk.patches)
    win._emit_window_state()
    assert len(win.desk.patches) == count
    win._emit_window_state(force=True)
    assert len(win.desk.patches) == count + 1


def test_desk_window_state_signal_and_close_and_system_ops():
    from PyQt6.QtCore import Qt

    win = _window()
    win._connect_window_state()
    assert win._window_state_connected is True
    win.webview.maximized = True
    win.webview.handle.windowStateChanged.emit()
    assert win.desk.patches[-1] == {'type': 'window_state', 'maximized': True}

    assert win.begin_system_move() is True
    assert win.webview.handle.move == 1
    assert win.begin_system_resize('top-left') is True
    edges = win.webview.handle.resize_calls[-1]
    assert edges & Qt.Edge.LeftEdge and edges & Qt.Edge.TopEdge
    assert win.begin_system_resize('') is False

    assert win.request_close() is True
    assert win.webview.closed == 1


def test_window_action_command_dispatches_to_desktop_window():
    calls = []

    class _Win:
        def minimize(self):
            calls.append(('minimize',))
            return True

        def toggle_maximize(self):
            calls.append(('toggle_maximize',))
            return True

        def request_close(self):
            calls.append(('close',))
            return True

        def begin_system_move(self):
            calls.append(('drag',))
            return True

        def begin_system_resize(self, edge):
            calls.append(('resize', edge))
            return True

    desk = Desk.__new__(Desk)
    desk._window = _Win()
    assert desk._on_window_action({'action': 'minimize'})['ok'] is True
    assert desk._on_window_action({'action': 'toggle_maximize'})['ok'] is True
    assert desk._on_window_action({'action': 'close'})['ok'] is True
    assert desk._on_window_action({'action': 'drag'})['ok'] is True
    assert desk._on_window_action(
        {'action': 'resize', 'edge': 'bottom-right'})['ok'] is True
    assert desk._on_window_action({'action': 'nope'})['ok'] is False
    assert calls == [
        ('minimize',), ('toggle_maximize',), ('close',), ('drag',),
        ('resize', 'bottom-right'),
    ]
    # 没有桌面窗口（浏览器 / 无头）时安全返回 ✓
    bare = Desk.__new__(Desk)
    bare._window = None
    assert bare._on_window_action({'action': 'minimize'})['reason'] == 'no-window'
