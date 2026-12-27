# coding: utf-8
"""PI 任务完成 → 窗口**不在前台**时的桌面提醒（右上角）+ 任务栏闪烁 ✓

用户 2026-12-18 要求（参考 Zed 编辑器）：

1. desk 在前台  → **应用内**右上角提醒（前端 `desk-pi-notice`，已有 ✓）；
   desk 最小化 / 用户在别的软件里 → **桌面右上角**弹一条提醒卡片（`DesktopToast`）；
2. PI 交互完成时，**任务栏图标闪几次**，然后**保持高亮背景**，直到用户回到 desk
   才恢复正常 ✓。

实现要点：

* 桌面卡片 = 无边框置顶 `QWidget`（不抢焦点 `WA_ShowWithoutActivating`），贴在
  主屏右上角，多条**竖着堆叠**；「查看」→ 把 desk 提到前台并打开那个会话；
  「关闭」→ 关掉；12 秒（出错 15 秒）自动消失 ✓；
* 任务栏 = Win32 `FlashWindowEx`（闪 N 次）+ `ITaskbarList3::SetProgressState`
  （常驻高亮：完成 = 黄色 `TBPF_PAUSED`，出错 = 红色 `TBPF_ERROR`）；
  窗口激活（`watch_activation`）时 `TBPF_NOPROGRESS` → 高亮恢复 ✓；
* 非 Windows：退回 Qt 自带 `QApplication.alert()`（Dock 跳动 / 任务栏提示）✓；
* **没有任何 Qt 也能 import**（PyQt6 全部延迟导入）→ 测试 / 浏览器壳不受影响 ✓
"""
from __future__ import annotations

import os
import time
from typing import Any, Callable, Optional

from . import market_calendar as _market_calendar

__all__ = ['task_notice_payload', 'notice_subtitle', 'window_active',
           'main_window', 'notify_task_done', 'flash_taskbar',
           'clear_taskbar_alert', 'watch_activation', 'show_desktop_toast',
           'dismiss_toasts', 'toast_count', 'bring_to_front',
           'price_alert_dnd_active']

#: 卡片停留多久（毫秒）
TOAST_MS = 12000
ERROR_TOAST_MS = 15000
#: 卡片宽度（含阴影留白）
TOAST_WIDTH = 400

# ---- ITaskbarList3::SetProgressState 的状态值（win32 TBPFLAG）----
_TBPF_NOPROGRESS = 0x00000000
_TBPF_INDETERMINATE = 0x00000001
_TBPF_NORMAL = 0x00000002
_TBPF_ERROR = 0x00000004
_TBPF_PAUSED = 0x00000008


# ---------------------------------------------------------------- 文案
def task_notice_payload(event: dict[str, Any]) -> Optional[dict[str, Any]]:
    """`pi_event` → 提醒内容（任务结束三种事件 + 手动压缩完成 ✓）；其它 → None

    * `done`（`cancelled: true` = 用户按了停止）/ `stopped` / `error`；
    * `compressed` **且 `manual: true`**（用户自己点「立即压缩」）→ 提醒一句
      「压缩完成」（用户 2026-12-19：压完没有任何提醒 ✗）；
      自动压缩（到 60% 自己压）不弹：本轮 `done` 已经提醒过了 ✓
    * `delta` / `thinking` / `tool` / `usage` / `start` … → None。
    """
    if not isinstance(event, dict):
        return None
    if str(event.get('type') or 'pi_event') not in ('pi_event', 'ai_event'):
        return None
    kind = str(event.get('event') or '')
    if kind not in ('done', 'stopped', 'error', 'compressed'):
        return None
    session_id = str(event.get('id') or '')
    if kind == 'compressed':
        if event.get('manual') is not True:
            return None
        return {
            'id': session_id,
            'level': 'done',
            'status': '压缩完成',
            'detail': str(event.get('note') or '').strip(),
            'title': 'PI 助手',
            'subtitle': '压缩完成',
            'seconds': TOAST_MS,
        }
    cancelled = kind == 'stopped' or (kind == 'done'
                                     and event.get('cancelled') is True)
    if kind == 'error':
        level = 'error'
        status = '出错了'
        detail = str(event.get('error') or event.get('note') or '').strip()
    elif cancelled:
        level = 'stopped'
        status = '已停止'
        detail = str(event.get('note') or '').strip()
    else:
        level = 'done'
        status = '工具运行完成'
        detail = str(event.get('note') or '').strip()
    return {
        'id': session_id,
        'level': level,
        'status': status,
        'detail': detail,
        'title': 'PI 助手',
        'subtitle': status,
        'seconds': ERROR_TOAST_MS if kind == 'error' else TOAST_MS,
    }


