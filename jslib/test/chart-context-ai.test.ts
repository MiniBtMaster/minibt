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

function aiItems(over: Record<string, unknown> = {}) {
    installDom();
    menuSpy.mockClear();
    showChartContextMenu(base(over) as never, 10, 10);
    const root = (menuSpy.mock.calls[0][0] as Array<Record<string, any>>)
        .find((item) => item.label === 'AI 分析行情');
    return root as Record<string, any>;
}

describe('图表右键 AI 分析', () => {
    it('提供技术面四项 / 配对 / 建议 / 综合', () => {
        let got = '';
        const root = aiItems({
            aiContractCount: 2,
            onAiAnalyze: (mode: string) => { got = mode; },
        });
        expect(root.disabled).toBeFalsy();
        const labels = (root.submenu as Array<Record<string, any>>)
            .map((item) => item.label);
        expect(labels).toContain('技术面分析');
        expect(labels).toContain('投资建议');
        expect(labels).toContain('综合分析');
        const tech = (root.submenu as Array<Record<string, any>>)
            .find((item) => item.label === '技术面分析');
        const techLabels = (tech.submenu as Array<Record<string, any>>)
            .map((item) => item.label);
        expect(techLabels).toContain('多周期分析');
        expect(techLabels).toContain('多指标分析');
        expect(techLabels.some((label) => label.includes('技术面综合分析')))
            .toBe(true);
        const pair = (root.submenu as Array<Record<string, any>>)
            .find((item) => String(item.label).startsWith('配对交易分析'));
        expect(pair.disabled).toBeFalsy();
        (pair.run as () => void)();
        expect(got).toBe('pair');
    });

    it('本地图表不显示基本面，单合约禁用配对', () => {
        const root = aiItems({ local: true, aiContractCount: 1,
            onAiAnalyze: () => undefined });
        const labels = (root.submenu as Array<Record<string, any>>)
            .map((item) => item.label);
        expect(labels).not.toContain('基本面分析');
        const pair = (root.submenu as Array<Record<string, any>>)
            .find((item) => String(item.label).startsWith('配对交易分析'));
        expect(pair.disabled).toBe(true);
    });
});
