/** P8 每画线周期可见性：解析 / 周期映射 / ToolBox 显隐 / 保存恢复 ✓ */
import { beforeEach, describe, expect, it } from 'vitest';
import { clickStyleBarMenu, styleBarMenuLabels } from './stylebar-menu';
import { StubElement, installDom } from './dom';
import { ToolBox } from '../src/general/toolbox';
import { Drawing } from '../src/drawing/drawing';

function makeBox() {
    const series = {
        primitives: [] as unknown[],
        attachPrimitive(p: any) {
            this.primitives.push(p);
            p.attached?.({ chart: { applyOptions: () => undefined },
                series: this, requestUpdate: () => undefined });
        },
        detachPrimitive(p: any) {
            const i = this.primitives.indexOf(p);
            if (i >= 0) this.primitives.splice(i, 1);
            p.detached?.();
        },
        subscribeDataChanged: () => undefined,
        getPane: () => ({ paneIndex: () => 0 }),
        priceToCoordinate: (p: number) => 400 - p,
        coordinateToPrice: (y: number) => 400 - y,
        data: () => [
            { time: 60, open: 1, high: 2, low: 1, close: 2 },
            { time: 120, open: 2, high: 3, low: 2, close: 3 },
        ],
        dataByIndex: (i: number) => ({ time: 60 + i * 60 }),
    };
    const source: any = {
        chart: {
            timeScale: () => ({
                logicalToCoordinate: (x: number) => x * 10,
                coordinateToLogical: (x: number) => x / 10,
                timeToCoordinate: (t: number) => t * 10,
            }),
            applyOptions: () => undefined,
        },
        wrapper: new StubElement('div'),
        volumeSeries: undefined,
        addClickListener: () => undefined,
        addCrosshairListener: () => undefined,
        addDblClickListener: (fn: any) => { source._dbl = fn; },
    };
    const box = new ToolBox('tb', source, series, []);
    return { box, source, series };
}

describe('每画线周期可见性纯函数 ✓', () => {
    it('周期秒数映射到时间单位 + 区间过滤 ✓', async () => {
        const vis = await import('../src/drawing/visibility');
        expect(vis.cycleToVisibilityUnit(30)).toEqual({
            unit: 'seconds', value: 30 });
        expect(vis.cycleToVisibilityUnit(900)).toEqual({
            unit: 'minutes', value: 15 });
        expect(vis.cycleToVisibilityUnit(7200)).toEqual({
            unit: 'hours', value: 2 });
        expect(vis.cycleToVisibilityUnit(86400)).toEqual({
            unit: 'days', value: 1 });
        expect(vis.cycleToVisibilityUnit(604800)).toEqual({
            unit: 'weeks', value: 1 });
        expect(vis.cycleToVisibilityUnit(2592000)).toEqual({
            unit: 'months', value: 1 });
        expect(vis.cycleToVisibilityUnit(365 * 86400)).toEqual({
            unit: 'months', value: 12 });
        const rules = {
            minutes: { enabled: true, from: 5, to: 30 },
            days: { enabled: false, from: 1, to: 365 },
            months: { enabled: true, from: 1, to: 12 },
        };
        expect(vis.isDrawingVisibleOnCycle(undefined, 900)).toBe(true);
        expect(vis.isDrawingVisibleOnCycle({}, 900)).toBe(true);
        expect(vis.isDrawingVisibleOnCycle(rules, 60)).toBe(false);
        expect(vis.isDrawingVisibleOnCycle(rules, 900)).toBe(true);
        expect(vis.isDrawingVisibleOnCycle(rules, 3600)).toBe(true);
        expect(vis.isDrawingVisibleOnCycle(rules, 86400)).toBe(false);
        expect(vis.isDrawingVisibleOnCycle(rules, 365 * 86400)).toBe(true);
    });

    it('visibility 文本解析与序列化往返 ✓', async () => {
        const vis = await import('../src/drawing/visibility');
        const parsed = vis.parseVisibility(
            'minutes:5-30; days:off; hours:on; years:1-2; bad:xx');
        expect(parsed.minutes).toEqual({ enabled: true, from: 5, to: 30 });
        expect(parsed.days).toMatchObject({ enabled: false });
        expect(parsed.hours?.enabled).toBe(true);
        expect(parsed.months).toEqual({ enabled: true, from: 12, to: 24 });
        expect(parsed.seconds).toBeUndefined();
        expect(parsed.weeks).toBeUndefined();
        const text = vis.serializeVisibility(parsed);
        const again = vis.parseVisibility(text);
        expect(again.minutes).toEqual({ enabled: true, from: 5, to: 30 });
        expect(again.days?.enabled).toBe(false);
        expect(again.months).toEqual({ enabled: true, from: 12, to: 24 });
        expect(vis.serializeVisibility({})).toBe('');
        expect(vis.parseVisibility('')).toEqual({});
        // 单个数字 = 该单位精确值 ✓
        expect(vis.parseVisibility('h:4').hours).toEqual({
            enabled: true, from: 4, to: 4 });
    });

    it('设置面板包含 visibility 字段并解析 ✓', async () => {
        const settings = await import('../src/drawing/tool-settings');
        const fields = settings.toolSettingFields('HorizontalLine', {});
        const field = fields.find((item) => item.key === 'visibility');
        expect(field).toBeTruthy();
        expect(field!.type).toBe('visibility');
        const patch = settings.toolSettingPatch('HorizontalLine', {
            visibility: 'minutes:5-30; days:off',
        });
        expect(patch.visibility.minutes).toEqual({
            enabled: true, from: 5, to: 30,
        });
        expect(patch.visibility.days.enabled).toBe(false);
    });
});