def notice_subtitle(cwd: str, status: str) -> str:
    """桌面提醒的副标题：`<目录名> · <状态>`（Zed 那条就是 `pylightch…  · 工具运行完成` ✓）

    * 目录名太长 → 截成 12 字 + `…`；
    * 没 cwd → 只显示状态 ✓。
    """
    text = str(status or '').strip()
    folder = str(cwd or '').replace('\\', '/').rstrip('/')
    name = folder.split('/')[-1] if folder else ''
    if name and len(name) > 12:
        name = name[:11] + '…'
    if name and text:
        return f'{name} · {text}'
    return text or name


# ---------------------------------------------------------------- 窗口
def main_window(desk) -> Any:
    """desk 的**顶层 Qt 窗口**（`DeskWindow.webview` ✓）；没有 → None"""
    window = getattr(desk, '_window', None)
    if window is None:
        return None
    widget = getattr(window, 'webview', None)
    if widget is None:
        widget = getattr(window, 'window', None)
    return widget


def window_active(widget) -> bool:
    """窗口**在前台**（没最小化、也没切到别的软件）→ True ✓

    判断不了（没有 Qt / 不是 Qt 壳 / 报错）→ **当作在前台**（不弹桌面提醒，
    避免打扰 ✓）。
    """
    if widget is None:
        return True
    try:
        if widget.isMinimized():
            return False
        if not widget.isVisible():
            return False
        return bool(widget.isActiveWindow())
    except Exception:                                            # noqa: BLE001
        return True


# ---------------------------------------------------------------- 任务栏
def _hwnd(widget) -> int:
    try:
        return int(widget.winId())
    except Exception:                                            # noqa: BLE001
        return 0


#: FlashWindowEx 的 flag（winuser.h）
_FLASHW_STOP = 0x00000000
_FLASHW_CAPTION = 0x00000001
_FLASHW_TRAY = 0x00000002
_FLASHW_ALL = _FLASHW_CAPTION | _FLASHW_TRAY
_FLASHW_TIMER = 0x00000004
_FLASHW_TIMERNOFG = 0x0000000C


def _flash_window(hwnd: int, count: int = 3, flags: int = 0) -> bool:
    """Win32 `FlashWindowEx` ✓

    `count <= 0` → **停掉**闪烁（`FLASHW_STOP`）；
    `flags = FLASHW_ALL | FLASHW_TIMERNOFG` → 一直闪到窗口回到前台（高亮背景 ✓）
    """
    if os.name != 'nt' or not hwnd:
        return False
    try:
        import ctypes
        from ctypes import wintypes

        class FLASHWINFO(ctypes.Structure):
            _fields_ = [('cbSize', wintypes.UINT), ('hwnd', wintypes.HWND),
                        ('dwFlags', wintypes.DWORD),
                        ('uCount', wintypes.UINT),
                        ('dwTimeout', wintypes.UINT)]

        if int(count or 0) <= 0:
            use_flags, times = _FLASHW_STOP, 0
        else:
            use_flags = flags or _FLASHW_ALL
            times = max(1, int(count))
        info = FLASHWINFO()
        info.cbSize = ctypes.sizeof(FLASHWINFO)
        info.hwnd = int(hwnd)
        info.dwFlags = use_flags
        info.uCount = times
        info.dwTimeout = 0
        return bool(ctypes.windll.user32.FlashWindowEx(ctypes.byref(info)))
    except Exception:                                            # noqa: BLE001
        return False


