import { ViewPoint } from "../drawing/pane-view";
import { CanvasRenderingTarget2D } from "fancy-canvas";
import { TwoPointDrawingPaneRenderer } from "../drawing/pane-renderer";
import { BoxOptions } from "./box";
import { setLineStyle } from "../helpers/canvas-rendering";

export class BoxPaneRenderer extends TwoPointDrawingPaneRenderer {
    declare _options: BoxOptions;

    constructor(p1: ViewPoint, p2: ViewPoint, options: BoxOptions, showCircles: boolean) {
        super(p1, p2, options, showCircles)
    }

    draw(target: CanvasRenderingTarget2D) {
        target.useBitmapCoordinateSpace(scope => {

            const ctx = scope.context;

            const scaled = this._getScaledCoordinates(scope);

            if (!scaled) return;

            ctx.lineWidth = this._options.width;
            ctx.strokeStyle = this._options.lineColor;
            setLineStyle(ctx, this._options.lineStyle)
            const mainX = Math.min(scaled.x1, scaled.x2);
            const mainY = Math.min(scaled.y1, scaled.y2);
            const width = Math.abs(scaled.x1-scaled.x2);
            const height = Math.abs(scaled.y1-scaled.y2);

            ctx.strokeRect(mainX, mainY, width, height);
            if (this._options.fillEnabled !== false) {
                ctx.save();
                if (this._options.fillOpacity !== undefined) {
                    ctx.globalAlpha = Math.max(0, Math.min(1,
                        Number(this._options.fillOpacity)));
                }
                ctx.fillStyle = this._options.fillColor;
                ctx.fillRect(mainX, mainY, width, height);
                ctx.restore();
            }

            // Item 3：中轴线 / 框内文字 ✓
            const midY = mainY + height / 2;
            if ((this._options as any).showMiddleLine) {
                this._drawMiddleLine(scope, mainX, midY,
                    mainX + width, midY);
            }
            if ((this._options as any).text) {
                this._drawShapeText(scope, mainX, mainX + width,
                    mainY, mainY + height,
                    String((this._options as any).text));
            }
            if (!this._hovered) return;
            // O3 矩形四角圆环 + 四边中点方形手柄 ✓
            const corners: Array<[number, number]> = [
                [mainX, mainY], [mainX + width, mainY],
                [mainX + width, mainY + height], [mainX, mainY + height],
            ];
            for (const [cx, cy] of corners) this._drawHandleRing(scope, cx, cy);
            this._drawEdgeHandleSquare(scope, mainX + width / 2, mainY);
            this._drawEdgeHandleSquare(scope, mainX + width,
                mainY + height / 2);
            this._drawEdgeHandleSquare(scope, mainX + width / 2,
                mainY + height);
            this._drawEdgeHandleSquare(scope, mainX, mainY + height / 2);

        });
    }
}