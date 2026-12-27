/** 多布局：TradingView 指标标签必须挂在各自格子左上角，不能全堆在格 1 ✓ */
import { beforeAll, beforeEach, describe, expect, it } from 'vitest';
import { StubElement, installDom } from './dom';

let ChartPage: any;

function makePage(cellCount: number): any {
    const page: any = Object.create(ChartPage.prototype);
    const cells: any[] = [];
    const hosts: StubElement[] = [];
    const titles: StubElement[] = [];
    const ohlc: StubElement[] = [];
    const rows: StubElement[] = [];
    for (let index = 0; index < cellCount; index += 1) {
        const cell = new StubElement('div');
        cell.className = 'desk-chart-cell';
        const host = new StubElement('div');
        host.className = 'desk-cell-tv-legend desk-legend-tv-mode';
        cell.appendChild(host);
        hosts.push(host);
        cells.push({});
        titles.push(new StubElement('div'));
        ohlc.push(new StubElement('div'));
        rows.push(new StubElement('div'));
    }
    page.options = { symbol: 'TEST', theme: 'dark' };
    page.cells = cells;
    page.cellElements = cells;
    page.cellLegendHosts = hosts;
    page.cellLegendCollapseButtons = [];
    page.cellLegendCollapsed = [];
    page.cellLegendOhlc = ohlc;
    page.cellLegendRows = rows;
    page.cellLegendTitles = titles;
    page.cellItems = cells.map(() => []);
    page.cellStrategy = cells.map(() => '');
    page.cellHidden = cells.map(() => new Set());
    page.cellSymbols = cells.map((_cell, index) => `SYM${index + 1}`);
    page.legend = new StubElement('div');
    page.legend.className = 'desk-legend';
    page.legendOhlc = ohlc[0];
    page.legendRows = rows[0];
    page.legendItems = [];
    page.legendStyle = 'tradingview';
    page.tickets = cells.map(() => null);
    page.compareSeries = cells.map((_cell, index) => ({
        leftWidth: () => (index === 1 ? 56 : 0),
    }));
    page.drawRail = null;
    page.hiddenIndicators = new Set();
    return page;
}

describe('多布局指标标签：每格各自左上角 ✓', () => {
    beforeAll(async () => {
        installDom();
        ({ ChartPage } = await import('../src/desk/chart-page'));
    });
    beforeEach(() => {
        installDom();
    });

    it('4 格图 → 每格一个 legend host，每个 host 只有自己那格的 block ✓', () => {
        const page = makePage(4);
        page._buildLegend();

        expect(page.cellLegendHosts).toHaveLength(4);
        expect(page.legend.children).toHaveLength(0);
        for (let index = 0; index < 4; index += 1) {
            const host = page.cellLegendHosts[index];
            const blocks = host.children.filter(
                (item: StubElement) =>
                    item.className.includes('desk-legend-cell'));
            expect(blocks).toHaveLength(1);
            // 每个 host 内只有本格的 OHLC / rows，不会出现其它格
            expect(blocks[0].children).toContain(page.cellLegendRows[index]);
            expect(blocks[0].children).toContain(page.cellLegendOhlc[index]);
        }
    });

    it('9 格图 → 格 1 不再堆 9 份，9 个 host 各自显示 ✓', () => {
        const page = makePage(9);
        page._buildLegend();
        page._applyLegendVisibility();

        const counts = page.cellLegendHosts.map(
            (host: StubElement) => host.children.filter(
                (item: StubElement) =>
                    item.className.includes('desk-legend-cell')).length);
        expect(counts).toEqual([1, 1, 1, 1, 1, 1, 1, 1, 1]);
        expect(page.cellLegendHosts.map(
            (host: StubElement) => host.style.display))
            .toEqual(Array(9).fill('flex'));
        // 旧全页容器隐藏，不会再把标签叠在布局左上角 ✓
        expect(page.legend.style.display).toBe('none');
    });

    it('每格按自己的左侧价格轴宽度定位（比较商品左轴 56px）✓', () => {
        const page = makePage(2);
        page._buildLegend();
        page._applyLegendVisibility();

        expect(page.cellLegendHosts[0].style.left).toBe('0px');
        expect(page.cellLegendHosts[1].style.left).toBe('56px');
        expect(page.cellLegendHosts[0].classList)
            .toBeTruthy();
        expect(page.cellLegendHosts[0].className)
            .toContain('desk-cell-tv-legend');
        expect(page.cellLegendHosts[0].className)
            .toContain('desk-legend-tv-mode');
    });

    it('每格折叠按钮只折叠自己格的指标 ✓', () => {
        const page = makePage(2);
        page._buildLegend();
        for (let index = 0; index < 2; index += 1) {
            const row = new StubElement('div');
            row.className = 'desk-legend-tv';
            page.cellLegendRows[index].appendChild(row);
        }
        page._syncLegendCollapse();
        const button0 = page.cellLegendCollapseButtons[0] as StubElement;
        const button1 = page.cellLegendCollapseButtons[1] as StubElement;
        expect(button0.style.display).toBe('');
        expect(button1.style.display).toBe('');

        button0.click();
        expect((page.cellLegendRows[0]
            .querySelector('.desk-legend-tv') as StubElement)
            .style.display).toBe('none');
        expect((page.cellLegendRows[1]
            .querySelector('.desk-legend-tv') as StubElement)
            .style.display).toBe('');
    });
});
