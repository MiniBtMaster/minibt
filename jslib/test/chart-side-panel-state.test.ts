/**
 * 右侧栏「打开的侧栏页面」：关图表 / 保存布局时存，打开 / 应用布局后恢复 ✓
 * （用户 2026-12-26）
 */
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { installDom } from './dom';

const SHARED = readFileSync('src/desk/chart-page-shared.ts', 'utf8')
    .replace(/\r\n/g, '\n');
const APP = readFileSync('src/desk/app.ts', 'utf8').replace(/\r\n/g, '\n');
const RAIL = readFileSync('src/desk/chart-side-rail.ts', 'utf8')
    .replace(/\r\n/g, '\n');

/** 装好共享方法的假页面（真实页面是 `installChartPageSharedMethods(proto)` ✓） */
function makePage(M: any, opts: { key?: string; name?: string } = {}): any {
    const calls: string[] = [];
    const page: any = Object.assign({}, M);
    page.__localChartPage = true;
    page.options = { symbol: 'l2609_60', pageId: 'local:1' };
    page.sideRail = {
        currentPanel: 'alerts',
        setPanel: (name: string) => calls.push(name),
        calls,
    };
    page.boundLayoutKey = String(opts.key || '');
    page.boundLayoutName = String(opts.name || '');
    return page;
}

describe('右侧栏侧栏页状态：存 / 恢复', () => {
    it('★ 保存布局 → 存下当前侧栏页（按布局 key 分）✓', async () => {
        installDom();
        const M = (await import('../src/desk/chart-page-shared'))
            .chartPageSharedMethods as any;
        const page = makePage(M, { key: 'layout:abc', name: '我的布局' });
        page.saveSidePanel();
        expect(window.localStorage.getItem(
            'minibt.desk.chart.sidePanel.layout%3Aabc')).toBe('alerts');
    });

    it('没绑定布局 → 按「local:数据集#page」存 ✓', async () => {
        installDom();
        const M = (await import('../src/desk/chart-page-shared'))
            .chartPageSharedMethods as any;
        const page = makePage(M);
        page.sideRail.currentPanel = '';
        page.saveSidePanel();
        const key = 'minibt.desk.chart.sidePanel.'
            + encodeURIComponent('local:l2609_60#local:1');
        expect(window.localStorage.getItem(key)).toBe('');
    });

    it('★ 打开 / 应用布局 → setPanel 恢复存下来的那一页 ✓', async () => {
        installDom();
        const M = (await import('../src/desk/chart-page-shared'))
            .chartPageSharedMethods as any;
        const page = makePage(M, { key: 'layout:abc', name: '我的布局' });
        page.saveSidePanel();
        page.sideRail.calls.length = 0;
        page.sideRail.currentPanel = 'watchlist';
        page.restoreSidePanel();
        expect(page.sideRail.calls).toEqual(['alerts']);
    });

    it('没存过 → 不动（保持默认：自选）✓', async () => {
        installDom();
        const M = (await import('../src/desk/chart-page-shared'))
            .chartPageSharedMethods as any;
        const page = makePage(M, { key: 'layout:new', name: '新布局' });
        page.sideRail.calls.length = 0;
        page.restoreSidePanel();
        expect(page.sideRail.calls).toEqual([]);
    });

    it('★ 新建图表：右侧栏默认**收起**（点了才显示）✓', async () => {
        installDom();
        // 以前会把「全局上次用的面板」当默认 → 新建的图表被直接撑开 ✗
        window.localStorage.setItem('minibt.desk.chart.sidePanel', 'watchlist');
        const { ChartRightRail } = await import('../src/desk/chart-side-rail');
        const rail = new ChartRightRail({ initialSymbol: 'l2609_60' });
        expect(rail.panelName).toBe('');
        expect((rail as any).panel.style.display).toBe('none');
        // 点了才显示 ✓
        rail.setPanel('watchlist');
        expect(rail.panelName).toBe('watchlist');
        expect((rail as any).panel.style.display).toBe('');
        rail.destroy();
    });

    it('源码接线：关页签存 / 保存布局存 / 建 rail 与布局应用后恢复 ✓', () => {
        expect(RAIL).toContain('get currentPanel(): string {');
        // 默认收起：初始面板不再读全局 PANEL_KEY ✓
        expect(RAIL).toContain("this.preferredPanel = '';");
        expect(RAIL).not.toContain('const savedPanel = readStorage(PANEL_KEY);');
        expect(SHARED).toContain('this.restoreSidePanel?.();');
        // 关页签（app.ts）
        expect(APP).toContain('.saveSidePanel?.();');
        // 应用布局后恢复（app.ts）
        expect(APP).toContain('.restoreSidePanel?.();');
        const local = readFileSync('src/desk/local-chart-page.ts', 'utf8');
        const chart = readFileSync('src/desk/chart-page.ts', 'utf8');
        expect(local).toContain('this.saveSidePanel?.();');
        expect(chart).toContain('this.saveSidePanel?.();');
    });
});
