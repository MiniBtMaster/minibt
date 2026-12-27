/**
 * 热力图右键「在表格中查看」= **只切视图**（用户 2026-12-25）
 *
 * 以前点它会把搜索框改成该代码 → 表格被过滤成只剩那一个标的，
 * 同「类型 / 交易所」的其它标的全没了 ✗
 * 现在：`setView('table')`（保持筛选不变）+ 把这一行高亮并滚到可见 ✓
 */
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';

const QUOTE = readFileSync('src/desk/quote-page.ts', 'utf8')
    .replace(/\r\n/g, '\n');

function menuBlock(): string {
    const at = QUOTE.indexOf("label: '在表格中查看'");
    expect(at).toBeGreaterThan(-1);
    // 取这一项到 `});` 为止
    const end = QUOTE.indexOf('\n        });', at);
    return QUOTE.slice(at, end > 0 ? end + 12 : at + 600);
}

describe('热力图 → 表格：只切视图，不按标的过滤', () => {
    it('「在表格中查看」里有 `setView(\'table\')` ✓', () => {
        expect(menuBlock()).toContain("this.setView('table');");
    });

    it('**不再**把搜索框写成该代码（以前会过滤成只剩一个标的 ✗）', () => {
        const block = menuBlock();
        expect(block).not.toContain('this.search.value = symbol');
        expect(block).not.toContain('_scheduleSearch');
    });

    it('切过去后把这一行高亮 + 滚到可见 ✓', () => {
        const block = menuBlock();
        expect(block).toContain('this.selectedSymbol = symbol;');
        expect(block).toContain('this.grid.select(symbol, true);');
    });

    it('`setView(\'table\')` 本身会保留当前筛选并重新上报可见集合 ✓', () => {
        const at = QUOTE.indexOf("setView(view: 'table' | 'heatmap'): this {");
        expect(at).toBeGreaterThan(-1);
        const block = QUOTE.slice(at, at + 1600);
        expect(block).toContain('this._scheduleVisible();');
        expect(block).not.toContain('this.search.value =');
    });
});
