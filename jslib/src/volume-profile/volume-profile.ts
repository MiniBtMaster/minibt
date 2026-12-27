/**
 * 成交量分布（Volume Profile）画线工具（TalyxTerminal 风格 ✓）
 *
 * 两点定范围：p1 / p2 的时间（或 bar 序号）确定统计区间；把区间内每根 K 线
 * 的成交量按价格区间分摊到 N 个等宽价格档，拆成上涨 / 下跌成交量、POC（成交
 * 最密集档）与 70% 价值区（VAH / VAL），在两点横向区间内画横向直方图。
 */
import { CanvasRenderingTarget2D } from 'fancy-canvas';
import { resolveContrastText, resolveLabelColors } from '../drawing/label-theme';
import { Point } from '../drawing/data-source';
import { DrawingOptions } from '../drawing/options';
import { DrawingPaneRenderer } from '../drawing/pane-renderer';
import { TwoPointDrawingPaneView } from '../drawing/pane-view';
import { SimpleTwoPointDrawing } from '../drawing/simple-two-point';
import { ct, ctf } from '../desk/chart-text-i18n';

export interface VolumeProfileBar {
    time: number;
    open: number;
    high: number;
    low: number;
    close: number;
    volume: number;
}

export interface VolumeProfileBin {
    low: number;
    high: number;
    volume: number;
    upVolume: number;
    downVolume: number;
}

export interface VolumeProfileResult {
    bins: VolumeProfileBin[];
    bottom: number;
    top: number;
    step: number;
    peakVolume: number;
    totalVolume: number;
    pocIndex: number;
    pocPrice: number;
    valueAreaFrom: number;
    valueAreaTo: number;
    valueAreaLow: number;
    valueAreaHigh: number;
    barCount: number;
    /** 逐笔真实分布：笔数 / 数据源（bars / ticks）✓ */
    tickCount?: number;
    source?: string;
}

export interface VolumeProfileOptions extends DrawingOptions {
    upVolumeColor: string;
    downVolumeColor: string;
    pocColor: string;
    valueAreaColor: string;
    textColor: string;
    backgroundColor: string;
    fontSize: number;
    bins: number;
    valueAreaPercent: number;
    opacity?: number;
    showLabels?: boolean;
    /** 优先请求逐笔 / intrabar 真实分布（失败自动回退 K 线分摊）✓ */
    useIntrabar?: boolean;
    /** O7 逐笔 CSV（time,price,volume,direction；可空）✓ */
    intrabarCsv?: string;
    /** O7 无逐笔时允许后端低周期 K 线兜底 ✓ */
    useBarsFallback?: boolean;
    /** B9 历史逐笔回看天数（1..30，默认 5）✓ */
    tickDays?: number;
    /** Item 7：Session / Visible / Composite / 多区间比较 ✓ */
    profileMode?: VolumeProfileMode;
    sessionCount?: number;
    showDeveloping?: boolean;
    showNakedPoc?: boolean;
    showDelta?: boolean;
    showPreviousSessions?: number;
    highlightValueArea?: boolean;
    /** Item 3：Session 时区偏移小时 / 夜盘归属；POC/VA 拖拽覆盖；并排布局 ✓ */
    sessionTimezoneOffsetHours?: number;
    pocPriceOverride?: number | null;
    valueAreaLowOverride?: number | null;
    valueAreaHighOverride?: number | null;
    layoutMode?: 'overlay' | 'side-by-side';
    compareRanges?: string | Array<{ from: number; to: number;
        label?: string }>;
}

function seriesPriceCoord(series: any, price: number): number | null {
    try {
        const coord = series?.priceToCoordinate?.(price);
        return coord === null || coord === undefined
            ? null : Number(coord);
    } catch { return null; }
}
function fmtPrice(value: number): string {
    const abs = Math.abs(Number(value) || 0);
    return abs >= 1000 ? Number(value).toFixed(1)
        : Number(value).toPrecision(6).replace(/\.?0+$/, '');
}
const DEFAULT_BINS = 24;
export type VolumeProfileMode = 'range' | 'session' | 'visible' | 'composite';

/** Item 3：按交易所时区偏移归属交易日（夜盘可归次日 / 当日）✓ */
export function volumeSessionDay(time: number, offsetHours = 0): number {
    const offset = (Number(offsetHours) || 0) * 3600;
    return Math.floor((Number(time) + offset) / 86400) * 86400 - offset;
}

/** Item 3：解析自定义比较区间文本 `from-to;from-to` ✓ */
export function parseCompareRanges(raw: unknown): Array<{
    from: number; to: number; label?: string;
}> {
    if (Array.isArray(raw)) {
        return raw.map((row: any) => ({
            from: Number(row?.from), to: Number(row?.to),
            ...(row?.label ? { label: String(row.label) } : {}),
        })).filter((row) => Number.isFinite(row.from)
            && Number.isFinite(row.to));
    }
    const out: Array<{ from: number; to: number }> = [];
    for (const part of String(raw || '').split(/[;\n]+/)) {
        const text = part.trim();
        if (!text) continue;
        const m = /^(-?[\d.]+)\s*[-~:]\s*(-?[\d.]+)$/.exec(text);
        if (!m) continue;
        const from = Number(m[1]), to = Number(m[2]);
        if (Number.isFinite(from) && Number.isFinite(to)) out.push({ from, to });
    }
    return out;
}

