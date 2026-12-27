"""首页「布局」面板（用户 2026-12-24）✓

原右下角「最近打开」面板和左侧自选分组的「最近打开」重复 →
中间底部（迷你 K 线右边）改成「布局」面板：
* 两个页签：本地图表 / 实时图表；
* 陈列各自已保存的布局（名称 + 形状 / 周期 / 合约）；
* 双击某条布局 → 打开对应的本地 / 实时图表页并应用该布局。
"""
from __future__ import annotations

import pathlib
from desk_source import legacy_app_source

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _read(*parts: str) -> str:
    return ROOT.joinpath(*parts).read_text(encoding='utf-8')


def test_home_template_has_layouts_panel_instead_of_recent():
    home = _read('jslib', 'src', 'desk', 'home-page.ts')
    # 旧「最近打开」面板已整体移除（左侧「最近打开」分组仍在 ✓）
    assert 'desk-home-recent' not in home
    assert 'data-recent' not in home
    assert 'renderRecent' not in home
    # 右下角卡片：左边仍是迷你 K 线图，右边改成「布局」✓
    bottom = home[home.index('desk-home-bottom'):][:400]
    assert 'desk-home-preview' in bottom
    assert 'desk-home-layouts' in bottom
    assert 'data-layouts' in bottom
    # 两个页签 + 列表 + 双击打开 ✓
    assert 'data-layout-tab="local"' in home
    assert 'data-layout-tab="realtime"' in home
    assert 'data-layout-row="1"' in home
    assert "closest<HTMLElement>('[data-layout-row]')" in home
    assert '_openLayoutRow(' in home
    assert 'onOpenLayout' in home
    # 页签切换会重新拉对应作用域的布局 ✓
    at = home.index('setLayoutTab(tab: ')
    block = home[at:at + 1100]
    assert "this.options.onCommand('layouts', { local: next === 'local' })" in block


def test_app_routes_layouts_patch_to_home_and_opens_saved_layout():
    app = _read('jslib', 'src', 'desk', 'app.ts')
    # 首页激活时拉取本地 / 实时两份已保存布局 ✓
    at = app.index('if (id === HOME_TAB_ID) {')
    block = app[at:at + 500]
    assert "this.send('layouts', { local: true })" in block
    assert "this.send('layouts', { local: false })" in block
    # `layouts` 补丁也喂给首页 ✓
    at2 = app.index("case 'layouts': {")
    block2 = app[at2:at2 + 1800]
    assert 'this.home?.setLayouts(patch as never)' in block2
    # 双击布局 → openSavedLayout：本地开本地页 / 实时开 chart 页 → layout_apply ✓
    assert 'onOpenLayout: (local, row) => this.openSavedLayout(local, row)' in app
    at3 = app.index('openSavedLayout(local: boolean, row: HomeLayoutRow)')
    body = app[at3:at3 + 2400]
    assert 'this.openLocalChart(' in body
    assert 'local: true, key, page: id' in body
    assert 'this.openChart(symbol)' in body
    assert "this.send('layout_apply', { symbol, key, page: id })" in body


def test_saved_layouts_view_fields_match_home_panel():
    """后端 `_layout_view` 的字段（key/name/cols/rows/desc/cells/favorite）→ 首页直接用 ✓"""
    backend = legacy_app_source()
    at = backend.index('def _layout_view(')
    block = backend[at:at + 1600]
    for field in ("'key'", "'name'", "'cols'", "'rows'", "'desc'",
                  "'cells'", "'favorite'", "'shape'"):
        assert field in block, field
    home = _read('jslib', 'src', 'desk', 'home-page.ts')
    for field in ('item.key', 'item.name', 'item.cols', 'item.rows',
                  'item.desc', 'item.favorite'):
        assert field in home, field
    # 样式：新面板规则在 desk.css 里 ✓
    css = _read('jslib', 'src', 'desk', 'desk.css')
    assert '.desk-home-layouts-list' in css
    assert '.desk-home-layout-tab.on' in css
    assert '.desk-home-layout-row' in css