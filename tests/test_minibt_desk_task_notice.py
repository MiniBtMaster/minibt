# -*- coding: utf-8 -*-
"""PI 任务完成 → 桌面提醒 / 任务栏闪烁（用户 2026-12-18，参考 Zed）✓

两条要求：
1. desk 在前台 → 应用内右上角提醒（已有）；desk 最小化 / 用户在别的软件里 →
   **桌面右上角**弹提醒卡片；
2. 任务完成 → **任务栏图标闪几次**，然后保持高亮，回到 desk 才恢复。
"""
from __future__ import annotations

import io
import threading

import pytest

from minibt.desk import notify
from minibt.desk.app import Desk

ROOT = __import__('pathlib').Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------- 文案
def test_task_notice_payload_done():
    payload = notify.task_notice_payload(
        {'type': 'pi_event', 'event': 'done', 'id': 's1'})
    assert payload is not None
    assert payload['level'] == 'done'
    assert payload['status'] == '工具运行完成'
    assert payload['id'] == 's1'
    assert payload['seconds'] == notify.TOAST_MS


def test_task_notice_payload_cancelled_and_error():
    stopped = notify.task_notice_payload(
        {'type': 'pi_event', 'event': 'done', 'id': 's1', 'cancelled': True})
    assert stopped['level'] == 'stopped' and stopped['status'] == '已停止'
    assert notify.task_notice_payload(
        {'type': 'pi_event', 'event': 'stopped', 'id': 's1'})['level'] == 'stopped'
    failed = notify.task_notice_payload(
        {'type': 'pi_event', 'event': 'error', 'id': 's1', 'error': 'boom'})
    assert failed['level'] == 'error'
    assert failed['status'] == '出错了'
    assert failed['detail'] == 'boom'
    assert failed['seconds'] == notify.ERROR_TOAST_MS


def test_task_notice_payload_ignores_process_events():
    for kind in ('start', 'delta', 'thinking', 'tool', 'tool_result',
                 'usage', 'assistant', 'queued', 'appended', ''):
        assert notify.task_notice_payload(
            {'type': 'pi_event', 'event': kind, 'id': 's1'}) is None
    assert notify.task_notice_payload(None) is None
    assert notify.task_notice_payload({'type': 'pi_sessions'}) is None


def test_notice_subtitle():
    assert notify.notice_subtitle(
        'C:/Users/Lenovo/Desktop/pylightcharts', '工具运行完成'
    ) == 'pylightchar… · 工具运行完成'
    assert notify.notice_subtitle('', '工具运行完成') == '工具运行完成'
    assert notify.notice_subtitle('/a/b/short', '') == 'short'


# ---------------------------------------------------------------- 窗口前台判断
class _FakeWindow:
    def __init__(self, *, active=True, minimized=False, visible=True):
        self.active = active
        self.minimized = minimized
        self.visible = visible
        self.raised = 0

    def isMinimized(self):  # noqa: N802
        return self.minimized

    def isVisible(self):  # noqa: N802
        return self.visible

    def isActiveWindow(self):  # noqa: N802
        return self.active

    def winId(self):  # noqa: N802
        return 0

    def raise_(self):
        self.raised += 1

    def activateWindow(self):  # noqa: N802
        self.raised += 1

    def showNormal(self):  # noqa: N802
        self.raised += 1


def test_window_active():
    assert notify.window_active(None) is True          # 判断不了 → 当作在前台 ✓
    assert notify.window_active(_FakeWindow()) is True
    assert notify.window_active(_FakeWindow(minimized=True)) is False
    assert notify.window_active(_FakeWindow(active=False)) is False
    assert notify.window_active(_FakeWindow(visible=False)) is False


def test_window_active_tolerates_broken_widget():
    class _Broken:
        def isMinimized(self):  # noqa: N802
            raise RuntimeError('boom')

    assert notify.window_active(_Broken()) is True     # 出错 → 不打扰 ✓


