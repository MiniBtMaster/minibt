/**
 * TalyxTerminal 同款砖形图投影（Renko / Kagi / P&F / Line Break / Range）
 *
 * 移植自 TalyxTerminal `modules/chart/backend/projection.py`：
 * - 每根投影柱有严格递增的 display time（同一原始 K 线产多根时 +1ms = +0.001s）
 * - 不再按原始 K 线序号稀疏绘制 → 不会出现“缺 K 线 / 留空”的问题
 * - 自动箱体 = ATR(14)（向上取整到最小变动价位）；Kagi 箱体 = ATR / reversalBoxes
 */
export interface ProjectionBarLike {
    time: number;
    open: number;
    high: number;
    low: number;
    close: number;
    volume?: number;
}

export type BrickKind = 'renko' | 'kagi' | 'pnf' | 'line-break' | 'range';

export interface ChartProjectionOptions {
    source?: 'close' | 'ohlc';
    boxSize?: number | null;
    reversalBoxes?: number;
    lineCount?: number;
    rangeTicks?: number | null;
    minimumTick?: number;
}

export interface ProjectedBar {
    time: number;
    sourceTime: number;
    sourceIndex: number;
    open: number;
    high: number;
    low: number;
    close: number;
    volume: number;
    direction: -1 | 0 | 1;
    boxes: number;
    boxSize: number | null;
}

const MAX_PROJECTED_BARS = 60_000;
const MAX_STEPS_PER_BAR = 4_096;
const DISPLAY_TIME_STEP = 0.001; // 1ms（desk 时间是秒）

export function isBrickChartKind(kind: string): kind is BrickKind {
    return kind === 'renko' || kind === 'kagi' || kind === 'pnf'
        || kind === 'line-break' || kind === 'range';
}

function finite(value: unknown): number {
    const n = Number(value);
    return Number.isFinite(n) ? n : 0;
}

function pricePath(bar: ProjectionBarLike): number[] {
    const open = finite(bar.open);
    const high = finite(bar.high);
    const low = finite(bar.low);
    const close = finite(bar.close);
    return close >= open ? [open, low, high, close]
        : [open, high, low, close];
}

function priced(bar: ProjectionBarLike, ohlc: boolean): number[] {
    return ohlc ? pricePath(bar) : [finite(bar.close)];
}

/** 默认箱体：ATR(14)（Talyx `default_box_size` 同款） */
export function defaultProjectionBox(
        kind: BrickKind, bars: ReadonlyArray<ProjectionBarLike>,
        minimumTick = 0.01, reversalBoxes = 3): number {
    const rows = (bars || []).filter((bar) => bar
        && Number.isFinite(Number(bar.high))
        && Number.isFinite(Number(bar.low))
        && Number.isFinite(Number(bar.close)));
    if (!rows.length) return Math.max(1, minimumTick);
    const tick = Number(minimumTick) > 0 ? Number(minimumTick) : 0.01;
    const length = 14;
    const ranges: number[] = [];
    let prev = finite(rows[0].close);
    for (const bar of rows) {
        const high = finite(bar.high);
        const low = finite(bar.low);
        const close = finite(bar.close);
        ranges.push(Math.max(high - low,
            Math.abs(high - prev), Math.abs(low - prev)));
        prev = close;
    }
    const sample = ranges.slice(0, Math.min(length, ranges.length));
    let atr = sample.reduce((sum, value) => sum + value, 0)
        / Math.max(1, sample.length);
    for (let index = length; index < ranges.length; index += 1) {
        atr = atr * (1 - 1 / length) + ranges[index] / length;
    }
    const box = kind === 'kagi'
        ? atr / Math.max(1, Math.floor(Number(reversalBoxes) || 3))
        : atr;
    return Math.max(1, Math.round(box / tick)) * tick;
}

interface BuilderState {
    bars: ProjectedBar[];
    shown: number;
    boxSize: number;
}

