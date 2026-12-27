/**
 * 画线复制 / 粘贴剪贴板（模块内存 + localStorage 跨窗口共享）✓
 *
 * 保存的是完整序列化结构 `{type, points, options, pane?}`，包含自由手绘的
 * `pressure` 字段；粘贴时由 ToolBox 负责偏移与落盘。
 */
const KEY = 'minibt.desk.chart.drawingClipboard';
let memory: Array<Record<string, any>> = [];

function cloneItems(items: unknown): Array<Record<string, any>> {
    if (!Array.isArray(items)) return [];
    try {
        const parsed = JSON.parse(JSON.stringify(items));
        return Array.isArray(parsed) ? parsed : [];
    } catch {
        return [];
    }
}

export function copyDrawingClipboard(items: unknown[]): number {
    const cloned = cloneItems(items);
    if (!cloned.length) return 0;
    memory = cloned;
    try {
        if (typeof window !== 'undefined' && window.localStorage) {
            window.localStorage.setItem(KEY, JSON.stringify({
                items: cloned, at: Date.now(),
            }));
        }
    } catch { /* 存储禁用 / 超额：内存仍可粘贴 ✓ */ }
    return cloned.length;
}

export function readDrawingClipboard(): Array<Record<string, any>> {
    try {
        if (typeof window !== 'undefined' && window.localStorage) {
            const raw = window.localStorage.getItem(KEY);
            if (raw) {
                const data = JSON.parse(raw);
                const items = cloneItems(data?.items);
                if (items.length) {
                    memory = items;
                    return cloneItems(items);
                }
            }
        }
    } catch { /* ignore */ }
    return cloneItems(memory);
}

export function drawingClipboardCount(): number {
    return readDrawingClipboard().length;
}
