/** 画线联动预警：几何 / 动态穿越 / 删除暂停 / ToolBox 支持类型 ✓ */
import { beforeEach, describe, expect, it } from 'vitest';
import { clickStyleBarMenu, styleBarMenuLabels } from './stylebar-menu';
import { StubElement, installDom } from './dom';
import { Drawing } from '../src/drawing/drawing';
import { ToolBox } from '../src/general/toolbox';

describe('画线联动预警纯函数', () => {
    it('支持工具清单与标签 ✓', async () => {
        const mod = await import('../src/drawing/drawing-alert');
        for (const type of ['TrendLine', 'TrendRay', 'ExtendedLine',
            'HorizontalLine', 'RayLine', 'ParallelChannel',
            'PriceChannel', 'VolumeProfile']) {
            expect(mod.isDrawingAlertType(type)).toBe(true);
            expect(mod.drawingAlertLabel(type)).toBeTruthy();
        }
        expect(mod.isDrawingAlertType('Box')).toBe(false);
        expect(mod.drawingAlertLabel('TrendLine')).toBe('趋势线');
    });

    it('画线在时间 / logical 处的价格与有效区间 ✓', async () => {
        const { drawingLinePriceAt } = await import(
            '../src/drawing/drawing-alert');
        const hline = {
            type: 'HorizontalLine',
            points: [{ time: null, logical: 0, price: 100 }],
        };
        expect(drawingLinePriceAt(hline, 120, 2)).toBe(100);
        const trend = {
            type: 'TrendLine',
            points: [
                { time: 60, logical: 0, price: 100 },
                { time: 120, logical: 2, price: 120 },
            ],
        };
        expect(drawingLinePriceAt(trend, 120, 2)).toBeCloseTo(120);
        expect(drawingLinePriceAt(trend, 90, 1)).toBeCloseTo(110);
        expect(drawingLinePriceAt(trend, 180, 4)).toBeNull();
        const extended = { ...trend, type: 'ExtendedLine' };
        expect(drawingLinePriceAt(extended, 180, 4)).toBeCloseTo(140);
        const ray = { ...trend, type: 'TrendRay' };
        expect(drawingLinePriceAt(ray, 180, 4)).toBeCloseTo(140);
        expect(drawingLinePriceAt(ray, 30, -1)).toBeNull();
        // 无 time 时按 logical 插值 ✓
        expect(drawingLinePriceAt({
            type: 'TrendLine',
            points: [
                { time: null, logical: 0, price: 10 },
                { time: null, logical: 4, price: 20 },
            ],
        }, null, 2)).toBeCloseTo(15);
    });

    it('动态穿越：目标画线移动时按相对位置判断 ✓', async () => {
        const { dynamicCrossed } = await import(
            '../src/drawing/drawing-alert');
        expect(dynamicCrossed('上穿', 119, 120, 121, 120)).toBe(true);
        expect(dynamicCrossed('上穿', 119, 120, 119.5, 120)).toBe(false);
        expect(dynamicCrossed('下穿', 121, 120, 119, 120)).toBe(true);
        expect(dynamicCrossed('穿过', 121, 120, 119, 120)).toBe(true);
        // 目标上移：两者都在下方 → 不穿越 ✓
        expect(dynamicCrossed('穿过', 119, 120, 118, 121)).toBe(false);
        expect(dynamicCrossed('上穿', null, null, 120.01, 120)).toBe(true);
    });

    it('画线保存 / 删除后的预警基准重置与暂停 ✓', async () => {
        const { updateDrawingAlertsAfterSave } = await import(
            '../src/drawing/drawing-alert');
        const alerts: Array<Record<string, any>> = [
            {
                id: 1, kind: 'drawing', drawing_id: 'dw-1',
                drawing_key: 'A|60', prev: 121, _prev_target: 120,
                paused: false, drawing_missing: false,
            },
            {
                id: 2, kind: 'drawing', drawing_id: 'dw-2',
                drawing_key: 'A|60', paused: false,
                drawing_missing: false,
            },
            {
                id: 3, kind: 'price', price: 10,
            },
        ];
        const changed = updateDrawingAlertsAfterSave(
            alerts, 'A|60', [{ id: 'dw-1' }]);
        expect(changed).toBe(true);
        expect(alerts[0].prev).toBeUndefined();
        expect(alerts[0]._prev_target).toBeUndefined();
        expect(alerts[1].paused).toBe(true);
        expect(alerts[1].drawing_missing).toBe(true);
        expect(alerts[2].paused).toBeUndefined();
        // 画线回来 → 清除 missing 标记（仍需用户恢复）
        const changed2 = updateDrawingAlertsAfterSave(
            alerts, 'A|60', [{ id: 'dw-1' }, { id: 'dw-2' }]);
        expect(changed2).toBe(true);
        expect(alerts[1].drawing_missing).toBe(false);
        expect(alerts[1].paused).toBe(true);
    });
});