def _taskbar_object():
    """拿一个 `ITaskbarList3` 实例 `(obj, vtable)`；不可用 → None ✓

    用 ctypes 直接调 COM（不引入 comtypes / pywin32 ✓）。
    vtable 布局：IUnknown 3 + ITaskbarList 5 + ITaskbarList2 1 →
    `SetProgressState` = index **10**，`SetOverlayIcon` = index **18**。
    """
    if os.name != 'nt':
        return None
    try:
        import ctypes

        class GUID(ctypes.Structure):
            _fields_ = [('Data1', ctypes.c_uint32), ('Data2', ctypes.c_uint16),
                        ('Data3', ctypes.c_uint16),
                        ('Data4', ctypes.c_ubyte * 8)]

        def _guid(text: str) -> GUID:
            raw = text.strip('{}').replace('-', '')
            value = GUID()
            value.Data1 = int(raw[0:8], 16)
            value.Data2 = int(raw[8:12], 16)
            value.Data3 = int(raw[12:16], 16)
            tail = bytes.fromhex(raw[16:32])
            for index in range(8):
                value.Data4[index] = tail[index]
            return value

        ole32 = ctypes.windll.ole32
        try:
            ole32.CoInitialize(None)          # Qt 一般已初始化过（幂等 ✓）
        except Exception:                                        # noqa: BLE001
            ...
        clsid = _guid('{56FDF344-FD6D-11d0-958A-006097C9A090}')   # CLSID_TaskbarList
        iid = _guid('{EA1AFB91-9E28-4B86-90E9-9E9F8A5EEA84}')     # IID_ITaskbarList3
        obj = ctypes.c_void_p()
        hr = ole32.CoCreateInstance(ctypes.byref(clsid), None, 1,
                                    ctypes.byref(iid), ctypes.byref(obj))
        if hr != 0 or not obj.value:
            return None
        table = ctypes.cast(
            obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
        init = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p)(table[3])
        if init(obj) != 0:                    # HrInit()
            return None
        return obj, table
    except Exception:                                            # noqa: BLE001
        return None


def _set_progress_state(hwnd: int, state: int) -> bool:
    """任务栏按钮的**常驻高亮**（进度条状态 ✓）；不行 → False"""
    if os.name != 'nt' or not hwnd:
        return False
    got = _taskbar_object()
    if not got:
        return False
    obj, table = got
    try:
        import ctypes
        function = table[10]              # ITaskbarList3::SetProgressState
        if not function:
            return False
        call = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p,
                                  ctypes.c_void_p, ctypes.c_int)(function)
        return call(obj, ctypes.c_void_p(int(hwnd)), int(state)) == 0
    except Exception:                                            # noqa: BLE001
        return False


#: 正在进行「待处理高亮」的窗口（hwnd 集合；窗口激活时清掉 ✓）
_ALERT_HWNDS: set = set()
#: 走兜底（`FLASHW_TIMERNOFG` 常闪）的窗口 ✓
_NOPROGRESS_HWNDS: set = set()


def flash_taskbar(widget, times: int = 3, level: str = 'done') -> bool:
    """任务栏图标：**闪 `times` 次 → 然后保持高亮**（回到 desk 才恢复 ✓）

    * Windows：`FlashWindowEx` + `ITaskbarList3::SetProgressState`；
    * 其它平台：`QApplication.alert(widget, 0)`（Dock 跳动 / 任务栏提示）。

    返回：有没有真的做（没 Qt / 没窗口 → False ✓）
    """
    if widget is None:
        return False
    if os.name != 'nt':
        try:
            from PyQt6.QtWidgets import QApplication
            QApplication.alert(widget, 0)
            return True
        except Exception:                                        # noqa: BLE001
            return False
    hwnd = _hwnd(widget)
    if not hwnd:
        return False
    # ① 闪 `times` 次（FLASHW_ALL）✓
    flashed = _flash_window(hwnd, times, _FLASHW_ALL)
    # ② 「固定为闪烁时的背景」= 任务栏进度条高亮：完成 → 黄（PAUSED），
    #    出错 → 红（ERROR）✓
    state = _TBPF_ERROR if str(level) == 'error' else _TBPF_PAUSED
    highlighted = _set_progress_state(hwnd, state)
    # ③ 兜底：这台机器 / 这种会话里 ITaskbarList3 用不了（E_NOINTERFACE）→
    #    改用 `FLASHW_TIMERNOFG`：**一直保持高亮闪**直到用户回到 desk ✓
    #    （Win11 下就是那个彩色背景的任务栏按钮 = 用户截图里那种 ✓）
    kept = False
    if not highlighted:
        kept = _flash_window(hwnd, 1, _FLASHW_ALL | _FLASHW_TIMERNOFG)
        if kept:
            _NOPROGRESS_HWNDS.add(hwnd)
    if flashed or highlighted or kept:
        _ALERT_HWNDS.add(hwnd)
    return bool(flashed or highlighted or kept)


