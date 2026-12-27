/** Item 9：在图上标出历史触碰点 / 突破点 / 后续涨跌箭头 ✓ */
import { CanvasRenderingTarget2D } from 'fancy-canvas';
import { Drawing } from './drawing';
import { drawingEventStats, supportsEventStats } from './event-stats';

export type EventOverlayFilter = 'all' | 'touch' | 'breakout'
    | 'false_breakout' | 'retest';

export class DrawingEventOverlay {
    private readonly drawings: Drawing[];
    private readonly series: any;
    private primitive: any = null;
    public visible = false;
    public filter: EventOverlayFilter = 'all';
    public onLocate: ((index: number) => void) | null = null;
    private figures: Array<{ x: number; y: number; kind: string;
        arrowY?: number; index: number; time: number; price: number;
        volume?: number; follow5?: number | null }> = [];
    private tooltip: HTMLDivElement | null = null;
    private hoverBound = false;

    constructor(series: any, drawings: Drawing[]) {
        this.series = series;
        this.drawings = drawings;
    }

    private _buildFigures(): Array<{ x: number; y: number; kind: string;
        arrowY?: number; index: number; time: number; price: number;
        volume?: number; follow5?: number | null }> {
        const fig: Array<{ x: number; y: number; kind: string;
            arrowY?: number; index: number; time: number; price: number;
            volume?: number; follow5?: number | null }> = [];
        try {
            const bars = this.series.data() as any[];
            if (!Array.isArray(bars) || !bars.length) return fig;
            const ts = this.primaryChart()?.timeScale();
            for (const drawing of this.drawings) {
                if (!drawing || !drawing.visible) continue;
                const type = String(drawing._type || '');
                if (!supportsEventStats(type)) continue;
                const stats = drawingEventStats(type, drawing.points as any, bars);
                const points = drawing.points || [];
                for (const index of stats.touchIndexes.slice(0, 120)) {
                    const bar = bars[index];
                    if (!bar) continue;
                    const logical = this.anchorLogical(drawing, index, bar.time);
                    const x = ts ? Number(ts.logicalToCoordinate(logical as any)) : index;
                    const price = this.lineAt(drawing, index, bars);
                    const y = price === null ? null
                        : Number(this.series.priceToCoordinate(price));
                    if (Number.isFinite(x) && y !== null && Number.isFinite(y)) {
                        if (this.filter === 'all' || this.filter === 'touch') {
                            fig.push({ x, y, kind: 'touch', index,
                                time: Number(bar.time), price: Number(price ?? 0),
                                volume: Number(bar.volume || 0),
                                follow5: stats.followThrough5 });
                        }
                    }
                }
                for (const index of stats.breakoutIndexes.slice(0, 60)) {
                    const bar = bars[index];
                    if (!bar) continue;
                    const logical = this.anchorLogical(drawing, index, bar.time);
                    const x = ts ? Number(ts.logicalToCoordinate(logical as any)) : index;
                    const y = Number(this.series.priceToCoordinate(bar.close));
                    const next = bars[Math.min(bars.length - 1, index + 5)];
                    const arrowY = next ? Number(this.series.priceToCoordinate(next.close)) : y;
                    if (Number.isFinite(x) && Number.isFinite(y)
                            && (this.filter === 'all'
                                || this.filter === 'breakout')) {
                        fig.push({ x, y, kind: 'breakout', arrowY, index,
                            time: Number(bar.time),
                            price: Number(bar.close),
                            volume: Number(bar.volume || 0),
                            follow5: stats.followThrough5 });
                    }
                }
                for (const index of stats.falseBreakoutIndexes || []) {
                    if (this.filter !== 'all'
                            && this.filter !== 'false_breakout') continue;
                    const bar = bars[index];
                    if (!bar) continue;
                    const logical = this.anchorLogical(drawing, index, bar.time);
                    const x = ts ? Number(ts.logicalToCoordinate(logical as any)) : index;
                    const y = Number(this.series.priceToCoordinate(bar.close));
                    if (Number.isFinite(x) && Number.isFinite(y)) {
                        fig.push({ x, y, kind: 'false_breakout', index,
                            time: Number(bar.time), price: Number(bar.close),
                            volume: Number(bar.volume || 0) });
                    }
                }
                for (const index of stats.retestIndexes || []) {
                    if (this.filter !== 'all' && this.filter !== 'retest') continue;
                    const bar = bars[index];
                    if (!bar) continue;
                    const logical = this.anchorLogical(drawing, index, bar.time);
                    const x = ts ? Number(ts.logicalToCoordinate(logical as any)) : index;
                    const y = Number(this.series.priceToCoordinate(bar.close));
                    if (Number.isFinite(x) && Number.isFinite(y)) {
                        fig.push({ x, y, kind: 'retest', index,
                            time: Number(bar.time), price: Number(bar.close),
                            volume: Number(bar.volume || 0) });
                    }
                }
                void points;
            }
        } catch { /* ignore */ }
        return fig;
    }

