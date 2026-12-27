/**
 * 通用「两点形状」画线（Arrow / Circle / Ellipse / DateRange / GannSquare…）
 *
 * 目的：不再为每个几何形状复制一份 Drawing + PaneView + Renderer。
 * 新形状只需要选一个 `ShapeKind`，共用交互、保存和恢复。
 */
import { CanvasRenderingTarget2D } from 'fancy-canvas';
import { MouseEventParams } from 'lightweight-charts';
import { InteractionState } from '../drawing/drawing';
import { Point, toSeconds } from '../drawing/data-source';
import { DrawingOptions } from '../drawing/options';
import { SimpleTwoPointDrawing } from '../drawing/simple-two-point';
import { TwoPointDrawingPaneView } from '../drawing/pane-view';
import { TwoPointDrawingPaneRenderer } from '../drawing/pane-renderer';
import { setLineStyle } from '../helpers/canvas-rendering';
import { readoutParts } from '../drawing/readout';
import { pointNearSegment } from '../drawing/hit';
import { ct } from '../desk/chart-text-i18n';

export interface ShapeOptions extends DrawingOptions {
    fillColor?: string;
    textColor?: string;
    backgroundColor?: string;
    fibLevels?: number[];
}

export type ShapeKind = 'extended' | 'flatTopBottom' | 'arrow' | 'circle'
    | 'ellipse' | 'dateRange' | 'datePriceRange' | 'gannSquare'
    | 'fibTimeZone' | 'fibSpeedFan' | 'fibArcs' | 'fibCircles' | 'gannBox';

export class ShapeDrawing extends SimpleTwoPointDrawing {
    declare _options: ShapeOptions;
    _type: string;
    readonly shape: ShapeKind;

    constructor(shape: ShapeKind, type: string, p1: Point, p2: Point,
                options?: Partial<ShapeOptions>) {
        super(p1, p2, options);
        this.shape = shape;
        this._type = type;
        // 日期范围需要和测量工具一样的右键样式项（Fill/Text/Background）✓
        if (shape === 'dateRange' || shape === 'datePriceRange') {
            this._options = {
                ...this._options,
                fillColor: 'rgba(41, 98, 255, 0.16)',
                textColor: '#FFFFFF',
                backgroundColor: 'rgba(41, 98, 255, 0.85)',
                showPriceRange: true, showPercentChange: true,
                showBarsRange: true, showDateTimeRange: true,
                showAlwaysStats: true,
                ...options,
            } as ShapeOptions;
        }
        this._paneViews = [new ShapePaneView(this)];
    }

    private _shapeDrag: 'left' | 'right' | 'top' | 'bottom'
        | 'center' | null = null;

    private _boxMidpoints(): {
        p1: { x: number; y: number }; p2: { x: number; y: number };
        left: { x: number; y: number }; right: { x: number; y: number };
        top: { x: number; y: number }; bottom: { x: number; y: number };
        center: { x: number; y: number };
    } | null {
        const views = this._paneViews[0] as unknown as {
            _p1?: { x: any; y: any }; _p2?: { x: any; y: any };
        };
        const a = views?._p1, b = views?._p2;
        if (!a || !b || a.x === null || a.y === null
                || b.x === null || b.y === null) return null;
        const x1 = Number(a.x), y1 = Number(a.y);
        const x2 = Number(b.x), y2 = Number(b.y);
        const left = Math.min(x1, x2), right = Math.max(x1, x2);
        const top = Math.min(y1, y2), bottom = Math.max(y1, y2);
        const mx = (left + right) / 2, my = (top + bottom) / 2;
        return {
            p1: { x: x1, y: y1 }, p2: { x: x2, y: y2 },
            left: { x: left, y: my }, right: { x: right, y: my },
            top: { x: mx, y: top }, bottom: { x: mx, y: bottom },
            center: { x: mx, y: my },
        };
    }

