import { describe, expect, it } from 'vitest';

import { chartPageSharedMethods } from '../src/desk/chart-page-shared';

function makePage() {
    const calls: Array<{ cell: number; rows: unknown[] }> = [];
    const handlers: any[] = [{}, {}];
    const typed = new Map<any, { setData: (rows: unknown[]) => void }>();
    handlers.forEach((handler, cell) => {
        typed.set(handler, {
            setData: (rows: unknown[]) => calls.push({ cell, rows }),
        });
    });
    const page: any = {
        handler: handlers[0],
        chartType: 'line',
        cells: handlers,
        cellBars: [
            [{time: 1, open: 1, high: 2, low: 0, close: 1.5}],
            [{time: 1, open: 2, high: 3, low: 1, close: 2.5}],
        ],
        typedSeries: typed,
        _ensureCellSettings() {},
        _cellSnapshot() { throw new Error('line 不需要 _cellSnapshot'); },
    };
    return { page, calls };
}

describe('_syncCrosshairLegend 十字线缓存', () => {
    function makePage() {
        const updates: string[] = [];
        const bars = [
            {time: 100, close: 1},
            {time: 200, close: 2},
            {time: 300, close: 3},
        ];
        const items = [{key: 'k', data: [[100, 1], [200, 2], [300, 3]]}];
        const page: any = {
            cellBars: [bars],
            cellItems: [items],
            _updateLegend: (bar: any) => updates.push(`legend:${bar?.time}`),
            _updateTvIndicatorValues: (_cell: number, time: any) =>
                updates.push(`tv:${time}`),
        };
        return {page, updates, bars, items};
    }

    it('同一根 K 线内重复移动不重复更新图例/指标值', () => {
        const {page, updates} = makePage();
        chartPageSharedMethods._syncCrosshairLegend.call(page, 0, 200);
        expect(updates).toEqual(['legend:200', 'tv:200']);
        chartPageSharedMethods._syncCrosshairLegend.call(page, 0, 200);
        expect(updates).toHaveLength(2);
        chartPageSharedMethods._syncCrosshairLegend.call(page, 0, 100);
        expect(updates.slice(2)).toEqual(['legend:100', 'tv:100']);
        chartPageSharedMethods._syncCrosshairLegend.call(page, 0, null);
        expect(updates.slice(4)).toEqual(['legend:300', 'tv:null']);
    });

    it('K 线或指标尾点变化时仍会刷新', () => {
        const {page, updates, items} = makePage();
        chartPageSharedMethods._syncCrosshairLegend.call(page, 0, 200);
        expect(updates).toHaveLength(2);
        page.cellBars[0] = page.cellBars[0].slice();
        chartPageSharedMethods._syncCrosshairLegend.call(page, 0, 200);
        expect(updates).toHaveLength(4);
        (items[0].data as any)[2][1] = 4;
        chartPageSharedMethods._syncCrosshairLegend.call(page, 0, 200);
        expect(updates).toHaveLength(6);
    });
});

describe('_setSeriesData 逐格缓存早退', () => {
    it('数据与配置未变时跳过 setData；只有变化的格重画', () => {
        const { page, calls } = makePage();
        chartPageSharedMethods._setSeriesData.call(page);
        expect(calls.map((item) => item.cell)).toEqual([0, 1]);
        expect(calls[0].rows).toEqual([{time: 1, value: 1.5}]);
        expect(calls[1].rows).toEqual([{time: 1, value: 2.5}]);

        // 什么都没变 → 两个格都跳过
        chartPageSharedMethods._setSeriesData.call(page);
        expect(calls).toHaveLength(2);

        // 只换第 1 格（新数组）→ 只重画第 1 格
        page.cellBars[0] = [{time: 1, open: 1, high: 2, low: 0, close: 2.0}];
        chartPageSharedMethods._setSeriesData.call(page);
        expect(calls.map((item) => item.cell)).toEqual([0, 1, 0]);
        expect(calls[2].rows).toEqual([{time: 1, value: 2.0}]);

        // 改图表类型 → 两格都重画
        page.chartType = 'bar';
        chartPageSharedMethods._setSeriesData.call(page);
        expect(calls).toHaveLength(5);
        expect(calls[3].rows).toEqual([
            {time: 1, open: 1, high: 2, low: 0, close: 2.0},
        ]);
    });

    it('空数据只 setData([]) 一次，不重复清空', () => {
        const { page, calls } = makePage();
        page.cellBars = [[], []];
        chartPageSharedMethods._setSeriesData.call(page);
        expect(calls.map((item) => item.cell)).toEqual([0, 1]);
        expect(calls.every((item) => item.rows.length === 0)).toBe(true);
        chartPageSharedMethods._setSeriesData.call(page);
        expect(calls).toHaveLength(2);
    });

    it('默认蜡烛图（typedSeries 为空）直接早退，不计算逐格签名', () => {
        const page: any = {
            handler: {},
            chartType: 'candle',
            cells: [{}, {}],
            cellBars: [[{time: 1, open: 1, high: 2, low: 0, close: 1.5}], []],
            typedSeries: new Map(),
            _seriesDataCache: [{sig: 'old'}],
            _ensureCellSettings() { throw new Error('should early return'); },
        };
        chartPageSharedMethods._setSeriesData.call(page);
        expect(page._seriesDataCache).toEqual([]);
    });
});

describe('十字线刷新早退：无标记 / 无比较商品', () => {
    function makeLegend(records: unknown[]) {
        const rendered: number[] = [];
        const target: any = {innerHTML: '', textContent: ''};
        const page: any = {
            cellLegendOhlc: [target],
            legendOhlc: target,
            _placePricePlus: () => {},
            _klineInfoHtml: () => '<span>ok</span>',
            klineInfoSig: new Map<number, string>(),
            _markerRecords: () => records,
            _renderMarkerTexts: (cell: number) => rendered.push(cell),
        };
        return {page, rendered};
    }

    it('无标注时 _updateLegend 不调用 _renderMarkerTexts', () => {
        const empty = makeLegend([]);
        chartPageSharedMethods._updateLegend.call(
            empty.page, {time: 1, close: 2}, 0);
        expect(empty.rendered).toEqual([]);
        const withMarker = makeLegend([{id: 1, time: 1}]);
        chartPageSharedMethods._updateLegend.call(
            withMarker.page, {time: 1, close: 2}, 0);
        expect(withMarker.rendered).toEqual([0]);
    });

    it('无指标 / 无比较商品时 _updateTvIndicatorValues 不查 DOM', () => {
        const host: any = {
            querySelector: () => { throw new Error('should not query'); },
            querySelectorAll: () => { throw new Error('should not queryAll'); },
        };
        const page: any = {
            legendStyle: 'tradingview',
            cellLegendRows: [host],
            cellItems: [[]],
            compareInfo: {},
            _cycleText: () => '1分',
            cycleOfCell: () => 60,
        };
        chartPageSharedMethods._updateTvIndicatorValues.call(page, 0, 100);
    });
});