/** Item 7：按模式解析统计区间（range / session / visible / composite）✓ */
export function resolveVolumeProfileRange(
    mode: VolumeProfileMode,
    bars: VolumeProfileBar[],
    from: number, to: number,
    sessionCount = 1,
    timezoneOffsetHours = 0,
): [number, number] | null {
    if (!bars.length) return null;
    const dayOf = (t: number): number =>
        volumeSessionDay(t, timezoneOffsetHours);
    if (mode === 'visible') {
        return [bars[0].time, bars[bars.length - 1].time];
    }
    if (mode === 'session') {
        const day = dayOf(from);
        const start = day;
        const end = day + 86399;
        if (!bars.some((b) => b.time >= start && b.time <= end)) {
            return [Math.min(from, to), Math.max(from, to)];
        }
        return [start, end];
    }
    if (mode === 'composite') {
        const days = Array.from(new Set(bars.map((b) => dayOf(b.time))))
            .sort((a, b) => a - b);
        const take = Math.max(1, Number(sessionCount) || 1);
        const selected = days.slice(-take);
        return [selected[0], selected[selected.length - 1] + 86400 - 1];
    }
    return [Math.min(from, to), Math.max(from, to)];
}

/** Item 7：多区间成交量分布并排比较 ✓ */
export function buildMultiRangeProfiles(
    bars: VolumeProfileBar[],
    ranges: Array<{ from: number; to: number; label?: string }>,
    bins = DEFAULT_BINS, valueAreaPercent = DEFAULT_VALUE_AREA,
): Array<{ label: string; result: VolumeProfileResult }> {
    const out: Array<{ label: string; result: VolumeProfileResult }> = [];
    (ranges || []).forEach((range, index) => {
        const result = buildVolumeProfile(bars, range.from, range.to,
            bins, valueAreaPercent);
        if (result) out.push({
            label: range.label || ct(`区间 ${index + 1}`), result,
        });
    });
    return out;
}

/** Item 7：Naked POC（历史交易日 POC 未被后续价格触达）✓ */
export function nakedPocLevels(
    bars: VolumeProfileBar[],
    beforeTime: number, limit = 3, bins = DEFAULT_BINS,
    valueAreaPercent = DEFAULT_VALUE_AREA,
    timezoneOffsetHours = 0,
): number[] {
    if (!bars.length) return [];
    const dayOf = (t: number): number =>
        volumeSessionDay(t, timezoneOffsetHours);
    const days = Array.from(new Set(bars.map((b) => dayOf(b.time))))
        .filter((day) => day < beforeTime).sort((a, b) => a - b);
    const out: number[] = [];
    for (const day of days.reverse()) {
        const dayBars = bars.filter((b) => dayOf(b.time) === day);
        const result = buildVolumeProfile(dayBars, day, day + 86399,
            bins, valueAreaPercent);
        if (!result) continue;
        const poc = result.pocPrice;
        const after = bars.filter((b) => b.time > day + 86399);
        const touched = after.some((b) => b.low <= poc && b.high >= poc);
        if (!touched) out.push(poc);
        if (out.length >= Math.max(0, Number(limit) || 0)) break;
    }
    return out.reverse();
}
const DEFAULT_VALUE_AREA = 70;

function finite(value: unknown, fallback = 0): number {
    const n = Number(value);
    return Number.isFinite(n) ? n : fallback;
}

/** 从主图（OHLC）与成交量序列按时间对齐取 bar ✓ */
export function collectVolumeProfileBars(
    series: any, volumeSeries?: any,
): VolumeProfileBar[] {
    let priceData: any[] = [];
    try {
        priceData = Array.isArray(series?.data?.()) ? series.data() : [];
    } catch {
        priceData = [];
    }
    const volumeByTime = new Map<string, number>();
    try {
        const volumeData = Array.isArray(volumeSeries?.data?.())
            ? volumeSeries.data() : [];
        for (const row of volumeData) {
            if (!row || typeof row !== 'object') continue;
            const key = String(row.time);
            volumeByTime.set(key, finite(row.value));
        }
    } catch { /* ignore */ }
    const out: VolumeProfileBar[] = [];
    for (const row of priceData) {
        if (!row || typeof row !== 'object') continue;
        const time = finite(row.time, NaN);
        const open = finite(row.open, NaN);
        const high = finite(row.high, NaN);
        const low = finite(row.low, NaN);
        const close = finite(row.close, NaN);
        if (!Number.isFinite(time) || !Number.isFinite(open)
                || !Number.isFinite(high) || !Number.isFinite(low)
                || !Number.isFinite(close)) {
            continue;
        }
        const volume = finite(
            volumeByTime.get(String(row.time))
            ?? row.volume ?? volumeByTime.get(String(time)), 0);
        out.push({ time, open, high, low, close,
            volume: Math.max(0, volume) });
    }
    return out;
}

