# coding: utf-8
"""自定义应用主题 + 强调色表面层（2026-12-31）✓

- 设置数据：`app_theme='custom'`，新增 `theme_surface_accent` /
  `theme_surface_accent_opacity` 落盘白名单；
- 后端 `set_theme` / `desk_theme` / 「我的主题」预设都认 custom + 新字段；
- 前端：仅 custom 时底色覆盖才生效；顶栏与设置页非底色控件用强调色背景；
  非 custom 时设置页的底色 / 强调色 / 强调色透明度控件禁用；
  中英词典同时补齐。
"""
from __future__ import annotations

import io
import json
import os

import pytest

from minibt.desk import theme_presets as presets
from minibt.desk import tools, user_prefs

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DESK = os.path.join(ROOT, 'jslib', 'src', 'desk')


def _read(*parts: str) -> str:
    return io.open(os.path.join(*parts), encoding='utf-8').read()


@pytest.fixture()
def prefs(tmp_path, monkeypatch):
    monkeypatch.setattr(user_prefs, 'PREFS_FILE', str(tmp_path / 'u.json'))
    monkeypatch.setenv('MINIBT_DESK_THEME_PRESETS_FILE',
                       str(tmp_path / 'theme_presets.json'))
    yield


def _desk():
    from minibt.desk.app import Desk
    desk = Desk(offline=True)
    desk.sent = []
    desk.sender = desk.sent.append
    desk._booted = True
    return desk


def test_custom_theme_and_surface_keys_are_supported(prefs):
    from minibt.desk.app import Desk
    assert 'custom' in Desk.THEME_SETTINGS
    for key in ('theme_surface_accent', 'theme_surface_accent_opacity'):
        assert key in user_prefs.SETTING_KEYS, key
    desk = _desk()
    desk._on_set_setting({'key': 'app_theme', 'value': 'custom'})
    assert desk.theme == 'custom'
    assert user_prefs.settings().get('app_theme') == 'custom'
    desk._on_set_setting({'key': 'theme_surface_accent', 'value': '#C6E0C0'})
    desk._on_set_setting({'key': 'theme_surface_accent_opacity', 'value': 40})
    values = user_prefs.settings()
    assert values.get('theme_surface_accent') == '#C6E0C0'
    assert values.get('theme_surface_accent_opacity') == 40


def test_set_theme_accepts_custom_surface_and_reset(prefs):
    desk = _desk()
    desk._on_set_theme({
        'theme': 'custom', 'background': '#55ff00',
        'surface_accent': '#c6e0c0', 'surface_accent_opacity': 60,
    })
    values = user_prefs.settings()
    assert desk.theme == 'custom'
    assert values.get('theme_bg') == '#55FF00'
    assert values.get('theme_surface_accent') == '#C6E0C0'
    assert values.get('theme_surface_accent_opacity') == 60
    desk._on_set_theme({'reset': True})
    values = user_prefs.settings()
    assert values.get('theme_surface_accent') == ''
    assert values.get('theme_surface_accent_opacity') == 100


def test_theme_preset_keeps_custom_surface(prefs):
    desk = _desk()
    desk._on_set_theme({
        'theme': 'custom', 'background': '#55ff00',
        'surface_accent': '#123456', 'surface_accent_opacity': 35,
        'save_as': '亮绿自定义',
    })
    entry = presets.find('亮绿自定义')
    assert entry is not None and entry['theme'] == 'custom'
    assert entry['surface_accent'] == '#123456'
    assert entry['surface_accent_opacity'] == 35
    # 清空后套用预设，自定义字段也跟着回来 ✓
    desk._on_set_theme({'theme': 'light', 'reset': True})
    desk._on_set_theme({'preset': '亮绿自定义'})
    values = user_prefs.settings()
    assert desk.theme == 'custom'
    assert values.get('theme_bg') == '#55FF00'
    assert values.get('theme_surface_accent') == '#123456'
    assert values.get('theme_surface_accent_opacity') == 35


def test_desk_theme_tool_supports_custom_surface(prefs):
    desk = _desk()
    out = json.loads(tools.call('desk_theme', {
        'theme': 'custom', 'background': '#55ff00',
        'surface_accent': '#c6e0c0', 'surface_accent_opacity': 55,
    }, desk))
    assert out['ok'] is True and out['theme'] == 'custom'
    assert out['state']['surface_accent'] == '#C6E0C0'
    assert out['state']['surface_accent_opacity'] == 55
    bad = json.loads(tools.call('desk_theme', {'theme': 'nope'}, desk))
    assert bad['ok'] is False


def test_frontend_custom_theme_gates_background_and_uses_surface_accent():
    app_ts = _read(DESK, 'app.ts')
    assert "const customTheme = setting === 'custom';" in app_ts
    assert 'background: bgOverride' in app_ts
    assert "vars['--desk-surface-accent-bg']" in app_ts
    assert "key === 'theme_surface_accent'" in app_ts
    assert "key === 'theme_surface_accent_opacity'" in app_ts
    theme_mode = _read(DESK, 'theme-mode.ts')
    assert "if (text === 'custom') return 'custom';" in theme_mode
    assert "if (picked === 'custom') return DEFAULT_THEME;" in theme_mode
    theme_ts = _read(DESK, 'theme.ts')
    assert "id: 'custom'" in theme_ts
    page_ts = _read(DESK, 'settings-page.ts')
    assert "const customTheme = currentTheme === 'custom';" in page_ts
    assert 'this._bgControl(String(v.theme_bg' in page_ts
    assert "this._surfaceAccentControl(String(v.theme_surface_accent" in page_ts
    assert "this._slider(0, 100," in page_ts
    assert "onSetting('theme_surface_accent_opacity', 100)" in page_ts
    assert "onSetting('theme_surface_accent', '')" in page_ts
    # 顶栏与设置页非底色控件都吃强调色背景变量 ✓
    css = _read(DESK, 'desk.css')
    topbar_at = css.index('\n.desk-topbar {')
    topbar = css[topbar_at:css.index('}', topbar_at)]
    assert 'var(--desk-surface-accent-bg, var(--desk-panel))' in topbar
    row_at = page_ts.index('.desk-settings-row {')
    row_css = page_ts[row_at:page_ts.index('}', row_at)]
    assert 'var(--desk-surface-accent-bg, var(--desk-panel))' in row_css
    # 中英双译 ✓
    settings_dict = _read(DESK, 'i18n', 'settings-dict.ts')
    ui_i18n = _read(DESK, 'ui-i18n.ts')
    for token in ("'强调色': 'Accent Color'", "'强调色透明度': 'Accent Color Opacity'",
                  "'底色': 'Background Color'", "'自定义': 'Custom'"):
        assert token in settings_dict or token in ui_i18n, token
    assert "'强调色': 'Accent Color'" in settings_dict
    assert "'强调色透明度': 'Accent Color Opacity'" in settings_dict
    assert "'强调色': 'Accent Color'" in ui_i18n
    assert "'强调色透明度': 'Accent Color Opacity'" in ui_i18n


def test_home_non_base_surfaces_use_surface_accent():
    """首页：卡片 / 指数卡 / 数据源 / 快捷入口等非底色控件走强调色表面层 ✓"""
    css = _read(DESK, 'desk.css')

    def block(selector: str) -> str:
        at = css.index(selector + ' {')
        return css[at:css.index('}', at)]

    for selector in (
        '.desk-home-card',
        'body.theme-light .desk-home-card',
        '.desk-home-index',
        'body.theme-light .desk-home-index',
        '.desk-home-source',
        'body.theme-light .desk-home-source',
        '.desk-home-side-account',
        '.desk-home-quick-item',
        'body.theme-light .desk-home-quick-item',
        '.desk-home-quick-item.primary',
    ):
        assert 'var(--desk-surface-accent-bg' in block(selector), selector
    # 侧栏 / 右栏是结构区域：用淡强调色（-soft），避免和内部卡片同色 ✓
    for selector in (
        '.desk-home-side',
        'body.theme-light .desk-home-side',
        '.desk-home-right',
        'body.theme-light .desk-home-right',
    ):
        assert 'var(--desk-surface-accent-bg-soft' in block(selector), selector
    # 底色控制的部分不动（例如主力行情选中项仍用 --desk-bg）✓
    main_item = block('.desk-home-main-item')
    assert 'background: var(--desk-bg)' in main_item
    # 混色公式改为「按透明度混到底色」（不透明）→ 嵌套卡片不二次叠色 ✓
    app_ts = _read(DESK, 'app.ts')
    assert 'function deskMixSurface(' in app_ts
    assert "vars['--desk-surface-accent-bg']" in app_ts
    assert "vars['--desk-surface-accent-bg-soft']" in app_ts
    built_css = _read(ROOT, 'pylightcharts', 'js', 'desk.css')
    assert 'var(--desk-surface-accent-bg, var(--desk-panel))' in built_css
    built_js = _read(ROOT, 'pylightcharts', 'js', 'desk.js')
    assert '--desk-surface-accent-bg-soft' in built_js


