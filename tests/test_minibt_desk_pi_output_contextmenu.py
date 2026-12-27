# coding: utf-8
"""PI 会话页：大模型输出区右键 = **复制 / 剪切 / 粘贴菜单** ✓

历史：2026-11-08 起的做法是「输出区右键直接禁用（复制走工具卡按钮 / Ctrl+C）」；
用户 2026-12-26 要求改成统一的右键菜单（图标 + 文本 + 快捷键）→ 这里的断言跟着改：
  * 对话区右键**打开菜单**（`openEditMenu(event, null)`），不再只是 preventDefault；
  * `openEditMenu` 内部仍然 `preventDefault()`（别弹浏览器原生菜单）；
  * **PI 悬浮窗**的输出区保持禁用右键（那是小窗，不挂 PiChat 菜单）。
"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_pi_log_contextmenu_opens_menu():
    chat = (ROOT / 'jslib/src/desk/pi-chat.ts').read_text(encoding='utf-8')
    block = chat.split("this.log.className = 'desk-pi-log';", 1)[1] \
        .split('});', 1)[0]
    assert "addEventListener('contextmenu'" in block
    assert 'this.openEditMenu(event, null);' in block
    # 菜单里仍然要拦掉浏览器原生菜单 ✓
    at = chat.index('private openEditMenu(')
    assert 'event.preventDefault();' in chat[at:at + 400]


def test_pi_float_log_still_disables_context_menu():
    """悬浮窗的输出区照旧禁用右键（小窗不挂 PiChat 的菜单）✓"""
    flt = (ROOT / 'jslib/src/desk/pi-float.ts').read_text(encoding='utf-8')
    fblock = flt.split("this.log.className = 'desk-pi-float-log';", 1)[1] \
        .split('});', 1)[0]
    assert "addEventListener('contextmenu'" in fblock


def test_built_bundle_has_pi_log():
    """PiChat 是**懒加载** chunk（`desk-pi.js`）—— 以前断言 `desk.js` 里必须有它 ✗"""
    built = (ROOT / 'pylightcharts/js/desk-pi.js').read_text(encoding='utf-8')
    assert 'desk-pi-log' in built
