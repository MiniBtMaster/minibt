import { CanvasRenderingTarget2D } from 'fancy-canvas';
import { TwoPointDrawingPaneRenderer } from '../drawing/pane-renderer';
import { ViewPoint } from '../drawing/pane-view';
import { setLineStyle } from '../helpers/canvas-rendering';
import { resolveLabelColors } from '../drawing/label-theme';
import { defaultGannRatios, GannFanOptions, gannLabel } from './gann-fan';
import { levelStyleFor } from '../drawing/level-utils';

export class GannFanPaneRenderer extends TwoPointDrawingPaneRenderer {
    declare _options: GannFanOptions;

    constructor(p1: ViewPoint, p2: ViewPoint, options: GannFanOptions, hovered: boolean) {
        super(p1, p2, options, hovered);
    }

    draw(target: CanvasRenderingTarget2D) {
        target.useBitmapCoordinateSpace(scope => {
            const scaled = this._getScaledCoordinates(scope);
            if (!scaled) return;
            const ctx = scope.context;
            const h = scope.horizontalPixelRatio;
            const v = scope.verticalPixelRatio;
            const { x1, y1, x2, y2 } = scaled;
            const options = this._options;
            const labelColors = resolveLabelColors(options);
            const dx = x2 - x1;
            const dy = (y2 - y1) * (options.reverse === true ? -1 : 1);
            const extension = options.extension ?? 3;
            const ratios = options.ratios?.length ? options.ratios : defaultGannRatios;
            const position = options.labelPosition || 'right';
            const alignment = options.labelAlignment || 'top';

            ctx.font = `${Math.round(options.fontSize * v)}px sans-serif`;
            ctx.textBaseline = 'middle';
            ctx.textAlign = 'left';

            for (const ratio of ratios) {
                const style = levelStyleFor(options, ratio);
                if (style?.visible === false) continue;
                const isOneToOne = Math.abs(ratio - 1) < 1e-9;
                ctx.lineWidth = Math.max(0.5,
                    (style?.lineWidth ?? (isOneToOne
                        ? options.width + 1 : options.width)) * h);
                ctx.strokeStyle = style?.color || (isOneToOne
                    ? options.highlightColor : options.lineColor);
                setLineStyle(ctx, style?.lineStyle ?? options.lineStyle);

                const endX = x1 + dx * extension;
                const endY = y1 + dy * ratio * extension;
                const startX = options.extendLeft
                    ? x1 - dx * extension : x1;
                const startY = options.extendLeft
                    ? y1 - dy * ratio * extension : y1;
                ctx.beginPath();
                ctx.moveTo(startX, startY);
                ctx.lineTo(endX, endY);
                ctx.stroke();

                if (options.showLabels && options.showLevels !== false) {
                    const text = style?.text || gannLabel(ratio);
                    const tx = position === 'left' ? startX - 4 * h
                        : (position === 'center' ? (startX + endX) / 2
                            : endX + 4 * h);
                    const ty = alignment === 'bottom' ? endY + 8 * v : endY - 8 * v;
                    ctx.fillStyle = style?.color || labelColors.textColor;
                    ctx.textAlign = position === 'left' ? 'right'
                        : (position === 'center' ? 'center' : 'left');
                    ctx.fillText(text, tx, ty);
                }
            }

            const hint = (options as any)._dragHint;
            if (hint && Number.isFinite(Number(hint.ratio))) {
                ctx.fillStyle = labelColors.textColor;
                ctx.textAlign = 'left';
                ctx.fillText(`ratio ${Number(hint.ratio).toFixed(3)}`
                    + (Number.isFinite(Number(hint.price))
                        ? ` · ${Number(hint.price).toFixed(3)}` : '')
                    + (Number.isFinite(Number(hint.deltaPrice))
                        && Number(hint.deltaPrice) !== 0
                        ? ` · Δ${Number(hint.deltaPrice).toFixed(3)}` : ''),
                    x1 + dx * extension + 6 * h, y1 + dy
                    * Number(hint.ratio) * extension);
            }
            try {
                const angle = Math.atan2(-(dy), dx) * 180 / Math.PI;
                if (Number.isFinite(angle) && options.showLabels) {
                    ctx.fillStyle = labelColors.textColor;
                    ctx.textAlign = 'left';
                    ctx.fillText(`1x1 ${angle.toFixed(1)}°`,
                        x1 + 6 * h, y1 - 6 * v);
                }
            } catch { /* ignore */ }
            if (!this._hovered) return;
            this._drawHandleRing(scope, x1, y1);
            this._drawHandleRing(scope, x2, y2);
        });
    }
}
