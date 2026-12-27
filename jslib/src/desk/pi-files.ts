/** PI 回答完成后的「文件已更改」摘要（Trae 风格卡片）✓ */
export interface PiFileChange {
    path: string;
    name: string;
    relative: string;
    added: number;
    removed: number;
    line: number;
    checkpoint: string;
}

function basename(path: string): string {
    const parts = String(path || '').split(/[\\/]/).filter(Boolean);
    return parts[parts.length - 1] || String(path || '');
}

export function normalizeFileChanges(value: unknown): PiFileChange[] {
    const rows = Array.isArray(value) ? value : [];
    const map = new Map<string, PiFileChange>();
    const order: string[] = [];
    for (const item of rows) {
        if (!item || typeof item !== 'object') continue;
        const row = item as Record<string, unknown>;
        const path = String(row.path || '').trim();
        if (!path) continue;
        const key = path.replace(/\\/g, '/').toLowerCase();
        const added = Math.max(0, Math.floor(Number(row.added) || 0));
        const removed = Math.max(0, Math.floor(Number(row.removed) || 0));
        const existing = map.get(key);
        if (existing) {
            existing.added += added;
            existing.removed += removed;
            if (Number(row.line) >= 0 && Number.isFinite(Number(row.line))) {
                existing.line = Math.max(0, Math.floor(Number(row.line)));
            }
            if (row.checkpoint) existing.checkpoint = String(row.checkpoint);
            continue;
        }
        const relative = String(row.relative || path);
        const entry: PiFileChange = {
            path,
            name: String(row.name || basename(path)),
            relative,
            added,
            removed,
            line: Math.max(0, Math.floor(Number(row.line) || 0)),
            checkpoint: String(row.checkpoint || ''),
        };
        map.set(key, entry);
        order.push(key);
    }
    return order.map((key) => map.get(key)!);
}

export function fileChangeTotals(files: PiFileChange[]): {
    count: number; added: number; removed: number;
} {
    let added = 0;
    let removed = 0;
    for (const file of files || []) {
        added += Math.max(0, Number(file.added) || 0);
        removed += Math.max(0, Number(file.removed) || 0);
    }
    return {count: (files || []).length, added, removed};
}
