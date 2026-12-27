"""Solarized 暖色主题：代码 / MD 源码 / txt 编辑器背景跟随主题 ✓"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding='utf-8')


def test_editor_bundle_uses_theme_tokens_for_solarized():
    bundle = _read('jslib/src/desk/editor-bundle.ts')
    assert "import { hasThemeOverride, themeMode, themeTokens } from './theme';" in bundle
    assert 'const SOLARIZED_LIGHT = HighlightStyle.define([' in bundle
    assert "const tokens = themeTokens(spec.theme || 'graphite');" in bundle
    assert "const solar = tokens.id === 'solarized-light';" in bundle
    assert 'const editorBg = tokensThemed ? tokens.bg' in bundle
    assert 'const editorGutterBg = tokensThemed ? tokens.panel' in bundle
    assert 'solar ? SOLARIZED_LIGHT' in bundle
    # 搜索面板 / 补全浮层也要跟随主题，不能留白底
    assert "'.cm-panels': {" in bundle
    assert "'.cm-panel.cm-search': {" in bundle
    assert "'.cm-tooltip': {" in bundle
    assert "'.cm-textfield': {" in bundle
    assert "'.cm-button': {" in bundle
    panel = _read('jslib/src/desk/editor-panel.ts')
    assert '.desk-editor-host .cm-editor .cm-gutters {' in panel
    assert '.desk-editor-host .cm-editor .cm-panels {' in panel
    assert '.desk-editor-host .cm-editor .cm-panel.cm-search {' in panel
    assert 'background: var(--desk-panel);' in panel


def test_theme_tokens_solarized_bg():
    theme = _read('jslib/src/desk/theme.ts')
    assert "id: 'solarized-light', label: 'Solarized 暖色', mode: 'light'" in theme
    block = theme.split("'solarized-light': {", 1)[1].split('},', 1)[0]
    assert "bg: '#fdf6e3'" in block
    assert "panel: '#fffaf0'" in block
    assert "text: '#3b3a32'" in block


def test_built_editor_has_solarized_theme():
    built = _read('pylightcharts/js/desk-editor.js')
    for literal in ('#93a1a1', '#fdf6e3', '#859900', 'solarized-light',
                    'cm-panels'):
        assert literal in built, literal
    # 原有浅色 / 深色语法配色保留兼容
    source = _read('jslib/src/desk/editor-bundle.ts')
    assert 'VSCODE_DARK' in source and 'VSCODE_LIGHT' in source
    assert '#DCDCAA' in source and '#569CD6' in source
