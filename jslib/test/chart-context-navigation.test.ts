import { describe, expect, it, vi } from 'vitest';
import { installDom } from './dom';

const { menuSpy } = vi.hoisted(() => ({ menuSpy: vi.fn() }));
vi.mock('../src/desk/menu', () => ({
    showMenu: (_x: number, _y: number, items: unknown[]) => menuSpy(items),
    showMenuBelow: () => undefined,
    closeMenu: () => undefined,
}));

import { showChartContextMenu } from '../src/desk/chart-context-menu';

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

describe('图表右键：A3 导航 / A9 导出', () => {
    it('导航子菜单包含日期 / 区间 / 最新 / 重置 / 自动缩放', () => {
        installDom();
        menuSpy.mockClear();
        const calls: string[] = [];
        showChartContextMenu(base({
            onGotoTime: () => calls.push('time'),
            onGotoRange: () => calls.push('range'),
            onJumpLatest: () => calls.push('latest'),
            onResetView: () => calls.push('reset'),
            autoScaleOn: true,
            onToggleAutoScale: () => calls.push('auto'),
        }) as never, 10, 10);
        const items = menuSpy.mock.calls[0][0] as Array<Record<string, any>>;
        const nav = items.find((item) => item.label === '导航');
        expect(nav).toBeTruthy();
        const sub = nav!.submenu as Array<Record<string, any>>;
        expect(sub.map((item) => item.label)).toEqual([
            '跳转到日期…', '跳转到区间…', '跳到最新', '重置视图',
            '自动缩放（开）',
        ]);
        for (const item of sub) (item.run as () => void)();
        expect(calls).toEqual(['time', 'range', 'latest', 'reset', 'auto']);
    });

    it('窗格锁定项根据当前状态显示锁定 / 解锁', () => {
        installDom();
        menuSpy.mockClear();
        const calls: string[] = [];
        showChartContextMenu(base({
            cellLocked: true,
            onToggleCellLock: () => calls.push('toggle'),
        }) as never, 10, 10);
        let items = menuSpy.mock.calls[0][0] as Array<Record<string, any>>;
        const unlock = items.find((item) => item.label === '解锁当前格');
        expect(unlock).toBeTruthy();
        unlock!.run();
        expect(calls).toEqual(['toggle']);

        menuSpy.mockClear();
        showChartContextMenu(base({
            cellLocked: false,
            onToggleCellLock: () => undefined,
        }) as never, 10, 10);
        items = menuSpy.mock.calls[0][0] as Array<Record<string, any>>;
        expect(items.some((item) => item.label === '锁定当前格')).toBe(true);
    });

    it('导出数据子菜单包含 CSV / JSON / Parquet / 分享报告', () => {
        installDom();
        menuSpy.mockClear();
        const formats: string[] = [];
        let share = 0;
        showChartContextMenu(base({
            onExportData: (format: string) => formats.push(format),
            onShareReport: () => { share += 1; },
        }) as never, 10, 10);
        const items = menuSpy.mock.calls[0][0] as Array<Record<string, any>>;
        const menu = items.find((item) => item.label === '导出数据');
        expect(menu).toBeTruthy();
        const sub = menu!.submenu as Array<Record<string, any>>;
        expect(sub.map((item) => item.label)).toEqual([
            'CSV（当前窗口 + 指标列）',
            'JSON（当前窗口 + 指标列）',
            'Parquet（当前窗口 + 指标列）',
            '分享报告 HTML（截图 + 指标 + 画线）',
        ]);
        const exportItems = sub.filter((item) => !item.disabled);
        for (const item of exportItems) {
            if (String(item.label).startsWith('分享报告')) continue;
            (item.run as () => void)();
        }
        const shareItem = sub.find((item) =>
            String(item.label).startsWith('分享报告'));
        expect(shareItem!.disabled).toBe(false);
        (shareItem!.run as () => void)();
        expect(formats).toEqual(['csv', 'json', 'parquet']);
        expect(share).toBe(1);
    });
});
