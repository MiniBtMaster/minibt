/**
 * 编辑器快捷键总表（设置 → 编辑器 → 快捷键 ✓ 2026-12-19）
 *
 * 写进这里的每一条都**真的绑上了**，来源只有三处：
 *
 *   1. `editor-bundle.ts` 里 `keymap.of([...])` 的自定义键位
 *      （Ctrl+S / F12 / Shift+Alt+F / Ctrl+K Ctrl+N 折叠…）
 *   2. CodeMirror 的官方 keymap（`defaultKeymap` / `historyKeymap` /
 *      `searchKeymap` / `foldKeymap` / `completionKeymap` /
 *      `closeBracketsKeymap` / `indentWithTab`）
 *   3. `editor-panel.ts` 的面板级 keydown（Ctrl+\ 分屏、F2 重命名、
 *      Shift+F12 查找引用、Ctrl+Shift+V Markdown 预览、Ctrl+T 符号）
 *
 * 键位写的是 **Windows / Linux**（`Ctrl`）；macOS 上 CodeMirror 的 `Mod`
 * 自动变 `Cmd` ✓。别在这里写没实现的键位 —— 说明页是给用户照着按的 ✗
 */
export interface ShortcutRow {
    /** 键位（空格分开就是两段组合键，`/` 表示「或者」） */
    keys: string;
    /** 这一条干什么 */
    label: string;
}

export interface ShortcutGroup {
    title: string;
    rows: ShortcutRow[];
}

export const EDITOR_SHORTCUTS: ShortcutGroup[] = [
    {
        title: '文件 · 分屏 · 语言服务',
        rows: [
            { keys: 'Ctrl+S', label: '保存当前文件（临时文件 → 另存为）' },
            { keys: 'Ctrl+\\', label: '左右分屏 ↔ 取消分屏' },
            { keys: 'F12', label: '跳转到定义（也可以 Ctrl+点击）' },
            { keys: 'Shift+F12', label: '查找引用' },
            { keys: 'F2', label: '重命名符号' },
            { keys: 'Shift+Alt+F', label: '格式化整篇' },
            { keys: 'Ctrl+Space', label: '手动触发代码补全（输入时也会自动弹）' },
            { keys: 'Ctrl+T', label: '搜索工作区符号（class / def）' },
            { keys: 'Ctrl+Shift+V', label: 'Markdown 预览开关' },
            { keys: 'Ctrl+Shift+M', label: '问题列表（诊断：点击跳到对应行）' },
            { keys: 'Ctrl+.', label: '快速修复（LSP codeAction：ruff / 本地常见修复）' },
            { keys: 'Ctrl+Alt+O', label: '在 VS Code 中打开当前文件（定位到当前行）' },
        ],
    },
    {
        title: '编辑（行 / 选区）',
        rows: [
            { keys: 'Ctrl+Z / Ctrl+Y', label: '撤销 / 重做' },
            { keys: 'Ctrl+A', label: '全选' },
            { keys: 'Alt+↑ / Alt+↓', label: '把当前行上移 / 下移' },
            { keys: 'Shift+Alt+↑ / ↓', label: '向上 / 向下复制当前行' },
            { keys: 'Shift+Ctrl+K', label: '删除当前行' },
            { keys: 'Ctrl+Enter', label: '在下一行插入空行' },
            { keys: 'Alt+L', label: '选中当前行' },
            { keys: 'Tab / Shift+Tab', label: '多行缩进 / 反缩进' },
            { keys: 'Ctrl+] / Ctrl+[', label: '增加 / 减少缩进' },
            { keys: 'Ctrl+/', label: '切换行注释（= Ctrl+K Ctrl+C）' },
            { keys: 'Alt+A', label: '切换块注释' },
            { keys: 'Shift+Ctrl+\\', label: '跳到匹配的括号' },
        ],
    },
    {
        title: '多光标',
        rows: [
            { keys: 'Alt+点击', label: '加一个光标' },
            { keys: 'Alt+Shift+点击', label: '从当前行到点击行逐行加光标' },
            { keys: 'Alt+拖拽', label: '矩形（列）选择' },
            { keys: 'Ctrl+Alt+↑ / ↓', label: '向上 / 向下加一个光标' },
            { keys: 'Ctrl+D', label: '选中下一个相同的词' },
            { keys: 'Ctrl+Shift+L', label: '选中所有相同的词' },
            { keys: 'Escape', label: '收回到一个光标 / 取消多选' },
        ],
    },
    {
        title: '查找与跳转',
        rows: [
            { keys: 'Ctrl+F', label: '打开查找 / 替换面板' },
            { keys: 'Ctrl+G / F3', label: '下一个匹配（加 Shift → 上一个）' },
            { keys: 'Ctrl+Alt+G / Ctrl+G', label: '跳到指定行' },
            { keys: 'Ctrl+H', label: '查找 / 替换（VS Code 键位预设也支持）' },
            { keys: 'Escape', label: '关闭查找面板' },
        ],
    },
    {
        title: '代码折叠',
        rows: [
            { keys: 'Ctrl+K Ctrl+1', label: '折叠到第 1 层（仅保留最外层展开，内部全部折叠）' },
            { keys: 'Ctrl+K Ctrl+2', label: '折叠到第 2 层（保留前两层展开，更深层折叠）' },
            { keys: 'Ctrl+K Ctrl+0', label: '折叠所有（全部折叠到最外层）' },
            { keys: 'Ctrl+K Ctrl+J', label: '展开所有' },
            { keys: 'Ctrl+Shift+]', label: '展开光标所在的那一个块' },
            { keys: 'Ctrl+Shift+[', label: '折叠光标所在的块' },
            { keys: 'Ctrl+K Ctrl+3…7', label: '折叠到第 N 层（3~7 也支持，保留前 N 层展开）' },
            { keys: 'Ctrl+Alt+[', label: '折叠所有（CodeMirror 默认键位）' },
            { keys: 'Ctrl+Alt+]', label: '展开所有（CodeMirror 默认键位）' },
        ],
    },
];