    private primaryChart(): any {
        try { return this.drawings[0]?.chart; } catch { return null; }
    }

    private anchorLogical(drawing: Drawing, index: number, time: number): number {
        const p1 = drawing.points?.[0] as any;
        if (p1 && typeof p1.logical === 'number') {
            const base = Number(p1.logical);
            const bars = this.series.data() as any[];
            const firstTime = Number(bars?.[Math.round(base)]?.time ?? time);
            const idx = bars.findIndex((b) => Number(b.time) === time);
            if (idx >= 0) {
                const baseIdx = bars.findIndex((b) => Number(b.time) === firstTime);
                if (baseIdx >= 0) return base + (index - baseIdx);
            }
        }
        return index;
    }

    private lineAt(drawing: Drawing, index: number, bars: any[]): number | null {
        const type = String(drawing._type || '');
        const pts = (drawing.points || []) as any[];
        if (!pts.length) return null;
        if (type === 'HorizontalLine') return Number(pts[0].price);
        if (pts.length >= 2) {
            const p1 = pts[0], p2 = pts[1];
            const l1 = Number(p1.logical), l2 = Number(p2.logical);
            const pr1 = Number(p1.price), pr2 = Number(p2.price);
            if (Math.abs(l2 - l1) < 1e-9) return pr1;
            return pr1 + (pr2 - pr1) * ((index - l1) / (l2 - l1));
        }
        void bars;
        return Number(pts[0].price);
    }

    update(): void {
        try {
            const figures = this._buildFigures();
            this.figures = figures;
            const primary = this.primaryChart();
            this._bindTooltip();
            if (!this.primitive) {
                const self = this;
                this.primitive = {
                    attached(ctx: any) {
                        this._requestUpdate = ctx?.requestUpdate;
                    },
                    detached() {},
                    requestUpdate() {},
                    paneViews() {
                        return [{
                            zOrder: () => 'top',
                            renderer: () => ({
                                draw(target: CanvasRenderingTarget2D) {
                                    target.useBitmapCoordinateSpace((scope) => {
                                        const ctx = scope.context;
                                        const h = scope.horizontalPixelRatio;
                                        const v = scope.verticalPixelRatio;
                                        ctx.save();
                                        for (const f of figures) {
                                            if (f.kind === 'touch') {
                                                ctx.beginPath();
                                                ctx.arc(f.x * h, f.y * v,
                                                    3 * h, 0, Math.PI * 2);
                                                ctx.fillStyle = 'rgba(245,166,35,.9)';
                                                ctx.fill();
                                            } else if (f.kind === 'false_breakout') {
                                                ctx.strokeStyle = 'rgba(239,83,80,.95)';
                                                ctx.lineWidth = 1.5 * h;
                                                ctx.beginPath();
                                                ctx.moveTo(f.x * h - 4 * h,
                                                    f.y * v - 4 * v);
                                                ctx.lineTo(f.x * h + 4 * h,
                                                    f.y * v + 4 * v);
                                                ctx.moveTo(f.x * h + 4 * h,
                                                    f.y * v - 4 * v);
                                                ctx.lineTo(f.x * h - 4 * h,
                                                    f.y * v + 4 * v);
                                                ctx.stroke();
                                            } else if (f.kind === 'retest') {
                                                ctx.beginPath();
                                                ctx.arc(f.x * h, f.y * v,
                                                    3 * h, 0, Math.PI * 2);
                                                ctx.strokeStyle = 'rgba(127,176,255,.95)';
                                                ctx.lineWidth = 1.5 * h;
                                                ctx.stroke();
                                            } else {
                                                ctx.beginPath();
                                                ctx.arc(f.x * h, f.y * v,
                                                    4 * h, 0, Math.PI * 2);
                                                ctx.fillStyle = 'rgba(38,166,154,.9)';
                                                ctx.fill();
                                                if (f.arrowY !== undefined) {
                                                    ctx.strokeStyle = 'rgba(38,166,154,.85)';
                                                    ctx.lineWidth = 1.5 * h;
                                                    ctx.beginPath();
                                                    ctx.moveTo(f.x * h, f.y * v);
                                                    ctx.lineTo((f.x + 5) * h,
                                                        f.arrowY * v);
                                                    ctx.stroke();
                                                }
                                            }
                                        }
                                        ctx.restore();
                                    });
                                },
                            }),
                        }];
                    },
                };
                void self;
                void primary;
            }
            if (this.visible && !this.attachedVisible) {
                this.series.attachPrimitive?.(this.primitive);
                this.attachedVisible = true;
            }
        } catch { /* ignore */ }
    }
    private attachedVisible = false;