# ---------------------------------------------------------------- 桌面提醒
def test_notify_task_done_skips_when_in_front():
    """窗口在前台 → 不弹桌面卡片（应用内提醒负责 ✓）"""
    calls: list = []
    desk = Desk.__new__(Desk)
    desk._window = type('W', (), {'webview': _FakeWindow(active=True)})()
    monkeyed = {
        'flash_taskbar': lambda *a, **k: calls.append('flash') or True,
        'show_desktop_toast': lambda *a, **k: calls.append('toast') or None,
    }
    import unittest.mock as _mock
    with _mock.patch.object(notify, 'flash_taskbar', monkeyed['flash_taskbar']), \
         _mock.patch.object(notify, 'show_desktop_toast',
                            monkeyed['show_desktop_toast']):
        result = notify.notify_task_done(desk, {'id': 's1', 'level': 'done',
                                                'title': 'T', 'subtitle': 'S'})
    assert result['surface'] == 'inApp'
    assert calls == []


def test_notify_task_done_desktop_when_minimized():
    """最小化 / 在别的软件里 → 任务栏闪烁 + 桌面卡片 ✓"""
    calls: list = []
    desk = Desk.__new__(Desk)
    desk._window = type('W', (), {'webview': _FakeWindow(active=False)})()
    desk.theme = 'dark'
    pushed: list = []
    desk.push = lambda patch: pushed.append(patch)

    def _flash(widget, times=3, level='done'):
        calls.append(('flash', times, level))
        return True

    def _toast(payload, **kwargs):
        calls.append(('toast', payload.get('title'), kwargs.get('theme')))
        return 'CARD'

    import unittest.mock as _mock
    with _mock.patch.object(notify, 'flash_taskbar', _flash), \
         _mock.patch.object(notify, 'show_desktop_toast', _toast):
        result = notify.notify_task_done(
            desk, {'id': 's1', 'level': 'error', 'title': 'T',
                   'subtitle': 'S'})
    assert result['surface'] == 'desktop'
    assert result['toast'] is True
    assert calls == [('flash', 3, 'error'), ('toast', 'T', 'dark')]


def test_notify_task_done_without_window_is_skipped():
    desk = Desk.__new__(Desk)          # 没有 Qt 壳（浏览器 / 测试）✓
    assert notify.notify_task_done(desk, {'id': 's1'})['surface'] == 'skipped'


def test_toast_open_brings_window_front():
    """「查看」→ 把 desk 提回前台 + 打开那个会话 ✓"""
    source = io.open(str(ROOT / 'minibt' / 'desk' / 'notify.py'),
                     encoding='utf-8').read()
    assert "desk.push({'type': 'pi_open_session', 'id': session_id})" in source
    assert 'bring_to_front(widget)' in source
    assert "'查看'" in source and "'关闭'" in source


def test_flash_taskbar_noop_without_widget():
    assert notify.flash_taskbar(None) is False
    assert notify.clear_taskbar_alert(None) is False
    assert notify.clear_taskbar_alert() is False


def test_watch_activation_tolerates_missing_qt_widget():
    class _NotAWidget:
        pass

    assert notify.watch_activation(_NotAWidget()) is False   # 不抛异常 ✓
    assert notify.watch_activation(None) is False


def test_taskbar_constants_and_states():
    # Win32 TBPFLAG：出错 = 红（4），完成 = 黄（8），恢复 = 0 ✓
    assert notify._TBPF_ERROR == 0x4
    assert notify._TBPF_PAUSED == 0x8
    assert notify._TBPF_NOPROGRESS == 0x0


# ---------------------------------------------------------------- 后端排队 / 主线程消费
def _desk():
    desk = Desk.__new__(Desk)
    desk._pi_events = {}
    desk._pi_seq = 0
    desk._outbox = []
    desk._main_thread = threading.current_thread()
    desk.theme = 'dark'
    desk.logs = []
    desk.push_log = lambda text, level='info': desk.logs.append((level, text))
    return desk


