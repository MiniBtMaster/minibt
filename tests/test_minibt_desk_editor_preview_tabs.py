# coding: utf-8
"""编辑器 Markdown 预览：**每条 md 一个预览标签页**（用户 2026-12-25）

反馈的现象：
  ① 预览和别的页在同一个分屏里 → 只能看到预览，切不到别的页（截图：标签是
     会话页、内容是预览）→ `_activatePi` / `_showTabInPaneQuiet` 清了
     `panePreview` 却**没调 `_syncPreview()`**，预览那层还盖着 ✗
  ② 在左分屏再开另一个 md 的预览 → 右分屏「替换打开」（全局只有一个
     `previewTabPath` ✗）
  ③ md 全删掉之后，右边分屏还在、还显示着预览内容，却没有预览标签 / 标签栏 ✗

行为测试在 `jslib/test/editor-preview-tab.test.ts`；这里守实现方式（源码）。
"""
from __future__ import annotations

import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
PANEL = (ROOT / 'jslib' / 'src' / 'desk' / 'editor-panel.ts').read_text(
    encoding='utf-8')
CSS = (ROOT / 'jslib' / 'src' / 'desk' / 'desk.css').read_text(
    encoding='utf-8')
SPEC = ROOT / 'jslib' / 'test' / 'editor-preview-tab.test.ts'


def _block(start: str, size: int) -> str:
    at = PANEL.index(start)
    return PANEL[at:at + size]


def test_preview_is_a_map_not_a_single_path():
    """★ 每条 md 一个预览页（不再是全局唯一那个 `previewTabPath`）✓"""
    assert 'private readonly previewTabs = new Map<string, PreviewTab>();' \
        in PANEL
    for gone in ('private previewTabPath =', 'private previewTabBtn',
                 'private previewPane'):
        assert gone not in PANEL, gone
    assert 'interface PreviewTab {' in PANEL


def test_preview_tab_owns_its_own_view_element():
    """预览页有**自己的**内容容器（button + view），不是共用一个浮层 ✓"""
    block = _block('private _ensurePreviewTab(path: string)', 1800)
    assert "view.className = 'desk-editor-preview solo';" in block
    assert 'const entry: PreviewTab = { path: file, button, view, html: \'\' };' \
        in block
    assert 'this.previewTabs.set(file, entry);' in block


def test_opening_second_preview_does_not_replace_first():
    """`_onPreviewButton` 不再「把预览改指到当前 md」（以前会替换 ✗）"""
    block = _block('private _onPreviewButton(): void {', 1700)
    assert 'const preview = this._ensurePreviewTab(path);' in block
    for gone in ('previous', '_forgetTab(`preview:${previous}`)',
                 'this.previewTabPath = path;'):
        assert gone not in block, gone


def test_every_tab_switch_resyncs_preview_layer():
    """★ 切标签必须 `_syncPreview()` —— 否则预览层还盖着（截图 bug）✓"""
    pi = _block('private _activatePi(', 2600)
    assert "this.panePreview[target] = '';" in pi
    assert 'this._syncPreview();' in pi

    quiet = _block('private _showTabInPaneQuiet(', 2600)
    assert quiet.count('this._syncPreview();') >= 3      # file / pi / preview ✓

    file_block = _block('private _activate(path: string, pane?: number,', 3400)
    assert 'this._syncPreview();' in file_block


def test_sync_preview_shows_per_path_view():
    block = _block('private _syncPreview(): void {', 2600)
    assert 'for (const [path, preview] of this.previewTabs)' in block
    assert "preview.view.style.display = 'none';" in block
    assert "preview.view.style.display = '';" in block
    # 显示预览的那一格才藏编辑器 host ✓
    assert "host.style.display = showing.some((item) => item.pane === pane)" \
        in block


def test_empty_pane_collapses_the_split():
    """一个标签都不剩的分屏 → 退出分屏（不留半块白页 ✓）"""
    block = _block('private _restorePaneView(pane: number', 900)
    assert 'private _restorePaneView(pane: number, skipKey = \'\')' in PANEL
    assert "this._setSplitMode('none');" in block


def test_hide_preview_does_not_repick_the_preview():
    """收起预览时不能把那个预览页又选回来（否则「收起」收不掉 ✗）"""
    block = _block('private _hidePreview(path?: string)', 1100)
    assert 'this._restorePaneView(pane, this._previewKey(file));' in block


def test_closing_md_drops_only_its_own_preview():
    block = _block('private _closeTab(path: string, force = false)', 3000)
    assert 'if (this.previewTabs.has(path)) {' in block
    assert 'this._dropPreviewTab(path);' in block
    assert 'this._syncPreview();' in block
    assert 'this._activatePreviewTab(key.slice(8));' in PANEL


def test_preview_css_is_full_pane():
    assert '.desk-editor-preview.solo {' in CSS
    assert 'flex: 1 1 auto;' in CSS


def test_vitest_spec_exists():
    """行为测试落在 vitest 里（CI 会跑）✓"""
    assert SPEC.is_file()
    text = SPEC.read_text(encoding='utf-8')
    assert '各一个预览标签，互不替换' in text
    assert '预览层必须收起' in text