/** 纯函数：按时间区间统计成交量分布（测试可直接调用 ✓） */
export function buildVolumeProfile(
    bars: VolumeProfileBar[], from: number, to: number,
    bins = DEFAULT_BINS, valueAreaPercent = DEFAULT_VALUE_AREA,
): VolumeProfileResult | null {
    const start = Math.min(from, to);
    const end = Math.max(from, to);
    const ranged = (bars || []).filter((bar) => {
        if (!bar || !Number.isFinite(bar.time)) return false;
        if (!Number.isFinite(bar.high) || !Number.isFinite(bar.low)) {
            return false;
        }
        return bar.time >= start && bar.time <= end;
    });
    if (!ranged.length) return null;
    let bottom = Infinity;
    let top = -Infinity;
    for (const bar of ranged) {
        bottom = Math.min(bottom, bar.low);
        top = Math.max(top, bar.high);
    }
    if (!Number.isFinite(bottom) || !Number.isFinite(top)) return null;
    const rows = Math.max(1, Math.min(500, Math.round(bins || DEFAULT_BINS)));
    const targetPercent = Math.max(1, Math.min(100,
        finite(valueAreaPercent, DEFAULT_VALUE_AREA)));
    if (top <= bottom) {
        let up = 0;
        let down = 0;
        for (const bar of ranged) {
            if (bar.volume <= 0) continue;
            if (bar.close >= bar.open) up += bar.volume;
            else down += bar.volume;
        }
        const total = up + down;
        if (!(total > 0)) return null;
        return {
            bins: [{ low: bottom, high: top, volume: total,
                upVolume: up, downVolume: down }],
            bottom, top, step: 0, peakVolume: total, totalVolume: total,
            pocIndex: 0, pocPrice: bottom,
            valueAreaFrom: 0, valueAreaTo: 0,
            valueAreaLow: bottom, valueAreaHigh: top,
            barCount: ranged.length,
        };
    }
    const step = (top - bottom) / rows;
    const up = new Array<number>(rows).fill(0);
    const down = new Array<number>(rows).fill(0);
    const edge = (index: number): number => bottom + index * step;
    for (const bar of ranged) {
        const volume = Math.max(0, finite(bar.volume));
        if (volume <= 0) continue;
        const low = bar.low;
        const high = bar.high;
        const span = high - low;
        const first = Math.min(rows - 1,
            Math.max(0, Math.floor((low - bottom) / step)));
        const last = Math.min(rows - 1,
            Math.max(0, Math.floor((high - bottom) / step)));
        const side = bar.close >= bar.open ? up : down;
        if (span <= 0) {
            side[first] += volume;
            continue;
        }
        const density = volume / span;
        for (let index = first; index <= last; index += 1) {
            const overlap = Math.min(high, edge(index + 1))
                - Math.max(low, edge(index));
            if (overlap > 0) side[index] += density * overlap;
        }
    }
    const volumes = up.map((value, index) => value + down[index]);
    const totalVolume = volumes.reduce((sum, value) => sum + value, 0);
    if (!(totalVolume > 0)) return null;
    let pocIndex = 0;
    for (let index = 1; index < rows; index += 1) {
        if (volumes[index] > volumes[pocIndex]) pocIndex = index;
    }
    const target = totalVolume * targetPercent / 100;
    let fromIndex = pocIndex;
    let toIndex = pocIndex;
    let inside = volumes[pocIndex];
    while (inside < target && (fromIndex > 0 || toIndex < rows - 1)) {
        const below = fromIndex > 0 ? volumes[fromIndex - 1] : -1;
        const above = toIndex < rows - 1 ? volumes[toIndex + 1] : -1;
        if (above >= below) {
            toIndex += 1;
            inside += above;
        } else {
            fromIndex -= 1;
            inside += below;
        }
    }
    const price = (row: number): number => bottom + row * step;
    return {
        bins: volumes.map((volume, index) => ({
            low: price(index), high: price(index + 1), volume,
            upVolume: up[index], downVolume: down[index],
        })),
        bottom, top, step, peakVolume: volumes[pocIndex],
        totalVolume, pocIndex, pocPrice: price(pocIndex + 0.5),
        valueAreaFrom: fromIndex, valueAreaTo: toIndex,
        valueAreaLow: price(fromIndex), valueAreaHigh: price(toIndex + 1),
        barCount: ranged.length,
    };
}

interface RenderedBin {
    y: number;
    height: number;
    upRatio: number;
    downRatio: number;
    inside: boolean;
}

