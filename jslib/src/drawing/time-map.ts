/**
 * 时间轴压缩（去休市缺口）—— 画线 / 标记的**时间映射注册表**
 *
 * 画线 / 标记落盘一律存 **真实时间**（跨周期的锚）；但压缩后图表的 time scale
 * 用的是**画布时间**（等距虚拟时间：`base + i * step`）→
 *
 *   写（图表 → 存储）：`param.time` / `series.data()` 给的是画布时间
 *                      → `realTimeOf(chart, t)` 换回真实时间再存 ✓
 *   读（存储 → 图表）：`point.time` 是真实时间，交给 `timeToCoordinate()`
 *                      之前 → `chartTimeOf(chart, t)` 换成画布时间 ✓
 *
 * ★ 映射**按 chart 注册**（WeakMap）：多布局每格 / 每页各自一套，互不影响 ✓
 *   没注册（没压缩 / 没接的图表）→ 原样返回，零开销 ✓
 */
export interface ChartTimeMap {
    /** 真实时间 → 画布时间 */
    toChart?: (time: number) => number;
    /** 画布时间 → 真实时间 */
    toReal?: (time: number) => number;
}

const MAPS = new WeakMap<object, ChartTimeMap>();

/** 注册 / 清掉某张图的时间映射（`null` = 清掉）✓ */
export function setChartTimeMap(chart: unknown,
                                map: ChartTimeMap | null): void {
    if (!chart || typeof chart !== 'object') return;
    if (!map || (!map.toChart && !map.toReal)) {
        MAPS.delete(chart as object);
        return;
    }
    MAPS.set(chart as object, map);
}

function convert(fn: ((time: number) => number) | undefined,
                 time: unknown): unknown {
    if (typeof fn !== 'function' || time === null || time === undefined) {
        return time;
    }
    const value = Number(time);
    if (!Number.isFinite(value) || value <= 0) return time;
    try {
        const mapped = Number(fn(value));
        return Number.isFinite(mapped) ? mapped : time;
    } catch {
        return time;
    }
}

/** 真实时间 → 画布时间（没注册 → 原样）✓ */
export function chartTimeOf(chart: unknown, time: unknown): any {
    if (!chart || typeof chart !== 'object') return time;
    const map = MAPS.get(chart as object);
    return convert(map && map.toChart, time);
}

/** 画布时间 → 真实时间（没注册 → 原样）✓ */
export function realTimeOf(chart: unknown, time: unknown): any {
    if (!chart || typeof chart !== 'object') return time;
    const map = MAPS.get(chart as object);
    return convert(map && map.toReal, time);
}

/** 这张图压不压（测试 / 排障用 ✓） */
export function chartTimeMapped(chart: unknown): boolean {
    return !!(chart && typeof chart === 'object'
        && MAPS.get(chart as object));
}
