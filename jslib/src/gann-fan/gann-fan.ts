import { Point } from '../drawing/data-source';
import { DrawingOptions } from '../drawing/options';
import { SimpleTwoPointDrawing } from '../drawing/simple-two-point';
import type { LevelDrawingOptions } from '../drawing/level-utils';
import { GannFanPaneView } from './pane-view';
import { MouseEventParams } from 'lightweight-charts';
import { updateConfigurableLevel } from '../drawing/level-utils';
import { pointNearSegment } from '../drawing/hit';

export interface GannFanOptions extends DrawingOptions, LevelDrawingOptions {
    /** slope multipliers relative to the 1x1 line (p1 -> p2) */
    ratios: number[];
    /** how far the fan runs, as multiples of the p1 -> p2 span */
    extension: number;
    highlightColor: string;
    showLabels: boolean;
    textColor: string;
    fontSize: number;
}

export const defaultGannRatios: number[] = [1 / 8, 1 / 4, 1 / 3, 1 / 2, 1, 2, 3, 4, 8];

/** Gann fan: the p1 -> p2 line is the 1x1, plus steeper / shallower rays. */
export class GannFan extends SimpleTwoPointDrawing {
    _type = 'GannFan';
    declare _options: GannFanOptions;

    constructor(p1: Point, p2: Point, options?: Partial<GannFanOptions>) {
        super(p1, p2, options);
        this._options = {
            ...this._options,
            ratios: defaultGannRatios,
            extension: 3,
            highlightColor: '#FF9800',
            showLabels: false,
            textColor: '#9598A1',
            fontSize: 10,
            reverse: false,
            extendLeft: false,
            extendRight: false,
            showLevels: true,
            showTrendLine: true,
            labelPosition: 'right',
            labelAlignment: 'top',
            ...options,
        } as GannFanOptions;
        this._paneViews = [new GannFanPaneView(this)];
    }

    private _dragRatio: number | null = null;

    private _rayYAt(ratio: number, pointerX: number): number | null {
        const view = this._paneViews[0] as any;
        const p1 = view?._p1, p2 = view?._p2;
        if (!p1 || !p2 || p1.x === null || p1.y === null
                || p2.x === null || p2.y === null) return null;
        const x1 = Number(p1.x), y1 = Number(p1.y);
        const x2 = Number(p2.x), y2 = Number(p2.y);
        const dx = x2 - x1;
        if (Math.abs(dx) < 1e-9) return null;
        const dy = (y2 - y1) * (this._options.reverse === true ? -1 : 1);
        const t = (pointerX - x1) / dx;
        return y1 + dy * ratio * t;
    }

    _hoverCursorAt(param: MouseEventParams): string | null {
        if (!param?.point) return null;
        const px = Number(param.point.x), py = Number(param.point.y);
        const ratios = this._options.ratios?.length
            ? this._options.ratios : defaultGannRatios;
        for (const ratio of ratios) {
            const y = this._rayYAt(ratio, px);
            if (y !== null && Math.abs(y - py) <= 7) return 'ns-resize';
        }
        return 'pointer';
    }

    _moveToState(state: any) {
        if (Number(state) === 0 || Number(state) === 1) {
            this._dragRatio = null;
            (this._options as any)._dragHint = null;
        }
        super._moveToState(state);
    }

    protected _onMouseDown() {
        const hover = this._latestHoverPoint;
        if (hover && !this._locked) {
            const px = Number(hover.x), py = Number(hover.y);
            const ratios = this._options.ratios?.length
                ? this._options.ratios : defaultGannRatios;
            let best: { ratio: number; gap: number } | null = null;
            for (const ratio of ratios) {
                const y = this._rayYAt(ratio, px);
                if (y === null) continue;
                const gap = Math.abs(y - py);
                if (gap <= 7 && (!best || gap < best.gap)) {
                    best = { ratio, gap };
                }
            }
            if (best) {
                this._dragRatio = best.ratio;
                (this as any)._dragStartPrice = Number(
                    this._latestHoverPoint?.price ?? 0);
                this._moveToState(2);
                return;
            }
        }
        this._dragRatio = null;
        super._onMouseDown();
    }

    protected _mouseIsOverDrawing(param: MouseEventParams,
                                  tolerance = 5): boolean {
        if (!param.point) return false;
        const view = this._paneViews[0] as any;
        const p1 = view?._p1, p2 = view?._p2;
        if (!p1 || !p2 || p1.x === null || p1.y === null
                || p2.x === null || p2.y === null) return false;
        const start = { x: Number(p1.x), y: Number(p1.y) };
        const end = { x: Number(p2.x), y: Number(p2.y) };
        const tol = tolerance + 2;
        if (pointNearSegment(param.point, start, end, tol)) return true;
        const extension = this._options.extension ?? 3;
        const ratios = this._options.ratios?.length
            ? this._options.ratios : defaultGannRatios;
        const dx = (end.x - start.x) * extension;
        const dy = (end.y - start.y) * extension
            * (this._options.reverse === true ? -1 : 1);
        for (const ratio of ratios) {
            const tip = { x: start.x + dx, y: start.y + dy * ratio };
            if (pointNearSegment(param.point, start, tip, tol)) return true;
        }
        return false;
    }

    _onDrag(diff: any) {
        if (this._dragRatio !== null) {
            const hover = this._latestHoverPoint;
            const view = this._paneViews[0] as any;
            const p1 = view?._p1, p2 = view?._p2;
            if (hover && p1 && p2 && p1.x !== null && p1.y !== null
                    && p2.x !== null && p2.y !== null) {
                const x1 = Number(p1.x), y1 = Number(p1.y);
                const x2 = Number(p2.x), y2 = Number(p2.y);
                const dx = x2 - x1;
                const dy = (y2 - y1) * (this._options.reverse === true ? -1 : 1);
                const t = dx !== 0 ? (Number(hover.x) - x1) / dx : 0;
                if (Math.abs(t) > 1e-6 && Math.abs(dy * t) > 1e-9) {
                    const next = (Number(hover.y) - y1) / (dy * t);
                    if (Number.isFinite(next) && Math.abs(next) > 1e-4) {
                        const patch = updateConfigurableLevel(
                            this._options as any, this._dragRatio,
                            next, 'ratios');
                        if (Object.keys(patch).length) {
                            this.applyOptions(patch as any);
                            this._dragRatio = Math.max(-16,
                                Math.min(16, next));
                            const hoverPrice = Number(
                                (this as any)._latestHoverPoint?.price);
                            (this._options as any)._dragHint = {
                                ratio: this._dragRatio,
                                price: Number.isFinite(hoverPrice)
                                    ? hoverPrice : 0,
                                deltaPrice: Number.isFinite(hoverPrice)
                                    ? hoverPrice - Number((this as any)
                                        ._dragStartPrice ?? hoverPrice) : 0,
                            };
                            this.requestUpdate();
                            this.notifyChange();
                        }
                    }
                    return;
                }
            }
            void diff;
            return;
        }
        super._onDrag(diff);
    }
}

/** '1x1', '2x1', '1x2', ... for a slope multiplier. */
export function gannLabel(ratio: number): string {
    if (Math.abs(ratio - 1) < 1e-9) return '1x1';
    if (ratio > 1) return `${Number(ratio.toFixed(3))}x1`;
    return `1x${Math.round(1 / ratio)}`;
}
