/** 图表类型注册表 & 非原生类型的序列/数据适配 ✓
 *
 * lightweight-charts 5.x 原生只有 6 类序列：
 *   Candlestick / Bar / Line / Area / Baseline / Histogram
 * 其中 Line 还支持 `lineType=WithSteps` 与 `pointMarkersVisible`；
 * 其余 TradingView 类型通过「同一时间轴上的数据变换」或 `addCustomSeries`
 * 实现（保持与指标 / 画线 / 十字线同一套时间坐标）。
 */
import {
    AreaSeries, BarSeries, BaselineSeries, CandlestickSeries, LineSeries,
    customSeriesDefaultOptions, type ICustomSeriesPaneRenderer,
    type ICustomSeriesPaneView, type CustomSeriesWhitespaceData,
    type PriceToCoordinateConverter,
} from 'lightweight-charts';
import type { CanvasRenderingTarget2D } from 'fancy-canvas';

export interface ChartBarLike {
    time: number;
    open: number;
    high: number;
    low: number;
    close: number;
    volume?: number;
}

export const CHART_KINDS: Array<{ key: string; label: string }> = [
    { key: 'bar', label: '美国线' },
    { key: 'candle', label: 'K线图' },
    { key: 'hollow', label: '空心K线图' },
    { key: 'black-gold', label: '黑金K线图' },
    { key: 'volume-candle', label: '成交量蜡烛' },
    { key: 'line', label: '线形图' },
    { key: 'line-markers', label: '带标记线' },
    { key: 'step-line', label: '阶梯线' },
    { key: 'area', label: '面积图' },
    { key: 'hlc-area', label: 'HLC区域' },
    { key: 'baseline', label: '基线图' },
    { key: 'columns', label: '柱状图' },
    { key: 'high-low', label: '高-低' },
    { key: 'heikin-ashi', label: '平均K线图' },
    { key: 'renko', label: 'Renko 砖形图' },
    { key: 'kagi', label: 'Kagi 卡吉图' },
    { key: 'pnf', label: 'P&F 点数图' },
    { key: 'line-break', label: 'Line Break 折线图' },
    { key: 'range', label: 'Range 范围图' },
    { key: 'footprint', label: 'Footprint 足迹图' },
];

export function isMainCandleKind(kind: string): boolean {
    return kind === 'candle' || kind === 'hollow';
}

function hexRgba(color: string, alpha: number): string {
    const text = String(color || '').trim();
    const a = Math.max(0, Math.min(1, Number(alpha)));
    const match = /^#([0-9a-f]{6})$/i.exec(text);
    const rgb = match
        ? [parseInt(match[1].slice(0, 2), 16),
           parseInt(match[1].slice(2, 4), 16),
           parseInt(match[1].slice(4, 6), 16)]
        : text.startsWith('rgba(')
            ? (text.slice(5, -1).split(',').slice(0, 3).map((v) => Number(v.trim())))
            : [127, 127, 127];
    return `rgba(${rgb[0] || 0},${rgb[1] || 0},${rgb[2] || 0},${a})`;
}

/** 平均 K 线（Heikin Ashi）：同一时间轴上的 OHLC 变换 ✓ */
export function heikinAshiBars<T extends ChartBarLike>(bars: T[]): T[] {
    let prevOpen = 0;
    let prevClose = 0;
    return (bars || []).map((bar, index) => {
        const close = (Number(bar.open) + Number(bar.high)
            + Number(bar.low) + Number(bar.close)) / 4;
        const open = index === 0
            ? (Number(bar.open) + Number(bar.close)) / 2
            : (prevOpen + prevClose) / 2;
        const high = Math.max(Number(bar.high), open, close);
        const low = Math.min(Number(bar.low), open, close);
        prevOpen = open;
        prevClose = close;
        return { ...bar, open, high, low, close };
    });
}

/** Renko 砖形：同一时间轴上的砖块投影（保持画线 / 指标 / 十字线坐标不变）✓ */
export interface RenkoBrick {
    index: number;
    time: number;
    open: number;
    high: number;
    low: number;
    close: number;
    direction: 'up' | 'down';
}

/** 砖块大小：默认用最近区间的平均振幅 × 2.5（没有设置项时的稳健默认）✓ */
export function autoRenkoBrickSize(
        bars: ReadonlyArray<ChartBarLike>): number {
    const rows = (bars || []).filter((bar) =>
        Number.isFinite(Number(bar.high)) && Number.isFinite(Number(bar.low)));
    if (!rows.length) return 1;
    const sample = rows.slice(-240);
    let total = 0;
    let count = 0;
    for (const bar of sample) {
        const range = Math.abs(Number(bar.high) - Number(bar.low));
        if (range > 0 && Number.isFinite(range)) {
            total += range;
            count += 1;
        }
    }
    const last = Math.abs(Number(rows[rows.length - 1].close) || 0);
    const avg = count ? total / count : Math.abs(last) * 0.01;
    return Math.max(avg * 2.5, Math.abs(last) * 0.002, 1e-9);
}

