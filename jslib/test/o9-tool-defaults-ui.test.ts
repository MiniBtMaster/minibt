/** O9 每工具默认值设置页逐工具管理 ✓ */
import { beforeEach, describe, expect, it } from 'vitest';
import { StubElement, installDom } from './dom';

describe('O9 每工具默认值设置页 ✓', () => {
    beforeEach(() => installDom());

    it('逐工具展示颜色 / 线型 / 线宽，修改更新该工具、清除只删该工具 ✓', async () => {
        const { SettingsPage, toolDefaultLabel } =
            await import('../src/desk/settings-page');
        const panel = await import('../src/desk/settings-chart-panel');
        const attach = (p: any): void => {
            p._chartRenderers = {
                chartConfig: panel.renderChartConfig,
                chartColors: panel.renderChartColors,
            };
        };
        expect(toolDefaultLabel('TrendLine')).toBe('趋势线');
        expect(toolDefaultLabel('UnknownTool')).toBe('UnknownTool');
        const picked: Array<[string, unknown]> = [];
        const page = new SettingsPage({
            theme: 'dark',
            values: {
                drawing_tool_defaults: {
                    TrendLine: {
                        lineColor: '#112233', lineStyle: 2, width: 7,
                        extendRight: true,
                    },
                    HorizontalLine: {
                        lineColor: '#445566', lineStyle: 0, width: 3,
                    },
                },
            },
            onSetting: (key, value) => picked.push([key, value]),
            onCommand: () => undefined,
        });
        attach(page);
        page.show('chart-config');
        const body = (page as any).body as StubElement;
        const rows = body.querySelectorAll('.desk-settings-row');
        const trendRow = rows.find((row) =>
            row.textContent.includes('默认 · 趋势线'));
        expect(trendRow).toBeTruthy();
        expect(trendRow!.textContent).toContain('extendRight');
        const color = trendRow!.querySelector('.desk-settings-tool-color');
        color.value = '#aabbcc';
        color.dispatch('input', {});
        expect(picked[picked.length - 1]).toEqual(['drawing_tool_defaults',
            {
                TrendLine: {
                    lineColor: '#aabbcc', lineStyle: 2, width: 7,
                    extendRight: true,
                },
                HorizontalLine: {
                    lineColor: '#445566', lineStyle: 0, width: 3,
                },
            }]);

        const trendSelects = trendRow!.querySelectorAll(
            '.desk-settings-select');
        const styleSelect = trendSelects.find((node) =>
            node.className.includes('desk-settings-tool-style'));
        styleSelect!.value = '3';
        styleSelect!.dispatch('change', {});
        expect((picked[picked.length - 1][1] as any).TrendLine.lineStyle)
            .toBe(3);
        const widthSelect = trendSelects.find((node) =>
            node.className.includes('desk-settings-tool-width'));
        widthSelect!.value = '9';
        widthSelect!.dispatch('change', {});
        expect((picked[picked.length - 1][1] as any).TrendLine.width)
            .toBe(9);

        // 清除此工具只移除 TrendLine，保留 HorizontalLine ✓
        const clear = trendRow!.querySelector('.desk-settings-tool-clear');
        clear.click();
        const removed = picked[picked.length - 1][1] as any;
        expect(removed.TrendLine).toBeUndefined();
        expect(removed.HorizontalLine).toBeTruthy();

        // 仍保留全部清除按钮 ✓
        const clearAll = rows.find((row) =>
            row.textContent.includes('画线工具默认样式 / 参数'))!
            .querySelector('.desk-settings-btn');
        clearAll.click();
        expect(picked[picked.length - 1]).toEqual(
            ['drawing_tool_defaults', {}]);
    });
});

describe('A4 每工具默认值添加与参数编辑 ✓', () => {
    beforeEach(() => installDom());

    it('可选择工具添加默认值，并编辑该工具完整参数 ✓', async () => {
        const { SettingsPage } = await import('../src/desk/settings-page');
        const panel = await import('../src/desk/settings-chart-panel');
        const attach = (p: any): void => {
            p._chartRenderers = {
                chartConfig: panel.renderChartConfig,
                chartColors: panel.renderChartColors,
            };
        };
        const picked: Array<[string, any]> = [];
        const page = new SettingsPage({
            theme: 'dark',
            values: { drawing_defaults: { lineColor: '#112233' } },
            onSetting: (key, value) => picked.push([key, value]),
            onCommand: () => undefined,
        });
        attach(page);
        page.show('chart-config');
        const body = (page as any).body as StubElement;
        const picker = body.querySelector('.desk-settings-tool-picker');
        expect(picker).toBeTruthy();
        picker.value = 'VolumeProfile';
        const add = body.querySelector('.desk-settings-tool-add');
        add.click();
        expect(picked[picked.length - 1][0]).toBe('drawing_tool_defaults');
        expect(picked[picked.length - 1][1].VolumeProfile).toBeTruthy();

        // 已保存工具：打开参数编辑器并修改 bins ✓
        const page2 = new SettingsPage({
            theme: 'dark',
            values: {
                drawing_tool_defaults: {
                    VolumeProfile: { bins: 24, valueAreaPercent: 70 },
                },
            },
            onSetting: (key, value) => picked.push([key, value]),
            onCommand: () => undefined,
        });
        attach(page2);
        page2.show('chart-config');
        const body2 = (page2 as any).body as StubElement;
        const row = body2.querySelectorAll('.desk-settings-row').find((r) =>
            r.textContent.includes('默认 · 成交量分布'))!;
        expect(row).toBeTruthy();
        row.querySelector('.desk-settings-tool-params').click();
        const detail = body2.querySelector('.desk-settings-tool-detail');
        expect(detail).toBeTruthy();
        for (let i = 0; i < 120
                && detail.querySelectorAll('.desk-settings-tool-field').length === 0;
                i += 1) {
            await new Promise((resolve) => setTimeout(resolve, 20));
        }
        expect(detail.style.display).toBe('');
        const fields = detail.querySelectorAll('.desk-settings-tool-field');
        const binsField = fields.find((f) => f.textContent.includes(
            '价格分档数量'))!;
        expect(binsField).toBeTruthy();
        const input = binsField.querySelector(
            '.desk-settings-tool-field-input');
        input.value = '32';
        input.dispatch('change', {});
        const updated = picked[picked.length - 1][1].VolumeProfile;
        expect(updated.bins).toBe(32);
        expect(updated.valueAreaPercent).toBe(70);
    });
});