    setFilter(filter: EventOverlayFilter): void {
        this.filter = filter;
        if (this.visible) this.update();
    }

    private _bindTooltip(): void {
        if (this.hoverBound) return;
        const chart: any = this.primaryChart();
        const el = chart?.chartElement?.();
        if (!el || typeof el.addEventListener !== 'function') return;
        this.hoverBound = true;
        const hide = () => {
            if (this.tooltip) this.tooltip.style.display = 'none';
        };
        el.addEventListener('pointermove', (event: any) => {
            if (!this.visible || !this.figures.length) { hide(); return; }
            const rect = el.getBoundingClientRect?.() || { left: 0, top: 0 };
            const x = Number(event.clientX) - Number(rect.left);
            const y = Number(event.clientY) - Number(rect.top);
            let best: any = null;
            let gap = 12;
            for (const f of this.figures) {
                const d = Math.hypot(f.x - x, f.y - y);
                if (d <= gap) { gap = d; best = f; }
            }
            if (!best) { hide(); return; }
            if (!this.tooltip) {
                const tip = document.createElement('div');
                tip.className = 'drawing-event-tooltip';
                document.body.appendChild(tip);
                this.tooltip = tip;
            }
            const tip = this.tooltip!;
            const timeText = new Date(Number(best.time) * 1000)
                .toISOString().slice(0, 16).replace('T', ' ');
            tip.textContent = `${best.kind} · ${timeText} · 价格 `
                + `${Number(best.price).toFixed(3)} · 量 `
                + `${Number(best.volume || 0).toFixed(0)}`
                + (best.follow5 !== undefined && best.follow5 !== null
                    ? ` · 后5根 ${Number(best.follow5).toFixed(2)}%` : '');
            tip.style.left = `${Number(event.clientX) + 10}px`;
            tip.style.top = `${Number(event.clientY) + 10}px`;
            tip.style.display = '';
        });
        el.addEventListener('pointerleave', hide);
        el.addEventListener('click', (event: any) => {
            if (!this.visible || !this.figures.length) return;
            const rect = el.getBoundingClientRect?.() || { left: 0, top: 0 };
            const x = Number(event.clientX) - Number(rect.left);
            const y = Number(event.clientY) - Number(rect.top);
            const hit = this.figures.find((f) =>
                Math.hypot(f.x - x, f.y - y) <= 12);
            if (!hit) return;
            this.onLocate?.(Number(hit.index));
            try {
                const ts = chart?.timeScale?.();
                ts?.setVisibleLogicalRange?.({ from: hit.index - 50,
                    to: hit.index + 50 });
            } catch { /* ignore */ }
        });
    }

    destroy(): void {
        if (this.attachedVisible) {
            try { this.series.detachPrimitive?.(this.primitive); }
            catch { /* ignore */ }
            this.attachedVisible = false;
        }
        try { this.tooltip?.remove(); } catch { /* ignore */ }
        this.tooltip = null;
    }

    setVisible(visible: boolean): void {
        this.visible = !!visible;
        if (this.visible) {
            this.update();
        } else if (this.attachedVisible) {
            try { this.series.detachPrimitive?.(this.primitive); }
            catch { /* ignore */ }
            this.attachedVisible = false;
        }
    }
}