/** 收盘价驱动的 Renko 砖块序列（砖块完成时刻 = 对应源 K 线时间）✓ */
export function renkoBricks(
        bars: ReadonlyArray<ChartBarLike>, brickSize = 0): RenkoBrick[] {
    const rows = bars || [];
    if (!rows.length) return [];
    const size = brickSize > 0 ? brickSize : autoRenkoBrickSize(rows);
    const firstClose = Number(rows[0].close);
    if (!Number.isFinite(firstClose) || firstClose <= 0 || !(size > 0)) {
        return [];
    }
    const bricks: RenkoBrick[] = [];
    let ref = firstClose;
    for (let index = 0; index < rows.length; index += 1) {
        const row = rows[index];
        if (!row) continue;
        const close = Number(row.close);
        if (!Number.isFinite(close) || close <= 0) continue;
        if (close >= ref + size) {
            while (close >= ref + size) {
                const open = ref;
                ref += size;
                bricks.push({
                    index, time: Number(row.time),
                    open, high: Math.max(open, ref), low: Math.min(open, ref),
                    close: ref, direction: 'up',
                });
            }
        } else if (close <= ref - size) {
            while (close <= ref - size) {
                const open = ref;
                ref -= size;
                bricks.push({
                    index, time: Number(row.time),
                    open, high: Math.max(open, ref), low: Math.min(open, ref),
                    close: ref, direction: 'down',
                });
            }
        }
    }
    return bricks;
}

/** ---------------------------------------------------------------- 特殊图表
 * Kagi / P&F / Line Break / Range 与 Renko 一样，都是同一时间轴上的
 * 变换投影：纯函数负责把源 K 线投影成可绘制的列/线段，视图负责按
 * 源 K 线时间位置绘制（保持指标 / 画线 / 十字线坐标体系不变）✓
 */

// ---- Kagi（卡吉图）：收盘价驱动，反向阈值开启新阳线 / 阴线 ----
export interface KagiLine {
    index: number;
    time: number;
    start: number;
    end: number;
    direction: 'up' | 'down';
    /** 反向开启时的水平连接价（首条线为 null） */
    connector: number | null;
}

/** Kagi 默认反向阈值：最近区间平均振幅 × 2.5（和 Renko 保持同一量级）✓ */
export function autoKagiReversal(
        bars: ReadonlyArray<ChartBarLike>): number {
    const rows = (bars || []).filter((bar) =>
        Number.isFinite(Number(bar.high)) && Number.isFinite(Number(bar.low)));
    if (!rows.length) return 1;
    const sample = rows.slice(-240);
    let total = 0;
    let count = 0;
    for (const bar of sample) {
        const range = Math.abs(Number(bar.high) - Number(bar.low));
        if (range > 0 && Number.isFinite(range)) {
            total += range;
            count += 1;
        }
    }
    const last = Math.abs(Number(rows[rows.length - 1].close) || 0);
    const avg = count ? total / count : last * 0.01;
    return Math.max(avg * 2.5, last * 0.005, 1e-9);
}

export function kagiLines(
        bars: ReadonlyArray<ChartBarLike>, reversalSize = 0): KagiLine[] {
    const rows = bars || [];
    if (!rows.length) return [];
    const size = Number(reversalSize) > 0
        ? Number(reversalSize) : autoKagiReversal(rows);
    if (!(size > 0)) return [];
    const first = Number(rows[0].close);
    if (!Number.isFinite(first) || first <= 0) return [];
    const out: KagiLine[] = [];
    let direction: 'up' | 'down' = 'up';
    let cur: KagiLine = {
        index: 0, time: Number(rows[0].time), start: first, end: first,
        direction, connector: null,
    };
    const pushCur = (): void => {
        if (cur.end !== cur.start) out.push({ ...cur });
    };
    for (let index = 1; index < rows.length; index += 1) {
        const close = Number(rows[index].close);
        if (!Number.isFinite(close) || close <= 0) continue;
        if (direction === 'up') {
            if (close > cur.end) {
                cur.end = close;
                continue;
            }
            if (close <= cur.end - size) {
                pushCur();
                const pivot = cur.end;
                direction = 'down';
                cur = {
                    index, time: Number(rows[index].time),
                    start: pivot, end: close, direction, connector: pivot,
                };
            }
        } else {
            if (close < cur.end) {
                cur.end = close;
                continue;
            }
            if (close >= cur.end + size) {
                pushCur();
                const pivot = cur.end;
                direction = 'up';
                cur = {
                    index, time: Number(rows[index].time),
                    start: pivot, end: close, direction, connector: pivot,
                };
            }
        }
    }
    pushCur();
    return out;
}

// ---- P&F（点数图）：固定箱体，反转 N 箱换列 ----
export interface PnfColumn {
    index: number;
    time: number;
    direction: 'up' | 'down';
    lowBox: number;
    highBox: number;
}

export function autoPnfBoxSize(
        bars: ReadonlyArray<ChartBarLike>): number {
    const rows = (bars || []).filter((bar) =>
        Number.isFinite(Number(bar.high)) && Number.isFinite(Number(bar.low)));
    if (!rows.length) return 1;
    const sample = rows.slice(-240);
    let total = 0;
    let count = 0;
    for (const bar of sample) {
        const range = Math.abs(Number(bar.high) - Number(bar.low));
        if (range > 0 && Number.isFinite(range)) {
            total += range;
            count += 1;
        }
    }
    const last = Math.abs(Number(rows[rows.length - 1].close) || 0);
    const avg = count ? total / count : last * 0.01;
    return Math.max(avg, last * 0.002, 1e-9);
}