class VolumeProfilePaneView extends TwoPointDrawingPaneView {
    declare _source: VolumeProfile;
    private _result: VolumeProfileResult | null = null;
    private _rendered: RenderedBin[] = [];
    private _profileTop: number | null = null;
    private _profileBottom: number | null = null;
    private _cacheKey = '';
    private _cacheResult: VolumeProfileResult | null = null;
    _developing: VolumeProfileResult | null = null;
    _nakedPocs: number[] = [];
    _compareResults: VolumeProfileResult[] = [];

    constructor(source: VolumeProfile) {
        super(source);
        this._source = source;
    }

    update(): void {
        super.update();
        this._result = null;
        this._rendered = [];
        this._profileTop = null;
        this._profileBottom = null;
        const p1 = this._source.p1;
        const p2 = this._source.p2;
        if (!p1 || !p2) return;
        const bars = collectVolumeProfileBars(
            this._source.series, this._source.volumeSeries);
        if (!bars.length) return;
        const timeOf = (point: Point): number | null => {
            const numeric = Number(point.time);
            if (Number.isFinite(numeric)) return numeric;
            if (typeof point.time === 'object') {
                const value = Number(point.time);
                if (Number.isFinite(value)) return value;
            }
            const index = Math.round(Number(point.logical));
            if (Number.isFinite(index) && bars[index]) return bars[index].time;
            return null;
        };
        let from = timeOf(p1);
        let to = timeOf(p2);
        if (from === null || to === null) return;
        const options = this._source._options;
        const mode = (options.profileMode || 'range') as VolumeProfileMode;
        const tz = Number(options.sessionTimezoneOffsetHours) || 0;
        const resolved = resolveVolumeProfileRange(mode, bars, from, to,
            Number(options.sessionCount) || 1, tz);
        if (resolved) { from = resolved[0]; to = resolved[1]; }
        // Item 7：developing / naked POC / 前序 session 对比 ✓
        this._developing = null;
        this._nakedPocs = [];
        this._compareResults = [];
        if (options.showDeveloping) {
            const lastBar = bars[bars.length - 1];
            const devTo = Math.min(to, lastBar?.time ?? to);
            this._developing = buildVolumeProfile(bars, from,
                Math.max(from, devTo), options.bins,
                options.valueAreaPercent);
        }
        if (options.showNakedPoc) {
            this._nakedPocs = nakedPocLevels(bars, from, 3,
                options.bins, options.valueAreaPercent, tz);
        }
        const customRanges = parseCompareRanges(options.compareRanges);
        if (customRanges.length) {
            for (const range of customRanges) {
                const prev = buildVolumeProfile(bars, range.from, range.to,
                    options.bins, options.valueAreaPercent);
                if (prev) this._compareResults.push(prev);
            }
        }
        const prevCount = Math.max(0, Number(options.showPreviousSessions) || 0);
        if (prevCount > 0 && !customRanges.length) {
            const dayOf = (t: number) => volumeSessionDay(t, tz);
            const days = Array.from(new Set(bars.map((b) =>
                dayOf(b.time)))).filter((d) => d < from)
                .sort((a, b) => a - b).slice(-prevCount);
            for (const day of days) {
                const prev = buildVolumeProfile(bars, day, day + 86399,
                    options.bins, options.valueAreaPercent);
                if (prev) this._compareResults.push(prev);
            }
        }
        const requestKey = [
            from, to, options.bins || 24,
            options.valueAreaPercent || 70,
        ].join('|');
        let result: VolumeProfileResult | null = null;
        if (options.useIntrabar !== false) {
            const source = this._source;
            if (source._intrabarResult
                    && source._intrabarKey === requestKey) {
                result = source._intrabarResult;
            } else if (source.requestIntrabar
                    && source._intrabarPendingKey !== requestKey) {
                source._intrabarPendingKey = requestKey;
                try {
                    source.requestIntrabar({
                        request_id: requestKey,
                        from, to,
                        bins: Number(options.bins) || 24,
                        value_area_percent: Number(
                            options.valueAreaPercent) || 70,
                    });
                } catch { /* ignore */ }
            }
        }
        // ★ K 线分布缓存：pan / zoom / hover 只重投影坐标，不重复重算分布 ✓
        let totalVolume = 0;
        for (const bar of bars) totalVolume += Number(bar.volume) || 0;
        const last = bars[bars.length - 1];
        const first = bars[0];
        const cacheKey = [
            bars.length, first?.time, last?.time, last?.high, last?.low,
            last?.close, last?.volume, totalVolume, from, to,
            options.bins, options.valueAreaPercent,
        ].join('|');
        if (!result) {
            if (cacheKey === this._cacheKey && this._cacheResult) {
                result = this._cacheResult;
            } else {
                result = buildVolumeProfile(bars, from, to,
                    options.bins, options.valueAreaPercent);
                this._cacheKey = cacheKey;
                this._cacheResult = result;
            }
        }
        if (!result) return;
        if (Number.isFinite(Number(options.pocPriceOverride))) {
            result = { ...result,
                pocPrice: Number(options.pocPriceOverride) };
        }
        if (Number.isFinite(Number(options.valueAreaLowOverride))) {
            result = { ...result,
                valueAreaLow: Number(options.valueAreaLowOverride) };
        }
        if (Number.isFinite(Number(options.valueAreaHighOverride))) {
            result = { ...result,
                valueAreaHigh: Number(options.valueAreaHighOverride) };
        }
        this._result = result;
        const series = this._source.series;
        for (let index = 0; index < result.bins.length; index += 1) {
            const bin = result.bins[index];
            if (!(bin.volume > 0)) continue;
            const top = series.priceToCoordinate(bin.high);
            const bottom = series.priceToCoordinate(bin.low);
            if (top === null || bottom === null) continue;
            const y = Math.min(top, bottom);
            const height = Math.max(result.step === 0 ? 1 : 0,
                Math.abs(bottom - top));
            const inside = index >= result.valueAreaFrom
                && index <= result.valueAreaTo;
            this._rendered.push({
                y, height,
                upRatio: result.peakVolume > 0
                    ? bin.upVolume / result.peakVolume : 0,
                downRatio: result.peakVolume > 0
                    ? bin.downVolume / result.peakVolume : 0,
                inside,
            });
        }
        const topY = series.priceToCoordinate(result.top);
        const bottomY = series.priceToCoordinate(result.bottom);
        if (topY !== null && bottomY !== null) {
            this._profileTop = Math.min(topY, bottomY);
            this._profileBottom = Math.max(topY, bottomY);
        }
        // ★ VolumeProfile 双锚点沿 POC 线跟随（视觉 / 命中手柄）✓
        const pocCoord = series.priceToCoordinate(result.pocPrice);
        if (pocCoord !== null && pocCoord !== undefined) {
            if (this._p1.x !== null && this._p1.y !== null) {
                this._p1 = { x: this._p1.x, y: pocCoord as any };
            }
            if (this._p2.x !== null && this._p2.y !== null) {
                this._p2 = { x: this._p2.x, y: pocCoord as any };
            }
        }
        (this as any)._pocY = Number(pocCoord);
        (this as any)._vahY = Number(series.priceToCoordinate(
            result.valueAreaHigh));
        (this as any)._valY = Number(series.priceToCoordinate(
            result.valueAreaLow));
    }