    _hoverCursorAt(param: MouseEventParams): string | null {
        if (!['circle', 'ellipse', 'dateRange', 'datePriceRange',
            'gannBox', 'gannSquare'].includes(this.shape)) return null;
        if (!param?.point) return null;
        const mids = this._boxMidpoints();
        if (!mids) return 'pointer';
        const x = Number(param.point.x), y = Number(param.point.y);
        const near = (p: { x: number; y: number }) =>
            Math.hypot(x - p.x, y - p.y) < 12;
        if (near(mids.left) || near(mids.right)) return 'ew-resize';
        if (near(mids.top) || near(mids.bottom)) return 'ns-resize';
        if (near(mids.center)) return 'move';
        return 'pointer';
    }

    _moveToState(state: InteractionState) {
        if (state === InteractionState.NONE
                || state === InteractionState.HOVERING) {
            this._shapeDrag = null;
        }
        super._moveToState(state);
    }

    protected _onMouseDown() {
        if (['circle', 'ellipse', 'dateRange', 'datePriceRange',
            'gannBox', 'gannSquare'].includes(this.shape)) {
            const hover = this._latestHoverPoint;
            const mids = this._boxMidpoints();
            if (hover && mids) {
                const x = Number(hover.x), y = Number(hover.y);
                const near = (p: { x: number; y: number }) =>
                    Math.hypot(x - p.x, y - p.y) < 12;
                const pick = near(mids.center) ? 'center'
                    : near(mids.left) ? 'left'
                        : near(mids.right) ? 'right'
                            : near(mids.top) ? 'top'
                                : near(mids.bottom) ? 'bottom' : null;
                if (pick) {
                    this._shapeDrag = pick;
                    this._moveToState(InteractionState.DRAGGING);
                    return;
                }
            }
        }
        super._onMouseDown();
    }

    protected _mouseIsOverDrawing(param: MouseEventParams,
                                  tolerance = 5): boolean {
        if (!param.point) return false;
        const mids = this._boxMidpoints();
        if (!mids) return false;
        const p = param.point;
        const { p1, p2 } = mids;
        const tol = tolerance + 2;
        if (this.shape === 'circle' || this.shape === 'ellipse') {
            const cx = (p1.x + p2.x) / 2, cy = (p1.y + p2.y) / 2;
            const rx = Math.max(1, Math.abs(p2.x - p1.x) / 2);
            const ry = Math.max(1, Math.abs(p2.y - p1.y) / 2);
            if (this.shape === 'circle') {
                const r = Math.max(rx, ry);
                const gap = Math.abs(Math.hypot(p.x - cx, p.y - cy) - r);
                return gap <= tol || Math.hypot(p.x - cx, p.y - cy) <= r;
            }
            const norm = ((p.x - cx) / rx) ** 2
                + ((p.y - cy) / ry) ** 2;
            return norm <= 1.08 || Math.abs(Math.sqrt(norm) - 1)
                * Math.min(rx, ry) <= tol;
        }
        if (this.shape === 'arrow' || this.shape === 'extended') {
            return pointNearSegment(p, p1, p2, tol)
                || Math.hypot(p.x - p1.x, p.y - p1.y) <= tol
                || Math.hypot(p.x - p2.x, p.y - p2.y) <= tol;
        }
        if (this.shape === 'flatTopBottom') {
            return Math.abs(p.y - p1.y) <= tol
                || Math.abs(p.y - p2.y) <= tol;
        }
        const left = Math.min(p1.x, p2.x) - tol;
        const right = Math.max(p1.x, p2.x) + tol;
        const top = Math.min(p1.y, p2.y) - tol;
        const bottom = Math.max(p1.y, p2.y) + tol;
        return p.x >= left && p.x <= right
            && p.y >= top && p.y <= bottom;
    }

    _onDrag(diff: any) {
        if (this._state === InteractionState.DRAGGING && this._shapeDrag) {
            const a = this.p1, b = this.p2;
            if (!a || !b) return;
            if (this._shapeDrag === 'center') {
                this._addDiffToPoint(a, diff.logical, diff.price);
                this._addDiffToPoint(b, diff.logical, diff.price);
                this.requestUpdate();
                this.notifyChange();
                return;
            }
            const leftPoint = Number(a.logical) <= Number(b.logical) ? a : b;
            const rightPoint = leftPoint === a ? b : a;
            const topPoint = Number(a.price) >= Number(b.price) ? a : b;
            const bottomPoint = topPoint === a ? b : a;
            if (this._shapeDrag === 'left') {
                this._addDiffToPoint(leftPoint, diff.logical, 0);
            } else if (this._shapeDrag === 'right') {
                this._addDiffToPoint(rightPoint, diff.logical, 0);
            } else if (this._shapeDrag === 'top') {
                this._addDiffToPoint(topPoint, 0, diff.price);
            } else if (this._shapeDrag === 'bottom') {
                this._addDiffToPoint(bottomPoint, 0, diff.price);
            }
            this.requestUpdate();
            this.notifyChange();
            return;
        }
        super._onDrag(diff);
    }
}