export function pnfColumns(
        bars: ReadonlyArray<ChartBarLike>, boxSize = 0,
        reversal = 3): PnfColumn[] {
    const rows = bars || [];
    if (!rows.length) return [];
    const size = Number(boxSize) > 0
        ? Number(boxSize) : autoPnfBoxSize(rows);
    if (!(size > 0)) return [];
    const first = Number(rows[0].close);
    if (!Number.isFinite(first) || first <= 0) return [];
    const rev = Math.max(1, Math.floor(Number(reversal) || 3));
    let direction: 'up' | 'down' = 'up';
    let lowBox = Math.floor(first / size);
    let highBox = lowBox;
    let index = 0;
    let time = Number(rows[0].time);
    const out: PnfColumn[] = [];
    const flush = (): void => {
        out.push({ index, time, direction, lowBox, highBox });
    };
    for (let i = 1; i < rows.length; i += 1) {
        const close = Number(rows[i].close);
        if (!Number.isFinite(close) || close <= 0) continue;
        const box = Math.floor(close / size);
        if (direction === 'up') {
            if (box > highBox) {
                highBox = box;
                continue;
            }
            if (box <= highBox - rev) {
                const prevHigh = highBox;
                flush();
                direction = 'down';
                highBox = prevHigh - 1;
                lowBox = Math.min(box, highBox);
                index = i;
                time = Number(rows[i].time);
            }
        } else {
            if (box < lowBox) {
                lowBox = box;
                continue;
            }
            if (box >= lowBox + rev) {
                const prevLow = lowBox;
                flush();
                direction = 'up';
                lowBox = prevLow + 1;
                highBox = Math.max(box, lowBox);
                index = i;
                time = Number(rows[i].time);
            }
        }
    }
    flush();
    return out;
}

// ---- Line Break：收盘价突破前 N 条线的高/低才画新线 ----
export interface LineBreakLine {
    index: number;
    time: number;
    open: number;
    high: number;
    low: number;
    close: number;
    direction: 'up' | 'down';
}

export function lineBreakLines(
        bars: ReadonlyArray<ChartBarLike>, lineCount = 3): LineBreakLine[] {
    const rows = bars || [];
    if (!rows.length) return [];
    const count = Math.max(1, Math.floor(Number(lineCount) || 3));
    const first = rows[0];
    const firstClose = Number(first.close);
    if (!Number.isFinite(firstClose)) return [];
    const firstOpen = Number(first.open);
    const open0 = Number.isFinite(firstOpen) ? firstOpen : firstClose;
    const out: LineBreakLine[] = [{
        index: 0, time: Number(first.time), open: open0, close: firstClose,
        high: Math.max(open0, firstClose), low: Math.min(open0, firstClose),
        direction: firstClose >= open0 ? 'up' : 'down',
    }];
    for (let index = 1; index < rows.length; index += 1) {
        const row = rows[index];
        const close = Number(row.close);
        if (!Number.isFinite(close)) continue;
        const recent = out.slice(-count);
        const highest = Math.max(...recent.map((line) => line.high));
        const lowest = Math.min(...recent.map((line) => line.low));
        let direction: 'up' | 'down' | null = null;
        if (close > highest) direction = 'up';
        else if (close < lowest) direction = 'down';
        if (!direction) continue;
        const open = out[out.length - 1].close;
        out.push({
            index, time: Number(row.time), open, close,
            high: Math.max(open, close), low: Math.min(open, close),
            direction,
        });
    }
    return out;
}

// ---- Range 范围图：价格每走固定范围生成一根 ----
export interface RangeChartBar {
    index: number;
    time: number;
    open: number;
    high: number;
    low: number;
    close: number;
    direction: 'up' | 'down';
}

export function autoRangeSize(
        bars: ReadonlyArray<ChartBarLike>): number {
    const rows = (bars || []).filter((bar) =>
        Number.isFinite(Number(bar.high)) && Number.isFinite(Number(bar.low)));
    if (!rows.length) return 1;
    const sample = rows.slice(-240);
    let total = 0;
    let count = 0;
    for (const bar of sample) {
        const range = Math.abs(Number(bar.high) - Number(bar.low));
        if (range > 0 && Number.isFinite(range)) {
            total += range;
            count += 1;
        }
    }
    const last = Math.abs(Number(rows[rows.length - 1].close) || 0);
    const avg = count ? total / count : last * 0.01;
    return Math.max(avg, last * 0.002, 1e-9);
}

export function rangeBars(
        bars: ReadonlyArray<ChartBarLike>, rangeSize = 0): RangeChartBar[] {
    const rows = bars || [];
    if (!rows.length) return [];
    const size = Number(rangeSize) > 0
        ? Number(rangeSize) : autoRangeSize(rows);
    if (!(size > 0)) return [];
    const firstClose = Number(rows[0].close);
    if (!Number.isFinite(firstClose) || firstClose <= 0) return [];
    let ref = firstClose;
    const out: RangeChartBar[] = [];
    for (let index = 0; index < rows.length; index += 1) {
        const close = Number(rows[index].close);
        if (!Number.isFinite(close) || close <= 0) continue;
        let guard = 0;
        while (Math.abs(close - ref) >= size - 1e-12 && guard < 500) {
            const direction: 'up' | 'down' = close > ref ? 'up' : 'down';
            const next = direction === 'up' ? ref + size : ref - size;
            out.push({
                index, time: Number(rows[index].time),
                open: ref, high: Math.max(ref, next),
                low: Math.min(ref, next), close: next, direction,
            });
            ref = next;
            guard += 1;
        }
    }
    return out;
}

/** 成交量蜡烛：按相对成交量调整蜡烛颜色深浅（量越大越亮）✓ */
export function volumeCandleData<T extends ChartBarLike>(
        bars: T[], up: string, down: string, opacity = 1): Array<{
    time: T['time']; open: number; high: number; low: number; close: number;
    color: string; borderColor: string; wickColor: string;
}> {
    const volumes = (bars || []).map((bar) =>
        Math.max(0, Number(bar.volume) || 0)).filter((v) => v > 0);
    const average = volumes.length
        ? volumes.reduce((sum, v) => sum + v, 0) / volumes.length : 1;
    return (bars || []).map((bar) => {
        const volume = Math.max(0, Number(bar.volume) || 0);
        const ratio = average > 0 ? volume / average : 0;
        const intensity = Math.max(0.32,
            Math.min(1, 0.32 + 0.68 * Math.min(1, ratio / 2)));
        const color = hexRgba(bar.close >= bar.open ? up : down,
            intensity * Math.max(0, Math.min(1, Number(opacity) || 1)));
        return {
            time: bar.time, open: Number(bar.open), high: Number(bar.high),
            low: Number(bar.low), close: Number(bar.close),
            color, borderColor: color, wickColor: color,
        };
    });
}

