/**
 * TalyxTerminal 画线工具复刻（第一批：简单 + 中等 + 复杂基础）
 *
 * 复用 desk 现有 LWC primitive 画线框架；不引入 Talyx 的 React / 引擎。
 * 每个工具尽量保持行为可预期：两点 / 三点 / 单点 / 多点（双击结束）/
 * 自由手绘（按住拖动），均支持保存 / 恢复 / 拖动 / 删除。
 */
import { CanvasRenderingTarget2D, BitmapCoordinatesRenderingScope } from 'fancy-canvas';
import { Coordinate, MouseEventParams } from 'lightweight-charts';
import { DiffPoint, Point, toSeconds } from '../drawing/data-source';
import { Drawing, InteractionState } from '../drawing/drawing';
import { DrawingOptions } from '../drawing/options';
import {
    DrawingPaneRenderer, TwoPointDrawingPaneRenderer,
} from '../drawing/pane-renderer';
import { DrawingPaneView, TwoPointDrawingPaneView, ViewPoint } from '../drawing/pane-view';
import { SimpleTwoPointDrawing } from '../drawing/simple-two-point';
import {
    ThreePointDrawing, ThreePointDrawingPaneRenderer,
    ThreePointDrawingPaneView,
} from '../drawing/three-point-drawing';
import { setLineStyle } from '../helpers/canvas-rendering';
import { collectVolumeProfileBars } from '../volume-profile/volume-profile';
import { tradePlanMetrics } from './trade-plan';
import { expandDynamicText } from '../drawing/dynamic-text';
import {
    labelRotationAngle, parseIconPrefix, parseLinkText, parseTableText,
} from '../drawing/label-layout';
import { decimatePolyline } from '../drawing/spatial-index';
import { pointNearPolygon, pointInPolygon } from '../drawing/hit';
import { parseRichText, type RichRun } from '../drawing/rich-text';
import { registerLabelRect } from '../drawing/label-layout';
import { resolveContrastText, resolveLabelColors } from '../drawing/label-theme';
import {
    formatPatternPrice, isPatternMetricsType, patternMetrics,
} from './pattern-metrics';
import {
    compactReadoutValue, drawArrowHead, readoutAnchor, readoutAngleDeg,
    readoutParts,
} from '../drawing/readout';
import { ct } from '../desk/chart-text-i18n';

export interface ExtraToolOptions extends DrawingOptions {
    text?: string;
    fillColor?: string;
    fillEnabled?: boolean;
    profitFillColor?: string;
    lossFillColor?: string;
    profitLineColor?: string;
    lossLineColor?: string;
    textColor?: string;
    backgroundColor?: string;
    fontSize?: number;
    fontWeight?: number | string;
    fontStyle?: string;
    accountSize?: number;
    lotSize?: number;
    riskPercent?: number;
    showStatistics?: boolean;
    riskMode?: 'percent' | 'amount';
    riskAmount?: number;
    leverage?: number;
    qtyPrecision?: number;
    pointValue?: number;
    marginRate?: number;
    compact?: boolean;
    showBorder?: boolean;
    showCost?: boolean;
    textPosition?: 'left' | 'center' | 'right';
    showPriceLabels?: boolean;
    targetColor?: string;
    stopColor?: string;
    regressionSource?: string;
    source?: string;
    upperDeviation?: number;
    lowerDeviation?: number;
    upperEnabled?: boolean;
    lowerEnabled?: boolean;
    showPearson?: boolean;
    extendRight?: boolean;
    showStats?: boolean;
    showBands?: boolean;
    bandMultiplier?: number;
    bandColor?: string;
    /** 布局同步标记（Talyx sync:'layout' 同款）✓ */
    sync?: string | null;
    /** O5 形态比例读数 / PRZ / 目标止损 ✓ */
    showPatternMetrics?: boolean;
    showPrz?: boolean;
    showTargets?: boolean;
    textAlign?: 'left' | 'center' | 'right';
    maxWidth?: number;
    borderRadius?: number;
    shadow?: boolean;
    /** 第 6 轮 Item 4：交易计划费用 / 滑点 / 强平 / 分批止盈 ✓ */
    feeRate?: number;
    slippageTicks?: number;
    tickSize?: number;
    maintenanceMarginRate?: number;
    targets?: string | number[] | Array<{ price: number; weight?: number }>;
    showTradePlan?: boolean;
    showLiquidation?: boolean;
    showCosts?: boolean;
    /** 第 6 轮 Item 8：标签避让 / 自动旋转 ✓ */
    avoidOverlaps?: boolean;
    autoRotate?: boolean;
}

type BarRow = {
    time: number; open: number; high: number; low: number;
    close: number; volume: number;
};

function finite(value: unknown, fallback = 0): number {
    const n = Number(value);
    return Number.isFinite(n) ? n : fallback;
}

function compact(value: number): string {
    if (!Number.isFinite(value)) return '--';
    const abs = Math.abs(value);
    return abs >= 1000 ? value.toFixed(1)
        : value.toPrecision(6).replace(/\.?0+$/, '');
}

function durationLabel(seconds: number): string {
    const abs = Math.abs(seconds);
    if (abs >= 86400) return `${(abs / 86400).toFixed(abs >= 864000 ? 0 : 1)}d`;
    if (abs >= 3600) return `${(abs / 3600).toFixed(abs >= 36000 ? 0 : 1)}h`;
    if (abs >= 60) return `${(abs / 60).toFixed(0)}m`;
    return `${abs.toFixed(0)}s`;
}

