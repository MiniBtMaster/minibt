/** 第 6 轮 Item 1：画线样式预设 / 主题方案（多套、按工具、导入导出、排序）✓ */
import {
    DrawingStyleDefaults,
    getAllToolDrawingDefaults,
    getDrawingDefaults, getDrawingDefaultsFor,
    getToolDrawingDefaults, normalizeDrawingDefaults,
    replaceToolDrawingDefaults, saveDrawingDefaults,
    saveToolDrawingDefaults,
} from './options';

export interface DrawingStylePreset {
    id: string;
    name: string;
    /** 空 = 全局方案；否则只作用于该工具类型 ✓ */
    toolType?: string;
    defaults: DrawingStyleDefaults & Record<string, any>;
    createdAt: number;
    order: number;
}

const PRESETS_KEY = 'minibt.desk.chart.drawingStylePresets';
const ACTIVE_KEY = 'minibt.desk.chart.drawingStylePresetActive';

const STYLE_EXTRA_KEYS = [
    'fillColor', 'textColor', 'backgroundColor', 'fontSize',
    'fontWeight', 'fontStyle', 'textAlign', 'borderRadius', 'shadow',
    'bodyUp', 'bodyDown', 'upColor', 'downColor', 'showLabels',
] as const;

let presets: DrawingStylePreset[] = [];
let loaded = false;

function clone<T>(value: T): T {
    try { return JSON.parse(JSON.stringify(value)) as T; }
    catch { return value; }
}

function cleanDefaults(raw: unknown): DrawingStyleDefaults
        & Record<string, any> {
    const base = normalizeDrawingDefaults(raw);
    const data = raw && typeof raw === 'object'
        ? raw as Record<string, any> : {};
    const out: DrawingStyleDefaults & Record<string, any> = { ...base };
    for (const key of STYLE_EXTRA_KEYS) {
        if (data[key] !== undefined && data[key] !== null && data[key] !== '') {
            out[key] = clone(data[key]);
        }
    }
    return out;
}

function normalizePreset(raw: unknown, index = 0): DrawingStylePreset | null {
    if (!raw || typeof raw !== 'object') return null;
    const data = raw as Record<string, any>;
    const name = String(data.name || '').trim();
    if (!name) return null;
    const id = String(data.id || '').trim()
        || `preset-${Date.now().toString(36)}-${index}`;
    const toolType = String(data.toolType || '').trim();
    const order = Number.isFinite(Number(data.order))
        ? Number(data.order) : index;
    return {
        id, name,
        ...(toolType ? { toolType } : {}),
        defaults: cleanDefaults(data.defaults),
        createdAt: Number(data.createdAt) || Date.now(),
        order,
    };
}

function persist(): void {
    try {
        window.localStorage?.setItem(PRESETS_KEY, JSON.stringify(presets));
    } catch { /* ignore */ }
}

export function loadStylePresets(): DrawingStylePreset[] {
    if (loaded) return presets;
    loaded = true;
    try {
        const raw = window.localStorage?.getItem(PRESETS_KEY);
        const parsed = raw ? JSON.parse(raw) : [];
        if (Array.isArray(parsed)) {
            presets = parsed.map((row, index) =>
                normalizePreset(row, index)).filter(Boolean) as DrawingStylePreset[];
        }
    } catch { presets = []; }
    presets.sort((a, b) => a.order - b.order);
    return presets;
}

export function listStylePresets(toolType?: string): DrawingStylePreset[] {
    const all = loadStylePresets();
    const type = String(toolType || '').trim();
    if (!type) return all.map((row) => clone(row));
    return all.filter((row) => !row.toolType || row.toolType === type)
        .map((row) => clone(row));
}

export function saveStylePreset(input: {
    id?: string; name: string; toolType?: string;
    defaults?: Record<string, any>;
}): DrawingStylePreset | null {
    const all = loadStylePresets();
    const name = String(input?.name || '').trim();
    if (!name) return null;
    const id = String(input?.id || '').trim()
        || `preset-${Date.now().toString(36)}-${Math.random()
            .toString(36).slice(2, 6)}`;
    const toolType = String(input?.toolType || '').trim();
    const existing = all.find((row) => row.id === id);
    const defaults = cleanDefaults(input?.defaults
        ?? existing?.defaults
        ?? (toolType ? getDrawingDefaultsFor(toolType) : getDrawingDefaults()));
    if (existing) {
        existing.name = name;
        existing.toolType = toolType || undefined;
        existing.defaults = defaults;
    } else {
        all.push({
            id, name,
            ...(toolType ? { toolType } : {}),
            defaults,
            createdAt: Date.now(),
            order: all.length ? Math.max(...all.map((r) => r.order)) + 1
                : 0,
        });
    }
    all.sort((a, b) => a.order - b.order);
    all.forEach((row, index) => { row.order = index; });
    presets = all;
    persist();
    return clone(existing || all[all.length - 1]);
}

