/** O8 画线事件统计 / 价格挖掘：触碰次数、实时距离、突破后涨跌幅 ✓ */
export interface EventStatsBar {
    time?: number | string;
    open?: number;
    high?: number;
    low?: number;
    close?: number;
    volume?: number;
}

export interface EventStatsPoint {
    time?: unknown;
    logical?: number;
    price?: number;
}

export interface DrawingEventStats {
    linePrice: number | null;
    lastPrice: number | null;
    distance: number | null;
    distancePct: number | null;
    touchCount: number;
    touchVolumeRatio: number | null;
    breakoutCount: number;
    upBreakouts: number;
    downBreakouts: number;
    followThrough5: number | null;
    followThrough10: number | null;
    followThrough20: number | null;
    /** Item 9：假突破 / 回踩 / 量能确认 / Delta / 图上标记索引 ✓ */
    falseBreakouts: number;
    retestCount: number;
    volumeConfirmedBreakouts: number;
    touchDeltaRatio: number | null;
    touchIndexes: number[];
    breakoutIndexes: number[];
    falseBreakoutIndexes: number[];
    retestIndexes: number[];
    summary: string;
}

export const EVENT_STATS_TYPES = new Set([
    'HorizontalLine', 'TrendLine', 'TrendRay', 'ExtendedLine',
    'RayLine', 'ParallelChannel', 'PriceChannel', 'TrendAngle',
]);

export function supportsEventStats(type: string): boolean {
    return EVENT_STATS_TYPES.has(String(type || ''));
}

function num(value: unknown): number | null {
    const n = Number(value);
    return Number.isFinite(n) ? n : null;
}

function priceOf(point: EventStatsPoint): number | null {
    return num(point?.price);
}

function indexOfPoint(point: EventStatsPoint, rows: EventStatsBar[]): number | null {
    const logical = num(point?.logical);
    if (logical !== null) return logical;
    const time = point?.time;
    if (time === null || time === undefined) return null;
    const numericTime = num(time);
    for (let index = 0; index < rows.length; index += 1) {
        const raw = rows[index]?.time;
        if (numericTime !== null && num(raw) === numericTime) return index;
        if (String(raw) === String(time)) return index;
    }
    return null;
}

/** 两点线性插值 / 外推；HorizontalLine 常量 ✓ */
export function eventLinePriceAt(
    type: string,
    points: EventStatsPoint[],
    index: number,
): number | null {
    const list = (points || []).filter((point) => point
        && priceOf(point) !== null);
    if (!list.length) return null;
    const p1 = list[0];
    if (String(type || '') === 'HorizontalLine' || list.length === 1) {
        return priceOf(p1);
    }
    const p2 = list[1];
    const l1 = num(p1.logical);
    const l2 = num(p2.logical);
    const pr1 = priceOf(p1);
    const pr2 = priceOf(p2);
    if (l1 === null || l2 === null || pr1 === null || pr2 === null) {
        return pr1;
    }
    if (Math.abs(l2 - l1) < 1e-9) return pr1;
    return pr1 + (pr2 - pr1) * ((Number(index) - l1) / (l2 - l1));
}

function formatPct(value: number | null): string {
    if (value === null || !Number.isFinite(value)) return '--';
    const sign = value > 0 ? '+' : '';
    return `${sign}${value.toFixed(2)}%`;
}

