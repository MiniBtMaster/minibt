import { MouseEventParams } from 'lightweight-charts';
import { DiffPoint, Point } from './data-source';
import { InteractionState } from './drawing';
import { TwoPointDrawing } from './two-point-drawing';
import { pointNearSegment } from './hit';

/**
 * A two-point drawing with the standard interactions (hover / drag body /
 * drag either endpoint). TrendLine and Box each re-implement this; new
 * drawing types can just extend this class.
 */
export abstract class SimpleTwoPointDrawing extends TwoPointDrawing {
    constructor(p1: Point, p2: Point, options?: Partial<import('./options').DrawingOptions>) {
        super(p1, p2, options);
    }

    _moveToState(state: InteractionState) {
        switch (state) {
            case InteractionState.NONE:
                document.body.style.cursor = 'default';
                this._hovered = false;
                this.requestUpdate();
                this._unsubscribe('mousedown', this._handleMouseDownInteraction);
                break;

            case InteractionState.HOVERING:
                document.body.style.cursor = 'pointer';
                this._hovered = true;
                this.requestUpdate();
                this._subscribe('mousedown', this._handleMouseDownInteraction);
                this._unsubscribe('mouseup', this._handleMouseUpInteraction);
                this.chart.applyOptions({ handleScroll: true });
                break;

            case InteractionState.DRAGGINGP1:
            case InteractionState.DRAGGINGP2:
            case InteractionState.DRAGGING:
                document.body.style.cursor = 'grabbing';
                this._subscribe('mouseup', this._handleMouseUpInteraction);
                this.chart.applyOptions({ handleScroll: false });
                break;
        }
        this._state = state;
    }

    _onDrag(diff: DiffPoint) {
        if (this._state === InteractionState.DRAGGING || this._state === InteractionState.DRAGGINGP1) {
            this._addDiffToPoint(this.p1, diff.logical, diff.price);
        }
        if (this._state === InteractionState.DRAGGING || this._state === InteractionState.DRAGGINGP2) {
            this._addDiffToPoint(this.p2, diff.logical, diff.price);
        }
    }

    protected _onMouseDown() {
        this._startDragPoint = null;
        const hoverPoint = this._latestHoverPoint;
        if (!hoverPoint) return;
        const p1 = this._paneViews[0]._p1;
        const p2 = this._paneViews[0]._p2;
        if (p1.x === null || p2.x === null || p1.y === null || p2.y === null) {
            return this._moveToState(InteractionState.DRAGGING);
        }
        const tolerance = 10;
        if (Math.abs(hoverPoint.x - p1.x) < tolerance && Math.abs(hoverPoint.y - p1.y) < tolerance) {
            this._moveToState(InteractionState.DRAGGINGP1);
        } else if (Math.abs(hoverPoint.x - p2.x) < tolerance && Math.abs(hoverPoint.y - p2.y) < tolerance) {
            this._moveToState(InteractionState.DRAGGINGP2);
        } else {
            this._moveToState(InteractionState.DRAGGING);
        }
    }

    protected _mouseIsOverDrawing(param: MouseEventParams, tolerance = 4) {
        if (!param.point) return false;
        let views: any;
        try { views = this._paneViews[0]; } catch { views = null; }
        const x1 = Number(views?._p1?.x), y1 = Number(views?._p1?.y);
        const x2 = Number(views?._p2?.x), y2 = Number(views?._p2?.y);
        if (!Number.isFinite(x1) || !Number.isFinite(y1)
                || !Number.isFinite(x2) || !Number.isFinite(y2)) return false;
        const point = param.point;
        const type = String((this as any)._type || '');
        const lineTypes = new Set(['InfoLine', 'TrendAngle', 'TrendRay',
            'CalloutDrawing', 'LineBrush', 'AnchoredText']);
        if (lineTypes.has(type)) {
            const tol = Math.max(6, tolerance + 2);
            if (pointNearSegment(point, { x: x1, y: y1 },
                { x: x2, y: y2 }, tol)) return true;
            if (Math.hypot(point.x - x1, point.y - y1) <= tol
                    || Math.hypot(point.x - x2, point.y - y2) <= tol) {
                return true;
            }
            if (type === 'TrendRay') {
                // 从 p1 经过 p2 向外无限延伸 ✓
                const dx = x2 - x1, dy = y2 - y1;
                const len = Math.hypot(dx, dy) || 1;
                const ux = dx / len, uy = dy / len;
                const proj = (point.x - x1) * ux + (point.y - y1) * uy;
                if (proj >= 0) {
                    const dist = Math.abs((point.x - x1) * uy
                        - (point.y - y1) * ux);
                    if (dist <= tol) return true;
                }
            }
            // 文字标签区域（避免必须精确点中细线）✓
            if (type === 'InfoLine') {
                const mx = (x1 + x2) / 2, my = (y1 + y2) / 2;
                if (Math.abs(point.x - mx) <= 180
                        && Math.abs(point.y - my) <= 18) return true;
            } else if (type === 'TrendAngle') {
                if (point.x >= x1 - 12 && point.x <= x1 + 64
                        && point.y >= y1 - 34 && point.y <= y1 - 6) {
                    return true;
                }
            } else {
                const w = Math.min(260, Math.max(80,
                    String((this as any)._options?.text || '').length * 10 + 28));
                if (point.x >= x2 - 10 && point.x <= x2 + w
                        && point.y >= y2 - 30 && point.y <= y2 + 26) {
                    return true;
                }
            }
            return false;
        }
        // 区域型工具（Fib / Gann / Position / Shape 等）沿用包围盒命中 ✓
        const half = tolerance / 2;
        const left = Math.min(x1, x2) - half;
        const right = Math.max(x1, x2) + half;
        const top = Math.min(y1, y2) - half;
        const bottom = Math.max(y1, y2) + half;
        return point.x > left && point.x < right
            && point.y > top && point.y < bottom;
    }
}
