import {
    IChartApi,
    ISeriesApi,
    Logical,
    MouseEventHandler,
    MouseEventParams,
    SeriesType,
    Time,
} from 'lightweight-charts';
import { Drawing, InteractionState } from './drawing';
import { chartTimeOf, realTimeOf } from './time-map';
import { Point, timeToLogical, toSeconds, clampLogical } from './data-source';
import {
    DrawingOptions, getDrawingDefaults, getToolDrawingDefaults,
} from './options';
import { HorizontalLine } from '../horizontal-line/horizontal-line';
import { DrawingSpatialIndex } from './spatial-index';
import {
    lineIntersection, magnetRange, magnetSnap, normalizeMagnetMode,
    normalizeMagnetTarget, type MagnetMode, type MagnetTarget,
} from './magnet';
import {
    getSnapSettingsForTool, ohlcSnapValues, projectionSnap,
    setSnapSettings as saveSnapSettings, type SnapSettings,
    type ScreenPoint,
} from './snap-enhanced';


/**
 * What the drawing tool needs in order to receive pointer events.
 *
 * The chart itself keeps a *single* slot for click / crosshair subscribers, so the
 * tool registers with the handler (which fans out) instead of the chart. Typed
 * structurally to avoid an import cycle with `handler.ts`.
 */
export interface DrawingEventSource {
    chart: IChartApi;
    /** 主图成交量序列（可选；测试桩可不提供 ✓） */
    volumeSeries?: ISeriesApi<SeriesType>;
    /** 图表外层 DOM（光标辅助线用；测试桩可以不提供 ✓） */
    wrapper?: HTMLElement;
    addClickListener(listener: MouseEventHandler<Time>): void;
    addCrosshairListener(listener: MouseEventHandler<Time>): void;
    addDblClickListener?(listener: MouseEventHandler<Time>): void;
}


export interface DrawingPaneTarget {
    key: string;
    series: ISeriesApi<SeriesType>;
}

export class DrawingTool {
    private _series: ISeriesApi<SeriesType>;
    private readonly _chart: IChartApi;
    private _paneTargetResolver:
        ((paneIndex: number) => DrawingPaneTarget | null) | null = null;
    private _activeSeries: ISeriesApi<SeriesType> | null = null;
    private _activePaneIndex = 0;
    private _finishDrawingCallback: Function | null = null;
    private _changeCallback: Function | null = null;

    private _drawings: Drawing[] = [];
    private readonly _hoverBounds = new WeakMap<Drawing, {
        sig: string; minL: number; maxL: number;
        minP: number; maxP: number;
    }>();
    private _spatialIndex: DrawingSpatialIndex<Drawing> | null = null;
    private _spatialDirty = true;
    private _spatialCount = 0;
    private readonly _alwaysHover = new Set<Drawing>();
    private _activeDrawing: Drawing | null = null;
    private _isDrawing: boolean = false;
    private _drawingType: (new (...args: any[]) => Drawing) | null = null;
    private _requiredPoints: number = 2;
    private _pointsPlaced: number = 0;
    private _options: Partial<DrawingOptions> | undefined = undefined;
    private _explicitOptions: Partial<DrawingOptions> | undefined = undefined;
    private _drawingsVisible = true;
    private readonly _volumeSeries?: ISeriesApi<SeriesType>;
    private readonly _wrapper?: HTMLElement;
    private _freehand = false;
    private _freehandDown = false;
    private _freehandLast: Point | null = null;
    private _freehandLastPixel: { x: number; y: number } | null = null;
    private _magnetMode: MagnetMode = 'off';
    private _magnetWeak = 30;
    private _magnetStrong = 120;
    private _magnetTarget: MagnetTarget = 'ohlc';
    private _magnetBypass = false;
    private _shiftDown = false;
    /** Item 5：增强吸附设置（按工具覆盖，模块负责持久化）✓ */
    private _snapSettings: SnapSettings = getSnapSettingsForTool('');
    /** 吸附预览回调（ToolBox 画预览圈）✓ */
    onMagnetPreview: ((point: { x: number; y: number } | null) => void) | null = null;
    /** 额外磁吸价格源（预警线 / 指标线等，由宿主注入）✓ */
    onExtraMagnetPrices: ((param: MouseEventParams) => number[]) | null = null;
    private _freehandBound = false;

    constructor(source: DrawingEventSource, series: ISeriesApi<SeriesType>,
                finishDrawingCallback: Function | null = null,
                changeCallback: Function | null = null) {
        this._series = series;
        this._chart = source.chart;
        this._volumeSeries = source.volumeSeries;
        this._wrapper = source.wrapper;
        this._finishDrawingCallback = finishDrawingCallback;
        this._changeCallback = changeCallback;

        // go through the source: subscribing on the chart directly would evict the
        // legend and the host application from the chart's single slots
        source.addClickListener(this._clickHandler);
        source.addCrosshairListener(this._moveHandler);
        if (typeof source.addDblClickListener === 'function') {
            source.addDblClickListener(this._dblHandler);
        }
        // A2：按住 Shift 临时关闭磁吸 ✓
        try {
            document.addEventListener('keydown', (event: KeyboardEvent) => {
                if (event.key === 'Shift') {
                    this._magnetBypass = true;
                    this._shiftDown = true;
                }
            });
            document.addEventListener('keyup', (event: KeyboardEvent) => {
                if (event.key === 'Shift') {
                    this._magnetBypass = false;
                    this._shiftDown = false;
                }
            });
            window.addEventListener?.('blur', () => {
                this._magnetBypass = false;
                this._shiftDown = false;
            });
        } catch { /* ignore */ }
    }

    private _dblHandler = () => {
        if (this._isDrawing && this._activeDrawing
                && (this._drawingType as any)?.multiClick) {
            this._finishDrawing();
        }
    }

    private _pointerPoint(event: PointerEvent): Point | null {
        const wrapper = this._wrapper;
        if (!wrapper) return null;
        const rect = wrapper.getBoundingClientRect();
        const x = Number(event.clientX) - Number(rect.left);
        const y = Number(event.clientY) - Number(rect.top);
        const logical = this._chart.timeScale().coordinateToLogical(x);
        if (logical === null || logical === undefined) return null;
        const point = Drawing._eventToPoint({
            point: { x, y }, logical,
        } as unknown as MouseEventParams, this._series, this._chart);
        if (!point) return null;
        const raw = Number(event.pressure);
        const kind = String(event.pointerType || '');
        const hasPressure = (kind === 'pen' || kind === 'touch')
            && Number.isFinite(raw) && raw > 0;
        const result = point as Point & { pressure?: number;
            subBar?: boolean; timeFraction?: number };
        result.pressure = hasPressure
            ? Math.max(0.05, Math.min(1, raw))
            : 0.5;
        // 连续笔画：记录子 bar 偏移，拖动/重开按 time + fraction 还原 ✓
        const pointLogical = Number(result.logical);
        if (Number.isFinite(pointLogical)) {
            result.subBar = true;
            result.timeFraction = pointLogical - Math.round(pointLogical);
        }
        return result;
    }

    private _activeTypeNameValue = '';
    private _activeTypeName(): string {
        return String((this._drawingType as any)?.name
            || this._activeTypeNameValue || '');
    }

    /** Item 5：读取 / 修改增强吸附设置；toolType undefined=当前工具，''=全局 ✓ */
    snapSettings(): SnapSettings {
        return {
            ...this._snapSettings,
            priority: [...this._snapSettings.priority],
        };
    }

    setSnapSettings(patch: Partial<SnapSettings> | null = null,
                    toolType?: string): SnapSettings {
        const scope = toolType === undefined
            ? this._activeTypeName() : String(toolType || '');
        this._snapSettings = patch
            ? saveSnapSettings(patch, scope || undefined)
            : getSnapSettingsForTool(scope);
        return this.snapSettings();
    }