interface CustomOptions {
    priceLineVisible: boolean;
    lastValueVisible: boolean;
    lineColor: string;
    topColor: string;
    bottomColor: string;
    upColor: string;
    downColor: string;
    buyColor?: string;
    sellColor?: string;
    pocColor?: string;
    borderUpColor?: string;
    borderDownColor?: string;
    wickUpColor?: string;
    wickDownColor?: string;
    yangColor?: string;
    yinColor?: string;
    [key: string]: unknown;
}

abstract class OhlcCustomView implements ICustomSeriesPaneView<any, any, any> {
    protected bars: Array<{ x: number; originalData?: any }> = [];
    protected visibleRange: { from: number; to: number } | null = null;
    protected spacing = 6;
    protected options: CustomOptions = {
        priceLineVisible: false, lastValueVisible: false,
        lineColor: '#2962ff', topColor: 'rgba(41,98,255,.22)',
        bottomColor: 'rgba(41,98,255,.04)',
        upColor: '#ef5350', downColor: '#26a69a',
    };
    private readonly _renderer: ICustomSeriesPaneRenderer = {
        draw: (target: CanvasRenderingTarget2D,
               priceConverter: PriceToCoordinateConverter): void => {
            this.draw(target, priceConverter);
        },
    };

    renderer(): ICustomSeriesPaneRenderer {
        return this._renderer;
    }

    update(data: any, seriesOptions: any): void {
        this.bars = data?.bars || [];
        this.visibleRange = data?.visibleRange || null;
        this.spacing = Math.max(1, Number(data?.barSpacing) || 6);
        this.options = { ...this.options, ...(seriesOptions || {}) };
    }

    /** 把 custom series 的原始 K 线还原出来（坐标变换 / 特殊图表共用）✓ */
    protected rawBars(): ChartBarLike[] {
        return this.bars.map((bar) => {
            const row = bar.originalData || {};
            return {
                time: Number(row.time),
                open: Number(row.open),
                high: Number(row.high),
                low: Number(row.low),
                close: Number(row.close),
                volume: Number(row.volume),
            };
        });
    }

    priceValueBuilder(row: any): number[] {
        const high = Number(row?.high);
        const low = Number(row?.low);
        const close = Number(row?.close);
        const out: number[] = [];
        if (Number.isFinite(low)) out.push(low);
        if (Number.isFinite(high)) out.push(high);
        out.push(Number.isFinite(close) ? close : high);
        return out.filter((v) => Number.isFinite(v));
    }

    isWhitespace(data: any): data is CustomSeriesWhitespaceData<any> {
        return !data || !Number.isFinite(Number(data.high))
            || !Number.isFinite(Number(data.low));
    }

    defaultOptions(): CustomOptions {
        return {
            ...customSeriesDefaultOptions,
            priceLineVisible: false,
            lastValueVisible: false,
            lineColor: '#2962ff',
            topColor: 'rgba(41,98,255,.22)',
            bottomColor: 'rgba(41,98,255,.04)',
            upColor: '#ef5350',
            downColor: '#26a69a',
        } as CustomOptions;
    }

    destroy(): void {
        this.bars = [];
        this.visibleRange = null;
    }

    protected visibleSlice(): Array<{ x: number; originalData?: any }> {
        const range = this.visibleRange;
        const from = range ? Math.max(0, range.from) : 0;
        const to = range ? Math.min(this.bars.length, range.to) : this.bars.length;
        return this.bars.slice(from, to);
    }

    protected abstract draw(target: CanvasRenderingTarget2D,
                            priceConverter: PriceToCoordinateConverter): void;
}

/** HLC 区域：最高 / 最低填充带 + 收盘线 ✓ */
export class HlcAreaSeriesView extends OhlcCustomView {
    protected draw(target: CanvasRenderingTarget2D,
                   priceConverter: PriceToCoordinateConverter): void {
        const rows = this.visibleSlice().filter((bar) =>
            bar.originalData && Number.isFinite(Number(bar.originalData.high))
            && Number.isFinite(Number(bar.originalData.low)));
        if (!rows.length) return;
        target.useBitmapCoordinateSpace((scope) => {
            const ctx = scope.context;
            const h = scope.horizontalPixelRatio;
            const v = scope.verticalPixelRatio;
            const toY = (price: number): number | null => {
                const y = priceConverter(price as never);
                return y === null || y === undefined ? null : Number(y) * v;
            };
            const points = rows.map((bar) => ({
                x: Number(bar.x) * h,
                high: toY(Number(bar.originalData.high)),
                low: toY(Number(bar.originalData.low)),
                close: toY(Number(bar.originalData.close)),
            })).filter((p) => p.high !== null && p.low !== null
                && p.close !== null && Number.isFinite(p.x));
            if (!points.length) return;
            if (points.length > 1) {
                ctx.beginPath();
                points.forEach((p, i) => {
                    if (i === 0) ctx.moveTo(p.x, p.high as number);
                    else ctx.lineTo(p.x, p.high as number);
                });
                [...points].reverse().forEach((p) => {
                    ctx.lineTo(p.x, p.low as number);
                });
                ctx.closePath();
                const grad = ctx.createLinearGradient(0,
                    Math.min(...points.map((p) => p.high as number)),
                    0, Math.max(...points.map((p) => p.low as number)));
                grad.addColorStop(0, String(this.options.topColor));
                grad.addColorStop(1, String(this.options.bottomColor));
                ctx.fillStyle = grad;
                ctx.fill();
            }
            ctx.beginPath();
            points.forEach((p, i) => {
                if (i === 0) ctx.moveTo(p.x, p.close as number);
                else ctx.lineTo(p.x, p.close as number);
            });
            ctx.strokeStyle = String(this.options.lineColor);
            ctx.lineWidth = 2 * h;
            ctx.stroke();
        });
    }
}

