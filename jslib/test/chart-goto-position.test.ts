/**
 * 底栏「前往数据位置」（日历图标，0%–90%）
 *
 * 用户 2026-12-25：「底栏前往数据位置的按钮功能好像还没实现，点了没反应」
 * 根因：`new ChartBottomBar({...})` 没传 `onGotoPercent` → 菜单点了是空转 ✗
 *
 * 现在的口径：
 *  * 目标格 = `activeCell`（**鼠标最后点的那格**）✓
 *  * 百分比按「**当前图表上已经加载的** K 线根数」算（本地 = 已写进 series 的
 *    根数 `_cellAppliedCount`，不是下载总量）✓
 *  * 保留当前可视根数，靠尾部时自动贴住最后一根（不留大片空白）✓
 */
import { describe, expect, it } from 'vitest';
import { installDom } from './dom';
import { installChartPageSharedMethods } from '../src/desk/chart-page-shared';

const SOURCE_SHARED = 'src/desk/chart-page-shared.ts';

function bars(count: number): Array<{ time: number }> {
    return Array.from({ length: count }, (_item, index) => ({
        time: 1_700_000_000 + index * 60,
    }));
}

describe('底栏「前往数据位置」按钮', () => {
    it('菜单 0%–90%，当前所在位置打 ✓；点了就回调 onGotoPercent ✓',
        async () => {
            const dom = installDom();
            const { ChartBottomBar } =
                await import('../src/desk/chart-bottom-bar');
            const picks: number[] = [];
            const bar = new ChartBottomBar({
                onGotoPercent: (percent: number) => picks.push(percent),
                gotoState: () => ({ total: 1000, percent: 30 }),
            });
            const button = bar.element.querySelector('.desk-goto-btn')!;
            expect(button).toBeTruthy();
            button.click();
            const menu = dom.body.children[0] as any;
            const rows = menu.children as any[];
            expect(rows.length).toBe(10);
            expect(rows[0].children[0].textContent).toBe('0%');
            expect(rows[3].children[0].textContent).toBe('✓ 30%');
            expect(rows[9].children[0].textContent).toBe('90%');
            rows[5].click();
            expect(picks).toEqual([50]);
            bar.destroy();
        });

    it('没有数据 → 菜单给一句「还没有 K 线数据」（而不是空菜单）✓',
        async () => {
            const dom = installDom();
            const { ChartBottomBar } =
                await import('../src/desk/chart-bottom-bar');
            const picks: number[] = [];
            const bar = new ChartBottomBar({
                onGotoPercent: (percent: number) => picks.push(percent),
                gotoState: () => ({ total: 0, percent: -1 }),
            });
            bar.element.querySelector('.desk-goto-btn')!.click();
            const menu = dom.body.children[0] as any;
            expect(menu.children.length).toBe(1);
            expect(menu.children[0].children[0].textContent)
                .toContain('还没有 K 线数据');
            expect(menu.children[0].classList.contains('disabled')).toBe(true);
            expect(picks).toEqual([]);
            bar.destroy();
        });
});

