import { Point } from '../drawing/data-source';
import { DrawingOptions } from '../drawing/options';
import { SimpleTwoPointDrawing } from '../drawing/simple-two-point';
import type { LevelDrawingOptions } from '../drawing/level-utils';
import { FibonacciPaneView } from './pane-view';
import { MouseEventParams } from 'lightweight-charts';
import {
    nearestLevelIndex, updateConfigurableLevel,
} from '../drawing/level-utils';

export interface FibonacciOptions extends DrawingOptions, LevelDrawingOptions {
    /** Retracement ratios (0 = second point, 1 = first point). */
    levels: number[];
    showLabels: boolean;
    fillBackground: boolean;
    backgroundColor: string;
    textColor: string;
    fontSize: number;
}

export const defaultFibonacciLevels: number[] = [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1];

export class FibonacciRetracement extends SimpleTwoPointDrawing {
    _type = 'FibonacciRetracement';
    declare _options: FibonacciOptions;

    constructor(p1: Point, p2: Point, options?: Partial<FibonacciOptions>) {
        super(p1, p2, options);
        this._options = {
            ...this._options,
            levels: defaultFibonacciLevels,
            showLabels: true,
            fillBackground: true,
            backgroundColor: 'rgba(41, 98, 255, 0.08)',
            textColor: '#9598A1',
            fontSize: 11,
            reverse: false,
            extendLeft: false,
            extendRight: false,
            logLevels: false,
            showBackground: true,
            showLevels: true,
            showPrices: true,
            showTrendLine: true,
            labelFormat: 'percent',
            labelPosition: 'left',
            labelAlignment: 'top',
            ...options,
        } as FibonacciOptions;
        this._paneViews = [new FibonacciPaneView(this)];
    }

    private _dragLevelRatio: number | null = null;

    private _levelPoints(): { a: number; b: number;
        aPrice: number; bPrice: number } | null {
        const view = this._paneViews[0] as any;
        const p1 = view?._p1, p2 = view?._p2;
        if (!p1 || !p2 || p1.y === null || p2.y === null
                || !this.p1 || !this.p2) return null;
        const reverse = this._options.reverse === true;
        return reverse
            ? { a: Number(p2.y), b: Number(p1.y),
                aPrice: this.p2.price, bPrice: this.p1.price }
            : { a: Number(p1.y), b: Number(p2.y),
                aPrice: this.p1.price, bPrice: this.p2.price };
    }

    _hoverCursorAt(param: MouseEventParams): string | null {
        if (!param?.point) return null;
        const geo = this._levelPoints();
        if (!geo) return 'pointer';
        const levels = this._options.levels?.length
            ? this._options.levels : defaultFibonacciLevels;
        const yOf = (ratio: number) => geo.a + (geo.b - geo.a) * ratio;
        return nearestLevelIndex(levels, yOf, Number(param.point.y)) !== null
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
        const geo = this._levelPoints();
        if (hover && geo && !this._locked) {
            const levels = this._options.levels?.length
                ? this._options.levels : defaultFibonacciLevels;
            const yOf = (ratio: number) => geo.a + (geo.b - geo.a) * ratio;
            const index = nearestLevelIndex(levels, yOf, Number(hover.y));
            if (index !== null) {
                this._dragLevelRatio = [...levels].sort((a, b) => a - b)[index];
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
            const geo = this._levelPoints();
            const span = geo ? geo.bPrice - geo.aPrice : 0;
            if (geo && Math.abs(span) > 1e-12) {
                const delta = Number(diff.price || 0) / span;
                const next = this._dragLevelRatio + delta;
                const patch = updateConfigurableLevel(
                    this._options as any, this._dragLevelRatio, next);
                if (Object.keys(patch).length) {
                    this.applyOptions(patch as any);
                    this._dragLevelRatio = Number(
                        Math.max(-16, Math.min(16, next)));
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
