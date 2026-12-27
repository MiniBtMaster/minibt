import { CanvasRenderingTarget2D } from 'fancy-canvas';
import { ThreePointDrawingPaneRenderer } from '../drawing/three-point-drawing';
import { ViewPoint } from '../drawing/pane-view';
import { setLineStyle } from '../helpers/canvas-rendering';
import { ChannelOptions } from './channel';

/**
 * 3 点平行通道：
 * p1-p2 是基准线；过 p3 作平行线，p3 决定通道宽度。
 * 平行线在 p1/p2 的 x 范围内与基准线等宽，形成可填充通道。
 */
export class ChannelPaneRenderer extends ThreePointDrawingPaneRenderer {
    declare _options: ChannelOptions;

    constructor(p1: ViewPoint, p2: ViewPoint, p3: ViewPoint,
                options: ChannelOptions, hovered: boolean) {
        super(p1, p2, p3, options, hovered);
    }

    draw(target: CanvasRenderingTarget2D): void {
        target.useBitmapCoordinateSpace((scope) => {
            const scaled = this._scaled(scope);
            if (!scaled) return;
            const { x1, y1, x2, y2, x3, y3 } = scaled;
            const ctx = scope.context;
            const dx = x2 - x1;
            const dy = y2 - y1;
            const slope = Math.abs(dx) > 1e-6 ? dy / dx : 0;
            // 平行线在基准线两端 x 处的 y；过 p3 ✓
            const q1y = y3 + slope * (x1 - x3);
            const q2y = y3 + slope * (x2 - x3);

            if (this._options.fillEnabled) {
                ctx.save();
                if (this._options.fillOpacity !== undefined) {
                    ctx.globalAlpha = Math.max(0, Math.min(1,
                        Number(this._options.fillOpacity)));
                }
                ctx.fillStyle = this._options.fillColor;
                ctx.beginPath();
                ctx.moveTo(x1, y1);
                ctx.lineTo(x2, y2);
                ctx.lineTo(x2, q2y);
                ctx.lineTo(x1, q1y);
                ctx.closePath();
                ctx.fill();
                ctx.restore();
            }

            ctx.lineWidth = this._options.width;
            ctx.strokeStyle = this._options.lineColor;
            setLineStyle(ctx, this._options.lineStyle);
            ctx.beginPath();
            ctx.moveTo(x1, y1);
            ctx.lineTo(x2, y2);
            ctx.moveTo(x1, q1y);
            ctx.lineTo(x2, q2y);
            ctx.stroke();

            // Item 3：通道中轴线 / 文字 ✓
            if ((this._options as any).showMiddleLine) {
                const mx1 = x1, my1 = (y1 + q1y) / 2;
                const mx2 = x2, my2 = (y2 + q2y) / 2;
                this._drawMiddleLine(scope, mx1, my1, mx2, my2);
            }
            if ((this._options as any).text) {
                const left = Math.min(x1, x2);
                const right = Math.max(x1, x2);
                const top = Math.min(y1, q1y, y2, q2y);
                const bottom = Math.max(y1, q1y, y2, q2y);
                this._drawShapeText(scope, left, right, top, bottom,
                    String((this._options as any).text));
            }
            if (!this._hovered) return;
            // O3 通道：基准线两端 + 平行边两端圆环，边中点方形手柄，p3 宽度手柄 ✓
            this._drawHandleRing(scope, x1, y1);
            this._drawHandleRing(scope, x2, y2);
            this._drawHandleRing(scope, x1, q1y);
            this._drawHandleRing(scope, x2, q2y);
            this._drawHandleRing(scope, x3, y3);
            this._drawEdgeHandleSquare(scope, (x1 + x2) / 2, (y1 + y2) / 2);
            this._drawEdgeHandleSquare(scope, (x1 + x2) / 2,
                (q1y + q2y) / 2);
        });
    }
}