function makeBox() {
    const series = {
        primitives: [] as unknown[],
        attachPrimitive(p: any) {
            this.primitives.push(p);
            p.attached?.({ chart: {}, series: this,
                requestUpdate: () => undefined });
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
    return { box, source };
}

describe('画线预警按钮与 id', () => {
    beforeEach(() => {
        installDom();
        (globalThis as any).window.handlerInFocus = 'tb';
        (globalThis as any).window.setCursor = () => undefined;
    });

    it('仅支持工具显示预警按钮；ensureDrawingId 生成稳定 id ✓', async () => {
        const { box, source } = makeBox();
        expect(box.addHorizontalLine(12.5)).toBe(true);
        const drawing = box['_drawingTool'].drawings[0];
        (Drawing as any).hoveredObject = drawing;
        source.wrapper.dispatch('pointerdown', { button: 0 });
        const bar = (globalThis as any).document.body
            .querySelector('.drawing-style-bar');
        expect(styleBarMenuLabels(box)).toContain('预警');
        const id1 = box.ensureDrawingId(drawing);
        expect(id1).toBeTruthy();
        expect(box.ensureDrawingId(drawing)).toBe(id1);
        expect(box.drawingDataArray()[0].id).toBe(id1);
        // 矩形不支持联动预警 → 按钮隐藏 ✓
        expect(box.addDrawingData({
            type: 'Box',
            points: [
                { time: 60, logical: 0, price: 10 },
                { time: 120, logical: 2, price: 12 },
            ],
            options: {},
        })).toBe(true);
        const boxDrawing = box['_drawingTool'].drawings[1];
        (Drawing as any).hoveredObject = boxDrawing;
        source.wrapper.dispatch('pointerdown', { button: 0 });
        expect(styleBarMenuLabels(box)).not.toContain('预警');
    });
});

describe('成交量分布 POC / VAH / VAL 预警位 ✓', () => {
    it('按区间 K 线计算 POC / VAH / VAL 价格 ✓', async () => {
        const { volumeProfileAlertPrice } = await import(
            '../src/drawing/drawing-alert');
        const bars = [
            { time: 1, open: 10, high: 12, low: 8, close: 11, volume: 100 },
            { time: 2, open: 11, high: 14, low: 10, close: 10, volume: 200 },
            { time: 3, open: 9, high: 11, low: 7, close: 10, volume: 50 },
            { time: 4, open: 100, high: 110, low: 90, close: 105, volume: 9999 },
        ];
        const drawing = {
            type: 'VolumeProfile',
            points: [
                { time: 1, logical: 0, price: 10 },
                { time: 3, logical: 2, price: 11 },
            ],
            options: { bins: 4, valueAreaPercent: 70 },
        };
        const poc = volumeProfileAlertPrice(drawing, bars, 'poc')!;
        const vah = volumeProfileAlertPrice(drawing, bars, 'vah')!;
        const val = volumeProfileAlertPrice(drawing, bars, 'val')!;
        expect(poc).toBeGreaterThanOrEqual(val);
        expect(poc).toBeLessThanOrEqual(vah);
        expect(vah).toBeGreaterThan(val);
        expect(volumeProfileAlertPrice({
            ...drawing, type: 'TrendLine',
        }, bars, 'poc')).toBeNull();
    });

    it('样式条预警对成交量分布弹出 POC/VAH/VAL 选择菜单 ✓', async () => {
        installDom();
        (globalThis as any).window.handlerInFocus = 'tb';
        (globalThis as any).window.setCursor = () => undefined;
        const { box, source } = makeBox();
        expect(box.addDrawingData({
            type: 'VolumeProfile',
            points: [
                { time: 60, logical: 0, price: 10 },
                { time: 120, logical: 2, price: 12 },
            ],
            options: { bins: 4 },
        })).toBe(true);
        const drawing = box['_drawingTool'].drawings[0];
        const picked: Array<[any, string | undefined]> = [];
        box.onDrawingAlert = (item: any, level?: string) =>
            picked.push([item, level]);
        (Drawing as any).hoveredObject = drawing;
        source.wrapper.dispatch('pointerdown', { button: 0 });
        const bar = (globalThis as any).document.body
            .querySelector('.drawing-style-bar');
        expect(styleBarMenuLabels(box)).toContain('预警');
        expect(clickStyleBarMenu(box, '预警')).toBe(true);
        const menu = (globalThis as any).document.body
            .querySelector('.drawing-alert-level-menu');
        expect(menu).toBeTruthy();
        const rows = menu.querySelectorAll('.drawing-group-item');
        expect(rows).toHaveLength(3);
        rows.find((row: any) => row.dataset.level === 'vah')!.click();
        expect(picked).toHaveLength(1);
        expect(picked[0][0]).toBe(drawing);
        expect(picked[0][1]).toBe('vah');
    });
});