def clear_taskbar_alert(widget=None, hwnd: int = 0) -> bool:
    """清掉任务栏高亮（窗口回到前台时调 ✓）"""
    if not hwnd and widget is not None:
        hwnd = _hwnd(widget)
    if not hwnd:
        return False
    if os.name != 'nt':
        try:
            from PyQt6.QtWidgets import QApplication
            QApplication.alert(widget, 0)
        except Exception:                                        # noqa: BLE001
            ...
        return True
    _flash_window(hwnd, 0)                 # 停掉闪烁（FLASHW_STOP ✓）
    done = _set_progress_state(hwnd, _TBPF_NOPROGRESS)
    if hwnd in _NOPROGRESS_HWNDS:
        # 兜底模式：闪已停 → 高亮也就没了 ✓
        _NOPROGRESS_HWNDS.discard(hwnd)
        done = True
    _ALERT_HWNDS.discard(hwnd)
    return done


def watch_activation(widget) -> bool:
    """窗口**激活**（用户回到 desk）→ 清任务栏高亮 + 收掉桌面卡片 ✓"""
    if widget is None:
        return False
    try:
        from PyQt6.QtCore import QEvent, QObject

        class _Watch(QObject):
            def eventFilter(self, obj, event):                   # noqa: N802
                try:
                    if event.type() == QEvent.Type.WindowActivate:
                        clear_taskbar_alert(obj)
                        dismiss_toasts()
                except Exception:                                # noqa: BLE001
                    ...
                return False

        watcher = _Watch(widget)
        widget.installEventFilter(watcher)
        # 保住引用（不然 GC 掉之后过滤器就失效了 ✗）
        setattr(widget, '_desk_notify_watch', watcher)
        return True
    except Exception:                                            # noqa: BLE001
        return False


# ---------------------------------------------------------------- 桌面卡片
#: 当前显示中的卡片（竖着堆叠 ✓）
_TOASTS: list = []


def toast_count() -> int:
    return len(_TOASTS)


def dismiss_toasts() -> int:
    """关掉所有桌面卡片（回到 desk / 退出时 ✓）"""
    rows = list(_TOASTS)
    _TOASTS.clear()
    for item in rows:
        try:
            item['widget'].close()
        except Exception:                                        # noqa: BLE001
            ...
    return len(rows)


def _toast_qss(theme: str) -> str:
    dark = str(theme or 'dark').lower() not in (
        'light', 'solarized-light', 'nord')
    if dark:
        bg, border = '#1b1e24', '#333a45'
        title, sub = '#f0f2f5', '#9aa4b4'
    else:
        bg, border = '#ffffff', '#d8dce3'
        title, sub = '#1f242b', '#5f6b7a'
    return f"""
QFrame#toast {{ background: {bg}; border: 1px solid {border};
                border-radius: 12px; }}
QLabel#toastIcon {{ color: #26a69a; font-size: 17px; }}
QLabel#toastTitle {{ color: {title}; font-size: 13px; font-weight: 600; }}
QLabel#toastSub {{ color: {sub}; font-size: 11.5px; }}
QPushButton {{ color: {title}; background: transparent; border: 0;
               padding: 5px 10px; border-radius: 6px; font-size: 12px; }}
QPushButton:hover {{ background: rgba(127, 127, 127, .20); }}
QPushButton#toastOpen {{ color: #26a69a; font-weight: 600; }}
"""


def _elide(text: str, limit: int) -> str:
    value = ' '.join(str(text or '').split())
    if len(value) <= limit:
        return value
    return value[:limit - 1] + '…'


def _reposition_toasts() -> None:
    """全部卡片重新排到主屏右上角（一条一条往下堆 ✓）"""
    try:
        from PyQt6.QtWidgets import QApplication
        screen = QApplication.primaryScreen()
        if screen is None:
            return
        area = screen.availableGeometry()
    except Exception:                                            # noqa: BLE001
        return
    top = int(area.top()) + 10
    right = int(area.left() + area.width()) - 8
    offset = top
    for item in _TOASTS:
        widget = item.get('widget')
        if widget is None:
            continue
        try:
            widget.adjustSize()
            width = widget.width() or TOAST_WIDTH
            widget.move(right - width, offset)
            offset += widget.height() + 6
        except Exception:                                        # noqa: BLE001
            ...


