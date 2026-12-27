/**
 * 图表时间轴压缩（去「休市缺口」）—— 第 1 步：映射表 / 算法 ✓
 *
 * 背景（用户 2026-12-26 截图）：`minibt/data/test/test.csv` 是 **5 分钟** 期货
 * 数据，日内只有 69 根真 K 线，却有 ~288 个时间槽（10:10→10:30、11:25→13:30、
 * 14:55→21:00、22:55→次日 09:00、周末…全是休市）。lightweight-charts 的时间轴
 * 是**按真实时间**排的 → 画布 3/4 是空白，K 线 / 成交量 / 指标看起来全在「断档」。
 *
 * 解法：把第 i 根 K 线画在 `t0 + i * step`（虚拟时间）上，同时留一张
 * 「虚拟 ↔ 真实」对照表 —— 坐标轴刻度、十字线、导出都查这张表回真实时间。
 *
 * ⚠ 这一步只提供**纯函数**（没有副作用，单测覆盖）。真正接线时要注意：
 *   1. 写入侧（K 线 / 成交量 / 指标线 / 标记）→ `toVirtual()`；
 *   2. 读取侧（`param.time` / `coordinateToTime`）→ `toReal()`；
 *   3. **画线 / 标记 / 预警这些会落盘的**：必须存**真实时间**（不能把虚拟
 *      时间写进 `drawings.json` / 告警里，否则下次打开就错位了 ✗）。
 */

export interface ChartTimeAxis {
    /** 真的压缩了吗（没有缺口 → false，调用方直接走原逻辑 ✓） */
    readonly compressed: boolean;
    /** 虚拟时间的步长（秒）= 原始时间间隔的众数 */
    readonly step: number;
    readonly count: number;
    /** 虚拟时间的起点（= 第一根的真实时间）✓ */
    readonly base: number;
    /** 真实时间 → 虚拟时间（不在表里 → 取最近的那一根）✓ */
    toVirtual(time: number): number;
    /** 虚拟时间 → 真实时间（超出范围 → 夹到首尾）✓ */
    toReal(time: number): number;
    /** 第 i 根的真实 / 虚拟时间 ✓ */
    realAt(index: number): number;
    virtualAt(index: number): number;
    readonly realTimes: number[];
    readonly virtualTimes: number[];
}

/** 一连串真实时间 → 映射表（没有缺口时 `compressed === false`）✓ */
export function buildTimeAxis(times: unknown, stepHint = 0): ChartTimeAxis {
    const list = (Array.isArray(times) ? times : [])
        .map((item) => Number(item))
        .filter((value) => Number.isFinite(value) && value > 0);
    const real: number[] = [];
    for (const value of list) {
        if (!real.length || value > real[real.length - 1]) real.push(value);
    }
    const count = real.length;
    const hint = Number(stepHint) > 0 ? Math.round(Number(stepHint)) : 0;
    // 步长 = 相邻间隔的**众数**（5 分钟数据里偶尔有 1 根缺口，min 会算错 ✗）
    const diffs: number[] = [];
    for (let i = 1; i < count; i += 1) diffs.push(real[i] - real[i - 1]);
    let step = hint;
    if (!step && diffs.length) {
        const counts = new Map<number, number>();
        for (const diff of diffs) {
            counts.set(diff, (counts.get(diff) || 0) + 1);
        }
        let best = diffs[0];
        let bestCount = 0;
        for (const [diff, times2] of counts) {
            if (times2 > bestCount || (times2 === bestCount && diff < best)) {
                best = diff;
                bestCount = times2;
            }
        }
        step = best;
    }
    if (!step) step = 60;
    const base = count ? real[0] : 0;
    const virtual: number[] = real.map((_value, index) => base + index * step);
    const compressed = diffs.some((diff) => diff > step * 1.5);

    const nearestIndex = (time: number): number => {
        if (!count) return 0;
        let low = 0;
        let high = count - 1;
        if (time <= real[0]) return 0;
        if (time >= real[count - 1]) return count - 1;
        while (low <= high) {
            const mid = (low + high) >> 1;
            if (real[mid] === time) return mid;
            if (real[mid] < time) low = mid + 1;
            else high = mid - 1;
        }
        // low = 第一根 >= time 的下标；high = 最后一根 < time → 取更近的 ✓
        if (low >= count) return count - 1;
        if (high < 0) return 0;
        return (real[low] - time) < (time - real[high]) ? low : high;
    };

    return {
        compressed,
        step,
        count,
        base,
        realTimes: real,
        virtualTimes: virtual,
        realAt(index: number): number {
            if (!count) return 0;
            const i = Math.max(0, Math.min(count - 1, Math.trunc(index) || 0));
            return real[i];
        },
        virtualAt(index: number): number {
            if (!count) return 0;
            const i = Math.max(0, Math.min(count - 1, Math.trunc(index) || 0));
            return virtual[i];
        },
        toVirtual(time: number): number {
            if (!count) return Number(time) || 0;
            const value = Number(time);
            if (!Number.isFinite(value)) return base;
            return virtual[nearestIndex(value)];
        },
        toReal(time: number): number {
            if (!count) return Number(time) || 0;
            const value = Number(time);
            if (!Number.isFinite(value)) return base;
            const index = Math.round((value - base) / step);
            const i = Math.max(0, Math.min(count - 1, index));
            // 正好在虚拟网格上 → 精确；否则按最近的那一根（十字线拖在两根中间）✓
            return real[i];
        },
    };
}

/** 这根 K 线序列需要压缩吗（只有真有缺口才压；连续数据零开销 ✓） */
export function needsTimeCompression(times: unknown): boolean {
    return buildTimeAxis(times).compressed;
}

/**
 * 设置页开关在 `localStorage` 的键（**本地图表 / 实时图表共用同一个** ✓）
 *
 * 值：`'1'` = 压缩，`'0'` = 不压。没写过 → 默认**开** ✓
 */
export const COMPRESS_GAPS_KEY = 'minibt.desk.chart.compressGaps';

/** 设置页的「去掉 K 线的休市空档」现在开着吗（默认开 ✓） */
export function readCompressGapsPref(): boolean {
    try {
        const raw = window.localStorage?.getItem(COMPRESS_GAPS_KEY);
        if (raw === null || raw === undefined || raw === '') return true;
        return raw !== '0' && raw !== 'false' && raw !== 'off';
    } catch {
        return true;
    }
}

/**
 * 一串 K 线 → 可直接用的时间轴（不能压 → `null`，调用方照旧 ✓）
 *
 * 条数对不上（有重复 / 非递增 → `count !== bars.length`）也返回 `null`：
 * 宁可画出空档，也别画错位 ✗
 */
export function axisForBars(
    bars: Array<{ time?: unknown }> | null | undefined, allowed = true,
): ChartTimeAxis | null {
    if (!allowed || !bars || !bars.length) return null;
    const axis = buildTimeAxis(bars.map((bar) => Number(bar && bar.time)));
    return (axis.compressed && axis.count === bars.length) ? axis : null;
}