    refreshSnapSettings(toolType?: string): SnapSettings {
        const scope = toolType === undefined
            ? this._activeTypeName() : String(toolType || '');
        this._snapSettings = getSnapSettingsForTool(scope);
        return this.snapSettings();
    }

    setMagnet(mode: unknown, weak = 30, strong = 120,
              target: unknown = 'ohlc'): void {
        this._magnetMode = normalizeMagnetMode(mode);
        const w = Number(weak);
        const s = Number(strong);
        this._magnetWeak = Number.isFinite(w) && w >= 0
            ? Math.min(500, Math.round(w)) : 30;
        this._magnetStrong = Number.isFinite(s) && s >= 0
            ? Math.max(this._magnetWeak, Math.min(500, Math.round(s))) : 120;
        this._magnetTarget = normalizeMagnetTarget(target);
        if (this._magnetMode === 'off') this.onMagnetPreview?.(null);
    }

    /** A2/Item5：吸附候选价（OHLC + 画线端点 / 交点 / 级别 / 边线 / 额外源）✓ */
    private _magnetValues(param: MouseEventParams,
                          series: ISeriesApi<SeriesType>): number[] {
        const values = this._magnetOhlcValues(param, series);
        if (!param?.point) return values;
        if (this._magnetTarget !== 'ohlc' && this._snapSettings.drawings) {
        const px = Number(param.point.x);
        const py = Number(param.point.y);
        const range = magnetRange(this._magnetMode,
            this._magnetWeak, this._magnetStrong);
        const seriesList = new Set<ISeriesApi<SeriesType>>([series]);
        try {
            for (const drawing of this._drawings) {
                if (!drawing.visible) continue;
                try { seriesList.add(drawing.series); } catch { /* ignore */ }
            }
        } catch { /* ignore */ }
        const screenPoints: Array<{ x: number; y: number;
            series: ISeriesApi<SeriesType> }> = [];
        const segs: Array<{ a: { x: number; y: number };
            b: { x: number; y: number };
            series: ISeriesApi<SeriesType> }> = [];
        for (const drawing of this._drawings) {
            if (!drawing.visible) continue;
            if (String(drawing._type || '') === 'HorizontalLine') {
                const price = Number(drawing.points?.[0]?.price);
                if (Number.isFinite(price)) values.push(price);
                continue;
            }
            let drSeries: ISeriesApi<SeriesType>;
            try { drSeries = drawing.series; } catch { continue; }
            let ts: any;
            try { ts = drawing.chart.timeScale(); } catch { continue; }
            const pts: Array<{ x: number; y: number }> = [];
            for (const point of drawing.points || []) {
                if (!point) continue;
                try {
                    const x = point.time
                        ? Number(ts.timeToCoordinate(
                            chartTimeOf(drawing.chart, point.time)))
                        : Number(ts.logicalToCoordinate(point.logical));
                    const y = Number(drSeries.priceToCoordinate(point.price));
                    if (Number.isFinite(x) && Number.isFinite(y)) {
                        pts.push({ x, y });
                    }
                } catch { /* ignore */ }
            }
            if (!pts.length) continue;
            for (let i = 0; i < pts.length; i += 1) {
                screenPoints.push({ ...pts[i], series: drSeries });
                if (i > 0) {
                    segs.push({ a: pts[i - 1], b: pts[i],
                        series: drSeries });
                }
            }
            if (this._magnetTarget === 'ohlc-drawings') {
                for (const pt of pts) {
                    if (Math.abs(pt.x - px) <= range * 2) {
                        try {
                            const price = drSeries.coordinateToPrice(pt.y);
                            if (price !== null && Number.isFinite(Number(price))) {
                                values.push(Number(price));
                            }
                        } catch { /* ignore */ }
                    }
                }
            }
        }
        if (this._magnetTarget === 'ohlc-intersections'
                && this._snapSettings.intersections) {
            for (let i = 0; i < segs.length; i += 1) {
                for (let j = i + 1; j < segs.length; j += 1) {
                    const hit = lineIntersection(segs[i].a, segs[i].b,
                        segs[j].a, segs[j].b);
                    if (!hit) continue;
                    if (Math.abs(hit.x - px) > range
                            || Math.abs(hit.y - py) > range) continue;
                    try {
                        const price = series.coordinateToPrice(hit.y);
                        if (price !== null && Number.isFinite(Number(price))) {
                            values.push(Number(price));
                        }
                    } catch { /* ignore */ }
                }
            }
        }
        }
        try {
            if ((this._activeDrawing as any)?._type === 'MultiMeasure'
                    || (this._activeTypeName() as string) === 'MultiMeasure') {
                const bars = series.data() as any[];
                for (const bar of bars.slice(-120)) {
                    const h = Number(bar?.high), l = Number(bar?.low);
                    if (Number.isFinite(h)) values.push(h);
                    if (Number.isFinite(l)) values.push(l);
                }
            }
        } catch { /* ignore */ }
        // Item 5：更多吸附目标（级别线 / 通道边 / POC / 额外源）✓
        try {
            const target = Number(param.logical);
            for (const drawing of (this._snapSettings.drawings
                    ? this._drawings : [])) {
                if (!drawing.visible) continue;
                const type = String(drawing._type || '');
                const pts = (drawing.points || []).filter(Boolean) as any[];
                try {
                    if (type === 'VolumeProfile') {
                        const result = (drawing as any)._paneViews?.[0]?._result;
                        if (result) {
                            for (const value of [result.pocPrice,
                                result.valueAreaHigh, result.valueAreaLow]) {
                                if (Number.isFinite(Number(value))) {
                                    values.push(Number(value));
                                }
                            }
                        }
                    } else if (type === 'FibonacciRetracement' && pts.length >= 2) {
                        const o = drawing._options as any;
                        const rawLevels = Array.isArray(o.levels) && o.levels.length
                            ? o.levels : [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1];
                        const a = o.reverse === true ? pts[1] : pts[0];
                        const b = o.reverse === true ? pts[0] : pts[1];
                        for (const ratio of rawLevels) {
                            const r = Number(ratio);
                            let price = Number(a.price)
                                + (Number(b.price) - Number(a.price)) * r;
                            if (o.logLevels && a.price > 0 && b.price > 0) {
                                price = Math.exp(Math.log(Number(a.price)) * (1 - r)
                                    + Math.log(Number(b.price)) * r);
                            }
                            if (Number.isFinite(price)) values.push(price);
                        }
                    } else if (type === 'FibonacciExtension') {
                        const levels = (drawing as any)._paneViews?.[0]?._levels || [];
                        for (const row of levels) {
                            if (Number.isFinite(Number(row?.price))) {
                                values.push(Number(row.price));
                            }
                        }
                    } else if (type === 'GannFan' && pts.length >= 2) {
                        const o = drawing._options as any;
                        const ratios = Array.isArray(o.ratios) && o.ratios.length
                            ? o.ratios : [1];
                        const p1 = pts[0], p2 = pts[1];
                        const baseAt = (logical: number) => {
                            const l1 = Number(p1.logical), l2 = Number(p2.logical);
                            const pr1 = Number(p1.price), pr2 = Number(p2.price);
                            if (Math.abs(l2 - l1) < 1e-9) return pr1;
                            return pr1 + (pr2 - pr1) * ((logical - l1) / (l2 - l1));
                        };
                        const base = baseAt(target);
                        const unit = baseAt(Number(p2.logical)) - baseAt(Number(p1.logical));
                        for (const ratio of ratios) {
                            const price = base + unit * Number(ratio)
                                * ((target - Number(p1.logical))
                                    / Math.max(1e-9,
                                        Number(p2.logical) - Number(p1.logical)));
                            if (Number.isFinite(price)) values.push(price);
                        }
                    } else if ((type === 'ParallelChannel'
                            || type === 'PriceChannel') && pts.length >= 3) {
                        const p1 = pts[0], p2 = pts[1], p3 = pts[2];
                        const l1 = Number(p1.logical), l2 = Number(p2.logical);
                        const pr1 = Number(p1.price), pr2 = Number(p2.price);
                        const baseAt = (logical: number) => {
                            if (Math.abs(l2 - l1) < 1e-9) return pr1;
                            return pr1 + (pr2 - pr1) * ((logical - l1) / (l2 - l1));
                        };
                        const offset = Number(p3.price) - baseAt(Number(p3.logical));
                        const base = baseAt(target);
                        values.push(base, base + offset);
                        if ((drawing._options as any)?.showMiddleLine) {
                            values.push(base + offset / 2);
                        }
                    } else if (type === 'Box' && pts.length >= 2) {
                        const p1 = pts[0], p2 = pts[1];
                        values.push(Number(p1.price), Number(p2.price),
                            (Number(p1.price) + Number(p2.price)) / 2);
                    } else if (type === 'PriceLabelDrawing' && pts.length) {
                        const price = Number((drawing._options as any)?.price
                            ?? pts[0].price);
                        if (Number.isFinite(price)) values.push(price);
                    }
                } catch { /* ignore */ }
            }
            if (this.onExtraMagnetPrices && this._snapSettings.indicator) {
                for (const price of this.onExtraMagnetPrices(param) || []) {
                    const value = Number(price);
                    if (Number.isFinite(value)) values.push(value);
                }
            }
        } catch { /* ignore */ }
        return values;
    }