class ShapePaneView extends TwoPointDrawingPaneView {
    constructor(source: ShapeDrawing) {
        super(source);
    }

    renderer(): ShapePaneRenderer {
        const source = this._source as ShapeDrawing;
        return new ShapePaneRenderer(
            this._p1, this._p2, this._source._options as ShapeOptions,
            source.hovered, source.shape, source);
    }
}

class ShapePaneRenderer extends TwoPointDrawingPaneRenderer {
    declare _options: ShapeOptions;
    private readonly shape: ShapeKind;
    private readonly source: ShapeDrawing;

    constructor(p1: any, p2: any, options: ShapeOptions,
                hovered: boolean, shape: ShapeKind,
                source: ShapeDrawing) {
        super(p1, p2, options, hovered);
        this.shape = shape;
        this.source = source;
    }

    draw(target: CanvasRenderingTarget2D): void {
        target.useBitmapCoordinateSpace((scope) => {
            const scaled = this._getScaledCoordinates(scope);
            if (!scaled) return;
            const { x1, y1, x2, y2 } = scaled;
            const ctx = scope.context;
            const left = Math.min(x1, x2);
            const right = Math.max(x1, x2);
            const top = Math.min(y1, y2);
            const bottom = Math.max(y1, y2);
            const width = Math.max(1, right - left);
            const height = Math.max(1, bottom - top);
            ctx.lineWidth = this._options.width;
            ctx.strokeStyle = this._options.lineColor;
            setLineStyle(ctx, this._options.lineStyle);

            if (this.shape === 'extended') {
                const dx = x2 - x1;
                const dy = y2 - y1;
                const reach = Math.max(scope.bitmapSize.width,
                                      scope.bitmapSize.height) * 2;
                const len = Math.hypot(dx, dy) || 1;
                ctx.beginPath();
                ctx.moveTo(x1 - dx / len * reach, y1 - dy / len * reach);
                ctx.lineTo(x2 + dx / len * reach, y2 + dy / len * reach);
                ctx.stroke();
            } else if (this.shape === 'flatTopBottom') {
                ctx.beginPath();
                ctx.moveTo(0, y1);
                ctx.lineTo(scope.bitmapSize.width, y1);
                ctx.moveTo(0, y2);
                ctx.lineTo(scope.bitmapSize.width, y2);
                ctx.stroke();
            } else if (this.shape === 'dateRange') {
                ctx.save();
                if (this._options.fillOpacity !== undefined) {
                    ctx.globalAlpha = Math.max(0, Math.min(1,
                        Number(this._options.fillOpacity)));
                }
                ctx.fillStyle = this._options.fillColor || 'rgba(41, 98, 255, 0.16)';
                ctx.fillRect(left, 0, width, scope.bitmapSize.height);
                ctx.restore();
                ctx.beginPath();
                ctx.moveTo(left, 0);
                ctx.lineTo(left, scope.bitmapSize.height);
                ctx.moveTo(right, 0);
                ctx.lineTo(right, scope.bitmapSize.height);
                ctx.stroke();
            } else if (this.shape === 'gannBox') {
                ctx.strokeRect(left, top, width, height);
                ctx.save();
                ctx.globalAlpha = 0.55;
                for (let i = 1; i < 4; i += 1) {
                    ctx.beginPath();
                    ctx.moveTo(left + width * i / 4, top);
                    ctx.lineTo(left + width * i / 4, bottom);
                    ctx.moveTo(left, top + height * i / 4);
                    ctx.lineTo(right, top + height * i / 4);
                    ctx.stroke();
                }
                ctx.globalAlpha = 0.8;
                ctx.beginPath();
                ctx.moveTo(left, top);
                ctx.lineTo(right, bottom);
                ctx.moveTo(right, top);
                ctx.lineTo(left, bottom);
                ctx.stroke();
                ctx.restore();
            } else if (this.shape === 'gannSquare') {
                ctx.strokeRect(left, top, width, height);
                ctx.save();
                ctx.globalAlpha = 0.55;
                for (let i = 1; i < 4; i += 1) {
                    ctx.beginPath();
                    ctx.moveTo(left + width * i / 4, top);
                    ctx.lineTo(left + width * i / 4, bottom);
                    ctx.moveTo(left, top + height * i / 4);
                    ctx.lineTo(right, top + height * i / 4);
                    ctx.stroke();
                }
                ctx.restore();
            } else if (this.shape === 'arrow') {
                ctx.beginPath();
                ctx.moveTo(x1, y1);
                ctx.lineTo(x2, y2);
                ctx.stroke();
                const angle = Math.atan2(y2 - y1, x2 - x1);
                const size = 12 * scope.horizontalPixelRatio;
                ctx.beginPath();
                ctx.moveTo(x2, y2);
                ctx.lineTo(x2 - size * Math.cos(angle - 0.45),
                           y2 - size * Math.sin(angle - 0.45));
                ctx.lineTo(x2 - size * Math.cos(angle + 0.45),
                           y2 - size * Math.sin(angle + 0.45));
                ctx.closePath();
                ctx.fillStyle = this._options.lineColor;
                ctx.fill();
            } else if (this.shape === 'circle') {
                const radius = Math.hypot(x2 - x1, y2 - y1);
                ctx.beginPath();
                ctx.arc(x1, y1, radius, 0, Math.PI * 2);
                ctx.stroke();
            } else if (this.shape === 'ellipse') {
                ctx.beginPath();
                ctx.ellipse((x1 + x2) / 2, (y1 + y2) / 2,
                            width / 2, height / 2, 0, 0, Math.PI * 2);
                ctx.stroke();
            } else if (this.shape === 'datePriceRange') {
                ctx.save();
                if (this._options.fillOpacity !== undefined) {
                    ctx.globalAlpha = Math.max(0, Math.min(1,
                        Number(this._options.fillOpacity)));
                }
                ctx.fillStyle = this._options.fillColor || 'rgba(41, 98, 255, 0.15)';
                ctx.fillRect(left, top, width, height);
                ctx.restore();
                ctx.strokeRect(left, top, width, height);
                ctx.beginPath();
                ctx.moveTo(x1, y1);
                ctx.lineTo(x2, y2);
                ctx.stroke();
            } else if (this.shape === 'fibTimeZone') {
                const levels = this._options.fibLevels?.length
                    ? this._options.fibLevels : null;
                if (levels) {
                    const max = Math.max(1, ...levels.map((v) => Number(v) || 0));
                    for (const raw of levels) {
                        const x = x1 + (x2 - x1) * (Number(raw) || 0) / max;
                        ctx.globalAlpha = Number(raw) === 0 ? 1 : 0.55;
                        ctx.beginPath();
                        ctx.moveTo(x, 0);
                        ctx.lineTo(x, scope.bitmapSize.height);
                        ctx.stroke();
                    }
                } else {
                    const count = 8;
                    for (let i = 0; i <= count; i += 1) {
                        const x = x1 + (x2 - x1) * i / count;
                        ctx.globalAlpha = i === 0 ? 1 : 0.55;
                        ctx.beginPath();
                        ctx.moveTo(x, 0);
                        ctx.lineTo(x, scope.bitmapSize.height);
                        ctx.stroke();
                    }
                }
                ctx.globalAlpha = 1;
            } else if (this.shape === 'fibSpeedFan') {
                // ★ 速度阻力扇是**从 p1 发散的射线**，不是几段短线 ✗
                //   目标点：横坐标到 p2，纵坐标按 Fibonacci 比例落在
                //   p1 -> p2 的纵向区间；再延伸到画布边界 ✓
                const maxReach = Math.max(scope.bitmapSize.width,
                                          scope.bitmapSize.height) * 2;
                const ratios = [.236, .382, .5, .618, .786, 1];
                for (const ratio of ratios) {
                    const tx = x2;
                    const ty = y1 + (y2 - y1) * ratio;
                    const dx = tx - x1;
                    const dy = ty - y1;
                    const len = Math.hypot(dx, dy) || 1;
                    ctx.globalAlpha = ratio === 1 ? 1 : .55;
                    ctx.beginPath();
                    ctx.moveTo(x1 - dx / len * maxReach,
                               y1 - dy / len * maxReach);
                    ctx.lineTo(x1 + dx / len * maxReach,
                               y1 + dy / len * maxReach);
                    ctx.stroke();
                }
                ctx.globalAlpha = 1;
            } else if (this.shape === 'fibArcs') {
                const radius = Math.hypot(x2 - x1, y2 - y1);
                for (const ratio of [.236, .382, .5, .618, .786, 1]) {
                    ctx.globalAlpha = ratio === 1 ? 1 : .48;
                    ctx.beginPath();
                    ctx.arc(x1, y1, radius * ratio, Math.PI, Math.PI * 2);
                    ctx.stroke();
                }
                ctx.globalAlpha = 1;
            } else if (this.shape === 'fibCircles') {
                const radius = Math.hypot(x2 - x1, y2 - y1);
                for (const ratio of [.236, .382, .5, .618, .786, 1]) {
                    ctx.globalAlpha = ratio === 1 ? 1 : .42;
                    ctx.beginPath();
                    ctx.arc(x1, y1, radius * ratio, 0, Math.PI * 2);
                    ctx.stroke();
                }
                ctx.globalAlpha = 1;
            }

            // ★ 日期范围 / 日期+价格范围：补测量工具风格的统计文本 ✓
            if (this.shape === 'dateRange') {
                this._drawRangeStats(scope, x1, x2, false);
            } else if (this.shape === 'datePriceRange') {
                this._drawRangeStats(scope, x1, x2, true);
            }

            if (!this._hovered) return;
            this._drawHandleRing(scope, x1, y1);
            this._drawHandleRing(scope, x2, y2);
            if (this.shape === 'circle' || this.shape === 'ellipse') {
                this._drawEdgeHandleSquare(scope, (x1 + x2) / 2, y1);
                this._drawEdgeHandleSquare(scope, (x1 + x2) / 2, y2);
                this._drawEdgeHandleSquare(scope, x1, (y1 + y2) / 2);
                this._drawEdgeHandleSquare(scope, x2, (y1 + y2) / 2);
            }
        });
    }

