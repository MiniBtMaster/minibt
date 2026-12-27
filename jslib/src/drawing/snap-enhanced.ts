/** 第 6 轮 Item 5：增强磁吸配置（实体/影线/指标/几何约束 + 每工具优先级）✓ */
export type SnapCategory = 'ohlc' | 'body' | 'wick' | 'drawing'
    | 'intersection' | 'indicator' | 'extra';

export interface SnapSettings {
    ohlc: boolean;
    body: boolean;
    wick: boolean;
    drawings: boolean;
    intersections: boolean;
    indicator: boolean;
    parallel: boolean;
    perpendicular: boolean;
    equidistant: boolean;
    priority: SnapCategory[];
}

export const SNAP_SETTINGS_KEY = 'minibt.desk.chart.snapSettings';

export const DEFAULT_SNAP_SETTINGS: SnapSettings = {
    ohlc: true,
    body: true,
    wick: true,
    drawings: true,
    intersections: true,
    indicator: true,
    parallel: false,
    perpendicular: false,
    equidistant: false,
    priority: ['ohlc', 'body', 'wick', 'drawing', 'intersection',
        'indicator', 'extra'],
};

export const SNAP_CATEGORY_LABELS: Record<SnapCategory, string> = {
    ohlc: 'K 线 OHLC',
    body: 'K 线实体（开/收）',
    wick: 'K 线影线（高/低）',
    drawing: '画线端点 / 边',
    intersection: '画线交点',
    indicator: '指标线 / 预警价',
    extra: '其它',
};

interface StoredSnap {
    global?: Partial<SnapSettings>;
    tools?: Record<string, Partial<SnapSettings>>;
}

function clone<T>(value: T): T {
    try { return JSON.parse(JSON.stringify(value)) as T; }
    catch { return value; }
}

function bool(value: unknown, fallback: boolean): boolean {
    return typeof value === 'boolean' ? value : fallback;
}

export function normalizeSnapSettings(
    raw: unknown, base: SnapSettings = DEFAULT_SNAP_SETTINGS,
): SnapSettings {
    const data = raw && typeof raw === 'object'
        ? raw as Record<string, any> : {};
    const out: SnapSettings = {
        ohlc: bool(data.ohlc, base.ohlc),
        body: bool(data.body, base.body),
        wick: bool(data.wick, base.wick),
        drawings: bool(data.drawings, base.drawings),
        intersections: bool(data.intersections, base.intersections),
        indicator: bool(data.indicator, base.indicator),
        parallel: bool(data.parallel, base.parallel),
        perpendicular: bool(data.perpendicular, base.perpendicular),
        equidistant: bool(data.equidistant, base.equidistant),
        priority: Array.isArray(data.priority)
            ? data.priority.filter((item: unknown) =>
                typeof item === 'string'
                && (DEFAULT_SNAP_SETTINGS.priority as string[])
                    .includes(item))
                .filter((item: string, idx: number, arr: string[]) =>
                    arr.indexOf(item) === idx)
            : clone(base.priority),
    };
    for (const item of DEFAULT_SNAP_SETTINGS.priority) {
        if (!out.priority.includes(item)) out.priority.push(item);
    }
    return out;
}

function loadStored(): StoredSnap {
    try {
        const raw = window.localStorage?.getItem(SNAP_SETTINGS_KEY);
        return raw ? JSON.parse(raw) : {};
    } catch { return {}; }
}

function saveStored(data: StoredSnap): void {
    try {
        window.localStorage?.setItem(SNAP_SETTINGS_KEY,
            JSON.stringify(data));
    } catch { /* ignore */ }
}

export function getGlobalSnapSettings(): SnapSettings {
    const data = loadStored();
    return normalizeSnapSettings(data.global || {});
}

export function getSnapSettingsForTool(toolType?: string): SnapSettings {
    const data = loadStored();
    const base = normalizeSnapSettings(data.global || {});
    const type = String(toolType || '').trim();
    if (!type || !data.tools?.[type]) return base;
    return normalizeSnapSettings(data.tools[type], base);
}

export function setSnapSettings(
    patch: Partial<SnapSettings>, toolType?: string,
): SnapSettings {
    const data = loadStored();
    const type = String(toolType || '').trim();
    if (type) {
        const current = getSnapSettingsForTool(type);
        const next = normalizeSnapSettings(patch, current);
        data.tools = { ...(data.tools || {}), [type]: next };
        saveStored(data);
        return next;
    }
    const current = normalizeSnapSettings(
        { ...(data.global || {}) }, DEFAULT_SNAP_SETTINGS);
    const next = normalizeSnapSettings(patch, current);
    data.global = next;
    saveStored(data);
    return next;
}