    private _magnetOhlcValues(param: MouseEventParams,
                              series: ISeriesApi<SeriesType>): number[] {
        try {
            const bars = series.data() as unknown as Array<
                Record<string, unknown>>;
            if (!bars.length) return [];
            let index = Math.round(Number(param?.logical));
            const stamp = Number(param?.time);
            if (Number.isFinite(stamp)) {
                const found = bars.findIndex((bar) =>
                    Number(bar?.time) === stamp);
                if (found >= 0) index = found;
            }
            index = Math.max(0, Math.min(bars.length - 1, index));
            const bar = bars[index];
            if (!bar) return [];
            const filtered = ohlcSnapValues(bar as any,
                this._snapSettings);
            if (filtered.length) return filtered;
            return ['open', 'high', 'low', 'close']
                .map((key) => Number(bar[key]))
                .filter((value) => Number.isFinite(value));
        } catch { return []; }
    }

    /** Item 5：平行 / 垂直 / 等距几何吸附（像素 → 价格/逻辑）✓ */
    private _applyGeometricSnap(point: Point, param: MouseEventParams,
                                series: ISeriesApi<SeriesType>): Point {
        const settings = this._snapSettings;
        if (!(settings.parallel || settings.perpendicular
                || settings.equidistant) || !param?.point) return point;
        try {
            const active = this._activeDrawing;
            const anchorPoint = (active?.points || []).filter(Boolean)[0];
            const anchorPrice = Number(anchorPoint?.price);
            const anchorLogical = Number(anchorPoint?.logical);
            if (!Number.isFinite(anchorPrice)
                    || !Number.isFinite(anchorLogical)) return point;
            const ts = this._chart.timeScale() as any;
            const ax = Number(anchorPoint?.time
                ? ts.timeToCoordinate(
                    chartTimeOf(this._chart, anchorPoint.time))
                : ts.logicalToCoordinate(anchorLogical));
            const ay = Number(series.priceToCoordinate(anchorPrice));
            if (!Number.isFinite(ax) || !Number.isFinite(ay)) return point;
            let refA: ScreenPoint | null = null;
            let refB: ScreenPoint | null = null;
            for (let i = this._drawings.length - 1; i >= 0; i -= 1) {
                const drawing = this._drawings[i];
                if (drawing === active || !drawing.visible) continue;
                const type = String(drawing._type || '');
                if (!['TrendLine', 'RayLine', 'ExtendedLine', 'TrendRay',
                    'ParallelChannel', 'PriceChannel', 'RegressionTrend',
                    'InfoLine', 'FlatTopBottom'].includes(type)) continue;
                const pts = (drawing.points || []).filter(Boolean) as any[];
                if (pts.length < 2) continue;
                try {
                    const drSeries = drawing.series;
                    const dts = drawing.chart.timeScale() as any;
                    const p1 = pts[0], p2 = pts[1];
                    const x1 = Number(p1.time
                        ? dts.timeToCoordinate(
                            chartTimeOf(drawing.chart, p1.time))
                        : dts.logicalToCoordinate(Number(p1.logical)));
                    const y1 = Number(drSeries.priceToCoordinate(
                        Number(p1.price)));
                    const x2 = Number(p2.time
                        ? dts.timeToCoordinate(
                            chartTimeOf(drawing.chart, p2.time))
                        : dts.logicalToCoordinate(Number(p2.logical)));
                    const y2 = Number(drSeries.priceToCoordinate(
                        Number(p2.price)));
                    if ([x1, y1, x2, y2].every(Number.isFinite)) {
                        refA = { x: x1, y: y1 };
                        refB = { x: x2, y: y2 };
                        break;
                    }
                } catch { /* ignore */ }
            }
            if (!refA || !refB) return point;
            const cursor = { x: Number(param.point.x),
                y: Number(param.point.y) };
            const modes: Array<'parallel' | 'perpendicular'
                | 'equidistant'> = [];
            if (settings.parallel) modes.push('parallel');
            if (settings.perpendicular) modes.push('perpendicular');
            if (settings.equidistant) modes.push('equidistant');
            let best: ScreenPoint | null = null;
            let bestDist = Infinity;
            for (const mode of modes) {
                const hit = projectionSnap(cursor, { x: ax, y: ay },
                    refA, refB, mode);
                if (!hit) continue;
                const dist = Math.hypot(hit.x - cursor.x,
                    hit.y - cursor.y);
                if (dist < bestDist) { best = hit; bestDist = dist; }
            }
            if (!best) return point;
            const range = magnetRange(this._magnetMode,
                this._magnetWeak, this._magnetStrong);
            if (bestDist > Math.max(range, 48)) return point;
            const price = series.coordinateToPrice(best.y);
            const logical = ts.coordinateToLogical(best.x);
            if (price !== null && price !== undefined
                    && Number.isFinite(Number(price))) {
                point.price = Number(price);
            }
            if (logical !== null && logical !== undefined
                    && Number.isFinite(Number(logical))) {
                point.logical = Number(logical) as any;
                try {
                    const raw = ts.coordinateToTime?.(best.x);
                    if (raw !== null && raw !== undefined) {
                        // ★ 落盘存**真实时间**（画布时间只在本图有效 ✗）
                        (point as any).time = realTimeOf(this._chart, raw);
                    }
                } catch { /* ignore */ }
            }
        } catch { /* ignore */ }
        return point;
    }

    /** 把点击 / 预览点吸附到最近 OHLC（在弱/强磁吸像素半径内）✓ */
    private _snapPoint(point: Point, param: MouseEventParams,
                       series: ISeriesApi<SeriesType>): Point {
        if (!param?.point) return point;
        if (this._magnetMode !== 'off' && !this._magnetBypass) {
            try {
                const values = this._magnetValues(param, series);
                if (values.length) {
                    const range = magnetRange(this._magnetMode,
                        this._magnetWeak, this._magnetStrong);
                    const y = Number(param.point.y);
                    const snapped = magnetSnap(values, y, (price) => {
                        const coord = series.priceToCoordinate(price);
                        return coord === null || coord === undefined
                            ? null : Number(coord);
                    }, range);
                    if (snapped !== null) {
                        point.price = snapped;
                    }
                }
            } catch { /* ignore */ }
        }
        if (!this._magnetBypass) {
            point = this._applyGeometricSnap(point, param, series);
        }
        return point;
    }

