/** 首页「布局」面板：本地图表 / 实时图表切换 + 陈列 + 双击打开 ✓
 *
 *  用户 2026-12-24：「最近打开」与左侧「最近打开」分组重复 → 中间右下那块
 *  改成「布局」面板（本地图表布局 / 实时图表布局两份已保存布局，双击打开）。
 */
import { describe, expect, it } from 'vitest';
import { installDom } from './dom';

async function newHome() {
    const { HomePage } = await import('../src/desk/home-page');
    const commands: Array<{ cmd: string; payload: any }> = [];
    const opened: Array<{ local: boolean; row: any }> = [];
    const home = new HomePage({
        markets: { futures: true, stocks: false, crypto: false, ctp: false,
            offline: false } as never,
        theme: 'dark' as never,
        onCommand: (cmd: string, payload?: Record<string, unknown>) => {
            commands.push({ cmd, payload });
        },
        onOpenLayout: (local: boolean, row: any) => {
            opened.push({ local, row });
        },
        onNew: () => { /* noop */ },
        onToast: () => { /* noop */ },
        onOpenLocal: () => { /* noop */ },
        onOpenChart: () => { /* noop */ },
    } as never) as any;
    const hosts: Record<string, { innerHTML: string }> = {};
    home.element.querySelector = (selector: string) => {
        if (!hosts[selector]) hosts[selector] = { innerHTML: '' };
        return hosts[selector] as never;
    };
    return { home, commands, opened, hosts };
}

const LOCAL_ROW = {
    key: '本地布局1', name: '本地布局1', scope: 'local', cols: 2, rows: 1,
    cycle: 60, count: 2, shape: '左右两图', favorite: true,
    desc: '左右两图 · 1分 · l2609_60 | test',
    cells: [{ symbol: 'l2609_60' }, { symbol: 'test' }],
};

const REAL_ROW = {
    key: '布局1', name: '布局1', scope: 'realtime', cols: 2, rows: 1,
    cycle: 60, count: 2, shape: '左右两图',
    desc: '左右两图 · 1分 · SHFE.rb2601 | DCE.i2601',
    cells: [{ symbol: 'SHFE.rb2601' }, { symbol: 'DCE.i2601' }],
};

describe('home layouts panel', () => {
    it('renders saved local layouts with tabs and double-click rows', async () => {
        installDom();
        const { home, hosts } = await newHome();
        home.setLayouts({ local: true, items: [LOCAL_ROW] });
        const html = String(hosts['[data-layouts]']?.innerHTML || '');
        expect(html).toContain('布局');
        expect(html).toContain('data-layout-tab="local"');
        expect(html).toContain('data-layout-tab="realtime"');
        expect(html).toContain('本地图表');
        expect(html).toContain('实时图表');
        expect(html).toContain('本地布局1');
        expect(html).toContain('左右两图 · 1分 · l2609_60 | test');
        expect(html).toContain('data-layout-row="1"');
        expect(html).toContain('data-layout-key="本地布局1"');
        expect(html).toContain('data-layout-scope="local"');
        // 收藏的布局带 ★ ✓
        expect(html).toContain('desk-home-layout-star');
        // 本地 tab 是选中态，实时布局不会混进来 ✓
        expect(html).toContain('desk-home-layout-tab on"\n                        data-layout-tab="local"');
        expect(html).not.toContain('SHFE.rb2601');
    });

    it('switches to realtime layouts and requests a fresh list', async () => {
        installDom();
        const { home, commands, hosts } = await newHome();
        home.setLayouts({ local: true, items: [LOCAL_ROW] });
        home.setLayouts({ local: false, items: [REAL_ROW] });
        home.setLayoutTab('realtime');
        const html = String(hosts['[data-layouts]']?.innerHTML || '');
        expect(html).toContain('布局1');
        expect(html).toContain('SHFE.rb2601 | DCE.i2601');
        expect(html).not.toContain('本地布局1');
        expect(html).toContain('data-layout-scope="realtime"');
        const last = commands[commands.length - 1];
        expect(last.cmd).toBe('layouts');
        expect(last.payload).toEqual({ local: false });
        expect(home.layoutTab).toBe('realtime');
    });

    it('shows an empty hint when the active tab has no layouts', async () => {
        installDom();
        const { home, hosts } = await newHome();
        home.setLayouts({ local: true, items: [] });
        const html = String(hosts['[data-layouts]']?.innerHTML || '');
        expect(html).toContain('还没有本地图表布局');
        expect(html).toContain('保存当前布局');
        expect(html).not.toContain('data-layout-row="1"');
    });

    it('double-clicking a row opens the layout of the active tab', async () => {
        installDom();
        const { home, opened } = await newHome();
        home.setLayouts({ local: true, items: [LOCAL_ROW] });
        home.setLayouts({ local: false, items: [REAL_ROW] });
        home._openLayoutRow('本地布局1');
        expect(opened).toHaveLength(1);
        expect(opened[0].local).toBe(true);
        expect(opened[0].row.key).toBe('本地布局1');
        home.setLayoutTab('realtime');
        home._openLayoutRow('布局1');
        expect(opened).toHaveLength(2);
        expect(opened[1].local).toBe(false);
        expect(opened[1].row.cells[0].symbol).toBe('SHFE.rb2601');
    });
});