def show_desktop_toast(payload: dict[str, Any], *,
                       theme: str = 'dark',
                       on_open: Optional[Callable[[], None]] = None,
                       seconds: int = 0) -> Any:
    """桌面**右上角**提醒卡片（参考 Zed）✓

    `payload`: `{title, subtitle, level, detail, id, seconds}`
    返回卡片 `QWidget`（没 Qt / 没 QApplication → None ✓）
    """
    try:
        from PyQt6.QtCore import Qt, QTimer
        from PyQt6.QtGui import QColor
        from PyQt6.QtWidgets import (QApplication, QFrame,
                                     QGraphicsDropShadowEffect, QHBoxLayout,
                                     QLabel, QPushButton, QVBoxLayout,
                                     QWidget)
    except Exception:                                            # noqa: BLE001
        return None
    try:
        if QApplication.instance() is None:
            return None
    except Exception:                                            # noqa: BLE001
        return None

    card = QWidget(None, Qt.WindowType.Tool
                   | Qt.WindowType.FramelessWindowHint
                   | Qt.WindowType.WindowStaysOnTopHint
                   | Qt.WindowType.WindowDoesNotAcceptFocus)
    card.setWindowTitle('minibt desk')
    card.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
    card.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
    card.setFixedWidth(TOAST_WIDTH)
    card.setStyleSheet(_toast_qss(theme))

    outer = QVBoxLayout(card)
    outer.setContentsMargins(14, 12, 14, 14)     # 留白给阴影 ✓

    frame = QFrame(card)
    frame.setObjectName('toast')
    frame.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
    outer.addWidget(frame)
    try:
        shadow = QGraphicsDropShadowEffect(card)
        shadow.setBlurRadius(28)
        shadow.setOffset(0, 6)
        shadow.setColor(QColor(0, 0, 0, 110))
        frame.setGraphicsEffect(shadow)
    except Exception:                                            # noqa: BLE001
        ...

    row = QHBoxLayout(frame)
    row.setContentsMargins(14, 10, 10, 10)
    row.setSpacing(10)

    icon = QLabel('✦', frame)
    icon.setObjectName('toastIcon')
    try:
        if str(payload.get('level') or '') == 'error':
            icon.setStyleSheet('color: #e5a00d; font-size: 17px;')
    except Exception:                                            # noqa: BLE001
        ...
    row.addWidget(icon, 0, Qt.AlignmentFlag.AlignTop)

    texts = QVBoxLayout()
    texts.setContentsMargins(0, 0, 0, 0)
    texts.setSpacing(2)
    title_label = QLabel(_elide(payload.get('title') or 'PI 助手', 26), frame)
    title_label.setObjectName('toastTitle')
    subtitle = str(payload.get('subtitle') or '')
    detail = str(payload.get('detail') or '').strip()
    sub_text = subtitle if not detail else f'{subtitle} · {detail}'
    sub_label = QLabel(_elide(sub_text, 44), frame)
    sub_label.setObjectName('toastSub')
    title_label.setToolTip(str(payload.get('title') or ''))
    texts.addWidget(title_label)
    texts.addWidget(sub_label)
    row.addLayout(texts, 1)

    buttons = QVBoxLayout()
    buttons.setContentsMargins(0, 0, 0, 0)
    buttons.setSpacing(2)
    open_button = QPushButton('查看', frame)
    open_button.setObjectName('toastOpen')
    open_button.setCursor(Qt.CursorShape.PointingHandCursor)
    close_button = QPushButton('关闭', frame)
    close_button.setCursor(Qt.CursorShape.PointingHandCursor)
    buttons.addWidget(open_button)
    buttons.addWidget(close_button)
    row.addLayout(buttons, 0)

    item = {'widget': card, 'timer': None}

    def _close() -> None:
        try:
            timer = item.get('timer')
            if timer is not None:
                timer.stop()
        except Exception:                                        # noqa: BLE001
            ...
        try:
            if card in [row_item.get('widget') for row_item in _TOASTS]:
                _TOASTS[:] = [row_item for row_item in _TOASTS
                              if row_item.get('widget') is not card]
        except Exception:                                        # noqa: BLE001
            ...
        try:
            card.close()
            card.deleteLater()
        except Exception:                                        # noqa: BLE001
            ...
        _reposition_toasts()

    def _open() -> None:
        _close()
        try:
            if callable(on_open):
                on_open()
        except Exception as error:                               # noqa: BLE001
            print(f'[desk] 桌面提醒：打开会话失败 {error!r}')

    open_button.clicked.connect(_open)
    close_button.clicked.connect(_close)

    _TOASTS.append(item)
    _reposition_toasts()
    try:
        card.show()
    except Exception:                                            # noqa: BLE001
        ...
    timeout = int(seconds or payload.get('seconds') or TOAST_MS)
    if timeout > 0:
        try:
            timer = QTimer(card)
            timer.setSingleShot(True)
            timer.timeout.connect(_close)
            timer.start(timeout)
            item['timer'] = timer
        except Exception:                                        # noqa: BLE001
            ...
    return card