describe('ToolBox 每画线周期显隐 ✓', () => {
    beforeEach(() => {
        installDom();
        (globalThis as any).window.handlerInFocus = 'tb';
        (globalThis as any).window.setCursor = () => undefined;
    });

    it('切换周期 / 全局显隐 / 保存恢复都保留 visibility ✓', async () => {
        const { box } = makeBox();
        box.setTimeframeCycle(300); // 5m
        expect(box.addDrawingData({
            type: 'HorizontalLine',
            points: [{ time: null, logical: 0, price: 10 }],
            options: {
                visibility: {
                    minutes: { enabled: true, from: 5, to: 30 },
                    hours: { enabled: false, from: 1, to: 4 },
                },
            },
        })).toBe(true);
        const drawing = box['_drawingTool'].drawings[0];
        expect(drawing.visible).toBe(true);
        // 切到 1h → hours 关闭 → 隐藏但对象仍保留 ✓
        box.setTimeframeCycle(3600);
        expect(drawing.visible).toBe(false);
        expect(box.drawingCount()).toBe(1);
        // 全局隐藏 / 显示：显示时仍按当前周期 visibility 判断 ✓
        box.setDrawingsVisible(false);
        expect(drawing.visible).toBe(false);
        box.setDrawingsVisible(true);
        expect(drawing.visible).toBe(false);
        box.setTimeframeCycle(900);
        expect(drawing.visible).toBe(true);
        // 保存数据带 visibility ✓
        const data = box.drawingDataArray()[0];
        expect(data.options.visibility.minutes).toEqual({
            enabled: true, from: 5, to: 30,
        });
        // 恢复（loadDrawings）在相同周期下继续隐藏 ✓
        const { box: box2 } = makeBox();
        box2.setTimeframeCycle(3600);
        box2.loadDrawings([data]);
        expect(box2.drawingCount()).toBe(1);
        expect(box2['_drawingTool'].drawings[0].visible).toBe(false);
        box2.setTimeframeCycle(300);
        expect(box2['_drawingTool'].drawings[0].visible).toBe(true);
    });
});

describe('O1 周期可见性可视化编辑 ✓', () => {
    beforeEach(() => {
        installDom();
        (globalThis as any).window.handlerInFocus = 'tb';
        (globalThis as any).window.setCursor = () => undefined;
    });

    it('设置弹窗按单位展示开关 + from / to，并写入 visibility ✓', () => {
        const { box, source } = makeBox();
        expect(box.addHorizontalLine(66)).toBe(true);
        const drawing = box['_drawingTool'].drawings[0];
        (Drawing as any).hoveredObject = drawing;
        source.wrapper.dispatch('pointerdown', { button: 0 });
        expect(styleBarMenuLabels(box)).toContain('设置');
        expect(clickStyleBarMenu(box, '设置')).toBe(true);
        const popup = (box as any).settingsPopup;
        const editor = popup.querySelector('.drawing-settings-visibility');
        expect(editor).toBeTruthy();
        const rows = editor.querySelectorAll('.drawing-settings-vis-row');
        expect(rows).toHaveLength(6);
        // 默认全单位开启全范围（完整顺序：秒/分/时/天/周/月）
        expect(rows.map((row: any) => row.dataset.unit)).toEqual([
            'seconds', 'minutes', 'hours', 'days', 'weeks', 'months',
        ]);
        const minutesRow = rows.find((row: any) =>
            row.dataset.unit === 'minutes')!;
        const from = minutesRow.querySelector('.drawing-settings-vis-from');
        const to = minutesRow.querySelector('.drawing-settings-vis-to');
        from.value = '5';
        from.dispatch('change', {});
        to.value = '30';
        to.dispatch('change', {});
        expect((drawing as any)._options.visibility.minutes).toEqual({
            enabled: true, from: 5, to: 30,
        });
        // 关闭「天」→ days enabled=false ✓
        const daysRow = rows.find((row: any) =>
            row.dataset.unit === 'days')!;
        const enabled = daysRow.querySelector(
            '.drawing-settings-vis-enabled');
        enabled.checked = false;
        enabled.dispatch('change', {});
        expect((drawing as any)._options.visibility.days).toMatchObject({
            enabled: false,
        });
        expect(from.disabled).toBe(false);
        // 关闭的单位会禁用 from/to ✓
        const daysFrom = daysRow.querySelector('.drawing-settings-vis-from');
        expect(daysFrom.disabled).toBe(true);
    });
});
