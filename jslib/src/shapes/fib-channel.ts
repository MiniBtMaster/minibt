/**
 * 斐波那契通道（3 点）：p1-p2 是基准线，p3 决定通道宽度。
 * 支持 levels / 每级别样式 / 标签 / 趋势线样式设置 ✓
 */
import { CanvasRenderingTarget2D } from 'fancy-canvas';
import { Point } from '../drawing/data-source';
import { DrawingOptions } from '../drawing/options';
import {
    ThreePointDrawing, ThreePointDrawingPaneRenderer,
    ThreePointDrawingPaneView,
} from '../drawing/three-point-drawing';
import { ViewPoint } from '../drawing/pane-view';
import { setLineStyle } from '../helpers/canvas-rendering';
import { resolveLabelColors } from '../drawing/label-theme';
import {
    levelLabel, levelStyleFor, type LevelDrawingOptions,
} from '../drawing/level-utils';

export interface FibChannelOptions extends DrawingOptions, LevelDrawingOptions {
    levels: number[];
    showLabels: boolean;
    textColor: string;
    fontSize: number;
}

const DEFAULT_CHANNEL_LEVELS = [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1];

export class FibChannel extends ThreePointDrawing {
    _type = 'FibChannel';
    declare _options: FibChannelOptions;

    constructor(p1: Point, p2: Point, p3: Point,
                options?: Partial<FibChannelOptions>) {
        super(p1, p2, p3, options);
        this._options = {
            ...this._options,
            levels: DEFAULT_CHANNEL_LEVELS,
            showLabels: true,
            textColor: '#9598A1',
            fontSize: 11,
            reverse: false,
            extendLeft: false,
            extendRight: false,
            showLevels: true,
            showPrices: false,
            showTrendLine: true,
            showBackground: false,
            labelFormat: 'percent',
            labelPosition: 'left',
            labelAlignment: 'top',
            ...options,
        } as FibChannelOptions;
        this._paneViews = [new FibChannelPaneView(this)];
    }
}

class FibChannelPaneView extends ThreePointDrawingPaneView {
    declare _source: FibChannel;

    constructor(source: FibChannel) {
        super(source);
    }

    renderer(): FibChannelPaneRenderer {
        return new FibChannelPaneRenderer(
            this._p1, this._p2, this._p3,
            this._source._options,
            this._source.hovered);
    }
}

class FibChannelPaneRenderer extends ThreePointDrawingPaneRenderer {
    declare _options: FibChannelOptions;

    constructor(p1: ViewPoint, p2: ViewPoint, p3: ViewPoint,
                options: FibChannelOptions, hovered: boolean) {
        super(p1, p2, p3, options, hovered);
        this._options = options;
    }

    draw(target: CanvasRenderingTarget2D): void {
        target.useBitmapCoordinateSpace((scope) => {
            const scaled = this._scaled(scope);
            if (!scaled) return;
            const { x1, y1, x2, y2, x3, y3 } = scaled;
            const ctx = scope.context;
            const h = scope.horizontalPixelRatio;
            const v = scope.verticalPixelRatio;
            const options = this._options;
            const labelColors = resolveLabelColors(options);
            const ox = x3 - x1;
            const oy = y3 - y1;
            const levels = options.levels?.length
                ? options.levels : DEFAULT_CHANNEL_LEVELS;
            const sorted = [...levels].sort((a, b) => a - b);
            const position = options.labelPosition || 'left';
            const alignment = options.labelAlignment || 'top';
            ctx.font = `${Math.round(options.fontSize * v)}px sans-serif`;
            ctx.textBaseline = 'middle';
            ctx.textAlign = position === 'right' ? 'right'
                : (position === 'center' ? 'center' : 'left');

            for (const rawRatio of sorted) {
                const ratio = options.reverse ? 1 - rawRatio : rawRatio;
                const style = levelStyleFor(options, rawRatio);
                if (style?.visible === false) continue;
                const dx = ox * ratio;
                const dy = oy * ratio;
                ctx.globalAlpha = rawRatio === 0 || rawRatio === 1 ? 1 : 0.62;
                ctx.lineWidth = Math.max(0.5,
                    (style?.lineWidth ?? options.width) * h);
                ctx.strokeStyle = style?.color || options.lineColor;
                setLineStyle(ctx, style?.lineStyle ?? options.lineStyle);
                let sx = x1 + dx;
                let sy = y1 + dy;
                let ex = x2 + dx;
                let ey = y2 + dy;
                if (options.extendLeft || options.extendRight) {
                    const lx = ex - sx;
                    const ly = ey - sy;
                    const len = Math.hypot(lx, ly) || 1;
                    const reach = Math.max(scope.bitmapSize.width,
                        scope.bitmapSize.height) * 2;
                    if (options.extendLeft) {
                        sx -= lx / len * reach;
                        sy -= ly / len * reach;
                    }
                    if (options.extendRight) {
                        ex += lx / len * reach;
                        ey += ly / len * reach;
                    }
                }
                ctx.beginPath();
                ctx.moveTo(sx, sy);
                ctx.lineTo(ex, ey);
                ctx.stroke();
                if (options.showLabels !== false) {
                    const tx = position === 'left' ? Math.min(sx, ex) + 4 * h
                        : (position === 'center' ? (sx + ex) / 2
                            : Math.max(sx, ex) - 4 * h);
                    const ty = alignment === 'bottom' ? sy + 8 * v : sy - 8 * v;
                    ctx.fillStyle = style?.color || labelColors.textColor;
                    ctx.fillText(levelLabel(rawRatio, 0,
                        { ...options, showPrices: false } as any), tx, ty);
                }
            }
            ctx.globalAlpha = 1;
            if (options.showTrendLine !== false) {
                ctx.strokeStyle = options.trendLineColor || options.lineColor;
                ctx.lineWidth = Math.max(0.5,
                    (options.trendLineWidth ?? options.width) * h);
                setLineStyle(ctx, options.trendLineStyle ?? options.lineStyle);
                ctx.beginPath();
                ctx.moveTo(x1, y1);
                ctx.lineTo(x2, y2);
                ctx.stroke();
            }
            if (!this._hovered) return;
            this._drawEndCircle(scope, x1, y1);
            this._drawEndCircle(scope, x2, y2);
            this._drawEndCircle(scope, x3, y3);
        });
    }
}