# ---------------------------------------------------------------- 入口
def notify_task_done(desk, payload: dict[str, Any]) -> dict[str, Any]:
    """PI 任务完成 → **窗口不在前台**时：桌面卡片 + 任务栏闪烁 ✓

    窗口在前台时什么都不做（应用内的右上角提醒由前端 `desk-pi-notice` 负责 ✓）。

    返回 `{'surface': 'inApp' | 'desktop' | 'skipped', ...}`
    """
    widget = main_window(desk)
    if widget is None:
        return {'surface': 'skipped'}          # 没有 Qt 壳（浏览器 / 测试）✓
    try:
        if window_active(widget):
            return {'surface': 'inApp'}
    except Exception:                                            # noqa: BLE001
        return {'surface': 'inApp'}
    level = str(payload.get('level') or 'done')
    flash_taskbar(widget, times=3, level=level)

    def _open() -> None:
        bring_to_front(widget)
        try:
            session_id = str(payload.get('id') or '')
            if session_id:
                desk.push({'type': 'pi_open_session', 'id': session_id})
        except Exception as error:                               # noqa: BLE001
            print(f'[desk] 桌面提醒：打开会话失败 {error!r}')

    theme = str(getattr(desk, 'theme', 'dark') or 'dark')
    toast = show_desktop_toast(payload, theme=theme, on_open=_open)
    return {'surface': 'desktop', 'toast': bool(toast), 'level': level}


def bring_to_front(widget) -> bool:
    """把 desk 窗口提到前台（最小化则还原 ✓）"""
    if widget is None:
        return False
    try:
        if widget.isMinimized():
            widget.showNormal()
        widget.raise_()
        widget.activateWindow()
        return True
    except Exception:                                            # noqa: BLE001
        return False


# ---------------------------------------------------------------- 价格预警
def play_alert_sound() -> bool:
    """任务栏 / 系统提示音（Windows winsound，失败时退回 Qt beep）✓"""
    try:
        if os.name == 'nt':
            import winsound
            winsound.MessageBeep(0x00000040)      # MB_ICONINFORMATION
            return True
    except Exception:                                        # noqa: BLE001
        ...
    try:
        from PyQt6.QtWidgets import QApplication
        app = QApplication.instance()
        if app is not None:
            app.beep()
            return True
    except Exception:                                        # noqa: BLE001
        ...
    return False


def _dnd_clock_minutes(value: Any, fallback: int) -> int:
    try:
        parts = str(value or '').strip().split(':')
        if len(parts) != 2:
            return fallback
        hours = int(parts[0])
        minutes = int(parts[1])
        if not (0 <= hours <= 23 and 0 <= minutes <= 59):
            return fallback
        return hours * 60 + minutes
    except Exception:                                        # noqa: BLE001
        return fallback