    private _notifyMagnetPreview(param: MouseEventParams,
                                 series: ISeriesApi<SeriesType>): void {
        if (!this.onMagnetPreview) return;
        if (this._magnetMode === 'off' || !param?.point) {
            this.onMagnetPreview(null);
            return;
        }
        try {
            const bars = series.data() as unknown as Array<
                Record<string, unknown>>;
            if (!bars.length) {
                this.onMagnetPreview(null);
                return;
            }
            const logical = Number(this._chart.timeScale()
                .coordinateToLogical(Number(param.point.x)));
            if (!Number.isFinite(logical)) {
                this.onMagnetPreview(null);
                return;
            }
            let index = Math.round(logical);
            const stamp = Number(param.time);
            if (Number.isFinite(stamp)) {
                const found = bars.findIndex((bar) =>
                    Number(bar?.time) === stamp);
                if (found >= 0) index = found;
            }
            index = Math.max(0, Math.min(bars.length - 1, index));
            const bar = bars[index];
            if (!bar) {
                this.onMagnetPreview(null);
                return;
            }
            const values = ['open', 'high', 'low', 'close']
                .map((key) => Number(bar[key]))
                .filter((value) => Number.isFinite(value));
            const range = magnetRange(this._magnetMode,
                this._magnetWeak, this._magnetStrong);
            const y = Number(param.point.y);
            const snapped = magnetSnap(values, y, (price) => {
                const coord = series.priceToCoordinate(price);
                return coord === null || coord === undefined
                    ? null : Number(coord);
            }, range);
            if (snapped === null) {
                this.onMagnetPreview(null);
                return;
            }
            const snappedY = series.priceToCoordinate(snapped) as
                number | null;
            if (snappedY === null || snappedY === undefined) {
                this.onMagnetPreview(null);
                return;
            }
            this.onMagnetPreview({
                x: Number(param.point.x), y: Number(snappedY),
            });
        } catch {
            this.onMagnetPreview(null);
        }
    }

    /** 当前图表相邻 K 线间隔（秒；粘贴画线偏移 time 锚用）✓ */
    barIntervalSeconds(): number {
        try {
            const bars = this._series.data() as Array<{ time: Time }>;
            let prev: number | null = null;
            for (const bar of bars) {
                const seconds = toSeconds(bar.time);
                if (seconds === null) continue;
                if (prev !== null && seconds > prev) return seconds - prev;
                prev = seconds;
            }
        } catch { /* ignore */ }
        return 60;
    }

    private _createDrawing(points: Point[]): Drawing {
        const ctor = this._drawingType as any;
        const drawing = ctor?.pointArray
            ? new ctor(points, this._options) as Drawing
            : new ctor(...points, this._options) as Drawing;
        // ★ 每工具默认样式 / 参数：显式 options（如文字输入）优先 ✓
        const perTool = {
            ...getToolDrawingDefaults(''),
            ...getToolDrawingDefaults(String(drawing._type || '')),
        };
        if (perTool && Object.keys(perTool).length) {
            drawing.applyOptions({
                ...perTool,
                ...(this._explicitOptions || {}),
            } as Partial<DrawingOptions>);
        }
        return drawing;
    }

    private _freehandDownHandler = (event: PointerEvent) => {
        if (!this._freehand || !this._isDrawing || !this._drawingType) return;
        if (event.button !== 0) return;
        event.preventDefault();
        const point = this._pointerPoint(event);
        if (!point) return;
        const required = (this._drawingType as any).requiredPoints ?? 2;
        const seed: Point[] = [];
        for (let i = 0; i < required; i += 1) seed.push(point);
        const drawing = this._createDrawing(seed);
        this._activeDrawing = drawing;
        this._activeSeries = this._series;
        this._activePaneIndex = 0;
        this._pointsPlaced = 1;
        this._freehandDown = true;
        this._freehandLast = point;
        const rect = this._wrapper?.getBoundingClientRect?.();
        this._freehandLastPixel = rect
            ? { x: Number(event.clientX) - Number(rect.left),
                y: Number(event.clientY) - Number(rect.top) }
            : { x: Number(event.clientX), y: Number(event.clientY) };
        this._series.attachPrimitive(drawing);
    }

    private _freehandMoveHandler = (event: PointerEvent) => {
        if (!this._freehandDown || !this._activeDrawing) return;
        const rect = this._wrapper?.getBoundingClientRect?.();
        const px = rect
            ? { x: Number(event.clientX) - Number(rect.left),
                y: Number(event.clientY) - Number(rect.top) }
            : { x: Number(event.clientX), y: Number(event.clientY) };
        // ★ 最小采样步长 1.5px：过滤同像素抖动，避免浪费点 ✓
        if (this._freehandLastPixel) {
            const step = Math.hypot(px.x - this._freehandLastPixel.x,
                px.y - this._freehandLastPixel.y);
            if (step < 1.5) return;
        }
        // ★ 文档点数上限 4096（与 Talyx 一致）✓
        const points = (this._activeDrawing as any).points || [];
        if (points.length >= 4096) return;
        const point = this._pointerPoint(event);
        if (!point) return;
        const last = this._freehandLast;
        if (last) {
            const dx = Math.abs(Number(point.logical) - Number(last.logical));
            const dy = Math.abs(Number(point.price) - Number(last.price));
            if (dx < 0.05 && dy < 1e-9) return;
        }
        const appender = (this._activeDrawing as any).appendPoint;
        if (typeof appender === 'function') {
            appender.call(this._activeDrawing, point);
            this._pointsPlaced += 1;
        }
        this._freehandLast = point;
        this._freehandLastPixel = px;
    }

    private _freehandUpHandler = () => {
        if (!this._freehandDown) return;
        this._freehandDown = false;
        if (this._activeDrawing && this._pointsPlaced >= 2) {
            this._finishDrawing();
        } else {
            try { this._activeDrawing?.detach?.(); } catch { /* ignore */ }
            this.stopDrawing();
        }
    }

    private _attachFreehand(): void {
        if (this._freehandBound || !this._wrapper) return;
        this._freehandBound = true;
        this._wrapper.addEventListener('pointerdown',
            this._freehandDownHandler as EventListener);
        this._wrapper.addEventListener('pointermove',
            this._freehandMoveHandler as EventListener);
        window.addEventListener('pointerup',
            this._freehandUpHandler as EventListener);
        window.addEventListener('pointercancel',
            this._freehandUpHandler as EventListener);
    }

    private _detachFreehand(): void {
        if (!this._freehandBound) return;
        this._freehandBound = false;
        this._freehandDown = false;
        this._freehandLast = null;
        this._freehandLastPixel = null;
        try {
            this._wrapper?.removeEventListener('pointerdown',
                this._freehandDownHandler as EventListener);
            this._wrapper?.removeEventListener('pointermove',
                this._freehandMoveHandler as EventListener);
            window.removeEventListener('pointerup',
                this._freehandUpHandler as EventListener);
            window.removeEventListener('pointercancel',
                this._freehandUpHandler as EventListener);
        } catch { /* ignore */ }
    }

    setPaneTargetResolver(
        resolver: ((paneIndex: number) => DrawingPaneTarget | null) | null,
    ): void {
        this._paneTargetResolver = resolver;
    }

    /** 当前点击所在的 pane → 该 pane 的 series / pane key（主图 = 原 series ✓） */
    private _targetForPane(paneIndex: number): DrawingPaneTarget | null {
        const pane = Math.max(0, Math.round(Number(paneIndex) || 0));
        if (pane === 0) return {key: '', series: this._series};
        try {
            const target = this._paneTargetResolver?.(pane);
            if (target?.series) return target;
        } catch { /* ignore */ }
        try {
            const panes = (this._chart as unknown as {
                panes?: () => Array<{getSeries?: () => ISeriesApi<SeriesType>[]}>;
            }).panes?.() || [];
            const list = panes[pane]?.getSeries?.() || [];
            const series = list.find((item) => {
                try {
                    const options = item.options?.() as unknown as Record<string, unknown>;
                    return options?.priceScaleId !== 'left'
                        && options?.visible !== false;
                } catch { return true; }
            }) || list[0];
            if (series) return {key: `#pane:${pane}`, series};
        } catch { /* ignore */ }
        return null;
    }

