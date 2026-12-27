/** 对象/数据面板定位画线 / 标记：只滚动位置，不能把价格轴压扁 ✓ */
import { describe, expect, it } from 'vitest';
import { StubElement, installDom } from './dom';
import { chartPageSharedMethods } from '../src/desk/chart-page-shared';

function fakePriceScale(autoScale: boolean,
                        range = { from: 8500, to: 8900 }) {
    const state = { autoScale, range: { ...range } };
    const calls: any[] = [];
    const ps = {
        options: () => ({ autoScale: state.autoScale }),
        applyOptions: (opts: any) => {
            calls.push(['apply', opts]);
            if (opts.autoScale !== undefined) state.autoScale = !!opts.autoScale;
        },
        getVisibleRange: () => ({ ...state.range }),
        setVisibleRange: (next: any) => {
            calls.push(['range', next]);
            state.range = { ...next };
        },
    };
    return { state, calls, ps };
}

function markerPage(autoScale: boolean) {
    installDom();
    const price = fakePriceScale(autoScale);
    const logicalCalls: any[] = [];
    const page: any = {
        cells: [{
            chart: {
                timeScale: () => ({
                    getVisibleLogicalRange: () => ({ from: 100, to: 400 }),
                    setVisibleLogicalRange: (r: any) => logicalCalls.push(r),
                }),
            },
            series: { priceScale: () => price.ps },
        }],
        bars: Array.from({ length: 1000 }, (_v, i) => ({
            time: 1770000000 + i * 60,
        })),
        cellBars: [],
        _markerRecords: () => [{ id: 'm1', time: 1770000000 + 180 * 60,
                                 price: 8059.35, pane: '' }],
        _renderMarkerTexts: () => undefined,
        _applyMarkerSelectionDom: () => undefined,
    };
    return { page, price, logicalCalls };
}

describe('object tree locate keeps price scale uncompressed', () => {
    it('marker locate leaves Y autoScale alone (no manual price range)', () => {
        const { page, price, logicalCalls } = markerPage(true);
        expect(chartPageSharedMethods._focusChromeMarker.call(
            page, 0, 'm1')).toBe(true);
        // 只水平定位到标记时间，保持原视野宽度 ✓
        expect(logicalCalls).toHaveLength(1);
        expect(logicalCalls[0].to - logicalCalls[0].from).toBe(300);
        // autoScale 开着 → 绝不手动改价格轴范围 / 关 autoScale ✓
        expect(price.calls).toEqual([]);
        expect(price.state.autoScale).toBe(true);
    });

    it('marker locate with manual price scale pans with same span', () => {
        const { page, price } = markerPage(false);
        chartPageSharedMethods._focusChromeMarker.call(page, 0, 'm1');
        const set = price.calls.find((item) => item[0] === 'range');
        expect(set).toBeTruthy();
        const { from, to } = set[1];
        expect(to - from).toBeCloseTo(400, 6);   // 原纵轴跨度 400 不放大 ✓
        expect(from).toBeLessThanOrEqual(8059.35);
        expect(to).toBeGreaterThanOrEqual(8059.35);
    });

    it('drawing focus leaves autoScale on instead of disabling it', async () => {
        const { ToolBox } = await import('../src/general/toolbox');
        installDom();
        const price = fakePriceScale(true);
        const logical: any[] = [];
        const bars = [
            { time: 60, open: 100, high: 110, low: 95, close: 105 },
            { time: 120, open: 105, high: 112, low: 100, close: 108 },
        ];
        const chart: any = {
            applyOptions: () => undefined,
            timeScale: () => ({
                logicalToCoordinate: (x: number) => x * 10,
                coordinateToLogical: (x: number) => x / 10,
                timeToCoordinate: (t: number) => (Number(t) - 60) / 60 * 10,
                options: () => ({ barSpacing: 10 }),
                getVisibleLogicalRange: () => ({ from: 0, to: 300 }),
                setVisibleLogicalRange: (r: any) => logical.push(r),
            }),
            panes: () => [{ getHeight: () => 400 }],
            chartElement: () => ({ clientHeight: 400, clientWidth: 600 }),
        };
        const series: any = {
            primitives: [],
            attachPrimitive(p: any) {
                this.primitives.push(p);
                p.attached?.({ chart, series: this,
                    requestUpdate: () => undefined });
            },
            detachPrimitive(p: any) {
                const i = this.primitives.indexOf(p);
                if (i >= 0) this.primitives.splice(i, 1);
                p.detached?.();
            },
            subscribeDataChanged: () => undefined,
            getPane: () => ({ paneIndex: () => 0 }),
            priceToCoordinate: (p: number) => 400 - p,
            coordinateToPrice: (y: number) => 400 - y,
            priceScale: () => price.ps,
            data: () => bars,
            dataByIndex: (i: number) => bars[Math.round(i)] || bars[bars.length - 1],
        };
        const source: any = {
            chart, wrapper: new StubElement('div'), volumeSeries: undefined,
            addClickListener: () => undefined,
            addCrosshairListener: () => undefined,
        };
        const box = new ToolBox('tb', source, series, []);
        expect(box.addDrawingData({
            type: 'TrendLine',
            points: [
                { time: 60, logical: 0, price: 8059 },
                { time: 120, logical: 2, price: 8100 },
            ],
            options: {},
        })).toBe(true);
        expect(box.focusDrawing(0)).toBe(true);
        expect(logical).toHaveLength(1);
        expect(price.calls).toEqual([]);
        expect(price.state.autoScale).toBe(true);
    });
});
