/**
 * 布局 / 工作区要保存并恢复「每格可视 K 线根数」✓
 *
 * 用户 2026-12-17 要求：
 *   「desk 保存布局时，请连布局中图表的可视范围也保存下来，按 K 线根数，
 *    不是按时间…… 这个可视范围来决定下次打开图表时显示的 K 线根数」
 *
 * 这里只测「根数」那一层：算当前视窗根数 → 存进布局 → 恢复（数据到位后才应用）
 */
import { beforeAll, describe, expect, it } from 'vitest';
import { StubElement, installDom } from './dom';

let ChartPage: any;
let defaultChartSettingsSnapshot: any;

/** 假 LWC timeScale：记录 setVisibleLogicalRange / fitContent 调用 ✓ */
function fakeChart(bars: { length: number; from?: number; to?: number }) {
    const chart = {
        calls: [] as string[],
        range: null as { from: number; to: number } | null,
        timeScale: () => ({
            getVisibleLogicalRange: () => chart.range,
            setVisibleLogicalRange: (range: { from: number; to: number }) => {
                chart.calls.push(`set ${range.from}..${range.to}`);
                chart.range = { ...range };
            },
            fitContent: () => { chart.calls.push('fit'); },
        }),
    };
    void bars;
    return chart;
}

function makePage(barsCount: number[], ranges?: Array<
    { from: number; to: number } | null>): any {
    const page: any = Object.create(ChartPage.prototype);
    page.options = { symbol: 'DCE.pp2701', name: '聚丙烯2701', theme: 'dark' };
    page.cells = barsCount.map((_n, index) => {
        const chart = fakeChart({ length: barsCount[index] });
        chart.range = (ranges && ranges[index]) || null;
        return { chart };
    });
    page.cellElements = barsCount.map(() => new StubElement('div'));
    page.cellSymbols = barsCount.map((_n, index) => `SYM${index + 1}`);
    page.cellNames = barsCount.map(() => '');
    page.cellBars = barsCount.map((n) => new Array(n).fill({ time: 1 }));
    // Object.create 不会跑类字段初始化 → 手动给（真实页面由构造器建 ✓）
    page.cellVisibleBars = barsCount.map(() => 0);
    page.cellItems = barsCount.map(() => []);
    page.cellHidden = barsCount.map(() => new Set());
    page.layers = barsCount.map(() => null);
    page.indicators = null;
    page.cells[0].chart.range = (ranges && ranges[0]) || null;
    page.activeCell = 0;
    page.handler = page.cells[0];
    page.globalDefaults = defaultChartSettingsSnapshot({ theme: 'dark' });
    page.cellSettings = [];
    page.cellCustom = [];
    return page;
}

describe('布局保存 / 恢复：可视 K 线根数', () => {
    beforeAll(async () => {
        installDom();
        ({ ChartPage } = await import('../src/desk/chart-page'));
        ({ defaultChartSettingsSnapshot } = await import(
            '../src/desk/chart-settings'));
    });

    it('visibleBarsOf：按真实 K 线根数算（右侧留白不算）✓', () => {
        const page = makePage([500, 400], [{ from: 200, to: 505 }, null]);
        // 200..499 = 300 根（500..505 是留白，不算 ✓）
        expect(page.visibleBarsOf(0)).toBe(300);
        // 没有视窗信息 → 0（不指定，不会乱存 ✓）
        expect(page.visibleBarsOf(1)).toBe(0);
    });

    it('visibleBarsOf：视窗比数据多 → 夹到总根数 ✓', () => {
        const page = makePage([120], [{ from: 0, to: 500 }]);
        expect(page.visibleBarsOf(0)).toBe(120);
    });

    it('visibleBarsOf：没数据 / 没范围都返回 0（不会乱存）✓', () => {
        const page = makePage([0]);
        expect(page.visibleBarsOf(0)).toBe(0);
    });

    it('restoreVisibleBars：数据已有 → 立刻按根数设视窗 ✓', () => {
        const page = makePage([500, 400]);
        page.restoreVisibleBars([300, 150]);
        // 第 1 格：从 500-300=200 起，共 300 根 ✓
        expect(page.cells[0].chart.calls[0]).toBe('set 200..502');
        // 第 2 格：从 400-150=250 起 ✓
        expect(page.cells[1].chart.calls[0]).toBe('set 250..402');
        // 应用后清 0 → 不再干扰用户手动缩放 ✓
        expect(page.cellVisibleBars).toEqual([0, 0]);
    });

    it('restoreVisibleBars：显示全部 → 走 fitContent ✓', () => {
        const page = makePage([120]);
        page.restoreVisibleBars([9999]);
        expect(page.cells[0].chart.calls[0]).toBe('fit');
    });

    it('restoreVisibleBars：数据还没到 → 等 K 线到位再应用 ✓', () => {
        const page = makePage([0, 0]);
        page.restoreVisibleBars([300, 80]);
        expect(page.cellVisibleBars).toEqual([300, 80]);
        expect(page.cells[0].chart.calls).toEqual([]);
        // 数据到位（模拟 setCellBars 里那一步）
        page.cellBars[0] = new Array(500).fill({ time: 1 });
        page.cellBars[1] = new Array(200).fill({ time: 1 });
        page._applyPendingVisibleBars();
        expect(page.cells[0].chart.calls[0]).toBe('set 200..502');
        expect(page.cells[1].chart.calls[0]).toBe('set 120..202');
        expect(page.cellVisibleBars).toEqual([0, 0]);
    });

    it('restoreVisibleBars：只给 0 / 空 → 不动视窗 ✓', () => {
        const page = makePage([500]);
        page.restoreVisibleBars([0]);
        page.restoreVisibleBars(undefined);
        expect(page.cells[0].chart.calls).toEqual([]);
    });

    it('_layoutCellsPayload：每格带 visibleBars（按根数）✓', () => {
        const page = makePage([500, 400], [{ from: 200, to: 502 },
            { from: 0, to: 119 }]);
        const cells = page._layoutCellsPayload();
        expect(cells).toHaveLength(2);
        expect(cells[0].visibleBars).toBe(300);
        expect(cells[1].visibleBars).toBe(120);
        // 存的是数字（根数），不是时间戳 ✓
        expect(typeof cells[0].visibleBars).toBe('number');
    });
});
