import { CanvasRenderingTarget2D, BitmapCoordinatesRenderingScope } from 'fancy-canvas';
import { TwoPointDrawingPaneRenderer } from '../drawing/pane-renderer';
import { ViewPoint } from '../drawing/pane-view';
import { MeasureOptions } from './measure';
import { measureExtraParts, readoutParts } from '../drawing/readout';
import { resolveLabelColors } from '../drawing/label-theme';

export class MeasurePaneRenderer extends TwoPointDrawingPaneRenderer {
    declare _options: MeasureOptions;
    private readonly _price1: number;
    private readonly _price2: number;
    private readonly _logical1: number;
    private readonly _logical2: number;
    private readonly _time1: number | null;
    private readonly _time2: number | null;

    constructor(p1: ViewPoint, p2: ViewPoint, options: MeasureOptions, hovered: boolean,
                price1: number, price2: number, logical1: number, logical2: number,
                time1: number | null = null, time2: number | null = null) {
        super(p1, p2, options, hovered);
        this._price1 = price1;
        this._price2 = price2;
        this._logical1 = logical1;
        this._logical2 = logical2;
        this._time1 = time1;
        this._time2 = time2;
    }

    draw(target: CanvasRenderingTarget2D) {
        target.useBitmapCoordinateSpace(scope => {
            if (this._p1.x === null || this._p1.y === null
                    || this._p2.x === null || this._p2.y === null) {
                return;
            }
            const ctx = scope.context;
            const h = scope.horizontalPixelRatio;
            const v = scope.verticalPixelRatio;

            const x1 = Math.round(this._p1.x * h);
            const y1 = Math.round(this._p1.y * v);
            const x2 = Math.round(this._p2.x * h);
            const y2 = Math.round(this._p2.y * v);
            const left = Math.min(x1, x2);
            const right = Math.max(x1, x2);
            const top = Math.min(y1, y2);
            const bottom = Math.max(y1, y2);

            ctx.fillStyle = this._options.fillColor;
            ctx.fillRect(left, top, right - left, bottom - top);

            ctx.setLineDash([]);
            ctx.lineWidth = this._options.width;
            ctx.strokeStyle = this._options.lineColor;
            ctx.strokeRect(left, top, right - left, bottom - top);

            // horizontal guides at both anchors
            ctx.beginPath();
            ctx.moveTo(left, y1);
            ctx.lineTo(right, y1);
            ctx.moveTo(left, y2);
            ctx.lineTo(right, y2);
            ctx.stroke();

            const delta = this._price2 - this._price1;
            const percent = this._price1 !== 0 ? (delta / this._price1) * 100 : 0;
            const bars = Math.round(Math.abs(this._logical2 - this._logical1)) + 1;
            const duration = this._time1 !== null && this._time2 !== null
                ? this._time2 - this._time1 : 0;
            const parts = readoutParts(this._options, {
                delta, percent, bars, duration,
            });
            parts.push(...measureExtraParts(this._options,
                this._price1, this._price2));
            if (parts.length
                    && (this._options.showAlwaysStats !== false || this._hovered)) {
                const pos = String(this._options.statsPosition || 'right');
                const anchorX = pos === 'left' ? left
                    : (pos === 'center' ? (left + right) / 2 : right);
                const align: CanvasTextAlign = pos === 'left' ? 'left'
                    : (pos === 'center' ? 'center' : 'left');
                this._drawLabel(scope, parts.join(' · '), anchorX, y2,
                    align, true);
            }

            if (!this._hovered) return;
            this._drawEndCircle(scope, x1, y1);
            this._drawEndCircle(scope, x2, y2);
        });
    }

    private _drawLabel(scope: BitmapCoordinatesRenderingScope, text: string,
                       x: number, y: number, align: CanvasTextAlign,
                       above: boolean): void {
        const ctx = scope.context;
        const h = scope.horizontalPixelRatio;
        const v = scope.verticalPixelRatio;
        const padding = 4 * h;
        const fontSize = Math.round((this._options.fontSize || 12) * v);
        ctx.font = `${fontSize}px sans-serif`;
        ctx.textBaseline = 'middle';
        ctx.textAlign = 'left';
        const width = ctx.measureText(text).width;
        const boxHeight = fontSize + 6 * v;
        const boxY = above ? y - boxHeight - 2 * v : y + 2 * v;
        let boxX = x + 6 * h;
        if (align === 'right') boxX = x - width - 6 * h;
        else if (align === 'center') boxX = x - width / 2;
        const colors = resolveLabelColors(this._options);
        ctx.fillStyle = colors.backgroundColor;
        ctx.fillRect(boxX - padding, boxY, width + padding * 2, boxHeight);
        if (colors.autoBackground) {
            ctx.strokeStyle = colors.borderColor;
            ctx.lineWidth = Math.max(1, h * 0.75);
            ctx.strokeRect(boxX - padding + 0.5, boxY + 0.5,
                Math.max(0, width + padding * 2 - 1),
                Math.max(0, boxHeight - 1));
        }
        ctx.fillStyle = colors.textColor;
        ctx.fillText(text, boxX, boxY + boxHeight / 2);
    }
}
