/** 收盘提示：同一品种 + 同一收盘时段只提示一次（跨页面 / 刷新持久化）✓ */
import { beforeEach, describe, expect, it } from 'vitest';
import { installDom } from './dom';
import { chartPageSharedMethods } from '../src/desk/chart-page-shared';

function makePage(shows: any[]) {
    const page: any = {
        __localChartPage: false,
        options: { symbol: 'SHFE.demo', pageId: 'chart:SHFE.demo' },
        cellSymbols: ['SHFE.demo'],
        _showChartStatus(kind: string, text: string, options?: any) {
            shows.push({ kind, text, options });
        },
        _clearChartStatus() { /* ignore */ },
    };
    Object.setPrototypeOf(page, chartPageSharedMethods);
    return page;
}

describe('market closed notice once per close session', () => {
    beforeEach(() => {
        installDom();
        window.localStorage.clear();
    });

    it('suppresses repeated pushes / reopened pages for same notice_key', () => {
        const shows: any[] = [];
        const payload = {
            local: false, symbol: 'SHFE.demo', status: 'closed',
            reason: '已收盘（15:00），下一交易时段 21:00 开盘，暂无新行情',
            remedy: '', retry: false,
            notice_key: 'cn_futures|SHFE.demo|2026-12-23|1798018800',
            next_open: 1798038000, session_end: 1798018800,
        };
        const page = makePage(shows);
        page.setMarketStatus(payload);
        page.setMarketStatus({ ...payload });
        // 模拟刷新 / 新开一页（新实例，但 localStorage 仍记住）
        const reopened = makePage(shows);
        reopened.setMarketStatus({ ...payload });
        expect(shows).toHaveLength(1);
        expect(shows[0].options.key).toContain('closed|cn_futures');
        expect(shows[0].options.autoHideSeconds).toBe(10);
        // 新收盘时段（例如下一个交易日 / 夜盘收盘）→ 允许再提示一次 ✓
        const nextSession = {
            ...payload,
            notice_key: 'cn_futures|SHFE.demo|2026-12-24|1798105200',
            reason: '已收盘（15:00），下一交易时段 21:00 开盘，暂无新行情',
        };
        reopened.setMarketStatus(nextSession);
        expect(shows).toHaveLength(2);
    });

    it('persists ignored close notice but still allows new session', () => {
        const shows: any[] = [];
        const page = makePage(shows);
        const payload = {
            local: false, symbol: 'SHFE.demo', status: 'closed',
            reason: '已收盘', remedy: '', retry: false,
            notice_key: 'cn_futures|SHFE.demo|2026-12-23|100',
        };
        page.setMarketStatus(payload);
        expect(shows).toHaveLength(1);
        page.chartStatus = { kind: 'warning', text: '已收盘', key: shows[0].options.key };
        page._ignoreChartStatus();
        const reopened = makePage(shows);
        reopened.setMarketStatus({ ...payload });
        expect(shows).toHaveLength(1);
        reopened.setMarketStatus({ ...payload, notice_key: 'cn_futures|SHFE.demo|2026-12-23|200' });
        expect(shows).toHaveLength(2);
    });
});