    /** 与 MeasurePaneRenderer 同一套标签底色 / 字号 / 白色文字 ✓ */
    private _drawRangeStats(scope: any, x1: number, x2: number,
                            withPrice: boolean): void {
        const p1 = this.source.p1;
        const p2 = this.source.p2;
        if (!p1 || !p2) return;
        if (this._options.showAlwaysStats === false && !this._hovered) return;
        const bars = Math.abs(Math.round(Number(p2.logical) - Number(p1.logical))) + 1;
        const t1 = toSeconds(p1.time);
        const t2 = toSeconds(p2.time);
        const days = t1 !== null && t2 !== null
            ? Math.max(1, Math.round(Math.abs(t2 - t1) / 86400)) : 0;
        let vol = 0;
        try {
            // ★ 主 K 线序列通常只有 OHLC；成交量在 Handler.volumeSeries，
            //   由 DrawingTool 注入到 drawing.volumeSeries ✓
            const series = this.source.volumeSeries || this.source.series;
            const rows = series.data() as unknown as
                Array<Record<string, unknown>>;
            const lo = Math.max(0, Math.floor(Math.min(p1.logical, p2.logical)));
            const hi = Math.min(rows.length - 1, Math.ceil(Math.max(p1.logical, p2.logical)));
            for (let i = lo; i <= hi; i += 1) {
                const row = rows[i] || {};
                const value = Number((row as { value?: unknown }).value
                    ?? (row as { volume?: unknown }).volume);
                if (Number.isFinite(value)) vol += value;
            }
        } catch { /* 没有 volume 数据：不显示成交量 ✓ */ }
        const lines: string[] = [];
        const delta = Number(p2.price) - Number(p1.price);
        const pct = Number(p1.price) ? delta / Number(p1.price) * 100 : 0;
        const parts = readoutParts({
            ...(this._options as any),
            showPriceRange: withPrice && this._options.showPriceRange !== false,
            showPercentChange: withPrice
                && this._options.showPercentChange !== false,
            showBarsRange: this._options.showBarsRange !== false,
            showDateTimeRange: this._options.showDateTimeRange !== false,
            showAngle: false,
            showDistance: false,
        }, {
            delta, percent: pct, bars,
            duration: t1 !== null && t2 !== null ? t2 - t1 : 0,
        });
        if (parts.length) lines.push(parts.join(' · '));
        if (!parts.length && t1 !== null && t2 !== null && days) {
            lines.push(ct(`${days}天`));
        }
        if (vol > 0) {
            const text = vol >= 1e9 ? `${(vol / 1e9).toFixed(2)}B`
                : vol >= 1e6 ? `${(vol / 1e6).toFixed(2)}M`
                : vol >= 1e3 ? `${(vol / 1e3).toFixed(2)}K` : `${vol}`;
            lines.push(ct(`成交量 ${text}`));
        }

        const ctx = scope.context;
        const h = scope.horizontalPixelRatio;
        const v = scope.verticalPixelRatio;
        const fontSize = Math.round(12 * v);
        const lineHeight = Math.round(16 * v);
        const pad = Math.round(6 * h);
        ctx.font = `${fontSize}px sans-serif`;
        ctx.textBaseline = 'middle';
        ctx.textAlign = 'center';
        const width = Math.max(...lines.map((line) => ctx.measureText(line).width));
        const boxWidth = width + pad * 2;
        const boxHeight = lines.length * lineHeight + pad;
        const centerX = (x1 + x2) / 2;
        const x = Math.max(pad, Math.min(scope.bitmapSize.width - boxWidth - pad,
                                          centerX - boxWidth / 2));
        const y = Math.max(4, scope.bitmapSize.height - boxHeight - 8);
        ctx.fillStyle = this._options.backgroundColor || 'rgba(41, 98, 255, 0.85)';
        ctx.fillRect(x, y, boxWidth, boxHeight);
        ctx.fillStyle = this._options.textColor || '#ffffff';
        lines.forEach((line, index) => {
            ctx.fillText(line, x + boxWidth / 2,
                         y + pad / 2 + lineHeight * (index + 0.5));
        });
    }
}

