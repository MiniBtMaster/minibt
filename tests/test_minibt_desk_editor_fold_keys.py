# coding: utf-8
"""编辑器：分屏右键菜单 + 代码折叠快捷键（Ctrl+K Ctrl+0 / J / 1 / 2）✓

用户 2026-12-19 的两个要求：

1. 「分屏中打开的文件还没有实现第二个分屏中的右键菜单，请使用主屏中的右键菜单」
   —— 以前 `contextmenu` 只绑在 pane 0 的宿主上 ✗ → 右栏右键弹的是
   QtWebEngine 的原始菜单。现在 **两个 pane 都绑**、共用同一个 `_editorMenu`。
2. 折叠快捷键表：`Ctrl+K Ctrl+1`（只留最外层展开）/ `Ctrl+K Ctrl+2` /
   `Ctrl+K Ctrl+0`（折叠所有）/ `Ctrl+K Ctrl+J`（展开所有）/
   `Ctrl+Shift+[ / ]`（折 / 展光标所在块）。
   折叠范围以前**只来自 LSP** → 语言服务没起来就按不动 ✗ → 加了
   `editor-fold.ts` 的缩进 / 跨行括号兜底（纯函数，见
   `jslib/test/editor-fold.test.ts` 的行为测试 ✓）。

⚠️ 这里还断言**构建产物**（`pylightcharts/js/*.js`）已经同步：
   用户跑的是 `pylightcharts/js/` 里的 bundle，源码改了但没 build =
   用户那儿还是老代码（这次两个问题都是这个原因 ✗）。
"""
from __future__ import annotations

import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
JSLIB = ROOT / 'jslib' / 'src' / 'desk'
BUILT = ROOT / 'pylightcharts' / 'js'


def _src(name: str) -> str:
    return (JSLIB / name).read_text(encoding='utf-8')


def _built(name: str) -> str:
    return (BUILT / name).read_text(encoding='utf-8', errors='replace')


# ------------------------------------------------- ① 第二个分屏也有右键菜单
def test_both_panes_bind_editor_context_menu():
    panel = _src('editor-panel.ts')
    assert 'for (const pane of [0, 1]) {' in panel
    assert 'host.addEventListener(\'contextmenu\'' in panel
    # 两个 pane 用的是**同一个**菜单函数（= 主屏的菜单 ✓）
    assert 'this._editorMenu(event.clientX, event.clientY)' in panel
    # 右栏是 PI 会话 / 空栏 → 不拦（里面的右键是粘贴 ✓）
    assert '.desk-pi-chat, .desk-pi-composer' in panel
    # 右键之前先把「当前标签」切到这一栏，否则菜单作用到另一栏的文件 ✗
    assert 'focusPane(pane);' in panel


def test_built_desk_bundle_has_pane_context_menu():
    """构建产物必须已经带上（用户跑的是 bundle，不是 TS 源 ✓）"""
    built = _built('desk-editor-panel.js')
    assert 'for(const e of[0,1]){const t=this._paneHost(e);t&&t.addEventListener("contextmenu"' \
        in built
    assert '.desk-pi-chat, .desk-pi-composer' in built
    # 老写法（只绑 pane 0，还带 activePath 判断）必须已经没了 ✓
    assert 'this.host.addEventListener("contextmenu",e=>{this.activePath' not in built


# ------------------------------------------------- ② 折叠快捷键
def test_fold_keymap_is_bound():
    bundle = _src('editor-bundle.ts')
    # Ctrl+K Ctrl+0 / Ctrl+K Ctrl+J（Windows 的 Ctrl 与 macOS 的 Cmd 都绑 ✓）
    assert "key: 'Mod-k Mod-0'" in bundle
    assert "key: 'Ctrl-k Ctrl-0'" in bundle
    assert "key: 'Mod-k Mod-j'" in bundle
    assert "key: 'Ctrl-k Ctrl-j'" in bundle
    # Ctrl+K Ctrl+1…7 → 折叠到第 N 层
    assert 'key: `Mod-k Mod-${level}`' in bundle
    assert 'key: `Ctrl-k Ctrl-${level}`' in bundle
    assert 'foldToLevel(level)' in bundle
    # foldKeymap 带 Ctrl+Shift+[ / ]（折叠 / 展开光标所在的块 ✓）
    assert '...foldKeymap' in bundle


def test_fold_falls_back_to_indent_when_lsp_is_offline():
    """折叠范围：LSP 优先 → 没有就用缩进 / 跨行括号兜底 ✓"""
    bundle = _src('editor-bundle.ts')
    assert 'const end = foldRanges.get(line) ?? fallbackRanges(state).get(line);' \
        in bundle
    assert 'fallbackFoldSpans' in bundle
    fold = _src('editor-fold.ts')
    assert 'export function fallbackFoldSpans' in fold
    assert 'export function foldDepths' in fold
    assert 'export function foldLevelSelection' in fold
    # 字符串 / 注释里的 ':' 和括号不算（文档字符串跨行也要吃掉 ✓）
    assert "head === '\"\"\"'" in fold


def test_fold_to_level_unfolds_when_level_goes_up():
    """Ctrl+K Ctrl+1 之后再按 Ctrl+K Ctrl+2 必须把第 2 层**展开** ✓"""
    bundle = _src('editor-bundle.ts')
    assert 'foldLevelSelection(found, level)' in bundle
    assert 'unfoldEffect.of(' in bundle
    assert 'foldEffect.of(' in bundle


def test_shortcut_table_lists_the_requested_keys():
    table = _src('editor-shortcuts.ts')
    for keys, hint in (
        ("Ctrl+K Ctrl+1", '折叠到第 1 层'),
        ("Ctrl+K Ctrl+2", '折叠到第 2 层'),
        ("Ctrl+K Ctrl+0", '折叠所有'),
        ("Ctrl+K Ctrl+J", '展开所有'),
        ("Ctrl+Shift+[", '折叠光标所在的块'),
        ("Ctrl+Shift+]", '展开光标所在的那一个块'),
    ):
        assert f"keys: '{keys}'" in table, keys
        assert hint in table, hint


def test_built_editor_bundle_is_in_sync():
    """`desk-editor.js` 必须是带兜底折叠的新版（不然用户那儿还是折不动 ✗）"""
    built = _built('desk-editor.js')
    assert 'Mod-k Mod-0' in built
    assert 'Mod-k Mod-j' in built
    assert 'endsWith(":")' in built        # 缩进块判断 → 兜底折叠已进包 ✓
    # 折叠到第 N 层的键位（terser 后还是模板串：Ctrl+K Ctrl+1…7 ✓）
    assert 'Mod-k Mod-${' in built
    assert 'Ctrl-k Ctrl-${' in built


def test_fold_unit_spec_exists():
    """纯函数的真行为测试在 jslib 那边（vitest + 真的 CodeMirror 状态 ✓）"""
    spec = (ROOT / 'jslib' / 'test' / 'editor-fold.test.ts')
    assert spec.exists()
    text = spec.read_text(encoding='utf-8')
    assert 'fallbackFoldSpans' in text
    assert '@codemirror/language' in text