    /** Item 1：Shift 几何约束（矩形/椭圆锁正方形/圆，线条锁 45°）✓ */
    private _constrainRelative(point: Point, param: MouseEventParams,
                               series: ISeriesApi<SeriesType>,
                               type: string, anchor: any): Point {
        if (!this._shiftDown || !param?.point || !anchor) return point;
        const squareTypes = new Set(['Box', 'Ellipse']);
        const angleTypes = new Set(['TrendLine', 'InfoLine', 'RayLine',
            'TrendRay', 'ExtendedLine', 'TrendAngle', 'Arrow']);
        if (!squareTypes.has(type) && !angleTypes.has(type)) return point;
        try {
            const ts = this._chart.timeScale();
            const ax = Number(anchor.time
                ? ts.timeToCoordinate(
                    chartTimeOf(this._chart, anchor.time))
                : ts.logicalToCoordinate(anchor.logical));
            const ay = Number(series.priceToCoordinate(anchor.price));
            if (!Number.isFinite(ax) || !Number.isFinite(ay)) return point;
            const dx = Number(param.point.x) - ax;
            const dy = Number(param.point.y) - ay;
            let nx = dx, ny = dy;
            if (squareTypes.has(type)) {
                const side = Math.max(Math.abs(dx), Math.abs(dy));
                nx = (dx < 0 ? -1 : 1) * side;
                ny = (dy < 0 ? -1 : 1) * side;
            } else {
                const step = Math.PI / 4;
                const angle = Math.round(Math.atan2(dy, dx) / step) * step;
                const radius = Math.hypot(dx, dy);
                nx = Math.cos(angle) * radius;
                ny = Math.sin(angle) * radius;
            }
            const cx = ax + nx, cy = ay + ny;
            const logical = ts.coordinateToLogical(cx);
            const next = Drawing._eventToPoint({
                point: { x: cx, y: cy }, logical,
                time: param.time,
            } as unknown as MouseEventParams, series, this._chart);
            return next || point;
        } catch { return point; }
    }

    private _constrainPoint(point: Point, param: MouseEventParams,
                             series: ISeriesApi<SeriesType>): Point {
        if (!this._shiftDown || !this._activeDrawing
                || !param?.point) return point;
        const type = String((this._drawingType as any)?.name || '');
        const anchor = (this._activeDrawing.points || [])[
            Math.max(0, this._pointsPlaced - 1)];
        return this._constrainRelative(point, param, series, type, anchor);
    }

    /** Item 1：拖动已有锚点 / 图形时的磁吸 + Shift 约束 + 预览圈 ✓ */
    _dragSnap(drawing: Drawing, point: Point,
                      param: MouseEventParams,
                      series: ISeriesApi<SeriesType>,
                      state: number): Point | null {
        if (state < 2) return null;
        if (state === 2) return null;  // 主体拖动不吸附
        if (this._shiftDown) {
            const points = drawing.points || [];
            const anchor = state === 3 ? points[1]
                : (state === 4 ? points[0]
                    : (state === 5 ? points[0] : null));
            if (anchor) {
                this.onMagnetPreview?.(null);
                return this._constrainRelative(point, param, series,
                    String(drawing._type || ''), anchor);
            }
            return null;
        }
        const snapped = this._snapPoint(point, param, series);
        if (param?.point) {
            if (snapped.price !== point.price) {
                try {
                    const y = Number(series.priceToCoordinate(snapped.price));
                    if (Number.isFinite(y)) {
                        this.onMagnetPreview?.({ x: Number(param.point.x), y });
                    }
                } catch { /* ignore */ }
            } else {
                this.onMagnetPreview?.(null);
            }
        }
        return snapped;
    }

    /** Item 2：Esc 取消半成品绘制 / 正在拖动的画线 ✓ */
    cancelDrawing(): boolean {
        if (this._activeDrawing) {
            try {
                this._activeSeries?.detachPrimitive?.(
                    this._activeDrawing as any);
            } catch { /* ignore */ }
            try { this._activeDrawing.detach?.(); } catch { /* ignore */ }
        }
        const busy = !!(this._activeDrawing || this._isDrawing);
        this.stopDrawing();
        return busy;
    }

    cancelInteractions(): boolean {
        let changed = false;
        (Drawing as unknown as { _mouseIsDown: boolean })._mouseIsDown = false;
        for (const drawing of this._drawings) {
            try {
                const state = Number((drawing as any)._state);
                if (state && state !== 0) {
                    (drawing as any).resetInteraction?.();
                    changed = true;
                }
            } catch { /* ignore */ }
        }
        return changed;
    }

    private _clickHandler = (param: MouseEventParams) => this._onClick(param);
    private _moveHandler = (param: MouseEventParams) => this._onMouseMove(param);

    beginDrawing(DrawingType: new (...args: any[]) => Drawing, options?: Partial<DrawingOptions>) {
        this._detachFreehand();
        this._drawingType = DrawingType;
        this._activeTypeNameValue = String((DrawingType as any)?.name || '');
        this._snapSettings = getSnapSettingsForTool(
            this._activeTypeNameValue);
        this._isDrawing = true;
        this._freehand = !!(DrawingType as any).freehand;
        this._requiredPoints = (DrawingType as any).requiredPoints ?? 2;
        this._pointsPlaced = 0;
        this._explicitOptions = options;
        const defaults = getDrawingDefaults();
        const merged = { ...defaults, ...(options || {}) };
        const lineOpacity = Number(defaults.opacity ?? 1);
        const explicit = options || {};
        if (lineOpacity < 1 && explicit.lineColor === undefined) {
            const hex = String(merged.lineColor || '');
            const match = /^#([0-9a-f]{6})$/i.exec(hex);
            if (match) {
                const raw = match[1];
                const r = parseInt(raw.slice(0, 2), 16);
                const g = parseInt(raw.slice(2, 4), 16);
                const b = parseInt(raw.slice(4, 6), 16);
                merged.lineColor = `rgba(${r}, ${g}, ${b}, ${lineOpacity})`;
            }
        }
        if (explicit.fillOpacity === undefined
                && defaults.fillOpacity !== undefined) {
            merged.fillOpacity = Number(defaults.fillOpacity);
        }
        this._options = merged;
        if (this._freehand) this._attachFreehand();
    }

    stopDrawing() {
        this._detachFreehand();
        this._isDrawing = false;
        this._freehand = false;
        this._explicitOptions = undefined;
        this._activeDrawing = null;
        this._activeSeries = null;
        this._activePaneIndex = 0;
        this._pointsPlaced = 0;
        this.onMagnetPreview?.(null);
    }

    get drawings() {
        return this._drawings;
    }

    /** B8 层级：置顶 / 置底（数组顺序即对象顺序）✓ */
    bringToFront(drawing: Drawing | null): boolean {
        if (!drawing) return false;
        const index = this._drawings.indexOf(drawing);
        if (index < 0) return false;
        this._drawings.splice(index, 1);
        this._drawings.push(drawing);
        drawing.refresh?.();
        return true;
    }

    moveForward(drawing: Drawing | null): boolean {
        if (!drawing) return false;
        const i = this._drawings.indexOf(drawing);
        if (i < 0 || i >= this._drawings.length - 1) return false;
        this._drawings.splice(i, 1);
        this._drawings.splice(i + 1, 0, drawing);
        drawing.refresh?.();
        return true;
    }

