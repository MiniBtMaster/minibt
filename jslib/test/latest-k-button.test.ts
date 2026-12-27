import { beforeEach, describe, expect, it, vi } from 'vitest';
import { StubElement, installDom } from './dom';
import { chartPageSharedMethods } from '../src/desk/chart-page-shared';

describe('back to latest K-line button', () => {
    beforeEach(() => installDom());

    function pageWith(rangeRef: { range: any }) {
        const cellEl = new StubElement('div');
        let visibleCb: (() => void) | null = null;
        const seriesData = Array.from({ length: 50 }, (_, i) => ({ time: i }));
        const scrollToRealTime = vi.fn(() => {
            rangeRef.range = { from: 30, to: 49 };
            visibleCb?.();
        });
        const setVisibleLogicalRange = vi.fn((r: any) => {
            rangeRef.range = r;
        });
        const scale = {
            getVisibleLogicalRange: () => rangeRef.range,
            subscribeVisibleLogicalRangeChange: (fn: any) => { visibleCb = fn; },
            scrollToRealTime,
            setVisibleLogicalRange,
        };
        const chart = { timeScale: () => scale };
        const cells: any[] = [{ chart, series: { data: () => seriesData } }];
        const page: any = {
            cells,
            cellElements: [cellEl],
            element: new StubElement('div'),
            activeCell: 0,
            _activateCell: vi.fn(),
            options: { onCommand: vi.fn() },
        };
        Object.assign(page, chartPageSharedMethods);
        return { page, cellEl, scrollToRealTime, setVisibleLogicalRange };
    }

    it('appears when scrolled left and scrolls back to realtime on click', () => {
        const rangeRef = { range: { from: 0, to: 10 } };
        const { page, cellEl, scrollToRealTime } = pageWith(rangeRef);
        const btn = page._installLatestButton(0, cellEl);
        expect(btn).toBeTruthy();
        page._bindLatestButton(0, page.cells[0].chart);
        page._updateLatestButton(0);
        // 可视范围在最右端之外（历史区）→ 按钮显示 ✓
        expect(btn.style.display).toBe('flex');
        expect(btn.title).toContain('Alt+Shift+Right');
        page.activeCell = 1;
        btn.click();
        expect(scrollToRealTime).toHaveBeenCalledTimes(1);
        expect(page._activateCell).toHaveBeenCalledWith(0);
        page._updateLatestButton(0);
        expect(btn.style.display).toBe('none');
    });

    it('hides at latest and falls back to setVisibleLogicalRange', () => {
        const rangeRef = { range: { from: 30, to: 49 } };
        const { page, cellEl, setVisibleLogicalRange } = pageWith(rangeRef);
        const btn = page._installLatestButton(0, cellEl);
        page._bindLatestButton(0, page.cells[0].chart);
        page._updateLatestButton(0);
        expect(btn.style.display).toBe('none');
        // 去掉 scrollToRealTime → 旧接口回退 ✓
        page.cells[0].chart = {
            timeScale: () => ({
                getVisibleLogicalRange: () => ({ from: 0, to: 10 }),
                setVisibleLogicalRange,
            }),
        };
        page._returnToLatest(0);
        expect(setVisibleLogicalRange).toHaveBeenCalled();
        expect(setVisibleLogicalRange.mock.calls[0][0].to).toBe(51);
    });

    it('shortcut Alt+Shift+Right returns active cell to latest', () => {
        const rangeRef = { range: { from: 0, to: 10 } };
        const { page, scrollToRealTime } = pageWith(rangeRef);
        page.cells[0].chart.timeScale = () => ({
            getVisibleLogicalRange: () => rangeRef.range,
            scrollToRealTime,
            setVisibleLogicalRange: () => undefined,
        });
        page._returnToLatest(0);
        expect(scrollToRealTime).toHaveBeenCalledTimes(1);
    });
});