def price_alert_dnd_active(now: float | None = None) -> bool:
    """预警通知是否处于用户配置的免打扰时段（与前端通知中心同一份设置 ✓）"""
    try:
        from . import user_prefs as _prefs
        cfg = (_prefs.settings() or {}).get('quote_heatmap_notify_dnd')
    except Exception:                                        # noqa: BLE001
        return False
    if not isinstance(cfg, dict):
        return False
    enabled = cfg.get('alertEnabled')
    if not (enabled is True or enabled == 1
            or str(enabled).strip().lower() == 'true'):
        return False
    mode = str(cfg.get('mode') or 'window')
    stamp = time.time() if now is None else float(now)
    tm = time.localtime(stamp)
    cur = tm.tm_hour * 60 + tm.tm_min
    if mode == 'all':
        return True
    if mode == 'trading':
        return _market_trading_active(str(cfg.get('market') or 'all'), tm)
    start = _dnd_clock_minutes(cfg.get('start'), 22 * 60)
    end = _dnd_clock_minutes(cfg.get('end'), 8 * 60)
    if start == end:
        return False
    if start < end:
        return start <= cur < end
    return cur >= start or cur < end


_MARKET_HOLIDAYS = {
    market: tuple(sorted(_market_calendar.mmdd_for_year(market)))
    for market in ('CN', 'HK', 'US')
}


def _us_dst_active(date) -> bool:
    import datetime as _dt

    def nth_sunday(month: int, nth: int):
        first = _dt.date(date.year, month, 1)
        offset = (6 - first.weekday()) % 7
        return _dt.date(date.year, month, 1 + offset + 7 * (nth - 1))

    return nth_sunday(3, 2) <= date < nth_sunday(11, 1)


def _market_trading_active(market: str, tm) -> bool:
    import datetime as _dt
    cur = tm.tm_hour * 60 + tm.tm_min
    date = _dt.date(tm.tm_year, tm.tm_mon, tm.tm_mday)
    markets = ['CN', 'HK', 'US'] if market in ('', 'all') else [market]
    for item in markets:
        if item == 'CN':
            if tm.tm_wday <= 4 and not _market_calendar.is_holiday(
                    'CN', date) and (
                    (9 * 60 + 15) <= cur < (11 * 60 + 30)
                    or (13 * 60) <= cur < (15 * 60)):
                return True
        elif item == 'HK':
            half = _market_calendar.is_half_day('HK', date)
            if tm.tm_wday <= 4 and not _market_calendar.is_holiday(
                    'HK', date) and (
                    (9 * 60 + 30) <= cur < (12 * 60)
                    or (not half and (13 * 60) <= cur < (16 * 60))):
                return True
        else:
            dst = _us_dst_active(date)
            open_min = 21 * 60 + 30 if dst else 22 * 60 + 30
            prev = date - _dt.timedelta(days=1)
            prev_dst = _us_dst_active(prev)
            prev_half = _market_calendar.is_half_day('US', prev)
            if prev_dst:
                close_min = 60 if prev_half else 240
            else:
                close_min = 120 if prev_half else 300
            if cur >= open_min:
                if tm.tm_wday <= 4 and not _market_calendar.is_holiday(
                        'US', date):
                    return True
            elif cur < close_min:
                if 1 <= tm.tm_wday <= 5 and not _market_calendar.is_holiday(
                        'US', prev):
                    return True
    return False


def notify_price_alert(desk, payload: dict[str, Any], *,
                       sound: bool = True, desktop: bool = True) -> dict[str, Any]:
    """价格预警：窗口不在前台时弹桌面卡片 + 声音（前台由前端 beep/toast）✓"""
    symbol = str(payload.get('symbol') or '')
    detail = str(payload.get('detail') or '').strip()
    if not symbol:
        return {'surface': 'skipped'}
    widget = main_window(desk)
    active = window_active(widget) if widget is not None else True
    if active:
        return {'surface': 'inApp'}
    if desktop:
        def _open() -> None:
            bring_to_front(widget)
            try:
                pusher = getattr(desk, '_push_alerts', None)
                if callable(pusher):
                    pusher(symbol)
                elif hasattr(desk, '_on_alerts'):
                    desk._on_alerts({'symbol': symbol})
            except Exception:                                # noqa: BLE001
                ...
        show_desktop_toast({
            'title': f'价格预警 · {symbol}',
            'subtitle': str(payload.get('title') or '预警触发'),
            'detail': detail,
            'level': 'warning',
            'id': str(payload.get('id') or symbol),
            'seconds': 9000,
        }, theme=str(getattr(desk, 'theme', 'dark') or 'dark'),
            on_open=_open)
    if sound:
        play_alert_sound()
    return {'surface': 'desktop', 'sound': bool(sound)}
