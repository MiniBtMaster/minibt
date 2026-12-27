/**
 * ExportHistory — 导出历史菜单（报价页 / 看盘页共用 ✓）
 *
 *   ┌ q.csv  · 2 行 · 2026-10-18 13:18:03        ✕ ┐
 *   │ a.csv  · 1 行 · 2026-10-18 13:17:55        ✕ │
 *   ├───────────────────────────────────────────────┤
 *   │ 📂 打开导出文件夹                              │
 *   │ 🗑 清空历史                                    │
 *   └───────────────────────────────────────────────┘
 *
 * 点条目 = 用系统程序打开该文件（Qt → `QDesktopServices`，见后端 `open_export`）✓
 */
import { showMenuBelow, type MenuItem } from './menu';

export interface ExportRow {
    path: string;
    name?: string;
    rows?: number;
    at?: string;
    format?: string;
    /** 后端 `exports` 补丁回填：文件是否还在 / 大小（字节）✓ */
    exists?: boolean;
    size?: number;
}

export interface ExportHistoryHooks {
    /** 打开某个导出文件（`folder=true` → 打开所在文件夹） */
    onOpen?: (path: string, folder?: boolean) => void;
    /** 删除一条记录（只删记录，文件还在 ✓） */
    onDelete?: (path: string) => void;
    /** 清空历史（文件不动 ✓） */
    onClear?: () => void;
    /** 清理文件已缺失的失效记录（`missing_only` 后端清理） ✓ */
    onRemoveMissing?: () => void;
    /** 数量上限（默认 10 条 ✓） */
    limit?: number;
}

function exportSizeText(bytes: number): string {
    const value = Math.max(0, Number(bytes) || 0);
    if (value >= 1024 * 1024) {
        return `${(value / (1024 * 1024)).toFixed(1)}MB`;
    }
    if (value >= 1024) return `${(value / 1024).toFixed(1)}KB`;
    return `${value}B`;
}

export function buildExportHistoryItems(
    items: ExportRow[] | undefined,
    hooks: ExportHistoryHooks = {},
): MenuItem[] {
    const rows = (items || []).slice(0, hooks.limit ?? 10);
    if (!rows.length) {
        return [{ label: '（还没有导出过文件）', disabled: true }];
    }
    const menu: MenuItem[] = rows.map((item) => {
        const missing = item.exists === false;
        const status = missing
            ? '  · ⚠ 文件缺失'
            : (item.exists === true && Number(item.size) > 0
                ? `  · ${exportSizeText(Number(item.size))}` : '');
        return {
            label: `${missing ? '⚠ ' : ''}${item.name || item.path}`
                + (item.format ? `  · ${String(item.format).toUpperCase()}` : '')
                + (item.rows ? `  · ${item.rows} 行` : '')
                + (item.at ? `  · ${item.at}` : '')
                + status,
            title: missing
                ? '导出记录对应的文件已被移动 / 删除'
                : '打开该导出文件',
            run: () => hooks.onOpen?.(item.path),
            onDelete: hooks.onDelete
                ? () => hooks.onDelete?.(item.path) : undefined,
        };
    });
    const missingCount = rows.filter((item) => item.exists === false).length;
    menu.push({ label: '📂 打开导出文件夹', separator: true,
                run: () => hooks.onOpen?.(rows[0].path, true) });
    if (missingCount && hooks.onRemoveMissing) {
        menu.push({
            label: `⚠ 清理失效记录（${missingCount}）`,
            title: '删除文件已缺失的导出记录（文件还在的记录保留）',
            run: () => hooks.onRemoveMissing?.(),
        });
    }
    if (hooks.onClear) {
        menu.push({ label: '🗑 清空历史', run: () => hooks.onClear?.() });
    }
    return menu;
}

export function showExportHistory(
    anchor: HTMLElement | null,
    items: ExportRow[] | undefined,
    hooks: ExportHistoryHooks = {},
): void {
    if (!anchor) return;
    showMenuBelow(anchor, buildExportHistoryItems(items, hooks));
}