def test_quote_page_non_base_surfaces_use_surface_accent():
    """行情报价页：搜索框 / 热力图控件 / 图表视图 / 表头 / 播放条等非底色控件 ✓"""
    css = _read(DESK, 'desk.css')

    def block(selector: str) -> str:
        at = css.index(selector + ' {')
        return css[at:css.index('}', at)]

    for selector in (
        '.desk-quote-page .desk-input',
        '.desk-quote-heatmap-select',
        '.desk-quote-chart-toolbar',
        '.desk-quote-chart-tool-btn',
        '.desk-quote-chart-dropdown',
        '.desk-quote-chart-card',
        '.desk-quote-grid-host .pylc-dg-head',
        '.desk-quote-ticker-host .pylc-ticker',
    ):
        assert 'var(--desk-surface-accent-bg' in block(selector), selector
    # 公共 .desk-input 本体不动（其它页面下一轮再逐个接管）✓
    assert 'background: var(--desk-panel);' in block('.desk-input')
    # 主表格背景走底色（gridBg=bg），不动 ✓
    assert '.desk-quote-grid-host .pylc-dg {' not in css
    quote_ts = _read(DESK, 'quote-page.ts')
    # 页内弹窗（区间规则导入 / 批量删除 / 轻量提示）也吃强调色表面 ✓
    assert quote_ts.count(
        'var(--desk-surface-accent-bg,var(--desk-panel,#161a20))') >= 4
    # 热力图图例背景：自定义时取强调色表面，预设回退原色板 ✓
    assert 'private _surfaceAccentBg(' in quote_ts
    assert 'legendBackground: this._surfaceAccentBg(palette.headerBackground)' in quote_ts


def test_realtime_chart_page_non_base_surfaces_use_surface_accent():
    """实时图表页（看盘）：只通过 .desk-chart-page-realtime 作用域接管非底色表面 ✓"""
    css = _read(DESK, 'desk.css')
    chart_ts = _read(DESK, 'chart-page.ts')
    local_ts = _read(DESK, 'local-chart-page.ts')
    assert "this.element.className = 'desk-chart-page desk-chart-page-realtime';" in chart_ts
    # 本地图表：独立作用域（.desk-chart-page-local），由本地图表页专项测试断言 ✓
    assert "this.element.className = 'desk-chart-page desk-chart-page-local';" in local_ts
    # 基础规则本体不动，覆盖都在实时图表页作用域内 ✓
    at = css.index('.desk-book {')
    assert 'background: var(--desk-panel);' in css[at:css.index('}', at)]
    at = css.index('.desk-dock {')
    assert 'background: var(--desk-panel);' in css[at:css.index('}', at)]
    for selector in (
        '.desk-chart-page-realtime .desk-chart-toolbar',
        '.desk-chart-page-realtime .desk-replay-bar',
        '.desk-chart-page-realtime .desk-chart-bottom',
        '.desk-chart-page-realtime .desk-side-pi-toolbar',
        '.desk-chart-page-realtime .desk-side-rail',
        '.desk-chart-page-realtime .desk-draw-rail',
        '.desk-chart-page-realtime .desk-draw-rail-box',
        '.desk-chart-page-realtime .desk-book-ticks th',
        '.desk-chart-page-realtime .desk-dock-tr.head',
        '.desk-chart-page-realtime .desk-side-symbol-card',
        '.desk-chart-page-realtime .desk-chart-status',
        '.desk-chart-page-realtime .desk-input',
    ):
        assert selector in css, selector
    assert 'var(--desk-surface-accent-bg-soft, var(--desk-panel))' in css
    for selector in (
        '.desk-chart-page-realtime .desk-book',
        '.desk-chart-page-realtime .desk-side-panel',
        '.desk-chart-page-realtime .desk-dock',
    ):
        assert selector in css, selector
    assert '.desk-chart-page-realtime .desk-side-source-row' in css
    assert '.desk-chart-page-realtime .desk-side-symbol-card:hover' in css
    assert '.desk-chart-page-realtime .desk-local-ticket-step:hover' in css


def test_local_chart_page_non_base_surfaces_use_surface_accent():
    """本地图表页：只通过 .desk-chart-page-local 作用域接管非底色表面 ✓"""
    css = _read(DESK, 'desk.css')
    local_ts = _read(DESK, 'local-chart-page.ts')
    assert "this.element.className = 'desk-chart-page desk-chart-page-local';" in local_ts
    for selector in (
        '.desk-chart-page-local .desk-chart-toolbar',
        '.desk-chart-page-local .desk-replay-bar',
        '.desk-chart-page-local .desk-chart-bottom',
        '.desk-chart-page-local .desk-side-pi-toolbar',
        '.desk-chart-page-local .desk-side-rail',
        '.desk-chart-page-local .desk-draw-rail',
        '.desk-chart-page-local .desk-draw-rail-box',
        '.desk-chart-page-local .desk-local-ticket-step',
        '.desk-chart-page-local .desk-book-ticks th',
        '.desk-chart-page-local .desk-dock-tr.head',
        '.desk-chart-page-local .desk-side-symbol-card',
        '.desk-chart-page-local .desk-chart-status',
        '.desk-chart-page-local .desk-input',
        '.desk-chart-page-local .desk-tv-source-head',
    ):
        assert selector in css, selector
    for selector in (
        '.desk-chart-page-local .desk-book',
        '.desk-chart-page-local .desk-side-panel',
        '.desk-chart-page-local .desk-dock',
    ):
        assert selector in css, selector
    assert '.desk-chart-page-local .desk-side-source-row' in css
    assert '.desk-chart-page-local .desk-side-symbol-card:hover' in css
    assert '.desk-chart-page-local .desk-local-ticket-step:hover' in css


def test_tv_page_non_base_surfaces_use_surface_accent():
    """TV 图表页（指标和策略）：作用域 .desk-tv 接管非底色表面，选中态仍用主题色 ✓"""
    css = _read(DESK, 'desk.css')
    pages_css = _read(DESK, 'desk-pages.css')

    def block(text: str, selector: str) -> str:
        at = text.index(selector + ' {')
        return text[at:text.index('}', at)]

    # 页面本体 / 缩略图底 / 语义标签由底色或语义色控制，保持不动 ✓
    assert 'background: var(--desk-bg);' in block(css, '.desk-tv')
    assert 'background: var(--desk-bg);' in block(pages_css, '.desk-tv-card-img')
    assert 'background: var(--desk-up);' in block(pages_css, '.desk-tv-card-tag')
    # 原基础规则仍是 --desk-panel（预设主题外观不变）✓
    assert 'background: var(--desk-panel);' in block(pages_css, '.desk-tv-pill')
    assert 'background: var(--desk-panel);' in block(pages_css, '.desk-tv-card')
    assert 'background: var(--desk-panel);' in block(pages_css, '.desk-tv-page')
    marker = '「指标和策略」TV 图表页：自定义应用主题的强调色表面层'
    at = css.index(marker)
    tail = css[at:]
    for selector in (
        '.desk-tv .desk-tv-pill',
        '.desk-tv .desk-tv-filter select',
        '.desk-tv .desk-tv-search',
        '.desk-tv .desk-tv-btn',
        '.desk-tv .desk-tv-card',
        '.desk-tv .desk-tv-page',
        '.desk-tv .desk-tv-card-img.is-file',
        '.desk-tv .desk-tv-pill.on',
        '.desk-tv .desk-tv-page.on',
    ):
        assert selector in tail, selector
    assert 'var(--desk-surface-accent-bg, var(--desk-panel))' in tail
    assert 'background: var(--desk-accent);' in tail
    # 卡片悬浮操作 / 回到顶部仍用主题色（非 panel 表面）✓
    assert 'background: var(--desk-accent);' in block(css, '.desk-tv-card-use')
    assert 'background: var(--desk-accent-bg);' in block(css, '.desk-tv-top')