def test_record_pi_event_queues_done_only():
    desk = _desk()
    desk._record_pi_event({'type': 'pi_event', 'event': 'delta',
                           'id': 's1', 'text': 'hi'})
    assert not getattr(desk, '_task_notices', None)
    desk._record_pi_event({'type': 'pi_event', 'event': 'done', 'id': 's1'})
    queue = desk._task_notices
    assert len(queue) == 1
    assert queue[0]['level'] == 'done'
    assert queue[0]['id'] == 's1'


def test_record_pi_event_dedupes_within_4s():
    desk = _desk()
    for _ in range(3):
        desk._record_pi_event({'type': 'pi_event', 'event': 'done',
                               'id': 's1'})
    assert len(desk._task_notices) == 1       # 同会话 4 秒内只提醒一次 ✓
    desk._record_pi_event({'type': 'pi_event', 'event': 'done', 'id': 's2'})
    assert len(desk._task_notices) == 2       # 另一个会话照常 ✓


def test_record_pi_event_uses_session_title():
    desk = _desk()
    desk._record_pi_event({'type': 'pi_event', 'event': 'error', 'id': 'sX',
                           'error': 'boom'})
    payload = desk._task_notices[0]
    assert payload['level'] == 'error'
    assert payload['detail'] == 'boom'


def test_flush_outbox_drains_notices():
    """主线程 `flush_outbox` 会把排队的提醒弹出来（空发件箱也要跑 ✓）"""
    desk = _desk()
    desk._record_pi_event({'type': 'pi_event', 'event': 'done', 'id': 's1'})
    seen: list = []
    import unittest.mock as _mock
    with _mock.patch.object(notify, 'notify_task_done',
                            lambda d, payload: seen.append(payload)
                            or {'surface': 'desktop'}):
        desk.flush_outbox()
    assert len(seen) == 1
    assert not desk._task_notices            # 消费完清空 ✓
    assert any('桌面' in text for _level, text in desk.logs)


def test_flush_outbox_notice_failure_does_not_raise():
    desk = _desk()
    desk._record_pi_event({'type': 'pi_event', 'event': 'done', 'id': 's1'})
    import unittest.mock as _mock

    def _boom(*_args, **_kwargs):
        raise RuntimeError('no qt')

    with _mock.patch.object(notify, 'notify_task_done', _boom):
        desk.flush_outbox()                  # 不抛 ✓
    assert not desk._task_notices


# ---------------------------------------------------------------- 接线
def test_app_window_watches_activation():
    win = io.open(str(ROOT / 'minibt' / 'desk' / 'app_window.py'),
                  encoding='utf-8').read()
    assert '_notify.watch_activation(self.webview)' in win


def test_frontend_skips_in_app_notice_when_window_minimized():
    """前端：desk 不在前台 → 不发应用内提醒（后端弹桌面卡片 ✓）"""
    app = io.open(str(ROOT / 'jslib' / 'src' / 'desk' / 'app.ts'),
                  encoding='utf-8').read()
    assert 'private _windowInFront(): boolean {' in app
    assert "document.visibilityState === 'hidden'" in app
    assert 'return document.hasFocus();' in app
    block = app.split('private _notifyPiTask(', 1)[1].split(
        'private _windowInFront', 1)[0]
    assert 'if (!this._windowInFront()) return;' in block


def test_in_app_notice_always_shown_regardless_of_page():
    """用户 2026-12-26：程序内**一律提醒** —— 在 PI 页面 / 悬浮窗开着也要弹 ✓

    以前 `_notifyPiTask` 里有 `if (this._piInFront()) return;`（只在别的页面才提醒）
    → 现在去掉；程序外（窗口不在前台）仍由后端桌面卡片 + 任务栏闪烁负责（不变）✓
    """
    app = (ROOT / 'jslib' / 'src' / 'desk' / 'app.ts').read_text(
        encoding='utf-8')
    at = app.index('private _notifyPiTask(')
    block = app[at:at + 1400]
    assert 'if (this._piInFront()) return;' not in block
    assert 'private _piInFront(' not in app          # 判定函数已删（不再用）✓
    assert 'if (!this._windowInFront()) return;' in block
    assert 'this.showPiNotice(notice);' in block
