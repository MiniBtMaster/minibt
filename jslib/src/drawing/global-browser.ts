/** 第 6 轮 Item 6：全局画线浏览器（跨图表/合约筛选 + 批量操作）✓ */
import { DRAWING_TYPE_LABELS } from './tool-registry';

export interface BrowserRow {
    key: string;
    id: string;
    type: string;
    label: string;
    name?: string;
    tags?: string[];
    color?: string;
    group?: string;
    hidden?: boolean;
    locked?: boolean;
    sync?: string;
    pane?: string;
    alertCount?: number;
    updatedAt?: number;
    item?: Record<string, any>;
    [key: string]: any;
}

export interface BrowserFilters {
    query?: string;
    type?: string;
    tag?: string;
    color?: string;
    group?: string;
    alertState?: 'all' | 'alerted' | 'none';
    hiddenState?: 'all' | 'hidden' | 'visible';
    lockedState?: 'all' | 'locked' | 'unlocked';
    timeFrom?: number;
    timeTo?: number;
    key?: string;
}

function textOf(row: BrowserRow): string {
    const options = row.item?.options || {};
    const tags = Array.isArray(row.tags) ? row.tags
        : (Array.isArray(options.tags) ? options.tags : []);
    return [
        row.key, row.id, row.type, row.name, row.label, row.group,
        row.options?.text, options.text, options.name,
        DRAWING_TYPE_LABELS[row.type] || '', ...tags,
    ].filter(Boolean).join(' ').toLowerCase();
}

export function rowColor(row: BrowserRow): string {
    return String(row.color || row.item?.options?.lineColor
        || row.item?.options?.color || '').toLowerCase();
}

export function normalizeBrowserRow(raw: any): BrowserRow | null {
    if (!raw || typeof raw !== 'object') return null;
    const key = String(raw.key || '');
    if (!key) return null;
    const item = raw.item && typeof raw.item === 'object'
        ? raw.item as Record<string, any> : {};
    const options = item.options || {};
    const type = String(raw.type || item.type || '');
    const id = String(raw.id || item.id || '');
    const name = String(raw.name || item.name || options.name || '');
    const tags = Array.isArray(raw.tags) ? raw.tags.map(String)
        : (Array.isArray(options.tags) ? options.tags.map(String) : []);
    return {
        ...raw,
        key, id, type, name,
        label: String(raw.label || name || options.text
            || DRAWING_TYPE_LABELS[type] || type || id || '画线'),
        tags,
        color: String(raw.color || options.lineColor || ''),
        group: String(raw.group || options.group || ''),
        hidden: raw.hidden === true || item.hidden === true
            || options.hidden === true,
        locked: raw.locked === true || options.locked === true,
        alertCount: Number(raw.alertCount || 0) || 0,
        updatedAt: Number(raw.updatedAt || 0) || 0,
        item,
    };
}

export function filterBrowserRows(
    rows: unknown[], filters: BrowserFilters = {},
): BrowserRow[] {
    const query = String(filters.query || '').trim().toLowerCase();
    const type = String(filters.type || 'all').toLowerCase();
    const tag = String(filters.tag || '').trim().toLowerCase();
    const color = String(filters.color || '').trim().toLowerCase();
    const group = String(filters.group || '').trim();
    const key = String(filters.key || '').trim();
    const from = Number(filters.timeFrom);
    const to = Number(filters.timeTo);
    const out: BrowserRow[] = [];
    for (const raw of rows || []) {
        const row = normalizeBrowserRow(raw);
        if (!row) continue;
        if (query && !textOf(row).includes(query)) continue;
        if (type !== 'all' && type && row.type.toLowerCase() !== type) {
            continue;
        }
        if (tag && !(row.tags || []).some((item) =>
            String(item).toLowerCase() === tag)) continue;
        if (color && rowColor(row) !== color) continue;
        if (group && row.group !== group) continue;
        if (key && !row.key.toLowerCase().includes(key.toLowerCase())) {
            continue;
        }
        if (filters.alertState === 'alerted' && !((row.alertCount || 0) > 0)) continue;
        if (filters.alertState === 'none' && (row.alertCount || 0) > 0) continue;
        if (filters.hiddenState === 'hidden' && !row.hidden) continue;
        if (filters.hiddenState === 'visible' && row.hidden) continue;
        if (filters.lockedState === 'locked' && !row.locked) continue;
        if (filters.lockedState === 'unlocked' && row.locked) continue;
        if (Number.isFinite(from) && from > 0
                && (row.updatedAt || 0) < from) continue;
        if (Number.isFinite(to) && to > 0
                && (row.updatedAt || 0) > to) continue;
        out.push(row);
    }
    out.sort((a, b) => (b.updatedAt || 0) - (a.updatedAt || 0)
        || a.key.localeCompare(b.key));
    return out;
}