/** 英文快捷键说明（zh 为基准；按中文原文映射，缺项回退中文 ✓） */
const SHORTCUT_EN: Record<string, string> = {
    '文件 · 分屏 · 语言服务': 'File · Split · Language Service',
    '保存当前文件（临时文件 → 另存为）': 'Save current file (temp file → Save As)',
    '左右分屏 ↔ 取消分屏': 'Split left/right ↔ unsplit',
    '跳转到定义（也可以 Ctrl+点击）': 'Go to definition (also Ctrl+Click)',
    '查找引用': 'Find references',
    '重命名符号': 'Rename symbol',
    '格式化整篇': 'Format document',
    '手动触发代码补全（输入时也会自动弹）': 'Trigger completion manually (also auto-shows while typing)',
    '搜索工作区符号（class / def）': 'Search workspace symbols (class / def)',
    'Markdown 预览开关': 'Toggle Markdown preview',
    '问题列表（诊断：点击跳到对应行）': 'Problems (click to jump to line)',
    '快速修复（LSP codeAction：ruff / 本地常见修复）': 'Quick Fix (LSP codeAction: ruff / common local fixes)',
    '在 VS Code 中打开当前文件（定位到当前行）': 'Open current file in VS Code (at current line)',
    '编辑（行 / 选区）': 'Editing (line / selection)',
    '撤销 / 重做': 'Undo / Redo',
    '全选': 'Select all',
    '把当前行上移 / 下移': 'Move line up / down',
    '向上 / 向下复制当前行': 'Copy line up / down',
    '删除当前行': 'Delete line',
    '在下一行插入空行': 'Insert blank line below',
    '选中当前行': 'Select line',
    '多行缩进 / 反缩进': 'Indent / outdent selection',
    '增加 / 减少缩进': 'Indent / outdent',
    '切换行注释（= Ctrl+K Ctrl+C）': 'Toggle line comment (= Ctrl+K Ctrl+C)',
    '切换块注释': 'Toggle block comment',
    '跳到匹配的括号': 'Jump to matching bracket',
    '多光标': 'Multi-cursor',
    '加一个光标': 'Add cursor',
    '从当前行到点击行逐行加光标': 'Add cursors from current line to clicked line',
    '矩形（列）选择': 'Rectangular (column) selection',
    '向上 / 向下加一个光标': 'Add cursor above / below',
    '选中下一个相同的词': 'Select next occurrence',
    '选中所有相同的词': 'Select all occurrences',
    '收回到一个光标 / 取消多选': 'Collapse to single cursor / cancel multi-select',
    '查找与跳转': 'Find & Go to',
    '打开查找 / 替换面板': 'Open find / replace panel',
    '下一个匹配（加 Shift → 上一个）': 'Next match (Shift → previous)',
    '跳到指定行': 'Go to line',
    '查找 / 替换（VS Code 键位预设也支持）': 'Find / Replace (also in VS Code keymap preset)',
    '关闭查找面板': 'Close find panel',
    '代码折叠': 'Code Folding',
    '折叠到第 1 层（仅保留最外层展开，内部全部折叠）': 'Fold to level 1 (outermost open, inner folded)',
    '折叠到第 2 层（保留前两层展开，更深层折叠）': 'Fold to level 2 (first two levels open)',
    '折叠所有（全部折叠到最外层）': 'Fold all',
    '展开所有': 'Unfold all',
    '展开光标所在的那一个块': 'Unfold block at cursor',
    '折叠光标所在的块': 'Fold block at cursor',
    '折叠到第 N 层（3~7 也支持，保留前 N 层展开）': 'Fold to level N (3–7 supported)',
    '折叠所有（CodeMirror 默认键位）': 'Fold all (CodeMirror default key)',
    '展开所有（CodeMirror 默认键位）': 'Unfold all (CodeMirror default key)',
};

