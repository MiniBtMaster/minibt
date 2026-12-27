/** Liquidity Heatmap 自绘层：时间 × 价格 网格，按挂单量深浅着色 ✓
 *
 * 数据来自后端 `kind='heatmap'` 指标项（`heatMatrix` / `heatTimes` /
 * `heatLo` / `heatHi` / `heatBins`）。没有盘口数据时后端不生成该项，
 * 图层 `setData(null)` 直接清空；不伪造热力。
 */
import type { IChartApi, ISeriesApi } from 'lightweight-charts';

export interface HeatStyle {
    color?: string;
    alpha?: number;
    [key: string]: unknown;
}

export interface HeatData {
    matrix: number[][];
    bidMatrix?: number[][];
    askMatrix?: number[][];
    times: number[];
    lo: number;
    hi: number;
    bins: number;
    style?: HeatStyle;
}

interface HeatBarLike {
    time: number;
    close: number;
    [key: string]: unknown;
}

function hexToRgb(color: string): [number, number, number] {
    const text = String(color || '').trim();
    if (/^#[0-9a-f]{6}$/i.test(text)) {
        return [
            parseInt(text.slice(1, 3), 16),
            parseInt(text.slice(3, 5), 16),
            parseInt(text.slice(5, 7), 16),
        ];
    }
    if (/^#[0-9a-f]{3}$/i.test(text)) {
        return [
            parseInt(text[1] + text[1], 16),
            parseInt(text[2] + text[2], 16),
            parseInt(text[3] + text[3], 16),
        ];
    }
    const match = /rgba?\(\s*([\d.]+)[,\s]+([\d.]+)[,\s]+([\d.]+)/i.exec(text);
    if (match) {
        return [Number(match[1]) || 0, Number(match[2]) || 0,
            Number(match[3]) || 0];
    }
    return [66, 165, 245];
}

function rgbText(rgb: [number, number, number], alpha: number): string {
    return `rgba(${rgb[0]},${rgb[1]},${rgb[2]},${alpha})`;
}

function formatHeatTime(time: number): string {
    const value = Number(time);
    if (!Number.isFinite(value)) return '';
    const date = new Date(value > 1e12 ? value : value * 1000);
    if (Number.isNaN(date.getTime())) return String(time);
    const pad = (n: number): string => String(n).padStart(2, '0');
    return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-`
        + `${pad(date.getDate())} ${pad(date.getHours())}:`
        + `${pad(date.getMinutes())}`;
}

function formatHeatAmount(raw: unknown): string {
    const value = Number(raw) || 0;
    if (!Number.isFinite(value)) return '0';
    const rounded = Math.round(value * 100) / 100;
    return Number.isInteger(rounded)
        ? rounded.toLocaleString() : String(rounded);
}

export class HeatOverlay {
    private canvas: HTMLCanvasElement;
    private ctx: CanvasRenderingContext2D | null;
    private series: ISeriesApi<'Line'> | null = null;
    private bounds: { width: number; height: number } = { width: 0, height: 0 };
    private bars: HeatBarLike[] = [];
    private data: HeatData | null = null;
    private frame = 0;
    private barsSig = '';
    /**
     * ★ 时间轴压缩（去休市缺口）：真实时间 → 画布时间 ✓
     *
     * 由页面注入（K 线压缩时 `timeToCoordinate` / 隐藏线序列都得用**画布**
     * 时间，否则热力图整块对不上 K 线 ✗）。`null` = 没压缩，原样 ✓
     */
    private timeMap: ((time: number) => number) | null = null;
    private dataSig = '';
    private lastPaintKey = '';
    private legend: HTMLDivElement | null = null;
    private tip: HTMLDivElement | null = null;
    private readonly onPointerMove = (event: PointerEvent): void => {
        this._hover(event);
    };
    private readonly onPointerLeave = (): void => {
        this._hideTip();
    };

    constructor(
        private readonly host: HTMLElement,
        private readonly chart: IChartApi,
        private readonly theme: () => string,
    ) {
        this.canvas = document.createElement('canvas');
        this.canvas.className = 'desk-heat-overlay';
        this.canvas.style.cssText = 'position:absolute;left:0;top:0;'
            + 'pointer-events:none;z-index:5;';
        this.host.style.position = this.host.style.position || 'relative';
        this.host.appendChild(this.canvas);
        this.ctx = this.canvas.getContext('2d');
        this.legend = document.createElement('div');
        this.legend.className = 'desk-heat-legend';
        this.legend.style.cssText = 'position:absolute;left:8px;bottom:28px;'
            + 'display:none;align-items:center;gap:8px;padding:3px 6px;'
            + 'font-size:11px;line-height:1.2;border-radius:4px;'
            + 'background:var(--desk-panel, rgba(0,0,0,.42));'
            + 'color:var(--desk-text, #e6e6e6);'
            + 'border:1px solid var(--desk-border, transparent);'
            + 'pointer-events:none;z-index:6;white-space:nowrap;';
        this.tip = document.createElement('div');
        this.tip.className = 'desk-heat-tip';
        this.tip.style.cssText = 'position:absolute;display:none;'
            + 'padding:5px 7px;border-radius:4px;font-size:11px;'
            + 'line-height:1.45;white-space:pre-line;pointer-events:none;'
            + 'background:var(--desk-panel, rgba(18,18,18,.9));'
            + 'color:var(--desk-text, #f0f0f0);z-index:7;'
            + 'border:1px solid var(--desk-border, rgba(255,255,255,.14));'
            + 'box-shadow:0 2px 8px rgba(0,0,0,.35);';
        try {
            this.host.appendChild(this.legend);
            this.host.appendChild(this.tip);
            this.host.addEventListener?.('pointermove',
                this.onPointerMove as EventListener, true);
            this.host.addEventListener?.('pointerleave',
                this.onPointerLeave as EventListener, true);
        } catch { /* 测试桩忽略 */ }
    }

    destroy(): void {
        try {
            this.host.removeEventListener?.('pointermove',
                this.onPointerMove as EventListener, true);
            this.host.removeEventListener?.('pointerleave',
                this.onPointerLeave as EventListener, true);
        } catch { /* ignore */ }
        try { this.legend?.remove(); } catch { /* ignore */ }
        try { this.tip?.remove(); } catch { /* ignore */ }
        this.legend = null;
        this.tip = null;
        try { this.canvas.remove(); } catch { /* ignore */ }
        if (this.series) {
            try { this.chart.removeSeries(this.series); } catch { /* ignore */ }
            this.series = null;
        }
        this.data = null;
        this.bars = [];
        this.barsSig = '';
        this.dataSig = '';
        this.lastPaintKey = '';
    }

    private ensureSeries(): ISeriesApi<'Line'> | null {
        if (this.series) return this.series;
        try {
            const lwc = (window as unknown as {
                LightweightCharts?: { LineSeries?: never };
            }).LightweightCharts;
            if (!lwc?.LineSeries) return null;
            this.series = this.chart.addSeries(lwc.LineSeries as never, {
                color: 'transparent',
                lineVisible: false,
                priceLineVisible: false,
                lastValueVisible: false,
                crosshairMarkerVisible: false,
            } as never) as unknown as ISeriesApi<'Line'>;
        } catch { /* ignore */ }
        return this.series;
    }

    /** 真实时间 → 画布时间（页面按格注入；`null` = 不压 ✓） */
    setTimeMap(mapper: ((time: number) => number) | null): void {
        this.timeMap = typeof mapper === 'function' ? mapper : null;
        this.barsSig = '';        // 时间改了 → 隐藏线序列要重下 ✓
        this.dataSig = '';
        this.lastPaintKey = '';
    }

    private _axisTime(time: unknown): number {
        const value = Number(time);
        const mapper = this.timeMap;
        if (!mapper || !Number.isFinite(value)) return value;
        try {
            const mapped = Number(mapper(value));
            return Number.isFinite(mapped) ? mapped : value;
        } catch {
            return value;
        }
    }

    setBars(bars: HeatBarLike[]): void {
        const next = bars || [];
        const sig = `${next.length}|${next.length ? next[0]?.time : ''}`
            + `|${next.length ? next[next.length - 1]?.time : ''}`
            + `|${next.length ? next[next.length - 1]?.close : ''}`;
        this.bars = next;
        if (sig !== this.barsSig) {
            this.barsSig = sig;
            const series = this.ensureSeries();
            if (series && next.length) {
                try {
                    series.setData(next.map((bar) => ({
                        time: this._axisTime(bar.time) as never,
                        value: Number(bar.close) || 0,
                    })));
                } catch { /* ignore */ }
            }
        }
        this.draw();
    }

    setData(data: HeatData | null): void {
        this.data = data;
        this.dataSig = data
            ? `${data.times?.length || 0}|${data.matrix?.length || 0}`
                + `|${data.lo}|${data.hi}|${data.bins}`
            : '';
        this._syncLegend();
        this._hideTip();
        if (!data) {
            this.lastPaintKey = '';
            try {
                const ratio = window.devicePixelRatio || 1;
                this.ctx?.clearRect(0, 0, this.canvas.width / ratio,
                    this.canvas.height / ratio);
            } catch { /* ignore */ }
            return;
        }
        this.draw();
    }

    resize(): void {
        const rect = this.host.getBoundingClientRect();
        const width = Math.max(0, Math.round(rect.width));
        const height = Math.max(0, Math.round(rect.height));
        if (!width || !height) return;
        this.bounds = { width, height };
        const ratio = window.devicePixelRatio || 1;
        const nextW = Math.round(width * ratio);
        const nextH = Math.round(height * ratio);
        if (this.canvas.width !== nextW) this.canvas.width = nextW;
        if (this.canvas.height !== nextH) this.canvas.height = nextH;
        this.canvas.style.width = `${width}px`;
        this.canvas.style.height = `${height}px`;
        this.lastPaintKey = '';
        this.draw();
        window.requestAnimationFrame(() => this.draw());
    }

    draw(): void {
        if (this.frame) return;
        this.frame = window.requestAnimationFrame(() => {
            this.frame = 0;
            this._paint();
        });
    }

    private _measure(data: HeatData): {
        lo: number; hi: number; bins: number; step: number;
        edges: Array<number | null>; xs: Array<number | null>;
        peak: number; rows: number; split: boolean;
    } | null {
        if (!data?.matrix?.length || !data?.times?.length) return null;
        const series = this.ensureSeries();
        if (!series) return null;
        const lo = Number(data.lo);
        const hi = Number(data.hi);
        const bins = Math.max(1, Math.min(128,
            Number(data.bins) || data.matrix[0]?.length || 1));
        if (!Number.isFinite(lo) || !Number.isFinite(hi) || hi <= lo) {
            return null;
        }
        const step = (hi - lo) / bins;
        const edges: Array<number | null> = [];
        for (let index = 0; index <= bins; index += 1) {
            try {
                const y = series.priceToCoordinate(lo + step * index);
                edges.push(y === null || y === undefined ? null : Number(y));
            } catch {
                edges.push(null);
            }
        }
        if (edges.every((value) => value === null)) return null;
        const timeScale = this.chart.timeScale() as unknown as {
            timeToCoordinate?: (time: never) => unknown;
        };
        const xs: Array<number | null> = (data.times || []).map((time) => {
            try {
                const x = timeScale.timeToCoordinate?.(
                    this._axisTime(time) as never);
                return x === null || x === undefined || !Number.isFinite(Number(x))
                    ? null : Number(x);
            } catch {
                return null;
            }
        });
        let peak = 0;
        for (const row of data.matrix) {
            for (const value of row || []) {
                const number = Number(value) || 0;
                if (number > peak) peak = number;
            }
        }
        const rows = Math.min(data.matrix.length, data.times.length);
        const style = data.style || {};
        const split = !!(data.bidMatrix && data.askMatrix
            && style.split !== false);
        return {lo, hi, bins, step, edges, xs, peak, rows, split};
    }

    private _columnWidth(index: number, xs: Array<number | null>,
                         rows: number): number {
        const x = xs[index];
        if (x === null || x === undefined) return 6;
        let widthPx = 6;
        const prevX = index > 0 ? xs[index - 1] : null;
        const nextX = index + 1 < rows ? xs[index + 1] : null;
        if (prevX !== null && nextX !== null) {
            widthPx = Math.min(48, Math.max(1, (nextX - prevX) * 0.92));
        } else if (prevX !== null) {
            widthPx = Math.min(48, Math.max(1, (x - prevX) * 0.92));
        } else if (nextX !== null) {
            widthPx = Math.min(48, Math.max(1, (nextX - x) * 0.92));
        }
        return widthPx;
    }

    private _syncLegend(): void {
        const el = this.legend;
        if (!el) return;
        const data = this.data;
        if (!data?.matrix?.length || !data?.times?.length) {
            el.style.display = 'none';
            return;
        }
        const style = data.style || {};
        const split = !!(data.bidMatrix && data.askMatrix
            && style.split !== false);
        const baseRgb = hexToRgb(String(style.color || '#42a5f5'));
        const buyRgb = hexToRgb(String(style.buyColor || '#26a69a'));
        const sellRgb = hexToRgb(String(style.sellColor || '#ef5350'));
        const makeItem = (label: string,
                          rgb: [number, number, number]): HTMLSpanElement => {
            const item = document.createElement('span');
            item.style.cssText = 'display:inline-flex;align-items:center;gap:4px;';
            const dot = document.createElement('i');
            dot.style.cssText = 'display:inline-block;width:8px;height:8px;'
                + 'border-radius:2px;opacity:.85;background:'
                + rgbText(rgb, 0.85) + ';';
            const text = document.createElement('span');
            text.textContent = label;
            const bar = document.createElement('i');
            bar.style.cssText = 'display:inline-block;width:34px;height:5px;'
                + 'border-radius:3px;background:linear-gradient(90deg,'
                + rgbText(rgb, 0.08) + ',' + rgbText(rgb, 0.9) + ');';
            item.append(dot, text, bar);
            return item;
        };
        el.textContent = '';
        if (split) {
            el.append(makeItem('买盘', buyRgb), makeItem('卖盘', sellRgb));
        } else {
            el.append(makeItem('挂单量', baseRgb));
        }
        const hint = document.createElement('span');
        hint.textContent = '低→高';
        hint.style.cssText = 'opacity:.65;';
        el.append(hint);
        el.title = '颜色越深表示该价位挂单量越大';
        el.style.display = 'flex';
    }

    private _hideTip(): void {
        if (this.tip) this.tip.style.display = 'none';
    }

    private _hover(event: PointerEvent): void {
        const tip = this.tip;
        const data = this.data;
        if (!tip || !data) {
            this._hideTip();
            return;
        }
        const geom = this._measure(data);
        if (!geom || geom.peak <= 0) {
            this._hideTip();
            return;
        }
        const rect = this.host.getBoundingClientRect();
        const width = this.bounds.width;
        const height = this.bounds.height;
        if (!width || !height || !rect.width || !rect.height) {
            this._hideTip();
            return;
        }
        const scaleX = rect.width / width;
        const scaleY = rect.height / height;
        const x = (Number(event.clientX) - rect.left) / scaleX;
        const y = (Number(event.clientY) - rect.top) / scaleY;
        if (x < 0 || y < 0 || x > width || y > height) {
            this._hideTip();
            return;
        }
        let rowIndex = -1;
        let best = Infinity;
        for (let index = 0; index < geom.rows; index += 1) {
            const colX = geom.xs[index];
            if (colX === null || colX === undefined) continue;
            const diff = Math.abs(x - colX);
            if (diff < best) {
                best = diff;
                rowIndex = index;
            }
        }
        if (rowIndex < 0) {
            this._hideTip();
            return;
        }
        const colWidth = this._columnWidth(rowIndex, geom.xs, geom.rows);
        if (best > Math.max(6, colWidth * 0.75)) {
            this._hideTip();
            return;
        }
        let bin = -1;
        for (let index = 0; index < geom.bins; index += 1) {
            const y1 = geom.edges[index];
            const y2 = geom.edges[index + 1];
            if (y1 === null || y2 === null) continue;
            const top = Math.min(y1, y2);
            const bottom = Math.max(y1, y2);
            if (y >= top && y <= bottom) {
                bin = index;
                break;
            }
        }
        if (bin < 0) {
            this._hideTip();
            return;
        }
        const row = data.matrix[rowIndex] || [];
        const total = Number(row[bin]) || 0;
        const bid = Number(data.bidMatrix?.[rowIndex]?.[bin]) || 0;
        const ask = Number(data.askMatrix?.[rowIndex]?.[bin]) || 0;
        const priceLo = geom.lo + geom.step * bin;
        const priceHi = geom.lo + geom.step * (bin + 1);
        const priceText = `${priceLo.toFixed(2)}–${priceHi.toFixed(2)}`;
        const lines = [
            `${formatHeatTime(data.times[rowIndex])}`,
            `价格 ${priceText}`,
        ];
        if (geom.split) {
            lines.push(`总量 ${formatHeatAmount(total)}`
                + `  买 ${formatHeatAmount(bid)}`
                + `  卖 ${formatHeatAmount(ask)}`);
        } else {
            lines.push(`挂单量 ${formatHeatAmount(total)}`);
        }
        tip.textContent = lines.join('\n');
        tip.style.display = 'block';
        const pad = 12;
        let left = x + pad;
        let top = y + pad;
        const tipW = 188;
        const tipH = geom.split ? 62 : 48;
        if (left + tipW > width) left = Math.max(4, x - tipW - pad);
        if (top + tipH > height) top = Math.max(4, y - tipH - pad);
        tip.style.left = `${Math.round(left)}px`;
        tip.style.top = `${Math.round(top)}px`;
    }

    private _paint(): void {
        const ctx = this.ctx;
        const data = this.data;
        if (!ctx) return;
        if (!data?.matrix?.length || !data?.times?.length) {
            ctx.setTransform(1, 0, 0, 1, 0, 0);
            ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);
            return;
        }
        const ratio = window.devicePixelRatio || 1;
        const width = this.bounds.width;
        const height = this.bounds.height;
        if (!width || !height) return;
        const geom = this._measure(data);
        if (!geom) return;
        const {bins, edges, xs, peak, rows, split} = geom;
        if (!(peak > 0)) {
            ctx.setTransform(1, 0, 0, 1, 0, 0);
            ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);
            return;
        }
        const paintKey = [
            width, height, ratio, this.theme(), this.dataSig, this.barsSig,
        ].join('|');
        if (paintKey === this.lastPaintKey) return;
        this.lastPaintKey = paintKey;
        ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
        ctx.clearRect(0, 0, width, height);
        const style = data.style || {};
        const [r, g, b] = hexToRgb(String(style.color || '#42a5f5'));
        const buyRgb = hexToRgb(String(style.buyColor || '#26a69a'));
        const sellRgb = hexToRgb(String(style.sellColor || '#ef5350'));
        const maxAlpha = Math.max(0.05, Math.min(0.95,
            Number(style.alpha) || 0.55));
        for (let rowIndex = 0; rowIndex < rows; rowIndex += 1) {
            const x = xs[rowIndex];
            if (x === null || x === undefined) continue;
            const widthPx = this._columnWidth(rowIndex, xs, rows);
            const row = data.matrix[rowIndex] || [];
            for (let bin = 0; bin < row.length && bin < bins; bin += 1) {
                const value = Number(row[bin]) || 0;
                if (value <= 0) continue;
                const y1 = edges[bin];
                const y2 = edges[bin + 1];
                if (y1 === null || y2 === null) continue;
                const top = Math.min(y1, y2);
                const cellH = Math.max(1, Math.abs(y2 - y1));
                if (top + cellH < 0 || top > height) continue;
                if (split) {
                    const bidVal = Number(data.bidMatrix?.[rowIndex]?.[bin]) || 0;
                    const askVal = Number(data.askMatrix?.[rowIndex]?.[bin]) || 0;
                    const halfW = widthPx / 2;
                    if (bidVal > 0) {
                        const strength = Math.pow(
                            Math.min(1, bidVal / peak), 0.6);
                        ctx.fillStyle = `rgba(${buyRgb[0]},${buyRgb[1]},${
                            buyRgb[2]},${(maxAlpha * (0.14 + 0.86 * strength)).toFixed(3)})`;
                        ctx.fillRect(x - widthPx / 2, top, halfW, cellH);
                    }
                    if (askVal > 0) {
                        const strength = Math.pow(
                            Math.min(1, askVal / peak), 0.6);
                        ctx.fillStyle = `rgba(${sellRgb[0]},${sellRgb[1]},${
                            sellRgb[2]},${(maxAlpha * (0.14 + 0.86 * strength)).toFixed(3)})`;
                        ctx.fillRect(x, top, halfW, cellH);
                    }
                } else {
                    const strength = Math.pow(Math.min(1, value / peak), 0.6);
                    ctx.fillStyle = `rgba(${r},${g},${b},${(
                        maxAlpha * (0.14 + 0.86 * strength)).toFixed(3)})`;
                    ctx.fillRect(x - widthPx / 2, top, widthPx, cellH);
                }
            }
        }
    }
}