function dot(scope: BitmapCoordinatesRenderingScope, x: number, y: number): void {
    const ctx = scope.context;
    const radius = 4 * scope.horizontalPixelRatio;
    ctx.save();
    ctx.fillStyle = '#0f1115';
    ctx.strokeStyle = '#1E80F0';
    ctx.lineWidth = 2 * scope.horizontalPixelRatio;
    ctx.beginPath();
    ctx.arc(x, y, radius, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
    ctx.restore();
}

function labelBox(
    scope: BitmapCoordinatesRenderingScope, text: string,
    x: number, y: number, options: ExtraToolOptions,
    align: CanvasTextAlign = 'left', color?: string,
): void {
    const ctx = scope.context;
    const h = scope.horizontalPixelRatio;
    const v = scope.verticalPixelRatio;
    const colors = resolveLabelColors(options);
    const fontSize = Math.round((options.fontSize || 11) * v);
    ctx.save();
    const weight = String(options.fontWeight ?? '') === '600'
        || String(options.fontWeight ?? '') === 'bold' ? '600' : 'normal';
    const italic = String(options.fontStyle || '') === 'italic'
        ? 'italic' : 'normal';
    ctx.font = `${italic} ${weight} ${fontSize}px sans-serif`;
    ctx.textBaseline = 'middle';
    ctx.textAlign = 'left';
    const display = expandDynamicText(String(text ?? ''));
    const lines = display.split('\n');
    const widths = lines.map((line) => ctx.measureText(line).width);
    const width = Math.max(...widths, 0);
    const pad = 4 * h;
    const lineHeight = fontSize + 2 * v;
    const height = lineHeight * lines.length + 4 * v;
    let left = x;
    if (align === 'right') left = x - width;
    else if (align === 'center') left = x - width / 2;
    else left = x + 6 * h;
    let top = y - height / 2;
    if (options.avoidOverlaps) {
        const placed = registerLabelRect({ x: left - pad, y: top,
            width: width + pad * 2, height });
        left = placed.x + pad;
        top = placed.y;
    }
    ctx.fillStyle = colors.backgroundColor;
    ctx.fillRect(left, top, width + pad * 2, height);
    if (colors.autoBackground) {
        ctx.strokeStyle = colors.borderColor;
        ctx.lineWidth = Math.max(1, h * 0.75);
        ctx.strokeRect(left + 0.5, top + 0.5,
            Math.max(0, width + pad * 2 - 1), Math.max(0, height - 1));
    }
    ctx.fillStyle = color
        ? resolveContrastText(color, colors.backgroundColor,
            colors.textColor)
        : colors.textColor;
    lines.forEach((line, index) => {
        ctx.fillText(line, left + pad,
            top + 2 * v + lineHeight * (index + 0.5));
    });
    ctx.restore();
}

function rayEndPoint(
    start: { x: number; y: number }, directionPoint: { x: number; y: number },
    bounds: { width: number; height: number },
): { x: number; y: number } {
    const dx = directionPoint.x - start.x;
    const dy = directionPoint.y - start.y;
    if (dx === 0 && dy === 0) return directionPoint;
    const candidates = [
        dx > 0 ? (bounds.width - start.x) / dx : dx < 0 ? -start.x / dx : Infinity,
        dy > 0 ? (bounds.height - start.y) / dy : dy < 0 ? -start.y / dy : Infinity,
    ].filter((value) => Number.isFinite(value) && value >= 1);
    const scale = Math.min(...candidates);
    if (!Number.isFinite(scale)) return directionPoint;
    return { x: start.x + dx * scale, y: start.y + dy * scale };
}

function channelOffsetPx(
    start: { x: number; y: number }, end: { x: number; y: number },
    widthPoint: { x: number; y: number },
): { x: number; y: number } {
    const dx = end.x - start.x;
    const dy = end.y - start.y;
    const denom = dx * dx + dy * dy;
    if (denom === 0) return { x: widthPoint.x - start.x, y: widthPoint.y - start.y };
    const projection = ((widthPoint.x - start.x) * dx
        + (widthPoint.y - start.y) * dy) / denom;
    const projected = { x: start.x + dx * projection, y: start.y + dy * projection };
    return { x: widthPoint.x - projected.x, y: widthPoint.y - projected.y };
}

function barsOf(series: any): BarRow[] {
    try {
        const rows = series?.data?.() || [];
        const out: BarRow[] = [];
        for (const row of rows) {
            if (!row || typeof row !== 'object') continue;
            const time = finite(row.time, NaN);
            const open = finite(row.open, NaN);
            const high = finite(row.high, NaN);
            const low = finite(row.low, NaN);
            const close = finite(row.close, NaN);
            if (!Number.isFinite(time) || !Number.isFinite(open)
                    || !Number.isFinite(high) || !Number.isFinite(low)
                    || !Number.isFinite(close)) continue;
            out.push({ time, open, high, low, close,
                volume: Math.max(0, finite(row.volume)) });
        }
        return out;
    } catch { return []; }
}

function pointTime(point: Point | null | undefined): number | null {
    if (!point) return null;
    const direct = Number(point.time);
    if (Number.isFinite(direct)) return direct;
    const sec = toSeconds(point.time as never);
    if (sec !== null && Number.isFinite(sec)) return sec;
    return null;
}

function lineStyle(ctx: CanvasRenderingContext2D, options: ExtraToolOptions): void {
    ctx.lineWidth = Math.max(1, finite(options.width, 2));
    ctx.strokeStyle = options.lineColor || '#1E80F0';
    setLineStyle(ctx, options.lineStyle);
}

// ====================================================================
// 1) 简单工具：两点 / 三点
// ====================================================================

class InfoLineRenderer extends TwoPointDrawingPaneRenderer {
    declare _options: ExtraToolOptions;
    private readonly p1: Point;
    private readonly p2: Point;
    constructor(p1: ViewPoint, p2: ViewPoint, options: ExtraToolOptions,
                hovered: boolean, source: InfoLine) {
        super(p1, p2, options, hovered);
        this._options = options;
        this.p1 = source.p1 as Point;
        this.p2 = source.p2 as Point;
    }
    draw(target: CanvasRenderingTarget2D): void {
        target.useBitmapCoordinateSpace((scope) => {
            const scaled = this._getScaledCoordinates(scope);
            if (!scaled) return;
            const { x1, y1, x2, y2 } = scaled;
            const ctx = scope.context;
            lineStyle(ctx, this._options);
            ctx.beginPath();
            ctx.moveTo(x1, y1);
            ctx.lineTo(x2, y2);
            ctx.stroke();
            const delta = finite(this.p2.price) - finite(this.p1.price);
            const pct = this.p1.price ? delta / this.p1.price * 100 : 0;
            const t1 = pointTime(this.p1);
            const t2 = pointTime(this.p2);
            const duration = t1 !== null && t2 !== null ? t2 - t1 : 0;
            const bars = Math.abs(Math.round(finite(this.p2.logical)
                - finite(this.p1.logical))) + 1;
            const h = scope.horizontalPixelRatio;
            const v = scope.verticalPixelRatio;
            if (this._options.startEnd === 'arrow') {
                drawArrowHead(ctx, x2, y2, x1, y1, 9 * h,
                    this._options.lineColor || '#1E80F0');
            }
            if (this._options.endEnd === 'arrow') {
                drawArrowHead(ctx, x1, y1, x2, y2, 9 * h,
                    this._options.lineColor || '#1E80F0');
            }
            if (this._options.showMiddlePoint) {
                dot(scope, (x1 + x2) / 2, (y1 + y2) / 2);
            }
            if (this._options.showPriceLabels) {
                const align = x1 > scope.bitmapSize.width / 2 ? 'right' : 'left';
                labelBox(scope, compactReadoutValue(finite(this.p1.price)),
                    x1, y1 - 10 * v, this._options, align);
                labelBox(scope, compactReadoutValue(finite(this.p2.price)),
                    x2, y2 - 10 * v, this._options, align);
            }
            const parts = readoutParts(this._options, {
                delta, percent: pct, bars, duration,
                angle: readoutAngleDeg(x1, y1, x2, y2),
            });
            if (parts.length
                    && (this._options.showAlwaysStats !== false || this._hovered)) {
                const anchor = readoutAnchor(this._options, x1, (x1 + x2) / 2, x2);
                labelBox(scope, parts.join(' · '), anchor.x, (y1 + y2) / 2,
                    this._options, anchor.align);
            }
            if (!this._hovered) return;
            dot(scope, x1, y1);
            dot(scope, x2, y2);
        });
    }
}

export class InfoLine extends SimpleTwoPointDrawing {
    _type = 'InfoLine';
    declare _options: ExtraToolOptions;
    constructor(p1: Point, p2: Point, options?: Partial<ExtraToolOptions>) {
        super(p1, p2, options);
        this._options = {
            ...this._options, textColor: '#f0f2f5',
            backgroundColor: 'rgba(20,24,31,.85)', fontSize: 11,
            showPriceRange: true, showPercentChange: true,
            showBarsRange: true, showDateTimeRange: true,
            showAlwaysStats: true, statsPosition: 'center',
            ...options,
        } as ExtraToolOptions;
        this._paneViews = [new InfoLinePaneView(this)];
    }
}
class InfoLinePaneView extends TwoPointDrawingPaneView {
    declare _source: InfoLine;
    constructor(source: InfoLine) { super(source); this._source = source; }
    renderer(): DrawingPaneRenderer {
        return new InfoLineRenderer(this._p1, this._p2, this._source._options,
            this._source.hovered, this._source);
    }
}

class TrendAngleRenderer extends TwoPointDrawingPaneRenderer {
    declare _options: ExtraToolOptions;
    draw(target: CanvasRenderingTarget2D): void {
        target.useBitmapCoordinateSpace((scope) => {
            const scaled = this._getScaledCoordinates(scope);
            if (!scaled) return;
            const { x1, y1, x2, y2 } = scaled;
            const ctx = scope.context;
            lineStyle(ctx, this._options);
            ctx.beginPath();
            ctx.moveTo(x1, y1);
            ctx.lineTo(x2, y2);
            ctx.stroke();
            const degrees = Math.atan2(y1 - y2, x2 - x1) * 180 / Math.PI;
            labelBox(scope, `${degrees.toFixed(1)}°`, x1, y1 - 18,
                this._options, 'left');
            if (!this._hovered) return;
            dot(scope, x1, y1);
            dot(scope, x2, y2);
        });
    }
}
class TrendAnglePaneView extends TwoPointDrawingPaneView {
    renderer(): DrawingPaneRenderer {
        return new TrendAngleRenderer(this._p1, this._p2,
            (this._source as TrendAngle)._options,
            (this._source as TrendAngle).hovered);
    }
}
export class TrendAngle extends SimpleTwoPointDrawing {
    _type = 'TrendAngle';
    declare _options: ExtraToolOptions;
    constructor(p1: Point, p2: Point, options?: Partial<ExtraToolOptions>) {
        super(p1, p2, options);
        this._options = { ...this._options, textColor: '#f0f2f5',
            backgroundColor: 'rgba(20,24,31,.85)', fontSize: 11, ...options } as ExtraToolOptions;
        this._paneViews = [new TrendAnglePaneView(this)];
    }
}

class TrendRayRenderer extends TwoPointDrawingPaneRenderer {
    declare _options: ExtraToolOptions;
    draw(target: CanvasRenderingTarget2D): void {
        target.useBitmapCoordinateSpace((scope) => {
            const scaled = this._getScaledCoordinates(scope);
            if (!scaled) return;
            const { x1, y1, x2, y2 } = scaled;
            const end = rayEndPoint({ x: x1, y: y1 }, { x: x2, y: y2 },
                { width: scope.bitmapSize.width, height: scope.bitmapSize.height });
            const ctx = scope.context;
            lineStyle(ctx, this._options);
            ctx.beginPath();
            ctx.moveTo(x1, y1);
            ctx.lineTo(end.x, end.y);
            ctx.stroke();
            if (!this._hovered) return;
            dot(scope, x1, y1);
            dot(scope, x2, y2);
        });
    }
}
class TrendRayPaneView extends TwoPointDrawingPaneView {
    renderer(): DrawingPaneRenderer {
        return new TrendRayRenderer(this._p1, this._p2,
            (this._source as TrendRay)._options,
            (this._source as TrendRay).hovered);
    }
}
export class TrendRay extends SimpleTwoPointDrawing {
    _type = 'TrendRay';
    declare _options: ExtraToolOptions;
    constructor(p1: Point, p2: Point, options?: Partial<ExtraToolOptions>) {
        super(p1, p2, options);
        this._paneViews = [new TrendRayPaneView(this)];
    }
}

class PriceChannelRenderer extends ThreePointDrawingPaneRenderer {
    declare _options: ExtraToolOptions;
    draw(target: CanvasRenderingTarget2D): void {
        target.useBitmapCoordinateSpace((scope) => {
            const scaled = this._scaled(scope);
            if (!scaled) return;
            const { x1, y1, x2, y2, x3, y3 } = scaled;
            const offset = channelOffsetPx({ x: x1, y: y1 }, { x: x2, y: y2 },
                { x: x3, y: y3 });
            const ctx = scope.context;
            lineStyle(ctx, this._options);
            ctx.beginPath();
            ctx.moveTo(x1 + offset.x, y1 + offset.y);
            ctx.lineTo(x2 + offset.x, y2 + offset.y);
            ctx.stroke();
            ctx.beginPath();
            ctx.moveTo(x1 - offset.x, y1 - offset.y);
            ctx.lineTo(x2 - offset.x, y2 - offset.y);
            ctx.stroke();
            ctx.save();
            ctx.setLineDash([5 * scope.horizontalPixelRatio,
                4 * scope.horizontalPixelRatio]);
            ctx.globalAlpha = 0.65;
            ctx.beginPath();
            ctx.moveTo(x1, y1);
            ctx.lineTo(x2, y2);
            ctx.stroke();
            ctx.restore();
            if (!this._hovered) return;
            dot(scope, x1, y1);
            dot(scope, x2, y2);
            dot(scope, x3, y3);
        });
    }
}
class PriceChannelPaneView extends ThreePointDrawingPaneView {
    declare _source: PriceChannel;
    renderer(): DrawingPaneRenderer {
        return new PriceChannelRenderer(this._p1, this._p2, this._p3,
            this._source._options, this._source.hovered);
    }
}
export class PriceChannel extends ThreePointDrawing {
    _type = 'PriceChannel';
    declare _options: ExtraToolOptions;
    constructor(p1: Point, p2: Point, p3: Point, options?: Partial<ExtraToolOptions>) {
        super(p1, p2, p3, options);
        this._paneViews = [new PriceChannelPaneView(this)] as never;
    }
}

class SchiffPitchforkRenderer extends ThreePointDrawingPaneRenderer {
    declare _options: ExtraToolOptions;
    draw(target: CanvasRenderingTarget2D): void {
        target.useBitmapCoordinateSpace((scope) => {
            const scaled = this._scaled(scope);
            if (!scaled) return;
            const { x1, y1, x2, y2, x3, y3 } = scaled;
            const origin = { x: (x1 + x2) / 2, y: y1 };
            const mid = { x: (x2 + x3) / 2, y: (y2 + y3) / 2 };
            const dx = mid.x - origin.x;
            const dy = mid.y - origin.y;
            const ctx = scope.context;
            lineStyle(ctx, this._options);
            const lines: Array<[number, number]> = [
                [origin.x, origin.y], [x2, y2], [x3, y3],
            ];
            for (const [sx, sy] of lines) {
                ctx.beginPath();
                ctx.moveTo(sx, sy);
                ctx.lineTo(sx + dx, sy + dy);
                ctx.stroke();
            }
            ctx.save();
            ctx.setLineDash([]);
            ctx.globalAlpha = 0.45;
            ctx.beginPath();
            ctx.moveTo(x2, y2);
            ctx.lineTo(x3, y3);
            ctx.stroke();
            ctx.restore();
            if (!this._hovered) return;
            dot(scope, x1, y1);
            dot(scope, x2, y2);
            dot(scope, x3, y3);
        });
    }
}
class SchiffPitchforkPaneView extends ThreePointDrawingPaneView {
    declare _source: SchiffPitchfork;
    renderer(): DrawingPaneRenderer {
        return new SchiffPitchforkRenderer(this._p1, this._p2, this._p3,
            this._source._options, this._source.hovered);
    }
}
export class SchiffPitchfork extends ThreePointDrawing {
    _type = 'SchiffPitchfork';
    declare _options: ExtraToolOptions;
    constructor(p1: Point, p2: Point, p3: Point, options?: Partial<ExtraToolOptions>) {
        super(p1, p2, p3, options);
        this._paneViews = [new SchiffPitchforkPaneView(this)] as never;
    }
}

class PitchforkVariantRenderer extends ThreePointDrawingPaneRenderer {
    declare _options: ExtraToolOptions;
    constructor(p1: ViewPoint, p2: ViewPoint, p3: ViewPoint,
                options: ExtraToolOptions, hovered: boolean,
                private readonly mode: 'modified' | 'inside') {
        super(p1, p2, p3, options, hovered);
    }
    draw(target: CanvasRenderingTarget2D): void {
        target.useBitmapCoordinateSpace((scope) => {
            const scaled = this._scaled(scope);
            if (!scaled) return;
            const { x1, y1, x2, y2, x3, y3 } = scaled;
            let origin = { x: x1, y: y1 };
            const mid = { x: (x2 + x3) / 2, y: (y2 + y3) / 2 };
            if (this.mode === 'modified') {
                origin = { x: (x1 + x2) / 2, y: (y1 + y2) / 2 };
            } else {
                origin = { x: (x1 + mid.x) / 2, y: (y1 + mid.y) / 2 };
            }
            const dx = mid.x - origin.x, dy = mid.y - origin.y;
            const ctx = scope.context;
            lineStyle(ctx, this._options);
            const starts: Array<[number, number]> = [
                [origin.x, origin.y], [x2, y2], [x3, y3]];
            const ext = Number((this._options as any).extension ?? 4);
            for (const [sx, sy] of starts) {
                ctx.beginPath();
                ctx.moveTo(sx, sy);
                ctx.lineTo(sx + dx * ext, sy + dy * ext);
                ctx.stroke();
            }
            ctx.save();
            ctx.globalAlpha = 0.4;
            ctx.setLineDash([]);
            ctx.beginPath();
            ctx.moveTo(x2, y2);
            ctx.lineTo(x3, y3);
            ctx.stroke();
            ctx.restore();
            if (!this._hovered) return;
            for (const [sx, sy] of [[x1, y1], [x2, y2], [x3, y3]]) {
                this._drawHandleRing(scope, sx, sy);
            }
        });
    }
}
class PitchforkVariantPaneView extends ThreePointDrawingPaneView {
    declare _source: PitchforkVariant;
    constructor(source: PitchforkVariant) {
        super(source);
    }
    renderer(): DrawingPaneRenderer {
        return new PitchforkVariantRenderer(this._p1, this._p2, this._p3,
            this._source._options, this._source.hovered, this._source.mode);
    }
}
export abstract class PitchforkVariant extends ThreePointDrawing {
    abstract mode: 'modified' | 'inside';
    declare _options: ExtraToolOptions;
    constructor(p1: Point, p2: Point, p3: Point,
                options?: Partial<ExtraToolOptions>) {
        super(p1, p2, p3, options);
        this._paneViews = [new PitchforkVariantPaneView(this)] as never;
    }
}
export class ModifiedSchiffPitchfork extends PitchforkVariant {
    _type = 'ModifiedSchiffPitchfork';
    mode: 'modified' = 'modified';
}
export class InsidePitchfork extends PitchforkVariant {
    _type = 'InsidePitchfork';
    mode: 'inside' = 'inside';
}

class RotatedRectangleRenderer extends ThreePointDrawingPaneRenderer {
    declare _options: ExtraToolOptions;
    draw(target: CanvasRenderingTarget2D): void {
        target.useBitmapCoordinateSpace((scope) => {
            const scaled = this._scaled(scope);
            if (!scaled) return;
            const { x1, y1, x2, y2, x3, y3 } = scaled;
            const dx = x2 - x1;
            const dy = y2 - y1;
            const length = Math.hypot(dx, dy) || 1;
            const width = ((x3 - x1) * -dy + (y3 - y1) * dx) / length;
            const ox = -dy / length * width;
            const oy = dx / length * width;
            const ctx = scope.context;
            const pts = [
                [x1, y1], [x2, y2], [x2 + ox, y2 + oy], [x1 + ox, y1 + oy],
            ] as Array<[number, number]>;
            ctx.beginPath();
            ctx.moveTo(pts[0][0], pts[0][1]);
            for (let i = 1; i < pts.length; i += 1) ctx.lineTo(pts[i][0], pts[i][1]);
            ctx.closePath();
            if (this._options.fillEnabled !== false) {
                ctx.save();
                if (this._options.fillOpacity !== undefined) {
                    ctx.globalAlpha = Math.max(0, Math.min(1,
                        Number(this._options.fillOpacity)));
                }
                ctx.fillStyle = this._options.fillColor || 'rgba(41,98,255,.12)';
                ctx.fill();
                ctx.restore();
            }
            lineStyle(ctx, this._options);
            ctx.stroke();
            if (this._options.text) {
                const xs = pts.map((p) => p[0]);
                const ys = pts.map((p) => p[1]);
                this._drawShapeText(scope, Math.min(...xs), Math.max(...xs),
                    Math.min(...ys), Math.max(...ys),
                    String(this._options.text));
            }
            if (!this._hovered) return;
            for (const [cx, cy] of pts) {
                this._drawHandleRing(scope, cx, cy);
            }
            const centerX = pts.reduce((sum, p) => sum + p[0], 0) / pts.length;
            const centerY = pts.reduce((sum, p) => sum + p[1], 0) / pts.length;
            this._drawEdgeHandleSquare(scope, centerX, centerY);
            for (let i = 0; i < pts.length; i += 1) {
                const a = pts[i], b = pts[(i + 1) % pts.length];
                this._drawEdgeHandleSquare(scope, (a[0] + b[0]) / 2,
                    (a[1] + b[1]) / 2);
            }
        });
    }
}
class RotatedRectanglePaneView extends ThreePointDrawingPaneView {
    declare _source: RotatedRectangle;
    renderer(): DrawingPaneRenderer {
        return new RotatedRectangleRenderer(this._p1, this._p2, this._p3,
            this._source._options, this._source.hovered);
    }
}
export class RotatedRectangle extends ThreePointDrawing {
    _type = 'RotatedRectangle';
    declare _options: ExtraToolOptions;
    private _dragDerived: 'c2' | 'c3' | null = null;

    constructor(p1: Point, p2: Point, p3: Point, options?: Partial<ExtraToolOptions>) {
        super(p1, p2, p3, options);
        this._options = { ...this._options,
            fillColor: 'rgba(41,98,255,.12)', fillEnabled: true,
            ...options } as ExtraToolOptions;
        this._paneViews = [new RotatedRectanglePaneView(this)] as never;
    }

    private _rectGeometry(): {
        c2: { x: number; y: number }; c3: { x: number; y: number };
        center: { x: number; y: number };
    } | null {
        const views = this._paneViews[0] as any;
        const a = views?._p1, b = views?._p2, c = views?._p3;
        if (!a || !b || !c || a.x === null || a.y === null
                || b.x === null || b.y === null
                || c.x === null || c.y === null) return null;
        const x1 = Number(a.x), y1 = Number(a.y);
        const x2 = Number(b.x), y2 = Number(b.y);
        const x3 = Number(c.x), y3 = Number(c.y);
        const dx = x2 - x1, dy = y2 - y1;
        const len = Math.hypot(dx, dy) || 1;
        const width = ((x3 - x1) * -dy + (y3 - y1) * dx) / len;
        const ox = -dy / len * width, oy = dx / len * width;
        return {
            c2: { x: x2 + ox, y: y2 + oy },
            c3: { x: x1 + ox, y: y1 + oy },
            center: { x: (x1 + x2 + ox) / 2, y: (y1 + y2 + oy) / 2 },
        };
    }

    _hoverCursorAt(param: MouseEventParams): string | null {
        if (!param?.point) return null;
        const g = this._rectGeometry();
        if (!g) return 'pointer';
        const x = Number(param.point.x), y = Number(param.point.y);
        if (Math.hypot(x - g.c2.x, y - g.c2.y) < 12
                || Math.hypot(x - g.c3.x, y - g.c3.y) < 12) {
            return 'crosshair';
        }
        if (Math.hypot(x - g.center.x, y - g.center.y) < 12) return 'move';
        return 'pointer';
    }

    _moveToState(state: InteractionState) {
        if (state === InteractionState.NONE
                || state === InteractionState.HOVERING) {
            this._dragDerived = null;
        }
        super._moveToState(state);
    }

    protected _mouseIsOverDrawing(param: MouseEventParams,
                                  tolerance = 5): boolean {
        if (!param.point) return false;
        const g = this._rectGeometry();
        const views = this._paneViews[0] as any;
        const a = views?._p1, b = views?._p2, c = views?._p3;
        const pts: Array<{ x: number; y: number }> = [];
        for (const p of [a, b, c]) {
            if (p && p.x !== null && p.y !== null) {
                pts.push({ x: Number(p.x), y: Number(p.y) });
            }
        }
        if (!g || pts.length < 2) return false;
        const polygon = [pts[0], pts[1], g.c2, g.c3];
        return pointNearPolygon(param.point, polygon, tolerance + 2);
    }

    private _pixelPoint(x: number, y: number): Point | null {
        try {
            const ts = this.chart.timeScale();
            const logical = ts.coordinateToLogical(x);
            if (logical === null || logical === undefined) return null;
            return Drawing._eventToPoint({
                point: { x, y }, logical,
            } as unknown as MouseEventParams, this.series);
        } catch { return null; }
    }

    protected _onMouseDown() {
        const hover = this._latestHoverPoint;
        const g = this._rectGeometry();
        if (hover && g) {
            const x = Number(hover.x), y = Number(hover.y);
            const tolerance = 12;
            if (Math.hypot(x - g.c3.x, y - g.c3.y) < tolerance) {
                this._dragDerived = 'c3';
                this._moveToState(InteractionState.DRAGGING);
                return;
            }
            if (Math.hypot(x - g.c2.x, y - g.c2.y) < tolerance) {
                this._dragDerived = 'c2';
                this._moveToState(InteractionState.DRAGGING);
                return;
            }
        }
        this._dragDerived = null;
        super._onMouseDown();
    }

    _onDrag(diff: { logical: number; price: number }) {
        if (this._state === InteractionState.DRAGGING && this._dragDerived) {
            const hover = this._latestHoverPoint;
            const views = this._paneViews[0] as any;
            const a = views?._p1, b = views?._p2;
            if (hover && a && b && a.x !== null && a.y !== null
                    && b.x !== null && b.y !== null) {
                const hx = Number(hover.x), hy = Number(hover.y);
                const x1 = Number(a.x), y1 = Number(a.y);
                let px = hx, py = hy;
                if (this._dragDerived === 'c2') {
                    px = x1 + (hx - Number(b.x));
                    py = y1 + (hy - Number(b.y));
                }
                const point = this._pixelPoint(px, py);
                if (point) {
                    this.p3 && (this.points[2] = point);
                    this.requestUpdate();
                    this.notifyChange();
                    return;
                }
            }
            void diff;
            return;
        }
        super._onDrag(diff);
    }
}

class ArcRenderer extends ThreePointDrawingPaneRenderer {
    declare _options: ExtraToolOptions;
    draw(target: CanvasRenderingTarget2D): void {
        target.useBitmapCoordinateSpace((scope) => {
            const scaled = this._scaled(scope);
            if (!scaled) return;
            const { x1, y1, x2, y2, x3, y3 } = scaled;
            const ctx = scope.context;
            lineStyle(ctx, this._options);
            ctx.beginPath();
            ctx.moveTo(x1, y1);
            const steps = 32;
            for (let i = 1; i <= steps; i += 1) {
                const t = i / steps;
                const inv = 1 - t;
                const x = inv * inv * x1 + 2 * inv * t * x2 + t * t * x3;
                const y = inv * inv * y1 + 2 * inv * t * y2 + t * t * y3;
                ctx.lineTo(x, y);
            }
            ctx.stroke();
            if (!this._hovered) return;
            dot(scope, x1, y1);
            dot(scope, x2, y2);
            dot(scope, x3, y3);
        });
    }
}
class ArcPaneView extends ThreePointDrawingPaneView {
    declare _source: ExtraArc;
    renderer(): DrawingPaneRenderer {
        return new ArcRenderer(this._p1, this._p2, this._p3,
            this._source._options, this._source.hovered);
    }
}
export class ExtraArc extends ThreePointDrawing {
    _type = 'Arc';
    declare _options: ExtraToolOptions;
    constructor(p1: Point, p2: Point, p3: Point, options?: Partial<ExtraToolOptions>) {
        super(p1, p2, p3, options);
        this._paneViews = [new ArcPaneView(this)] as never;
    }
}

// ====================================================================
// 2) 单点工具基类：Anchored VWAP / Arrow Marker
// ====================================================================

export abstract class OnePointDrawing extends Drawing {
    public static requiredPoints = 1;
    _point: Point;
    protected _hovered = false;
    protected _startDragPoint: Point | null = null;
    declare _paneViews: OnePointDrawingPaneView[];
    declare _options: ExtraToolOptions;

    constructor(point: Point, options?: Partial<ExtraToolOptions>) {
        super(options);
        this._point = point;
        this._options = { ...this._options, ...options } as ExtraToolOptions;
    }
    get points(): Point[] { return [this._point]; }
    get hovered(): boolean { return this._hovered || this._selected; }
    public updatePoints(...points: (Point | null)[]) {
        if (points[0]) this._point = points[0];
        this.requestUpdate();
    }
    _moveToState(state: InteractionState) {
        switch (state) {
            case InteractionState.NONE:
                document.body.style.cursor = 'default';
                this._hovered = false;
                this.requestUpdate();
                this._unsubscribe('mousedown', this._handleMouseDownInteraction);
                break;
            case InteractionState.HOVERING:
                document.body.style.cursor = 'pointer';
                this._hovered = true;
                this.requestUpdate();
                this._subscribe('mousedown', this._handleMouseDownInteraction);
                this._unsubscribe('mouseup', this._handleMouseUpInteraction);
                this.chart.applyOptions({ handleScroll: true });
                break;
            case InteractionState.DRAGGING:
                document.body.style.cursor = 'grabbing';
                this._subscribe('mouseup', this._handleMouseUpInteraction);
                this.chart.applyOptions({ handleScroll: false });
                break;
        }
        this._state = state;
    }
    _onDrag(diff: DiffPoint) {
        if (this._state !== InteractionState.DRAGGING) return;
        this._addDiffToPoint(this._point, diff.logical, diff.price);
        this.requestUpdate();
    }
    protected _onMouseDown() {
        this._startDragPoint = null;
        this._moveToState(InteractionState.DRAGGING);
    }
    protected _mouseIsOverDrawing(param: MouseEventParams, tolerance = 10) {
        if (!param.point) return false;
        const view = this._paneViews[0];
        if (view._point.x === null || view._point.y === null) return false;
        return Math.abs(param.point.x - view._point.x) <= tolerance
            && Math.abs(param.point.y - view._point.y) <= tolerance;
    }
}

export abstract class OnePointDrawingPaneView extends DrawingPaneView {
    _point: ViewPoint = { x: null, y: null };
    declare _source: OnePointDrawing;
    constructor(source: OnePointDrawing) {
        super(source);
        this._source = source;
    }
    update(): void {
        const p = this._source._point;
        if (!p) return;
        const ts = this._source.chart.timeScale();
        this._point.x = (p.time
            ? ts.timeToCoordinate(p.time)
            : ts.logicalToCoordinate(p.logical)) as unknown as Coordinate;
        this._point.y = this._source.series.priceToCoordinate(p.price) as unknown as Coordinate;
    }
    abstract renderer(): DrawingPaneRenderer;
}

abstract class OnePointDrawingPaneRenderer extends DrawingPaneRenderer {
    declare _options: ExtraToolOptions;
    protected _point: ViewPoint;
    protected _hovered: boolean;
    constructor(point: ViewPoint, options: ExtraToolOptions, hovered: boolean) {
        super(options);
        this._options = options;
        this._point = point;
        this._hovered = hovered;
    }
    protected scaled(scope: BitmapCoordinatesRenderingScope): {
        x: number | null; y: number | null } {
        if (this._point.x === null || this._point.y === null) {
            return { x: null, y: null };
        }
        return { x: this._point.x * scope.horizontalPixelRatio,
            y: this._point.y * scope.verticalPixelRatio };
    }
    abstract draw(target: CanvasRenderingTarget2D): void;
}

class ArrowMarkerRenderer extends OnePointDrawingPaneRenderer {
    declare _options: ExtraToolOptions;
    draw(target: CanvasRenderingTarget2D): void {
        target.useBitmapCoordinateSpace((scope) => {
            const { x, y } = this.scaled(scope);
            if (x === null || y === null) return;
            const ctx = scope.context;
            const h = scope.horizontalPixelRatio;
            const v = scope.verticalPixelRatio;
            const tipY = y;
            const baseY = y + 16 * v;
            ctx.save();
            ctx.strokeStyle = this._options.lineColor || '#1E80F0';
            ctx.fillStyle = this._options.lineColor || '#1E80F0';
            ctx.lineWidth = Math.max(1, this._options.width || 2) * h;
            ctx.setLineDash([]);
            ctx.beginPath();
            ctx.moveTo(x, baseY);
            ctx.lineTo(x, tipY);
            ctx.stroke();
            ctx.beginPath();
            ctx.moveTo(x, tipY);
            ctx.lineTo(x - 5 * h, tipY + 7 * v);
            ctx.lineTo(x + 5 * h, tipY + 7 * v);
            ctx.closePath();
            ctx.fill();
            ctx.restore();
            if (this._options.text) {
                labelBox(scope, String(this._options.text), x + 8 * h, y,
                    this._options, 'left');
            }
            if (this._hovered) dot(scope, x, y);
        });
    }
}

class ArrowMarkerPaneView extends OnePointDrawingPaneView {
    declare _source: ArrowMarker;
    renderer(): DrawingPaneRenderer {
        return new ArrowMarkerRenderer(this._point, this._source._options,
            this._source.hovered);
    }
}
export class ArrowMarker extends OnePointDrawing {
    _type = 'ArrowMarker';
    declare _options: ExtraToolOptions;
    constructor(point: Point, options?: Partial<ExtraToolOptions>) {
        super(point, options);
        this._options = { ...this._options, textColor: '#f0f2f5',
            backgroundColor: 'rgba(20,24,31,.85)', fontSize: 11,
            ...options } as ExtraToolOptions;
        this._paneViews = [new ArrowMarkerPaneView(this)] as never;
    }
}

// ====================================================================
// 3b) Talyx 注解类画笔：Text / Note / Callout / Comment / Price Label ✓
// ====================================================================

function drawRichAnnotation(scope: BitmapCoordinatesRenderingScope,
    text: string, x: number, y: number, options: ExtraToolOptions): void {
    const ctx = scope.context;
    const h = scope.horizontalPixelRatio;
    const v = scope.verticalPixelRatio;
    const colors = resolveLabelColors(options);
    const align = String(options.textAlign || 'left');
    const maxWidth = Number(options.maxWidth) > 0
        ? Number(options.maxWidth) * h : 0;
    const fontSize = Math.round((Number(options.fontSize) || 11) * v);
    const lineHeight = fontSize + 3 * v;
    const pad = 5 * h;
    // Item 8：动态变量 / 链接 / 图标 / 表格文字
    let sourceText = expandDynamicText(String(text ?? ''));
    sourceText = parseLinkText(sourceText).plain;
    const iconInfo = parseIconPrefix(sourceText);
    if (iconInfo.icon) sourceText = `${iconInfo.icon} ${iconInfo.text}`;
    const table = parseTableText(sourceText);
    if (table) {
        sourceText = table.rows.map((row, index) => {
            const cells = row.join(' | ');
            return index === 0 ? cells : cells;
        }).join('\n');
    }
    const rawLines = parseRichText(sourceText);
    const wrapLines: RichRun[][] = [];
    for (const line of rawLines) {
        const runs: RichRun[] = line.runs.length ? line.runs : [{ text: '' }];
        if (!maxWidth) { wrapLines.push(runs); continue; }
        let current: RichRun[] = [];
        let width = 0;
        for (const run of runs) {
            ctx.font = `${run.italic ? 'italic ' : ''}${run.bold ? '600 ' : 'normal '}${fontSize}px sans-serif`;
            for (const ch of Array.from(run.text || '')) {
                const w = ctx.measureText(ch).width;
                if (width + w > maxWidth && current.length) {
                    wrapLines.push(current); current = []; width = 0;
                }
                const last = current[current.length - 1];
                if (last && last.color === run.color && last.bold === run.bold
                        && last.italic === run.italic
                        && last.underline === run.underline) {
                    last.text += ch;
                } else current.push({ ...run, text: ch });
                width += w;
            }
        }
        wrapLines.push(current.length ? current : [{ text: '' }]);
    }
    const widths: number[] = [];
    let maxLineWidth = 0;
    for (const runs of wrapLines) {
        let sum = 0;
        for (const run of runs) {
            ctx.font = `${run.italic ? 'italic ' : ''}${run.bold ? '600 ' : 'normal '}${fontSize}px sans-serif`;
            sum += ctx.measureText(run.text).width;
        }
        widths.push(sum); maxLineWidth = Math.max(maxLineWidth, sum);
    }
    const totalHeight = wrapLines.length * lineHeight + 4 * v;
    let boxLeft = x + 4 * h;
    if (align === 'center') boxLeft = x - maxLineWidth / 2 - pad;
    else if (align === 'right') boxLeft = x - maxLineWidth - pad * 2;
    let boxTop = y - totalHeight / 2;
    if (options.avoidOverlaps) {
        const placed = registerLabelRect({ x: boxLeft - pad,
            y: boxTop, width: maxLineWidth + pad * 2, height: totalHeight });
        boxLeft = placed.x + pad;
        boxTop = placed.y;
    }
    const radius = Math.max(0, Number(options.borderRadius) || 0) * h;
    ctx.save();
    if (options.shadow) {
        ctx.shadowColor = 'rgba(0,0,0,.45)';
        ctx.shadowBlur = 8 * h;
        ctx.shadowOffsetY = 3 * v;
    }
    ctx.fillStyle = colors.backgroundColor;
    ctx.beginPath();
    if (typeof ctx.roundRect === 'function') {
        ctx.roundRect(boxLeft, boxTop, maxLineWidth + pad * 2,
            totalHeight, radius);
    } else {
        ctx.rect(boxLeft, boxTop, maxLineWidth + pad * 2, totalHeight);
    }
    ctx.fill();
    if (colors.autoBackground) {
        ctx.strokeStyle = colors.borderColor;
        ctx.lineWidth = Math.max(1, h * 0.75);
        ctx.stroke();
    }
    ctx.restore();
    let rowY = boxTop + 2 * v + lineHeight / 2;
    for (let i = 0; i < wrapLines.length; i += 1) {
        let cursorX = align === 'center'
            ? boxLeft + pad + (maxLineWidth - widths[i]) / 2
            : (align === 'right'
                ? boxLeft + pad + maxLineWidth - widths[i]
                : boxLeft + pad);
        for (const run of wrapLines[i]) {
            ctx.font = `${run.italic ? 'italic ' : ''}${run.bold ? '600 ' : 'normal '}${fontSize}px sans-serif`;
            const runColor = run.color
                ? resolveContrastText(run.color, colors.backgroundColor,
                    colors.textColor)
                : colors.textColor;
            ctx.fillStyle = runColor;
            ctx.textBaseline = 'middle';
            ctx.textAlign = 'left';
            ctx.fillText(run.text, cursorX, rowY);
            const width = ctx.measureText(run.text).width;
            if (run.underline) {
                ctx.strokeStyle = runColor;
                ctx.lineWidth = Math.max(1, h);
                ctx.beginPath();
                ctx.moveTo(cursorX, rowY + fontSize * 0.45);
                ctx.lineTo(cursorX + width, rowY + fontSize * 0.45);
                ctx.stroke();
            }
            cursorX += width;
        }
        rowY += lineHeight;
    }
}

class TextAnnotationRenderer extends OnePointDrawingPaneRenderer {
    declare _options: ExtraToolOptions;
    private readonly kind: string;
    private readonly price: number;
    constructor(point: ViewPoint, options: ExtraToolOptions,
                hovered: boolean, kind: string, price: number) {
        super(point, options, hovered);
        this._options = options;
        this.kind = kind;
        this.price = price;
    }
    draw(target: CanvasRenderingTarget2D): void {
        target.useBitmapCoordinateSpace((scope) => {
            const { x, y } = this.scaled(scope);
            if (x === null || y === null) return;
            const ctx = scope.context;
            const h = scope.horizontalPixelRatio;
            const v = scope.verticalPixelRatio;
            ctx.save();
            if (this.kind === 'price') {
                const text = String(this._options.text
                    || compact(this.price));
                ctx.strokeStyle = this._options.lineColor || '#1E80F0';
                ctx.lineWidth = Math.max(1, this._options.width || 1) * h;
                ctx.setLineDash([]);
                ctx.beginPath();
                ctx.moveTo(x - 18 * h, y);
                ctx.lineTo(x, y);
                ctx.stroke();
                labelBox(scope, text, x, y, this._options, 'left');
            } else {
                const fallback = this.kind === 'note' ? ct('笔记')
                    : (this.kind === 'comment' ? ct('评论') : ct('文本'));
                const text = String(this._options.text || fallback);
                if (this.kind === 'note') {
                    ctx.fillStyle = 'rgba(245,166,35,.22)';
                    ctx.fillRect(x - 4 * h, y - 12 * v, 3 * h, 24 * v);
                }
                drawRichAnnotation(scope, text, x, y, this._options);
            }
            ctx.restore();
            if (this._hovered) dot(scope, x, y);
        });
    }
}

class TextAnnotationPaneView extends OnePointDrawingPaneView {
    declare _source: TextAnnotationBase;
    renderer(): DrawingPaneRenderer {
        return new TextAnnotationRenderer(this._point, this._source._options,
            this._source.hovered, this._source.annotationKind,
            finite(this._source._point?.price));
    }
}

abstract class TextAnnotationBase extends OnePointDrawing {
    declare _options: ExtraToolOptions;
    abstract annotationKind: string;
    protected _mouseIsOverDrawing(param: MouseEventParams,
                                  tolerance = 10): boolean {
        if (super._mouseIsOverDrawing(param, tolerance)) return true;
        if (!param?.point) return false;
        const view = this._paneViews[0];
        if (!view || view._point.x === null || view._point.y === null) {
            return false;
        }
        const px = Number(view._point.x), py = Number(view._point.y);
        const raw = String(this._options.text || '').split('\n');
        const fs = Number(this._options.fontSize) || 12;
        const maxLen = Math.max(2, ...raw.map((line) => line.length));
        const width = Math.max(40, maxLen * fs * 0.68) + 18;
        const height = Math.max(1, raw.length) * (fs + 3) + 10;
        const left = px - tolerance;
        const right = px + width + tolerance;
        const top = py - height / 2 - tolerance;
        const bottom = py + height / 2 + tolerance;
        return param.point.x >= left && param.point.x <= right
            && param.point.y >= top && param.point.y <= bottom;
    }
    constructor(point: Point, options: Partial<ExtraToolOptions> | undefined,
                defaults: Partial<ExtraToolOptions>) {
        super(point, options);
        this._options = { ...this._options, ...defaults,
            ...options } as ExtraToolOptions;
        this._paneViews = [new TextAnnotationPaneView(this)] as never;
    }
}

export class TextDrawing extends TextAnnotationBase {
    _type = 'TextDrawing';
    annotationKind = 'text';
    constructor(point: Point, options?: Partial<ExtraToolOptions>) {
        super(point, options, { text: ct('文本'), textColor: '#f0f2f5',
            backgroundColor: 'rgba(20,24,31,.85)', fontSize: 12 });
    }
}

export class NoteDrawing extends TextAnnotationBase {
    _type = 'NoteDrawing';
    annotationKind = 'note';
    constructor(point: Point, options?: Partial<ExtraToolOptions>) {
        super(point, options, { text: ct('笔记'), textColor: '#f0f2f5',
            backgroundColor: 'rgba(38,42,52,.95)', fontSize: 12 });
    }
}

export class CommentDrawing extends TextAnnotationBase {
    _type = 'CommentDrawing';
    annotationKind = 'comment';
    constructor(point: Point, options?: Partial<ExtraToolOptions>) {
        super(point, options, { text: ct('评论'), textColor: '#f0f2f5',
            backgroundColor: 'rgba(38,42,52,.92)', fontSize: 12 });
    }
}

export class PriceLabelDrawing extends TextAnnotationBase {
    _type = 'PriceLabelDrawing';
    annotationKind = 'price';
    constructor(point: Point, options?: Partial<ExtraToolOptions>) {
        super(point, options, { text: '', textColor: '#f0f2f5',
            backgroundColor: 'rgba(30,128,240,.88)', fontSize: 11,
            lineColor: '#1E80F0' });
    }
}

class CalloutRenderer extends TwoPointDrawingPaneRenderer {
    declare _options: ExtraToolOptions;
    draw(target: CanvasRenderingTarget2D): void {
        target.useBitmapCoordinateSpace((scope) => {
            const scaled = this._getScaledCoordinates(scope);
            if (!scaled) return;
            const { x1, y1, x2, y2 } = scaled;
            const ctx = scope.context;
            const h = scope.horizontalPixelRatio;
            ctx.save();
            ctx.strokeStyle = this._options.lineColor || '#1E80F0';
            ctx.lineWidth = Math.max(1, this._options.width || 2) * h;
            ctx.setLineDash([]);
            ctx.beginPath();
            ctx.moveTo(x1, y1);
            ctx.lineTo(x2, y2);
            ctx.stroke();
            const angle = Math.atan2(y1 - y2, x1 - x2);
            const size = 8 * h;
            ctx.fillStyle = this._options.lineColor || '#1E80F0';
            ctx.beginPath();
            ctx.moveTo(x1, y1);
            ctx.lineTo(x1 - size * Math.cos(angle - 0.45),
                y1 - size * Math.sin(angle - 0.45));
            ctx.lineTo(x1 - size * Math.cos(angle + 0.45),
                y1 - size * Math.sin(angle + 0.45));
            ctx.closePath();
            ctx.fill();
            ctx.restore();
            const calloutText = String(this._options.text || ct('标注'));
            if (this._options.autoRotate) {
                const angle = labelRotationAngle({ x: x1, y: y1 },
                    { x: x2, y: y2 });
                ctx.save();
                ctx.translate(x2, y2);
                ctx.rotate(angle * Math.PI / 180);
                labelBox(scope, calloutText, 0, -8 * scope.verticalPixelRatio,
                    this._options, 'left');
                ctx.restore();
            } else {
                labelBox(scope, calloutText, x2,
                    y2 - 8 * scope.verticalPixelRatio,
                    this._options, 'left');
            }
            if (!this._hovered) return;
            dot(scope, x1, y1);
            dot(scope, x2, y2);
        });
    }
}
class CalloutPaneView extends TwoPointDrawingPaneView {
    renderer(): DrawingPaneRenderer {
        return new CalloutRenderer(this._p1, this._p2,
            (this._source as CalloutDrawing)._options,
            (this._source as CalloutDrawing).hovered);
    }
}
export class CalloutDrawing extends SimpleTwoPointDrawing {
    _type = 'CalloutDrawing';
    declare _options: ExtraToolOptions;
    constructor(p1: Point, p2: Point, options?: Partial<ExtraToolOptions>) {
        super(p1, p2, options);
        this._options = { ...this._options, text: ct('标注'),
            textColor: '#f0f2f5', backgroundColor: 'rgba(20,24,31,.88)',
            fontSize: 12, ...options } as ExtraToolOptions;
        this._paneViews = [new CalloutPaneView(this)];
    }
}

// ====================================================================
// 3) Anchored VWAP：单点锚定，累计从锚点到最新一根的成交量加权均价
// ====================================================================

interface VwapPoint {
    index: number;
    value: number | null;
    upper?: number | null;
    lower?: number | null;
}

export function buildAnchoredVwap(
    bars: BarRow[], anchorIndex: number, bandMultiplier = 0,
): VwapPoint[] {
    const out: VwapPoint[] = [];
    let volumeSum = 0;
    let weightedSum = 0;
    let weightedSqSum = 0;
    const mult = Math.max(0, finite(bandMultiplier, 0));
    const start = Math.max(0, Math.min(anchorIndex, Math.max(0, bars.length - 1)));
    for (let i = start; i < bars.length; i += 1) {
        const bar = bars[i];
        const volume = Math.max(0, finite(bar.volume));
        const typical = (bar.high + bar.low + bar.close) / 3;
        volumeSum += volume;
        weightedSum += typical * volume;
        weightedSqSum += typical * typical * volume;
        const value = volumeSum > 0 ? weightedSum / volumeSum : null;
        const point: VwapPoint = { index: i, value };
        if (mult > 0 && value !== null) {
            const variance = Math.max(0,
                weightedSqSum / volumeSum - value * value);
            const std = Math.sqrt(variance);
            point.upper = value + std * mult;
            point.lower = value - std * mult;
        }
        out.push(point);
    }
    return out;
}

class AnchoredVwapRenderer extends OnePointDrawingPaneRenderer {
    declare _options: ExtraToolOptions;
    private readonly curve: Array<{ x: number; y: number }>;
    private readonly upper: Array<{ x: number; y: number }>;
    private readonly lower: Array<{ x: number; y: number }>;
    private readonly label: string;
    constructor(point: ViewPoint, options: ExtraToolOptions, hovered: boolean,
                curve: Array<{ x: number; y: number }>, label: string,
                upper: Array<{ x: number; y: number }> = [],
                lower: Array<{ x: number; y: number }> = []) {
        super(point, options, hovered);
        this.curve = curve;
        this.upper = upper;
        this.lower = lower;
        this.label = label;
    }
    draw(target: CanvasRenderingTarget2D): void {
        target.useBitmapCoordinateSpace((scope) => {
            const ctx = scope.context;
            const h = scope.horizontalPixelRatio;
            const v = scope.verticalPixelRatio;
            if (this.upper.length >= 2 && this.lower.length >= 2
                    && this.upper.length === this.lower.length) {
                ctx.save();
                const bandColor = this._options.bandColor
                    || 'rgba(30,128,240,.18)';
                const needsAlpha = /^#([0-9a-f]{6})$/i.test(bandColor);
                if (needsAlpha) ctx.globalAlpha = 0.18;
                ctx.fillStyle = bandColor;
                ctx.beginPath();
                ctx.moveTo(this.upper[0].x * h, this.upper[0].y * v);
                for (let i = 1; i < this.upper.length; i += 1) {
                    ctx.lineTo(this.upper[i].x * h, this.upper[i].y * v);
                }
                for (let i = this.lower.length - 1; i >= 0; i -= 1) {
                    ctx.lineTo(this.lower[i].x * h, this.lower[i].y * v);
                }
                ctx.closePath();
                ctx.fill();
                ctx.globalAlpha = 1;
                ctx.strokeStyle = bandColor;
                ctx.lineWidth = 1 * h;
                ctx.setLineDash([4 * h, 4 * h]);
                for (const line of [this.upper, this.lower]) {
                    ctx.beginPath();
                    ctx.moveTo(line[0].x * h, line[0].y * v);
                    for (let i = 1; i < line.length; i += 1) {
                        ctx.lineTo(line[i].x * h, line[i].y * v);
                    }
                    ctx.stroke();
                }
                ctx.restore();
            }
            if (this.curve.length >= 2) {
                ctx.save();
                lineStyle(ctx, this._options);
                ctx.beginPath();
                ctx.moveTo(this.curve[0].x * h, this.curve[0].y * v);
                for (let i = 1; i < this.curve.length; i += 1) {
                    ctx.lineTo(this.curve[i].x * h, this.curve[i].y * v);
                }
                ctx.stroke();
                ctx.restore();
                const tail = this.curve[this.curve.length - 1];
                labelBox(scope, this.label, tail.x * h, tail.y * v - 10 * v,
                    this._options, 'right');
            }
            const { x, y } = this.scaled(scope);
            if (x !== null && y !== null) {
                dot(scope, x, y);
                labelBox(scope, ct('锚点'), x, y + 14 * v, this._options, 'center');
            }
        });
    }
}
class AnchoredVwapPaneView extends OnePointDrawingPaneView {
    declare _source: AnchoredVwap;
    private curve: Array<{ x: number; y: number }> = [];
    private upperCurve: Array<{ x: number; y: number }> = [];
    private lowerCurve: Array<{ x: number; y: number }> = [];
    private label = 'AVWAP --';
    private _vwapBars: BarRow[] = [];
    private _vwapAnchor = -1;
    private _vwapPoints: VwapPoint[] = [];
    private _vwapSums: Array<{ v: number; w: number; w2: number }> = [];
    private _bandKey = '';

    private static _sameBar(a: BarRow, b: BarRow): boolean {
        return Number(a.time) === Number(b.time)
            && Number(a.open) === Number(b.open)
            && Number(a.high) === Number(b.high)
            && Number(a.low) === Number(b.low)
            && Number(a.close) === Number(b.close)
            && Number(a.volume) === Number(b.volume);
    }

    private _updatePoints(bars: BarRow[], anchorIndex: number): VwapPoint[] {
        const source = this._source;
        const mult = source._options.showBands
            ? Math.max(0, finite(source._options.bandMultiplier, 2)) : 0;
        const bandKey = source._options.showBands
            ? `on:${mult}` : 'off';
        const prev = this._vwapBars;
        const prevLen = prev.length;
        let start = anchorIndex;
        let same = false;
        if (this._vwapAnchor === anchorIndex && prevLen > 0
                && bars.length >= prevLen && this._bandKey === bandKey) {
            let firstDiff = -1;
            for (let i = 0; i < prevLen; i += 1) {
                if (!AnchoredVwapPaneView._sameBar(prev[i], bars[i])) {
                    firstDiff = i;
                    break;
                }
            }
            if (firstDiff === -1) {
                start = prevLen;
                same = bars.length === prevLen;
            } else if (firstDiff >= anchorIndex) {
                start = Math.max(anchorIndex, firstDiff);
            } else {
                start = anchorIndex;
                this._vwapSums = [];
                this._vwapPoints = [];
            }
        } else {
            this._vwapSums = [];
            this._vwapPoints = [];
        }
        if (!same) {
            const prefixCount = Math.max(0, start - anchorIndex);
            this._vwapPoints.length = Math.min(this._vwapPoints.length,
                prefixCount);
            this._vwapSums.length = Math.min(this._vwapSums.length,
                prefixCount);
            let volumeSum = prefixCount > 0
                ? this._vwapSums[prefixCount - 1].v : 0;
            let weightedSum = prefixCount > 0
                ? this._vwapSums[prefixCount - 1].w : 0;
            let weightedSqSum = prefixCount > 0
                ? this._vwapSums[prefixCount - 1].w2 : 0;
            for (let i = start; i < bars.length; i += 1) {
                const bar = bars[i];
                const volume = Math.max(0, finite(bar.volume));
                const typical = (bar.high + bar.low + bar.close) / 3;
                volumeSum += volume;
                weightedSum += typical * volume;
                weightedSqSum += typical * typical * volume;
                const value = volumeSum > 0 ? weightedSum / volumeSum : null;
                const point: VwapPoint = { index: i, value };
                if (mult > 0 && value !== null) {
                    const variance = Math.max(0,
                        weightedSqSum / volumeSum - value * value);
                    const std = Math.sqrt(variance);
                    point.upper = value + std * mult;
                    point.lower = value - std * mult;
                }
                this._vwapPoints.push(point);
                this._vwapSums.push({
                    v: volumeSum, w: weightedSum, w2: weightedSqSum,
                });
            }
        }
        this._vwapBars = bars.slice();
        this._vwapAnchor = anchorIndex;
        this._bandKey = bandKey;
        return this._vwapPoints;
    }

    update(): void {
        super.update();
        this.curve = [];
        this.upperCurve = [];
        this.lowerCurve = [];
        this.label = 'AVWAP --';
        const source = this._source;
        const bars = collectVolumeProfileBars(
            source.series, source.volumeSeries) as BarRow[];
        if (!bars.length) return;
        const anchor = source._point;
        let anchorIndex = Math.max(0, Math.floor(finite(anchor.logical)));
        const t = pointTime(anchor);
        if (t !== null) {
            const found = bars.findIndex((bar) => bar.time >= t);
            if (found >= 0) anchorIndex = found;
        }
        const points = this._updatePoints(bars, anchorIndex);
        const ts = source.chart.timeScale();
        const series = source.series;
        for (const item of points) {
            if (item.value === null) continue;
            const x = ts.logicalToCoordinate(item.index as never);
            if (x === null) continue;
            const y = series.priceToCoordinate(item.value);
            if (y !== null) this.curve.push({ x, y });
            if (source._options.showBands
                    && item.upper !== undefined && item.upper !== null
                    && item.lower !== undefined && item.lower !== null) {
                const yu = series.priceToCoordinate(item.upper);
                const yl = series.priceToCoordinate(item.lower);
                if (yu !== null) this.upperCurve.push({ x, y: yu });
                if (yl !== null) this.lowerCurve.push({ x, y: yl });
            }
        }
        const latest = points.filter((p) => p.value !== null).slice(-1)[0];
        if (latest?.value != null) {
            this.label = `AVWAP ${compact(latest.value)}`;
            if (source._options.showBands && latest.upper != null
                    && latest.lower != null) {
                this.label += ` ±${finite(source._options.bandMultiplier, 2)}σ`;
            }
        }
    }

    renderer(): DrawingPaneRenderer {
        return new AnchoredVwapRenderer(this._point, this._source._options,
            this._source.hovered, this.curve, this.label,
            this.upperCurve, this.lowerCurve);
    }
}
export class AnchoredVwap extends OnePointDrawing {
    _type = 'AnchoredVwap';
    declare _options: ExtraToolOptions;
    static pricePaneOnly = true;
    constructor(point: Point, options?: Partial<ExtraToolOptions>) {
        super(point, options);
        this._options = { ...this._options, textColor: '#f0f2f5',
            backgroundColor: 'rgba(20,24,31,.85)', fontSize: 11,
            showBands: false, bandMultiplier: 2,
            bandColor: 'rgba(30,128,240,.18)', ...options,
        } as ExtraToolOptions;
        this._paneViews = [new AnchoredVwapPaneView(this)] as never;
    }
}

// ====================================================================
// 4) Regression Trend：两点区间线性回归 + 上下 2σ 通道
// ====================================================================

export interface RegressionChannel {
    from: number; to: number; slope: number; intercept: number;
    sigma: number; pearson: number | null;
}

export type RegressionSource = 'open' | 'high' | 'low' | 'close'
    | 'hl2' | 'hlc3' | 'ohlc4';

export function regressionSourceValue(bar: BarRow,
    source: RegressionSource = 'close'): number {
    switch (source) {
        case 'open': return finite(bar.open);
        case 'high': return finite(bar.high);
        case 'low': return finite(bar.low);
        case 'hl2': return (finite(bar.high) + finite(bar.low)) / 2;
        case 'hlc3': return (finite(bar.high) + finite(bar.low)
            + finite(bar.close)) / 3;
        case 'ohlc4': return (finite(bar.open) + finite(bar.high)
            + finite(bar.low) + finite(bar.close)) / 4;
        default: return finite(bar.close);
    }
}

export function buildRegressionChannel(
    bars: BarRow[], fromIndex: number, toIndex: number,
    source: RegressionSource = 'close',
): RegressionChannel | null {
    if (bars.length < 2) return null;
    const from = Math.max(0, Math.min(Math.min(fromIndex, toIndex), bars.length - 1));
    const to = Math.max(0, Math.min(Math.max(fromIndex, toIndex), bars.length - 1));
    if (to <= from) return null;
    const n = to - from + 1;
    const xMean = (from + to) / 2;
    const values: number[] = [];
    let ySum = 0;
    for (let i = from; i <= to; i += 1) {
        const value = regressionSourceValue(bars[i], source);
        values.push(value);
        ySum += value;
    }
    const yMean = ySum / n;
    let cov = 0;
    let xVar = 0;
    let yVar = 0;
    let offset = 0;
    for (let i = from; i <= to; i += 1) {
        const dx = i - xMean;
        const dy = values[offset] - yMean;
        cov += dx * dy;
        xVar += dx * dx;
        yVar += dy * dy;
        offset += 1;
    }
    const slope = xVar === 0 ? 0 : cov / xVar;
    const intercept = yMean - slope * xMean;
    let residual = 0;
    offset = 0;
    for (let i = from; i <= to; i += 1) {
        const diff = values[offset] - (intercept + slope * i);
        residual += diff * diff;
        offset += 1;
    }
    return {
        from, to, slope, intercept,
        sigma: Math.sqrt(residual / n),
        pearson: xVar === 0 || yVar === 0 ? null
            : cov / Math.sqrt(xVar * yVar),
    };
}

class RegressionTrendRenderer extends TwoPointDrawingPaneRenderer {
    declare _options: ExtraToolOptions;
    private readonly lines: Array<Array<{ x: number; y: number }>>;
    private readonly label: string;
    constructor(p1: ViewPoint, p2: ViewPoint, options: ExtraToolOptions,
                hovered: boolean, lines: Array<Array<{ x: number; y: number }>>,
                label: string) {
        super(p1, p2, options, hovered);
        this._options = options;
        this.lines = lines;
        this.label = label;
    }
    draw(target: CanvasRenderingTarget2D): void {
        target.useBitmapCoordinateSpace((scope) => {
            const ctx = scope.context;
            const h = scope.horizontalPixelRatio;
            const v = scope.verticalPixelRatio;
            const colors = [
                this._options.lineColor || '#1E80F0',
                'rgba(38,166,154,.75)', 'rgba(38,166,154,.75)',
            ];
            this.lines.forEach((points, index) => {
                if (points.length < 2) return;
                ctx.save();
                ctx.lineWidth = Math.max(1, (this._options.width || 2) * h);
                ctx.strokeStyle = colors[index] || colors[0];
                ctx.setLineDash(index === 0 ? [] : [6 * h, 5 * h]);
                ctx.beginPath();
                ctx.moveTo(points[0].x * h, points[0].y * v);
                for (let i = 1; i < points.length; i += 1) {
                    ctx.lineTo(points[i].x * h, points[i].y * v);
                }
                ctx.stroke();
                ctx.restore();
            });
            const base = this.lines[0] || [];
            if (base.length >= 2 && this.label) {
                labelBox(scope, this.label, base[1].x * h,
                    base[1].y * v - 10 * v, this._options, 'right');
            }
            if (!this._hovered) return;
            if (this._p1.x !== null && this._p1.y !== null) {
                dot(scope, this._p1.x * h, this._p1.y * v);
            }
            if (this._p2.x !== null && this._p2.y !== null) {
                dot(scope, this._p2.x * h, this._p2.y * v);
            }
        });
    }
}
class RegressionTrendPaneView extends TwoPointDrawingPaneView {
    declare _source: RegressionTrend;
    private lines: Array<Array<{ x: number; y: number }>> = [];
    private label = '';
    private _cacheKey = '';
    private _cacheResult: RegressionChannel | null = null;

    update(): void {
        super.update();
        this.lines = [];
        this.label = '';
        const source = this._source as RegressionTrend;
        const bars = barsOf(source.series);
        if (!bars.length) return;
        const logical1 = finite(source.p1?.logical);
        const logical2 = finite(source.p2?.logical);
        const fromIndex = Math.min(Math.round(logical1), Math.round(logical2));
        const toIndex = Math.max(Math.round(logical1), Math.round(logical2));
        const opts = source._options as ExtraToolOptions;
        const sourceKind = String(opts.source || 'close') as RegressionSource;
        const firstBar = bars[0];
        const lastBar = bars[bars.length - 1];
        const cacheKey = [
            bars.length, firstBar?.time, lastBar?.time, lastBar?.open,
            lastBar?.high, lastBar?.low, lastBar?.close, fromIndex, toIndex,
            sourceKind,
        ].join('|');
        let result: RegressionChannel | null;
        if (cacheKey === this._cacheKey && this._cacheResult) {
            result = this._cacheResult;
        } else {
            result = buildRegressionChannel(
                bars, fromIndex, toIndex, sourceKind);
            this._cacheKey = cacheKey;
            this._cacheResult = result;
        }
        if (!result) return;
        const ts = source.chart.timeScale();
        const series = source.series;
        let isLog = false;
        try {
            const mode = Number((series as any).priceScale?.()
                ?.options?.()?.mode);
            isLog = mode === 1;
        } catch { /* ignore */ }
        let endIndex = result.to;
        if (opts.extendRight) {
            try {
                const range = (ts as any).getVisibleLogicalRange?.();
                const to = Number(range?.to);
                if (Number.isFinite(to)) endIndex = Math.max(result.to, Math.ceil(to));
                else endIndex = Math.max(result.to, bars.length - 1);
            } catch {
                endIndex = Math.max(result.to, bars.length - 1);
            }
        }
        const line = (offset: number): Array<{ x: number; y: number }> => {
            const points: Array<{ x: number; y: number }> = [];
            for (const index of [result.from, endIndex]) {
                const value = result.intercept + result.slope * index
                    + result.sigma * offset;
                if (isLog && !(value > 0)) continue;
                const x = ts.logicalToCoordinate(index as never);
                const y = series.priceToCoordinate(value);
                if (x === null || y === null) continue;
                points.push({ x, y });
            }
            return points;
        };
        const lines: Array<Array<{ x: number; y: number }>> = [line(0)];
        if (opts.upperEnabled !== false) {
            lines.push(line(finite(opts.upperDeviation, 2)));
        }
        if (opts.lowerEnabled !== false) {
            lines.push(line(-finite(opts.lowerDeviation, 2)));
        }
        this.lines = lines;
        const parts: string[] = [];
        const pearson = result.pearson;
        if (opts.showPearson !== false && pearson !== null) {
            parts.push(`R ${pearson.toFixed(3)}`);
        }
        if (opts.showStats !== false) {
            if (pearson !== null) parts.push(`R² ${(pearson * pearson).toFixed(3)}`);
            parts.push(`σ ${compact(result.sigma)}`);
            parts.push(ct(`斜率 ${compact(result.slope)}`));
        }
        this.label = parts.length ? ct(`回归 ${parts.join(' · ')}`) : ct('回归趋势');
    }
    renderer(): DrawingPaneRenderer {
        return new RegressionTrendRenderer(this._p1, this._p2,
            (this._source as RegressionTrend)._options,
            (this._source as RegressionTrend).hovered,
            this.lines, this.label);
    }
}
export class RegressionTrend extends SimpleTwoPointDrawing {
    _type = 'RegressionTrend';
    declare _options: ExtraToolOptions;
    static pricePaneOnly = true;
    constructor(p1: Point, p2: Point, options?: Partial<ExtraToolOptions>) {
        super(p1, p2, options);
        this._options = { ...this._options, textColor: '#f0f2f5',
            backgroundColor: 'rgba(20,24,31,.85)', fontSize: 11,
            source: 'close', upperDeviation: 2, lowerDeviation: 2,
            upperEnabled: true, lowerEnabled: true, showPearson: true,
            extendRight: false, showStats: true,
            ...options } as ExtraToolOptions;
        this._paneViews = [new RegressionTrendPaneView(this)];
    }
}

// ====================================================================
// 5) 三点仓位 / 预测工具
// ====================================================================

class LongShortPositionRenderer extends ThreePointDrawingPaneRenderer {
    declare _options: ExtraToolOptions;
    private readonly kind: 'long' | 'short';
    private readonly prices: [number, number, number];
    constructor(p1: ViewPoint, p2: ViewPoint, p3: ViewPoint,
                options: ExtraToolOptions, hovered: boolean,
                kind: 'long' | 'short', prices: [number, number, number]) {
        super(p1, p2, p3, options, hovered);
        this._options = options;
        this.kind = kind;
        this.prices = prices;
    }

    private _labelAlign(): CanvasTextAlign {
        const pos = String(this._options.textPosition || 'right');
        return pos === 'left' ? 'left' : (pos === 'center' ? 'center' : 'right');
    }

    private _labelX(left: number, right: number): number {
        const pos = String(this._options.textPosition || 'right');
        if (pos === 'left') return left + 4 * (right >= left ? 1 : 1);
        if (pos === 'center') return (left + right) / 2;
        return right;
    }

    draw(target: CanvasRenderingTarget2D): void {
        target.useBitmapCoordinateSpace((scope) => {
            const scaled = this._scaled(scope);
            if (!scaled) return;
            const { x1, y1, x2, y2, x3, y3 } = scaled;
            const left = Math.min(x1, x2, x3);
            const right = Math.max(x1, x2, x3);
            const width = Math.max(2, right - left);
            const h = scope.horizontalPixelRatio;
            const v = scope.verticalPixelRatio;
            const ctx = scope.context;
            const targetColor = this._options.targetColor
                || this._options.profitLineColor || '#26a69a';
            const stopColor = this._options.stopColor
                || this._options.lossLineColor || '#ef5350';
            const entry = finite(this.prices[0]);
            const target = finite(this.prices[1]);
            const stop = finite(this.prices[2]);

            ctx.save();
            const posFillAlpha = this._options.fillOpacity !== undefined
                ? Math.max(0, Math.min(1,
                    Number(this._options.fillOpacity)))
                : null;
            // 盈利区 / 亏损区填充（目标/止损颜色设置优先）
            if (posFillAlpha !== null) ctx.globalAlpha = posFillAlpha;
            if (this._options.targetColor) {
                if (posFillAlpha === null) ctx.globalAlpha = 0.25;
                ctx.fillStyle = this._options.targetColor;
            } else {
                ctx.fillStyle = this._options.profitFillColor
                    || 'rgba(38,166,154,.25)';
            }
            ctx.fillRect(left, Math.min(y1, y2), width, Math.abs(y2 - y1));
            if (posFillAlpha !== null) ctx.globalAlpha = posFillAlpha;
            if (this._options.stopColor) {
                if (posFillAlpha === null) ctx.globalAlpha = 0.25;
                ctx.fillStyle = this._options.stopColor;
            } else {
                ctx.fillStyle = this._options.lossFillColor
                    || 'rgba(239,83,80,.25)';
            }
            ctx.fillRect(left, Math.min(y1, y3), width, Math.abs(y3 - y1));
            ctx.restore();

            if (this._options.showBorder !== false) {
                ctx.save();
                ctx.setLineDash([]);
                ctx.lineWidth = Math.max(1, (this._options.width || 2) * h);
                ctx.strokeStyle = this._options.lineColor || '#1E80F0';
                ctx.strokeRect(left, Math.min(y1, y2, y3), width,
                    Math.max(y1, y2, y3) - Math.min(y1, y2, y3));
                ctx.restore();
            }
            // 入场线
            lineStyle(ctx, this._options);
            ctx.beginPath();
            ctx.moveTo(left, y1);
            ctx.lineTo(right, y1);
            ctx.stroke();
            // 目标 / 止损虚线（各自颜色）
            ctx.save();
            ctx.setLineDash([5 * h, 4 * h]);
            ctx.lineWidth = Math.max(1, (this._options.width || 2) * h);
            ctx.strokeStyle = targetColor;
            ctx.beginPath();
            ctx.moveTo(left, y2);
            ctx.lineTo(right, y2);
            ctx.stroke();
            ctx.strokeStyle = stopColor;
            ctx.beginPath();
            ctx.moveTo(left, y3);
            ctx.lineTo(right, y3);
            ctx.stroke();
            ctx.restore();

            const metrics = tradePlanMetrics(this.kind, entry, target, stop,
                this._options as any);
            const kindLabel = this.kind === 'long' ? ct('多头') : ct('空头');
            const ratioText = metrics.rewardRisk === null ? '--'
                : metrics.rewardRisk.toFixed(2);
            const liveQty = Number((this._options as any).liveQty || 0);
            const livePnl = Number((this._options as any).livePnl || 0);
            const liveText = liveQty
                ? ct(` · 实际 ${liveQty} 手 ${livePnl >= 0 ? '+' : ''}`
                    + `${livePnl.toFixed(2)}`) : '';
            let label = ct(`${kindLabel} 盈亏比 ${ratioText}${liveText}`);
            if (this._options.showStatistics !== false
                    && !this._options.compact) {
                const stats: string[] = [];
                if (metrics.quantity !== null) {
                    stats.push(ct(`${metrics.quantity} 手`));
                }
                if (metrics.cost !== null
                        && this._options.showCost !== false) {
                    stats.push(ct(`名义 ${compact(metrics.cost)}`));
                }
                if (metrics.margin !== null) {
                    stats.push(ct(`保证金 ${compact(metrics.margin)}`));
                }
                if (metrics.riskAmount !== null) {
                    stats.push(ct(`风险 ${compact(metrics.riskAmount)}`));
                }
                if (metrics.targetBalance !== null) {
                    stats.push(ct(`目标 ${compact(metrics.targetBalance)}`));
                }
                if (metrics.stopBalance !== null) {
                    stats.push(ct(`止损 ${compact(metrics.stopBalance)}`));
                }
                if (metrics.liquidationPrice !== null
                        && metrics.leverage > 1
                        && this._options.showLiquidation !== false
                        && this._options.showTradePlan !== false) {
                    stats.push(ct(`强平 ${compact(metrics.liquidationPrice)}`));
                }
                if (this._options.showCosts !== false
                        && this._options.showTradePlan !== false
                        && metrics.feeEntry !== null
                        && (metrics.feeRate > 0
                            || metrics.slippageTicks > 0)) {
                    const cost = (metrics.feeEntry || 0)
                        + (metrics.feeExit || 0)
                        + (metrics.slippageCost || 0);
                    stats.push(ct(`费用 ${compact(cost)}`));
                }
                if (this._options.showTradePlan !== false
                        && metrics.targets.length > 1) {
                    stats.push(ct(`分批 ${metrics.targets
                        .map((row) => compact(row.price)).join('/')}`));
                }
                if (stats.length) label += ` · ${stats.join(' · ')}`;
            }
            const pos = String(this._options.textPosition || 'right');
            const anchorX = pos === 'left' ? left
                : (pos === 'center' ? (left + right) / 2 : right);
            labelBox(scope, label, anchorX, y1 - 10 * v,
                this._options, this._labelAlign());
            if (this._options.showPriceLabels) {
                const align = this._labelAlign();
                const px = pos === 'left' ? 0 : (pos === 'center'
                    ? 0 : 0);
                void px;
                labelBox(scope, ct(`入场 ${compact(entry)}`), anchorX,
                    y1 + 12 * v, this._options, align);
                labelBox(scope, ct(`目标 ${compact(target)}`), anchorX,
                    y2 - 10 * v, this._options, align);
                labelBox(scope, ct(`止损 ${compact(stop)}`), anchorX,
                    y3 + 12 * v, this._options, align);
            }
            if (!this._hovered) return;
            // 5 条可拖动边的手柄：target / stop / entry / left / right ✓
            const midX = (left + right) / 2;
            const topY = Math.min(y1, y2, y3);
            const midY = (topY + Math.max(y1, y2, y3)) / 2;
            const handles: Array<[number, number]> = [
                [midX, y2], [midX, y3], [midX, y1],
                [left, midY], [right, midY],
            ];
            for (const [hx, hy] of handles) {
                ctx.save();
                ctx.beginPath();
                ctx.arc(hx, hy, 4 * h, 0, Math.PI * 2);
                ctx.fillStyle = '#0f1115';
                ctx.strokeStyle = '#1E80F0';
                ctx.lineWidth = 1.5 * h;
                ctx.fill();
                ctx.stroke();
                ctx.restore();
            }
        });
    }
}
class LongShortPositionPaneView extends ThreePointDrawingPaneView {
    declare _source: LongShortPositionBase;
    renderer(): DrawingPaneRenderer {
        const s = this._source;
        return new LongShortPositionRenderer(this._p1, this._p2, this._p3,
            s._options, s.hovered, s.kind,
            [finite(s.p1.price), finite(s.p2.price), finite(s.p3.price)]);
    }
}
abstract class LongShortPositionBase extends ThreePointDrawing {
    declare _options: ExtraToolOptions;
    abstract get kind(): 'long' | 'short';
    static oneClick = true;
    private _dragEdge: 'target' | 'stop' | 'entry' | 'left' | 'right'
        | 'body' | null = null;

    constructor(p1: Point, p2: Point, p3: Point, options?: Partial<ExtraToolOptions>) {
        super(p1, p2, p3, options);
        this._options = { ...this._options, textColor: '#f0f2f5',
            backgroundColor: 'rgba(20,24,31,.85)', fontSize: 11,
            accountSize: 10000, lotSize: 1, riskPercent: 1,
            riskMode: 'percent', riskAmount: 100, leverage: 1,
            qtyPrecision: 2, pointValue: 1, marginRate: 0,
            showStatistics: true, showAlwaysStats: true,
            showBorder: true, showCost: true, compact: false,
            textPosition: 'right', showPriceLabels: false,
            targetColor: '#26a69a', stopColor: '#ef5350',
            feeRate: 0, slippageTicks: 0, tickSize: 0,
            maintenanceMarginRate: 0, targets: '',
            showTradePlan: true, showLiquidation: true, showCosts: true,
            avoidOverlaps: false, autoRotate: false,
            ...options,
        } as ExtraToolOptions;
        this._paneViews = [new LongShortPositionPaneView(this)] as never;
    }

    /** 一键放置：对齐 Talyx（pane 高 10% 目标/止损，20 根宽且 >=120px / <=pane 1/3）✓ */
    applyOneClick(anchor: Point): void {
        const entry = finite(anchor?.price, 0);
        if (!(entry > 0)) return;
        const long = this.kind === 'long';
        let riskDist: number | null = null;
        let widthLogical = 18;
        try {
            const chart = this.chart as any;
            const series = this.series as any;
            const ts = chart?.timeScale?.();
            const panes = chart?.panes?.() || [];
            let paneHeight = Number(panes?.[0]?.getHeight?.() || 0);
            let paneWidth = 0;
            const el = chart?.chartElement?.();
            if (el) {
                paneHeight = paneHeight || Number(el.clientHeight || 0);
                paneWidth = Number(el.clientWidth || 0);
            }
            const entryY = Number(series.priceToCoordinate(entry));
            if (Number.isFinite(entryY) && paneHeight > 0) {
                const awayY = entryY + (long ? -1 : 1) * paneHeight / 10;
                const awayPrice = Number(series.coordinateToPrice(awayY));
                if (Number.isFinite(awayPrice)) {
                    riskDist = Math.abs(awayPrice - entry);
                }
            }
            const barSpacing = Number(ts?.options?.()?.barSpacing || 0);
            if (barSpacing > 0) {
                const widthPx = Math.min(
                    Math.max(20 * barSpacing, 120),
                    paneWidth > 0 ? paneWidth / 3
                        : Number.POSITIVE_INFINITY);
                let logicalWidth = widthPx / barSpacing;
                try {
                    const anchorX = Number(anchor.time
                        ? ts.timeToCoordinate(anchor.time)
                        : ts.logicalToCoordinate(anchor.logical));
                    if (Number.isFinite(anchorX)) {
                        const other = Number(ts.coordinateToLogical(
                            anchorX + widthPx));
                        if (Number.isFinite(other)) {
                            logicalWidth = other - Number(anchor.logical);
                        }
                    }
                } catch { /* ignore */ }
                if (Number.isFinite(logicalWidth) && logicalWidth > 0) {
                    widthLogical = logicalWidth;
                }
            }
        } catch { /* ignore */ }
        const usedPaneGeometry = riskDist !== null && riskDist > 0;
        if (!usedPaneGeometry) {
            let high = -Infinity, low = Infinity;
            try {
                const data = this.series.data() as unknown as
                    Array<Record<string, any>>;
                for (const bar of data.slice(-20)) {
                    const h = finite(bar?.high, NaN);
                    const l = finite(bar?.low, NaN);
                    if (Number.isFinite(h)) high = Math.max(high, h);
                    if (Number.isFinite(l)) low = Math.min(low, l);
                }
            } catch { /* ignore */ }
            const range = high > low
                && Number.isFinite(high) && Number.isFinite(low)
                ? high - low : Math.max(entry * 0.01, 1e-6);
            riskDist = Math.max(range * 0.25, entry * 0.006);
        }
        const baseRisk = Number(riskDist) || 0;
        const rewardDist = usedPaneGeometry ? baseRisk : baseRisk * 2;
        const target = entry + (long ? rewardDist : -rewardDist);
        const stop = entry + (long ? -baseRisk : baseRisk);
        const futureLogical = Number(anchor.logical) + widthLogical;
        this.updatePoints(
            { ...anchor, price: entry },
            { time: null, logical: futureLogical as any, price: target },
            { time: null, logical: futureLogical as any, price: stop },
        );
    }

    private _geometry(): {
        left: number; right: number; top: number; bottom: number;
        xs: number[]; ys: number[];
    } | null {
        const views = this._paneViews[0] as unknown as {
            _p1?: ViewPoint; _p2?: ViewPoint; _p3?: ViewPoint;
        } | undefined;
        if (!views?._p1 || !views._p2 || !views._p3) return null;
        const pts = [views._p1, views._p2, views._p3];
        if (pts.some((p) => p.x === null || p.y === null)) return null;
        const xs = pts.map((p) => Number(p.x));
        const ys = pts.map((p) => Number(p.y));
        return {
            left: Math.min(...xs), right: Math.max(...xs),
            top: Math.min(...ys), bottom: Math.max(...ys), xs, ys,
        };
    }

    private _edgeAt(point: { x: number; y: number }): string | null {
        const geo = this._geometry();
        if (!geo) return null;
        const { left, right, top, bottom, ys } = geo;
        const midX = (left + right) / 2;
        const midY = (top + bottom) / 2;
        const tol = 10;
        const near = (x: number, y: number): boolean =>
            Math.abs(point.x - x) <= tol && Math.abs(point.y - y) <= tol;
        if (near(midX, ys[1])) return 'target';
        if (near(midX, ys[2])) return 'stop';
        if (near(midX, ys[0])) return 'entry';
        if (near(left, midY)) return 'left';
        if (near(right, midY)) return 'right';
        if (point.x >= left && point.x <= right
                && point.y >= top && point.y <= bottom) return 'body';
        return null;
    }

    protected _onMouseDown() {
        this._startDragPoint = null;
        const hover = this._latestHoverPoint;
        if (!hover) return;
        this._dragEdge = this._edgeAt(hover) as any;
        if (!this._dragEdge) return;
        this._moveToState(InteractionState.DRAGGING);
    }

    _onDrag(diff: DiffPoint) {
        const edge = this._dragEdge;
        if (!edge) {
            super._onDrag(diff);
            return;
        }
        if (edge === 'target') {
            this._addDiffToPoint(this.p2, 0, diff.price);
        } else if (edge === 'stop') {
            this._addDiffToPoint(this.p3, 0, diff.price);
        } else if (edge === 'entry') {
            this._addDiffToPoint(this.p1, 0, diff.price);
        } else if (edge === 'body') {
            for (const point of this.points) {
                this._addDiffToPoint(point, diff.logical, diff.price);
            }
        } else {
            const geo = this._geometry();
            if (!geo) return;
            const edgeX = edge === 'left' ? geo.left : geo.right;
            const points = [this.p1, this.p2, this.p3];
            let moved = false;
            for (let index = 0; index < points.length; index += 1) {
                if (Math.abs(geo.xs[index] - edgeX) <= 0.5) {
                    this._addDiffToPoint(points[index], diff.logical, 0);
                    moved = true;
                }
            }
            if (!moved) {
                for (const point of points) {
                    this._addDiffToPoint(point, diff.logical, 0);
                }
            }
        }
        if (this._state === InteractionState.DRAGGING) {
            for (const hook of Drawing._positionBracketHooks || []) {
                try { hook(this); } catch { /* ignore */ }
            }
        }
        this.requestUpdate();
    }

    protected _mouseIsOverDrawing(param: MouseEventParams,
                                   tolerance = 6): boolean {
        if (!param.point) return false;
        const geo = this._geometry();
        if (!geo) return false;
        const tol = Math.max(4, tolerance);
        return param.point.x >= geo.left - tol
            && param.point.x <= geo.right + tol
            && param.point.y >= geo.top - tol
            && param.point.y <= geo.bottom + tol;
    }
}
export class LongPosition extends LongShortPositionBase {
    _type = 'LongPosition';
    get kind(): 'long' { return 'long'; }
}
export class ShortPosition extends LongShortPositionBase {
    _type = 'ShortPosition';
    get kind(): 'short' { return 'short'; }
}

class ForecastRenderer extends ThreePointDrawingPaneRenderer {
    declare _options: ExtraToolOptions;
    private readonly p1: Point;
    private readonly p3: Point;
    constructor(p1: ViewPoint, p2: ViewPoint, p3: ViewPoint,
                options: ExtraToolOptions, hovered: boolean,
                source: Forecast) {
        super(p1, p2, p3, options, hovered);
        this._options = options;
        this.p1 = source.p1;
        this.p3 = source.p3;
    }
    draw(target: CanvasRenderingTarget2D): void {
        target.useBitmapCoordinateSpace((scope) => {
            const scaled = this._scaled(scope);
            if (!scaled) return;
            const { x1, y1, x2, y2, x3, y3 } = scaled;
            const ctx = scope.context;
            lineStyle(ctx, this._options);
            ctx.beginPath();
            ctx.moveTo(x1, y1);
            ctx.lineTo(x2, y2);
            ctx.stroke();
            // arrow from p2 to p3
            ctx.save();
            ctx.setLineDash([5 * scope.horizontalPixelRatio,
                4 * scope.horizontalPixelRatio]);
            ctx.beginPath();
            ctx.moveTo(x2, y2);
            ctx.lineTo(x3, y3);
            ctx.stroke();
            ctx.restore();
            const angle = Math.atan2(y3 - y2, x3 - x2);
            const size = 10 * scope.horizontalPixelRatio;
            ctx.fillStyle = this._options.lineColor || '#1E80F0';
            ctx.beginPath();
            ctx.moveTo(x3, y3);
            ctx.lineTo(x3 - size * Math.cos(angle - 0.45),
                y3 - size * Math.sin(angle - 0.45));
            ctx.lineTo(x3 - size * Math.cos(angle + 0.45),
                y3 - size * Math.sin(angle + 0.45));
            ctx.closePath();
            ctx.fill();
            const delta = finite(this.p3.price) - finite(this.p1.price);
            const pct = this.p1.price ? delta / this.p1.price * 100 : 0;
            const t1 = pointTime(this.p1);
            const t3 = pointTime(this.p3);
            const duration = t1 !== null && t3 !== null ? t3 - t1 : 0;
            const bars = Math.abs(Math.round(finite(this.p3.logical)
                - finite(this.p1.logical))) + 1;
            const parts = readoutParts(this._options, {
                delta, percent: pct, bars, duration,
                angle: Math.atan2(y3 - y1, x3 - x1) * 180 / Math.PI,
            });
            if (parts.length
                    && (this._options.showAlwaysStats !== false || this._hovered)) {
                const anchor = readoutAnchor(this._options,
                    Math.min(x1, x2, x3), (x1 + x2 + x3) / 3,
                    Math.max(x1, x2, x3));
                labelBox(scope, ct(`预测 ${parts.join(' · ')}`),
                    anchor.x, y3 - 12 * scope.verticalPixelRatio,
                    this._options, anchor.align);
            }
            if (!this._hovered) return;
            dot(scope, x1, y1);
            dot(scope, x2, y2);
            dot(scope, x3, y3);
        });
    }
}
class ForecastPaneView extends ThreePointDrawingPaneView {
    declare _source: Forecast;
    renderer(): DrawingPaneRenderer {
        return new ForecastRenderer(this._p1, this._p2, this._p3,
            this._source._options, this._source.hovered, this._source);
    }
}
export class Forecast extends ThreePointDrawing {
    _type = 'Forecast';
    declare _options: ExtraToolOptions;
    constructor(p1: Point, p2: Point, p3: Point, options?: Partial<ExtraToolOptions>) {
        super(p1, p2, p3, options);
        this._options = { ...this._options, textColor: '#f0f2f5',
            backgroundColor: 'rgba(20,24,31,.85)', fontSize: 11,
            showPriceRange: true, showPercentChange: true,
            showBarsRange: false, showDateTimeRange: false,
            showAngle: false, showDistance: false,
            showAlwaysStats: true, statsPosition: 'right',
            ...options } as ExtraToolOptions;
        this._paneViews = [new ForecastPaneView(this)] as never;
    }
}

// ====================================================================
// 6) 多点工具：Path / Polyline / Brush / Highlighter / 形态
// ====================================================================

export type MultiDrawingKind = 'path' | 'brush' | 'highlighter'
    | 'pattern' | 'xabcd' | 'cypher';

/** 自由手绘点抽稀（Ramer–Douglas–Peucker）：笔迹越密，越省点且越平滑 ✓ */
export function simplifyStrokePoints<T extends { x: number; y: number }>(
    points: T[], tolerance = 1,
): T[] {
    if (!Array.isArray(points) || points.length <= 2) {
        return Array.isArray(points) ? points.slice() : [];
    }
    const tol = Math.max(0.01, Number(tolerance) || 1);
    const keep = new Uint8Array(points.length);
    keep[0] = 1;
    keep[points.length - 1] = 1;
    const stack: Array<[number, number]> = [[0, points.length - 1]];
    while (stack.length) {
        const [start, end] = stack.pop()!;
        const a = points[start];
        const b = points[end];
        const dx = b.x - a.x;
        const dy = b.y - a.y;
        const len = Math.hypot(dx, dy) || 1;
        let best = -1;
        let bestDistance = 0;
        for (let i = start + 1; i < end; i += 1) {
            const p = points[i];
            const distance = Math.abs(dy * p.x - dx * p.y
                + b.x * a.y - b.y * a.x) / len;
            if (distance > bestDistance) {
                bestDistance = distance;
                best = i;
            }
        }
        if (best >= 0 && bestDistance > tol) {
            keep[best] = 1;
            stack.push([start, best], [best, end]);
        }
    }
    // 笔压变化必须保留：直线上的按压力度变化在纯几何 RDP 里会被抽掉 ✓
    const typed = points as unknown as Array<{ pressure?: number }>;
    const hasPressure = typed.some((point) =>
        point && point.pressure !== undefined && point.pressure !== null);
    if (hasPressure) {
        for (let i = 1; i < typed.length - 1; i += 1) {
            if (keep[i]) continue;
            const prev = Number(typed[i - 1]?.pressure);
            const cur = Number(typed[i]?.pressure);
            const next = Number(typed[i + 1]?.pressure);
            if (!Number.isFinite(cur)) continue;
            const peaks = Number.isFinite(prev) && Number.isFinite(next)
                && ((cur > prev && cur > next) || (cur < prev && cur < next));
            const jump = (Number.isFinite(prev)
                    && Math.abs(cur - prev) > 0.08)
                || (Number.isFinite(next) && Math.abs(cur - next) > 0.08);
            if (peaks || jump) keep[i] = 1;
        }
    }
    const out: T[] = [];
    for (let i = 0; i < points.length; i += 1) {
        if (keep[i]) out.push(points[i]);
    }
    return out;
}

/** 笔压 → 线宽倍率（鼠标 pressure=0.5 时保持原线宽 ✓） */
export function pressureScaledWidth(baseWidth: number, pressure?: number): number {
    const numeric = Number(pressure);
    const p = pressure === undefined || pressure === null
        || !Number.isFinite(numeric)
        ? 0.5 : Math.max(0.05, Math.min(1, numeric));
    const base = Math.max(1, Number(baseWidth) || 1);
    return Math.max(1, base * (0.45 + 1.1 * p));
}

/** 判断一批手绘点是否真的带可变笔压（至少 2 个笔压且差异明显）✓ */
export function hasVariablePressure(
    points: Array<{ pressure?: number }>,
): boolean {
    let min = Infinity;
    let max = -Infinity;
    let count = 0;
    for (const point of points || []) {
        const value = Number(point?.pressure);
        if (point?.pressure === undefined || point?.pressure === null
                || !Number.isFinite(value)) continue;
        count += 1;
        min = Math.min(min, value);
        max = Math.max(max, value);
    }
    return count >= 2 && max - min > 0.04;
}

/** 生成可变宽度的笔迹带（左右轮廓；用于 canvas fill 平滑渲染 ✓） */
export function buildPressureRibbon(
    points: Array<{ x: number; y: number; pressure?: number }>,
    baseWidth: number,
): { left: Array<{ x: number; y: number }>;
     right: Array<{ x: number; y: number }>; radii: number[] } | null {
    if (!Array.isArray(points) || points.length < 2) return null;
    const left: Array<{ x: number; y: number }> = [];
    const right: Array<{ x: number; y: number }> = [];
    const radii: number[] = [];
    for (let i = 0; i < points.length; i += 1) {
        const current = points[i];
        const prev = points[Math.max(0, i - 1)];
        const next = points[Math.min(points.length - 1, i + 1)];
        let dx = next.x - prev.x;
        let dy = next.y - prev.y;
        const len = Math.hypot(dx, dy);
        if (len < 1e-6) { dx = 1; dy = 0; }
        else { dx /= len; dy /= len; }
        const radius = pressureScaledWidth(baseWidth, current.pressure) / 2;
        radii.push(radius);
        const nx = -dy;
        const ny = dx;
        left.push({ x: current.x + nx * radius, y: current.y + ny * radius });
        right.push({ x: current.x - nx * radius, y: current.y - ny * radius });
    }
    return { left, right, radii };
}

export abstract class MultiPointDrawing extends Drawing {
    public static requiredPoints = 2;
    public static multiClick = false;
    public static freehand = false;
    public static pointArray = true;
    protected _hovered = false;
    protected _startDragPoint: Point | null = null;
    protected _dragIndex = -1;
    declare _paneViews: MultiPointDrawingPaneView[];
    declare _options: ExtraToolOptions;
    readonly labels: string[];
    readonly kind: MultiDrawingKind;
    private _strokeCacheSig = '';
    private _strokeCachePoints: Array<{ x: number; y: number;
        pressure?: number }> = [];

    constructor(points: Point[], options?: Partial<ExtraToolOptions>,
                labels: string[] = [], kind: MultiDrawingKind = 'pattern') {
        super(options);
        this._points = points.slice();
        this.labels = labels;
        this.kind = kind;
        this._options = { ...this._options, ...options } as ExtraToolOptions;
    }
    get hovered(): boolean { return this._hovered || this._selected; }
    appendPoint(point: Point): void {
        this._points.push(point);
        this.requestUpdate();
    }

    /** 手绘 RDP 抽稀运行缓存（同一像素点集重复绘制不重复算）✓ */
    simplifyStroke<T extends { x: number; y: number; pressure?: number }>(
        points: T[], tolerance: number,
    ): T[] {
        const n = points.length;
        const sig = `${n}|${tolerance}|${points[0]?.x},${points[0]?.y}`
            + `|${points[n - 1]?.x},${points[n - 1]?.y}`;
        if (sig === this._strokeCacheSig) {
            return this._strokeCachePoints as T[];
        }
        const out = simplifyStrokePoints(points, tolerance);
        this._strokeCacheSig = sig;
        this._strokeCachePoints = out;
        return out;
    }
    _moveToState(state: InteractionState) {
        switch (state) {
            case InteractionState.NONE:
                document.body.style.cursor = 'default';
                this._hovered = false;
                this.requestUpdate();
                this._unsubscribe('mousedown', this._handleMouseDownInteraction);
                break;
            case InteractionState.HOVERING:
                document.body.style.cursor = 'pointer';
                this._hovered = true;
                this.requestUpdate();
                this._subscribe('mousedown', this._handleMouseDownInteraction);
                this._unsubscribe('mouseup', this._handleMouseUpInteraction);
                this.chart.applyOptions({ handleScroll: true });
                break;
            case InteractionState.DRAGGING:
            case InteractionState.DRAGGINGP1:
            case InteractionState.DRAGGINGP2:
            case InteractionState.DRAGGINGP3:
            case InteractionState.DRAGGINGP4:
                document.body.style.cursor = 'grabbing';
                this._subscribe('mouseup', this._handleMouseUpInteraction);
                this.chart.applyOptions({ handleScroll: false });
                break;
        }
        this._state = state;
    }
    _onDrag(diff: DiffPoint) {
        if (this._state === InteractionState.HOVERING) return;
        if (this._dragIndex >= 0 && this._points[this._dragIndex]) {
            this._addDiffToPoint(this._points[this._dragIndex], diff.logical, diff.price);
        } else {
            for (const point of this._points) {
                this._addDiffToPoint(point, diff.logical, diff.price);
            }
        }
        this.requestUpdate();
    }
    protected _onMouseDown() {
        this._startDragPoint = null;
        const hover = this._latestHoverPoint;
        if (!hover) return;
        const views = this._paneViews[0]?.views || [];
        const tolerance = 10;
        this._dragIndex = -1;
        for (let i = 0; i < views.length; i += 1) {
            const { x, y } = views[i];
            if (x === null || y === null) continue;
            if (Math.abs(hover.x - x) < tolerance
                    && Math.abs(hover.y - y) < tolerance) {
                this._dragIndex = i;
                break;
            }
        }
        this._moveToState(InteractionState.DRAGGINGP1);
    }
    protected _mouseIsOverDrawing(param: MouseEventParams, tolerance = 6) {
        if (!param.point) return false;
        try { this._paneViews[0]?.update?.(); } catch { /* ignore */ }
        const views = this._paneViews[0]?.views || [];
        if (views.length === 1 && views[0].x !== null && views[0].y !== null) {
            return Math.abs(param.point.x - Number(views[0].x)) <= tolerance
                && Math.abs(param.point.y - Number(views[0].y)) <= tolerance;
        }
        const screen = views.filter((v) => v.x !== null && v.y !== null)
            .map((v) => ({ x: Number(v.x), y: Number(v.y) }));
        if (!screen.length) return false;
        const point = param.point;
        // 顶点 / 手柄（含多选后的控制点）优先命中 ✓
        for (const p of screen) {
            if (Math.hypot(point.x - p.x, point.y - p.y)
                    <= tolerance + 4) return true;
        }
        // 顶点字母标签（在点右上 / 左上附近）✓
        if (this.labels.length) {
            for (const p of screen) {
                if (point.x >= p.x - 14 && point.x <= p.x + 28
                        && point.y >= p.y - 22 && point.y <= p.y + 10) {
                    return true;
                }
            }
        }
        if ((this.kind === 'xabcd' || this.kind === 'cypher')
                && screen.length >= 5) {
            if (pointInPolygon(point, screen.slice(0, 3))
                    || pointInPolygon(point, screen.slice(2, 5))) {
                return true;
            }
        }
        if (screen.length >= 3 && this.kind !== 'path'
                && this.kind !== 'brush' && this.kind !== 'highlighter') {
            try {
                if (pointInPolygon(point, screen)) return true;
            } catch { /* ignore */ }
        }
        for (let i = 0; i < screen.length - 1; i += 1) {
            const a = screen[i];
            const b = screen[i + 1];
            const dx = b.x - a.x;
            const dy = b.y - a.y;
            const len = Math.hypot(dx, dy) || 1;
            const dist = Math.abs(dy * point.x - dx * point.y
                + b.x * a.y - b.y * a.x) / len;
            const minX = Math.min(a.x, b.x) - tolerance;
            const maxX = Math.max(a.x, b.x) + tolerance;
            const minY = Math.min(a.y, b.y) - tolerance;
            const maxY = Math.max(a.y, b.y) + tolerance;
            if (dist <= tolerance && point.x >= minX && point.x <= maxX
                    && point.y >= minY && point.y <= maxY) {
                return true;
            }
        }
        // 形态摘要 / 目标 / 止损 / PRZ 文字框（在 D 点右下 / 上沿附近）✓
        if (this.labels.length && isPatternMetricsType(this._type)) {
            const last = screen[screen.length - 1];
            const first = screen[0];
            if (point.x >= last.x - 18 && point.x <= last.x + 560
                    && point.y >= last.y - 20 && point.y <= last.y + 64) {
                return true;
            }
            if (point.x >= Math.min(first.x, last.x) - 20
                    && point.x <= Math.max(first.x, last.x) + 80
                    && point.y >= Math.min(first.y, last.y) - 48
                    && point.y <= Math.max(first.y, last.y) + 48) {
                return true;
            }
        }
        return false;
    }
}

export class MultiPointDrawingPaneView extends DrawingPaneView {
    declare _source: MultiPointDrawing;
    views: ViewPoint[] = [];
    private _updateSig = '';
    constructor(source: MultiPointDrawing) {
        super(source);
        this._source = source;
    }
    update(): void {
        const source = this._source;
        const ts = source.chart.timeScale();
        const series = source.series;
        let range = '';
        try {
            const vr = ts.getVisibleLogicalRange?.();
            range = vr ? `${vr.from}:${vr.to}` : '';
        } catch { /* ignore */ }
        const sig = (source.points || []).map((point) =>
            point ? `${point.logical}|${point.price}|${point.time
                ?? ''}|${(point as any).timeFraction ?? ''}` : '-')
            .join(';') + '|' + range + '|' + source.points.length;
        // 价格轴范围 / 图表尺寸变化时 logical 区间可能不变，但 y 坐标已经变了；
        // 旧缓存会导致命中区和绘制位置都偏 → 统一每次 update 重算（点很少）✓
        this._updateSig = sig;
        this.views = source.points.map((point) => {
            if (!point) return { x: null, y: null };
            return {
                x: (point.time
                    ? ts.timeToCoordinate(point.time)
                    : ts.logicalToCoordinate(point.logical)) as unknown as Coordinate,
                y: series.priceToCoordinate(point.price) as unknown as Coordinate,
            };
        });
    }
    renderer(): DrawingPaneRenderer {
        return new MultiPointRenderer(this._source, this.views);
    }
}

class MultiPointRenderer extends DrawingPaneRenderer {
    declare _options: ExtraToolOptions;
    private readonly source: MultiPointDrawing;
    private readonly views: ViewPoint[];
    constructor(source: MultiPointDrawing, views: ViewPoint[]) {
        super(source._options);
        this._options = source._options;
        this.source = source;
        this.views = views;
    }
    draw(target: CanvasRenderingTarget2D): void {
        target.useBitmapCoordinateSpace((scope) => {
            const h = scope.horizontalPixelRatio;
            const v = scope.verticalPixelRatio;
            const points = this.views
                .map((p, index) => ({
                    x: p.x === null ? null : (p.x as number) * h,
                    y: p.y === null ? null : (p.y as number) * v,
                    pressure: (this.source.points[index] as any)?.pressure,
                }))
                .filter((p) => p.x !== null && p.y !== null)
                .map((p) => ({ x: p.x as number, y: p.y as number,
                               pressure: p.pressure }));
            if (!points.length) return;
            const ctx = scope.context;
            const kind = this.source.kind;
            ctx.save();
            if (kind === 'xabcd' || kind === 'cypher') {
                if (this._options.fillOpacity !== undefined) {
                    ctx.globalAlpha = Math.max(0, Math.min(1,
                        Number(this._options.fillOpacity)));
                }
                ctx.fillStyle = this._options.fillColor || 'rgba(41,98,255,.10)';
                for (const range of [[0, 3], [2, 5]] as const) {
                    const slice = points.slice(range[0], range[1]);
                    if (slice.length < 3) continue;
                    ctx.beginPath();
                    ctx.moveTo(slice[0].x, slice[0].y);
                    for (let i = 1; i < slice.length; i += 1) {
                        ctx.lineTo(slice[i].x, slice[i].y);
                    }
                    ctx.closePath();
                    ctx.fill();
                }
            }
            const brushKind = kind === 'brush' || kind === 'highlighter';
            const brushWidth = Math.max(1.5,
                (this._options.width || 2) * (kind === 'highlighter' ? 4 : 1.8));
            if (brushKind) {
                ctx.lineWidth = brushWidth * h;
                ctx.strokeStyle = this._options.lineColor || '#1E80F0';
                ctx.lineCap = 'round';
                ctx.lineJoin = 'round';
                ctx.globalAlpha = kind === 'highlighter' ? 0.35 : 0.95;
                ctx.setLineDash([]);
            } else {
                ctx.lineWidth = Math.max(1, this._options.width || 2) * h;
                ctx.strokeStyle = this._options.lineColor || '#1E80F0';
                ctx.lineCap = 'round';
                ctx.lineJoin = 'round';
                setLineStyle(ctx, this._options.lineStyle);
            }
            if (points.length >= 2) {
                const drawPoints = kind === 'path' && points.length > 800
                    ? decimatePolyline(points, 800) : points;
                void drawPoints;
                const strokePoints = brushKind
                    ? this.source.simplifyStroke(points,
                        kind === 'highlighter' ? 2.2 : 1.35)
                    : drawPoints;
                if (brushKind && hasVariablePressure(strokePoints)) {
                    // 压力感应：笔压大 → 笔画粗；用填充轮廓带避免分段叠色 ✓
                    const ribbon = buildPressureRibbon(strokePoints, brushWidth * h);
                    if (ribbon) {
                        ctx.fillStyle = this._options.lineColor || '#1E80F0';
                        ctx.beginPath();
                        ctx.moveTo(ribbon.left[0].x, ribbon.left[0].y);
                        for (let i = 1; i < ribbon.left.length; i += 1) {
                            ctx.lineTo(ribbon.left[i].x, ribbon.left[i].y);
                        }
                        for (let i = ribbon.right.length - 1; i >= 0; i -= 1) {
                            ctx.lineTo(ribbon.right[i].x, ribbon.right[i].y);
                        }
                        ctx.closePath();
                        ctx.fill();
                        const first = strokePoints[0];
                        const last = strokePoints[strokePoints.length - 1];
                        ctx.beginPath();
                        ctx.arc(first.x, first.y, ribbon.radii[0], 0,
                            Math.PI * 2);
                        ctx.fill();
                        ctx.beginPath();
                        ctx.arc(last.x, last.y,
                            ribbon.radii[ribbon.radii.length - 1], 0,
                            Math.PI * 2);
                        ctx.fill();
                    } else {
                        ctx.beginPath();
                        ctx.moveTo(strokePoints[0].x, strokePoints[0].y);
                        for (let i = 1; i < strokePoints.length; i += 1) {
                            ctx.lineTo(strokePoints[i].x, strokePoints[i].y);
                        }
                        ctx.stroke();
                    }
                } else {
                    ctx.beginPath();
                    if (brushKind) {
                        const smooth = strokePoints;
                        ctx.moveTo(smooth[0].x, smooth[0].y);
                        if (smooth.length === 2) {
                            ctx.lineTo(smooth[1].x, smooth[1].y);
                        } else {
                            for (let i = 1; i < smooth.length - 1; i += 1) {
                                const current = smooth[i];
                                const next = smooth[i + 1];
                                const midX = (current.x + next.x) / 2;
                                const midY = (current.y + next.y) / 2;
                                ctx.quadraticCurveTo(current.x, current.y,
                                    midX, midY);
                            }
                            const last = smooth[smooth.length - 1];
                            ctx.lineTo(last.x, last.y);
                        }
                    } else {
                        ctx.moveTo(points[0].x, points[0].y);
                        for (let i = 1; i < points.length; i += 1) {
                            ctx.lineTo(points[i].x, points[i].y);
                        }
                    }
                    ctx.stroke();
                }
            }
            ctx.restore();
            if (this.source.labels.length) {
                points.forEach((point, index) => {
                    const label = this.source.labels[index];
                    if (!label) return;
                    labelBox(scope, label, point.x + 4 * h, point.y - 8 * v,
                        this._options, 'left');
                });
            }
            if (this.source.labels.length
                    && isPatternMetricsType(this.source._type)
                    && this._options.showPatternMetrics !== false) {
                const pm = patternMetrics(this.source._type,
                    this.source.points as Array<{ price: number }>);
                const last = points[points.length - 1];
                const first = points[0];
                if (last && pm.summary) {
                    labelBox(scope, pm.summary, last.x,
                        last.y + 18 * v, this._options, 'left',
                        (pm.invalidCount || 0) > 0 ? '#f5a623' : undefined);
                }
                if (last && pm.targetText
                        && this._options.showTargets !== false) {
                    labelBox(scope, pm.targetText, last.x,
                        last.y + 38 * v, this._options, 'left');
                }
                if (last && first && this._options.showTargets !== false
                        && (pm.target !== null || pm.stop !== null)) {
                    try {
                        const series = this.source.series;
                        const leftX = Math.min(first.x, last.x) - 10 * h;
                        const rightX = Math.max(first.x, last.x) + 54 * h;
                        for (const [value, color, name] of [
                            [pm.target, '#26a69a', ct('目标')],
                            [pm.stop, '#ef5350', ct('止损')],
                        ] as Array<[number | null, string, string]>) {
                            if (value === null) continue;
                            const coord = Number(
                                series.priceToCoordinate(value));
                            if (!Number.isFinite(coord)) continue;
                            const y = coord * v;
                            ctx.save();
                            ctx.setLineDash([5 * h, 3 * h]);
                            ctx.lineWidth = Math.max(1, h);
                            ctx.strokeStyle = color;
                            ctx.globalAlpha = 0.85;
                            ctx.beginPath();
                            ctx.moveTo(leftX, y);
                            ctx.lineTo(rightX, y);
                            ctx.stroke();
                            ctx.restore();
                            labelBox(scope,
                                `${name} ${formatPatternPrice(value)}`,
                                rightX, y, { ...this._options,
                                    textColor: color }, 'left');
                        }
                    } catch { /* ignore */ }
                }
                if (last && first && pm.prz
                        && this._options.showPrz !== false) {
                    try {
                        const series = this.source.series;
                        const yMin = Number(series.priceToCoordinate(
                            pm.prz.min));
                        const yMax = Number(series.priceToCoordinate(
                            pm.prz.max));
                        if (Number.isFinite(yMin) && Number.isFinite(yMax)) {
                            const left = Math.min(first.x, last.x);
                            const right = Math.max(first.x, last.x);
                            ctx.save();
                            ctx.setLineDash([4 * h, 3 * h]);
                            ctx.lineWidth = Math.max(1, h);
                            ctx.strokeStyle = this._options.lineColor
                                || '#1E80F0';
                            ctx.globalAlpha = 0.65;
                            const top = Math.min(yMin * v, yMax * v);
                            const bottom = Math.max(yMin * v, yMax * v);
                            ctx.fillStyle = this._options.fillColor
                                || 'rgba(41,98,255,.12)';
                            ctx.fillRect(left, top, right - left,
                                Math.max(1, bottom - top));
                            ctx.beginPath();
                            ctx.moveTo(left, top);
                            ctx.lineTo(right, top);
                            ctx.moveTo(left, bottom);
                            ctx.lineTo(right, bottom);
                            ctx.stroke();
                            ctx.restore();
                            labelBox(scope,
                                `PRZ ${formatPatternPrice(pm.prz.min)}`
                                + `–${formatPatternPrice(pm.prz.max)}`,
                                right, bottom + 10 * v,
                                this._options, 'right');
                        }
                    } catch { /* ignore */ }
                }
            }
            if (this.source.hovered) {
                for (const point of points) dot(scope, point.x, point.y);
            }
        });
    }
}

// Path / Polyline（双击结束的多点折线）
export class PathDrawing extends MultiPointDrawing {
    _type = 'PathDrawing';
    static requiredPoints = 2;
    static multiClick = true;
    constructor(points: Point[], options?: Partial<ExtraToolOptions>) {
        super(points, options, [], 'path');
        this._paneViews = [new MultiPointDrawingPaneView(this)] as never;
    }
}
export class PolylineDrawing extends MultiPointDrawing {
    _type = 'Polyline';
    static requiredPoints = 2;
    static multiClick = true;
    constructor(points: Point[], options?: Partial<ExtraToolOptions>) {
        super(points, options, [], 'path');
        this._paneViews = [new MultiPointDrawingPaneView(this)] as never;
    }
}
export class BrushDrawing extends MultiPointDrawing {
    _type = 'Brush';
    static requiredPoints = 2;
    static multiClick = true;
    static freehand = true;
    constructor(points: Point[], options?: Partial<ExtraToolOptions>) {
        super(points, options, [], 'brush');
        this._paneViews = [new MultiPointDrawingPaneView(this)] as never;
    }
}
export class HighlighterDrawing extends MultiPointDrawing {
    _type = 'Highlighter';
    static requiredPoints = 2;
    static multiClick = true;
    static freehand = true;
    constructor(points: Point[], options?: Partial<ExtraToolOptions>) {
        super(points, options, [], 'highlighter');
        this._paneViews = [new MultiPointDrawingPaneView(this)] as never;
    }
}
export class LineBrush extends SimpleTwoPointDrawing {
    _type = 'LineBrush';
    declare _options: ExtraToolOptions;
    constructor(p1: Point, p2: Point, options?: Partial<ExtraToolOptions>) {
        super(p1, p2, options);
        this._options = { ...this._options, width: (this._options.width || 2) * 1.8,
            ...options } as ExtraToolOptions;
        this._paneViews = [new LineBrushPaneView(this)];
    }
}
class LineBrushPaneView extends TwoPointDrawingPaneView {
    renderer(): DrawingPaneRenderer {
        return new LineBrushRenderer(this._p1, this._p2,
            (this._source as LineBrush)._options,
            (this._source as LineBrush).hovered);
    }
}
class LineBrushRenderer extends TwoPointDrawingPaneRenderer {
    declare _options: ExtraToolOptions;
    draw(target: CanvasRenderingTarget2D): void {
        target.useBitmapCoordinateSpace((scope) => {
            const scaled = this._getScaledCoordinates(scope);
            if (!scaled) return;
            const ctx = scope.context;
            ctx.save();
            ctx.lineCap = 'round';
            ctx.lineWidth = Math.max(2, this._options.width || 2)
                * scope.horizontalPixelRatio;
            ctx.strokeStyle = this._options.lineColor || '#1E80F0';
            ctx.setLineDash([]);
            ctx.beginPath();
            ctx.moveTo(scaled.x1, scaled.y1);
            ctx.lineTo(scaled.x2, scaled.y2);
            ctx.stroke();
            ctx.restore();
            if (!this._hovered) return;
            dot(scope, scaled.x1, scaled.y1);
            dot(scope, scaled.x2, scaled.y2);
        });
    }
}

// Anchored Text（两点引线 + 文本）
class AnchoredTextRenderer extends TwoPointDrawingPaneRenderer {
    declare _options: ExtraToolOptions;
    draw(target: CanvasRenderingTarget2D): void {
        target.useBitmapCoordinateSpace((scope) => {
            const scaled = this._getScaledCoordinates(scope);
            if (!scaled) return;
            const { x1, y1, x2, y2 } = scaled;
            const ctx = scope.context;
            lineStyle(ctx, this._options);
            ctx.beginPath();
            ctx.moveTo(x1, y1);
            ctx.lineTo(x2, y2);
            ctx.stroke();
            labelBox(scope, String(this._options.text || ct('注释')),
                x2, y2 - 8 * scope.verticalPixelRatio, this._options, 'left');
            if (!this._hovered) return;
            dot(scope, x1, y1);
            dot(scope, x2, y2);
        });
    }
}
class AnchoredTextPaneView extends TwoPointDrawingPaneView {
    renderer(): DrawingPaneRenderer {
        return new AnchoredTextRenderer(this._p1, this._p2,
            (this._source as AnchoredText)._options,
            (this._source as AnchoredText).hovered);
    }
}
export class AnchoredText extends SimpleTwoPointDrawing {
    _type = 'AnchoredText';
    declare _options: ExtraToolOptions;
    constructor(p1: Point, p2: Point, options?: Partial<ExtraToolOptions>) {
        super(p1, p2, options);
        this._options = { ...this._options, text: ct('注释'),
            textColor: '#f0f2f5', backgroundColor: 'rgba(20,24,31,.85)',
            fontSize: 12, ...options } as ExtraToolOptions;
        this._paneViews = [new AnchoredTextPaneView(this)];
    }
}

// 形态工具：4~7 点，折线 + 字母标签
export class XABCDPattern extends MultiPointDrawing {
    _type = 'XABCDPattern';
    static requiredPoints = 5;
    constructor(points: Point[], options?: Partial<ExtraToolOptions>) {
        super(points, options, ['X', 'A', 'B', 'C', 'D'], 'xabcd');
        this._paneViews = [new MultiPointDrawingPaneView(this)] as never;
    }
}
export class ABCDPattern extends MultiPointDrawing {
    _type = 'ABCDPattern';
    static requiredPoints = 4;
    constructor(points: Point[], options?: Partial<ExtraToolOptions>) {
        super(points, options, ['A', 'B', 'C', 'D'], 'pattern');
        this._paneViews = [new MultiPointDrawingPaneView(this)] as never;
    }
}
export class CypherPattern extends MultiPointDrawing {
    _type = 'CypherPattern';
    static requiredPoints = 5;
    constructor(points: Point[], options?: Partial<ExtraToolOptions>) {
        super(points, options, ['X', 'A', 'B', 'C', 'D'], 'cypher');
        this._paneViews = [new MultiPointDrawingPaneView(this)] as never;
    }
}
export class GartleyPattern extends MultiPointDrawing {
    _type = 'GartleyPattern';
    static requiredPoints = 5;
    constructor(points: Point[], options?: Partial<ExtraToolOptions>) {
        super(points, options, ['X', 'A', 'B', 'C', 'D'], 'xabcd');
        this._paneViews = [new MultiPointDrawingPaneView(this)] as never;
    }
}
export class BatPattern extends MultiPointDrawing {
    _type = 'BatPattern';
    static requiredPoints = 5;
    constructor(points: Point[], options?: Partial<ExtraToolOptions>) {
        super(points, options, ['X', 'A', 'B', 'C', 'D'], 'xabcd');
        this._paneViews = [new MultiPointDrawingPaneView(this)] as never;
    }
}
export class ButterflyPattern extends MultiPointDrawing {
    _type = 'ButterflyPattern';
    static requiredPoints = 5;
    constructor(points: Point[], options?: Partial<ExtraToolOptions>) {
        super(points, options, ['X', 'A', 'B', 'C', 'D'], 'xabcd');
        this._paneViews = [new MultiPointDrawingPaneView(this)] as never;
    }
}
export class CrabPattern extends MultiPointDrawing {
    _type = 'CrabPattern';
    static requiredPoints = 5;
    constructor(points: Point[], options?: Partial<ExtraToolOptions>) {
        super(points, options, ['X', 'A', 'B', 'C', 'D'], 'xabcd');
        this._paneViews = [new MultiPointDrawingPaneView(this)] as never;
    }
}
export class SharkPattern extends MultiPointDrawing {
    _type = 'SharkPattern';
    static requiredPoints = 5;
    constructor(points: Point[], options?: Partial<ExtraToolOptions>) {
        super(points, options, ['X', 'A', 'B', 'C', 'D'], 'xabcd');
        this._paneViews = [new MultiPointDrawingPaneView(this)] as never;
    }
}
export class WolfeWavePattern extends MultiPointDrawing {
    _type = 'WolfeWave';
    static requiredPoints = 5;
    constructor(points: Point[], options?: Partial<ExtraToolOptions>) {
        super(points, options, ['1', '2', '3', '4', '5'], 'xabcd');
        this._paneViews = [new MultiPointDrawingPaneView(this)] as never;
    }
}
export class ThreeDrivePattern extends MultiPointDrawing {
    _type = 'ThreeDrive';
    static requiredPoints = 5;
    constructor(points: Point[], options?: Partial<ExtraToolOptions>) {
        super(points, options, ['1', '2', '3', '4', '5'], 'pattern');
        this._paneViews = [new MultiPointDrawingPaneView(this)] as never;
    }
}
export class FiveZeroPattern extends MultiPointDrawing {
    _type = 'FiveZeroPattern';
    static requiredPoints = 6;
    constructor(points: Point[], options?: Partial<ExtraToolOptions>) {
        super(points, options, ['0', 'X', 'A', 'B', 'C', 'D'], 'xabcd');
        this._paneViews = [new MultiPointDrawingPaneView(this)] as never;
    }
}
export class SharkVariantPattern extends MultiPointDrawing {
    _type = 'SharkVariantPattern';
    static requiredPoints = 5;
    constructor(points: Point[], options?: Partial<ExtraToolOptions>) {
        super(points, options, ['X', 'A', 'B', 'C', 'D'], 'xabcd');
        this._paneViews = [new MultiPointDrawingPaneView(this)] as never;
    }
}
export class NenStarPattern extends MultiPointDrawing {
    _type = 'NenStarPattern';
    static requiredPoints = 6;
    constructor(points: Point[], options?: Partial<ExtraToolOptions>) {
        super(points, options, ['X', 'A', 'B', 'C', 'D', 'E'], 'xabcd');
        this._paneViews = [new MultiPointDrawingPaneView(this)] as never;
    }
}
export class HeadShouldersPattern extends MultiPointDrawing {
    _type = 'HeadShoulders';
    static requiredPoints = 7;
    constructor(points: Point[], options?: Partial<ExtraToolOptions>) {
        super(points, options, ['L', 'LS', 'N', 'H', 'N', 'RS', 'R'], 'pattern');
        this._paneViews = [new MultiPointDrawingPaneView(this)] as never;
    }
}
export class ElliottImpulse extends MultiPointDrawing {
    _type = 'ElliottImpulse';
    static requiredPoints = 6;
    constructor(points: Point[], options?: Partial<ExtraToolOptions>) {
        super(points, options, ['0', '1', '2', '3', '4', '5'], 'pattern');
        this._paneViews = [new MultiPointDrawingPaneView(this)] as never;
    }
}
export class ElliottCorrection extends MultiPointDrawing {
    _type = 'ElliottCorrection';
    static requiredPoints = 4;
    constructor(points: Point[], options?: Partial<ExtraToolOptions>) {
        super(points, options, ['0', 'A', 'B', 'C'], 'pattern');
        this._paneViews = [new MultiPointDrawingPaneView(this)] as never;
    }
}
export class ElliottTriangle extends MultiPointDrawing {
    _type = 'ElliottTriangle';
    static requiredPoints = 6;
    constructor(points: Point[], options?: Partial<ExtraToolOptions>) {
        super(points, options, ['0', 'A', 'B', 'C', 'D', 'E'], 'pattern');
        this._paneViews = [new MultiPointDrawingPaneView(this)] as never;
    }
}