/** 当前是不是 macOS（设置页 / 面板键位提示共用 ✓） */
export function isMacPlatform(
    nav: { platform?: string; userAgent?: string } | undefined = typeof navigator !== 'undefined'
        ? navigator : undefined,
): boolean {
    const text = `${nav?.platform || ''} ${nav?.userAgent || ''}`;
    return /Mac|iPhone|iPad|iPod/i.test(text);
}

/**
 * 把 Windows / Linux 写法（`Ctrl+S` `Shift+Alt+F`）换成当前平台写法：
 * macOS → `Cmd+S` / `Shift+Option+F`；其它平台原样返回 ✓
 *
 * 只替换完整键名（不会把 `Ctrl+Shift` 里的 `Shift` 改坏）✓
 */
export function formatShortcutKeys(keys: string, isMac = isMacPlatform()): string {
    if (!isMac) return String(keys || '');
    return String(keys || '')
        .replace(/\bCtrl\b/g, 'Cmd')
        .replace(/\bAlt\b/g, 'Option');
}

/** 设置页 / 面板显示用：按平台 + 语言生成快捷键总表 ✓ */
export function editorShortcutsForPlatform(
    isMac = isMacPlatform(),
    lang: 'zh' | 'en' = 'zh',
): ShortcutGroup[] {
    const translate = (text: string): string =>
        lang === 'en' ? (SHORTCUT_EN[text] || text) : text;
    return EDITOR_SHORTCUTS.map((group) => ({
        title: translate(group.title),
        rows: group.rows.map((row) => ({
            keys: formatShortcutKeys(row.keys, isMac),
            label: translate(row.label),
        })),
    }));
}

/** 表里一共几条（页面副标题 / 测试用 ✓） */
export function editorShortcutCount(): number {
    return EDITOR_SHORTCUTS.reduce((sum, group) => sum + group.rows.length, 0);
}

/** 键位串拆成键帽：`Ctrl+K Ctrl+1…7` → [`Ctrl+K`, `Ctrl+1…7`] ✓ */
export function shortcutKeyCaps(keys: string): string[] {
    return String(keys || '').split(/\s+/).filter(Boolean);
}
