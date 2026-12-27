# coding: utf-8
"""PI 对话框右键菜单：复制 / 剪切 / 粘贴（图标 + 文本 + 快捷键）✓

用户 2026-12-26 要求：
  1. 默认三个：复制 / 剪切 / 粘贴
  2. 只有**选中了文本**，复制 / 剪切 才可用
  3. **剪贴板里有内容**，粘贴 才可用
  4. 形式 = 图标 + 文本 + 快捷键

行为测试：`jslib/test/pi-context-menu.test.ts`
"""
from __future__ import annotations

import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
CHAT = (ROOT / 'jslib' / 'src' / 'desk' / 'pi-chat.ts').read_text(
    encoding='utf-8')
MENU = (ROOT / 'jslib' / 'src' / 'desk' / 'menu.ts').read_text(
    encoding='utf-8')
ICONS = (ROOT / 'jslib' / 'src' / 'desk' / 'icons.ts').read_text(
    encoding='utf-8')
PANEL = (ROOT / 'jslib' / 'src' / 'desk' / 'editor-panel.ts').read_text(
    encoding='utf-8')
APP = (ROOT / 'jslib' / 'src' / 'desk' / 'app.ts').read_text(
    encoding='utf-8')
EXPLORER = (ROOT / 'minibt' / 'desk' / 'commands_explorer.py').read_text(
    encoding='utf-8')
CSS = (ROOT / 'jslib' / 'src' / 'desk' / 'desk.css').read_text(
    encoding='utf-8')
SPEC = ROOT / 'jslib' / 'test' / 'pi-context-menu.test.ts'


def _menu_block() -> str:
    at = CHAT.index('private showEditMenu(')
    return CHAT[at:at + 1800]


def test_menu_has_three_items_with_icon_text_shortcut():
    block = _menu_block()
    for label in ("label: '复制'", "label: '剪切'", "label: '粘贴'"):
        assert label in block, label
    for icon in ('ICON_COPY', 'ICON_CUT', 'ICON_PASTE'):
        assert 'icon: ' + icon in block, icon
        assert 'export const ' + icon in ICONS
    for shortcut in ("shortcut: 'Ctrl+C'", "shortcut: 'Ctrl+X'",
                     "shortcut: 'Ctrl+V'"):
        assert shortcut in block, shortcut


def test_menu_item_supports_shortcut_rendering():
    assert 'shortcut?: string;' in MENU
    assert "key.className = 'desk-menu-shortcut';" in MENU
    assert '.desk-menu-shortcut {' in CSS


def test_copy_cut_enabled_only_with_selection():
    block = _menu_block()
    assert 'const hasSelection = text.length > 0;' in block
    assert block.count('disabled: !hasSelection') >= 2      # 复制 + 剪切 ✓


def test_paste_enabled_only_with_clipboard_content():
    block = _menu_block()
    assert 'disabled: !hasClipboard || !editable' in block
    assert "this.options.onCommand('clipboard_read', { token });" in CHAT


def test_contextmenu_opens_menu_not_blocked():
    """对话区右键：以前是「禁用」，现在弹菜单 ✓；输入框右键也走菜单 ✓"""
    at = CHAT.index("this.log.addEventListener('contextmenu'")
    assert 'this.openEditMenu(event, null);' in CHAT[at:at + 300]
    at2 = CHAT.index("this.input.addEventListener('contextmenu'")
    assert 'this.openEditMenu(event, this.input);' in CHAT[at2:at2 + 300]


def test_backend_clipboard_read_command():
    assert "'clipboard_read': '_on_clipboard_read'," in EXPLORER
    assert 'def _on_clipboard_read(self, payload=None)' in EXPLORER
    at = EXPLORER.index('def _on_clipboard_read(')
    block = EXPLORER[at:at + 1200]
    assert "'type': 'clipboard_state'" in block
    assert "'has_text'" in block
    assert '_clip.read_text(done)' in block        # 走 Qt（脱离 JS 回调栈）✓


def test_editor_panel_routes_clipboard_state_to_chat():
    at = PANEL.index("kind === 'clipboard_state'")
    block = PANEL[at:at + 900]
    assert 'applyClipboardState(patch)' in block


def test_vitest_spec_exists():
    assert SPEC.is_file()
    text = SPEC.read_text(encoding='utf-8')
    assert '只有「粘贴」可用' in text
    assert 'Ctrl+C' in text and 'Ctrl+V' in text


def test_status_bar_has_fixed_height():
    """状态行固定一行高度（没信息也占位）→ 输入框不再上下跳 ✓ 用户 2026-12-26"""
    pages = (ROOT / 'jslib' / 'src' / 'desk' / 'desk-pages.css').read_text(
        encoding='utf-8')
    at = pages.index('.desk-pi-status {')
    block = pages[at:at + 420]
    assert 'height: 16px;' in block
    assert 'line-height: 16px;' in block
    assert 'overflow: hidden;' in block
    assert 'text-overflow: ellipsis;' in block
    # 超长文字截断 → title 里给全文 ✓
    assert 'MutationObserver' in CHAT
    at_chat = CHAT.index("this.status.className = 'desk-pi-status';")
    assert 'this.status.title = String(this.status.textContent' in \
        CHAT[at_chat:at_chat + 900]


def test_clipboard_state_patch_is_routed_to_pi_panels():
    """★ `clipboard_state` 必须转发给 PI 面板（否则菜单永远等不到回包 ✗）

    用户 2026-12-26 复查：右键没菜单 —— `app.ts` 的 `case 'pi_...'` 列表里漏了
    `clipboard_state` → `applyClipboardState` 不执行 → 200ms 兜底又卡在
    `navigator.clipboard.readText()`（QtWebEngine 可能永远不 settle）→ 菜单不出来 ✗
    """
    at = APP.index("case 'pi_imported':")
    block = APP[at:at + 700]
    assert "case 'clipboard_state':" in block
    assert 'panel.piOnPatch?.(patch);' in block


def test_probe_clipboard_fallback_has_its_own_timeout():
    """兜底也得有上限：`readText()` 可能永远不 resolve → 菜单就再也弹不出来 ✗"""
    at = CHAT.index('private probeClipboard(')
    block = CHAT[at:at + 1600]
    assert 'window.setTimeout(() => finish(false), 150);' in block
