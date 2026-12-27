import { describe, expect, it } from 'vitest';
import { chartPageSharedMethods } from '../src/desk/chart-page-shared';

function fakePage(over: Record<string, unknown> = {}) {
    const shows: Array<{ kind: string; text: string; options: any }> = [];
    let clears = 0;
    const page: any = {
        __localChartPage: false,
        options: { symbol: 'SHFE.demo', pageId: 'chart:SHFE.demo' },
        cellSymbols: ['SHFE.demo'],
        _showChartStatus(kind: string, text: string, options?: any) {
            shows.push({ kind, text, options });
        },
        _clearChartStatus() { clears += 1; },
        ...over,
    };
    Object.setPrototypeOf(page, chartPageSharedMethods);
    return { page, shows, clears: () => clears };
}

describe('A8 行情状态条', () => {
    it('failed → error + 原因 + 重试；connecting → loading', () => {
        const { page, shows, clears } = fakePage();
        page.setMarketStatus({
            local: false, symbol: 'SHFE.demo', status: 'failed',
            reason: '未连接行情源', remedy: '请先登录 / 连接对应数据源',
            retry: true,
        });
        expect(shows).toHaveLength(1);
        expect(shows[0].kind).toBe('error');
        expect(shows[0].text).toContain('未连接行情源');
        expect(shows[0].text).toContain('请先登录');
        expect(shows[0].options.retry).toBe(true);

        page.setMarketStatus({
            local: false, symbol: 'SHFE.demo', status: 'connecting',
            reason: '正在加载 K 线数据…', retry: true,
        });
        expect(shows[1].kind).toBe('loading');
        expect(shows[1].options.retry).toBe(true);

        page.setMarketStatus({
            local: false, symbol: 'SHFE.demo', status: 'live',
        });
        expect(clears()).toBe(1);
    });

    it('delayed → warning；不匹配的 symbol / 页面 / 本地标记被忽略', () => {
        const { page, shows } = fakePage();
        page.setMarketStatus({
            local: false, symbol: 'SHFE.demo', status: 'delayed',
            reason: '行情已 120 秒无更新', retry: true,
        });
        expect(shows[0].kind).toBe('warning');
        expect(shows[0].text).toContain('120');

        page.setMarketStatus({
            local: false, symbol: 'DCE.other', status: 'failed',
            reason: 'x', retry: true,
        });
        page.setMarketStatus({
            local: true, symbol: 'SHFE.demo', status: 'failed',
            reason: 'x', retry: true,
        });
        page.setMarketStatus({
            local: false, page: 'chart:other', symbol: 'SHFE.demo',
            status: 'failed', reason: 'x', retry: true,
        });
        expect(shows).toHaveLength(1);
    });

    it('本地页按 page 匹配（失败原因 + 重试）', () => {
        const { page, shows, clears } = fakePage({
            __localChartPage: true,
            options: { symbol: '', pageId: 'local:1' },
            cellSymbols: ['SHFE.demo'],
        });
        page.setMarketStatus({
            local: true, page: 'local:1', symbol: 'SHFE.demo',
            status: 'failed', reason: '未连接行情数据源',
            remedy: '登录后重试', retry: true,
        });
        expect(shows[0].kind).toBe('error');
        expect(shows[0].text).toContain('未连接行情数据源');
        page.setMarketStatus({
            local: true, page: 'local:1', symbol: 'SHFE.demo',
            status: 'live',
        });
        expect(clears()).toBe(1);
        page.setMarketStatus({
            local: true, page: 'local:2', symbol: 'SHFE.demo',
            status: 'failed', reason: 'x', retry: true,
        });
        expect(shows).toHaveLength(1);
    });
});
