import { IPrimitivePaneRenderer } from "lightweight-charts";
import { ViewPoint } from "./pane-view";
import { DrawingOptions } from "./options";
import { resolveLabelColors } from "./label-theme";
import { BitmapCoordinatesRenderingScope, CanvasRenderingTarget2D } from "fancy-canvas";

export abstract class DrawingPaneRenderer implements IPrimitivePaneRenderer {
    _options: DrawingOptions;

    constructor(options: DrawingOptions) {
        this._options = options;
    }

    abstract draw(target: CanvasRenderingTarget2D): void;

    /** O3 端点圆环手柄（外环 + 内点，hover/选中时更清晰）✓ */
    _drawHandleRing(scope: BitmapCoordinatesRenderingScope,
                    x: number, y: number, radius = 5.5) {
        const h = scope.horizontalPixelRatio;
        const v = scope.verticalPixelRatio;
        const r = radius * Math.min(h, v);
        const ctx = scope.context;
        ctx.save();
        ctx.beginPath();
        ctx.arc(x, y, r, 0, 2 * Math.PI);
        ctx.fillStyle = 'rgba(15, 20, 27, .92)';
        ctx.fill();
        ctx.lineWidth = 1.5 * Math.min(h, v);
        ctx.strokeStyle = this._options.lineColor || '#1E80F0';
        ctx.stroke();
        ctx.beginPath();
        ctx.arc(x, y, Math.max(1.5, r * 0.36), 0, 2 * Math.PI);
        ctx.fillStyle = this._options.lineColor || '#1E80F0';
        ctx.fill();
        ctx.restore();
    }

    /** O3 边线中点方形手柄 ✓ */
    _drawEdgeHandleSquare(scope: BitmapCoordinatesRenderingScope,
                          x: number, y: number, size = 7) {
        const h = scope.horizontalPixelRatio;
        const v = scope.verticalPixelRatio;
        const halfW = (size * h) / 2;
        const halfH = (size * v) / 2;
        const ctx = scope.context;
        ctx.save();
        ctx.beginPath();
        ctx.rect(x - halfW, y - halfH, halfW * 2, halfH * 2);
        ctx.fillStyle = 'rgba(15, 20, 27, .92)';
        ctx.fill();
        ctx.lineWidth = 1.5 * Math.min(h, v);
        ctx.strokeStyle = this._options.lineColor || '#1E80F0';
        ctx.stroke();
        ctx.restore();
    }

    /** Item 3：形状/通道内文字（左/中/右 + 上/中/下 + 多行）✓ */
    _drawShapeText(scope: BitmapCoordinatesRenderingScope,
                   left: number, right: number, top: number, bottom: number,
                   text: string): void {
        if (!text) return;
        const options = (this._options || {}) as any;
        const h = scope.horizontalPixelRatio;
        const v = scope.verticalPixelRatio;
        const fontSize = Math.round((Number(options.fontSize) || 11) * v);
        const ctx = scope.context;
        ctx.save();
        ctx.font = `${fontSize}px sans-serif`;
        ctx.textBaseline = 'middle';
        ctx.textAlign = 'left';
        const lines = String(text).split('\n');
        const widths = lines.map((line) => ctx.measureText(line).width);
        const width = Math.max(...widths, 0);
        const pad = 4 * h;
        const lineHeight = fontSize + 2 * v;
        const height = lineHeight * lines.length + 4 * v;
        const align = String(options.textPosition || 'center');
        const vertical = String(options.textVerticalAlignment || 'middle');
        const x = align === 'left' ? left + pad
            : align === 'right' ? right - width - pad
                : (left + right) / 2 - width / 2;
        const yCenter = vertical === 'top' ? top + height / 2 + pad
            : vertical === 'bottom' ? bottom - height / 2 - pad
                : (top + bottom) / 2;
        const yTop = yCenter - height / 2;
        const colors = resolveLabelColors(options);
        if (options.backgroundColor || options.labelBackgroundColor) {
            ctx.fillStyle = colors.backgroundColor;
            ctx.fillRect(x - pad, yTop, width + pad * 2, height);
            if (colors.autoBackground) {
                ctx.strokeStyle = colors.borderColor;
                ctx.lineWidth = Math.max(1, h * 0.75);
                ctx.strokeRect(x - pad + 0.5, yTop + 0.5,
                    Math.max(0, width + pad * 2 - 1),
                    Math.max(0, height - 1));
            }
        }
        ctx.fillStyle = colors.textColor;
        lines.forEach((line, index) => {
            ctx.fillText(line, x, yTop + 2 * v + lineHeight * (index + 0.5));
        });
        ctx.restore();
    }

