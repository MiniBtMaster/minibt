# -*- coding: utf-8 -*-
"""图表背景：新增「默认」（固定浅/深）并把原默认改为「跟随系统」✓"""
from __future__ import annotations

import io
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DESK = os.path.join(ROOT, 'jslib', 'src', 'desk')


def _read(*parts: str) -> str:
    return io.open(os.path.join(*parts), encoding='utf-8').read()


def test_chart_view_has_default_and_follow_system_modes():
    src = _read(DESK, 'chart-view.ts')
    assert "mode: 'default' | 'none' | 'solid' | 'gradient'" in src
    assert "mode === 'default' || mode === 'solid' || mode === 'gradient'" in src
    assert "if (bg.mode === 'default')" in src
    assert 'data-desk-theme-setting' in src
    # 石墨深色 / 经典深色 / Nord → 深色；其余（含自定义 / 跟随系统）→ 浅色 ✓
    assert ("clean === 'graphite' || clean === 'dark' || clean === 'nord'"
            in src)
    # 原默认（none）解析仍是跟随应用主题 ✓
    assert "if (bg.mode === 'none')" in src
    assert 'export function chartBackgroundThemeSetting' in src
    assert 'export function defaultChartBackgroundPolarity' in src


def test_all_three_background_pickers_have_default_and_follow_system():
    panel = _read(DESK, 'settings-chart-panel.ts')
    assert '新图表默认背景：默认 / 跟随系统 / 单色 / 渐变' in panel
    assert "{ value: 'default', label: '默认' }" in panel
    assert "{ value: 'none', label: '跟随系统' }" in panel
    assert "{ value: 'solid', label: '单色' }" in panel
    assert "{ value: 'gradient', label: '渐变' }" in panel

    dialog = _read(DESK, 'chart-settings-dialog.ts')
    assert "['default', '默认'], ['none', '跟随系统']" in dialog
    assert "['solid', '单色'], ['gradient', '渐变']" in dialog

    view_dialog = _read(DESK, 'chart-view-dialog.ts')
    assert '<option value="default">默认</option>' in view_dialog
    assert '<option value="none">跟随系统</option>' in view_dialog
    assert '<option value="solid">单色</option>' in view_dialog
    assert '<option value="gradient">双色渐变</option>' in view_dialog
    assert "mode.value === 'none' || mode.value === 'default'" in view_dialog

    # 默认快照仍是 none（界面显示「跟随系统」）✓
    settings = _read(DESK, 'chart-settings.ts')
    assert "background: {...view.background, mode: 'none'}" in settings

    settings_en = _read(DESK, 'i18n', 'settings-dict.ts')
    assert "'新图表默认背景：默认 / 跟随系统 / 单色 / 渐变'" in settings_en
    assert 'Default background for new charts: Default / Follow System / Solid / Gradient' in settings_en
    chart_en = _read(DESK, 'i18n', 'chart-en-base.ts')
    assert '"默认": "Default"' in chart_en
    assert '"跟随系统": "Follow System"' in chart_en


def test_built_assets_carry_default_and_follow_system_background():
    js_dir = os.path.join(ROOT, 'pylightcharts', 'js')
    settings_panels = _read(js_dir, 'desk-settings-panels.js')
    assert '新图表默认背景：默认 / 跟随系统 / 单色 / 渐变' in settings_panels
    chart_settings = _read(js_dir, 'desk-chart-settings.js')
    assert '<option value="default">默认</option>' in chart_settings
    assert '<option value="none">跟随系统</option>' in chart_settings
    chart_core = _read(js_dir, 'desk-chart-core.js')
    assert 'data-desk-theme-setting' in chart_core
    assert '"default"===n.mode' in chart_core or '===n.mode' in chart_core
    chart_en = _read(js_dir, 'desk-chart-en.js')
    assert '"默认":"Default"' in chart_en
    assert '"跟随系统":"Follow System"' in chart_en