def test_pi_page_non_base_surfaces_use_surface_accent():
    """PI 助手页（PI 独立界面）：作用域 .desk-pi-page 接管非底色表面 ✓"""
    css = _read(DESK, 'desk.css')
    pages_css = _read(DESK, 'desk-pages.css')
    editor_ts = _read(DESK, 'editor-panel.ts')

    def block(text: str, selector: str) -> str:
        at = text.index(selector + ' {')
        return text[at:text.index('}', at)]

    # 基底 / 编辑器画布 / 会话正文仍由底色控制 ✓
    assert 'background: var(--desk-bg);' in block(css, '.desk-pi-chat')
    assert 'background: var(--desk-bg);' in block(pages_css, '.desk-pi-welcome')
    assert 'background: var(--desk-bg);' in block(editor_ts, '.desk-editor-tabbar')
    # 原基础规则仍保留 --desk-panel（预设主题不变）✓
    assert 'background: var(--desk-panel);' in block(editor_ts, '.desk-editor-toolbar')
    assert 'background: var(--desk-panel);' in block(pages_css, '.desk-pi-input')
    assert 'background: var(--desk-panel);' in block(pages_css, '.desk-pi-welcome-composer')
    assert 'background: var(--desk-panel);' in block(pages_css, '.desk-pi-queue')
    assert 'background: var(--desk-panel);' in block(pages_css, '.desk-pi-files')
    assert 'background: var(--desk-panel);' in block(css, '.desk-pi-usage-panel')
    marker = 'PI 助手页（PI 独立界面）：自定义应用主题的强调色表面层'
    tail = css[css.index(marker):]
    for selector in (
        '.desk-pi-page .desk-editor-toolbar',
        '.desk-pi-page .desk-editor-host .cm-editor .cm-gutters',
        '.desk-pi-page .desk-editor-host .cm-editor .cm-panels',
        '.desk-pi-page .desk-editor-host .cm-editor .cm-panel.cm-search',
        '.desk-pi-page .desk-editor-symbols',
        '.desk-pi-page .desk-pi-item-btn',
        '.desk-pi-page .desk-pi-input',
        '.desk-pi-page .desk-pi-welcome-composer',
        '.desk-pi-page .desk-pi-code',
        '.desk-pi-page .desk-pi-code-head',
        '.desk-pi-page .desk-pi-files-changed',
        '.desk-pi-page .desk-pi-usage-panel',
        '.desk-pi-page .desk-pi-queue',
        '.desk-pi-page .desk-pi-queue-now',
        '.desk-pi-page .desk-pi-jump',
        '.desk-pi-page .desk-pi-files',
        '.desk-pi-page .desk-pi-cmds',
        '.desk-pi-page .desk-pi-nav-label',
        '.desk-pi-page .desk-editor-symbols',
        '.desk-pi-page .desk-editor-dock',
        '.desk-pi-page .desk-editor-repl',
        '.desk-pi-page .desk-editor-dock-head',
        '.desk-pi-page .desk-editor-console-head',
    ):
        assert selector in tail, selector
    assert 'var(--desk-surface-accent-bg, var(--desk-panel))' in tail
    assert 'var(--desk-surface-accent-bg-soft, var(--desk-panel))' in tail
    # 悬停态在 scoped 规则后显式补回 ✓
    assert '.desk-pi-page .desk-pi-item-btn:hover' in tail
    assert '.desk-pi-page .desk-pi-jump:hover' in tail
    assert 'background: var(--desk-hover);' in tail
    # 公共浮层 / 模态框（模型技能对话框、编辑器气泡与右键菜单）留待浮层阶段 ✓
    assert 'background: var(--desk-panel);' in block(pages_css, '.desk-pi-dialog')
    assert '.desk-pi-page .desk-pi-dialog' not in tail


def test_lab_page_non_base_surfaces_use_surface_accent():
    """策略实验室：作用域 .desk-suite-lab 接管非底色表面，其它套件页不动 ✓"""
    css = _read(DESK, 'desk.css')
    pages_css = _read(DESK, 'desk-pages.css')

    def block(text: str, selector: str) -> str:
        at = text.index(selector + ' {')
        return text[at:text.index('}', at)]

    # 页面本体 / 图表画布 / 表单输入仍由底色控制 ✓
    assert 'background: var(--desk-bg);' in block(pages_css, '.desk-suite-page')
    assert 'background: var(--desk-bg);' in block(css, '.lab-spark')
    assert 'background: var(--desk-bg);' in block(css, '.lab-chart iframe')
    # 原基础规则仍保留原调色变量（预设主题不变）✓
    assert 'background: var(--desk-panel);' in block(pages_css, '.desk-suite-card')
    assert 'background: var(--desk-panel);' in block(pages_css, '.desk-suite-table th')
    assert 'background: var(--desk-panel);' in block(css, '.lab-chart')
    assert 'background: var(--desk-panel);' in block(css, '.lab-factor-chip')
    assert 'background: var(--desk-panel);' in block(css, '.lab-contract-chip')
    marker = '策略实验室（因子 / 过拟合 / 参数扫描）：自定义应用主题的强调色表面层'
    at = css.index(marker)
    next_marker = css.find('自定义应用主题的强调色表面层', at + len(marker))
    tail = css[at:next_marker if next_marker != -1 else len(css)]
    for selector in (
        '.desk-suite-page.desk-suite-lab .desk-suite-card',
        '.desk-suite-page.desk-suite-lab .desk-suite-doc',
        '.desk-suite-page.desk-suite-lab .desk-suite-table th',
        '.desk-suite-page.desk-suite-lab .lab-context',
        '.desk-suite-page.desk-suite-lab .lab-chart',
        '.desk-suite-page.desk-suite-lab .lab-summary-chart',
        '.desk-suite-page.desk-suite-lab .lab-summary-top',
        '.desk-suite-page.desk-suite-lab .lab-factor-chip',
        '.desk-suite-page.desk-suite-lab .lab-contract-chip',
        '.desk-suite-page.desk-suite-lab .lab-downstream-item',
        '.desk-suite-page.desk-suite-lab .lab-downstream-verdict',
        '.desk-suite-page.desk-suite-lab .lab-library-chart',
    ):
        assert selector in tail, selector
    assert 'var(--desk-surface-accent-bg, var(--desk-panel))' in tail
    assert 'var(--desk-panel-2, var(--desk-hover))' in tail
    assert 'var(--desk-surface-accent-bg-soft,' in tail
    # 弹窗 / 等待层 / Toast 属于公共浮层阶段，暂不动 ✓
    assert 'background: var(--desk-panel, #161a20);' in block(css, '.lab-opt-dialog')
    assert '.desk-suite-lab .lab-opt-dialog' not in tail
    # 其它套件页（工作台 / 研究 / 数据 / 运维）不在本次范围 ✓
    for kind in ('workbench', 'research', 'data', 'ops'):
        assert f'.desk-suite-{kind}' not in tail


def test_strategy_lab_page_non_base_surfaces_use_surface_accent():
    """策略回测 / 参数优化页：作用域 .desk-strategy-lab 接管非底色表面 ✓"""
    css = _read(DESK, 'desk.css')
    pages_css = _read(DESK, 'desk-pages.css')

    def block(text: str, selector: str) -> str:
        at = text.index(selector + ' {')
        return text[at:text.index('}', at)]

    # 页面本体 / 内容面板 / 图表 iframe / 3D 画布仍由底色控制 ✓
    assert 'background: var(--desk-bg);' in block(css, '.desk-strategy-lab')
    assert 'background: var(--desk-bg);' in block(pages_css, '.desk-strategy-panel')
    assert 'background: var(--desk-bg);' in block(pages_css, '.desk-strategy-iframe')
    assert 'background: var(--desk-bg);' in block(css, '.desk-opt-3d')
    # 原基础规则仍保留 --desk-panel（预设主题不变）✓
    assert 'background: var(--desk-panel);' in block(pages_css, '.desk-strategy-head')
    assert 'background: var(--desk-panel);' in block(pages_css, '.desk-strategy-tabs')
    assert 'background: var(--desk-panel);' in block(pages_css, '.desk-strategy-metric-card')
    assert 'background: var(--desk-panel);' in block(pages_css, '.desk-strategy-opt-chart')
    assert 'background: var(--desk-panel);' in block(css, '.desk-opt-axisbar')
    marker = '策略回测 / 参数优化页：自定义应用主题的强调色表面层'
    tail = css[css.index(marker):]
    for selector in (
        '.desk-strategy-lab .desk-strategy-head',
        '.desk-strategy-lab .desk-strategy-tabs',
        '.desk-strategy-lab .desk-sl-speed',
        '.desk-strategy-lab .desk-strategy-metric-group',
        '.desk-strategy-lab .desk-strategy-metric-card',
        '.desk-strategy-lab .desk-strategy-equity-wrap',
        '.desk-strategy-lab .desk-strategy-table-wrap',
        '.desk-strategy-lab .desk-strategy-table th',
        '.desk-strategy-lab .desk-strategy-opt-filter',
        '.desk-strategy-lab .desk-strategy-opt-chart',
        '.desk-strategy-lab .desk-strategy-opt-targets',
        '.desk-strategy-lab .desk-opt-axisbar',
        '.desk-strategy-lab .desk-strategy-equity-toggle',
        '.desk-strategy-lab .desk-strategy-equity-toggle:hover',
    ):
        assert selector in tail, selector
    assert 'var(--desk-surface-accent-bg, var(--desk-panel))' in tail
    assert 'background: var(--desk-hover);' in tail
    # 底色控件与主题态保持原样（下拉 / 输入 / 选中页签 / 选中行）✓
    assert 'background: var(--desk-bg);' in block(pages_css, '.desk-strategy-selectors select')
    assert 'background: var(--desk-bg);' in block(css, '.desk-opt-axisbar select')
    assert 'background: var(--desk-accent-bg);' in block(css, '.desk-sl-btn.on')
    assert 'background: rgba(56, 189, 248, .10);' in block(pages_css, '.desk-strategy-table tr.on td')