/** 投影型蜡烛（Renko / Line Break / Range）：数据由 Talyx 同款投影器生成 ✓ */
abstract class ProjectedCandleView extends OhlcCustomView {
    protected draw(target: CanvasRenderingTarget2D,
                   priceConverter: PriceToCoordinateConverter): void {
        const range = this.visibleRange;
        const from = range ? Math.max(0, Math.floor(range.from) - 1) : 0;
        const to = range ? Math.min(this.bars.length,
            Math.ceil(range.to) + 1) : this.bars.length;
        if (from >= to) return;
        target.useBitmapCoordinateSpace((scope) => {
            const ctx = scope.context;
            const h = scope.horizontalPixelRatio;
            const v = scope.verticalPixelRatio;
            const width = Math.max(1.5 * h, this.spacing * 0.70 * h);
            const up = String(this.options.upColor || '#ef5350');
            const down = String(this.options.downColor || '#26a69a');
            const borderUp = String(this.options.borderUpColor || up);
            const borderDown = String(this.options.borderDownColor || down);
            const wickUp = String(this.options.wickUpColor || up);
            const wickDown = String(this.options.wickDownColor || down);
            const toY = (price: number): number | null => {
                const y = priceConverter(price as never);
                return y === null || y === undefined ? null : Number(y) * v;
            };
            for (let index = from; index < to; index += 1) {
                const bar = this.bars[index];
                const data = bar?.originalData;
                if (!data) continue;
                const x = Number(bar.x) * h;
                if (!Number.isFinite(x)) continue;
                const open = Number(data.open);
                const high = Number(data.high);
                const low = Number(data.low);
                const close = Number(data.close);
                if (![open, high, low, close].every(Number.isFinite)) continue;
                const yOpen = toY(open);
                const yClose = toY(close);
                const yHigh = toY(high);
                const yLow = toY(low);
                if (yOpen === null || yClose === null
                        || yHigh === null || yLow === null) continue;
                const rising = close >= open;
                const fill = rising ? up : down;
                const border = rising ? borderUp : borderDown;
                const wick = rising ? wickUp : wickDown;
                // 影线（Range 的完整高低范围；Renko / LineBreak 通常等于实体）✓
                ctx.strokeStyle = wick;
                ctx.lineWidth = Math.max(1 * h, 1);
                ctx.beginPath();
                ctx.moveTo(x, yHigh);
                ctx.lineTo(x, yLow);
                ctx.stroke();
                const top = Math.min(yOpen, yClose);
                const bodyHeight = Math.max(1 * v, Math.abs(yClose - yOpen));
                ctx.fillStyle = fill;
                ctx.fillRect(x - width / 2, top, width, bodyHeight);
                ctx.strokeStyle = border;
                ctx.lineWidth = Math.max(1 * h, 1);
                ctx.strokeRect(x - width / 2, top, width, bodyHeight);
            }
        });
    }
}

/** Renko：投影砖块直接按蜡烛样式绘制（Talyx 使用普通蜡烛序列）✓ */
export class RenkoSeriesView extends ProjectedCandleView {}

/** Kagi：Talyx 同款连续折线（阳线粗 / 阴线细 + 水平肩腰连接）✓ */
export class KagiSeriesView extends OhlcCustomView {
    priceValueBuilder(point: any): number[] {
        const open = Number(point?.open);
        const close = Number(point?.close);
        return [open, close, close].filter((value) => Number.isFinite(value));
    }

    protected draw(target: CanvasRenderingTarget2D,
                   priceConverter: PriceToCoordinateConverter): void {
        const range = this.visibleRange;
        if (!range || !this.bars.length) return;
        const from = Math.max(0, Math.floor(range.from));
        const to = Math.min(this.bars.length, Math.ceil(range.to));
        if (from >= to) return;
        const up = String(this.options.yangColor
            || this.options.upColor || '#ef5350');
        const down = String(this.options.yinColor
            || this.options.downColor || '#26a69a');
        target.useBitmapCoordinateSpace((scope) => {
            const ctx = scope.context;
            const h = scope.horizontalPixelRatio;
            const v = scope.verticalPixelRatio;
            const toY = (price: number): number | null => {
                const y = priceConverter(price as never);
                return y === null || y === undefined ? null : Number(y) * v;
            };
            const segment = (yang: boolean, x1: number, p1: number,
                             x2: number, p2: number): void => {
                const y1 = toY(p1);
                const y2 = toY(p2);
                if (y1 === null || y2 === null) return;
                ctx.strokeStyle = yang ? up : down;
                ctx.lineWidth = Math.max(1, Math.round((yang ? 3 : 1) * h));
                ctx.beginPath();
                ctx.moveTo(Math.round(x1 * h), Math.round(y1));
                ctx.lineTo(Math.round(x2 * h), Math.round(y2));
                ctx.stroke();
            };
            ctx.lineCap = 'square';
            const first = this.bars[0]?.originalData;
            if (!first) return;
            let yang = Number(first.close) >= Number(first.open);
            for (let index = 0; index < to; index += 1) {
                const row = this.bars[index]?.originalData;
                if (!row) continue;
                const open = Number(row.open);
                const close = Number(row.close);
                if (!Number.isFinite(open) || !Number.isFinite(close)) continue;
                const shown = index >= from - 1;
                const x = index === from - 1
                    ? Number(this.bars[from].x) - this.spacing
                    : Number(this.bars[index].x);
                if (index >= from && index > 0) {
                    const prevX = index === from ? x - this.spacing
                        : Number(this.bars[index - 1].x);
                    segment(yang, prevX, open, x, open);
                }
                const turn = index
                    ? Number(this.bars[index - 1].originalData.open) : open;
                const turns = close > open
                    ? !yang && close > turn : yang && close < turn;
                if (turns) {
                    if (shown) {
                        segment(yang, x, open, x, turn);
                        segment(!yang, x, turn, x, close);
                    }
                    yang = !yang;
                } else if (shown) {
                    segment(yang, x, open, x, close);
                }
            }
        });
    }
}

