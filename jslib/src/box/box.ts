import {
    MouseEventParams,
} from 'lightweight-charts';

import { Point } from '../drawing/data-source';
import { InteractionState } from '../drawing/drawing';
import { DrawingOptions, defaultOptions } from '../drawing/options';
import { BoxPaneView } from './pane-view';
import { TwoPointDrawing } from '../drawing/two-point-drawing';


export interface BoxOptions extends DrawingOptions {
    fillEnabled: boolean;
    fillColor: string;
}

const defaultBoxOptions = {
    fillEnabled: true,
    fillColor: 'rgba(255, 255, 255, 0.2)',
    ...defaultOptions
}


export class Box extends TwoPointDrawing {
    _type = "Box";
    private _boxEdge: 'left' | 'right' | 'top' | 'bottom' | null = null;

    constructor(
        p1: Point,
        p2: Point,
        options?: Partial<BoxOptions>
    ) {
        super(p1, p2, options);
        this._options = {
            ...defaultBoxOptions,
            ...options,
        }
        this._paneViews = [new BoxPaneView(this)];
    }

    // autoscaleInfo(startTimePoint: Logical, endTimePoint: Logical): AutoscaleInfo | null {
        // const p1Index = this._pointIndex(this._p1);
        // const p2Index = this._pointIndex(this._p2);
        // if (p1Index === null || p2Index === null) return null;
        // if (endTimePoint < p1Index || startTimePoint > p2Index) return null;
        // return {
        //  priceRange: {
        //      minValue: this._minPrice,
        //      maxValue: this._maxPrice,
        //  },
        // };
    // }

    _moveToState(state: InteractionState) {
        switch(state) {
            case InteractionState.NONE:
                document.body.style.cursor = "default";
                this._hovered = false;
                this._boxEdge = null;
                this._unsubscribe("mousedown", this._handleMouseDownInteraction);
                break;

            case InteractionState.HOVERING:
                document.body.style.cursor = "pointer";
                this._hovered = true;
                this._boxEdge = null;
                this._unsubscribe("mouseup", this._handleMouseUpInteraction);
                this._subscribe("mousedown", this._handleMouseDownInteraction)
                this.chart.applyOptions({handleScroll: true});
                break;

            case InteractionState.DRAGGINGP1:
            case InteractionState.DRAGGINGP2:
            case InteractionState.DRAGGINGP3:
            case InteractionState.DRAGGINGP4:
            case InteractionState.DRAGGING:
                document.body.style.cursor = "grabbing";
                document.body.addEventListener("mouseup", this._handleMouseUpInteraction);
                this._subscribe("mouseup", this._handleMouseUpInteraction);
                this.chart.applyOptions({handleScroll: false});
                break;
        }
        this._state = state;
    }

     _onDrag(diff: any) {
        // O3 四边拖动：只移动该边对应的逻辑/价格坐标 ✓
        if (this._state == InteractionState.DRAGGING && this._boxEdge) {
            const a = this.points[0];
            const b = this.points[1];
            if (!a || !b) return;
            const left = Number(a.logical) <= Number(b.logical) ? a : b;
            const right = left === a ? b : a;
            const top = Number(a.price) >= Number(b.price) ? a : b;
            const bottom = top === a ? b : a;
            const edge = this._boxEdge;
            if (edge === 'left') this._addDiffToPoint(left, diff.logical, 0);
            else if (edge === 'right') {
                this._addDiffToPoint(right, diff.logical, 0);
            } else if (edge === 'top') {
                this._addDiffToPoint(top, 0, diff.price);
            } else if (edge === 'bottom') {
                this._addDiffToPoint(bottom, 0, diff.price);
            }
            return;
        }
        if (this._state == InteractionState.DRAGGING || this._state == InteractionState.DRAGGINGP1) {
            this._addDiffToPoint(this.p1, diff.logical, diff.price);
        }
        if (this._state == InteractionState.DRAGGING || this._state == InteractionState.DRAGGINGP2) {
            this._addDiffToPoint(this.p2, diff.logical, diff.price);
        }
        if (this._state != InteractionState.DRAGGING) {
            if (this._state == InteractionState.DRAGGINGP3) {
                this._addDiffToPoint(this.p1, diff.logical, 0);
                this._addDiffToPoint(this.p2, 0, diff.price);
            }
            if (this._state == InteractionState.DRAGGINGP4) {
                this._addDiffToPoint(this.p1, 0, diff.price);
                this._addDiffToPoint(this.p2, diff.logical, 0);
            }
        }
    }