def test_workbench_page_non_base_surfaces_use_surface_accent():
    """交易工作台：作用域 .desk-suite-workbench 接管卡片 / 表头表面 ✓"""
    css = _read(DESK, 'desk.css')
    pages_css = _read(DESK, 'desk-pages.css')

    def block(text: str, selector: str) -> str:
        at = text.index(selector + ' {')
        return text[at:text.index('}', at)]

    # 页面本体 / 表单输入仍由底色控制 ✓
    assert 'background: var(--desk-bg);' in block(pages_css, '.desk-suite-page')
    assert '.desk-suite-form input[type="text"]' in pages_css
    assert '.desk-suite-form select' in pages_css
    assert 'background: var(--desk-bg); color: var(--desk-text);' in pages_css
    # 原基础规则仍保留 --desk-panel（预设主题不变）✓
    assert 'background: var(--desk-panel);' in block(pages_css, '.desk-suite-card')
    assert 'background: var(--desk-panel);' in block(pages_css, '.desk-suite-table th')
    marker = '交易工作台（WorkbenchPage）：自定义应用主题的强调色表面层'
    at = css.index(marker)
    next_marker = css.find('自定义应用主题的强调色表面层', at + len(marker))
    tail = css[at:next_marker if next_marker != -1 else len(css)]
    for selector in (
        '.desk-suite-page.desk-suite-workbench .desk-suite-card',
        '.desk-suite-page.desk-suite-workbench .desk-suite-table th',
    ):
        assert selector in tail, selector
    assert 'var(--desk-surface-accent-bg, var(--desk-panel))' in tail
    # 底色控件与主题态保持原样（输入 / 下拉 / 主按钮 / 链接 / 悬停行）✓
    assert 'background: var(--desk-accent);' in block(
        css, '.desk-suite-buttons .desk-tool.primary')
    assert 'background: transparent;' in block(pages_css, '.desk-suite-link')
    assert 'background: var(--desk-hover);' in block(pages_css, '.desk-suite-table tbody tr:hover')
    # 其它套件页（研究 / 数据 / 运维）本次仍不动 ✓
    for kind in ('research', 'data', 'ops'):
        assert f'.desk-suite-{kind}' not in tail


def test_research_page_non_base_surfaces_use_surface_accent():
    """策略研究平台：作用域 .desk-suite-research 接管卡片 / 表头表面 ✓"""
    css = _read(DESK, 'desk.css')
    pages_css = _read(DESK, 'desk-pages.css')

    def block(text: str, selector: str) -> str:
        at = text.index(selector + ' {')
        return text[at:text.index('}', at)]

    # 页面本体 / 表单输入 / 热力图下拉仍由底色控制 ✓
    assert 'background: var(--desk-bg);' in block(pages_css, '.desk-suite-page')
    assert '.desk-suite-form input[type="text"]' in pages_css
    assert 'background: var(--desk-bg);' in block(pages_css, '.desk-suite-inline-select')
    # 原基础规则仍保留 --desk-panel（预设主题不变）✓
    assert 'background: var(--desk-panel);' in block(pages_css, '.desk-suite-card')
    assert 'background: var(--desk-panel);' in block(pages_css, '.desk-suite-table th')
    marker = '策略研究平台（ResearchPage）：自定义应用主题的强调色表面层'
    at = css.index(marker)
    next_marker = css.find('自定义应用主题的强调色表面层', at + len(marker))
    tail = css[at:next_marker if next_marker != -1 else len(css)]
    for selector in (
        '.desk-suite-page.desk-suite-research .desk-suite-card',
        '.desk-suite-page.desk-suite-research .desk-suite-table th',
    ):
        assert selector in tail, selector
    assert 'var(--desk-surface-accent-bg, var(--desk-panel))' in tail
    # 底色控件与主题态保持原样（主按钮 / 链接 / 悬停行）✓
    assert 'background: var(--desk-accent);' in block(
        css, '.desk-suite-buttons .desk-tool.primary')
    assert 'background: transparent;' in block(pages_css, '.desk-suite-link')
    assert 'background: var(--desk-hover);' in block(pages_css, '.desk-suite-table tbody tr:hover')
    # 其它套件页（数据 / 运维）本次仍不动 ✓
    for kind in ('data', 'ops'):
        assert f'.desk-suite-{kind}' not in tail


def test_data_page_non_base_surfaces_use_surface_accent():
    """数据管理：作用域 .desk-suite-data 接管页签栏 / 卡片 / 表头表面 ✓"""
    css = _read(DESK, 'desk.css')
    pages_css = _read(DESK, 'desk-pages.css')

    def block(text: str, selector: str) -> str:
        at = text.index(selector + ' {')
        return text[at:text.index('}', at)]

    # 页面本体 / 表单输入 / SQL 文本框仍由底色控制 ✓
    assert 'background: var(--desk-bg);' in block(pages_css, '.desk-suite-page')
    assert 'background: var(--desk-bg); color: var(--desk-text);' in pages_css
    assert '.desk-suite-sql' in pages_css
    # 原基础规则仍保留 --desk-panel（预设主题不变）✓
    assert 'background: var(--desk-panel);' in block(pages_css, '.desk-suite-tabs')
    assert 'background: var(--desk-panel);' in block(pages_css, '.desk-suite-card')
    assert 'background: var(--desk-panel);' in block(pages_css, '.desk-suite-table th')
    marker = '数据管理（DataPage）：自定义应用主题的强调色表面层'
    at = css.index(marker)
    next_marker = css.find('自定义应用主题的强调色表面层', at + len(marker))
    tail = css[at:next_marker if next_marker != -1 else len(css)]
    for selector in (
        '.desk-suite-page.desk-suite-data .desk-suite-tabs',
        '.desk-suite-page.desk-suite-data .desk-suite-card',
        '.desk-suite-page.desk-suite-data .desk-suite-table th',
    ):
        assert selector in tail, selector
    assert 'var(--desk-surface-accent-bg, var(--desk-panel))' in tail
    # 底色控件与主题态保持原样（选中页签 / 悬停页签 / 主按钮 / 链接 / 悬停行）✓
    assert 'background: color-mix(in srgb, var(--desk-accent) 16%, transparent);' in block(
        pages_css, '.desk-suite-tab.on')
    assert 'background: var(--desk-hover); color: var(--desk-text);' in pages_css
    assert 'background: var(--desk-accent);' in block(
        css, '.desk-suite-buttons .desk-tool.primary')
    assert 'background: transparent;' in block(pages_css, '.desk-suite-link')
    assert 'background: var(--desk-hover);' in block(pages_css, '.desk-suite-table tbody tr:hover')
    # 其它套件页（运维）本次仍不动 ✓
    assert '.desk-suite-ops' not in tail


def test_ops_page_non_base_surfaces_use_surface_accent():
    """平台 / 运维：作用域 .desk-suite-ops 接管卡片 / 表头 / Token 展示框 ✓"""
    css = _read(DESK, 'desk.css')
    pages_css = _read(DESK, 'desk-pages.css')

    def block(text: str, selector: str) -> str:
        at = text.index(selector + ' {')
        return text[at:text.index('}', at)]

    # 页面本体 / 表单输入 / 下拉仍由底色控制 ✓
    assert 'background: var(--desk-bg);' in block(pages_css, '.desk-suite-page')
    assert 'background: var(--desk-bg); color: var(--desk-text);' in pages_css
    # 原基础规则仍保留 --desk-panel（预设主题不变）✓
    assert 'background: var(--desk-panel);' in block(pages_css, '.desk-suite-card')
    assert 'background: var(--desk-panel);' in block(pages_css, '.desk-suite-table th')
    assert 'background: var(--desk-panel);' in block(pages_css, '.desk-suite-token')
    marker = '平台 / 运维（OpsPage）：自定义应用主题的强调色表面层'
    at = css.index(marker)
    next_marker = css.find('自定义应用主题的强调色表面层', at + len(marker))
    tail = css[at:next_marker if next_marker != -1 else len(css)]
    for selector in (
        '.desk-suite-page.desk-suite-ops .desk-suite-card',
        '.desk-suite-page.desk-suite-ops .desk-suite-table th',
        '.desk-suite-page.desk-suite-ops .desk-suite-token',
    ):
        assert selector in tail, selector
    assert 'var(--desk-surface-accent-bg, var(--desk-panel))' in tail
    # 底色控件与主题态保持原样（主按钮 / 危险按钮 / 链接 / 悬停行 / Token 边框）✓
    assert 'background: var(--desk-accent);' in block(
        css, '.desk-suite-buttons .desk-tool.primary')
    assert 'background: transparent;' in block(pages_css, '.desk-suite-link')
    assert 'background: var(--desk-hover);' in block(pages_css, '.desk-suite-table tbody tr:hover')
    assert 'border: 1px solid var(--desk-accent);' in block(pages_css, '.desk-suite-token')
    # 告警中心 / 定时任务等独立页面本次不动 ✓
    for kind in ('alertlog', 'schedule'):
        assert f'.desk-suite-{kind}' not in tail


