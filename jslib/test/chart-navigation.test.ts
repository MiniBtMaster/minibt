import { describe, expect, it } from 'vitest';
import { installDom } from './dom';
import {
    formatNavTime, nearestBarIndex, parseNavRange, parseNavTime,
    visibleRangeForIndex,
} from '../src/desk/chart-navigation';
import { chartPageSharedMethods } from '../src/desk/chart-page-shared';

function bars(count: number, start = 1_700_000_000, step = 60) {
    return Array.from({ length: count }, (_item, index) => ({
        time: start + index * step,
        open: 100 + index,
        high: 102 + index,
        low: 99 + index,
        close: 101 + index,
        volume: 10,
    }));
}

function fakePage(options: {
    local?: boolean;
    count?: number;
    appliedStart?: number;
    lastTime?: number;
} = {}) {
    const count = options.count ?? 100;
    const rows = bars(count, 1_700_000_000, 60);
    let visible = { from: 0, to: 20 };
    const calls: Array<Record<string, unknown>> = [];
    const cellBars = [rows];
    const state: any = {
        __localChartPage: !!options.local,
        activeCell: 0,
        cells: [{
            chart: {
                timeScale: () => ({
                    getVisibleLogicalRange: () => visible,
                    setVisibleLogicalRange: (range: { from: number; to: number }) => {
                        visible = range;
                    },
                    fitContent: () => undefined,
                }),
            },
        }],
        cellBars,
        bars: rows,
        cellSeriesStart: [options.appliedStart || 0],
        _cellAppliedCount(cell: number) {
            return Math.max(0, (this.cellBars[cell] || []).length
                - Number(this.cellSeriesStart[cell] || 0));
        },
        _loadFullHistory(cell: number) {
            this.cellSeriesStart[cell] = 0;
        },
        _fitLocalRange(cell: number) {
            calls.push({ fitLocal: cell });
        },
        _armChartLoading: () => undefined,
        _showChartStatus: () => undefined,
        _clearStoredRange: () => undefined,
        bottomBar: { clearActiveRange: () => undefined },
        options: {
            symbol: 'SHFE.demo',
            onCommand: (cmd: string, payload: Record<string, unknown>) => {
                calls.push({ cmd, ...payload });
            },
        },
        cellSymbols: ['SHFE.demo'],
        toast: (text: string) => calls.push({ toast: text }),
        _cellSnapshot: () => ({ extra: { axes: { autoScale: true } } }),
        _updateCellSnapshot: (cell: number, mutate: (snap: any) => void) => {
            const snap = { extra: { axes: { autoScale: true } } };
            mutate(snap);
            calls.push({ snapshot: cell, autoScale: snap.extra.axes.autoScale });
        },
        _visible: () => visible,
        _calls: calls,
    };
    Object.setPrototypeOf(state, chartPageSharedMethods);
    return state;
}

