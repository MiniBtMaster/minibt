# coding: utf-8
"""主题覆盖的**消费端**：CodeMirror 编辑器 + xterm 终端跟着派生色板走 ✓

用户 2026-12-26（C 方案第一批）：以前只有外壳 / 图表 / 表格跟派生，
编辑器和终端写死深浅两套 → 自定义底色下色差明显 ✗
"""
from __future__ import annotations

import io
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _src(rel: str) -> str:
    return io.open(os.path.join(ROOT, rel), encoding='utf-8').read()


def test_editor_follows_derived_tokens_only_when_overridden():
    src = _src('jslib/src/desk/editor-bundle.ts')
    # 覆盖生效 → 走 tokens（solarized 那条老路 + 自定义那条新路）✓
    assert 'hasThemeOverride' in src
    assert 'const custom = hasThemeOverride();' in src
    assert 'const tokensThemed = solar || custom;' in src
    # 写死的深浅色板退到「没覆盖」分支（预设像素级不变 ✓）
    assert "const editorBg = tokensThemed ? tokens.bg" in src
    assert "const editorText = tokensThemed ? tokens.text" in src
    assert "const editorBorder = tokensThemed ? tokens.border" in src
    # 选区 / 匹配用强调色派生（自定义配色时跟外壳一致）✓
    assert 'function accentWash(' in src
    assert 'accentWash(tokens.accent, 0.26)' in src
    # caret + 滚动条也跟着 tokens
    assert 'caretColor: tokensThemed ? tokens.accent : editorText' in src
    assert 'barColor: tokensThemed ? tokens.scrollbar' in src


def test_terminal_uses_tokens_for_everything():
    """xterm 终端本来就是全 tokens 驱动（背景 / 前景 / 16 色 ANSI / 选区）✓"""
    src = _src('jslib/src/desk/terminal-view.ts')
    assert 'themeTokens(' in src
    for needle in ('background: t.terminalBg', 'foreground: t.terminalFg',
                   'cursor: t.terminalCursor', 't.terminalAnsi',
                   'selectionBackground: t.terminalSelection'):
        assert needle in src, needle


def test_editor_panel_passes_polarity_string():
    """编辑器面板传的是 `themeMode(...)`（极性）—— 极性已跟着自定义底色走 ✓"""
    src = _src('jslib/src/desk/editor-panel.ts')
    assert 'setTheme(theme: ' in src
    assert 'themeMode(this.options.theme)' in src


def test_small_pickers_follow_derived_palette():
    """7 个小控件（指标/模板/符号/参数/预警…）以前各写双色板 PALS →
    现在覆盖生效时走 `pickerPalette()`（跟外壳一致），没覆盖时原样 ✓"""
    theme_ts = _src('jslib/src/desk/theme.ts')
    assert 'export function pickerPalette' in theme_ts
    assert 'if (!hasThemeOverride()) return base;' in theme_ts
    files = ['jslib/src/panels/indicator-picker.ts',
             'jslib/src/panels/symbol-search.ts',
             'jslib/src/panels/template-picker.ts',
             'jslib/src/desk/indicator-settings.ts',
             'jslib/src/desk/indicator-group-settings.ts',
             'jslib/src/desk/param-popover.ts',
             'jslib/src/panels/alert-dialog.ts']
    for rel in files:
        src = _src(rel)
        assert 'pickerPalette(' in src, rel
        assert 'PALS[' in src, rel          # 没覆盖时仍用它做兜底


def test_override_state_is_shared_across_bundles():
    """状态挂 globalThis：desk.js 设，desk-editor.js / desk-quote.js 也能读到 ✓"""
    mode = _src('jslib/src/desk/theme-mode.ts')
    assert "const OVERRIDE_SLOT = '__deskThemeOverrideState';" in mode
    assert 'globalThis as unknown as Record<string, unknown>' in mode


def test_canvas_overlays_follow_accent():
    """画布类（吃不到 CSS 变量）：十字线标签 / 图表类型图标 → 覆盖生效时用派生色 ✓"""
    cross = _src('jslib/src/desk/crosshair.ts')
    assert 'hasThemeOverride' in cross
    assert 'const accent = hasThemeOverride() ? themeTokens(theme).accent' in cross
    assert "label(\'#9B7DFF\')" in cross or "label('#9B7DFF')" in cross
    assert "label(dark ? '#2962ff' : '#1a73e8')" in cross
    assert "hasThemeOverride() ? themeTokens(theme).accent : ''" in cross

    icons = _src('jslib/src/desk/chart-type-icons.ts')
    assert 'function iconPalette(' in icons
    assert 'if (!hasThemeOverride()) return base;' in icons
    for key in ('stroke: t.text', 'muted: t.muted', 'up: t.up', 'down: t.down',
                'accent: t.accent'):
        assert key in icons, key