export function deleteStylePreset(id: string): boolean {
    const all = loadStylePresets();
    const index = all.findIndex((row) => row.id === String(id || ''));
    if (index < 0) return false;
    all.splice(index, 1);
    all.forEach((row, idx) => { row.order = idx; });
    presets = all;
    persist();
    return true;
}

export function reorderStylePresets(ids: string[]): DrawingStylePreset[] {
    const all = loadStylePresets();
    const byId = new Map(all.map((row) => [row.id, row]));
    const next: DrawingStylePreset[] = [];
    for (const id of ids || []) {
        const row = byId.get(String(id));
        if (row && !next.includes(row)) next.push(row);
    }
    for (const row of all) if (!next.includes(row)) next.push(row);
    next.forEach((row, index) => { row.order = index; });
    presets = next;
    persist();
    return listStylePresets();
}

/** 捕获当前样式（全局或某工具）为预设 ✓ */
export function captureCurrentStylePreset(
    name: string, toolType?: string,
): DrawingStylePreset | null {
    const type = String(toolType || '').trim();
    const defaults = cleanDefaults(type
        ? getDrawingDefaultsFor(type) : getDrawingDefaults());
    return saveStylePreset({ name, toolType: type || undefined, defaults });
}

export function applyStylePreset(
    id: string, options?: { toolType?: string },
): DrawingStylePreset | null {
    const preset = loadStylePresets().find((row) =>
        row.id === String(id || ''));
    if (!preset) return null;
    const targetType = String(options?.toolType || preset.toolType || '')
        .trim();
    if (targetType) {
        saveToolDrawingDefaults(targetType, clone(preset.defaults));
    } else {
        saveDrawingDefaults(clone(preset.defaults));
        // 把非全局专属样式字段保留到全局默认工具默认里，便于下次读取
        const extra: Record<string, any> = {};
        for (const key of STYLE_EXTRA_KEYS) {
            if ((preset.defaults as any)[key] !== undefined) {
                extra[key] = clone((preset.defaults as any)[key]);
            }
        }
        if (Object.keys(extra).length) {
            saveToolDrawingDefaults('', extra);
        }
    }
    try { window.localStorage?.setItem(ACTIVE_KEY, preset.id); }
    catch { /* ignore */ }
    return clone(preset);
}

export function activeStylePresetId(): string {
    try {
        return String(window.localStorage?.getItem(ACTIVE_KEY) || '');
    } catch { return ''; }
}

export function setActiveStylePreset(id: string): void {
    try {
        if (id) window.localStorage?.setItem(ACTIVE_KEY, String(id));
        else window.localStorage?.removeItem(ACTIVE_KEY);
    } catch { /* ignore */ }
}

export function exportStylePresetsJson(): string {
    return JSON.stringify({
        format: 'minibt-drawing-style-presets',
        version: 1,
        exportedAt: new Date().toISOString(),
        presets: listStylePresets(),
        toolDefaults: getAllToolDrawingDefaults(),
    }, null, 2);
}

/** 导入预设：按 id 合并，返回新增/更新数量 ✓ */
export function importStylePresetsJson(
    text: string, mode: 'merge' | 'replace' = 'merge',
): { ok: boolean; added: number; updated: number; error?: string } {
    try {
        const parsed = JSON.parse(String(text || ''));
        const rows = Array.isArray(parsed)
            ? parsed
            : (parsed && Array.isArray(parsed.presets) ? parsed.presets : []);
        if (!Array.isArray(rows)) {
            return { ok: false, added: 0, updated: 0, error: '预设格式不正确' };
        }
        const all = mode === 'replace' ? [] : loadStylePresets();
        let added = 0, updated = 0;
        rows.forEach((raw: any, index: number) => {
            const item = normalizePreset(raw, index);
            if (!item) return;
            const found = all.findIndex((row) => row.id === item.id
                || (row.name === item.name && row.toolType === item.toolType));
            if (found >= 0) {
                all[found] = { ...item, order: all[found].order };
                updated += 1;
            } else {
                all.push({ ...item, order: all.length });
                added += 1;
            }
        });
        all.sort((a, b) => a.order - b.order);
        all.forEach((row, index) => { row.order = index; });
        presets = all;
        persist();
        if (parsed && parsed.toolDefaults
                && typeof parsed.toolDefaults === 'object') {
            replaceToolDrawingDefaults(parsed.toolDefaults);
        }
        return { ok: true, added, updated };
    } catch (error) {
        return { ok: false, added: 0, updated: 0, error: String(error) };
    }
}

/** 测试用：重置内存缓存（不触发磁盘）✓ */
export function resetStylePresetCache(): void {
    loaded = false;
    presets = [];
    void getToolDrawingDefaults;
}
