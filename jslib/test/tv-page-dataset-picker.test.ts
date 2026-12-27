/**
 * 「指标和策略」页：分组下拉右边**本地数据搜索按钮** ✓（用户 2026-12-26）
 *
 * 用途：设置「默认用哪个本地数据」来显示这些指标 / 策略（以前 `openTvIndicator`
 * 里写死 `const dataset = 'test'` ✗）。
 */
import { beforeEach, describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { TvPage } from '../src/desk/tv-page';
import { DomStub, installDom } from './dom';

const APP = readFileSync('src/desk/app.ts', 'utf8').replace(/\r\n/g, '\n');
const PAGE = readFileSync('src/desk/tv-page.ts', 'utf8').replace(/\r\n/g, '\n');

let dom: DomStub;

beforeEach(() => {
    dom = installDom();
});

function makePage(extra: Record<string, unknown> = {}): {
    page: TvPage;
    calls: Array<[string, Record<string, unknown>]>;
    picked: string[];
} {
    const calls: Array<[string, Record<string, unknown>]> = [];
    const picked: string[] = [];
    const page = new TvPage({
        id: 'tv',
        theme: 'dark',
        onCommand: (cmd, payload) => calls.push([cmd, payload || {}]),
        onToast: () => undefined,
        onApply: () => undefined,
        onOpen: () => undefined,
        charts: () => [],
        onApplyToChart: () => undefined,
        dataset: 'pp2609_60',
        onPickDataset: (name: string) => picked.push(name),
        ...extra,
    } as never);
    return { page, calls, picked };
}

describe('指标和策略：本地数据搜索按钮', () => {
    it('★ 按钮在**分组下拉右边**，显示当前默认数据集 ✓', () => {
        const { page } = makePage();
        const html = String(page.element.innerHTML || '');
        const selectAt = html.indexOf('<select data-tv-group>');
        const buttonAt = html.indexOf('data-tv-dataset');
        expect(selectAt).toBeGreaterThan(-1);
        expect(buttonAt).toBeGreaterThan(selectAt);
        expect(html).toContain('desk-tv-dataset');
        expect(html).toContain('🔍 pp2609_60');
    });

    it('没传 dataset → 默认 `test`（和以前一致）✓', () => {
        const { page } = makePage({ dataset: '' });
        expect(String(page.element.innerHTML)).toContain('🔍 test');
    });

    it('setDataset 会改按钮文字 ✓', () => {
        const { page } = makePage();
        page.setDataset('l2609_60');
        // DOM stub 不解析 innerHTML → 直接看渲染出来的 HTML ✓
        expect(String(page.element.innerHTML)).toContain('🔍 l2609_60');
        expect(String(page.element.innerHTML)).not.toContain('🔍 pp2609_60');
    });

    it('★ 点搜索 → 先刷本地数据列表 + 弹 SymbolSearch（和本地图表同一个）✓',
        () => {
            const { page, calls } = makePage();
            page.setLocalItems([
                { name: 'l2609_60', source: '内置', rows: 10000 },
                { name: 'pp2609_60', source: '内置', rows: 10000 },
            ]);
            calls.length = 0;
            page.openDatasetSearch();
            expect(calls.some(([cmd]) => cmd === 'local_list')).toBe(true);
            const mask = dom.body.children.find(
                (child) => String(child.className).includes('pylc-ss-mask'));
            expect(mask, 'SymbolSearch 弹窗挂到 body').toBeTruthy();
        });

    it('★ 选中某个数据集 → onPickDataset(name) ✓', () => {
        const { page, picked } = makePage();
        page.setLocalItems([{ name: 'l2609_60', source: '内置', rows: 10000 }]);
        page.openDatasetSearch();
        const search = (page as unknown as { datasetSearch: any })
            .datasetSearch;
        expect(search).toBeTruthy();
        search.onPickCallback({ symbol: 'l2609_60' });
        expect(picked).toEqual(['l2609_60']);
    });

    it('本地列表按关键词过滤（给 SymbolSearch 的 items）✓', () => {
        const { page } = makePage();
        page.setLocalItems([
            { name: 'l2609_60', source: '内置', rows: 10000 },
            { name: 'pp2609_60', source: '内置', rows: 10000 },
        ]);
        page.openDatasetSearch();
        const search = (page as unknown as { datasetSearch: any })
            .datasetSearch;
        expect(search.items.length).toBe(2);
        search.onQueryCallback('l2609');
        expect(search.items.length).toBe(1);
        expect(search.items[0].symbol).toBe('l2609_60');
    });

    it('源码：tvT 词条 + CSS（长名字省略号）都在 ✓', () => {
        const dict = readFileSync('src/desk/i18n/tv-dict.ts', 'utf8');
        expect(dict).toContain('搜索本地数据（CSV 名称）…');
        const css = readFileSync('src/desk/desk-pages.css', 'utf8');
        expect(css).toContain('.desk-tv-dataset {');
        expect(PAGE).toContain("onCommand('local_list', {})");
        expect(PAGE).toContain("onCommand('local_add_folder', {})");
    });
});

describe('app.ts 接线：默认本地数据（源码）', () => {
    it('★ openTvIndicator 不再写死 `test`，用 tvDatasetName() ✓', () => {
        expect(APP).toContain('const dataset = this.tvDatasetName();');
        expect(APP).not.toContain("const dataset = 'test';");
    });

    it('tv 页传了 dataset + onPickDataset，选中后记住（localStorage）✓', () => {
        expect(APP).toContain('dataset: this.tvDatasetName(),');
        expect(APP).toContain('onPickDataset: (name: string) => this.setTvDataset(name),');
        expect(APP).toContain("const TV_DATASET_KEY = 'desk.tvPage.dataset';");
        expect(APP).toContain('window.localStorage.setItem(TV_DATASET_KEY, value);');
    });

    it('后端 local_data 补丁同步给 tv 页（搜索列表才有数据）✓', () => {
        expect(APP).toContain('this.tvPage?.setLocalItems(');
    });
});


describe('默认数据搜索：本地 CSV / 通达信 分页 chips（用户 2026-12-26）', () => {
    const TDX = {
        periods: [
            { key: 'day', label: '日线', count: 9573 },
            { key: '5m', label: '5 分钟', count: 0 },
        ],
        total: 9573,
        roots: ['C:/tdx'],
    };

    it('★ 有 chips：本地 CSV + 通达信各周期（带条数）✓', () => {
        const { page } = makePage();
        page.setLocalItems([{ name: 'l2609_60', source: '内置', rows: 10000 }],
            TDX);
        page.openDatasetSearch();
        const search = (page as unknown as { datasetSearch: any })
            .datasetSearch;
        expect(Array.isArray(search.markets)).toBe(true);
        expect(search.markets[0]).toEqual({ key: '', label: '本地 CSV' });
        expect(search.markets[1].key).toBe('tdx-day');
        expect(search.markets[1].label).toBe('通达信日线（9573）');
        expect(search.markets[2].key).toBe('tdx-5m');
        expect(search.market).toBe('');          // 默认停在「本地 CSV」✓
    });

    it('★ 选通达信 chip → 发 local_tdx_list（分页）；滚到底要下一页 ✓', () => {
        const { page, calls } = makePage();
        page.setLocalItems([], TDX);
        page.openDatasetSearch();
        const search = (page as unknown as { datasetSearch: any })
            .datasetSearch;
        calls.length = 0;
        search.onMarketCallback('tdx-day');
        let hit = calls.filter(([cmd]) => cmd === 'local_tdx_list').pop();
        expect(hit).toBeTruthy();
        expect(hit![1].period).toBe('day');
        expect(hit![1].offset).toBe(0);
        // 后端回第一页（has_more=true）→ 再滚到底 → offset = 已加载数 ✓
        page.setTdxList({
            items: [{ key: 'sh600000', code: '600000', market: 'SH' }],
            offset: 0, total: 9573, has_more: true,
        });
        expect(search.items.length).toBe(1);
        expect(search.items[0].symbol).toBe('sh600000');
        calls.length = 0;
        search.onMoreCallback();
        hit = calls.filter(([cmd]) => cmd === 'local_tdx_list').pop();
        expect(hit![1].offset).toBe(1);
    });

    it('切回「本地 CSV」→ 回到 CSV 列表过滤（不发 local_tdx_list）✓', () => {
        const { page, calls } = makePage();
        page.setLocalItems([{ name: 'l2609_60', source: '内置', rows: 10000 }],
            TDX);
        page.openDatasetSearch();
        const search = (page as unknown as { datasetSearch: any })
            .datasetSearch;
        search.onMarketCallback('tdx-day');
        calls.length = 0;
        search.onMarketCallback('');
        expect(calls.some(([cmd]) => cmd === 'local_tdx_list')).toBe(false);
        expect(search.items.length).toBe(1);
        expect(search.items[0].symbol).toBe('l2609_60');
    });

    it('不在通达信分页时 `setTdxList` 直接丢掉（别把 CSV 列表顶掉）✓', () => {
        const { page } = makePage();
        page.setLocalItems([{ name: 'l2609_60', source: '内置', rows: 10000 }],
            TDX);
        page.openDatasetSearch();
        const search = (page as unknown as { datasetSearch: any })
            .datasetSearch;
        page.setTdxList({ items: [{ key: 'x', code: '600000' }], offset: 0 });
        expect(search.items.length).toBe(1);
        expect(search.items[0].symbol).toBe('l2609_60');
    });
});
