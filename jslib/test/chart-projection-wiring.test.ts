import { describe, expect, it, vi } from 'vitest';
import { chartPageSharedMethods } from '../src/desk/chart-page-shared';

describe('brick chart projection wiring', () => {
    function pageFor(kind: string) {
        const closes = [100, 102, 106, 103, 98, 101, 108];
        const bars = closes.map((close, i) => ({
            time: i + 1, open: close, high: close + 2, low: close - 2,
            close, volume: 10,
        }));
        const typedData: any[] = [];
        const seriesData: any[] = [];
        const volumeData: any[] = [];
        const typed = { setData: vi.fn((rows: any[]) => typedData.push(rows)) };
        const handler: any = {
            series: { setData: vi.fn((rows: any[]) => seriesData.push(rows)) },
            volumeSeries: { setData: vi.fn((rows: any[]) => volumeData.push(rows)) },
        };
        const page: any = {
            chartType: kind,
            handler,
            cells: [handler],
            typedSeries: new Map([[handler, typed]]),
            cellBars: [bars],
            candleColors: { up: '#ef5350', down: '#26a69a' },
            localPriceTick: 0.01,
            _ensureCellSettings: () => undefined,
            _cellSnapshot: () => ({ extra: { colors: {} } }),
        };
        Object.assign(page, chartPageSharedMethods);
        return { page, typedData, seriesData, volumeData };
    }

    it('Kagi feeds projected bars with dense synthetic times to typed/main/volume series', () => {
        const { page, typedData, seriesData, volumeData } = pageFor('kagi');
        page._setSeriesData();
        expect(typedData.length).toBeGreaterThan(0);
        expect(typedData[0].map((row: any) => row.time)).toEqual([2, 5, 7]);
        // 主蜡烛（隐藏）与成交量也必须用投影时间轴，否则时间轴合并原始时间 → 留空 ✓
        expect(seriesData[0].map((row: any) => row.time)).toEqual([2, 5, 7]);
        expect(volumeData[0].map((row: any) => row.time)).toEqual([2, 5, 7]);
    });

    it('switching back restores raw main series times', () => {
        const { page, seriesData, volumeData } = pageFor('kagi');
        page._setSeriesData();
        seriesData.length = 0;
        volumeData.length = 0;
        page.chartType = 'candle';
        page._restoreRawMainSeries();
        expect(seriesData[0].map((row: any) => row.time))
            .toEqual([1, 2, 3, 4, 5, 6, 7]);
        expect(volumeData[0].map((row: any) => row.time))
            .toEqual([1, 2, 3, 4, 5, 6, 7]);
    });
});