/** P&F 点数图：Talyx 同款 X / O 列（每个价位箱一个标记）✓ */
export class PnfSeriesView extends OhlcCustomView {
    priceValueBuilder(point: any): number[] {
        const open = Number(point?.open);
        const close = Number(point?.close);
        const box = Number(point?.box) || 0;
        if (!(box > 0) || !Number.isFinite(open) || !Number.isFinite(close)) {
            return [open, close, close].filter((value) => Number.isFinite(value));
        }
        return close > open
            ? [open - box / 2, close + box / 2, close]
            : [open + box / 2, close - box / 2, close];
    }

    protected draw(target: CanvasRenderingTarget2D,
                   priceConverter: PriceToCoordinateConverter): void {
        const range = this.visibleRange;
        if (!range) return;
        const from = Math.max(0, Math.floor(range.from));
        const to = Math.min(this.bars.length, Math.ceil(range.to));
        if (from >= to) return;
        const up = String(this.options.upColor || '#ef5350');
        const down = String(this.options.downColor || '#26a69a');
        target.useBitmapCoordinateSpace((scope) => {
            const ctx = scope.context;
            const h = scope.horizontalPixelRatio;
            const v = scope.verticalPixelRatio;
            const half = Math.max(1, this.spacing * 0.4) * h;
            ctx.lineWidth = Math.max(1, Math.round(h
                * (this.spacing > 12 ? 2 : 1)));
            const toY = (price: number): number | null => {
                const y = priceConverter(price as never);
                return y === null || y === undefined ? null : Number(y) * v;
            };
            for (const rising of [true, false]) {
                ctx.strokeStyle = rising ? up : down;
                ctx.beginPath();
                for (let index = from; index < to; index += 1) {
                    const bar = this.bars[index];
                    const row = bar?.originalData;
                    if (!row) continue;
                    const open = Number(row.open);
                    const close = Number(row.close);
                    const box = Number(row.box) || 0;
                    if (!(box > 0) || !Number.isFinite(open)
                            || !Number.isFinite(close)) continue;
                    if ((close > open) !== rising) continue;
                    const count = Math.round(Math.abs(close - open) / box) + 1;
                    const middle = Number(bar.x) * h;
                    const step = rising ? box : -box;
                    for (let mark = 0; mark < count; mark += 1) {
                        const level = open + mark * step;
                        const top = toY(level + box / 2);
                        const bottom = toY(level - box / 2);
                        if (top === null || bottom === null) continue;
                        const y1 = top;
                        const y2 = bottom;
                        const gap = (y2 - y1) * 0.1;
                        if (rising) {
                            ctx.moveTo(middle - half, y1 + gap);
                            ctx.lineTo(middle + half, y2 - gap);
                            ctx.moveTo(middle + half, y1 + gap);
                            ctx.lineTo(middle - half, y2 - gap);
                        } else {
                            ctx.moveTo(middle + half, (y1 + y2) / 2);
                            ctx.ellipse(middle, (y1 + y2) / 2, half,
                                Math.max(0.5, Math.abs(y2 - y1) / 2 * 0.8),
                                0, 0, Math.PI * 2);
                        }
                    }
                }
                ctx.stroke();
            }
        });
    }
}

/** Line Break 折线图：投影后的突破线按蜡烛样式绘制 ✓ */
export class LineBreakSeriesView extends ProjectedCandleView {}

/** Range 范围图：投影后的固定范围柱按蜡烛样式绘制（含高低影线）✓ */
export class RangeSeriesView extends ProjectedCandleView {}

/** 高-低：每根 K 线只画最高到最低的竖线 ✓ */
export class HighLowSeriesView extends OhlcCustomView {
    protected draw(target: CanvasRenderingTarget2D,
                   priceConverter: PriceToCoordinateConverter): void {
        target.useBitmapCoordinateSpace((scope) => {
            const ctx = scope.context;
            const h = scope.horizontalPixelRatio;
            const v = scope.verticalPixelRatio;
            for (const bar of this.visibleSlice()) {
                const data = bar.originalData;
                if (!data) continue;
                const high = Number(data.high);
                const low = Number(data.low);
                if (!Number.isFinite(high) || !Number.isFinite(low)) continue;
                const y1 = priceConverter(high as never);
                const y2 = priceConverter(low as never);
                if (y1 === null || y1 === undefined || y2 === null
                        || y2 === undefined) continue;
                const x = Number(bar.x) * h;
                if (!Number.isFinite(x)) continue;
                ctx.strokeStyle = data.close >= data.open
                    ? String(this.options.upColor)
                    : String(this.options.downColor);
                ctx.lineWidth = 1.5 * h;
                ctx.beginPath();
                ctx.moveTo(x, Number(y1) * v);
                ctx.lineTo(x, Number(y2) * v);
                ctx.stroke();
            }
        });
    }
}

