import { CanvasRenderingTarget2D } from 'fancy-canvas';
import { ThreePointDrawingPaneRenderer } from '../drawing/three-point-drawing';
import { ViewPoint } from '../drawing/pane-view';
import { setLineStyle } from '../helpers/canvas-rendering';
import { resolveLabelColors } from '../drawing/label-theme';
import { FibonacciExtensionOptions } from './fibonacci-extension';
import { ExtensionLevel } from './pane-view';
import { levelLabel, levelStyleFor } from '../drawing/level-utils';

export class FibonacciExtensionPaneRenderer extends ThreePointDrawingPaneRenderer {
    declare _options: FibonacciExtensionOptions;
    private readonly _levels: ExtensionLevel[];

    constructor(p1: ViewPoint, p2: ViewPoint, p3: ViewPoint, options: FibonacciExtensionOptions,
                hovered: boolean, levels: ExtensionLevel[]) {
        super(p1, p2, p3, options, hovered);
        this._levels = levels;
    }

    draw(target: CanvasRenderingTarget2D) {
        target.useBitmapCoordinateSpace(scope => {
            const scaled = this._scaled(scope);
            if (!scaled) return;
            const ctx = scope.context;
            const h = scope.horizontalPixelRatio;
            const v = scope.verticalPixelRatio;
            const { x1, y1, x2, y2, x3, y3 } = scaled;
            const options = this._options;
            const labelColors = resolveLabelColors(options);
            const span = Math.max(x1, x2, x3) - Math.min(x1, x2, x3);
            const left = options.extendLeft ? 0 : Math.min(x1, x2, x3);
            const right = options.extendRight ? scope.bitmapSize.width
                : Math.max(x1, x2, x3) + span * (options.extension ?? 0.5);

            if (options.fillBackground === true
                    && options.showBackground !== false) {
                const ys = this._levels.map((level) =>
                    level.ratio === 0 ? y3 : (level.y === null ? null : level.y * v))
                    .filter((y): y is number => y !== null)
                    .sort((a, b) => a - b);
                for (let i = 0; i < ys.length - 1; i += 1) {
                    ctx.fillStyle = options.backgroundColor || 'rgba(41,98,255,.06)';
                    ctx.fillRect(left, ys[i], right - left, ys[i + 1] - ys[i]);
                }
            }

            if (options.showTrendLine !== false) {
                ctx.lineWidth = Math.max(0.5,
                    (options.trendLineWidth ?? options.width) * h);
                ctx.strokeStyle = options.trendLineColor || options.lineColor;
                setLineStyle(ctx, options.trendLineStyle ?? options.lineStyle);
                ctx.beginPath();
                ctx.moveTo(x1, y1);
                ctx.lineTo(x2, y2);
                ctx.lineTo(x3, y3);
                ctx.stroke();
            }

            const position = options.labelPosition || 'left';
            const alignment = options.labelAlignment || 'top';
            ctx.font = `${Math.round(options.fontSize * v)}px sans-serif`;
            ctx.textBaseline = 'middle';
            ctx.textAlign = position === 'right' ? 'right'
                : (position === 'center' ? 'center' : 'left');

            for (const level of this._levels) {
                const style = levelStyleFor(options, level.ratio);
                if (style?.visible === false) continue;
                const y = level.ratio === 0 ? y3
                    : (level.y === null ? null : level.y * v);
                if (y === null) continue;
                ctx.lineWidth = Math.max(0.5,
                    (style?.lineWidth ?? options.width) * h);
                ctx.strokeStyle = style?.color || options.lineColor;
                setLineStyle(ctx, style?.lineStyle ?? options.lineStyle);
                ctx.beginPath();
                ctx.moveTo(left, y);
                ctx.lineTo(right, y);
                ctx.stroke();
                if (options.showLabels !== false) {
                    const tx = position === 'left' ? left + 4 * h
                        : (position === 'center' ? (left + right) / 2
                            : right - 4 * h);
                    const ty = alignment === 'bottom' ? y + 8 * v : y - 8 * v;
                    ctx.fillStyle = style?.color || labelColors.textColor;
                    ctx.fillText(levelLabel(level.ratio, level.price,
                        options as any), tx, ty);
                }
            }

            const hint = (options as any)._dragHint;
            if (hint && Number.isFinite(Number(hint.ratio))) {
                ctx.fillStyle = '#f5a623';
                const row = this._levels.find((item: any) =>
                    Math.abs(Number(item.ratio) - Number(hint.ratio))
                        < 1e-3);
                const y = row?.y ?? y1;
                ctx.fillText(`ratio ${Number(hint.ratio).toFixed(3)}`
                    + (Number.isFinite(Number(hint.price))
                        ? ` · ${Number(hint.price).toFixed(3)}` : '')
                    + (Number.isFinite(Number(hint.deltaPrice))
                        && Number(hint.deltaPrice) !== 0
                        ? ` · Δ${Number(hint.deltaPrice).toFixed(3)}` : ''),
                    (x1 + 12), y);
            }
            if (!this._hovered) return;
            this._drawHandleRing(scope, x1, y1);
            this._drawHandleRing(scope, x2, y2);
            this._drawHandleRing(scope, x3, y3);
        });
    }
}
