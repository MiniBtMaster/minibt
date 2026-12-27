import { describe, expect, it, vi } from 'vitest';
import { installDom } from './dom';

const { menuSpy } = vi.hoisted(() => ({ menuSpy: vi.fn() }));
vi.mock('../src/desk/menu', () => ({
    showMenu: (_x: number, _y: number, items: unknown[]) => menuSpy(items),
    showMenuBelow: () => undefined,
    closeMenu: () => undefined,
}));

import {
    DEFAULT_PANE_RATIO, normalizePaneRatio, showChartContextMenu,
} from '../src/desk/chart-context-menu';

function base(over: Record<string, unknown> = {}) {
    return {
        favorites: [], strategies: [], templates: [], layouts: [],
        cycle: 60, cycleGroups: [],
        onIndicatorPicker: () => undefined,
        onAddFavorite: () => undefined,
        onRemove: () => undefined,
        onCycle: () => undefined,
        onLayoutPreset: () => undefined,
        onLayoutApply: () => undefined,
        onToggleToolBox: () => undefined,
        onClearDrawings: () => undefined,
        onAlert: () => undefined,
        onClearAlerts: () => undefined,
        onScreenshot: () => undefined,
        ...over,
    };
}

describe('图表右键：比例菜单', () => {
    it('默认 3:1，选项 2:1/3:1/4:1/5:1 且位于周期下方', () => {
        installDom();
        menuSpy.mockClear();
        const picked: number[] = [];
        showChartContextMenu(base({
            paneRatio: DEFAULT_PANE_RATIO,
            onPaneRatio: (ratio: number) => picked.push(ratio),
        }) as never, 10, 10);
        const items = menuSpy.mock.calls[0][0] as Array<Record<string, any>>;
        const cycleAt = items.findIndex((item) => item.label === '周期');
        const ratioAt = items.findIndex((item) => item.label === '比例');
        expect(ratioAt).toBe(cycleAt + 1);
        expect(DEFAULT_PANE_RATIO).toBe(3);
        expect(normalizePaneRatio(undefined)).toBe(3);
        expect(normalizePaneRatio(9)).toBe(3);
        const sub = items[ratioAt].submenu as Array<Record<string, any>>;
        expect(sub.map((item) => item.label)).toEqual([
            '2:1', '3:1  ✓', '4:1', '5:1',
        ]);
        (sub[3].run as () => void)();
        expect(picked).toEqual([5]);
    });
});