export function clearSnapSettings(toolType?: string): void {
    const data = loadStored();
    const type = String(toolType || '').trim();
    if (type && data.tools) delete data.tools[type];
    else if (!type) data.global = {};
    saveStored(data);
}

/** OHLC 子集：按 body / wick / ohlc 开关决定可吸附价格 ✓ */
export function ohlcSnapValues(
    bar: { open?: number; high?: number; low?: number; close?: number },
    settings: SnapSettings,
): number[] {
    const out: number[] = [];
    const add = (value: unknown) => {
        const n = Number(value);
        if (Number.isFinite(n) && !out.includes(n)) out.push(n);
    };
    if (settings.ohlc) {
        add(bar?.open); add(bar?.high); add(bar?.low); add(bar?.close);
    } else {
        if (settings.body) { add(bar?.open); add(bar?.close); }
        if (settings.wick) { add(bar?.high); add(bar?.low); }
    }
    return out;
}

/** 按优先级分类拼接候选价格（同价去重，先出现的分类优先）✓ */
export function orderSnapValues(
    groups: Partial<Record<SnapCategory, readonly number[]>>,
    priority: readonly SnapCategory[] = DEFAULT_SNAP_SETTINGS.priority,
): number[] {
    const out: number[] = [];
    const seen = new Set<number>();
    const order = priority.length ? priority : DEFAULT_SNAP_SETTINGS.priority;
    for (const category of order) {
        for (const raw of groups[category] || []) {
            const n = Number(raw);
            if (!Number.isFinite(n) || seen.has(n)) continue;
            seen.add(n);
            out.push(n);
        }
    }
    return out;
}

export interface ScreenPoint { x: number; y: number }

function sub(a: ScreenPoint, b: ScreenPoint): ScreenPoint {
    return { x: a.x - b.x, y: a.y - b.y };
}
function dot(a: ScreenPoint, b: ScreenPoint): number {
    return a.x * b.x + a.y * b.y;
}
function length(a: ScreenPoint): number {
    return Math.hypot(a.x, a.y);
}

/** 平行 / 垂直 / 等距投影（像素坐标）✓ */
export function projectionSnap(
    point: ScreenPoint, anchor: ScreenPoint,
    refA: ScreenPoint, refB: ScreenPoint,
    mode: 'parallel' | 'perpendicular' | 'equidistant',
): ScreenPoint | null {
    const dir = sub(refB, refA);
    const len = length(dir);
    if (!(len > 1e-9)) return null;
    const ux = dir.x / len, uy = dir.y / len;
    const rel = sub(point, anchor);
    if (mode === 'parallel') {
        const t = rel.x * ux + rel.y * uy;
        return { x: anchor.x + ux * t, y: anchor.y + uy * t };
    }
    if (mode === 'perpendicular') {
        const px = -uy, py = ux;
        const t = rel.x * px + rel.y * py;
        return { x: anchor.x + px * t, y: anchor.y + py * t };
    }
    // 等距：沿用参考线段长度，方向取鼠标相对锚点的投影符号
    const sign = (rel.x * ux + rel.y * uy) >= 0 ? 1 : -1;
    return {
        x: anchor.x + ux * len * sign,
        y: anchor.y + uy * len * sign,
    };
}

/** 求鼠标点到某条线段的投影（用于吸附最近画线边）✓ */
export function nearestSegmentProjection(
    point: ScreenPoint, a: ScreenPoint, b: ScreenPoint,
): { point: ScreenPoint; distance: number } | null {
    const ab = sub(b, a);
    const l2 = dot(ab, ab);
    if (!(l2 > 1e-9)) return null;
    const ap = sub(point, a);
    const t = Math.max(0, Math.min(1, dot(ap, ab) / l2));
    const hit = { x: a.x + ab.x * t, y: a.y + ab.y * t };
    const dx = point.x - hit.x, dy = point.y - hit.y;
    return { point: hit, distance: Math.hypot(dx, dy) };
}

if (typeof window !== 'undefined') {
    (window as any).__snapEnhanced = {
        projectionSnap, orderSnapValues, normalizeSnapSettings,
    };
}