    /** Item 3：中轴线（参数均为 bitmap 坐标）✓ */
    _drawMiddleLine(scope: BitmapCoordinatesRenderingScope,
                    x1: number, y1: number, x2: number, y2: number): void {
        if (!(this._options as any)?.showMiddleLine) return;
        const h = scope.horizontalPixelRatio;
        const options = this._options as any;
        const ctx = scope.context;
        ctx.save();
        ctx.lineWidth = Math.max(0.5,
            (Number(options.middleLineWidth) || options.width || 1) * h);
        ctx.strokeStyle = options.middleLineColor || options.lineColor;
        const dash = Number(options.middleLineStyle ?? options.lineStyle ?? 0);
        if (dash === 1) ctx.setLineDash([1 * h, 3 * h]);
        else if (dash === 2) ctx.setLineDash([5 * h, 4 * h]);
        else if (dash === 3) ctx.setLineDash([10 * h, 4 * h]);
        else if (dash === 4) ctx.setLineDash([1 * h, 6 * h]);
        else ctx.setLineDash([]);
        ctx.beginPath();
        ctx.moveTo(x1, y1);
        ctx.lineTo(x2, y2);
        ctx.stroke();
        ctx.restore();
    }

}

export abstract class TwoPointDrawingPaneRenderer extends DrawingPaneRenderer {
    _p1: ViewPoint;
    _p2: ViewPoint;
    protected _hovered: boolean;

    constructor(p1: ViewPoint, p2: ViewPoint, options: DrawingOptions, hovered: boolean) {
        super(options);
        this._p1 = p1;
        this._p2 = p2;
        this._hovered = hovered;
    }

    abstract draw(target: CanvasRenderingTarget2D): void;

    _getScaledCoordinates(scope: BitmapCoordinatesRenderingScope) {
        if (this._p1.x === null || this._p1.y === null ||
            this._p2.x === null || this._p2.y === null) return null;
        return {
            x1: Math.round(this._p1.x * scope.horizontalPixelRatio),
            y1: Math.round(this._p1.y * scope.verticalPixelRatio),
            x2: Math.round(this._p2.x * scope.horizontalPixelRatio),
            y2: Math.round(this._p2.y * scope.verticalPixelRatio),
        }
    }

    // _drawTextLabel(scope: BitmapCoordinatesRenderingScope, text: string, x: number, y: number, left: boolean) {
    //  scope.context.font = '24px Arial';
    //  scope.context.beginPath();
    //  const offset = 5 * scope.horizontalPixelRatio;
    //  const textWidth = scope.context.measureText(text);
    //  const leftAdjustment = left ? textWidth.width + offset * 4 : 0;
    //  scope.context.fillStyle = this._options.labelBackgroundColor;
    //  scope.context.roundRect(x + offset - leftAdjustment, y - 24, textWidth.width + offset * 2,  24 + offset, 5);
    //  scope.context.fill();
    //  scope.context.beginPath();
    //  scope.context.fillStyle = this._options.labelTextColor;
    //  scope.context.fillText(text, x + offset * 2 - leftAdjustment, y);
    // }

    _drawEndCircle(scope: BitmapCoordinatesRenderingScope, x: number, y: number) {
        const radius = 9
        scope.context.fillStyle = '#000';
        scope.context.beginPath();
        scope.context.arc(x, y, radius, 0, 2 * Math.PI);
        scope.context.stroke();
        scope.context.fill();
        // scope.context.strokeStyle = this._options.lineColor;
    }
}