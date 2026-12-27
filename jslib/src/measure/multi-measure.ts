/** Item 6：多段测量（连续测量总涨跌幅 / 总 K 线 / 总成交量）✓ */
import { CanvasRenderingTarget2D } from 'fancy-canvas';
import { Point } from '../drawing/data-source';
import { DrawingPaneRenderer } from '../drawing/pane-renderer';
import { MultiPointDrawing, MultiPointDrawingPaneView } from '../shapes/extra-tools';
import { readoutParts, measureExtraParts, compactReadoutValue } from '../drawing/readout';
import { type ExtraToolOptions } from '../shapes/extra-tools';
import { resolveLabelColors } from '../drawing/label-theme';

class MultiMeasurePaneView extends MultiPointDrawingPaneView {
    declare _source: MultiMeasure;
    renderer(): DrawingPaneRenderer {
        return new MultiMeasureRenderer(this._source, this.views);
    }
}

class MultiMeasureRenderer extends DrawingPaneRenderer {
    declare _options: ExtraToolOptions;
    constructor(private readonly source: MultiMeasure,
                private readonly views: Array<{ x: any; y: any }>) {
        super(source._options);
        this._options = source._options;
    }

    draw(target: CanvasRenderingTarget2D): void {
        target.useBitmapCoordinateSpace((scope) => {
            const h = scope.horizontalPixelRatio;
            const v = scope.verticalPixelRatio;
            const pts = this.views
                .filter((p) => p.x !== null && p.y !== null)
                .map((p) => ({ x: Number(p.x) * h, y: Number(p.y) * v }));
            if (pts.length < 2) return;
            const ctx = scope.context;
            const colors = resolveLabelColors(this._options);
            ctx.save();
            ctx.lineWidth = Math.max(1, Number(this._options.width) || 2) * h;
            ctx.strokeStyle = this._options.lineColor || '#1E80F0';
            ctx.fillStyle = this._options.fillColor
                || 'rgba(41,98,255,.12)';
            for (let i = 1; i < pts.length; i += 1) {
                const a = pts[i - 1], b = pts[i];
                ctx.fillRect(Math.min(a.x, b.x), Math.min(a.y, b.y),
                    Math.abs(b.x - a.x), Math.abs(b.y - a.y));
                ctx.beginPath();
                ctx.moveTo(a.x, a.y);
                ctx.lineTo(b.x, b.y);
                ctx.stroke();
                const segPoints = (this.source.points || []).filter(Boolean) as Point[];
                if (segPoints[i - 1] && segPoints[i]) {
                    const delta = Number(segPoints[i].price)
                        - Number(segPoints[i - 1].price);
                    const pct = Number(segPoints[i - 1].price)
                        ? delta / Number(segPoints[i - 1].price) * 100 : 0;
                    const segText = `#${i} ${delta >= 0 ? '+' : ''}${compactReadoutValue(delta)} / ${pct >= 0 ? '+' : ''}${pct.toFixed(2)}%`;
                    ctx.fillStyle = colors.textColor;
                    ctx.font = `${Math.round((Number(this._options.fontSize) || 11) * v)}px sans-serif`;
                    ctx.fillText(segText, (a.x + b.x) / 2, (a.y + b.y) / 2 - 6 * v);
                }
            }
            const source = this.source;
            const points = (source.points || []).filter(Boolean) as Point[];
            if (points.length >= 2) {
                const first = points[0], last = points[points.length - 1];
                const delta = Number(last.price) - Number(first.price);
                const percent = Number(first.price)
                    ? delta / Number(first.price) * 100 : 0;
                const bars = Math.abs(Math.round(Number(last.logical)
                    - Number(first.logical))) + 1;
                const duration = (Number(last.time) || 0)
                    - (Number(first.time) || 0);
                const parts = readoutParts(this._options, {
                    delta, percent, bars, duration,
                });
                parts.push(...measureExtraParts(this._options,
                    Number(first.price), Number(last.price)));
                const text = parts.join(' · ');
                if (text) {
                    ctx.font = `${Math.round((Number(this._options.fontSize)
                        || 11) * v)}px sans-serif`;
                    ctx.fillStyle = colors.backgroundColor;
                    const lastPt = pts[pts.length - 1];
                    const width = ctx.measureText(text).width + 8 * h;
                    ctx.fillRect(lastPt.x - width / 2, lastPt.y - 26 * v,
                        width, 18 * v);
                    if (colors.autoBackground) {
                        ctx.strokeStyle = colors.borderColor;
                        ctx.lineWidth = Math.max(1, h * 0.75);
                        ctx.strokeRect(lastPt.x - width / 2 + 0.5,
                            lastPt.y - 26 * v + 0.5,
                            Math.max(0, width - 1), Math.max(0, 18 * v - 1));
                    }
                    ctx.fillStyle = colors.textColor;
                    ctx.fillText(text, lastPt.x - width / 2 + 4 * h,
                        lastPt.y - 17 * v);
                }
                if (this._options.showMiddlePoint) {
                    // 节点小点 ✓
                    ctx.fillStyle = this._options.lineColor || '#1E80F0';
                    for (const p of pts) {
                        ctx.beginPath();
                        ctx.arc(p.x, p.y, 3 * h, 0, Math.PI * 2);
                        ctx.fill();
                    }
                }
            }
            ctx.restore();
        });
    }
}

