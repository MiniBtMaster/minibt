import { Coordinate, IPrimitivePaneView } from 'lightweight-charts';
import { Drawing } from './drawing';
import { Point } from './data-source';
import { DrawingPaneRenderer } from './pane-renderer';
import { TwoPointDrawing } from './two-point-drawing';


export abstract class DrawingPaneView implements IPrimitivePaneView {
    _source: Drawing;

    constructor(source: Drawing) {
        this._source = source;
    }

    abstract update(): void;
    abstract renderer(): DrawingPaneRenderer;
}

export interface ViewPoint {
    x: Coordinate | null;
    y: Coordinate | null;
}

export abstract class TwoPointDrawingPaneView extends DrawingPaneView {
    _p1: ViewPoint = { x: null, y: null };
    _p2: ViewPoint = { x: null, y: null };
    private _updateSig = '';

    _source: TwoPointDrawing;

    constructor(source: TwoPointDrawing) {
        super(source);
        this._source = source;
    }

    update() {
        if (!this._source.p1 || !this._source.p2) return;
        const p1 = this._source.p1, p2 = this._source.p2;
        let range = '';
        try {
            const vr = this._source.chart.timeScale()
                .getVisibleLogicalRange?.();
            range = vr ? `${vr.from}:${vr.to}` : '';
        } catch { /* ignore */ }
        const sig = [p1.logical, p1.price, p1.time,
            p2.logical, p2.price, p2.time, range].join('|');
        if (sig === this._updateSig) return;
        this._updateSig = sig;
        const series = this._source.series;
        const y1 = series.priceToCoordinate(p1.price);
        const y2 = series.priceToCoordinate(p2.price);
        const x1 = this._getX(p1);
        const x2 = this._getX(p2);
        this._p1 = { x: x1, y: y1 };
        this._p2 = { x: x2, y: y2 };
    }

    abstract renderer(): DrawingPaneRenderer;

    _getX(p: Point) {
        const timeScale = this._source.chart.timeScale();
        return timeScale.logicalToCoordinate(p.logical);
    }
}