    moveBackward(drawing: Drawing | null): boolean {
        if (!drawing) return false;
        const i = this._drawings.indexOf(drawing);
        if (i <= 0) return false;
        this._drawings.splice(i, 1);
        this._drawings.splice(i - 1, 0, drawing);
        drawing.refresh?.();
        return true;
    }

    bringToBack(drawing: Drawing | null): boolean {
        if (!drawing) return false;
        const index = this._drawings.indexOf(drawing);
        if (index < 0) return false;
        this._drawings.splice(index, 1);
        this._drawings.unshift(drawing);
        drawing.refresh?.();
        return true;
    }

    /**
     * 正在画（点了第一个点、还没完成）→ 宿主**别**来重载 ✓
     *
     * ⚠ 不能看 `Drawing._mouseIsDown`：那个只在拖动**已有**画线时置位，
     *   而拖动时画布上本来就有内容（自检不会动它）；万一 mouseup 丢了还会
     *   永久挡住自愈 ✗
     */
    isBusy() {
        return !!(this._isDrawing || this._activeDrawing);
    }

    /** 复用 LWC pane 元素：client 坐标 → 该 pane 的 LWC 坐标 ✓ */
    private _clientPointParamForDrawing(
        drawing: Drawing, clientX: number, clientY: number,
    ): MouseEventParams | null {
        try {
            const chart = (drawing as any).chart;
            const series = (drawing as any).series;
            if (!chart || !series) return null;
            const pane = series.getPane?.();
            const paneEl = pane?.getHTMLElement?.();
            const host = paneEl || chart.chartElement?.();
            if (!host || typeof host.getBoundingClientRect !== 'function') {
                return null;
            }
            const rect = host.getBoundingClientRect();
            if (!rect) return null;
            const x = Number(clientX) - Number(rect.left || 0);
            const y = Number(clientY) - Number(rect.top || 0);
            if (!Number.isFinite(x) || !Number.isFinite(y)) return null;
            const width = Number(rect.width || 0);
            const height = Number(rect.height || 0);
            if (width > 0 && (x < -2 || x > width + 4)) return null;
            if (height > 0 && (y < -2 || y > height + 4)) return null;
            const ts = chart.timeScale?.();
            if (!ts) return null;
            const logical = ts.coordinateToLogical?.(x);
            if (logical === null || logical === undefined
                    || !Number.isFinite(Number(logical))) return null;
            let time: any;
            try {
                time = realTimeOf(this._chart,
                    ts.coordinateToTime?.(x));
            } catch { time = undefined; }
            return {
                point: { x, y },
                logical,
                time,
                paneIndex: Number(pane?.paneIndex?.() ?? 0),
            } as unknown as MouseEventParams;
        } catch { return null; }
    }

    private _drawingHitAtParam(drawing: Drawing,
                               param: MouseEventParams): boolean {
        try {
            if (typeof (drawing as any)._mouseIsOverDrawing === 'function'
                    && (drawing as any)._mouseIsOverDrawing(param)) {
                return true;
            }
        } catch { /* ignore */ }
        try {
            if (typeof (drawing as any).hitTestScreen === 'function'
                    && (drawing as any).hitTestScreen(param)) return true;
        } catch { /* ignore */ }
        return false;
    }

    /** pointerdown / contextmenu 直接按屏幕坐标从顶层往下命中 ✓
     *  不依赖上一次 mousemove 的静态 hoveredObject（多图表 / 快速移动 /
     *  标签区域 / 索引更新延迟时它可能为空或过期 → 以前“有时点不中” ✓） */
    pickDrawingAtClientPoint(clientX: number, clientY: number,
                             visibleOnly = true): Drawing | null {
        const x = Number(clientX);
        const y = Number(clientY);
        if (!Number.isFinite(x) || !Number.isFinite(y)) return null;
        for (let i = this._drawings.length - 1; i >= 0; i -= 1) {
            const drawing = this._drawings[i];
            if (!drawing) continue;
            if (visibleOnly && !drawing.visible) continue;
            try { if (!drawing.isAttached()) continue; } catch { /* ignore */ }
            let param: MouseEventParams | null = null;
            try {
                param = this._clientPointParamForDrawing(drawing, x, y);
            } catch { param = null; }
            if (!param) continue;
            if (this._drawingHitAtParam(drawing, param)) return drawing;
        }
        return null;
    }

    /** 直接命中并立刻进入悬停态（pointerdown capture 阶段调用后，
     *  同一手势的 mousedown 才能立即进入拖动 / 显示控制点）✓ */
    activateHoverAtClientPoint(clientX: number, clientY: number): Drawing | null {
        const drawing = this.pickDrawingAtClientPoint(clientX, clientY);
        if (!drawing) return null;
        try {
            const param = this._clientPointParamForDrawing(drawing, clientX, clientY);
            if (param) {
                if (typeof (drawing as any).activateHover === 'function') {
                    (drawing as any).activateHover(param);
                } else {
                    (drawing as any)._handleHoverInteraction?.(param);
                }
            }
        } catch { /* ignore */ }
        // 即使坐标换算与内部视图有细微偏差，也保证选中对象是命中的这一条 ✓
        const state = Number((drawing as any)._state ?? 0);
        if (state !== InteractionState.HOVERING
                && state !== InteractionState.DRAGGING
                && state !== InteractionState.DRAGGINGP1
                && state !== InteractionState.DRAGGINGP2
                && state !== InteractionState.DRAGGINGP3
                && state !== InteractionState.DRAGGINGP4) {
            try {
                if (typeof (drawing as any).activateHover === 'function') {
                    (drawing as any).activateHover({
                        point: undefined,
                    } as unknown as MouseEventParams);
                } else {
                    (drawing as any)._moveToState?.(InteractionState.HOVERING);
                }
            } catch { /* ignore */ }
        }
        Drawing.hoveredObject = Drawing.lastHoveredObject = drawing;
        return drawing;
    }

    private _resetStaleHover(drawing: Drawing): void {
        let state = InteractionState.NONE;
        try { state = Number((drawing as any)._state ?? 0); } catch { state = 0; }
        if (state === InteractionState.NONE && Drawing.hoveredObject !== drawing) {
            return;
        }
        try {
            (drawing as any)._handleHoverInteraction({
                point: undefined,
            } as unknown as MouseEventParams);
        } catch { /* ignore */ }
        if (Drawing.hoveredObject === drawing) Drawing.hoveredObject = null;
        try {
            if (Number((drawing as any)._state ?? 0) === InteractionState.HOVERING) {
                (drawing as any)._moveToState?.(InteractionState.NONE);
            }
        } catch { /* ignore */ }
    }

    invalidateSpatialIndex(): void {
        this._spatialDirty = true;
    }

    private _hoverCandidates(param: MouseEventParams): Drawing[] {
        if (this._drawings.length <= 30) return this._drawings;
        if (!this._spatialIndex || this._spatialDirty
                || this._spatialCount !== this._drawings.length) {
            const index = new DrawingSpatialIndex<Drawing>(16);
            this._alwaysHover.clear();
            for (const drawing of this._drawings) {
                const type = String(drawing._type || '');
                const always = new Set(['HorizontalLine', 'RayLine',
                    'CrossLine', 'VerticalLine', 'ExtendedLine', 'TrendRay',
                    'PriceChannel', 'FibChannel', 'VolumeProfile'])
                    .has(type);
                if (always) {
                    this._alwaysHover.add(drawing);
                    continue;
                }
                const bounds = this._hoverBoundsOf(drawing);
                index.add(drawing, bounds.minL, bounds.maxL, always);
            }
            this._spatialIndex = index;
            this._spatialDirty = false;
            this._spatialCount = this._drawings.length;
        }
        if (!param.point || param.logical === undefined
                || param.logical === null) return this._drawings;
        const hit = this._spatialIndex.query(Number(param.logical), 1);
        // 拖动期间索引里的包围盒尚未更新：把当前悬停 / 拖动对象始终加入候选 ✓
        if ((Drawing as any)._mouseIsDown) {
            const active = Drawing.hoveredObject || Drawing.lastHoveredObject;
            if (active && this._drawings.includes(active)
                    && !hit.includes(active)) hit.push(active);
        }
        return hit;
    }

