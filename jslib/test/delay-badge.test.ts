/** 行情行「延迟」徽标（P-G）：延迟行才显示，实时行没有 ✓ */
import { describe, expect, it } from 'vitest';
import { installDom } from './dom';

describe('delayed quote badge', () => {
    it('quoteDelayBadge / quoteDelayTitle 只对延迟行有内容', async () => {
        installDom();
        const { quoteDelayBadge, quoteDelayTitle } =
            await import('../src/desk/quote-page');
        const delayed = { symbol: 'GLOBAL.SPX', delay: 'PT30M',
            source: 'yahoo' } as never;
        const live = { symbol: 'SHFE.rb2610', source: 'tqsdk' } as never;
        expect(quoteDelayBadge(delayed)).toBe('延迟');
        expect(quoteDelayBadge(live)).toBe('');
        expect(quoteDelayTitle(delayed)).toContain('延迟');
        expect(quoteDelayTitle(delayed)).toContain('yahoo');
        expect(quoteDelayTitle(live)).toBe('');
    });

    it('DataGrid 支持列级 badge（渲染成 .pylc-dg-badge）', async () => {
        const fs = await import('node:fs');
        const path = await import('node:path');
        const url = await import('node:url');
        const here = path.dirname(url.fileURLToPath(import.meta.url));
        const grid = fs.readFileSync(
            path.resolve(here, '..', 'src', 'panels', 'data-grid.ts'),
            'utf8');
        expect(grid).toContain('badge?: (row: RowData) => string;');
        expect(grid).toContain("span.className = 'pylc-dg-badge';");
        // 报价页「代码」列挂上徽标 ✓
        const quote = fs.readFileSync(
            path.resolve(here, '..', 'src', 'desk', 'quote-page.ts'), 'utf8');
        expect(quote).toContain('badge: quoteDelayBadge');
        // 首页自选行也有 ✓
        const home = fs.readFileSync(
            path.resolve(here, '..', 'src', 'desk', 'home-page.ts'), 'utf8');
        expect(home).toContain('desk-home-delay-tag');
    });
});