    renderer(): DrawingPaneRenderer {
        return new VolumeProfileRenderer(
            this._p1, this._p2, this._source._options,
            this._result, this._rendered,
            this._profileTop, this._profileBottom,
            this._developing, this._nakedPocs, this._compareResults,
        );
    }

    containsPoint(x: number, y: number): boolean {
        if (this._p1.x === null || this._p2.x === null) return false;
        const left = Math.min(this._p1.x, this._p2.x) - 6;
        const right = Math.max(this._p1.x, this._p2.x) + 6;
        if (x < left || x > right) return false;
        const top = this._profileTop ?? Math.min(
            this._p1.y ?? Infinity, this._p2.y ?? Infinity);
        const bottom = this._profileBottom ?? Math.max(
            this._p1.y ?? -Infinity, this._p2.y ?? -Infinity);
        return y >= top - 6 && y <= bottom + 6;
    }
}

class VolumeProfileRenderer extends DrawingPaneRenderer {
    declare _options: VolumeProfileOptions;

    constructor(
        private readonly p1: { x: number | null; y: number | null },
        private readonly p2: { x: number | null; y: number | null },
        options: VolumeProfileOptions,
        private readonly result: VolumeProfileResult | null,
        private readonly rows: RenderedBin[],
        private readonly profileTop: number | null,
        private readonly profileBottom: number | null,
        private readonly developing: VolumeProfileResult | null = null,
        private readonly nakedPocs: number[] = [],
        private readonly compareResults: VolumeProfileResult[] = [],
    ) {
        super(options);
    }

