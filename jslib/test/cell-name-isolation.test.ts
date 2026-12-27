/**
 * 多布局：**每格的名称必须按该格自己的合约**，不能继承主合约名 ✓
 *
 * 用户 2026-12-17 实测：加载 布局1（4×2，8 格）后，8 格的
 * 「图例合约行 + 大字水印」全写着主合约名 **铝合金2612**，
 * 而 K 线合约是对的（#1 DCE.pp2701 … #8 SHFE.ag2701）。
 *
 * 三条根因：
 * 1. `_buildCells()`：`cellNames.push(oldNames[index] || oldNames[0] || options.name)`
 *    → 8 格重建时 oldNames 全是 '' → 8 格全继承主合约名；
 * 2. `setCellSymbol()` 合约已相同就提前 return → 污染的名字永远改不回来；
 * 3. 水印 / 图例合约行都优先读 `cellNames[cell]`。
 */
import { beforeAll, beforeEach, describe, expect, it } from 'vitest';
import { StubElement, installDom } from './dom';

let ChartPage: any;

const MAIN = 'SHFE.ad2612';
const MAIN_NAME = '铝合金2612';
const LAYOUT1 = [
    'DCE.pp2701', 'SHFE.au2701', 'DCE.l2701', 'DCE.i2701',
    'DCE.v2701', 'DCE.v2701', 'DCE.eg2701', 'SHFE.ag2701',
];
const NAMES = {
    'SHFE.ad2612': MAIN_NAME,
    'DCE.pp2701': '聚丙烯2701',
    'SHFE.au2701': '沪金2701',
    'DCE.l2701': '塑料2701',
    'DCE.i2701': '铁矿石2701',
    'DCE.v2701': 'PVC2701',
    'DCE.eg2701': '乙二醇2701',
    'SHFE.ag2701': '沪银2701',
};

/** 8 格页面（cellNames 故意被主合约名污染，复现用户实测状态） */
function makePage(names: string[] = new Array(8).fill(MAIN_NAME)): any {
    const page: any = Object.create(ChartPage.prototype);
    page.options = {
        symbol: MAIN, name: MAIN_NAME, theme: 'dark',
        nameOf: (code: string) => NAMES[code as keyof typeof NAMES] || '',
        pageId: 'chart:' + MAIN,
    };
    page.cells = LAYOUT1.map(() => ({}));
    page.cellElements = LAYOUT1.map(() => {
        const el = new StubElement('div');
        el.className = 'desk-chart-cell';
        return el;
    });
    page.cellSymbols = LAYOUT1.slice();
    page.cellNames = names.slice();
    page.cellBars = LAYOUT1.map(() => []);
    page.cellItems = LAYOUT1.map(() => []);
    page.cellStrategy = LAYOUT1.map(() => '');
    page.cellHidden = LAYOUT1.map(() => new Set());
    page.cellLegendHosts = LAYOUT1.map(() => new StubElement('div'));
    page.cellLegendTitles = LAYOUT1.map(() => new StubElement('div'));
    page.cellLegendOhlc = LAYOUT1.map(() => new StubElement('div'));
    page.cellLegendRows = LAYOUT1.map(() => new StubElement('div'));
    page.cellSettings = [];
    page.cellCustom = [];
    page.host = new StubElement('div');
    page.legend = new StubElement('div');
    page.legendStyle = 'tradingview';
    page.watermarkMode = 'name';
    page.globalDefaults = { watermark: true, extra: {}, views: {} };
    page.activeCell = 0;
    return page;
}

describe('多布局每格名称隔离（布局1 → 8 格全铝合金2612 ✗）', () => {
    beforeAll(async () => {
        installDom();
        ({ ChartPage } = await import('../src/desk/chart-page'));
    });
    beforeEach(() => { installDom(); });

    it('被污染的 cellNames 不会让水印 / 标签显示主合约名 ✓', () => {
        const page = makePage();     // 8 格全是「铝合金2612」的脏数据
        expect(page._cellDisplayName(0)).toBe('聚丙烯2701');
        expect(page._cellDisplayName(1)).toBe('沪金2701');
        expect(page._cellDisplayName(7)).toBe('沪银2701');
        for (let cell = 0; cell < 8; cell += 1) {
            expect(page._cellDisplayName(cell)).not.toBe(MAIN_NAME);
        }
    });

    it('主合约那一格仍然显示主合约名（单图不会退化）✓', () => {
        const page = makePage(['', '', '', '', '', '', '', '']);
        page.cellSymbols = [MAIN, ...LAYOUT1.slice(1)];
        expect(page._cellDisplayName(0)).toBe(MAIN_NAME);
    });

    it('合约名查不到 → 回落到合约代码尾巴，绝不回落主合约名 ✓', () => {
        const page = makePage();
        page.cellSymbols = ['DCE.xx2701', ...LAYOUT1.slice(1)];
        page.cellNames = ['', '', '', '', '', '', '', ''];
        expect(page._cellDisplayName(0)).toBe('xx2701');
    });

    it('setCellNames([]) 清掉脏名 → 每格回到自己的合约名 ✓', () => {
        const page = makePage();
        page.setCellNames(new Array(8).fill(''));
        expect(page.cellNames).toEqual(new Array(8).fill(''));
        expect(page._cellDisplayName(0)).toBe('聚丙烯2701');
        expect(page._cellDisplayName(4)).toBe('PVC2701');
    });

    it('水印按每格自己的名称画（不再是 8 个铝合金）✓', () => {
        const page = makePage();
        page._refreshWatermarks();
        const marks = page.cellElements.map((el: StubElement) => {
            const node = el.querySelector('.desk-chart-watermark');
            return node ? node.textContent : '';
        });
        expect(marks).toEqual([
            '聚丙烯2701', '沪金2701', '塑料2701', '铁矿石2701',
            'PVC2701', 'PVC2701', '乙二醇2701', '沪银2701',
        ]);
    });
});
