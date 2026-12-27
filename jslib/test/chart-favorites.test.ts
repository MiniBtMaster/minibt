import { beforeEach, describe, expect, it, vi } from 'vitest';
import { StubElement, installDom } from './dom';
import { chartPageSharedMethods } from '../src/desk/chart-page-shared';
import {
    DEFAULT_FAVORITE_CHART_TYPES, DEFAULT_FAVORITE_CYCLES,
    FAVORITE_CHART_TYPES_KEY, FAVORITE_CYCLES_KEY,
    favoriteChartTypes, favoriteCycles, toggleFavoriteChartType,
    toggleFavoriteCycle,
} from '../src/desk/chart-favorites';
import { cycleShortLabel } from '../src/desk/chart-type-icons';

describe('timeframe / chart-type favorites', () => {
    beforeEach(() => {
        installDom();
        window.localStorage.clear();
    });

    function fakeButton() {
        return {
            innerHTML: '', title: '', dataset: {} as Record<string, string>,
            attrs: {} as Record<string, string>,
            setAttribute(name: string, value: string) { this.attrs[name] = value; },
            classList: {
                add: () => undefined,
                toggle: () => undefined,
                remove: () => undefined,
            },
            addEventListener: () => undefined,
        } as any;
    }

    it('uses the requested default favorites', () => {
        expect(DEFAULT_FAVORITE_CYCLES).toEqual([60, 180, 300, 900, 1800, 3600]);
        expect(DEFAULT_FAVORITE_CHART_TYPES).toEqual(['bar', 'candle', 'area']);
        expect(favoriteCycles()).toEqual([60, 180, 300, 900, 1800, 3600]);
        expect(favoriteChartTypes()).toEqual(['bar', 'candle', 'area']);
    });

    it('toggles cycle favorites sorted and persists them', () => {
        expect(toggleFavoriteCycle(7200)).toBe(true);
        expect(favoriteCycles()).toEqual([60, 180, 300, 900, 1800, 3600, 7200]);
        expect(window.localStorage.getItem(FAVORITE_CYCLES_KEY)).toContain('7200');
        expect(toggleFavoriteCycle(180)).toBe(false);
        expect(favoriteCycles()).not.toContain(180);
        // 全部取消后保持 []，不回退默认值 ✓
        for (const cycle of favoriteCycles()) toggleFavoriteCycle(cycle);
        expect(favoriteCycles()).toEqual([]);
    });

    it('toggles chart type favorites and rejects unknown keys', () => {
        expect(toggleFavoriteChartType('kagi')).toBe(true);
        expect(favoriteChartTypes()).toEqual(['bar', 'candle', 'area', 'kagi']);
        expect(toggleFavoriteChartType('candle')).toBe(false);
        expect(favoriteChartTypes()).toEqual(['bar', 'area', 'kagi']);
        expect(toggleFavoriteChartType('not-a-kind')).toBe(false);
        expect(window.localStorage.getItem(FAVORITE_CHART_TYPES_KEY)).toContain('kagi');
    });

    it('toolbar shows favorite cycles after cycle icon and chart-type favorites', () => {
        const cycleHost = new StubElement('span');
        const kindHost = new StubElement('span');
        const cycleBtn = fakeButton();
        const kindBtn = fakeButton();
        const cycleIcon = fakeButton();
        const page: any = {
            chartType: 'kagi',
            cycle: 60,
            activeCell: 0,
            options: { theme: 'graphite' },
            cycleLabel: { textContent: '' },
            cycleButton: cycleBtn,
            cycleIconEl: cycleIcon,
            cycleFavoritesHost: cycleHost,
            kindButton: kindBtn,
            kindFavoritesHost: kindHost,
            _cycleText: (cycle: number) => ({ 60: '1分', 180: '3分', 300: '5分', 900: '15分', 1800: '30分', 3600: '1时' } as any)[cycle] || `${cycle}`,
        };
        Object.assign(page, chartPageSharedMethods);
        page._syncChartFavoritesToolbar();
        // 周期按钮是 Talyx 同款文本按钮（1m / 15m / 1h），tooltip 含中文周期 ✓
        expect(page.cycleLabel.textContent).toBe('1m');
        expect(cycleBtn.title).toContain('周期：1分');
        // 收藏周期：默认 6 个，排在周期按钮后面 ✓
        expect(cycleHost.children).toHaveLength(6);
        expect(cycleHost.children.map((btn: any) => btn.title)).toEqual([
            '周期：1分', '周期：3分', '周期：5分', '周期：15分',
            '周期：30分', '周期：1时',
        ]);
        expect(cycleHost.children[0].classList.contains('on')).toBe(true);
        expect(cycleHost.children.map((btn: any) => btn.textContent))
            .toEqual(['1m', '3m', '5m', '15m', '30m', '1h']);
        expect(cycleHost.children[0].innerHTML).not.toContain('<svg');
        // 图表类型默认收藏：美国线 / K线图 / 面积图 ✓
        expect(kindBtn.innerHTML).toContain('<svg');
        expect(kindBtn.title).toContain('图表类型：Kagi');
        expect(kindHost.children).toHaveLength(3);
        expect(kindHost.children.map((btn: any) => btn.title)).toEqual([
            '图表类型：美国线', '图表类型：K线图', '图表类型：面积图',
        ]);
        expect(kindHost.children[1].innerHTML).toContain('<svg');
        // 当前类型本身已收藏时也要显示收藏图标按钮（高亮）✓
        page.chartType = 'candle';
        page._syncChartTypeFavorites();
        expect(kindHost.children).toHaveLength(3);
        expect(kindHost.children[1].dataset.chartType).toBe('candle');
        expect(kindHost.children[1].classList.contains('on')).toBe(true);
        // 取消收藏当前类型后按钮立即消失 ✓
        toggleFavoriteChartType('candle');
        page._syncChartTypeFavorites();
        expect(kindHost.children).toHaveLength(2);
        expect(kindHost.children.map((btn: any) => btn.dataset.chartType))
            .toEqual(['bar', 'area']);
        toggleFavoriteChartType('candle');
    });

    it('menu rows have a trailing favorite button that toggles without selecting', () => {
        const page: any = {
            chartType: 'candle',
            cycle: 60,
            activeCell: 0,
            options: { theme: 'light' },
            cycleButton: fakeButton(),
            kindButton: fakeButton(),
            cycleFavoritesHost: new StubElement('span'),
            kindFavoritesHost: new StubElement('span'),
            cycleLabel: { textContent: '' },
            _cycleText: (cycle: number) => `${cycle}秒`,
        };
        Object.assign(page, chartPageSharedMethods);
        const items = page._chartTypeMenuItems();
        const kagi = items.find((item: any) => item.label === 'Kagi 卡吉图');
        expect(kagi.trailingAction.active).toBe(false);
        expect(kagi.trailingAction.title).toContain('收藏');
        const target = fakeButton();
        const event: any = { currentTarget: target, preventDefault: vi.fn(), stopPropagation: vi.fn() };
        kagi.trailingAction.onClick(event);
        expect(toggleFavoriteChartType('kagi')).toBe(false);
        expect(kagi.run).toBeTypeOf('function');
        // 周期短标签（Talyx 风格：1m / 15m / 1h / 1D）✓
        expect(cycleShortLabel(60)).toBe('1m');
        expect(cycleShortLabel(3600)).toBe('1h');
        expect(cycleShortLabel(86400)).toBe('1D');
    });
});