def test_alertlog_page_non_base_surfaces_use_surface_accent():
    """告警中心：作用域 .desk-suite-alertlog 接管主卡片表面 ✓"""
    css = _read(DESK, 'desk.css')
    pages_css = _read(DESK, 'desk-pages.css')

    def block(text: str, selector: str) -> str:
        at = text.index(selector + ' {')
        return text[at:text.index('}', at)]

    # 页面本体 / 筛选输入框仍由底色控制 ✓
    assert 'background: var(--desk-bg);' in block(pages_css, '.desk-suite-page')
    assert 'background: var(--desk-bg); color: var(--desk-text);' in pages_css
    # 原基础规则仍保留 --desk-panel（预设主题不变）✓
    assert 'background: var(--desk-panel);' in block(pages_css, '.desk-suite-card')
    marker = '告警中心（AlertLogPage）：自定义应用主题的强调色表面层'
    at = css.index(marker)
    next_marker = css.find('自定义应用主题的强调色表面层', at + len(marker))
    tail = css[at:next_marker if next_marker != -1 else len(css)]
    assert '.desk-suite-page.desk-suite-alertlog .desk-suite-card' in tail
    assert 'var(--desk-surface-accent-bg, var(--desk-panel))' in tail
    # 底色控件与主题态保持原样（主按钮 / 时间轴行悬停 / 等级色条）✓
    assert 'background: var(--desk-accent);' in block(
        css, '.desk-suite-buttons .desk-tool.primary')
    assert 'background: var(--desk-hover);' in block(
        css, '.desk-log-row[data-log-row-symbol]:hover')
    assert 'background: #d9534f;' in block(css, '.desk-log-bar .seg.error')
    # 定时任务等独立页面本次不动 ✓
    assert '.desk-suite-schedule' not in tail


def test_schedule_page_non_base_surfaces_use_surface_accent():
    """定时任务：作用域 .desk-suite-schedule 接管卡片 / 表头 / 说明与输出块 ✓"""
    css = _read(DESK, 'desk.css')
    pages_css = _read(DESK, 'desk-pages.css')

    def block(text: str, selector: str) -> str:
        at = text.index(selector + ' {')
        return text[at:text.index('}', at)]

    # 页面本体 / 表单输入仍由底色控制 ✓
    assert 'background: var(--desk-bg);' in block(pages_css, '.desk-suite-page')
    assert 'background: var(--desk-bg); color: var(--desk-text);' in pages_css
    # 原基础规则仍保留 --desk-panel / panel-2（预设主题不变）✓
    assert 'background: var(--desk-panel);' in block(pages_css, '.desk-suite-card')
    assert 'background: var(--desk-panel);' in block(pages_css, '.desk-suite-table th')
    doc_at = pages_css.index('\n.desk-suite-doc {')
    doc_block = pages_css[doc_at:pages_css.index('}', doc_at)]
    assert 'background: var(--desk-panel-2, var(--desk-hover));' in doc_block
    assert 'background: var(--desk-panel-2, var(--desk-hover));' in block(
        pages_css, '.desk-suite-output')
    marker = '定时任务（SchedulePage）：自定义应用主题的强调色表面层'
    at = css.index(marker)
    next_marker = css.find('自定义应用主题的强调色表面层', at + len(marker))
    tail = css[at:next_marker if next_marker != -1 else len(css)]
    for selector in (
        '.desk-suite-page.desk-suite-schedule .desk-suite-card',
        '.desk-suite-page.desk-suite-schedule .desk-suite-table th',
        '.desk-suite-page.desk-suite-schedule .desk-suite-doc',
        '.desk-suite-page.desk-suite-schedule .desk-suite-output',
    ):
        assert selector in tail, selector
    assert 'var(--desk-surface-accent-bg, var(--desk-panel))' in tail
    assert 'var(--desk-panel-2, var(--desk-hover))' in tail
    # 底色控件与主题态保持原样（主按钮 / 链接 / 悬停行）✓
    assert 'background: var(--desk-accent);' in block(
        css, '.desk-suite-buttons .desk-tool.primary')
    assert 'background: transparent;' in block(pages_css, '.desk-suite-link')
    assert 'background: var(--desk-hover);' in block(pages_css, '.desk-suite-table tbody tr:hover')
    # 帮助浮层属于公共浮层阶段，本次不动 ✓
    assert '.desk-suite-page.desk-suite-schedule .desk-suite-help' not in tail


def test_screener_page_non_base_surfaces_use_surface_accent():
    """条件选股：作用域 .desk-suite-screener 接管卡片 / 表头表面 ✓"""
    css = _read(DESK, 'desk.css')
    pages_css = _read(DESK, 'desk-pages.css')

    def block(text: str, selector: str) -> str:
        at = text.index(selector + ' {')
        return text[at:text.index('}', at)]

    # 页面本体 / 条件输入 / 公式文本框仍由底色控制 ✓
    assert 'background: var(--desk-bg);' in block(pages_css, '.desk-suite-page')
    assert 'background: var(--desk-bg); color: var(--desk-text);' in pages_css
    assert 'background: var(--desk-bg);' in block(
        pages_css, '.desk-screener-cond input, .desk-screener-cond select')
    # 原基础规则仍保留 --desk-panel（预设主题不变）✓
    assert 'background: var(--desk-panel);' in block(pages_css, '.desk-suite-card')
    assert 'background: var(--desk-panel);' in block(pages_css, '.desk-suite-table th')
    marker = '条件选股（ScreenerPage）：自定义应用主题的强调色表面层'
    at = css.index(marker)
    next_marker = css.find('自定义应用主题的强调色表面层', at + len(marker))
    tail = css[at:next_marker if next_marker != -1 else len(css)]
    for selector in (
        '.desk-suite-page.desk-suite-screener .desk-suite-card',
        '.desk-suite-page.desk-suite-screener .desk-suite-table th',
    ):
        assert selector in tail, selector
    assert 'var(--desk-surface-accent-bg, var(--desk-panel))' in tail
    # 底色控件与主题态保持原样（主按钮 / 排序表头主题色 / 行悬停）✓
    assert 'background: var(--desk-accent);' in block(
        css, '.desk-suite-buttons .desk-tool.primary')
    assert 'background: var(--desk-hover);' in block(
        pages_css, '.desk-screener-table tbody tr[data-symbol]:hover')
    assert 'background: var(--desk-hover);' in block(pages_css, '.desk-suite-table tbody tr:hover')


def test_info_page_non_base_surfaces_use_surface_accent():
    """资讯中心：作用域 .desk-info 接管顶栏 / 筛选条 / 指标卡 / 信息块 ✓"""
    css = _read(DESK, 'desk.css')

    def block(selector: str) -> str:
        at = css.index(selector + ' {')
        return css[at:css.index('}', at)]

    # 页面本体 / 搜索框 / 筛选输入 / 标的下拉仍由底色控制 ✓
    assert 'background: var(--desk-bg);' in block('.desk-info')
    assert 'background: var(--desk-bg); color: var(--desk-text);' in block('.desk-info-search')
    assert 'background: var(--desk-bg);' in block(
        '.desk-info-filters select, .desk-info-filters input')
    assert 'background: var(--desk-bg); color: var(--desk-text);' in block('.desk-info-select')
    # 原基础规则仍保留 --desk-panel（预设主题不变）✓
    for selector in ('.desk-info-head', '.desk-info-filters', '.desk-info-source-pop',
                     '.desk-info-macro', '.desk-info-block, .desk-symbol-block'):
        assert 'background: var(--desk-panel);' in block(selector), selector
    marker = '资讯中心（InfoPage）：自定义应用主题的强调色表面层'
    at = css.index(marker)
    next_marker = css.find('自定义应用主题的强调色表面层', at + len(marker))
    tail = css[at:next_marker if next_marker != -1 else len(css)]
    for selector in (
        '.desk-info .desk-info-head',
        '.desk-info .desk-info-filters',
        '.desk-info .desk-info-source-pop',
        '.desk-info .desk-info-macro',
        '.desk-info .desk-info-block',
    ):
        assert selector in tail, selector
    assert 'var(--desk-surface-accent-bg, var(--desk-panel))' in tail
    # 底色控件与主题态保持原样（页签 / 按钮 / 行悬停 / 选中 chip / 来源摘要）✓
    assert 'background: var(--desk-hover); color: var(--desk-text);' in block('.desk-info-tab:hover')
    assert 'background: var(--desk-hover);' in block('.desk-info-btn:hover')
    assert 'background: var(--desk-hover);' in block('.desk-info-row:hover')
    assert 'background: var(--desk-accent);' in block('.desk-info-chip.on')
    assert 'background: transparent;' in block('.desk-info-source-pick > summary')


