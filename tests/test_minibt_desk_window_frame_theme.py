# -*- coding: utf-8 -*-
"""桌面无边框窗口：圆角阴影框（仿微信）+ 窗口最大化切换 + 外观强调色透明度联动 ✓"""
from __future__ import annotations

import io
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DESK = os.path.join(ROOT, 'jslib', 'src', 'desk')


def _read(*parts: str) -> str:
    return io.open(os.path.join(*parts), encoding='utf-8').read()


def test_frameless_window_enables_translucent_background():
    """Qt 顶层窗口必须开透明背景，CSS 外留白区才能显示圆角外阴影 ✓"""
    from PyQt6.QtCore import Qt
    from minibt.desk.app_window import DeskWindow

    class _Page:
        def __init__(self):
            self.bg = None

        def setBackgroundColor(self, color):
            self.bg = color

    class _Web:
        def __init__(self):
            self.flags = 0
            self.attrs = {}
            self.auto_fill = None
            self._page = _Page()

        def windowFlags(self):
            return self.flags

        def setWindowFlags(self, flags):
            self.flags = flags

        def setAttribute(self, attr, on):
            self.attrs[attr] = on

        def setAutoFillBackground(self, on):
            self.auto_fill = on

        def page(self):
            return self._page

    win = DeskWindow.__new__(DeskWindow)
    win.webview = _Web()
    win._apply_frameless()
    assert win._frameless is True
    assert win.webview.flags & Qt.WindowType.FramelessWindowHint
    assert win.webview.attrs.get(Qt.WidgetAttribute.WA_TranslucentBackground) is True
    assert win.webview.auto_fill is False
    assert win.webview.page().bg is not None
    assert win.webview.page().bg.alpha() == 0
    # 子窗口（带 parent）不套用无边框透明窗口（登录框 / 弹窗仍用系统边框）✓
    child = DeskWindow.__new__(DeskWindow)
    child.webview = _Web()
    child._apply_frameless(parent=object())
    assert child.webview.flags == 0


def test_frontend_frame_class_and_maximized_toggle():
    app_ts = _read(DESK, 'app.ts')
    assert "classList.add('desk-frameless')" in app_ts
    assert "classList.toggle('desk-window-maximized', !!maximized)" in app_ts
    assert 'dataset.deskMaximized' in app_ts
    # 窗口状态补丁要真的更新根节点，且按钮存在与否都先切 class ✓
    toggle_pos = app_ts.index("classList.toggle('desk-window-maximized'")
    button_pos = app_ts.index('const button = this.windowMaxButton;',
                              app_ts.index('private _setWindowMaximized'))
    assert toggle_pos < button_pos


def test_css_has_flush_rounded_frame_without_outer_gap():
    css = _read(DESK, 'desk.css')
    assert 'html.desk-frameless .desk-root' in css
    assert 'border-radius: 12px' in css
    assert '--desk-window-border:' in css
    # 浅色主题覆盖边框色，深色用 :root 默认 ✓
    light_start = css.index('body.theme-light {')
    light_block = css[light_start:css.index('}', light_start)]
    assert '--desk-window-border:' in light_block
    # 窗口外不再留 10px 透明阴影区：根容器贴边、无外阴影，界面与边框零间隙 ✓
    root_start = css.index('html.desk-frameless .desk-root')
    root_block = css[root_start:css.index('}', root_start)]
    assert 'inset: 0' in root_block and 'box-shadow: none' in root_block
    assert 'html.desk-frameless .desk-topbar { border-top-left-radius: 11px; border-top-right-radius: 11px; }' in css
    assert '--desk-frame-gap: 10px' not in css
    assert '--desk-frame-gap: 0px' in css
    # 最大化去掉圆角 / 边框，内容铺满 ✓
    max_start = css.index('html.desk-frameless.desk-window-maximized .desk-root')
    max_block = css[max_start:css.index('}', max_start)]
    assert 'inset: 0' in max_block and 'border-radius: 0' in max_block
    assert 'box-shadow: none' in max_block
    # 缩放热区 fixed 定位：贴住窗口边缘 ✓
    assert '.desk-resize-handle { position: fixed;' in css


def test_native_window_corner_mask_matches_css_radius():
    """原生顶层窗口也按 12px 圆角裁剪，避免四角露出直角底层背景 ✓"""
    src = _read(ROOT, 'minibt', 'desk', 'app_window.py')
    assert 'def _apply_window_mask(self)' in src
    assert 'path.addRoundedRect(QRectF(0, 0, width, height), 12.0, 12.0)' in src
    assert 'web.setMask(QRegion(path.toFillPolygon().toPolygon()))' in src
    assert 'web.clearMask()' in src
    assert 'def _install_window_mask_watcher(self)' in src
    assert 'QEvent.Type.Resize' in src and 'QEvent.Type.WindowStateChange' in src
    assert 'self._apply_window_mask()\n        self._emit_window_state()' in src


def test_accent_opacity_drives_soft_background():
    app_ts = _read(DESK, 'app.ts')
    assert '--desk-accent-soft' in app_ts
    assert 'this.accentOpacity * 0.32' in app_ts
    css = _read(DESK, 'desk.css')
    assert '--desk-accent-soft: color-mix' in css
    assert css.count('background: var(--desk-accent-soft);') >= 4
    settings_ts = _read(DESK, 'settings-page.ts')
    assert "onSetting('theme_accent_opacity', 50)" in settings_ts


def test_built_desk_assets_have_frame_and_cache_bust():
    target = os.path.join(ROOT, 'pylightcharts', 'js')
    html = io.open(os.path.join(target, 'desk.html'), encoding='utf-8').read()
    assert 'desk.css?v=' in html and 'desk.js?v=' in html
    css = io.open(os.path.join(target, 'desk.css'), encoding='utf-8').read()
    assert '.desk-frameless' in css
    assert '--desk-accent-soft' in css
    js = io.open(os.path.join(target, 'desk.js'), encoding='utf-8').read()
    assert 'desk-frameless' in js
    assert '--desk-accent-soft' in js