    draw(target: CanvasRenderingTarget2D): void {
        target.useBitmapCoordinateSpace((scope) => {
            if (this.p1.x === null || this.p1.y === null
                    || this.p2.x === null || this.p2.y === null) {
                return;
            }
            const ctx = scope.context;
            const h = scope.horizontalPixelRatio;
            const v = scope.verticalPixelRatio;
            const x1 = this.p1.x * h;
            const y1 = this.p1.y * v;
            const x2 = this.p2.x * h;
            const y2 = this.p2.y * v;
            const left = Math.min(x1, x2);
            const right = Math.max(x1, x2);
            if (!this.result || !this.rows.length) {
                ctx.save();
                ctx.strokeStyle = this._options.lineColor || '#8b93a1';
                ctx.lineWidth = Math.max(1, this._options.width || 1) * h;
                ctx.setLineDash([5 * h, 4 * h]);
                ctx.beginPath();
                ctx.moveTo(left, y1);
                ctx.lineTo(right, y2);
                ctx.stroke();
                ctx.restore();
                if (this._options.text) {
                    this._drawText(scope, ct('成交量分布（区间内无成交量）'), left,
                        Math.min(y1, y2) - 6 * v);
                }
                return;
            }
            const result = this.result;
            const colCount = this._options.layoutMode === 'side-by-side'
                ? 1 + this.compareResults.length : 1;
            const interval = Math.max(right - left, 24 * h);
            const mainSpan = colCount > 1 ? interval / colCount : interval;
            const histWidth = mainSpan * 0.72;
            ctx.save();
            const baseOpacity = Math.max(0.1, Math.min(1,
                Number(this._options.opacity ?? 1) || 1));
            for (const row of this.rows) {
                const rowTop = row.y * v;
                const height = Math.max(1 * v, row.height * v);
                const opacity = (row.inside ? 0.78 : 0.42) * baseOpacity;
                ctx.globalAlpha = opacity;
                const upWidth = histWidth * row.upRatio;
                const downWidth = histWidth * row.downRatio;
                if (upWidth > 0.2) {
                    ctx.fillStyle = this._options.upVolumeColor;
                    ctx.fillRect(left, rowTop, upWidth, height);
                }
                if (downWidth > 0.2) {
                    ctx.fillStyle = this._options.downVolumeColor;
                    ctx.fillRect(left + upWidth, rowTop, downWidth, height);
                }
            }
            ctx.globalAlpha = 1;
            // POC 线 + 价值区边界
            const pocY = this._sourcePrice(result.pocPrice, v);
            if (pocY !== null) {
                ctx.strokeStyle = this._options.pocColor;
                ctx.lineWidth = Math.max(1.5, 2 * v);
                ctx.setLineDash([]);
                ctx.beginPath();
                ctx.moveTo(left, pocY);
                ctx.lineTo(left + interval, pocY);
                ctx.stroke();
            }
            for (const value of [result.valueAreaHigh, result.valueAreaLow]) {
                const y = this._sourcePrice(value, v);
                if (y === null) continue;
                ctx.strokeStyle = this._options.valueAreaColor;
                ctx.lineWidth = 1 * v;
                ctx.setLineDash([4 * h, 4 * h]);
                ctx.beginPath();
                ctx.moveTo(left, y);
                ctx.lineTo(left + interval, y);
                ctx.stroke();
            }
            ctx.setLineDash([]);
            // 范围外框
            if (this.profileTop !== null && this.profileBottom !== null) {
                ctx.strokeStyle = this._options.valueAreaColor;
                ctx.lineWidth = 1 * v;
                ctx.strokeRect(left, this.profileTop * v, interval,
                    Math.max(1 * v,
                        (this.profileBottom - this.profileTop) * v));
            }
            // Item 7/3：前序 session 对比（淡色直方图；side-by-side 时分栏）
            let compareIndex = 0;
            for (const extra of this.compareResults) {
                const colLeft = this._options.layoutMode === 'side-by-side'
                    ? left + (compareIndex + 1) * mainSpan : left;
                compareIndex += 1;
                ctx.save();
                ctx.globalAlpha = 0.22;
                ctx.fillStyle = this._options.downVolumeColor;
                const total = Math.max(1e-9, extra.totalVolume);
                const toY = (price: number): number | null => {
                    if (!result || !(result.top > result.bottom)) return null;
                    if (this.profileTop === null
                            || this.profileBottom === null) return null;
                    const pct = (price - result.bottom)
                        / (result.top - result.bottom);
                    return (this.profileBottom + (this.profileTop
                        - this.profileBottom) * pct) * v;
                };
                for (const bin of extra.bins) {
                    if (!(bin.volume > 0)) continue;
                    const topCoord = toY(bin.high);
                    const bottomCoord = toY(bin.low);
                    if (topCoord === null || bottomCoord === null) continue;
                    const y = Math.min(topCoord, bottomCoord);
                    const hgt = Math.max(1 * v,
                        Math.abs(bottomCoord - topCoord));
                    const w = histWidth * 0.5 * (bin.volume / total) * 6;
                    ctx.fillRect(colLeft, y, Math.min(w, histWidth * 0.5), hgt);
                }
                ctx.restore();
            }
            // Item 7：Naked POC 虚线
            for (const poc of this.nakedPocs) {
                const y = this._sourcePrice(poc, v);
                if (y === null) continue;
                ctx.save();
                ctx.strokeStyle = this._options.pocColor;
                ctx.lineWidth = 1.5 * v;
                ctx.setLineDash([6 * h, 4 * h]);
                ctx.beginPath();
                ctx.moveTo(left, y);
                ctx.lineTo(right, y);
                ctx.stroke();
                ctx.restore();
                this._drawText(scope, `Naked POC ${fmtPrice(poc)}`,
                    left, y - 8 * v, this._options.pocColor);
            }
            // Item 7：Developing POC / VAH / VAL 标签
            if (this.developing) {
                const dev = this.developing;
                const y = this._sourcePrice(dev.pocPrice, v);
                if (y !== null) {
                    this._drawText(scope,
                        `Developing POC ${fmtPrice(dev.pocPrice)}`,
                        left, y + 16 * v, this._options.pocColor);
                }
            }
            if (this._options.showLabels !== false) {
                const labelY = (this.profileTop
                    ?? Math.min(y1, y2)) * v - 7 * v;
                const fmt = (value: number): string => {
                    const abs = Math.abs(value);
                    return abs >= 1000 ? value.toFixed(1) : value.toPrecision(6)
                        .replace(/\.?0+$/, '');
                };
                const vaPct = finite(this._options.valueAreaPercent, 70);
                const countText = result.source === 'ticks'
                    ? ctf('{v1} 笔', { v1: result.tickCount || result.barCount })
                    : (result.source === 'bars'
                        ? ctf('{v1} 根(近似)', { v1: result.barCount })
                        : ct(`${result.barCount} 根`));
                const totalDelta = result.bins.reduce((sum, bin) =>
                    sum + (Number(bin.upVolume) || 0)
                    - (Number(bin.downVolume) || 0), 0);
                const deltaText = this._options.showDelta
                    ? ` · Δ ${totalDelta >= 0 ? '+' : ''}${fmt(totalDelta)}` : '';
                const mode = this._options.profileMode
                    && this._options.profileMode !== 'range'
                    ? ` · ${this._options.profileMode}` : '';
                this._drawText(scope,
                    `VP${mode} · ${countText} · ${ct('总量')} `
                    + `${fmt(result.totalVolume)} · ${ct('价值区')} ${vaPct}%`
                    + deltaText, left, labelY);
                const tagX = left + interval * 0.74 + 5 * h;
                if (pocY !== null) {
                    this._drawText(scope, `POC ${fmt(result.pocPrice)}`,
                        tagX, pocY, this._options.pocColor);
                }
                for (const [value, name] of [
                    [result.valueAreaHigh, 'VAH'],
                    [result.valueAreaLow, 'VAL'],
                ] as Array<[number, string]>) {
                    const y = this._sourcePrice(value, v);
                    if (y === null) continue;
                    this._drawText(scope, `${name} ${fmt(value)}`,
                        tagX, y, this._options.textColor);
                }
            }
            // 双锚点手柄（沿 POC 线）✓
            ctx.save();
            ctx.fillStyle = '#0f1115';
            ctx.strokeStyle = this._options.pocColor || '#f5a623';
            ctx.lineWidth = 1.5 * h;
            for (const [ax, ay] of [[x1, y1], [x2, y2]] as Array<
                [number, number]>) {
                ctx.beginPath();
                ctx.arc(ax, ay, 3.5 * h, 0, Math.PI * 2);
                ctx.fill();
                ctx.stroke();
            }
            ctx.restore();
            ctx.restore();
        });
    }

