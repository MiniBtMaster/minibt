import { Point } from '../drawing/data-source';
import { DrawingOptions } from '../drawing/options';
import { ThreePointDrawing } from '../drawing/three-point-drawing';
import type { LevelDrawingOptions } from '../drawing/level-utils';
import { FibonacciExtensionPaneView } from './pane-view';
import { MouseEventParams } from 'lightweight-charts';
import {
    nearestLevelIndex, updateConfigurableLevel,
} from '../drawing/level-utils';

export interface FibonacciExtensionOptions extends DrawingOptions, LevelDrawingOptions {
    /** extension ratios applied to the A->B move, projected from C */
    levels: number[];
    showLabels: boolean;
    textColor: string;
    backgroundColor: string;
    fontSize: number;
    /** how far past the last anchor the lines run, as a fraction of the span */
    extension: number;
}

export const defaultExtensionLevels: number[] = [0, 0.382, 0.618, 1, 1.272, 1.618, 2, 2.618];

/**
 * Fibonacci extension: `p1`/`p2` define the impulse leg, `p3` the retracement
 * point the extension levels are projected from.
 */
export class FibonacciExtension extends ThreePointDrawing {
    _type = 'FibonacciExtension';
    declare _options: FibonacciExtensionOptions;

    constructor(p1: Point, p2: Point, p3: Point, options?: Partial<FibonacciExtensionOptions>) {
        super(p1, p2, p3, options);
        this._options = {
            ...this._options,
            levels: defaultExtensionLevels,
            showLabels: true,
            textColor: '#9598A1',
            backgroundColor: 'rgba(41, 98, 255, 0.08)',
            fontSize: 11,
            extension: 0.5,
            reverse: false,
            extendLeft: false,
            extendRight: false,
            logLevels: false,
            showBackground: false,
            fillBackground: false,
            showLevels: true,
            showPrices: true,
            showTrendLine: true,
            labelFormat: 'percent',
            labelPosition: 'left',
            labelAlignment: 'top',
            ...options,
        } as FibonacciExtensionOptions;
        this._paneViews = [new FibonacciExtensionPaneView(this)];
    }

    private _dragLevelRatio: number | null = null;

    private _extensionLevels(): Array<{ ratio: number; y: number }> {
        const view = this._paneViews[0] as any;
        return (view?._levels || []).filter((row: any) =>
            Number.isFinite(Number(row?.y)));
    }

    _hoverCursorAt(param: MouseEventParams): string | null {
        if (!param?.point) return null;
        const rows = this._extensionLevels();
        const y = Number(param.point.y);
        return rows.some((row) => Math.abs(row.y - y) <= 7)
            ? 'ns-resize' : 'pointer';
    }

    _moveToState(state: any) {
        if (Number(state) === 0 || Number(state) === 1) {
            this._dragLevelRatio = null;
            (this._options as any)._dragHint = null;
        }
        super._moveToState(state);
    }

    protected _onMouseDown() {
        const hover = this._latestHoverPoint;
        if (hover && !this._locked) {
            const rows = this._extensionLevels();
            const y = Number(hover.y);
            let best: { ratio: number; gap: number } | null = null;
            for (const row of rows) {
                const gap = Math.abs(row.y - y);
                if (gap <= 7 && (!best || gap < best.gap)) {
                    best = { ratio: row.ratio, gap };
                }
            }
            if (best) {
                this._dragLevelRatio = best.ratio;
                (this as any)._dragStartPrice = Number(
                    this._latestHoverPoint?.price ?? 0);
                this._moveToState(2);
                return;
            }
        }
        this._dragLevelRatio = null;
        super._onMouseDown();
    }

    _onDrag(diff: any) {
        if (this._dragLevelRatio !== null) {
            const delta = (this.p2.price - this.p1.price)
                * (this._options.reverse === true ? -1 : 1);
            if (Math.abs(delta) > 1e-12) {
                const next = this._dragLevelRatio
                    + Number(diff.price || 0) / delta;
                const patch = updateConfigurableLevel(
                    this._options as any, this._dragLevelRatio, next);
                if (Object.keys(patch).length) {
                    this.applyOptions(patch as any);
                    this._dragLevelRatio = Math.max(-16, Math.min(16, next));
                    const hoverPrice = Number(
                        (this as any)._latestHoverPoint?.price);
                    (this._options as any)._dragHint = {
                        ratio: this._dragLevelRatio,
                        price: Number.isFinite(hoverPrice) ? hoverPrice : 0,
                        deltaPrice: Number.isFinite(hoverPrice)
                            ? hoverPrice - Number((this as any)._dragStartPrice
                                ?? hoverPrice) : 0,
                    };
                    this.requestUpdate();
                    this.notifyChange();
                }
                return;
            }
        }
        super._onDrag(diff);
    }
}