    addNewDrawing(drawing: Drawing,
                  targetSeries: ISeriesApi<SeriesType> = this._series) {
        this._spatialDirty = true;
        drawing.onChange = () => {
            this._spatialDirty = true;
            this._changeCallback?.();
        };
        targetSeries.attachPrimitive(drawing);
        if (this._volumeSeries) drawing.volumeSeries = this._volumeSeries;
        drawing.setVisible?.(this._drawingsVisible);
        this._drawings.push(drawing);
    }

    /** 副图画线重新挂到新 series（指标删后重加 / 面板重建 ✓） */
    reattachDrawing(drawing: Drawing,
                    targetSeries: ISeriesApi<SeriesType>): void {
        if (!this._drawings.includes(drawing)) return;
        try {
            const old = drawing.attachedSeries();
            if (old && old !== targetSeries) old.detachPrimitive?.(drawing);
        } catch { /* ignore */ }
        if (this._volumeSeries) drawing.volumeSeries = this._volumeSeries;
        targetSeries.attachPrimitive(drawing);
        drawing.setVisible?.(this._drawingsVisible);
    }

    setDrawingsVisible(visible: boolean) {
        this._drawingsVisible = !!visible;
        for (const drawing of this._drawings) drawing.setVisible?.(this._drawingsVisible);
    }

    get drawingsVisible() {
        return this._drawingsVisible;
    }

    delete(d: Drawing | null, notify = true) {
        if (d == null) return;
        if (d.locked) return;
        const idx = this._drawings.indexOf(d);
        if (idx == -1) return;
        this._drawings.splice(idx, 1);
        this._spatialDirty = true;
        d.detach();
        // 删除必须落到持久化。右键菜单的 "Delete Drawing" 以前只把图形从画布上
        // 移掉，宿主保存的那份没变，于是重新加载画线工具时它又回来了。
        // 放在这里（而不是各个调用点）是为了让每条删除路径都自动保存：
        // 右键菜单、Ctrl+Z、以后新增的入口都不会漏。
        if (notify) this._changeCallback?.();
    }

    clearDrawings() {
        for (const d of this._drawings) d.detach();
        this._drawings = [];
        this._spatialDirty = true;
    }

    /** 批量锁定 / 解锁本格所有画线 ✓ */
    setAllLocked(locked: boolean) {
        for (const drawing of this._drawings) {
            drawing.setLocked?.(!!locked);
        }
        this._changeCallback?.();
    }

    /** 批量删除本格所有画线（含保存）✓ */
    deleteAll() {
        const rows = this._drawings.slice().filter((item) => !item.locked);
        this._drawings = this._drawings.filter((item) => item.locked);
        for (const drawing of rows) {
            try { drawing.detach(); } catch { /* ignore */ }
        }
        this._changeCallback?.();
    }

    repositionOnTime() {
        // 当前周期的全部 bar 时间（升序，秒）。build 一次给所有点共用。
        const times: number[] = [];
        for (const bar of this._series.data() as { time: Time }[]) {
            const seconds = toSeconds(bar.time);
            if (seconds !== null) times.push(seconds);
        }

        // ★ 数据还没到（刚打开图表 / 刚切合约，`series.data()` 还是空的）
        //   → **直接返回**，保留保存下来的 `time` / `logical`。
        //   以前这里继续往下走：`timeToLogical()` 返回 null，`clampLogical(x, 0)`
        //   又把序号夹成 **0** → 所有画线挤到第一根 bar 上（重新打开同周期同
        //   合约图表时“起点不对”的真正原因 ✗）。等 K 线到了再由宿主调一次
        //   `ToolBox.repositionDrawings()` 对齐 ✓
        if (times.length === 0) return;

        for (const drawing of this.drawings) {
            // 保持 point.time 不变：它才是跨周期的锚，logical 只是当前周期下的缓存。
            let overflow = 0;
            let unanchored = false;
            const prepared = drawing.points.map((point) => {
                if (!point) return point;
                const mapped = point.time ? timeToLogical(times, point.time) : null;
                const anchored = mapped !== null;
                if (!anchored) unanchored = true;
                let logical = mapped ?? (Number.isFinite(point.logical) ? point.logical : 0);
                if (point.subBar && mapped !== null) {
                    logical += Number(point.timeFraction) || 0;
                }
                overflow = Math.max(overflow, logical - (times.length - 1));
                return {time: point.time, logical, price: point.price,
                        pressure: point.pressure, anchored,
                        subBar: point.subBar,
                        timeFraction: point.timeFraction};
            });

            // 没有时间锚的点（旧数据里点在了 bar 空隙上，time 存成了 null）只能沿用保存时
            // 的 bar 序号，而那是在**另一个周期**里量的：1 分钟图的第 300 根，放到 5 分钟图上
            // 已经远在右侧之外，画线就“看不见”了。所以整根左移回到范围内 —— 逐点夹的
            // 话两个点会一起贴到最后一根 bar 上，方框就变成一条线了。
            const shift = unanchored && overflow > 0 ? overflow : 0;
            const newPoints = prepared.map((point): Point | null => {
                if (!point) return null;
                return {
                    time: point.time,
                    // ★ 有时间锚的点**必须用按时间算出来的序号**：重新打开图表时
                    //   左侧窗口长度（bar 数量）会变，保存的旧序号就偏了 ✗
                    //   （用户 2026-11-26：重开同周期同合约，画线起点不对）
                    logical: (point.anchored
                        ? point.logical
                        : clampLogical(point.logical - shift,
                                       times.length)) as Logical,
                    price: point.price,
                    ...(point.pressure !== undefined
                        ? { pressure: point.pressure } : {}),
                    ...(point.subBar ? { subBar: true,
                        timeFraction: point.timeFraction } : {}),
                };
            });
            drawing.updatePoints(...newPoints);
        }
    }

    private _onClick(param: MouseEventParams) {
        if (!this._isDrawing) return;
        if (this._freehand) return;
        const eventPane = Number(param.paneIndex);
        const pane = Number.isFinite(eventPane)
            ? Math.max(0, Math.round(eventPane)) : 0;

        if (this._activeDrawing) {
            if (pane !== this._activePaneIndex) return;
            const series = this._activeSeries || this._series;
            const rawPoint = Drawing._eventToPoint(
                param, series, this._chart);
            if (!rawPoint) return;
            const constrained = this._constrainPoint(rawPoint, param, series);
            const point = this._snapPoint(constrained, param, series);
            const multi = !!(this._drawingType as any)?.multiClick;
            const existing = this._activeDrawing.points || [];
            if (multi && this._pointsPlaced >= existing.length) {
                const appender = (this._activeDrawing as any).appendPoint;
                if (typeof appender === 'function') {
                    appender.call(this._activeDrawing, point);
                    this._pointsPlaced += 1;
                    return;
                }
            }
            this._placePoint(point, this._pointsPlaced);
            this._pointsPlaced += 1;
            if (this._pointsPlaced >= this._requiredPoints && !multi) {
                this._finishDrawing();
            }
            return;
        }

        if (this._drawingType == null) return;
        if ((this._drawingType as any).pricePaneOnly && pane !== 0) return;
        const target = this._targetForPane(pane);
        if (!target) return;
        const rawCreated = Drawing._eventToPoint(
            param, target.series, this._chart);
        if (!rawCreated) return;
        const point = this._snapPoint(rawCreated, param, target.series);
        this._requiredPoints = (this._drawingType as any).requiredPoints ?? 2;
        this._pointsPlaced = 1;
        const seed: Point[] = [];
        for (let i = 0; i < this._requiredPoints; i++) seed.push(point);
        const drawing = this._createDrawing(seed);
        if (target.key) drawing._paneKey = target.key;
        this._activeDrawing = drawing;
        this._activeSeries = target.series;
        this._activePaneIndex = pane;
        // ★ 新建画线也要立刻绑定主图成交量序列：以前只有 addNewDrawing（重载 /
        //   导入路径）才赋值 → 新画的 VolumeProfile 首帧 collectVolumeProfileBars
        //   拿不到成交量 → 只显示虚线，直到下一次保存/重载才出现直方图 ✓
        if (this._volumeSeries) drawing.volumeSeries = this._volumeSeries;
        target.series.attachPrimitive(drawing);
        // ★ 一键仓位：首击立即生成默认目标/止损（之后仍可拖 5 条边微调 ✓）
        if ((this._drawingType as any).oneClick
                && typeof (drawing as any).applyOneClick === 'function') {
            try { (drawing as any).applyOneClick(point); } catch { /* ignore */ }
            this._finishDrawing();
            return;
        }
        // horizontal lines only need one click
        if (this._requiredPoints <= 1 || this._drawingType === HorizontalLine) {
            this._finishDrawing();
        }
    }

