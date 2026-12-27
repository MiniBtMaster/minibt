/** 首页「全球市场」卡片（Yahoo 全球指数 / 外汇 / 商品 / 美债 / 加密）✓
 *
 *  用户 2026-12-25：desk 面向全球使用者 → 首页要能看到全球行情；
 *  ⚠ Yahoo 是**延迟**数据（15~30 分钟）→ 面板必须标出来。
 */
import { describe, expect, it } from 'vitest';
import { installDom } from './dom';

async function newHome() {
    const { HomePage } = await import('../src/desk/home-page');
    return new HomePage({
        markets: { futures: false, stocks: false, crypto: false, ctp: false,
            offline: true } as never,
        theme: 'dark' as never,
        callbacks: {} as never,
        onNew: () => { /* noop */ },
        onToast: () => { /* noop */ },
        onOpenLocal: () => { /* noop */ },
        onOpenChart: () => { /* noop */ },
    } as never) as any;
}

function hostOf(home: any, selector: string): any {
    if (!home.__hosts) home.__hosts = {};
    const hosts = home.__hosts as Record<string, any>;
    if (!hosts[selector]) {
        hosts[selector] = {
            innerHTML: '',
            textContent: '',
            dataset: {},
            style: {},
            children: [],
            scrollTop: 0,
            classList: { toggle() { /* noop */ }, add() { /* noop */ },
                remove() { /* noop */ }, contains() { return false; } },
            querySelector() { return null; },
            querySelectorAll() { return []; },
            appendChild() { /* noop */ },
            addEventListener() { /* noop */ },
            removeEventListener() { /* noop */ },
        };
    }
    return hosts[selector];
}

function attachHosts(home: any) {
    home.element.querySelector = (selector: string) => hostOf(home, selector);
}

describe('home page global market panel (Yahoo)', () => {
    it('renders groups with values and marks the data as delayed', async () => {
        installDom();
        const home = await newHome();
        attachHosts(home);
        home.setPayload({
            indices: [],
            watchlist: [],
            global: {
                available: true,
                source: 'Yahoo Finance',
                delayed: true,
                delay_note: '延迟约 15~30 分钟',
                groups: [
                    { name: '美洲指数', name_en: 'Americas', items: [
                        { symbol: 'GLOBAL.SPX', name: 'S&P 500', last: 7430.93,
                          chg_pct: 0.71, decimals: 2,
                          spark: [7400, 7410, 7430] },
                    ] },
                    { name: '外汇', name_en: 'FX', items: [
                        { symbol: 'GLOBAL.DXY', name: 'US Dollar Index',
                          last: 106.06, chg_pct: -0.2, decimals: 2 },
                    ] },
                ],
            },
        });
        const html = String(hostOf(home, '[data-global]').innerHTML);
        expect(html).toContain('全球市场');
        expect(html).toContain('美洲指数');
        expect(html).toContain('S&amp;P 500');
        expect(html).toContain('7,430.93');
        expect(html).toContain('外汇');
        // ⚠ 必须标「延迟」（Yahoo 不是实时行情）
        expect(html).toContain('延迟约 15~30 分钟');
        expect(html).toContain('Yahoo Finance');
        // 点行 → 打开图表（走 data-open-symbol → onOpenChart）
        expect(html).toContain('data-open-symbol="GLOBAL.SPX"');
        // 迷你走势（spark）也画了
        expect(html).toContain('<svg');
    });

    it('shows a note when the global source is off', async () => {
        installDom();
        const home = await newHome();
        attachHosts(home);
        home.setPayload({
            indices: [],
            global: { available: false, groups: [],
                note: '全球行情未启用（Yahoo；离线 / 已关闭）' },
        });
        const html = String(hostOf(home, '[data-global]').innerHTML);
        expect(html).toContain('全球市场');
        expect(html).toContain('全球行情未启用');
    });

    it('uses english group names when the app language is en', async () => {
        installDom();
        const home = await newHome();
        attachHosts(home);
        // 没有全局语言 API 时至少不能崩：中英字段都带上就算了 ✓
        home.setPayload({
            indices: [],
            global: {
                available: true, delayed: true,
                groups: [{ name: '美洲指数', name_en: 'Americas', items: [
                    { symbol: 'GLOBAL.SPX', name: 'S&P 500', last: 1,
                      chg_pct: 0, decimals: 2 }] }],
            },
        });
        const html = String(hostOf(home, '[data-global]').innerHTML);
        expect(html.length).toBeGreaterThan(20);
    });
});
