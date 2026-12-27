/**
 * 编辑器键位方案（设置 → 编辑器 → 键位方案 ✓ 2026-12-24）
 *
 * 不换 CodeMirror 引擎，只换键位层：
 *   - `default`：保留当前已习惯的自定义键位 + CodeMirror 官方 keymap
 *   - `vscode`：在 `default` 之上补齐 VS Code 高频键位
 *     （Ctrl+G 跳行 / Ctrl+H 替换 / Ctrl+Shift+L 选所有相同词 / F8 下一个诊断）
 *
 * Vim 模式需要额外依赖且默认关闭，按计划放到后续版本（不在本文件伪造）✓
 */
export type KeymapPreset = 'default' | 'vscode' | 'vim';

export interface KeymapPresetOption {
    value: KeymapPreset;
    label: string;
    hint: string;
}

export const KEYMAP_PRESETS: KeymapPresetOption[] = [
    { value: 'default', label: 'Default（当前默认）',
      hint: '保留现有自定义键位 + CodeMirror 官方键位' },
    { value: 'vscode', label: 'VS Code 风格',
      hint: '额外对齐 VS Code 高频键位（Ctrl+G / Ctrl+H / Ctrl+Shift+L / F8）' },
    { value: 'vim', label: 'Vim（懒加载）',
      hint: 'Normal / Insert / Visual、dw / ciw / 搜索等日常操作；单独 chunk，默认关闭' },
];

export function normalizeKeymapPreset(value: unknown): KeymapPreset {
    const text = String(value || '').trim().toLowerCase();
    if (text === 'vscode') return 'vscode';
    if (text === 'vim') return 'vim';
    return 'default';
}

export function keymapPresetLabel(value: unknown): string {
    const preset = normalizeKeymapPreset(value);
    return KEYMAP_PRESETS.find((item) => item.value === preset)?.label
        || KEYMAP_PRESETS[0].label;
}
