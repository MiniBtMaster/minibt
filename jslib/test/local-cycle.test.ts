/** 本地图表周期：按原始周期禁用低位周期 + 成功后切换 ✓ */
import { beforeEach, describe, expect, it } from 'vitest';
import { StubElement, installDom } from './dom';
import { chartPageSharedMethods } from '../src/desk/chart-page-shared';

function fakeButton() {
    const classes = new Set<string>();
    return {
        innerHTML: '', textContent: '', title: '', disabled: false,
        dataset: {} as Record<string, string>,
        attrs: {} as Record<string, string>,
        setAttribute(name: string, value: string) { this.attrs[name] = value; },
        classList: {
            add: (...names: string[]) => names.forEach((n) => classes.add(n)),
            remove: (...names: string[]) => names.forEach((n) => classes.delete(n)),
            toggle: (name: string, on?: boolean) => {
                const next = on === undefined ? !classes.has(name) : on;
                if (next) classes.add(name); else classes.delete(name);
                return next;
            },
            contains: (name: string) => classes.has(name),
        },
        addEventListener: () => undefined,
        remove: () => undefined,
    } as any;
}

describe('local chart cycle availability', () => {
    beforeEach(() => {
        installDom();
        window.localStorage.clear();
    });

    it('disables favorite cycles below the local base cycle', () => {
        const cycleHost = new StubElement('span');
        const kindHost = new StubElement('span');
        const page: any = {
            __localChartPage: true,
            chartType: 'candle',
            cycle: 300,
            activeCell: 0,
            options: { theme: 'graphite' },
            cycleLabel: { textContent: '' },
            cycleButton: fakeButton(),
            kindButton: fakeButton(),
            cycleFavoritesHost: cycleHost,
            kindFavoritesHost: kindHost,
            cycleOfCell: () => 300,
            _localBaseCycle: () => 300,
            _cycleText: (cycle: number) =>
                ({ 60: '1分', 180: '3分', 300: '5分' } as any)[cycle]
                || `${cycle}秒`,
        };
        Object.assign(page, chartPageSharedMethods);
        page._syncChartFavoritesToolbar();
        expect(page.cycleLabel.textContent).toBe('5m');
        expect(page.cycleButton.title).toContain('5分');
        expect(cycleHost.children).toHaveLength(6);
        // 默认收藏 1m/3m/5m/15m/30m/1h：低于本地 5m 的前两个禁用 ✓
        expect(cycleHost.children.map((btn: any) => btn.disabled))
            .toEqual([true, true, false, false, false, false]);
        expect(cycleHost.children[0].classList.contains('desk-tool-disabled'))
            .toBe(true);
        expect(cycleHost.children[0].title).toContain('低于本地数据周期');
        expect(cycleHost.children[2].classList.contains('on')).toBe(true);

        page.activeCell = 0;
        page.cellCycles = [300];
        page.setCellCycle = () => undefined;
        page.bottomBar = { setActiveCycle: () => undefined };
        chartPageSharedMethods._applyCyclePreset.call(page, 180);
        // 本地请求不提前高亮；成功后由 local_kline 的 adopt/setLocalBars 更新 ✓
        expect(cycleHost.children[2].classList.contains('on')).toBe(true);
    });

    it('bottom bar disables cycle buttons below base / before data', async () => {
        const { ChartBottomBar } = await import('../src/desk/chart-bottom-bar');
        const clicked: number[] = [];
        const bar = new ChartBottomBar({
            deferCycleActive: true,
            onCycle: (cycle: number) => clicked.push(cycle),
        });
        const buttons = bar.element.querySelectorAll('.desk-cycle-btn');
        const oneMin = buttons.find((btn) => btn.dataset.cycle === '60')!;
        const fiveMin = buttons.find((btn) => btn.dataset.cycle === '300')!;
        bar.setCycleMin(0, false);
        expect(buttons.every((btn) => btn.disabled)).toBe(true);
        oneMin.click();
        expect(clicked).toEqual([]);

        bar.setCycleMin(300, true);
        expect(oneMin.disabled).toBe(true);
        expect(buttons.find((btn) => btn.dataset.cycle === '180')!.disabled)
            .toBe(true);
        expect(fiveMin.disabled).toBe(false);
        oneMin.click();
        expect(clicked).toEqual([]);
        fiveMin.click();
        expect(clicked).toEqual([300]);
        // deferCycleActive：点击后不立即高亮 ✓
        expect(fiveMin.classList.contains('on')).toBe(false);
        bar.setActiveCycle(300);
        expect(fiveMin.classList.contains('on')).toBe(true);
        bar.destroy();
    });

    it('cycle switch renders full resampled history instead of preview tail', async () => {
        const { shouldPreviewLocalBars, LocalChartPage } =
            await import('../src/desk/local-chart-page');
        expect(shouldPreviewLocalBars(10000, false)).toBe(true);
        expect(shouldPreviewLocalBars(2000, true)).toBe(false);
        expect(shouldPreviewLocalBars(400, false)).toBe(false);
        expect(shouldPreviewLocalBars(400, true)).toBe(false);
        // 本地页源码：周期切换分支明确走全量 `_applyCellBars(cell, 0)` ✓
        expect(LocalChartPage.prototype.setLocalBars).toBeTypeOf('function');
        const { readFileSync } = await import('node:fs');
        const src = readFileSync('src/desk/local-chart-page.ts', 'utf8');
        expect(src).toContain('cycleChanged');
        expect(src).toContain('this._applyCellBars(cell, 0);');
        // 周期切换后价格轴按当前可见 K 线重新自动缩放 ✓
        const calls: any[] = [];
        const scale = {
            applyOptions: (options: any) => calls.push(options),
        };
        const fakeHandler: any = {
            cells: [{
                chart: {
                    applyOptions: (options: any) => calls.push(options),
                    priceScale: () => scale,
                },
                series: { priceScale: () => scale },
            }],
        };
        (LocalChartPage.prototype as any)._refreshCellPriceScaleAfterCycle
            .call(fakeHandler, 0);
        expect(calls.some((c) => c?.rightPriceScale?.autoScale === true))
            .toBe(true);
        expect(calls.some((c) => c?.autoScale === false)).toBe(true);
        expect(calls.some((c) => c?.autoScale === true)).toBe(true);
        // 底栏「全部」前会先补全本地完整历史 ✓
        const { chartPageSharedMethods } = await import('../src/desk/chart-page-shared');
        let loaded = 0;
        let fitted = 0;
        const fake: any = {
            cells: [{ chart: { timeScale: () => ({
                fitContent: () => { fitted += 1; },
                setVisibleLogicalRange: () => undefined,
            }) } }],
            activeCell: 0,
            cellBars: [[{ time: 1 }, { time: 2 }]],
            _cellAppliedCount: () => 1,
            _loadFullHistory: () => { loaded += 1; },
            _chromeRangeApplying: false,
            bottomBar: { setActiveRange: () => undefined },
            _rememberRange: () => undefined,
        };
        chartPageSharedMethods._applyRangePreset.call(fake, 'ALL');
        expect(loaded).toBe(1);
        expect(fitted).toBe(1);
    });

    it('local setCellCycle only requests backend and never updates optimistically', async () => {
        const { LocalChartPage } = await import('../src/desk/local-chart-page');
        const sent: Array<[string, any]> = [];
        const toasts: string[] = [];
        const fake: any = {
            cells: [{}, {}],
            activeCell: 0,
            localName: 'min1',
            cellCycles: [60, 60],
            cycle: 60,
            localBaseCycles: [300, 60],
            pageId: 'local:1',
            cycleOfCell(cell: number) {
                return Number(this.cellCycles[cell]) || Number(this.cycle) || 60;
            },
            symbolForCell(cell: number) {
                return cell === 0 ? 'min1' : 'other';
            },
            _localBaseCycle(cell: number) {
                return Number(this.localBaseCycles[cell]) || 0;
            },
            _cycleText(cycle: number) { return `${cycle}秒`; },
            toast(text: string) { toasts.push(text); },
            options: {
                onCommand: (cmd: string, payload: any) => sent.push([cmd, payload]),
            },
        };
        fake.cellCycles[0] = 300;
        fake.cycle = 300;
        // 低于数据周期 180 → 提示 + 不请求 ✓
        LocalChartPage.prototype.setCellCycle.call(fake, 0, 180);
        expect(sent).toEqual([]);
        expect(toasts[toasts.length - 1]).toContain('最小周期');
        // 合法 5 分钟：只发命令、不改本地周期 ✓
        LocalChartPage.prototype.setCellCycle.call(fake, 0, 600);
        expect(sent).toEqual([['set_cycle', {
            cycle: 600, cell: 0, symbol: 'min1', name: 'min1',
            page: 'local:1', local: true,
        }]]);
        expect(fake.cellCycles[0]).toBe(300);
        // 第 2 格原始周期 60：允许 180，且用该格自己的名字 ✓
        fake.activeCell = 1;
        LocalChartPage.prototype.setCellCycle.call(fake, 1, 180);
        expect(sent[sent.length - 1]).toEqual(['set_cycle', {
            cycle: 180, cell: 1, symbol: 'other', name: 'other',
            page: 'local:1', local: true,
        }]);
    });
});