def test_symbol_info_page_non_base_surfaces_use_surface_accent():
    """标的资讯：CSS 作用域 + 内嵌面板主题都跟随强调色表面 ✓"""
    css = _read(DESK, 'desk.css')
    symbol_ts = _read(DESK, 'symbol-info.ts')

    def block(selector: str) -> str:
        at = css.index(selector + ' {')
        return css[at:css.index('}', at)]

    # 页面本体 / 下拉 / 搜索 / 按钮仍由底色控制 ✓
    assert 'background: var(--desk-bg);' in block('.desk-symbol-info')
    assert 'background: var(--desk-bg); color: var(--desk-text);' in block(
        '.desk-symbol-select, .desk-symbol-search')
    assert 'background: transparent;' in block('.desk-symbol-btn')
    # 原基础规则仍保留 --desk-panel（预设主题不变）✓
    for selector in ('.desk-symbol-head', '.desk-event-detail'):
        assert 'background: var(--desk-panel);' in block(selector), selector
    assert 'background: var(--desk-panel);' in block(
        '.desk-info-block, .desk-symbol-block')
    marker = '标的资讯（SymbolInfoPage）：自定义应用主题的强调色表面层'
    at = css.index(marker)
    next_marker = css.find('自定义应用主题的强调色表面层', at + len(marker))
    tail = css[at:next_marker if next_marker != -1 else len(css)]
    for selector in (
        '.desk-symbol-info .desk-symbol-head',
        'body .desk-symbol-info .desk-symbol-block',
        '.desk-symbol-info .desk-event-detail',
    ):
        assert selector in tail, selector
    assert 'var(--desk-surface-accent-bg, var(--desk-panel))' in tail
    # 内嵌 QuoteHeader / DataGrid / TechnicalAnalysis / NewsFeed 读强调色表面 ✓
    assert 'private _surfaceAccentBg(fallback: string): string' in symbol_ts
    assert "getPropertyValue('--desk-surface-accent-bg')" in symbol_ts
    assert 'const surfacePanel = this._surfaceAccentBg(tokens.panel);' in symbol_ts
    assert 'const surfaceHeader = this._surfaceAccentBg(tokens.gridHeaderBg);' in symbol_ts
    assert "this._surfaceAccentBg('#ffffff')" in symbol_ts
    assert "this._surfaceAccentBg('#161a20')" in symbol_ts
    assert "this._surfaceAccentBg('#1e222d')" in symbol_ts
    # 预设主题 fallback 色值不变 ✓
    assert "tokens.gridHeaderBg" in symbol_ts
    assert "positive: '#d03050', negative: '#089981'" in symbol_ts
    # 公共式的技术分析设置对话框本次不动 ✓
    assert '.desk-symbol-info .desk-symbol-dialog' not in tail


def test_log_page_non_base_surfaces_use_surface_accent():
    """运行日志：作用域 .desk-logpage 工具条使用强调色表面 ✓"""
    css = _read(DESK, 'desk.css')
    log_ts = _read(DESK, 'log-page.ts')

    # 页面本体 / 过滤输入 / 按钮仍由底色控制 ✓
    assert 'background: var(--desk-bg); color: var(--desk-text);' in log_ts
    assert '.desk-logpage-bar input {' in log_ts
    assert 'background: var(--desk-bg); color: var(--desk-text); font-size: 12px;' in log_ts
    assert 'border: 1px solid var(--desk-border); background: var(--desk-bg);' in log_ts
    # 原基础规则仍保留 --desk-panel（预设主题不变）✓
    assert '.desk-logpage-bar {' in log_ts
    assert 'background: var(--desk-panel);' in log_ts
    marker = '运行日志（LogPage）：自定义应用主题的强调色表面层'
    at = css.index(marker)
    next_marker = css.find('自定义应用主题的强调色表面层', at + len(marker))
    tail = css[at:next_marker if next_marker != -1 else len(css)]
    assert '.desk-logpage .desk-logpage-bar' in tail
    assert 'var(--desk-surface-accent-bg, var(--desk-panel))' in tail
    # 悬停 / 日志级别颜色保持原样 ✓
    assert '.desk-logpage-bar button:hover { background: var(--desk-hover); }' in log_ts
    assert '.desk-logpage-line' not in tail


def test_workspace_page_non_base_surfaces_use_surface_accent():
    """工作区：作用域 .desk-workspace-page 接管布局 / 图表行卡片并恢复悬停 ✓"""
    css = _read(DESK, 'desk.css')

    def block(selector: str) -> str:
        at = css.index(selector + ' {')
        return css[at:css.index('}', at)]

    # 页面本体仍由底色控制；空状态 / 主按钮不变 ✓
    assert 'background: var(--desk-bg);' in block(
        '.desk-workspace-page,\n.desk-replay-lab,\n.desk-alert-center')
    assert 'background: var(--desk-accent);' in block(
        '.desk-suite-buttons .desk-tool.primary')
    # 原基础规则仍保留 --desk-panel（预设主题不变）✓
    assert 'background: var(--desk-panel);' in block('.desk-workspace-row')
    assert 'background: var(--desk-hover);' in block('.desk-workspace-row:hover')
    marker = '工作区（WorkspacePage）：自定义应用主题的强调色表面层'
    at = css.index(marker)
    next_marker = css.find('自定义应用主题的强调色表面层', at + len(marker))
    tail = css[at:next_marker if next_marker != -1 else len(css)]
    assert '.desk-workspace-page .desk-workspace-row' in tail
    assert '.desk-workspace-page .desk-workspace-row:hover' in tail
    assert 'var(--desk-surface-accent-bg, var(--desk-panel))' in tail
    assert 'background: var(--desk-hover);' in tail
    # 回放实验室 / 预警中心等其它页面本次不动 ✓
    for other in ('.desk-replay-lab-card', '.desk-alert-center'):
        assert other not in tail


def test_replay_lab_page_non_base_surfaces_use_surface_accent():
    """回放实验室：作用域 .desk-replay-lab 接管说明卡片 ✓"""
    css = _read(DESK, 'desk.css')

    def block(selector: str) -> str:
        at = css.index(selector + ' {')
        return css[at:css.index('}', at)]

    # 页面本体仍由底色控制；主按钮 / 普通按钮不变 ✓
    assert 'background: var(--desk-bg);' in block(
        '.desk-workspace-page,\n.desk-replay-lab,\n.desk-alert-center')
    assert 'background: var(--desk-accent);' in block(
        '.desk-suite-buttons .desk-tool.primary')
    # 原基础规则仍保留 --desk-panel（预设主题不变）✓
    assert 'background: var(--desk-panel);' in block('.desk-replay-lab-card')
    marker = '回放实验室（ReplayLabPage）：自定义应用主题的强调色表面层'
    at = css.index(marker)
    next_marker = css.find('自定义应用主题的强调色表面层', at + len(marker))
    tail = css[at:next_marker if next_marker != -1 else len(css)]
    assert '.desk-replay-lab .desk-replay-lab-card' in tail
    assert 'var(--desk-surface-accent-bg, var(--desk-panel))' in tail
    # 预警中心本次不动 ✓
    assert '.desk-alert-center' not in tail
    assert '.desk-alert-row' not in tail