def test_compare_dialog_primary_button_uses_accent_ink():
    """比较商品弹窗主按钮：字色用 `--desk-accent-ink`（强调色上的字自动黑白）✓"""
    src = _src('jslib/src/desk/compare-candle-dialog.ts')
    assert 'var(--desk-accent-ink, #fff)' in src


def test_source_panel_buttons_use_accent():
    """行情源状态面板：每源刷新/重连 + 底部 4 个按钮 → 强调色；文字不透明 ✓"""
    css = _src('jslib/src/desk/desk.css')
    assert '.desk-side-source-actions .desk-book-btn.plain,' in css
    assert '.desk-side-source-foot .desk-book-btn.plain {' in css
    block = css[css.find('.desk-side-source-actions .desk-book-btn.plain,'):]
    head = block[:block.find('}')]
    assert 'color: var(--desk-accent);' in head          # 文字：不透明强调色
    assert 'var(--desk-accent-bg)' not in head           # 文字不许用带透明度的
    assert 'color-mix(in srgb, var(--desk-accent)' in head   # 背景才用透明
    # 必须排在 `.theme-light .desk-book-btn.plain` 之后（否则被灰底盖住）
    assert css.find('.desk-side-source-foot .desk-book-btn.plain {') > \
        css.find('.theme-light .desk-book-btn.plain {')


def test_accent_used_opaque_for_text_never_for_color():
    """主题色用法约定：文字 = 不透明 `--desk-accent`；只有背景才用半透明 ✓"""
    import re
    for rel in ('jslib/src/desk/desk.css', 'jslib/src/desk/desk-pages.css',
                'jslib/src/general/styles.css'):
        # 先把注释剥掉（约定本身的示例文本里会出现 `color: var(--desk-accent-bg)`）
        css = re.sub(r'/\*.*?\*/', '', _src(rel), flags=re.S)
        bad = [m.group(0) for m in re.finditer(
            r'(?<![-a-z])color\s*:\s*[^;{}]*--desk-accent-(bg|wash)[^;{}]*',
            css)]
        assert not bad, (rel, bad[:3])
        bad2 = [m.group(0) for m in re.finditer(
            r'(?<![-a-z])color\s*:[^;{}]*color-mix\([^;{}]*'
            r'var\(--desk-accent\)[^;{}]*transparent[^;{}]*', css)]
        assert not bad2, (rel, bad2[:3])
    # 约定注释留在 desk.css 里（提醒后来者）
    assert '主题色用法约定' in _src('jslib/src/desk/desk.css')


def test_quality_line_text_uses_opaque_accent():
    """数据质量行（侧栏 / 标的资料 / 报价页共用）：文字 = 不透明强调色 ✓"""
    css = _src('jslib/src/desk/desk.css')
    for sel in ('.desk-side-info-quality[class*="kind-"]',
                '.desk-side-source-quality[class*="kind-"]',
                '.desk-data-quality-line[class*="kind-"]'):
        assert sel in css, sel
    block = css[css.find('.desk-data-quality-line[class*="kind-"]'):
                css.find('.desk-data-quality-line[class*="kind-"]') + 120]
    assert 'color: var(--desk-accent);' in block


def test_chart3d_and_lab_follow_derived_colors():
    """3D 散点（画布）+ 热力浮层 tooltip 也跟主题（读 CSS 变量 / 收 muted）✓"""
    css = _src('jslib/src/desk/theme-mode.ts')
    assert 'export function themeCssVar(' in css

    d3 = _src('jslib/src/desk/chart3d.ts')
    assert 'muted?: string;' in d3 and 'text?: string;' in d3
    assert "options.muted || '#8b93a1'" in d3

    lab = _src('jslib/src/desk/strategy-lab-page.ts')
    assert "themeCssVar('--desk-accent'" in lab
    assert "themeCssVar('--desk-up'" in lab
    assert "accent: '#2196f3'" not in lab          # 硬编码已去掉
    assert "accent: '#ef5350'" not in lab

    heat = _src('jslib/src/desk/heat-overlay.ts')
    assert 'var(--desk-panel, rgba(0,0,0,.42))' in heat
    assert 'var(--desk-text, #e6e6e6)' in heat


def test_chart_common_reexports_theme_for_external_chunks():
    """按需 chunk 将 `./theme` external 到 DeskChartCommon → 必须全量再导出 ✓"""
    common = _src('jslib/src/desk/chart-common.ts')
    assert "export * from './theme';" in common
    theme = _src('jslib/src/desk/theme.ts')
    for name in ('pickerPalette', 'themeOptionLabel'):
        assert f'export function {name}' in theme, name
    # 构建产物：DeskChartCommon 必须带 pickerPalette/themeOptionLabel（修复设置弹窗
    # `e.pickerPalette is not a function` ✓）
    core = _src('pylightcharts/js/desk-chart-core.js')
    assert 'pickerPalette' in core and 'themeOptionLabel' in core
    extras = _src('pylightcharts/js/desk-chart-extras.js')
    assert 'pickerPalette' in extras