describe('A3 图表导航：纯函数', () => {
    it('解析日期 / 时间 / 时间戳', () => {
        expect(parseNavTime('2026-01-02')).toBe(
            Math.floor(new Date(2026, 0, 2, 0, 0, 0).getTime() / 1000));
        expect(parseNavTime('2026/01/02 09:30')).toBe(
            Math.floor(new Date(2026, 0, 2, 9, 30, 0).getTime() / 1000));
        expect(parseNavTime('20260102')).toBe(
            Math.floor(new Date(2026, 0, 2, 0, 0, 0).getTime() / 1000));
        expect(parseNavTime(1_700_000_000)).toBe(1_700_000_000);
        expect(parseNavTime(1_700_000_000_000)).toBe(1_700_000_000);
        expect(parseNavTime(1_700_000_000 * 1_000_000_000)).toBe(1_700_000_000);
        expect(parseNavTime('bad-date')).toBeNull();
        expect(parseNavTime('')).toBeNull();
    });

    it('解析区间并自动排序', () => {
        const start = Math.floor(new Date(2026, 0, 1).getTime() / 1000);
        const end = Math.floor(new Date(2026, 0, 5).getTime() / 1000);
        expect(parseNavRange('2026-01-01 ~ 2026-01-05')).toEqual([start, end]);
        expect(parseNavRange('2026-01-05 到 2026-01-01')).toEqual([start, end]);
        expect(parseNavRange('2026-01-01')).toEqual([start, start]);
        expect(parseNavRange('bad ~ 2026-01-01')).toBeNull();
    });

    it('定位最近 K 线与可视区间', () => {
        const rows = bars(10, 1_700_000_000, 60);
        expect(nearestBarIndex(rows, 1_700_000_000)).toBe(0);
        expect(nearestBarIndex(rows, 1_700_000_000 + 60 * 4 + 20)).toBe(4);
        expect(nearestBarIndex(rows, 1_700_000_000 - 999)).toBe(0);
        expect(nearestBarIndex(rows, 1_700_000_000 + 60 * 99)).toBe(9);
        expect(nearestBarIndex([], 0)).toBe(-1);

        expect(visibleRangeForIndex(100, 50, 20)).toEqual({ from: 40, to: 60 });
        expect(visibleRangeForIndex(100, 0, 20)).toEqual({ from: 0, to: 20 });
        expect(visibleRangeForIndex(100, 99, 20)).toEqual({ from: 80, to: 100 });
        expect(visibleRangeForIndex(10, 5, 999)).toEqual({ from: 0, to: 10 });
        expect(formatNavTime(1_700_000_000)).toMatch(/^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$/);
    });
});

describe('A3 图表导航：页面方法', () => {
    it('本地图表：跳转日期会先补全历史并定位到最近 K 线', () => {
        installDom();
        const page = fakePage({ local: true, count: 100, appliedStart: 80 });
        const target = page.cellBars[0][30].time;
        const ok = chartPageSharedMethods.gotoTime.call(page, target);
        expect(ok).toBe(true);
        expect(page.cellSeriesStart[0]).toBe(0);
        const range = page._visible();
        expect(range.from).toBeLessThanOrEqual(30);
        expect(range.to).toBeGreaterThanOrEqual(30);
        expect(range.to - range.from).toBeLessThanOrEqual(20);
    });

    it('本地图表：超出最早历史会提示并定位到第一根', () => {
        installDom();
        const page = fakePage({ local: true, count: 20 });
        const ok = chartPageSharedMethods.gotoTime.call(
            page, 1_600_000_000);
        expect(ok).toBe(true);
        expect(page._visible().from).toBe(0);
        expect(page._calls.some((row) => String(row.toast || '').includes(
            '早于本地数据起点'))).toBe(true);
    });

    it('实时图表：窗口外日期会先请求历史并挂起等待', () => {
        installDom();
        const page = fakePage({ local: false, count: 100 });
        const first = page.cellBars[0][0].time;
        const ok = chartPageSharedMethods.gotoTime.call(page, first - 3600);
        expect(ok).toBe(true);
        const request = page._calls.find((row) => row.cmd === 'history_load');
        expect(request).toBeTruthy();
        expect(Number(request!.before)).toBe(first);
        expect(Number(request!.page)).toBeGreaterThanOrEqual(50);
        expect(page._pendingNavigation.target).toBe(first - 3600);
        // 历史到位后自动继续定位 ✓
        page.cellBars[0] = bars(300, first - 200 * 60, 60)
            .filter((row) => row.time < first)
            .concat(page.cellBars[0]);
        page._pendingNavigation = null;
        const ok2 = chartPageSharedMethods.gotoTime.call(
            page, first - 3600);
        expect(ok2).toBe(true);
        const range = page._visible();
        expect(range.from).toBeGreaterThanOrEqual(0);
    });

    it('跳到最新 / 重置视图 / 自动缩放', () => {
        installDom();
        const page = fakePage({ local: false, count: 100 });
        expect(chartPageSharedMethods.jumpLatest.call(page)).toBe(true);
        expect(page._visible().to).toBe(102);
        expect(chartPageSharedMethods.resetView.call(page)).toBe(true);
        expect(page._visible().to).toBe(102);
        expect(chartPageSharedMethods.setAutoScale.call(page, false)).toBe(false);
        expect(page._calls.some((row) => row.autoScale === false)).toBe(true);
    });
});
