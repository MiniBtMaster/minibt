/**
 * 切合约**保持可视范围**（用户 2026-12-24）
 *
 * 需求：实时图表切换合约成功后，新合约的可视范围要和前一个合约一致
 * （以前 `resetForSymbol()` 清空 bars → 新数据 replace 全量 → `needsFit`
 *   `fitContent()` = 初始加载那种「显示全部」的范围 ✗）
 *
 * 做法：换合约那一刻先把当前**可视根数**记进 `cellVisibleBars`
 * （`_rememberVisibleBars`），数据到位时 `_applyPendingVisibleBars()` 自动
 * 按同样的根数 `setVisibleLogicalRange` ✓（`_fitIfNeeded()` 也优先用它）
 */
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { installDom } from './dom';

const SRC = readFileSync('src/desk/chart-page.ts', 'utf8')
    .replace(/\r\n/g, '\n');

function bars(count: number): Array<{ time: number }> {
    return Array.from({ length: count }, (_v, i) => ({ time: 1000 + i }));
}

function fakeHandler() {
    const calls: any[] = [];
    const scale = {
        getVisibleLogicalRange: () => ({ from: 680, to: 799 }),
        setVisibleLogicalRange: (range: any) => calls.push(range),
        fitContent: () => calls.push('fit'),
    };
    return {
        calls,
        scale,
        chart: { timeScale: () => scale },
    };
}

async function makePage(): Promise<any> {
    installDom();
    const { ChartPage } = await import('../src/desk/chart-page');
    const page: any = Object.create(ChartPage.prototype);
    const handler = fakeHandler();
    page.cells = [handler];
    page.handler = handler;
    page.cellBars = [bars(800)];
    page.bars = page.cellBars[0];
    page.cellVisibleBars = [0];
    page.replaying = false;
    page.needsFit = false;
    page.grid = { getBoundingClientRect: () => ({ width: 800, height: 600 }) };
    return page;
}

describe('切合约保持可视范围', () => {
    it('`_rememberVisibleBars` 记下当前可视根数（680..799 → 120 根）✓',
        async () => {
            const page = await makePage();
            expect(page.visibleBarsOf(0)).toBe(120);
            page._rememberVisibleBars(0);
            expect(page.cellVisibleBars[0]).toBe(120);
        });

    it('新合约数据到位 → 按同样的根数还原视窗（并清掉待定值）✓',
        async () => {
            const page = await makePage();
            page._rememberVisibleBars(0);
            // 换合约：旧 bars 清空 → 新合约 800 根
            page.cellBars[0] = bars(800);
            page.bars = page.cellBars[0];
            expect(page._applyPendingVisibleBars(0)).toBe(true);
            const range = page.cells[0].calls
                .filter((c: any) => c && typeof c === 'object').pop();
            expect(range).toEqual({ from: 680, to: 802 });   // 800-120 .. 800+2 ✓
            expect(page.cellVisibleBars[0]).toBe(0);
        });

    it('`_fitIfNeeded` 有待定可视根数时**不** fitContent ✓', async () => {
        const page = await makePage();
        page._rememberVisibleBars(0);
        page.needsFit = true;
        page._fitIfNeeded();
        expect(page.cells[0].calls).not.toContain('fit');
        expect(page.needsFit).toBe(false);
        expect(page.cellVisibleBars[0]).toBe(0);
    });

    it('没有待定值时才 fitContent（初始加载照旧）✓', async () => {
        const page = await makePage();
        page.needsFit = true;
        page._fitIfNeeded();
        expect(page.cells[0].calls).toContain('fit');
    });

    it('resetForSymbol：**先**记可视根数，**再**清 bars ✓', () => {
        const start = SRC.indexOf('resetForSymbol(): void {');
        expect(start).toBeGreaterThan(-1);
        const block = SRC.slice(start, start + 2600);
        const at = block.indexOf('this._rememberVisibleBars();');
        expect(at).toBeGreaterThan(-1);
        expect(at).toBeLessThan(block.indexOf('this.bars = [];'));
    });

    it('setCellSymbol（格级换合约）：清该格 bars 之前先记 ✓', () => {
        const start = SRC.indexOf('setCellSymbol(cell: number');
        expect(start).toBeGreaterThan(-1);
        const block = SRC.slice(start, start + 3200);
        const at = block.indexOf('this._rememberVisibleBars(index);');
        expect(at).toBeGreaterThan(-1);
        expect(at).toBeLessThan(block.indexOf('this.cellBars[index] = [];'));
    });

    it('`setBars` replace 后仍会应用一次待定可视根数 ✓', () => {
        const start = SRC.indexOf('if (replace) this._applyPendingVisibleBars(0);');
        expect(start).toBeGreaterThan(-1);
    });
});