def test_alert_center_page_non_base_surfaces_use_surface_accent():
    """预警中心：作用域 .desk-alert-center 接管预警行与面板色输入控件 ✓"""
    css = _read(DESK, 'desk.css')

    def block(selector: str) -> str:
        at = css.index(selector + ' {')
        return css[at:css.index('}', at)]

    # 页面本体仍由底色控制 ✓
    assert 'background: var(--desk-bg);' in block(
        '.desk-workspace-page,\n.desk-replay-lab,\n.desk-alert-center')
    # 原基础规则仍保留 --desk-panel（预设主题不变）✓
    assert 'background: var(--desk-panel);' in block('.desk-alert-row')
    assert 'background: var(--desk-panel); color: var(--desk-text);' in block(
        '.desk-alert-adv input, .desk-alert-adv select')
    assert 'background: var(--desk-panel); color: var(--desk-text);' in block(
        '.desk-alert-edit input, .desk-alert-edit select')
    marker = '预警中心（AlertCenterPage）：自定义应用主题的强调色表面层'
    at = css.index(marker)
    next_marker = css.find('自定义应用主题的强调色表面层', at + len(marker))
    tail = css[at:next_marker if next_marker != -1 else len(css)]
    for selector in (
        '.desk-alert-center .desk-alert-row',
        '.desk-alert-center .desk-alert-adv input',
        '.desk-alert-center .desk-alert-adv select',
        '.desk-alert-center .desk-alert-edit input',
        '.desk-alert-center .desk-alert-edit select',
    ):
        assert selector in tail, selector
    assert 'var(--desk-surface-accent-bg, var(--desk-panel))' in tail
    # 选中筛选按钮 / 合约链接 / 聚焦边框 / 普通按钮保持原样 ✓
    assert 'background: var(--desk-accent); border-color: var(--desk-accent);' in block(
        '.desk-alert-filters .desk-tool.on')
    assert 'background: transparent; color: var(--desk-accent);' in block(
        '.desk-alert-symbol')
    assert 'border-color: var(--desk-accent);' in block(
        '.desk-alert-adv input:focus, .desk-alert-adv select:focus')
    # 公共的预警编辑对话框本次不动 ✓
    assert '.desk-alert-dialog' not in tail


def test_module_page_non_base_surfaces_use_surface_accent():
    """模块面板：作用域 .desk-module-page 接管标题栏 / 面板色控件 / 结果与代码块 ✓"""
    css = _read(DESK, 'desk.css')

    def block(selector: str) -> str:
        at = css.index(selector + ' {')
        return css[at:css.index('}', at)]

    # 页面本体仍由底色控制；行内 code / 链接保持原样 ✓
    assert 'background: var(--desk-bg);' in block('.desk-module-page')
    assert 'background: var(--desk-hover);' in block('.desk-module-markdown code')
    assert 'color: var(--desk-accent);' in block('.desk-module-markdown a.desk-module-link')
    # 原基础规则仍保留 --desk-panel（预设主题不变）✓
    for selector in (
        '.desk-module-page-head',
        '.desk-module-form-input',
        '.desk-module-result',
        '.desk-module-markdown pre.desk-module-code',
    ):
        assert 'background: var(--desk-panel);' in block(selector), selector
    marker = '模块面板（ModulePanelPage）：自定义应用主题的强调色表面层'
    at = css.index(marker)
    next_marker = css.find('自定义应用主题的强调色表面层', at + len(marker))
    tail = css[at:next_marker if next_marker != -1 else len(css)]
    for selector in (
        '.desk-module-page .desk-module-page-head',
        '.desk-module-page .desk-module-form-input',
        '.desk-module-page .desk-module-result',
        '.desk-module-page .desk-module-markdown pre.desk-module-code',
    ):
        assert selector in tail, selector
    assert 'var(--desk-surface-accent-bg, var(--desk-panel))' in tail
    # 模块管理对话框 / 侧栏模块面板本次不动 ✓
    assert '.desk-module-manager' not in tail
    assert '.desk-module-panel' not in tail


def test_web_page_non_base_surfaces_use_surface_accent():
    """网页页签：作用域 .desk-web-page 接管顶部工具条 ✓"""
    css = _read(DESK, 'desk.css')

    def block(selector: str) -> str:
        at = css.index(selector + ' {')
        return css[at:css.index('}', at)]

    # 页面本体仍由底色控制；iframe 白底与按钮保持原样 ✓
    assert 'background: var(--desk-bg);' in block('.desk-web-page')
    assert 'background: #fff;' in block('.desk-web-frame')
    assert 'background: rgba(255, 255, 255, .025); color: var(--desk-text);' in block(
        '.desk-btn')
    # 原基础规则仍保留 --desk-panel（预设主题不变）✓
    assert 'background: var(--desk-panel);' in block('.desk-web-bar')
    marker = '网页页签（Web tab）：自定义应用主题的强调色表面层'
    at = css.index(marker)
    next_marker = css.find('自定义应用主题的强调色表面层', at + len(marker))
    tail = css[at:next_marker if next_marker != -1 else len(css)]
    assert '.desk-web-page .desk-web-bar' in tail
    assert 'var(--desk-surface-accent-bg, var(--desk-panel))' in tail
    assert '.desk-web-frame' not in tail
    assert '.desk-web-body' not in tail


def test_common_overlay_batch1_uses_surface_accent():
    """公共浮层第一批：通用菜单 / 指标目录 / 通用弹窗使用强调色表面 ✓"""
    css = _read(DESK, 'desk.css')

    def block(selector: str) -> str:
        at = css.index(selector + ' {')
        return css[at:css.index('}', at)]

    # 原基础规则仍保留 --desk-panel（预设主题不变）✓
    for selector in ('.desk-menu', '.desk-ind-menu', '.desk-ind-group', '.desk-modal'):
        assert 'background: var(--desk-panel);' in block(selector), selector
    marker = '公共浮层第一批：通用菜单 / 指标目录 / 通用弹窗'
    at = css.index(marker)
    next_marker = css.find(
        '/* ==========================================================================', at + len(marker))
    tail = css[at:next_marker if next_marker != -1 else len(css)]
    for selector in ('.desk-menu,', '.desk-ind-menu,', '.desk-ind-menu .desk-ind-group,', '.desk-modal'):
        assert selector in tail, selector
    assert 'var(--desk-surface-accent-bg, var(--desk-panel))' in tail
    # 悬停 / 输入框 / 遮罩保持原样 ✓
    assert 'background: var(--desk-hover);' in block('.desk-menu-item:hover')
    assert 'background: var(--desk-hover);' in block('.desk-ind-item:hover')
    assert 'background: var(--desk-bg);' in block('.desk-modify input')
    assert 'background: rgba(0, 0, 0, .45);' in block('.desk-modal-overlay')
    # 第二批浮层（Toast / 命令面板等）本次不动 ✓
    assert '.desk-toast' not in tail
    assert '.desk-palette' not in tail


def test_common_overlay_batch2_uses_surface_accent():
    """公共浮层第二批：Toast / 命令面板使用强调色表面 ✓"""
    css = _read(DESK, 'desk.css')

    def block(selector: str) -> str:
        at = css.index(selector + ' {')
        return css[at:css.index('}', at)]

    # 原基础规则仍保留 --desk-panel（预设主题不变）✓
    for selector in ('.desk-toast', '.desk-palette-box'):
        assert 'background: var(--desk-panel);' in block(selector), selector
    marker = '公共浮层第二批：Toast 提示 / 全局命令面板'
    at = css.index(marker)
    next_marker = css.find(
        '/* ==========================================================================', at + len(marker))
    tail = css[at:next_marker if next_marker != -1 else len(css)]
    assert '.desk-toast,' in tail
    assert '.desk-palette-box' in tail
    assert 'var(--desk-surface-accent-bg, var(--desk-panel))' in tail
    # 遮罩 / 输入框 / 选中行 / 操作按钮保持原样 ✓
    assert 'background: rgba(0, 0, 0, .42);' in block('.desk-palette')
    assert 'background: transparent; color: var(--desk-text);' in block('.desk-palette-input')
    assert 'background: var(--desk-hover);' in block('.desk-palette-row.on')
    assert 'background: rgba(255, 255, 255, .12);' in block('.desk-toast-action:hover')
    # 第三批浮层（PI 通知 / 帮助 / 专属对话框等）本次不动 ✓
    assert '.desk-pi-notice' not in tail


def test_common_overlay_batch3_uses_surface_accent():
    """公共浮层第三批：页面专属对话框与通知使用强调色表面 ✓"""
    css = _read(DESK, 'desk.css')

    def block(selector: str) -> str:
        at = css.index(selector + ' {')
        return css[at:css.index('}', at)]

    # 原基础规则仍保留 --desk-panel（预设主题不变）✓
    for selector in ('.desk-pi-notice', '.desk-symbol-dialog', '.desk-module-manager-row'):
        assert 'background: var(--desk-panel);' in block(selector), selector
    assert 'background: var(--desk-panel);' in _read(DESK, 'desk-pages.css').split(
        '.desk-suite-help-card {', 1)[1].split('}', 1)[0]
    marker = '公共浮层第三批：页面专属对话框与通知'
    at = css.index(marker)
    next_marker = css.find(
        '/* ==========================================================================', at + len(marker))
    tail = css[at:next_marker if next_marker != -1 else len(css)]
    assert 'var(--desk-surface-accent-bg, var(--desk-panel))' in tail
    for selector in (
        '.desk-pi-notice,',
        '.desk-symbol-dialog,',
        '.desk-module-manager-row',
        'body .desk-suite-help-card',
    ):
        assert selector in tail, selector
    # 遮罩 / 输入框 / 悬停行保持原样 ✓
    assert 'background: rgba(0, 0, 0, .45);' in block('.desk-symbol-mask')
    assert 'background: var(--desk-bg);' in block('.desk-symbol-dialog .mini')
    assert 'background: var(--desk-hover);' in block('.desk-symbol-dialog .dialog-row:hover')
    assert 'background: var(--desk-bg);' in _read(DESK, 'desk-pages.css').split(
        '.desk-suite-help-search {', 1)[1].split('}', 1)[0]
    # 预警编辑对话框由 alert-dialog.ts 在自定义主题下读取强调色表面变量 ✓
    alert_ts = io.open(os.path.join(
        ROOT, 'jslib', 'src', 'panels', 'alert-dialog.ts'), encoding='utf-8').read()
    assert "--desk-surface-accent-bg" in alert_ts
    assert "this.element.style.setProperty('--al-bg', surface)" in alert_ts
    # 预先固定：第三批不碰的模块管理容器仍由通用 .desk-modal 覆盖 ✓
    assert '.desk-modal.desk-module-manager' not in tail