/** Footprint 足迹图：蜡烛 + 价位买卖量格子 + POC / 失衡高亮 ✓
 *
 * 数据带 `footprint` 时画格子；没有逐笔数据时只画 OHLC 蜡烛
 * （等价于自动回退普通 K 线，不伪造成交）。
 */
export class FootprintSeriesView extends OhlcCustomView {
    protected draw(target: CanvasRenderingTarget2D,
                   priceConverter: PriceToCoordinateConverter): void {
        target.useBitmapCoordinateSpace((scope) => {
            const ctx = scope.context;
            const h = scope.horizontalPixelRatio;
            const v = scope.verticalPixelRatio;
            const bars = this.visibleSlice();
            const toY = (price: number): number | null => {
                const y = priceConverter(price as never);
                return y === null || y === undefined ? null : Number(y) * v;
            };
            const up = String(this.options.upColor);
            const down = String(this.options.downColor);
            const buyColor = String(this.options.buyColor || '#26a69a');
            const sellColor = String(this.options.sellColor || '#ef5350');
            const pocColor = String(this.options.pocColor || '#ffd54f');
            for (let index = 0; index < bars.length; index += 1) {
                const bar = bars[index];
                const data = bar.originalData;
                if (!data) continue;
                const x = Number(bar.x) * h;
                if (!Number.isFinite(x)) continue;
                const nextX = index + 1 < bars.length
                    ? Number(bars[index + 1].x) * h : x;
                const spacing = Math.max(1, Math.abs(nextX - x) || 8 * h);
                const high = toY(Number(data.high));
                const low = toY(Number(data.low));
                const open = toY(Number(data.open));
                const close = toY(Number(data.close));
                const rising = Number(data.close) >= Number(data.open);
                const color = rising ? up : down;
                // —— 蜡烛（无 footprint 数据时这就是完整回退显示）——
                if (high !== null && low !== null) {
                    ctx.strokeStyle = color;
                    ctx.lineWidth = Math.max(1 * h, spacing * 0.05);
                    ctx.beginPath();
                    ctx.moveTo(x, high);
                    ctx.lineTo(x, low);
                    ctx.stroke();
                }
                if (open !== null && close !== null) {
                    const top = Math.min(open, close);
                    const bottom = Math.max(open, close);
                    const body = Math.max(1.2 * h, Math.min(spacing * 0.18, 8 * h));
                    ctx.fillStyle = color;
                    ctx.fillRect(x - body / 2, top, body,
                        Math.max(1 * v, bottom - top));
                }
                const fp = data.footprint;
                const levels = Array.isArray(fp?.levels) ? fp.levels : [];
                if (!levels.length || spacing < 16 * h) continue;
                const rows = levels
                    .map((level: any) => ({
                        level,
                        y: toY(Number(level?.price)),
                    }))
                    .filter((row: any) => row.y !== null
                        && Number.isFinite(Number(row.y)));
                if (rows.length < 1) continue;
                const half = Math.max(2 * h, Math.min(spacing * 0.42, 34 * h));
                let maxVolume = 1;
                for (const level of levels) {
                    maxVolume = Math.max(maxVolume,
                        Number(level?.buy || 0) + Number(level?.sell || 0));
                }
                const firstY = rows[0].y as number;
                const lastY = rows[rows.length - 1].y as number;
                const rowHeight = rows.length > 1
                    ? Math.abs(lastY - firstY) / (rows.length - 1)
                    : Math.max(8 * v, spacing * 0.2);
                const pocPrice = Number(fp?.poc);
                for (let k = 0; k < rows.length; k += 1) {
                    const { level, y } = rows[k] as { level: any; y: number };
                    const nextY = k + 1 < rows.length
                        ? (rows[k + 1].y as number) : y + rowHeight;
                    const top = Math.min(y, nextY);
                    const height = Math.max(1 * v, Math.abs(nextY - y));
                    const total = Number(level.buy || 0) + Number(level.sell || 0);
                    const intensity = 0.16
                        + 0.64 * Math.min(1, total / maxVolume);
                    ctx.fillStyle = hexRgba(buyColor, intensity);
                    ctx.fillRect(x - half, top, half, height);
                    ctx.fillStyle = hexRgba(sellColor, intensity);
                    ctx.fillRect(x, top, half, height);
                    const side = String(level.imbalance || '');
                    if (side === 'buy' || side === 'sell') {
                        ctx.strokeStyle = side === 'buy' ? buyColor : sellColor;
                        ctx.lineWidth = 1 * h;
                        ctx.strokeRect(x - half, top, half * 2, height);
                    }
                    if (Number.isFinite(pocPrice)
                            && Number(level.price) === pocPrice) {
                        ctx.strokeStyle = pocColor;
                        ctx.lineWidth = 1.5 * h;
                        ctx.strokeRect(x - half, top, half * 2, height);
                    }
                    if (rowHeight >= 11 * v && half >= 18 * h) {
                        ctx.fillStyle = '#ffffff';
                        ctx.font = `${Math.max(9, Math.min(11,
                            rowHeight / v - 1))}px sans-serif`;
                        ctx.textBaseline = 'middle';
                        ctx.textAlign = 'right';
                        ctx.fillText(String(Math.round(Number(level.buy || 0))),
                            x - 1 * h, top + height / 2);
                        ctx.textAlign = 'left';
                        ctx.fillText(String(Math.round(Number(level.sell || 0))),
                            x + 1 * h, top + height / 2);
                    }
                }
            }
        });
    }
}

