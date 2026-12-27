import { ViewPoint } from "./pane-view";
import { CanvasRenderingTarget2D } from "fancy-canvas";
import { TwoPointDrawingPaneRenderer } from "../drawing/pane-renderer";
import { DrawingOptions } from "../drawing/options";
import { setLineStyle } from "../helpers/canvas-rendering";
import { resolveContrastText, resolveLabelColors } from "../drawing/label-theme";
import { Point, toSeconds } from "../drawing/data-source";
import {
    compactReadoutValue, drawArrowHead, readoutAnchor, readoutAngleDeg,
    readoutParts,
} from "../drawing/readout";

export class TrendLinePaneRenderer extends TwoPointDrawingPaneRenderer {
    private readonly p1: Point | null;
    private readonly p2: Point | null;
    constructor(p1: ViewPoint, p2: ViewPoint, options: DrawingOptions,
                hovered: boolean, point1?: Point | null,
                point2?: Point | null) {
        super(p1, p2, options, hovered);
        this.p1 = point1 || null;
        this.p2 = point2 || null;
    }

    private _duration(): number {
        const t1 = toSeconds(this.p1?.time ?? null);
        const t2 = toSeconds(this.p2?.time ?? null);
        return t1 !== null && t2 !== null ? t2 - t1 : 0;
    }

    draw(target: CanvasRenderingTarget2D) {
        target.useBitmapCoordinateSpace(scope => {
            if (
                this._p1.x === null ||
                this._p1.y === null ||
                this._p2.x === null ||
                this._p2.y === null
            )
                return;
            const ctx = scope.context;
            const h = scope.horizontalPixelRatio;
            const v = scope.verticalPixelRatio;
            const scaled = this._getScaledCoordinates(scope);
            if (!scaled) return;
            const { x1, y1, x2, y2 } = scaled;
            const options = this._options;
            ctx.lineWidth = options.width;
            ctx.strokeStyle = options.lineColor;
            setLineStyle(ctx, options.lineStyle);
            ctx.beginPath();
            ctx.moveTo(x1, y1);
            ctx.lineTo(x2, y2);
            ctx.stroke();
            const arrowSize = 9 * h;
            if (options.startEnd === 'arrow') {
                drawArrowHead(ctx, x2, y2, x1, y1, arrowSize,
                    options.lineColor);
            }
            if (options.endEnd === 'arrow') {
                drawArrowHead(ctx, x1, y1, x2, y2, arrowSize,
                    options.lineColor);
            }
            if (options.showMiddlePoint) {
                ctx.save();
                ctx.beginPath();
                ctx.arc((x1 + x2) / 2, (y1 + y2) / 2, 3.5 * h, 0, Math.PI * 2);
                ctx.fillStyle = options.lineColor;
                ctx.fill();
                ctx.restore();
            }
            const labelColors = resolveLabelColors(options);
            const labelStyle = {
                textColor: labelColors.textColor,
                backgroundColor: labelColors.backgroundColor,
                borderColor: labelColors.borderColor,
                autoBackground: labelColors.autoBackground,
                fontSize: options.fontSize || 11,
            };
            const drawLabel = (text: string, x: number, y: number,
                               align: 'left' | 'center' | 'right' = 'left',
                               color?: string): void => {
                if (!text) return;
                const fontSize = Math.round(labelStyle.fontSize * v);
                ctx.save();
                ctx.font = `${fontSize}px sans-serif`;
                ctx.textBaseline = 'middle';
                ctx.textAlign = 'left';
                const width = ctx.measureText(text).width;
                const pad = 4 * h;
                const height = fontSize + 6 * v;
                let left = x + 6 * h;
                if (align === 'right') left = x - width - pad;
                else if (align === 'center') left = x - width / 2;
                ctx.fillStyle = labelStyle.backgroundColor;
                ctx.fillRect(left - pad, y - height / 2, width + pad * 2, height);
                if (labelStyle.autoBackground) {
                    ctx.strokeStyle = labelStyle.borderColor;
                    ctx.lineWidth = Math.max(1, h * 0.75);
                    ctx.strokeRect(left - pad + 0.5, y - height / 2 + 0.5,
                        Math.max(0, width + pad * 2 - 1),
                        Math.max(0, height - 1));
                }
                ctx.fillStyle = color
                    ? resolveContrastText(color, labelStyle.backgroundColor,
                        labelStyle.textColor)
                    : labelStyle.textColor;
                ctx.fillText(text, left, y);
                ctx.restore();
            };
            if (options.showPriceLabels && this.p1 && this.p2) {
                drawLabel(compactReadoutValue(Number(this.p1.price)), x1,
                    y1 - 10 * v, x1 > scope.bitmapSize.width / 2 ? 'right' : 'left');
                drawLabel(compactReadoutValue(Number(this.p2.price)), x2,
                    y2 - 10 * v, x2 > scope.bitmapSize.width / 2 ? 'right' : 'left');
            }
            const delta = Number(this.p2?.price ?? 0) - Number(this.p1?.price ?? 0);
            const percent = Number(this.p1?.price)
                ? delta / Number(this.p1?.price) * 100 : 0;
            const bars = Math.abs(Math.round(
                Number(this.p2?.logical ?? 0) - Number(this.p1?.logical ?? 0))) + 1;
            const angle = readoutAngleDeg(x1, y1, x2, y2);
            const parts = readoutParts(options, {
                delta, percent, bars, duration: this._duration(), angle,
            });
            if (parts.length && (options.showAlwaysStats !== false || this._hovered)) {
                const anchor = readoutAnchor(options, Math.min(x1, x2),
                    (x1 + x2) / 2, Math.max(x1, x2));
                const t = Math.abs(x2 - x1) < 1e-6 ? 0
                    : Math.max(0, Math.min(1, (anchor.x - x1) / (x2 - x1)));
                const y = y1 + (y2 - y1) * t;
                drawLabel(parts.join(' · '), anchor.x, y - 14 * v,
                    anchor.align);
            }

            if (!this._hovered) return;
            // O3 趋势线端点圆环手柄 ✓
            this._drawHandleRing(scope, x1, y1);
            this._drawHandleRing(scope, x2, y2);
        });
    }
}