export function drawingEventStats(
    type: string,
    points: EventStatsPoint[],
    bars: EventStatsBar[],
    options: { touchTolerancePct?: number } = {},
): DrawingEventStats {
    const rows = (Array.isArray(bars) ? bars : []).filter((bar) =>
        bar && Number.isFinite(Number(bar.close)));
    const tolerancePct = Math.max(0.0001,
        Number(options.touchTolerancePct ?? 0.001));
    const empty: DrawingEventStats = {
        linePrice: null, lastPrice: null, distance: null, distancePct: null,
        touchCount: 0, touchVolumeRatio: null,
        breakoutCount: 0, upBreakouts: 0, downBreakouts: 0,
        followThrough5: null, followThrough10: null, followThrough20: null,
        falseBreakouts: 0, retestCount: 0, volumeConfirmedBreakouts: 0,
        touchDeltaRatio: null, touchIndexes: [], breakoutIndexes: [],
        falseBreakoutIndexes: [], retestIndexes: [],
        summary: '暂无 K 线数据',
    };
    if (!rows.length) return empty;
    const list = (points || []).filter((point) => point
        && priceOf(point) !== null);
    if (!list.length) return empty;
    const p1 = list[0];
    const p2 = list[1];
    const anchored = list.map((point) => ({
        ...point,
        logical: indexOfPoint(point, rows),
    }));
    const hasLine = String(type || '') === 'HorizontalLine' || !p2
        || (anchored[0].logical !== null && anchored[1].logical !== null);
    const lineAt = (index: number): number | null => {
        if (!hasLine) return priceOf(p1);
        if (String(type || '') === 'HorizontalLine') return priceOf(p1);
        const l1 = anchored[0].logical;
        const l2 = anchored[1]?.logical ?? null;
        const pr1 = priceOf(p1);
        const pr2 = p2 ? priceOf(p2) : pr1;
        if (l1 === null || l2 === null || pr1 === null || pr2 === null) {
            return pr1;
        }
        if (Math.abs(l2 - l1) < 1e-9) return pr1;
        return pr1 + (pr2 - pr1) * ((index - l1) / (l2 - l1));
    };
    let touchCount = 0;
    let touchVolume = 0;
    let touchDelta = 0;
    let totalVolume = 0;
    const touchIndexes: number[] = [];
    const closes: Array<number | null> = [];
    const volumes: number[] = [];
    for (let index = 0; index < rows.length; index += 1) {
        const bar = rows[index];
        const price = lineAt(index);
        const close = num(bar.close);
        closes.push(close);
        if (price === null) continue;
        const volume = Math.max(0, num(bar.volume) ?? 0);
        volumes.push(volume);
        totalVolume += volume;
        const high = num(bar.high) ?? close;
        const low = num(bar.low) ?? close;
        if (high === null || low === null) continue;
        const eps = Math.abs(price) * tolerancePct;
        if (low - eps <= price && price <= high + eps) {
            touchCount += 1;
            touchVolume += volume;
            touchIndexes.push(index);
            touchDelta += (Number(bar.close) >= Number(bar.open) ? 1 : -1)
                * volume;
        }
    }
    let breakoutCount = 0, upBreakouts = 0, downBreakouts = 0;
    let falseBreakouts = 0, retestCount = 0, volumeConfirmedBreakouts = 0;
    const breakoutIndexes: number[] = [];
    const falseBreakoutIndexes: number[] = [];
    const retestIndexes: number[] = [];
    const moves: Record<number, number[]> = { 5: [], 10: [], 20: [] };
    const avgVolume = rows.length
        ? volumes.reduce((sum, value) => sum + value, 0) / rows.length : 0;
    const sideOf = (index: number): number | null => {
        const price = lineAt(index);
        const close = closes[index];
        if (price === null || close === null) return null;
        const eps = Math.abs(price) * tolerancePct * 0.5;
        if (close > price + eps) return 1;
        if (close < price - eps) return -1;
        return 0;
    };
    let previousSide: number | null = null;
    for (let index = 0; index < rows.length; index += 1) {
        const side = sideOf(index);
        if (side === 0) continue;
        if (previousSide !== null && side !== null && side !== previousSide) {
            breakoutCount += 1;
            breakoutIndexes.push(index);
            const direction = side > 0 ? 1 : -1;
            if (direction > 0) upBreakouts += 1;
            else downBreakouts += 1;
            // Item 9：量能确认 / 假突破 / 回踩统计 ✓
            if (avgVolume > 0 && (volumes[index] || 0) >= avgVolume * 1.2) {
                volumeConfirmedBreakouts += 1;
            }
            for (let j = index + 1; j < Math.min(rows.length, index + 6); j += 1) {
                const close = closes[j];
                if (close === null) continue;
                const price = lineAt(j);
                if (price === null) continue;
                const nextSide = close > price ? 1 : (close < price ? -1 : 0);
                if (nextSide === -direction) {
                    falseBreakouts += 1;
                    falseBreakoutIndexes.push(index);
                    break;
                }
                const low = num(rows[j].low), high = num(rows[j].high);
                if (low !== null && high !== null
                        && low <= price && high >= price) {
                    retestCount += 1;
                    retestIndexes.push(index);
                }
            }
            const baseClose = closes[index];
            if (baseClose !== null && baseClose !== 0) {
                for (const horizon of [5, 10, 20]) {
                    const future = closes[index + horizon];
                    if (future === null || future === undefined) continue;
                    moves[horizon].push(
                        ((future - baseClose) / baseClose) * 100 * direction);
                }
            }
        }
        previousSide = side;
    }
    const average = (values: number[]): number | null => {
        if (!values.length) return null;
        return values.reduce((sum, value) => sum + value, 0) / values.length;
    };
    const lastIndex = rows.length - 1;
    const lastPrice = closes[lastIndex];
    const linePrice = lineAt(lastIndex);
    const distance = linePrice !== null && lastPrice !== null
        ? lastPrice - linePrice : null;
    const distancePct = distance !== null && linePrice
        ? distance / Math.abs(linePrice) * 100 : null;
    const touchVolumeRatio = touchCount && totalVolume > 0
        ? (touchVolume / touchCount) / (totalVolume / rows.length) : null;
    const result: DrawingEventStats = {
        linePrice, lastPrice, distance, distancePct,
        touchCount, touchVolumeRatio,
        breakoutCount, upBreakouts, downBreakouts,
        followThrough5: average(moves[5]),
        followThrough10: average(moves[10]),
        followThrough20: average(moves[20]),
        falseBreakouts, retestCount, volumeConfirmedBreakouts,
        touchDeltaRatio: totalVolume > 0 ? touchDelta / totalVolume : null,
        touchIndexes, breakoutIndexes,
        falseBreakoutIndexes, retestIndexes,
        summary: '',
    };
    const pieces = [
        `触碰 ${touchCount} 次`,
        `距离 ${formatPct(distancePct)}`,
        `突破 ${breakoutCount} 次（上${upBreakouts}/下${downBreakouts}）`,
    ];
    if (result.followThrough5 !== null) {
        pieces.push(`后5根 ${formatPct(result.followThrough5)}`);
    }
    if (result.followThrough10 !== null) {
        pieces.push(`后10根 ${formatPct(result.followThrough10)}`);
    }
    if (touchVolumeRatio !== null) {
        pieces.push(`触碰量能 ${touchVolumeRatio.toFixed(2)}x`);
    }
    if (falseBreakouts > 0) pieces.push(`假突破 ${falseBreakouts} 次`);
    if (retestCount > 0) pieces.push(`回踩 ${retestCount} 次`);
    if (volumeConfirmedBreakouts > 0) {
        pieces.push(`放量突破 ${volumeConfirmedBreakouts} 次`);
    }
    result.summary = pieces.join(' · ');
    return result;
}

/** Item 9：基于事件统计生成策略假设（给 PI / 表格）✓ */
export function drawingStatsHypotheses(
    type: string, stats: DrawingEventStats,
): string[] {
    const out: string[] = [];
    if (stats.touchCount >= 2) {
        out.push(`${type} 已被触碰 ${stats.touchCount} 次，可作为关键反应位观察`);
    }
    if (stats.breakoutCount > 0) {
        const f5 = stats.followThrough5;
        if (f5 !== null && f5 > 0.2) {
            out.push(`突破后 5 根平均顺势 ${f5.toFixed(2)}%，可考虑突破跟随`);
        } else if (stats.falseBreakouts > 0
                || (f5 !== null && f5 < -0.2)) {
            out.push(`突破后易假突破/回落，可考虑假突破反向或等待回踩`);
        }
    }
    if (stats.volumeConfirmedBreakouts > 0) {
        out.push(`出现放量突破 ${stats.volumeConfirmedBreakouts} 次，量价配合更可信`);
    }
    if (stats.retestCount > 0) {
        out.push(`突破后回踩 ${stats.retestCount} 次，可观察回踩确认入场`);
    }
    return out;
}
