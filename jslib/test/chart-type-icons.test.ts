import { describe, expect, it } from 'vitest';
import { CHART_KINDS } from '../src/desk/chart-types';
import {
    CHART_TYPE_ICON_KINDS, chartTypeIcon, chartTypeIconMode, chartTypeIconSet,
} from '../src/desk/chart-type-icons';
import { chartPageSharedMethods } from '../src/desk/chart-page-shared';

describe('chart type icons (light + dark sets)', () => {
    it('covers every registered chart kind with two distinct themed icons', () => {
        const keys = CHART_KINDS.map((item) => item.key);
        expect([...CHART_TYPE_ICON_KINDS].sort()).toEqual([...keys].sort());
        const seenLight = new Set<string>();
        const seenDark = new Set<string>();
        for (const kind of keys) {
            const set = chartTypeIconSet(kind);
            expect(set.light).toContain('<svg');
            expect(set.dark).toContain('<svg');
            expect(set.light).toContain('viewBox="0 0 18 18"');
            expect(set.light).not.toBe(set.dark);
            seenLight.add(set.light);
            seenDark.add(set.dark);
        }
        // 每个图表类型都有自己独立的图标（不会全部复用同一个）✓
        expect(seenLight.size).toBe(keys.length);
        expect(seenDark.size).toBe(keys.length);
    });

    it('picks the light/dark icon set from the app theme', () => {
        expect(chartTypeIconMode('light')).toBe('light');
        expect(chartTypeIconMode('solarized-light')).toBe('light');
        expect(chartTypeIconMode('graphite')).toBe('dark');
        expect(chartTypeIconMode('dark')).toBe('dark');
        expect(chartTypeIconMode('nord')).toBe('dark');
        const light = chartTypeIcon('kagi', 'light');
        const dark = chartTypeIcon('kagi', 'graphite');
        expect(light).toBe(chartTypeIconSet('kagi').light);
        expect(dark).toBe(chartTypeIconSet('kagi').dark);
        expect(light).toContain('#263241');
        expect(dark).toContain('#e5e9f0');
    });

    it('toolbar button shows current type icon and updates with theme', () => {
        const button: any = {
            innerHTML: '', title: '', dataset: {}, attrs: {},
            setAttribute(name: string, value: string) {
                this.attrs[name] = value;
            },
            classList: { add: () => undefined },
        };
        const page: any = {
            chartType: 'kagi',
            kindButton: button,
            options: { theme: 'light' },
        };
        Object.assign(page, chartPageSharedMethods);
        page._syncChartTypeButton();
        expect(button.innerHTML).toBe(chartTypeIcon('kagi', 'light', 18));
        expect(button.title).toContain('Kagi');
        expect(button.dataset.chartType).toBe('kagi');
        expect(button.dataset.iconTheme).toBe('light');
        page.options.theme = 'graphite';
        page._syncChartTypeButton();
        expect(button.innerHTML).toBe(chartTypeIcon('kagi', 'graphite', 18));
        expect(button.dataset.iconTheme).toBe('dark');
    });

    it('chart type menu has icon + text for every type and marks current', () => {
        const page: any = {
            chartType: 'renko',
            options: { theme: 'solarized-light' },
        };
        Object.assign(page, chartPageSharedMethods);
        const items = page._chartTypeMenuItems();
        expect(items).toHaveLength(CHART_KINDS.length);
        for (const item of items) {
            expect(item.label).toBeTruthy();
            expect(item.icon).toContain('<svg');
        }
        const selected = items.filter((item: any) => item.selected);
        expect(selected).toHaveLength(1);
        expect(selected[0].label).toBe('Renko 砖形图');
        // 每行末尾都有收藏星标按钮，当前项高亮 ✓
        for (const item of items) {
            expect(item.trailingAction).toBeTruthy();
            expect(item.trailingAction.icon).toContain('<svg');
        }
        expect(selected[0].trailingAction.active).toBe(false);
    });
});