    private _sourcePrice(price: number, ratio: number): number | null {
        // 由 pane view 计算好的价格坐标更准确；这里用结果区间线性映射兜底（保持
        // 主图价格轴坐标一致：pane view 的 bins 已按真实价格轴投影）。
        const result = this.result;
        if (!result || !(result.top > result.bottom)) return null;
        if (this.profileTop === null || this.profileBottom === null) return null;
        const pct = (price - result.bottom) / (result.top - result.bottom);
        const y = this.profileBottom
            + (this.profileTop - this.profileBottom) * pct;
        return y * ratio;
    }

    private _drawText(
        scope: { context: CanvasRenderingContext2D;
            horizontalPixelRatio: number; verticalPixelRatio: number },
        text: string, x: number, y: number, color?: string,
    ): void {
        const ctx = scope.context;
        const h = scope.horizontalPixelRatio;
        const v = scope.verticalPixelRatio;
        const fontSize = Math.round(this._options.fontSize * v);
        ctx.font = `${fontSize}px sans-serif`;
        ctx.textBaseline = 'middle';
        ctx.textAlign = 'left';
        const width = ctx.measureText(text).width;
        const pad = 4 * h;
        const boxHeight = fontSize + 6 * v;
        const boxY = y - boxHeight / 2;
        const colors = resolveLabelColors(this._options);
        ctx.fillStyle = colors.backgroundColor;
        ctx.fillRect(x - pad, boxY, width + pad * 2, boxHeight);
        if (colors.autoBackground) {
            ctx.strokeStyle = colors.borderColor;
            ctx.lineWidth = Math.max(1, h * 0.75);
            ctx.strokeRect(x - pad + 0.5, boxY + 0.5,
                Math.max(0, width + pad * 2 - 1), Math.max(0, boxHeight - 1));
        }
        ctx.fillStyle = color
            ? resolveContrastText(color, colors.backgroundColor,
                colors.textColor) : colors.textColor;
        ctx.fillText(text, x, boxY + boxHeight / 2);
    }
}