    _hoverCursorAt(param: MouseEventParams): string | null {
        if (!param?.point) return null;
        const p1 = this._paneViews[0]._p1;
        const p2 = this._paneViews[0]._p2;
        if (p1.x === null || p2.x === null || p1.y === null || p2.y === null) {
            return null;
        }
        const hover = param.point;
        const tolerance = 10;
        const x = Number(hover.x), y = Number(hover.y);
        const minX = Math.min(Number(p1.x), Number(p2.x));
        const maxX = Math.max(Number(p1.x), Number(p2.x));
        const minY = Math.min(Number(p1.y), Number(p2.y));
        const maxY = Math.max(Number(p1.y), Number(p2.y));
        const midX = (minX + maxX) / 2;
        const midY = (minY + maxY) / 2;
        if (Math.abs(x - midX) < tolerance
                && (Math.abs(y - minY) < tolerance
                    || Math.abs(y - maxY) < tolerance)) {
            return 'ns-resize';
        }
        if (Math.abs(y - midY) < tolerance
                && (Math.abs(x - minX) < tolerance
                    || Math.abs(x - maxX) < tolerance)) {
            return 'ew-resize';
        }
        const corners = [[p1.x, p1.y], [p2.x, p2.y],
            [p1.x, p2.y], [p2.x, p1.y]];
        for (const [cx, cy] of corners as unknown as Array<[number, number]>) {
            if (Math.abs(x - Number(cx)) < tolerance
                    && Math.abs(y - Number(cy)) < tolerance) {
                return 'crosshair';
            }
        }
        return 'pointer';
    }

    protected _onMouseDown() {
        this._startDragPoint = null;
        const hoverPoint = this._latestHoverPoint;
        const p1  = this._paneViews[0]._p1;
        const p2  = this._paneViews[0]._p2;

        if (p1.x === null || p2.x === null || p1.y === null || p2.y === null) {
            return this._moveToState(InteractionState.DRAGGING);
        }

        const tolerance = 10;
        const midX = (Number(p1.x) + Number(p2.x)) / 2;
        const midY = (Number(p1.y) + Number(p2.y)) / 2;
        const minX = Math.min(Number(p1.x), Number(p2.x));
        const maxX = Math.max(Number(p1.x), Number(p2.x));
        const minY = Math.min(Number(p1.y), Number(p2.y));
        const maxY = Math.max(Number(p1.y), Number(p2.y));
        if (Math.abs(hoverPoint.x-p1.x) < tolerance && Math.abs(hoverPoint.y-p1.y) < tolerance) {
            this._moveToState(InteractionState.DRAGGINGP1)
        }
        else if (Math.abs(hoverPoint.x-p2.x) < tolerance && Math.abs(hoverPoint.y-p2.y) < tolerance) {
            this._moveToState(InteractionState.DRAGGINGP2)
        }
        else if (Math.abs(hoverPoint.x-p1.x) < tolerance && Math.abs(hoverPoint.y-p2.y) < tolerance) {
            this._moveToState(InteractionState.DRAGGINGP3)
        }
        else if (Math.abs(hoverPoint.x-p2.x) < tolerance && Math.abs(hoverPoint.y-p1.y) < tolerance) {
            this._moveToState(InteractionState.DRAGGINGP4)
        }
        else if (Math.abs(hoverPoint.x - midX) < tolerance
                && Math.abs(hoverPoint.y - minY) < tolerance) {
            this._moveToState(InteractionState.DRAGGING);
            this._boxEdge = 'top';
        }
        else if (Math.abs(hoverPoint.x - midX) < tolerance
                && Math.abs(hoverPoint.y - maxY) < tolerance) {
            this._moveToState(InteractionState.DRAGGING);
            this._boxEdge = 'bottom';
        }
        else if (Math.abs(hoverPoint.x - minX) < tolerance
                && Math.abs(hoverPoint.y - midY) < tolerance) {
            this._moveToState(InteractionState.DRAGGING);
            this._boxEdge = 'left';
        }
        else if (Math.abs(hoverPoint.x - maxX) < tolerance
                && Math.abs(hoverPoint.y - midY) < tolerance) {
            this._moveToState(InteractionState.DRAGGING);
            this._boxEdge = 'right';
        }
        else {
            this._moveToState(InteractionState.DRAGGING);
        }
    }

    protected _mouseIsOverDrawing(param: MouseEventParams, tolerance = 4) {
        if (!param.point) return false;

        const x1 = this._paneViews[0]._p1.x;
        const y1 = this._paneViews[0]._p1.y;
        const x2 = this._paneViews[0]._p2.x;
        const y2 = this._paneViews[0]._p2.y;
        if (x1 === null || x2 === null || y1 === null || y2 === null) return false;

        const mouseX = param.point.x;
        const mouseY = param.point.y;

        const mainX = Math.min(x1, x2);
        const mainY = Math.min(y1, y2);

        const width = Math.abs(x1-x2);
        const height = Math.abs(y1-y2);

        const halfTolerance = tolerance/2;

        return mouseX > mainX-halfTolerance && mouseX < mainX+width+halfTolerance &&
            mouseY > mainY-halfTolerance && mouseY < mainY+height+halfTolerance;
    }
}