function pushBar(state: BuilderState, raw: ProjectionBarLike,
                 sourceIndex: number, open: number, high: number, low: number,
                 close: number, direction: -1 | 0 | 1,
                 boxes = 1): ProjectedBar {
    const rawTime = finite(raw.time);
    const next = rawTime > state.shown
        ? rawTime : state.shown + DISPLAY_TIME_STEP;
    // 避免 0.001 累加浮点尾差（7.003000000000001）✓
    const time = Math.round(next * 1e6) / 1e6;
    state.shown = time;
    if (state.bars.length >= MAX_PROJECTED_BARS) {
        throw new Error(`projection exceeds ${MAX_PROJECTED_BARS} bars`);
    }
    const bar: ProjectedBar = {
        time, sourceTime: rawTime, sourceIndex,
        open: finite(open), high: finite(high), low: finite(low),
        close: finite(close), volume: 0, direction, boxes,
        boxSize: state.boxSize,
    };
    state.bars.push(bar);
    return bar;
}

function attachVolumes(projected: ProjectedBar[],
                       bars: ReadonlyArray<ProjectionBarLike>): void {
    if (!projected.length) return;
    let assigned = -1;
    for (const bar of projected) {
        const source = Math.max(0, Math.min(bars.length - 1,
            Number(bar.sourceIndex) || 0));
        if (source > assigned) {
            let volume = 0;
            for (let index = assigned + 1; index <= source; index += 1) {
                volume += Math.max(0, finite(bars[index]?.volume));
            }
            bar.volume = volume;
            assigned = source;
        } else {
            bar.volume = 0;
        }
    }
}

function projectRenko(bars: ReadonlyArray<ProjectionBarLike>,
                      state: BuilderState, ohlc: boolean): ProjectedBar[] {
    const box = state.boxSize;
    let last: number | null = null;
    let direction = 0;
    const projected: ProjectedBar[] = [];
    const proxy: BuilderState = {
        bars: projected, shown: state.shown, boxSize: box,
    };
    for (let index = 0; index < bars.length; index += 1) {
        const bar = bars[index];
        const prices = priced(bar, ohlc);
        if (last === null) last = prices[0];
        for (const price of prices) {
            let guard = 0;
            while (guard < MAX_STEPS_PER_BAR) {
                guard += 1;
                if (direction >= 0 && price >= last + box) {
                    pushBar(proxy, bar, index, last, last + box, last,
                        last + box, 1);
                    last += box;
                    direction = 1;
                } else if (direction <= 0 && price <= last - box) {
                    pushBar(proxy, bar, index, last, last, last - box,
                        last - box, -1);
                    last -= box;
                    direction = -1;
                } else if (direction === 1 && price <= last - 2 * box) {
                    pushBar(proxy, bar, index, last - box, last - box,
                        last - 2 * box, last - 2 * box, -1);
                    last -= 2 * box;
                    direction = -1;
                } else if (direction === -1 && price >= last + 2 * box) {
                    pushBar(proxy, bar, index, last + box, last + 2 * box,
                        last + box, last + 2 * box, 1);
                    last += 2 * box;
                    direction = 1;
                } else {
                    break;
                }
            }
        }
    }
    state.shown = proxy.shown;
    return projected;
}

function projectKagi(bars: ReadonlyArray<ProjectionBarLike>,
                     state: BuilderState, ohlc: boolean,
                     reversalBoxes: number): ProjectedBar[] {
    const reversal = state.boxSize * Math.max(1, reversalBoxes);
    let endpoint: number | null = null;
    let direction = 0;
    const projected: ProjectedBar[] = [];
    const proxy: BuilderState = {
        bars: projected, shown: state.shown, boxSize: state.boxSize,
    };
    for (let index = 0; index < bars.length; index += 1) {
        const bar = bars[index];
        const prices = priced(bar, ohlc);
        if (endpoint === null) endpoint = prices[0];
        for (const price of prices) {
            const origin: number = endpoint as number;
            if ((direction === 1 && price > origin)
                    || (direction === -1 && price < origin)) {
                const last = projected[projected.length - 1];
                if (last) {
                    last.high = Math.max(last.high, price);
                    last.low = Math.min(last.low, price);
                    last.close = price;
                    last.sourceTime = finite(bar.time);
                    last.sourceIndex = index;
                }
            } else if (direction === 0 && price !== origin) {
                direction = price > origin ? 1 : -1;
                pushBar(proxy, bar, index, origin, Math.max(origin, price),
                    Math.min(origin, price), price, direction as -1 | 1);
            } else if (direction === 1 && price <= origin - reversal) {
                direction = -1;
                pushBar(proxy, bar, index, origin, origin, price, price, -1);
            } else if (direction === -1 && price >= origin + reversal) {
                direction = 1;
                pushBar(proxy, bar, index, origin, price, origin, price, 1);
            } else {
                continue;
            }
            endpoint = price;
        }
    }
    state.shown = proxy.shown;
    return projected;
}

