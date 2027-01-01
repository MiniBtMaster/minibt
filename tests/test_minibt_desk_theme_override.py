# coding: utf-8
"""主题覆盖（底色 / 对比度 / 强调色）—— Python 侧的落盘 + 白名单 ✓

用户 2026-12-26：照 TalyxTerminal 的「底色 + 强调色 + 对比度」把 desk 的主题
做成可派生的；**5 套内置预设不动**（`app_theme` 白名单也不动），新增两个
设置键作为叠加覆盖：`theme_bg`（#RRGGBB）/ `theme_contrast`（0-100）。
"""
from __future__ import annotations

import pytest

from minibt.desk import user_prefs


@pytest.fixture()
def prefs(tmp_path, monkeypatch):
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'u.json'))
    user_prefs.clear_settings_cache() if hasattr(
        user_prefs, 'clear_settings_cache') else None
    yield
    assert True


def test_theme_override_keys_are_whitelisted():
    for key in ('theme_bg', 'theme_contrast', 'theme_accent',
                'theme_accent_opacity', 'theme_surface_accent',
                'theme_surface_accent_opacity'):
        assert key in user_prefs.SETTING_KEYS, key


def test_theme_override_persists(prefs):
    user_prefs.set_setting('theme_bg', '#F7F4EE')
    user_prefs.set_setting('theme_contrast', 72)
    values = user_prefs.settings()
    assert values.get('theme_bg') == '#F7F4EE'
    assert values.get('theme_contrast') == 72
    # 回读（重新读文件）也还在 ✓
    assert user_prefs.load().get('settings', {}).get('theme_bg') == '#F7F4EE'


def test_theme_override_can_be_reset(prefs):
    """「恢复默认」：底色清空、对比度回到 50 ✓"""
    user_prefs.set_setting('theme_bg', '#101820')
    user_prefs.set_setting('theme_contrast', 20)
    user_prefs.set_setting('theme_bg', '')
    user_prefs.set_setting('theme_contrast', 50)
    values = user_prefs.settings()
    assert values.get('theme_bg') == ''
    assert values.get('theme_contrast') == 50


def test_preset_theme_ids_untouched():
    """5 套内置预设的 id 保持稳定；`custom` 是独立的「自定义」模式 ✓"""
    from minibt.desk.app import Desk

    assert set(Desk.THEME_SETTINGS) == {
        'graphite', 'dark', 'light', 'nord', 'solarized-light', 'system',
        'custom'}


def test_frontend_derivation_guards():
    """前端三条关键链路不许被改坏（旧守卫 + 新的覆盖钩子）✓"""
    import io
    import os

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    app_ts = io.open(os.path.join(root, 'jslib/src/desk/app.ts'),
                     encoding='utf-8').read()
    # 旧守卫（`test_minibt_desk_theme_persist.py` 也断言过）
    assert "this.send('set_theme', { theme: this.theme });" in app_ts
    assert 'window.localStorage.setItem(THEME_KEY, requested);' in app_ts
    # 新的覆盖钩子：applyTheme 前同步、两个新设置键要即时生效 ✓
    assert 'setThemeOverrideState({' in app_ts
    assert "key === 'theme_bg'" in app_ts
    assert "key === 'theme_contrast'" in app_ts
    theme_ts = io.open(os.path.join(root, 'jslib/src/desk/theme.ts'),
                       encoding='utf-8').read()
    assert 'deriveThemeBundle' in theme_ts
    derive_ts = io.open(
        os.path.join(root, 'jslib/src/desk/theme-derive.ts'),
        encoding='utf-8').read()
    assert 'ensureContrast' in derive_ts        # 对比度保底在 ✓
    # 设置页：滑块 + 底色选择器 + 恢复默认
    page_ts = io.open(
        os.path.join(root, 'jslib/src/desk/settings-page.ts'),
        encoding='utf-8').read()
    assert '_bgControl(' in page_ts
    assert '_themeResetButton(' in page_ts
    assert "'theme_contrast'" in page_ts