export class VolumeProfile extends SimpleTwoPointDrawing {
    _type = 'VolumeProfile';
    declare _options: VolumeProfileOptions;
    static requiredPoints = 2;
    static pricePaneOnly = true;
    /** P3 intrabar：逐笔 / 分时真实分布结果（按区间+参数 key 匹配）✓ */
    _intrabarResult: VolumeProfileResult | null = null;
    _intrabarKey = '';
    _intrabarPendingKey = '';
    requestIntrabar: ((req: {
        request_id: string; from: number; to: number;
        bins: number; value_area_percent: number;
    }) => void) | null = null;

    setIntrabarResult(result: VolumeProfileResult | null,
                      requestKey: string, source = ''): void {
        if (result) {
            this._intrabarResult = result;
            if (source && !result.source) result.source = 'ticks';
            this._intrabarKey = String(requestKey || '');
        } else {
            this._intrabarResult = null;
            // 无逐笔返回：记住该区间已试过，避免每次重绘重复请求 ✓
            if (requestKey) this._intrabarPendingKey = String(requestKey);
        }
        this.requestUpdate();
    }

    private _dragLine: 'poc' | 'vah' | 'val' | null = null;

    _hoverCursorAt(param: any): string | null {
        if (!param?.point) return null;
        const view: any = this._paneViews?.[0];
        if (!view) return 'pointer';
        const y = Number(param.point.y);
        for (const [key, field] of [['poc', '_pocY'],
            ['vah', '_vahY'], ['val', '_valY']] as Array<[any, string]>) {
            const target = Number(view[field]);
            if (Number.isFinite(target) && Math.abs(target - y) <= 7) {
                return 'ns-resize';
            }
            void key;
        }
        return 'pointer';
    }

    _moveToState(state: any) {
        if (Number(state) === 0 || Number(state) === 1) this._dragLine = null;
        super._moveToState(state);
    }

    protected _onMouseDown() {
        const hover: any = (this as any)._latestHoverPoint;
        const view: any = this._paneViews?.[0];
        if (hover && view && !this._locked) {
            const y = Number(hover.y);
            const lines: Array<[any, string, number]> = [
                ['poc', '_pocY', Number(view._pocY)],
                ['vah', '_vahY', Number(view._vahY)],
                ['val', '_valY', Number(view._valY)],
            ];
            let best: { key: any; gap: number } | null = null;
            for (const [key, , target] of lines) {
                if (!Number.isFinite(target)) continue;
                const gap = Math.abs(target - y);
                if (gap <= 8 && (!best || gap < best.gap)) best = { key, gap };
            }
            if (best) {
                this._dragLine = best.key;
                this._moveToState(2);
                return;
            }
        }
        this._dragLine = null;
        super._onMouseDown();
    }

    _onDrag(diff: { logical: number; price: number }) {
        if (this._state === 2 && this._dragLine) {
            const view: any = this._paneViews?.[0];
            const result = view?._result;
            if (!result) return;
            const step = Number(diff.price) || 0;
            if (!step) return;
            if (this._dragLine === 'poc') {
                this.applyOptions({ pocPriceOverride:
                    Number(this._options.pocPriceOverride
                        ?? result.pocPrice) + step } as any);
            } else if (this._dragLine === 'vah') {
                this.applyOptions({ valueAreaHighOverride:
                    Number(this._options.valueAreaHighOverride
                        ?? result.valueAreaHigh) + step } as any);
            } else {
                this.applyOptions({ valueAreaLowOverride:
                    Number(this._options.valueAreaLowOverride
                        ?? result.valueAreaLow) + step } as any);
            }
            this.requestUpdate();
            this.notifyChange();
            return;
        }
        super._onDrag(diff);
    }

    constructor(p1: Point, p2: Point, options?: Partial<VolumeProfileOptions>) {
        super(p1, p2, options);
        this._options = {
            ...this._options,
            upVolumeColor: 'rgba(38, 166, 154, 0.72)',
            downVolumeColor: 'rgba(239, 83, 80, 0.72)',
            pocColor: '#f5a623',
            valueAreaColor: 'rgba(180, 190, 205, 0.55)',
            textColor: '#f0f2f5',
            backgroundColor: 'rgba(20, 24, 31, 0.82)',
            fontSize: 11,
            bins: DEFAULT_BINS,
            valueAreaPercent: DEFAULT_VALUE_AREA,
            opacity: 1,
            showLabels: true,
            useIntrabar: true,
            tickDays: 5,
            ...options,
        } as VolumeProfileOptions;
        this._paneViews = [new VolumeProfilePaneView(this)] as unknown as
            typeof this._paneViews;
    }

    protected _mouseIsOverDrawing(param: any, tolerance = 4): boolean {
        if (!param?.point) return false;
        const view = this._paneViews[0] as unknown as
            VolumeProfilePaneView;
        if (view.containsPoint?.(param.point.x, param.point.y)) return true;
        return super._mouseIsOverDrawing(param, tolerance);
    }
}
