# -*- coding: utf-8 -*-
"""Ctrl+C 复制闪退（用户 2026-12-25）

事件日志：崩在 `python312.dll`（0xc000041d / 0xc0000005，同一偏移，可复现），只有
**PI 助手开着终端**时按 Ctrl+C 才闪退。

修法两层：
1. `qt_clipboard.write_text/read_text`：剪贴板操作 `QTimer.singleShot(0)` 丢回
   事件循环（不再在 QWebChannel 的 JS 回调栈里直接动 `QApplication.clipboard()`）✓
2. `DeskWindow._guard_script()`：**嵌套事件循环里不 `runJavaScript`**（Ctrl+C 复制
   时 Qt 剪贴板会跑嵌套消息循环，60ms 发件箱定时器照常回调 → 往"正在 copy 的
   WebEngine"里塞 JS → 崩）→ 攒进 `_deferred_scripts`，回顶层再补发 ✓
"""
import pytest

from minibt.desk import qt_clipboard


# ------------------------------------------------------------------ 剪贴板 defer
def test_write_defers_out_of_js_callback(monkeypatch):
    captured = []
    monkeypatch.setattr(qt_clipboard, '_defer',
                        lambda fn: (captured.append(fn), True)[1])
    written = []
    monkeypatch.setattr(qt_clipboard, '_qt_write',
                        lambda text: (written.append(text), True)[1])
    results = []
    qt_clipboard.write_text('hello', results.append)
    # 还没执行（= 不在 JS 回调栈里直接动 Qt 剪贴板）✓
    assert written == []
    assert results == []
    captured[0]()                     # 模拟事件循环到了
    assert written == ['hello']
    assert results == [True]


def test_write_runs_now_without_qt(monkeypatch):
    monkeypatch.setattr(qt_clipboard, '_defer', lambda fn: False)
    written = []
    monkeypatch.setattr(qt_clipboard, '_qt_write',
                        lambda text: (written.append(text), True)[1])
    results = []
    qt_clipboard.write_text('abc', results.append)
    assert written == ['abc']
    assert results == [True]


def test_write_falls_back_to_tk(monkeypatch):
    monkeypatch.setattr(qt_clipboard, '_defer', lambda fn: False)
    monkeypatch.setattr(qt_clipboard, '_qt_write', lambda text: False)
    monkeypatch.setattr(qt_clipboard, '_tk_write', lambda text: True)
    results = []
    qt_clipboard.write_text('xyz', results.append)
    assert results == [True]


def test_read_defers(monkeypatch):
    captured = []
    monkeypatch.setattr(qt_clipboard, '_defer',
                        lambda fn: (captured.append(fn), True)[1])
    monkeypatch.setattr(qt_clipboard, '_qt_read',
                        lambda: ('剪贴板内容', True))
    got = []
    qt_clipboard.read_text(lambda text, ok: got.append((text, ok)))
    assert got == []
    captured[0]()
    assert got == [('剪贴板内容', True)]


# ------------------------------------------------------------------ handler 接线
class _StubDesk:
    def __init__(self):
        self.pushed = []
        self.logs = []

    def push(self, patch):
        self.pushed.append(patch)

    def push_log(self, text, level='info'):
        self.logs.append((level, text))


def test_clipboard_set_handler_uses_deferred(monkeypatch):
    from minibt.desk.commands_explorer import ExplorerCommands

    calls = []

    def fake_write(text, done=None):
        calls.append((text, done))

    monkeypatch.setattr(qt_clipboard, 'write_text', fake_write)
    desk = _StubDesk()
    ExplorerCommands._on_clipboard_set(desk, {'text': 'pi 回答'})
    assert len(calls) == 1
    assert calls[0][0] == 'pi 回答'
    # 此时还没 push（写完才推）✓
    assert desk.pushed == []
    calls[0][1](True)                 # 事件循环里写完了
    assert desk.pushed and desk.pushed[-1]['type'] == 'clipboard'
    assert desk.pushed[-1]['ok'] is True


def test_pi_paste_handler_uses_deferred(monkeypatch):
    from minibt.desk.commands_pi import PiCommands

    calls = []

    def fake_read(done):
        calls.append(done)

    monkeypatch.setattr(qt_clipboard, 'read_text', fake_read)
    desk = _StubDesk()
    PiCommands._on_pi_paste(desk, {'id': 's1'})
    assert len(calls) == 1
    assert desk.pushed == []
    calls[0]('粘贴文本', True)
    assert desk.pushed[-1] == {'type': 'pi_paste', 'id': 's1',
                               'ok': True, 'text': '粘贴文本'}


def test_terminal_paste_handler_uses_deferred(monkeypatch):
    from minibt.desk.commands_terminal import TerminalCommands

    calls = []

    def fake_read(done):
        calls.append(done)

    monkeypatch.setattr(qt_clipboard, 'read_text', fake_read)
    desk = _StubDesk()
    TerminalCommands._on_terminal_paste(desk, {})
    assert len(calls) == 1
    calls[0]('ls -la', True)
    assert desk.pushed[-1] == {'type': 'terminal_paste', 'text': 'ls -la'}


# ------------------------------------------- 嵌套事件循环里不 runJavaScript
def test_guard_script_defers_in_nested_loop():
    from minibt.desk.app_window import DeskWindow

    window = DeskWindow.__new__(DeskWindow)
    window._js_alive = True
    window._deferred_scripts = []
    ran = []

    class _Page:
        def runJavaScript(self, script):        # noqa: N802
            ran.append(script)

    class _View:
        def page(self):
            return _Page()

    window.webview = _View()
    window._nested_loop = lambda: True          # 正在嵌套循环（Ctrl+C 复制）
    window._guard_script('console.log(1)')
    assert ran == []                            # 没往 WebEngine 里塞 ✓
    assert window._deferred_scripts == ['console.log(1)']
    # 回到顶层事件循环 → 补发 ✓
    window._nested_loop = lambda: False
    window._flush_deferred_scripts()
    assert ran == ['console.log(1)']
    assert window._deferred_scripts == []


def test_guard_script_keeps_only_recent_when_flooded():
    from minibt.desk.app_window import DeskWindow

    window = DeskWindow.__new__(DeskWindow)
    window._js_alive = True
    window._deferred_scripts = []
    window._nested_loop = lambda: True

    class _Page:
        def runJavaScript(self, script):        # noqa: N802
            ...

    class _View:
        def page(self):
            return _Page()

    window.webview = _View()
    for index in range(500):
        window._guard_script(f's{index}')
    assert len(window._deferred_scripts) == 400      # 有上限（不无限涨 ✓）
    assert window._deferred_scripts[-1] == 's499'


def test_source_marks_deferred_flush_in_outbox_timer():
    import inspect

    from minibt.desk.app_window import DeskWindow

    source = inspect.getsource(DeskWindow._flush_outbox_safe)
    assert '_flush_deferred_scripts' in source


@pytest.mark.parametrize('needle', ['_nested_loop', '_flush_deferred_scripts'])
def test_app_window_has_nested_loop_helpers(needle):
    from minibt.desk.app_window import DeskWindow

    assert hasattr(DeskWindow, needle)