describe('_applyGotoPercent：按「已加载的数据」定位', () => {
    /** 一个够用的假图表页（本地图表模式） */
    function makeFake(options: { total?: number; applied?: number;
                                 raw?: number; width?: number;
                                 cells?: number; activeCell?: number;
                                 from?: number } = {}): any {
        const ranges: any[] = [];
        const toasts: string[] = [];
        const cleared: string[] = [];
        const count = options.cells ?? 1;
        const width = options.width ?? 200;
        const from = options.from ?? 0;
        const cells = Array.from({ length: count }, (_item, index) => ({
            chart: {
                timeScale: () => ({
                    setVisibleLogicalRange: (range: any) => {
                        ranges.push({ cell: index, ...range });
                    },
                    getVisibleLogicalRange: () => ({
                        from, to: from + width,
                    }),
                }),
            },
        }));
        const barsList = Array.from({ length: count }, (_item, index) => bars(
            options.raw ?? 10000));
        const applied = options.applied ?? options.total ?? 1000;
        const fake: any = {
            cells,
            activeCell: options.activeCell ?? 0,
            cellBars: barsList,
            __localChartPage: true,
            _cellAppliedCount: () => applied,
            bottomBar: { clearActiveRange: () => cleared.push('range') },
            _clearStoredRange: () => cleared.push('stored'),
            toast: (text: string) => toasts.push(text),
            ranges, toasts, cleared,
        };
        // `_navCell` / `_navTotal` / `_navScale` … 都来自同一个 mixin ✓
        installChartPageSharedMethods(fake);
        // ⚠ mixin 里也有 `_clearStoredRange` → 装完再挂替身 ✓
        fake._clearStoredRange = () => cleared.push('stored');
        return { ...fake, fake };
    }

    it('50% → 可见范围左边缘落到已加载数据的一半 ✓', async () => {
        installDom();
        const { chartPageSharedMethods } =
            await import('../src/desk/chart-page-shared');
        const fake = makeFake({ total: 1000, width: 200 }).fake;
        expect(fake._applyGotoPercent(50)).toBe(true);
        expect(fake.ranges).toEqual([{ cell: 0, from: 500, to: 700 }]);
        expect(fake.toasts[0]).toContain('50%');
        expect(fake.toasts[0]).toContain('1000');
        expect(fake.cleared).toEqual(['range', 'stored']);
    });

    it('0% → 从第一根开始（保留当前可视根数）✓', async () => {
        installDom();
        const { chartPageSharedMethods } =
            await import('../src/desk/chart-page-shared');
        const fake = makeFake({ total: 1000, width: 120, from: 600 }).fake;
        fake._applyGotoPercent(0);
        expect(fake.ranges).toEqual([{ cell: 0, from: 0, to: 120 }]);
    });

    it('靠尾部（90%）→ 贴住最后一根，不留大片空白 ✓', async () => {
        installDom();
        const { chartPageSharedMethods } =
            await import('../src/desk/chart-page-shared');
        const fake = makeFake({ total: 1000, width: 200 }).fake;
        fake._applyGotoPercent(90);
        expect(fake.ranges[0]).toEqual({ cell: 0, from: 800, to: 1000 });
    });

    it('基数 = **已加载**根数，不是下载总量 ✓', async () => {
        installDom();
        const { chartPageSharedMethods } =
            await import('../src/desk/chart-page-shared');
        // 下载了 10000 根，但图表上只加载了 1000 根（预览模式）
        const fake = makeFake({ applied: 1000, raw: 10000, width: 200 }).fake;
        fake._applyGotoPercent(50);
        expect(fake.ranges[0].from).toBe(500);        // 1000 的一半，不是 5000 ✓
        expect(fake.toasts[0]).toContain('1000');
    });

    it('★ 只作用于鼠标最后点的那一格（activeCell）✓', async () => {
        installDom();
        const { chartPageSharedMethods } =
            await import('../src/desk/chart-page-shared');
        const fake = makeFake({ total: 1000, width: 200, cells: 3,
            activeCell: 2 }).fake;
        fake._applyGotoPercent(50);
        expect(fake.ranges).toEqual([{ cell: 2, from: 500, to: 700 }]);
        // 换个格再点
        fake.activeCell = 1;
        fake._applyGotoPercent(10);
        expect(fake.ranges[1].cell).toBe(1);
    });

    it('没有数据 → 不跳转 + 提示 ✓', async () => {
        installDom();
        const { chartPageSharedMethods } =
            await import('../src/desk/chart-page-shared');
        const fake = makeFake({ total: 0, applied: 0, raw: 0 }).fake;
        expect(fake._applyGotoPercent(30)).toBe(false);
        expect(fake.ranges).toEqual([]);
        expect(fake.toasts[0]).toContain('还没有 K 线数据');
    });

    it('百分数越界 → 夹到 0–90 ✓', async () => {
        installDom();
        const { chartPageSharedMethods } =
            await import('../src/desk/chart-page-shared');
        const fake = makeFake({ total: 1000, width: 100 }).fake;
        fake._applyGotoPercent(999);
        expect(fake.ranges[0].from).toBe(900);        // 90% 上限 ✓
        fake._applyGotoPercent(-5);
        expect(fake.ranges[1].from).toBe(0);
    });
});

describe('_gotoState：菜单打 ✓ 用', () => {
    it('当前左边缘百分比（四舍五入到 10）+ 已加载根数 ✓', async () => {
        installDom();
        const { chartPageSharedMethods } =
            await import('../src/desk/chart-page-shared');
        const scale = {
            getVisibleLogicalRange: () => ({ from: 260, to: 460 }),
            setVisibleLogicalRange: () => undefined,
        };
        const fake: any = {
            cells: [{ chart: { timeScale: () => scale } }],
            activeCell: 0,
            cellBars: [bars(1000)],
            __localChartPage: true,
            _cellAppliedCount: () => 1000,
        };
        installChartPageSharedMethods(fake);
        expect(fake._gotoState()).toEqual({ total: 1000, percent: 30 });
    });

    it('没数据 → total 0 ✓', async () => {
        installDom();
        const { chartPageSharedMethods } =
            await import('../src/desk/chart-page-shared');
        const fake: any = {
            cells: [{ chart: { timeScale: () => ({}) } }],
            activeCell: 0, cellBars: [[]],
        };
        installChartPageSharedMethods(fake);
        expect(fake._gotoState()).toEqual({ total: 0, percent: -1 });
    });
});

describe('接线（源码）：底栏必须真的调到 ✓', () => {
    it('`new ChartBottomBar({...})` 传了 onGotoPercent + gotoState ✓', async () => {
        const { readFileSync } = await import('node:fs');
        const shared = readFileSync(SOURCE_SHARED, 'utf8')
            .replace(/\r\n/g, '\n');
        expect(shared).toContain('onGotoPercent: (percent: number) =>');
        expect(shared).toContain('gotoState: () => this._gotoState(),');
        const at = shared.indexOf('_applyGotoPercent(this: any');
        expect(at).toBeGreaterThan(-1);
        const block = shared.slice(at, at + 1600);
        expect(block).toContain('this._navTotal(indexCell)');
        expect(block).toContain('setVisibleLogicalRange({ from, to: from + width })');
    });
});
