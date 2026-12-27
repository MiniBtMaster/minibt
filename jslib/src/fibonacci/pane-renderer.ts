import { CanvasRenderingTarget2D } from 'fancy-canvas';
import { TwoPointDrawingPaneRenderer } from '../drawing/pane-renderer';
import { ViewPoint } from '../drawing/pane-view';
import { setLineStyle } from '../helpers/canvas-rendering';
import { resolveLabelColors } from '../drawing/label-theme';
import { defaultFibonacciLevels, FibonacciOptions } from './fibonacci';
import {
    levelLabel, levelPrice, levelStyleFor, type LevelDrawingOptions,
} from '../drawing/level-utils';

export class FibonacciPaneRenderer extends TwoPointDrawingPaneRenderer {
    declare _options: FibonacciOptions & LevelDrawingOptions;
    private readonly _price1: number;
    private readonly _price2: number;

    constructor(p1: ViewPoint, p2: ViewPoint, options: FibonacciOptions, hovered: boolean,
                price1: number, price2: number) {
        super(p1, p2, options, hovered);
        this._price1 = price1;
        this._price2 = price2;
    }

    draw(target: CanvasRenderingTarget2D) {
        target.useBitmapCoordinateSpace(scope => {
            if (this._p1.x === null || this._p1.y === null || this._p2.x === null || this._p2.y === null) {
                return;
            }
            const ctx = scope.context;
            const h = scope.horizontalPixelRatio;
            const v = scope.verticalPixelRatio;

            const x1 = Math.round(this._p1.x * h);
            const y1 = Math.round(this._p1.y * v);
            const x2 = Math.round(this._p2.x * h);
            const y2 = Math.round(this._p2.y * v);
            const options = this._options as FibonacciOptions & LevelDrawingOptions;
            const labelColors = resolveLabelColors(options);
            const reverse = options.reverse === true;
            const left = options.extendLeft ? 0 : Math.min(x1, x2);
            const right = options.extendRight
                ? scope.bitmapSize.width : Math.max(x1, x2);
            const a = reverse ? { y: y2, price: this._price2 } : { y: y1, price: this._price1 };
            const b = reverse ? { y: y1, price: this._price1 } : { y: y2, price: this._price2 };
            const levels = options.levels && options.levels.length
                ? options.levels : defaultFibonacciLevels;
            const sorted = [...levels].sort((x, y) => x - y);
            const yOf = (ratio: number): number =>
                Math.round(a.y + (b.y - a.y) * ratio);
            const priceOf = (ratio: number): number => {
                const r = Number(ratio);
                if (options.logLevels && a.price > 0 && b.price > 0) {
                    return Math.exp(Math.log(a.price) * (1 - r)
                        + Math.log(b.price) * r);
                }
                return a.price + (b.price - a.price) * r;
            };

            const fillEnabled = options.fillBackground !== false
                && options.showBackground !== false;
            if (fillEnabled) {
                for (let i = 0; i < sorted.length - 1; i += 1) {
                    const top = yOf(sorted[i + 1]);
                    const bottom = yOf(sorted[i]);
                    ctx.fillStyle = options.backgroundColor;
                    ctx.fillRect(left, Math.min(top, bottom), right - left,
                        Math.max(Math.abs(bottom - top), 0));
                }
            }

            const position = options.labelPosition || 'left';
            const alignment = options.labelAlignment || 'top';
            ctx.font = `${Math.round(options.fontSize * v)}px sans-serif`;
            ctx.textBaseline = 'middle';
            ctx.textAlign = position === 'right' ? 'right'
                : (position === 'center' ? 'center' : 'left');

            for (const ratio of sorted) {
                const style = levelStyleFor(options, ratio);
                if (style?.visible === false) continue;
                const y = yOf(ratio);
                ctx.strokeStyle = style?.color || options.lineColor;
                ctx.lineWidth = Math.max(0.5,
                    (style?.lineWidth ?? options.width) * h);
                setLineStyle(ctx, style?.lineStyle ?? options.lineStyle);
                ctx.beginPath();
                ctx.moveTo(left, y);
                ctx.lineTo(right, y);
                ctx.stroke();
                if (options.showLabels !== false) {
                    const price = priceOf(ratio);
                    const label = levelLabel(ratio, price, options);
                    const tx = position === 'left' ? left + 4 * h
                        : (position === 'center' ? (left + right) / 2
                            : right - 4 * h);
                    const ty = alignment === 'bottom' ? y + 8 * v : y - 8 * v;
                    ctx.fillStyle = style?.color || labelColors.textColor;
                    ctx.fillText(label, tx, ty);
                }
            }

            const hint = (options as any)._dragHint;
            if (hint && Number.isFinite(Number(hint.ratio))) {
                const yHint = yOf(Number(hint.ratio));
                ctx.fillStyle = '#f5a623';
                ctx.fillText(`ratio ${Number(hint.ratio).toFixed(3)}`
                    + (Number.isFinite(Number(hint.price))
                        ? ` · ${Number(hint.price).toFixed(3)}` : '')
                    + (Number.isFinite(Number(hint.deltaPrice))
                        && Number(hint.deltaPrice) !== 0
                        ? ` · Δ${Number(hint.deltaPrice).toFixed(3)}` : ''),
                    (left + right) / 2, yHint - 10 * v);
            }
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
            this._drawHandleRing(scope, x1, y1);
            this._drawHandleRing(scope, x2, y2);
        });
    }
}