export class MultiMeasure extends MultiPointDrawing {
    _type = 'MultiMeasure';
    static requiredPoints = 2;
    static multiClick = true;
    constructor(points: Point[], options?: Partial<ExtraToolOptions>) {
        super(points, options, [], 'path');
        this._options = {
            ...this._options,
            fillColor: 'rgba(41, 98, 255, 0.14)',
            textColor: '#f0f2f5',
            backgroundColor: 'rgba(20, 24, 31, 0.85)',
            fontSize: 11,
            showAlwaysStats: true,
            ...options,
        } as ExtraToolOptions;
        this._paneViews = [new MultiMeasurePaneView(this)] as never;
    }

    insertPoint(index: number, point: Point): boolean {
        if (!point) return false;
        const at = Math.max(0, Math.min(this.points.length,
            Math.floor(Number(index) || 0)));
        this.points.splice(at, 0, point);
        this.requestUpdate();
        return true;
    }

    removePoint(index: number): boolean {
        const at = Math.floor(Number(index));
        if (at < 0 || at >= this.points.length
                || this.points.length <= 2) return false;
        this.points.splice(at, 1);
        this.requestUpdate();
        return true;
    }

    segmentStats(): Array<{ delta: number; percent: number; bars: number }> {
        const out: Array<{ delta: number; percent: number; bars: number }> = [];
        const points = (this.points || []).filter(Boolean) as Point[];
        for (let i = 1; i < points.length; i += 1) {
            const a = points[i - 1], b = points[i];
            const delta = Number(b.price) - Number(a.price);
            out.push({ delta,
                percent: Number(a.price) ? delta / Number(a.price) * 100 : 0,
                bars: Math.abs(Math.round(Number(b.logical)
                    - Number(a.logical))) + 1 });
        }
        return out;
    }

    totalStats(): { delta: number; percent: number; bars: number;
        volume: number } | null {
        const points = (this.points || []).filter(Boolean) as Point[];
        if (points.length < 2) return null;
        const first = points[0], last = points[points.length - 1];
        const delta = Number(last.price) - Number(first.price);
        let volume = 0;
        try {
            const bars = (this.series.data() as any[]) || [];
            const from = Number(first.logical), to = Number(last.logical);
            for (let i = Math.max(0, Math.min(from, to));
                    i <= Math.min(bars.length - 1, Math.max(from, to));
                    i += 1) {
                volume += Number(bars[i]?.volume || 0);
            }
        } catch { /* ignore */ }
        return { delta,
            percent: Number(first.price)
                ? delta / Number(first.price) * 100 : 0,
            bars: Math.abs(Math.round(Number(last.logical)
                - Number(first.logical))) + 1,
            volume };
    }
}
