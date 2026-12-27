/** 首页「本地数据行」：明确标「本地」+ 永不请求在线行情 ✓
 *
 *  用户 2026-12-23：首页「最近打开」里的本地数据集（`l2609_60`）要看得更明白，
 *  而且**永远不要**去请求在线行情（以前被当天勤合约订阅 → 行情泵每拍告警 ✗）
 *
 *  ⚠ 这里的 DOM stub 只认 class 选择器，也不解析 innerHTML → 用假 host 接住
 *    `[data-preview]` 的 innerHTML 来断言 ✓（「最近打开」面板已换成「布局」面板）
 */
import { describe, expect, it } from 'vitest';
import { installDom } from './dom';

type PreviewCall = { symbol: string; cycle: number; local?: boolean };

async function newHome(calls: PreviewCall[]) {
    const { HomePage } = await import('../src/desk/home-page');
    return new HomePage({
        markets: { futures: true, stocks: false, crypto: false, ctp: false,
            offline: false } as never,
        theme: 'dark' as never,
        callbacks: {} as never,
        onNew: () => { /* noop */ },
        onToast: () => { /* noop */ },
        onOpenLocal: () => { /* noop */ },
        onOpenChart: () => { /* noop */ },
        onPreviewBars: (symbol: string, cycle: number, local?: boolean) => {
            calls.push({ symbol, cycle, local });
        },
    } as never) as any;
}

describe('home page local dataset rows', () => {
    it('marks the mini-chart with a 本地 badge', async () => {
        installDom();
        const calls: PreviewCall[] = [];
        const home = await newHome(calls);
        const hosts: Record<string, { innerHTML: string }> = {};
        home.element.querySelector = (selector: string) => {
            if (!hosts[selector]) hosts[selector] = { innerHTML: '' };
            return hosts[selector] as never;
        };
        home.recordRecent('l2609_60', 'L2609_60', 'local');
        home.recordRecent('DCE.pp2701', 'PP2701', 'chart');
        // 迷你图（本地行）：标题旁有「本地」+ 按钮是「打开本地图表 ↗」✓
        home.previewSymbol = 'l2609_60';
        home.renderPreview();
        const html = String(hosts['[data-preview]']?.innerHTML || '');
        expect(html).toContain('data-preview-local="1"');
        expect(html).toContain('打开本地图表 ↗');
        expect(html).toContain('不订阅在线行情');
    });

    it('asks the backend for local static bars only (never online quotes)', async () => {
        installDom();
        const calls: PreviewCall[] = [];
        const home = await newHome(calls);
        home.recordRecent('l2609_60', 'L2609_60', 'local');
        home.previewSymbol = 'l2609_60';
        home._requestBars(undefined, true);
        const localCall = calls[calls.length - 1];
        expect(localCall.symbol).toBe('l2609_60');
        expect(localCall.local).toBe(true);
        // 在线合约 → local=false（照常走在线行情 ✓）
        calls.length = 0;
        home.recordRecent('DCE.pp2701', 'PP2701', 'chart');
        home.previewSymbol = 'DCE.pp2701';
        home._requestBars(undefined, true);
        expect(calls[calls.length - 1].local).toBe(false);
    });
});