/** 工厂：保持每个类型的 `_type` 稳定，保存 / 恢复就能按名字找回 ✓ */
export function makeShapeClass(shape: ShapeKind, type: string) {
    return class extends ShapeDrawing {
        constructor(p1: Point, p2: Point, options?: Partial<DrawingOptions>) {
            super(shape, type, p1, p2, options);
        }
    };
}

export const ExtendedLine = makeShapeClass('extended', 'ExtendedLine');
export const FlatTopBottom = makeShapeClass('flatTopBottom', 'FlatTopBottom');
export const Arrow = makeShapeClass('arrow', 'Arrow');
export const Circle = makeShapeClass('circle', 'Circle');
export const Ellipse = makeShapeClass('ellipse', 'Ellipse');
export const DateRange = makeShapeClass('dateRange', 'DateRange');
export const DatePriceRange = makeShapeClass('datePriceRange', 'DatePriceRange');
export const GannSquare = makeShapeClass('gannSquare', 'GannSquare');
export const GannBox = makeShapeClass('gannBox', 'GannBox');
export const FibTimeZone = makeShapeClass('fibTimeZone', 'FibTimeZone');
export class FibTimeExtension extends ShapeDrawing {
    constructor(p1: Point, p2: Point, options?: Partial<ShapeOptions>) {
        super('fibTimeZone', 'FibTimeExtension', p1, p2, {
            fibLevels: [0, 1, 2, 3, 5, 8, 13, 21, 34],
            ...options,
        });
    }
}
export const FibSpeedFan = makeShapeClass('fibSpeedFan', 'FibSpeedFan');
export const FibArcs = makeShapeClass('fibArcs', 'FibArcs');
export const FibCircles = makeShapeClass('fibCircles', 'FibCircles');