def test_home_buttons_and_layout_tabs_use_surface_accent():
    """首页：刷新 / 管理 / 打开图表按钮 + 布局本地/实时页签走强调色表面层 ✓"""
    css = _read(DESK, 'desk.css')

    def block(selector: str) -> str:
        at = css.index(selector + ' {')
        return css[at:css.index('}', at)]

    assert 'var(--desk-surface-accent-bg' in block('.desk-home-layout-tabs')
    tail = css[css.rindex('首页补漏：刷新 / 管理 / 打开图表按钮'):]
    assert '.desk-home .desk-home-head-actions .desk-btn-ghost' in tail
    assert '.desk-home .desk-home-card-actions .desk-btn-ghost' in tail
    assert 'var(--desk-surface-accent-bg' in tail
    assert 'body.theme-light .desk-home .desk-home-head-actions .desk-btn-ghost' in tail
    app_ts = _read(DESK, 'app.ts')
    # 预设主题下强调色透明度 < 100 时同样写表面变量，默认 100 不写 ✓
    assert 'else if (this.surfaceAccentOpacity < 100)' in app_ts
    page_ts = _read(DESK, 'settings-page.ts')
    assert "'theme_surface_accent_opacity', value), '%'" in page_ts
    assert "onSetting('app_theme', 'custom')" in page_ts


def test_built_assets_have_custom_theme_and_surface():
    js_dir = os.path.join(ROOT, 'pylightcharts', 'js')
    desk_js = io.open(os.path.join(js_dir, 'desk.js'), encoding='utf-8').read()
    settings_js = io.open(os.path.join(js_dir, 'desk-settings.js'), encoding='utf-8').read()
    settings_en = io.open(os.path.join(js_dir, 'desk-settings-en.js'), encoding='utf-8').read()
    quote_js = io.open(os.path.join(js_dir, 'desk-quote.js'), encoding='utf-8').read()
    chart_js = io.open(os.path.join(js_dir, 'desk-chart.js'), encoding='utf-8').read()
    local_chart_js = io.open(os.path.join(js_dir, 'desk-local-chart.js'), encoding='utf-8').read()
    aux_symbol_js = io.open(os.path.join(js_dir, 'desk-aux-symbol.js'), encoding='utf-8').read()
    aux_js = io.open(os.path.join(js_dir, 'desk-aux.js'), encoding='utf-8').read()
    chart_dialogs_js = io.open(
        os.path.join(js_dir, 'desk-chart-dialogs.js'), encoding='utf-8').read()
    built_css = io.open(os.path.join(js_dir, 'desk.css'), encoding='utf-8').read()
    assert '--desk-surface-accent-bg' in desk_js
    assert '--desk-surface-accent-bg' in quote_js
    assert 'desk-chart-page-realtime' in chart_js
    assert 'desk-chart-page-local' in local_chart_js
    assert '.desk-chart-page-realtime .desk-chart-toolbar' in built_css
    assert '.desk-chart-page-realtime .desk-side-panel' in built_css
    assert '.desk-chart-page-local .desk-chart-toolbar' in built_css
    assert '.desk-chart-page-local .desk-tv-source-head' in built_css
    assert '.desk-quote-grid-host .pylc-dg-head' in built_css
    assert '.desk-quote-page .desk-input' in built_css
    assert '.desk-tv .desk-tv-card' in built_css
    assert '.desk-tv .desk-tv-pill.on' in built_css
    assert '.desk-pi-page .desk-pi-input' in built_css
    assert '.desk-pi-page .desk-pi-jump:hover' in built_css
    assert '.desk-suite-page.desk-suite-lab .desk-suite-card' in built_css
    assert '.desk-suite-page.desk-suite-lab .lab-downstream-item' in built_css
    assert '.desk-strategy-lab .desk-strategy-head' in built_css
    assert '.desk-strategy-lab .desk-strategy-equity-toggle:hover' in built_css
    assert '.desk-suite-page.desk-suite-workbench .desk-suite-card' in built_css
    assert '.desk-suite-page.desk-suite-workbench .desk-suite-table th' in built_css
    assert '.desk-suite-page.desk-suite-research .desk-suite-card' in built_css
    assert '.desk-suite-page.desk-suite-research .desk-suite-table th' in built_css
    assert '.desk-suite-page.desk-suite-data .desk-suite-tabs' in built_css
    assert '.desk-suite-page.desk-suite-data .desk-suite-card' in built_css
    assert '.desk-suite-page.desk-suite-data .desk-suite-table th' in built_css
    assert '.desk-suite-page.desk-suite-ops .desk-suite-card' in built_css
    assert '.desk-suite-page.desk-suite-ops .desk-suite-table th' in built_css
    assert '.desk-suite-page.desk-suite-ops .desk-suite-token' in built_css
    assert '.desk-suite-page.desk-suite-alertlog .desk-suite-card' in built_css
    assert '.desk-suite-page.desk-suite-schedule .desk-suite-card' in built_css
    assert '.desk-suite-page.desk-suite-schedule .desk-suite-table th' in built_css
    assert '.desk-suite-page.desk-suite-schedule .desk-suite-doc' in built_css
    assert '.desk-suite-page.desk-suite-schedule .desk-suite-output' in built_css
    assert '.desk-suite-page.desk-suite-screener .desk-suite-card' in built_css
    assert '.desk-suite-page.desk-suite-screener .desk-suite-table th' in built_css
    assert '.desk-info .desk-info-head' in built_css
    assert '.desk-info .desk-info-filters' in built_css
    assert '.desk-info .desk-info-source-pop' in built_css
    assert '.desk-info .desk-info-macro' in built_css
    assert '.desk-info .desk-info-block' in built_css
    assert '.desk-symbol-info .desk-symbol-head' in built_css
    assert 'body .desk-symbol-info .desk-symbol-block' in built_css
    assert '.desk-symbol-info .desk-event-detail' in built_css
    assert '.desk-logpage .desk-logpage-bar' in built_css
    assert '.desk-workspace-page .desk-workspace-row' in built_css
    assert '.desk-workspace-page .desk-workspace-row:hover' in built_css
    assert '.desk-replay-lab .desk-replay-lab-card' in built_css
    assert '.desk-alert-center .desk-alert-row' in built_css
    assert '.desk-alert-center .desk-alert-adv input' in built_css
    assert '.desk-alert-center .desk-alert-edit select' in built_css
    assert '.desk-module-page .desk-module-page-head' in built_css
    assert '.desk-module-page .desk-module-form-input' in built_css
    assert '.desk-module-page .desk-module-result' in built_css
    assert '.desk-module-page .desk-module-markdown pre.desk-module-code' in built_css
    assert '.desk-web-page .desk-web-bar' in built_css
    assert '.desk-ind-menu .desk-ind-group, .desk-modal {background: var(--desk-surface-accent-bg' in built_css
    assert '.desk-toast, .desk-palette-box {background: var(--desk-surface-accent-bg' in built_css
    assert '.desk-pi-notice, .desk-symbol-dialog, .desk-module-manager-row {background: var(--desk-surface-accent-bg' in built_css
    assert 'body .desk-suite-help-card {background: var(--desk-surface-accent-bg' in built_css
    assert '.desk-home .desk-home-head-actions .desk-btn-ghost' in built_css
    assert '.desk-home .desk-home-card-actions .desk-btn-ghost' in built_css
    tabs_at = built_css.index('.desk-home-layout-tabs {')
    assert 'var(--desk-surface-accent-bg' in built_css[
        tabs_at:built_css.index('}', tabs_at)]
    assert 'else if(this.surfaceAccentOpacity<100)' in desk_js
    assert '--desk-surface-accent-bg' in aux_symbol_js
    assert '--desk-surface-accent-bg' in aux_js
    assert '--desk-surface-accent-bg' in chart_dialogs_js
    assert 'theme_surface_accent' in desk_js
    assert '强调色透明度' in settings_js
    assert 'Accent Color Opacity' in settings_en