function projectPointFigure(bars: ReadonlyArray<ProjectionBarLike>,
                            state: BuilderState, ohlc: boolean,
                            reversalBoxes: number): ProjectedBar[] {
    const box = state.boxSize;
    const reversal = Math.max(1, reversalBoxes);
    let end: number | null = null;
    let direction = 0;
    const projected: ProjectedBar[] = [];
    const proxy: BuilderState = {
        bars: projected, shown: state.shown, boxSize: box,
    };
    for (let index = 0; index < bars.length; index += 1) {
        const bar = bars[index];
        const prices = priced(bar, ohlc);
        if (end === null) end = prices[0];
        for (const price of prices) {
            let cur: number = end as number;
            if ((direction === 1 && price >= cur + box)
                    || (direction === -1 && price <= cur - box)) {
                const boxes = Math.floor(Math.abs(price - cur) / box + 1e-12);
                cur = cur + direction * boxes * box;
                end = cur;
                const last = projected[projected.length - 1];
                if (last) {
                    last.high = Math.max(last.high, cur);
                    last.low = Math.min(last.low, cur);
                    last.close = cur;
                    last.boxes += boxes;
                    last.sourceTime = finite(bar.time);
                    last.sourceIndex = index;
                }
                continue;
            }
            let origin: number = cur;
            let boxes = 0;
            if (direction === 0) {
                boxes = Math.floor(Math.abs(price - cur) / box + 1e-12);
                if (!boxes) continue;
                direction = price > cur ? 1 : -1;
                origin = cur;
                cur = origin + direction * boxes * box;
            } else if (direction === 1 && price <= cur - reversal * box) {
                direction = -1;
                origin = cur - box;
                boxes = Math.floor((origin - price) / box + 1e-12) + 1;
                cur = origin - (boxes - 1) * box;
            } else if (direction === -1 && price >= cur + reversal * box) {
                direction = 1;
                origin = cur + box;
                boxes = Math.floor((price - origin) / box + 1e-12) + 1;
                cur = origin + (boxes - 1) * box;
            } else {
                continue;
            }
            end = cur;
            pushBar(proxy, bar, index, origin, Math.max(origin, cur),
                Math.min(origin, cur), cur, direction as -1 | 1, boxes);
        }
    }
    state.shown = proxy.shown;
    return projected;
}

function projectLineBreak(bars: ReadonlyArray<ProjectionBarLike>,
                          state: BuilderState, lineCount: number): ProjectedBar[] {
    const count = Math.max(1, lineCount);
    const projected: ProjectedBar[] = [];
    const proxy: BuilderState = {
        bars: projected, shown: state.shown, boxSize: state.boxSize,
    };
    let previousClose: number | null = null;
    let cursor = 0;
    let highs: number[] = [];
    let lows: number[] = [];
    for (; cursor < bars.length; cursor += 1) {
        const bar = bars[cursor];
        const close = finite(bar.close);
        if (previousClose !== null && close !== previousClose) {
            pushBar(proxy, bar, cursor, previousClose,
                Math.max(previousClose, close),
                Math.min(previousClose, close), close,
                close > previousClose ? 1 : -1);
            break;
        }
        previousClose = close;
    }
    if (projected.length) {
        highs = projected.slice(-count).map((bar) => bar.high);
        lows = projected.slice(-count).map((bar) => bar.low);
        let highBreak = Math.max(...highs);
        let lowBreak = Math.min(...lows);
        if (cursor < bars.length) cursor += 1;
        for (; cursor < bars.length; cursor += 1) {
            const bar = bars[cursor];
            const close = finite(bar.close);
            if (close > highBreak) {
                const origin = highs[highs.length - 1];
                pushBar(proxy, bar, cursor, origin, close, origin, close, 1);
                highs.push(close);
                lows.push(origin);
                if (highs.length > count) highs.splice(0, highs.length - count);
                if (lows.length > count) lows.splice(0, lows.length - count);
                highBreak = close;
                lowBreak = Math.min(...lows);
            } else if (close < lowBreak) {
                const origin = lows[lows.length - 1];
                pushBar(proxy, bar, cursor, origin, origin, close, close, -1);
                highs.push(origin);
                lows.push(close);
                if (highs.length > count) highs.splice(0, highs.length - count);
                if (lows.length > count) lows.splice(0, lows.length - count);
                highBreak = Math.max(...highs);
                lowBreak = close;
            }
        }
    }
    state.shown = proxy.shown;
    return projected;
}