export function createChartSeries(
        chart: {
            addSeries: Function;
            addCustomSeries?: Function;
        },
        kind: string,
        pal: { up: string; down: string; line: string },
        colors: {
            up: string; down: string;
            borderUp: string; borderDown: string;
            wickUp: string; wickDown: string;
        },
        basePrice = 0,
): unknown {
    if (kind === 'line' || kind === 'line-markers' || kind === 'step-line') {
        return chart.addSeries(LineSeries, {
            color: pal.line, lineWidth: 2, priceLineVisible: true,
            lastValueVisible: true,
            lineType: kind === 'step-line' ? 1 : 0,
            pointMarkersVisible: kind === 'line-markers',
            pointMarkersRadius: kind === 'line-markers' ? 2.5 : undefined,
        });
    }
    if (kind === 'area') {
        return chart.addSeries(AreaSeries, {
            lineColor: pal.line, topColor: `${pal.line}66`,
            bottomColor: `${pal.line}05`, lineWidth: 2,
        });
    }
    if (kind === 'baseline') {
        return chart.addSeries(BaselineSeries, {
            baseValue: { type: 'price', price: Number(basePrice) || 0 },
            topLineColor: pal.up, topFillColor1: `${pal.up}55`,
            topFillColor2: `${pal.up}08`,
            bottomLineColor: pal.down,
            bottomFillColor1: `${pal.down}08`,
            bottomFillColor2: `${pal.down}55`,
        });
    }
    if (kind === 'bar') {
        return chart.addSeries(BarSeries, {
            upColor: colors.up, downColor: colors.down,
            thinBars: false, openVisible: true,
        });
    }
    if (kind === 'heikin-ashi' || kind === 'black-gold'
            || kind === 'volume-candle' || kind === 'columns') {
        // ★ 黑金 = Heikin Ashi（minibt pta.ha）OHLC 变换，样式仍是普通 K 线 ✓
        const base: Record<string, unknown> = {
            upColor: colors.up, downColor: colors.down,
            borderUpColor: colors.borderUp,
            borderDownColor: colors.borderDown,
            wickUpColor: colors.wickUp, wickDownColor: colors.wickDown,
        };
        if (kind === 'columns') {
            base.wickVisible = false;
            base.borderVisible = false;
        }
        return chart.addSeries(CandlestickSeries, base);
    }
    if (kind === 'hlc-area' && typeof chart.addCustomSeries === 'function') {
        return chart.addCustomSeries(new HlcAreaSeriesView(), {
            lineColor: pal.line,
            topColor: `${pal.line}38`,
            bottomColor: `${pal.line}08`,
            upColor: colors.up, downColor: colors.down,
        });
    }
    if (kind === 'high-low' && typeof chart.addCustomSeries === 'function') {
        return chart.addCustomSeries(new HighLowSeriesView(), {
            upColor: colors.up, downColor: colors.down,
        });
    }
    if (kind === 'renko') {
        if (typeof chart.addCustomSeries === 'function') {
            return chart.addCustomSeries(new RenkoSeriesView(), {
                upColor: colors.up, downColor: colors.down,
                borderUpColor: colors.borderUp, borderDownColor: colors.borderDown,
                wickUpColor: colors.wickUp, wickDownColor: colors.wickDown,
                brickSize: 0,
            });
        }
        // 自定义系列不可用时回退普通蜡烛（数据仍是同一时间轴 ✓）
        return chart.addSeries(CandlestickSeries, {
            upColor: colors.up, downColor: colors.down,
            borderUpColor: colors.borderUp,
            borderDownColor: colors.borderDown,
            wickUpColor: colors.wickUp, wickDownColor: colors.wickDown,
        });
    }
    if (kind === 'kagi' || kind === 'pnf'
            || kind === 'line-break' || kind === 'range') {
        if (typeof chart.addCustomSeries === 'function') {
            const common = {
                upColor: colors.up, downColor: colors.down,
                borderUpColor: colors.borderUp, borderDownColor: colors.borderDown,
                wickUpColor: colors.wickUp, wickDownColor: colors.wickDown,
                lineColor: pal.line,
            };
            if (kind === 'kagi') {
                return chart.addCustomSeries(new KagiSeriesView(), {
                    ...common, reversalSize: 0,
                    yangColor: colors.up, yinColor: colors.down,
                });
            }
            if (kind === 'pnf') {
                return chart.addCustomSeries(new PnfSeriesView(), {
                    ...common, boxSize: 0, reversal: 3,
                });
            }
            if (kind === 'line-break') {
                return chart.addCustomSeries(new LineBreakSeriesView(), {
                    ...common, lineCount: 3,
                });
            }
            return chart.addCustomSeries(new RangeSeriesView(), {
                ...common, rangeSize: 0,
            });
        }
        // 不支持自定义系列时回退普通蜡烛（同一时间轴 ✓）
        return chart.addSeries(CandlestickSeries, {
            upColor: colors.up, downColor: colors.down,
            borderUpColor: colors.borderUp,
            borderDownColor: colors.borderDown,
            wickUpColor: colors.wickUp, wickDownColor: colors.wickDown,
        });
    }
    if (kind === 'footprint') {
        if (typeof chart.addCustomSeries === 'function') {
            return chart.addCustomSeries(new FootprintSeriesView(), {
                upColor: colors.up, downColor: colors.down,
                buyColor: colors.up, sellColor: colors.down,
                pocColor: '#ffd54f',
            });
        }
        // 不支持自定义系列时仍按蜡烛显示（自动回退 ✓）
        return chart.addSeries(CandlestickSeries, {
            upColor: colors.up, downColor: colors.down,
            borderUpColor: colors.borderUp,
            borderDownColor: colors.borderDown,
            wickUpColor: colors.wickUp, wickDownColor: colors.wickDown,
        });
    }
    return null;
}