    /** Move the anchor at `index`, leaving the others untouched. */
    private _placePoint(point: Point, index: number) {
        if (!this._activeDrawing) return;
        const args: (Point | null)[] = [];
        for (let i = 0; i < index; i++) args.push(null);
        args.push(point);
        this._activeDrawing.updatePoints(...args);
    }

    private _finishDrawing() {
        if (!this._activeDrawing) return;
        this._drawings.push(this._activeDrawing);
        this.stopDrawing();
        if (this._finishDrawingCallback) this._finishDrawingCallback();
    }

    /** Item 11：屏幕包围盒粗筛（画线很多时避免每个都走 hover 命中）✓ */
    private _hoverBoundsOf(drawing: Drawing) {
        const points = drawing.points || [];
        // 包围盒签名必须包含全部控制点：多点多边形拖动中间点 / 属性栏改锚点时
        // 只取首尾会让缓存的 bounds 过期 → hover 被错误裁剪 → 选不中 ✓
        const sig = points.map((point) => point
            ? `${point.logical},${point.price},${point.time ?? ''}`
            : '-').join(';');
        const cached = this._hoverBounds.get(drawing);
        if (cached && cached.sig === sig) return cached;
        let minL = Infinity, maxL = -Infinity;
        let minP = Infinity, maxP = -Infinity;
        for (const point of points) {
            if (!point) continue;
            const l = Number(point.logical), p = Number(point.price);
            if (Number.isFinite(l)) {
                minL = Math.min(minL, l); maxL = Math.max(maxL, l);
            }
            if (Number.isFinite(p)) {
                minP = Math.min(minP, p); maxP = Math.max(maxP, p);
            }
        }
        const entry = { sig, minL, maxL, minP, maxP };
        this._hoverBounds.set(drawing, entry);
        return entry;
    }

    private _cullHover(drawing: Drawing, param: MouseEventParams,
                       eventPane: number): boolean {
        if (!param.point || param.logical === undefined
                || param.logical === null) return false;
        try {
            if (Number((drawing as any)._state) !== 0) return false;
        } catch { /* ignore */ }
        if (Drawing.hoveredObject === drawing) return false;
        // 形态类 / 带标签的对象的文字框常在几何包围盒之外，不能粗筛 ✓
        try {
            const labels = (drawing as any).labels;
            if (Array.isArray(labels) && labels.length) return false;
            if ((drawing as any)._options?.text
                    && (drawing as any).annotationKind) return false;
            const textType = String((drawing as any)._type || '');
            if (['InfoLine', 'TrendAngle', 'CalloutDrawing',
                'AnchoredText', 'TextDrawing', 'NoteDrawing',
                'CommentDrawing', 'PriceLabelDrawing', 'MultiMeasure',
                'AnchoredVwap', 'ArrowMarker', 'Forecast',
                'LongPosition', 'ShortPosition'].includes(textType)) {
                return false;
            }
        } catch { /* ignore */ }
        const type = String(drawing._type || '');
        if (new Set(['HorizontalLine', 'RayLine', 'CrossLine',
            'VerticalLine', 'ExtendedLine', 'TrendRay', 'PriceChannel',
            'FibChannel', 'VolumeProfile']).has(type)) return false;
        const bounds = this._hoverBoundsOf(drawing);
        if (!Number.isFinite(bounds.minL)) return false;
        const logical = Number(param.logical);
        if (logical < bounds.minL - 2 || logical > bounds.maxL + 2) {
            return true;
        }
        try {
            const price = Number((drawing as any).series.coordinateToPrice(
                Number(param.point.y)));
            if (Number.isFinite(price) && Number.isFinite(bounds.minP)) {
                const span = Math.max(bounds.maxP - bounds.minP,
                    Math.abs(bounds.maxP) * 0.01, 1e-9);
                const pad = Math.max(span * 0.25, Math.abs(price) * 0.002);
                if (price < bounds.minP - pad || price > bounds.maxP + pad) {
                    return true;
                }
            }
        } catch { /* ignore */ }
        return false;
    }

    private _onMouseMove(param: MouseEventParams) {
        if (!param) return;

        const eventPane = Number(param.paneIndex);
        const candidates = this._hoverCandidates(param);
        const candidateSet = candidates.length < this._drawings.length
            ? new Set(candidates) : null;
        for (const t of this._drawings) {
            if (candidateSet && !candidateSet.has(t)) {
                this._resetStaleHover(t);
                continue;
            }
            if (!t.isAttached()) {
                this._resetStaleHover(t);
                continue;
            }
            if (!t.visible) {
                this._resetStaleHover(t);
                continue;
            }
            let drawingPane: number | null = null;
            try {
                drawingPane = t.series.getPane?.().paneIndex?.() ?? null;
            } catch { drawingPane = null; }
            // ★ 多 pane 下每个 pane 的鼠标 y 是**各自局部坐标**：
            //   主图鼠标不能拿同像素 y 去命中副图画线；只给本 pane 的画线
            //   派发悬停/拖动事件 ✓
            if (Number.isFinite(eventPane) && drawingPane !== null
                    && drawingPane !== eventPane) {
                const state = (t as unknown as {_state?: number})._state;
                if (state !== undefined && state !== InteractionState.NONE) {
                    try {
                        t._handleHoverInteraction({
                            ...param, point: undefined,
                        } as MouseEventParams);
                    } catch { /* ignore */ }
                }
                if (Drawing.hoveredObject === t) Drawing.hoveredObject = null;
                continue;
            }
            // 形态 / 文本标签类在 _cullHover 里豁免；其余对象照旧做粗筛 ✓
            if (this._cullHover(t, param, eventPane)) {
                this._resetStaleHover(t);
                continue;
            }
            t._handleHoverInteraction(param);
        }

        if (!this._isDrawing) {
            this.onMagnetPreview?.(null);
            return;
        }
        if (this._freehand) return;
        if (this._activeDrawing && Number.isFinite(eventPane)
                && Math.round(eventPane) !== this._activePaneIndex) {
            this.onMagnetPreview?.(null);
            return;
        }
        const series = this._activeSeries || this._series;
        const rawPoint = Drawing._eventToPoint(
            param, series, this._chart);
        if (!rawPoint) {
            this.onMagnetPreview?.(null);
            return;
        }
        const constrained = this._constrainPoint(rawPoint, param, series);
        const point = this._snapPoint(constrained, param, series);
        this._notifyMagnetPreview(param, series);
        if (!this._activeDrawing) return;
        this._placePoint(point, Math.min(this._pointsPlaced, this._requiredPoints - 1));
    }
}