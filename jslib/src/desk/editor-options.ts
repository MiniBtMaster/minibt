/**
 * 编辑器外观 / 行为设置（从 settings 字典取值，集中归一化 ✓ 2026-12-24）
 *
 * 默认值保持和改造前一致：自动换行 / 行号 / 高亮当前行 / 括号自动闭合 开，
 * 缩进宽度 4，小地图关 ✓
 */
export interface EditorSurfaceOptions {
    wordWrap?: boolean;
    lineNumbers?: boolean;
    highlightLine?: boolean;
    autoCloseBrackets?: boolean;
    tabSize?: number;
    minimap?: boolean;
}

function bool(value: unknown, fallback: boolean): boolean {
    if (value === undefined || value === null) return fallback;
    if (typeof value === 'string') {
        const text = value.trim().toLowerCase();
        if (text === 'false' || text === '0' || text === 'off' || !text) {
            return false;
        }
        if (text === 'true' || text === '1' || text === 'on') return true;
    }
    return !!value;
}

export function clampEditorTabSize(value: unknown): number {
    const number = Number(value);
    if (!Number.isFinite(number) || number <= 0) return 4;
    return Math.min(8, Math.max(2, Math.round(number)));
}

export function editorOptionsFromSettings(
    values: Record<string, unknown> | null | undefined,
): EditorSurfaceOptions {
    const data = values || {};
    return {
        wordWrap: bool(data.editor_word_wrap, true),
        lineNumbers: bool(data.editor_line_numbers, true),
        highlightLine: bool(data.editor_highlight_line, true),
        autoCloseBrackets: bool(data.editor_auto_close_brackets, true),
        tabSize: clampEditorTabSize(data.editor_tab_size ?? 4),
        minimap: bool(data.editor_minimap, false),
    };
}

/** 只覆盖 settings 里出现的键（局部设置补丁不会把其它项重置 ✓） */
export function mergeEditorOptions(
    current: EditorSurfaceOptions,
    values: Record<string, unknown> | null | undefined,
): EditorSurfaceOptions {
    const data = values || {};
    const full = editorOptionsFromSettings(data);
    const next: EditorSurfaceOptions = { ...current };
    if ('editor_word_wrap' in data) next.wordWrap = full.wordWrap;
    if ('editor_line_numbers' in data) next.lineNumbers = full.lineNumbers;
    if ('editor_highlight_line' in data) next.highlightLine = full.highlightLine;
    if ('editor_auto_close_brackets' in data) {
        next.autoCloseBrackets = full.autoCloseBrackets;
    }
    if ('editor_tab_size' in data) next.tabSize = full.tabSize;
    if ('editor_minimap' in data) next.minimap = full.minimap;
    return next;
}

/** 判断一批 settings 里是否含编辑器外观 / 行为键 ✓ */
export function hasEditorSurfaceSettings(
    values: Record<string, unknown> | null | undefined,
): boolean {
    const data = values || {};
    return [
        'editor_word_wrap', 'editor_line_numbers', 'editor_highlight_line',
        'editor_auto_close_brackets', 'editor_tab_size', 'editor_minimap',
    ].some((key) => key in data);
}