function projectRange(bars: ReadonlyArray<ProjectionBarLike>,
                      state: BuilderState, ohlc: boolean): ProjectedBar[] {
    const size = state.boxSize;
    let origin: number | null = null;
    let high: number | null = null;
    let low: number | null = null;
    const projected: ProjectedBar[] = [];
    const proxy: BuilderState = {
        bars: projected, shown: state.shown, boxSize: size,
    };
    for (let index = 0; index < bars.length; index += 1) {
        const bar = bars[index];
        const prices = priced(bar, ohlc);
        for (const rawPrice of prices) {
            const price = finite(rawPrice);
            if (origin === null) origin = high = low = price;
            if (price > (high as number)) high = price;
            else if (price < (low as number)) low = price;
            else continue;
            let guard = 0;
            while ((high as number) - (low as number) >= size
                    && guard < MAX_STEPS_PER_BAR) {
                guard += 1;
                let top: number;
                let bottom: number;
                let close: number;
                let direction: -1 | 1;
                if (price === high) {
                    bottom = low as number;
                    low = (low as number) + size;
                    close = low;
                    direction = 1;
                    top = low;
                } else {
                    top = high as number;
                    high = (high as number) - size;
                    close = high;
                    direction = -1;
                    bottom = high;
                }
                pushBar(proxy, bar, index, origin as number, top, bottom,
                    close, direction);
                origin = close;
            }
        }
    }
    state.shown = proxy.shown;
    return projected;
}

/** 把原始 K 线投影成 Talyx 同款砖形图（时间严格递增，每根占一个连续位置）✓ */
export function projectChartBars(
        kind: BrickKind,
        bars: ReadonlyArray<ProjectionBarLike>,
        options: ChartProjectionOptions = {}): ProjectedBar[] {
    const rows = (bars || []).filter((bar) => bar
        && Number.isFinite(Number(bar.time))
        && Number.isFinite(Number(bar.open))
        && Number.isFinite(Number(bar.high))
        && Number.isFinite(Number(bar.low))
        && Number.isFinite(Number(bar.close)));
    if (!rows.length) return [];
    const tick = Number(options.minimumTick) > 0
        ? Number(options.minimumTick) : 0.01;
    const reversalBoxes = Math.max(1, Math.min(100,
        Math.floor(Number(options.reversalBoxes) || 3)));
    const lineCount = Math.max(1, Math.min(100,
        Math.floor(Number(options.lineCount) || 3)));
    const source = options.source === 'ohlc' ? 'ohlc' : 'close';
    const ohlc = source === 'ohlc';
    let boxSize: number;
    if (kind === 'range') {
        const rangeTicks = Number(options.rangeTicks);
        boxSize = Number(options.boxSize) > 0
            ? Number(options.boxSize)
            : (Number.isFinite(rangeTicks) && rangeTicks > 0
                ? rangeTicks * tick : defaultProjectionBox(kind, rows, tick,
                    reversalBoxes));
    } else if (Number(options.boxSize) > 0) {
        boxSize = Number(options.boxSize);
    } else {
        boxSize = defaultProjectionBox(kind, rows, tick, reversalBoxes);
    }
    if (!(boxSize > 0)) boxSize = tick;
    const state: BuilderState = { bars: [], shown: -1, boxSize };
    let projected: ProjectedBar[];
    try {
        if (kind === 'renko') projected = projectRenko(rows, state, ohlc);
        else if (kind === 'kagi') {
            projected = projectKagi(rows, state, ohlc, reversalBoxes);
        } else if (kind === 'pnf') {
            projected = projectPointFigure(rows, state, ohlc, reversalBoxes);
        } else if (kind === 'line-break') {
            projected = projectLineBreak(rows, state, lineCount);
        } else {
            projected = projectRange(rows, state, ohlc);
        }
    } catch {
        projected = state.bars;
    }
    attachVolumes(projected, rows);
    return projected;
}
