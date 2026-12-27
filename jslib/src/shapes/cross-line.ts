/**
 * 十字线（Cross Line）：单点锚定，横线 + 竖线同时延伸到整个可视区。
 *
 * 复用 RayLine 的一点拖动 / 保存逻辑，只替换绘制器；不重写原有水平射线。
 */
import { CanvasRenderingTarget2D } from 'fancy-canvas';
import { DeepPartial } from 'lightweight-charts';
import { Point } from '../drawing/data-source';
import { DrawingOptions } from '../drawing/options';
import { DrawingPaneRenderer } from '../drawing/pane-renderer';
import { DrawingPaneView, ViewPoint } from '../drawing/pane-view';
import { setLineStyle } from '../helpers/canvas-rendering';
import { RayLine } from '../horizontal-line/ray-line';

class CrossLinePaneView extends DrawingPaneView {
    _point: ViewPoint = { x: null, y: null };
    declare _source: CrossLine;

    constructor(source: CrossLine) {
        super(source);
        this._source = source;
    }

    update(): void {
        const point = this._source._point;
        this._point.x = point.time
            ? this._source.chart.timeScale().timeToCoordinate(point.time)
            : this._source.chart.timeScale().logicalToCoordinate(point.logical);
        this._point.y = this._source.series.priceToCoordinate(point.price);
    }

    renderer(): DrawingPaneRenderer {
        return new CrossLineRenderer(this._point, this._source._options);
    }
}

class CrossLineRenderer extends DrawingPaneRenderer {
    private readonly point: ViewPoint;

    constructor(point: ViewPoint, options: DrawingOptions) {
        super(options);
        this.point = point;
    }

    draw(target: CanvasRenderingTarget2D): void {
        target.useBitmapCoordinateSpace((scope) => {
            if (this.point.x === null || this.point.y === null) return;
            const x = Math.round(this.point.x * scope.horizontalPixelRatio);
            const y = Math.round(this.point.y * scope.verticalPixelRatio);
            const ctx = scope.context;
            ctx.lineWidth = this._options.width;
            ctx.strokeStyle = this._options.lineColor;
            setLineStyle(ctx, this._options.lineStyle);
            ctx.beginPath();
            ctx.moveTo(0, y);
            ctx.lineTo(scope.bitmapSize.width, y);
            ctx.moveTo(x, 0);
            ctx.lineTo(x, scope.bitmapSize.height);
            ctx.stroke();
        });
    }
}

export class CrossLine extends RayLine {
    _type = 'CrossLine';

    constructor(point: Point, options?: DeepPartial<DrawingOptions>) {
        super(point, options || {});
        this._paneViews = [new CrossLinePaneView(this)] as unknown as
            typeof this._paneViews;
    }
}
