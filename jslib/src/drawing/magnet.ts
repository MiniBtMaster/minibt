/** O2 画线三档磁吸（对齐 Talyx magnet.ts 语义）✓ */
export type MagnetMode = 'off' | 'weak' | 'strong';

export const DEFAULT_WEAK_RANGE = 30;
export const DEFAULT_STRONG_RANGE = 120;
export const MAX_MAGNET_RANGE = 500;

export type MagnetTarget = 'ohlc' | 'ohlc-drawings' | 'ohlc-intersections';

export interface MagnetConfig {
    mode: MagnetMode;
    weak: number;
    strong: number;
    target: MagnetTarget;
}

export const DEFAULT_MAGNET_CONFIG: MagnetConfig = {
    mode: 'off',
    weak: DEFAULT_WEAK_RANGE,
    strong: DEFAULT_STRONG_RANGE,
    target: 'ohlc',
};

export function normalizeMagnetTarget(value: unknown): MagnetTarget {
    const text = String(value || '').trim().toLowerCase();
    if (text === 'ohlc-drawings' || text === 'drawings'
            || text === 'endpoints' || text === 'ohlc+drawings') {
        return 'ohlc-drawings';
    }
    if (text === 'ohlc-intersections' || text === 'intersections'
            || text === 'ohlc+intersections') {
        return 'ohlc-intersections';
    }
    return 'ohlc';
}

export function normalizeMagnetMode(value: unknown): MagnetMode {
    const mode = String(value || '').trim().toLowerCase();
    return mode === 'weak' || mode === 'strong' ? mode : 'off';
}

export function clampMagnetRange(value: unknown): number | null {
    const n = Number(value);
    if (!Number.isFinite(n)) return null;
    return Math.min(MAX_MAGNET_RANGE, Math.max(0, Math.round(n)));
}

export function normalizeMagnetConfig(raw: unknown): MagnetConfig {
    const data = raw && typeof raw === 'object'
        ? raw as Record<string, unknown> : {};
    const mode = normalizeMagnetMode(data.mode);
    const weak = clampMagnetRange(data.weak);
    const strongRaw = clampMagnetRange(data.strong);
    const weakRange = weak === null ? DEFAULT_WEAK_RANGE : weak;
    const strongRange = Math.max(weakRange,
        strongRaw === null ? DEFAULT_STRONG_RANGE : strongRaw);
    const target = normalizeMagnetTarget(data.target);
    return { mode, weak: weakRange, strong: strongRange, target };
}

export function magnetRange(
    magnet: MagnetMode | string,
    weakRange = DEFAULT_WEAK_RANGE,
    strongRange = DEFAULT_STRONG_RANGE,
): number {
    const mode = normalizeMagnetMode(magnet);
    if (mode === 'off') return 0;
    const weak = clampMagnetRange(weakRange) ?? DEFAULT_WEAK_RANGE;
    const strong = clampMagnetRange(strongRange) ?? DEFAULT_STRONG_RANGE;
    return mode === 'strong' ? Math.max(weak, strong) : weak;
}

/** 最近 OHLC 价格（像素距离在 range 内才吸附；0 / 无命中返回 null）✓ */
export function magnetSnap(
    values: readonly number[],
    y: number,
    yOf: (price: number) => number | null,
    range: number,
): number | null {
    const reach = Number(range);
    if (!(reach > 0) || !Number.isFinite(Number(y))) return null;
    let best: number | null = null;
    let distance = Infinity;
    for (const value of values) {
        const price = Number(value);
        if (!Number.isFinite(price)) continue;
        const at = yOf(price);
        if (at === null || at === undefined || !Number.isFinite(Number(at))) {
            continue;
        }
        const gap = Math.abs(Number(at) - Number(y));
        if (gap < distance) {
            distance = gap;
            best = price;
        }
    }
    return best !== null && distance <= reach ? best : null;
}

/** 两线段交点（像素坐标）；平行 / 延长线外返回 null ✓ */
export function lineIntersection(
    a: {x: number; y: number}, b: {x: number; y: number},
    c: {x: number; y: number}, d: {x: number; y: number},
): {x: number; y: number} | null {
    const r = { x: b.x - a.x, y: b.y - a.y };
    const s = { x: d.x - c.x, y: d.y - c.y };
    const denom = r.x * s.y - r.y * s.x;
    if (Math.abs(denom) < 1e-9) return null;
    const t = ((c.x - a.x) * s.y - (c.y - a.y) * s.x) / denom;
    const u = ((c.x - a.x) * r.y - (c.y - a.y) * r.x) / denom;
    if (t < 0 || t > 1 || u < 0 || u > 1) return null;
    return { x: a.x + r.x * t, y: a.y + r.y * t };
}
