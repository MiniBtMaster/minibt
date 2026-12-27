/**
 * 自选面板：行情推来时**只更新数字**，不整块重建 DOM ✓（用户 2026-12-26）
 *
 * 背景：`setRows()` 每拍（~2Hz）都会 `panelBody.textContent = ''` + 重建整个
 * 自选列表 → QtWebEngine 反复销毁 / 重建 DOM 会持续漏内存（PI 对话区当年就是
 * 这么涨到 3.6GB 的）→ 结构没变时只改文字节点。
 */
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { installDom } from './dom';

const SOURCE = readFileSync('src/desk/chart-side-rail.ts', 'utf8')
    .replace(/\r\n/g, '\n');

describe('自选面板增量刷新', () => {
    it('★ 结构没变 → 行节点复用（同一个 DOM 节点，只改数字）✓', async () => {
        installDom();
        const store = await import('../src/desk/watch-store');
        const { ChartRightRail } = await import('../src/desk/chart-side-rail');
        store.toggleFavorite('SHFE.rb2601');
        const rail: any = new ChartRightRail({});
        rail.setPanel('watchlist');
        rail.setRows([{ symbol: 'SHFE.rb2601', name: '螺纹', last: 100,
            chg_pct: 1.2, decimals: 2 }]);
        const row = rail.element.querySelector('.desk-watch-row');
        expect(row).toBeTruthy();
        const lastEl = rail.element.querySelector('.desk-watch-last');
        const pctEl = rail.element.querySelector('.desk-watch-pct');
        expect(lastEl.textContent).toBe('100.00');
        // 再来一拍行情（同一个 symbol，只是价格变了）
        rail.setRows([{ symbol: 'SHFE.rb2601', name: '螺纹', last: 101.5,
            chg_pct: 2.5, decimals: 2 }]);
        expect(rail.element.querySelector('.desk-watch-row')).toBe(row);
        expect(lastEl.textContent).toBe('101.50');
        expect(pctEl.textContent).toContain('2.50');
    });

    it('结构变了（多选 / 排序）→ 还是走整块重建 ✓', async () => {
        installDom();
        const store = await import('../src/desk/watch-store');
        const { ChartRightRail } = await import('../src/desk/chart-side-rail');
        store.toggleFavorite('SHFE.rb2601');
        const rail: any = new ChartRightRail({});
        rail.setPanel('watchlist');
        rail.setRows([{ symbol: 'SHFE.rb2601', name: '螺纹', last: 100,
            chg_pct: 1.2, decimals: 2 }]);
        const row = rail.element.querySelector('.desk-watch-row');
        rail.sortKey = 'pct';                 // 排序变了 → 结构签名变
        rail.setRows([{ symbol: 'SHFE.rb2601', name: '螺纹', last: 100,
            chg_pct: 1.2, decimals: 2 }]);
        const next = rail.element.querySelector('.desk-watch-row');
        expect(next).toBeTruthy();
        expect(next).not.toBe(row);
    });

    it('源码：_renderPanel 先试增量 / 信息卡按签名跳过 ✓', () => {
        const at = SOURCE.indexOf('private _renderPanel(): void {');
        const block = SOURCE.slice(at, at + 500);
        expect(block).toContain('this._patchWatchValues()');
        expect(SOURCE).toContain('private _patchWatchValues(): boolean {');
        expect(SOURCE).toContain('private _watchStructSig(): string {');
        expect(SOURCE).toContain('this.watchSig = this._watchStructSig();');
        expect(SOURCE).toContain('this.watchRowDom.clear();');
        const info = SOURCE.slice(
            SOURCE.indexOf('private _renderInfo(): void {'), 
            SOURCE.indexOf('private _renderInfo(): void {') + 600);
        expect(info).toContain('if (sig === this.infoSig && this.infoCard.firstChild) return;');
    });
});


describe('自选面板：关了再开不能白板（用户 2026-12-26）', () => {
    it('★ setPanel(\'\') → 再 setPanel(\'watchlist\') 行还在 ✓', async () => {
        installDom();
        const store = await import('../src/desk/watch-store');
        const { ChartRightRail } = await import('../src/desk/chart-side-rail');
        store.toggleFavorite('SHFE.rb2601');
        const rail: any = new ChartRightRail({});
        rail.setPanel('watchlist');
        rail.setRows([{ symbol: 'SHFE.rb2601', name: '螺纹', last: 100,
            chg_pct: 1.2, decimals: 2 }]);
        expect(rail.element.querySelector('.desk-watch-row')).toBeTruthy();
        rail.setPanel('');                       // 关掉（用户点自选按钮）
        rail.setPanel('watchlist');              // 再点开
        // ★ 以前这里白板：`_patchWatchValues()` 以为结构没变 → 跳过重建 ✗
        expect(rail.element.querySelector('.desk-watch-row')).toBeTruthy();
        expect(String(rail.element.querySelector('.desk-watch-last').textContent))
            .toBe('100.00');
    });
});