export function groupBrowserRows(rows: BrowserRow[]): Array<{
    key: string; rows: BrowserRow[];
}> {
    const map = new Map<string, BrowserRow[]>();
    for (const row of rows || []) {
        const list = map.get(row.key) || [];
        list.push(row);
        map.set(row.key, list);
    }
    return [...map.entries()].map(([key, list]) => ({ key, rows: list }));
}

export type BrowserBatchAction = 'hide' | 'show' | 'lock' | 'unlock'
    | 'delete';

/** 批量操作：返回受影响的完整画线列表（按 key 分组，可直接 save_drawings）✓ */
export function batchPatchBrowserRows(
    rows: BrowserRow[], selectedIds: string[], action: BrowserBatchAction,
): Record<string, Record<string, any>[]> {
    const selected = new Set((selectedIds || []).map(String));
    const byKey = new Map<string, Record<string, any>[]>();
    for (const row of rows || []) {
        const item = row.item ? JSON.parse(JSON.stringify(row.item)) : null;
        if (!item) continue;
        const list = byKey.get(row.key) || [];
        list.push(item);
        byKey.set(row.key, list);
    }
    const out: Record<string, Record<string, any>[]> = {};
    for (const [key, items] of byKey.entries()) {
        const next: Record<string, any>[] = [];
        for (const item of items) {
            const id = String(item.id || '');
            const hit = selected.has(id);
            if (hit && action === 'delete') continue;
            if (hit && (action === 'hide' || action === 'show')) {
                item.hidden = action === 'hide';
                item.options = { ...(item.options || {}),
                    hidden: action === 'hide' };
            }
            if (hit && (action === 'lock' || action === 'unlock')) {
                const locked = action === 'lock';
                item.options = { ...(item.options || {}), locked };
                item.locked = locked;
            }
            next.push(item);
        }
        const changed = next.length !== items.length
            || selected.size > 0;
        if (changed) out[key] = next;
    }
    return out;
}

export function rowsToCsv(rows: BrowserRow[]): string {
    const escape = (value: unknown) => {
        const text = String(value ?? '');
        return /[",\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
    };
    const lines = ['key,id,type,label,group,tags,color,hidden,locked,alerts'];
    for (const row of rows || []) {
        lines.push([
            row.key, row.id, row.type, row.label, row.group || '',
            (row.tags || []).join('|'), row.color || '',
            row.hidden ? '1' : '', row.locked ? '1' : '',
            row.alertCount || 0,
        ].map(escape).join(','));
    }
    return lines.join('\n');
}

export function rowsToJson(rows: BrowserRow[]): string {
    return JSON.stringify({
        format: 'minibt-drawings-browser',
        version: 1,
        exportedAt: new Date().toISOString(),
        rows: (rows || []).map((row) => ({
            key: row.key, id: row.id, type: row.type, label: row.label,
            group: row.group || '', tags: row.tags || [],
            color: row.color || '', hidden: !!row.hidden,
            locked: !!row.locked, alertCount: row.alertCount || 0,
            item: row.item || null,
        })),
    }, null, 2);
}
