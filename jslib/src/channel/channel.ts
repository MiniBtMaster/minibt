import { MouseEventParams } from 'lightweight-charts';
import { Point } from '../drawing/data-source';
import { InteractionState } from '../drawing/drawing';
import { DrawingOptions } from '../drawing/options';
import { ThreePointDrawing } from '../drawing/three-point-drawing';
import { ChannelPaneView } from './pane-view';
import { pointNearPolygon } from '../drawing/hit';

export interface ChannelOptions extends DrawingOptions {
    /** 旧版 2 点通道的默认宽度（兼容已保存布局；3 点后由 p3 决定 ✓） */
    channelOffset?: number;
    fillColor: string;
    fillEnabled: boolean;
}

/**
 * 平行通道（3 点）：
 * - p1 / p2 是基准线；
 * - p3 是平行线上的一点，决定通道宽度。
 *
 * 用户要求：前两次点击画基准线，第 3 次点击处再加一条平行线，这样距离任意可调。
 */
export class ParallelChannel extends ThreePointDrawing {
    _type = 'ParallelChannel';
    declare _options: ChannelOptions;

    private _edgeMode: 'base' | 'parallel' | null = null;

    constructor(p1: Point, p2: Point, p3: Point,
                options?: Partial<ChannelOptions>) {
        super(p1, p2, p3, options);
        this._options = {
            ...this._options,
            channelOffset: 0,
            fillColor: 'rgba(41, 98, 255, 0.12)',
            fillEnabled: true,
            ...options,
        } as ChannelOptions;
        this._paneViews = [new ChannelPaneView(this)];
    }

    private _edgeMidpoints(): {
        base: { x: number; y: number }; parallel: { x: number; y: number };
    } | null {
        const view = this._paneViews[0];
        const p1 = view._p1, p2 = view._p2, p3 = view._p3;
        if (p1.x === null || p1.y === null || p2.x === null
                || p2.y === null || p3.x === null || p3.y === null) {
            return null;
        }
        const x1 = Number(p1.x), y1 = Number(p1.y);
        const x2 = Number(p2.x), y2 = Number(p2.y);
        const x3 = Number(p3.x), y3 = Number(p3.y);
        const dx = x2 - x1;
        const slope = Math.abs(dx) > 1e-6 ? (y2 - y1) / dx : 0;
        const q1y = y3 + slope * (x1 - x3);
        const q2y = y3 + slope * (x2 - x3);
        return {
            base: { x: (x1 + x2) / 2, y: (y1 + y2) / 2 },
            parallel: { x: (x1 + x2) / 2, y: (q1y + q2y) / 2 },
        };
    }

    _hoverCursorAt(param: MouseEventParams): string | null {
        if (!param?.point) return null;
        const mids = this._edgeMidpoints();
        if (!mids) return 'pointer';
        const x = Number(param.point.x), y = Number(param.point.y);
        if (Math.hypot(x - mids.parallel.x, y - mids.parallel.y) < 12) {
            return 'ns-resize';
        }
        if (Math.hypot(x - mids.base.x, y - mids.base.y) < 12) {
            return 'move';
        }
        return 'pointer';
    }

    _moveToState(state: InteractionState) {
        if (state === InteractionState.NONE
                || state === InteractionState.HOVERING) {
            this._edgeMode = null;
        }
        super._moveToState(state);
    }

    protected _mouseIsOverDrawing(param: MouseEventParams,
                                  tolerance = 5): boolean {
        if (!param.point) return false;
        const view = this._paneViews[0] as any;
        const p1 = view?._p1, p2 = view?._p2, p3 = view?._p3;
        if (!p1 || !p2 || !p3
                || [p1.x, p1.y, p2.x, p2.y, p3.x, p3.y]
                    .some((value) => value === null)) {
            return false;
        }
        const x1 = Number(p1.x), y1 = Number(p1.y);
        const x2 = Number(p2.x), y2 = Number(p2.y);
        const x3 = Number(p3.x), y3 = Number(p3.y);
        const dx = x2 - x1;
        const slope = Math.abs(dx) > 1e-6 ? (y2 - y1) / dx : 0;
        const q1y = y3 + slope * (x1 - x3);
        const q2y = y3 + slope * (x2 - x3);
        const polygon = [{ x: x1, y: y1 }, { x: x2, y: y2 },
            { x: x2, y: q2y }, { x: x1, y: q1y }];
        return pointNearPolygon(param.point, polygon, tolerance + 2);
    }

    protected _onMouseDown() {
        const hover = this._latestHoverPoint;
        const mids = this._edgeMidpoints();
        if (hover && mids) {
            const x = Number(hover.x), y = Number(hover.y);
            if (Math.hypot(x - mids.parallel.x, y - mids.parallel.y) < 12) {
                this._edgeMode = 'parallel';
                this._moveToState(InteractionState.DRAGGING);
                return;
            }
            if (Math.hypot(x - mids.base.x, y - mids.base.y) < 12) {
                this._edgeMode = 'base';
                this._moveToState(InteractionState.DRAGGING);
                return;
            }
        }
        this._edgeMode = null;
        super._onMouseDown();
    }

    _onDrag(diff: { logical: number; price: number }) {
        if (this._state === InteractionState.DRAGGING && this._edgeMode) {
            if (this._edgeMode === 'base') {
                for (const point of this.points) {
                    if (point) {
                        this._addDiffToPoint(point, diff.logical, diff.price);
                    }
                }
            } else if (this._edgeMode === 'parallel') {
                this._addDiffToPoint(this.p3, diff.logical, diff.price);
            }
            return;
        }
        super._onDrag(diff);
    }
}
