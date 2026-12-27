/** 仓位工具专业化：风险模式 / 杠杆 / 合约乘数 / 名义价值 / 设置面板 ✓ */
import { beforeEach, describe, expect, it } from 'vitest';
import { StubElement, installDom } from './dom';
import { ToolBox } from '../src/general/toolbox';
import { LongPosition, ShortPosition } from '../src/shapes/extra-tools';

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
            { time: 60, open: 100, high: 110, low: 90, close: 100 },
            { time: 120, open: 100, high: 112, low: 88, close: 105 },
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
    return { box, source };
}

describe('仓位计算 positionMetrics ✓', () => {
    it('百分比风险 + 合约乘数 + 名义价值 / 目标止损余额 ✓', async () => {
        const { positionMetrics } = await import(
            '../src/shapes/position-metrics');
        const long = positionMetrics('long', [100, 120, 90], {
            accountSize: 10000, riskPercent: 1, riskMode: 'percent',
            lotSize: 1, leverage: 1, qtyPrecision: 2, marginRate: 0.12,
        }, 1);
        expect(long.rewardRisk).toBeCloseTo(2);
        expect(long.riskAmount).toBeCloseTo(100);
        expect(long.quantity).toBeCloseTo(10);
        expect(long.profit).toBeCloseTo(200);
        expect(long.loss).toBeCloseTo(100);
        expect(long.cost).toBeCloseTo(1000);
        expect(long.margin).toBeCloseTo(120);
        expect(long.targetBalance).toBeCloseTo(10200);
        expect(long.stopBalance).toBeCloseTo(9900);

        // 合约乘数 5：手数按风险 / (risk * pointValue * lot) 缩小 ✓
        const withMultiplier = positionMetrics('long', [100, 120, 90], {
            accountSize: 10000, riskPercent: 1, riskMode: 'percent',
            lotSize: 1, leverage: 10, qtyPrecision: 2,
        }, 5);
        expect(withMultiplier.quantity).toBeCloseTo(2);
        expect(withMultiplier.cost).toBeCloseTo(1000);
        expect(withMultiplier.profit).toBeCloseTo(200);
        expect(withMultiplier.loss).toBeCloseTo(100);
    });

    it('固定金额风险模式 + 杠杆上限 + 手数向下取整 ✓', async () => {
        const { positionMetrics } = await import(
            '../src/shapes/position-metrics');
        const amount = positionMetrics('long', [100, 110, 90], {
            accountSize: 100, riskMode: 'amount', riskAmount: 100,
            leverage: 1, lotSize: 1, qtyPrecision: 0,
        }, 1);
        // 风险手数 = 100/(10*1)=10，杠杆上限 = 100/(100*1)=1 → 1 手 ✓
        expect(amount.quantity).toBeCloseTo(1);
        expect(amount.riskAmount).toBeCloseTo(100);
        expect(amount.loss).toBeCloseTo(10);
        expect(amount.cost).toBeCloseTo(100);

        const fractional = positionMetrics('long', [100, 120, 90], {
            accountSize: 10000, riskMode: 'percent', riskPercent: 0.7,
            leverage: 10, lotSize: 1, qtyPrecision: 2,
        }, 3);
        // riskQty = 70/(10*3)=2.3333 → floor 2.33 ✓
        expect(fractional.quantity).toBeCloseTo(2.33);
    });

    it('空头方向 + 合约手数 + 非法几何不出手数 ✓', async () => {
        const { positionMetrics } = await import(
            '../src/shapes/position-metrics');
        const short = positionMetrics('short', [100, 80, 110], {
            accountSize: 10000, riskMode: 'percent', riskPercent: 1,
            leverage: 2, lotSize: 10, qtyPrecision: 1,
        }, 5);
        expect(short.rewardRisk).toBeCloseTo(2);
        // riskQty = 100/(10*5*10)=0.2; leverageQty = 20000/(100*5*10)=4
        expect(short.quantity).toBeCloseTo(0.2);
        expect(short.cost).toBeCloseTo(100 * 0.2 * 5 * 10);
        expect(short.profit).toBeCloseTo(20 * 0.2 * 5 * 10);
        // 止损在盈利方向 / 风险 <= 0 → 不出手数 ✓
        const bad = positionMetrics('long', [100, 120, 110], {
            accountSize: 10000, riskMode: 'percent', riskPercent: 1,
        }, 1);
        expect(bad.risk).toBeLessThan(0);
        expect(bad.quantity).toBeNull();
        expect(bad.cost).toBeNull();
    });
});

describe('仓位设置面板与合约乘数默认 ✓', () => {
    beforeEach(() => {
        installDom();
        (globalThis as any).window.handlerInFocus = 'tb';
        (globalThis as any).window.setCursor = () => undefined;
    });

    it('设置字段包含风险模式 / 杠杆 / 合约乘数 / 显示项 ✓', async () => {
        const settings = await import('../src/drawing/tool-settings');
        const fields = settings.toolSettingFields('LongPosition', {});
        const keys = fields.map((field) => field.key);
        expect(keys).toEqual(expect.arrayContaining([
            'accountSize', 'lotSize', 'pointValue', 'riskMode',
            'riskPercent', 'riskAmount', 'leverage', 'qtyPrecision',
            'showStatistics', 'showBorder', 'showCost', 'showPriceLabels',
            'compact', 'textPosition', 'targetColor', 'stopColor',
            'marginRate',
        ]));
        const patch = settings.toolSettingPatch('LongPosition', {
            riskMode: 'amount', riskAmount: 250, leverage: 3,
            qtyPrecision: 1, textPosition: 'left', compact: true,
            showCost: false,
        });
        expect(patch).toEqual({
            riskMode: 'amount', riskAmount: 250, leverage: 3,
            qtyPrecision: 1, textPosition: 'left', compact: true,
            showCost: false,
        });
    });

    it('ToolBox 合约乘数 meta 自动带入新建仓位默认 options ✓', async () => {
        const { box } = makeBox();
        box.setContractMeta({ pointValue: 5 });
        const btn = new StubElement('div');
        (box as any)._setActiveTool(LongPosition, btn, undefined);
        expect((box as any).activeOptions.pointValue).toBe(5);
        const dt = (box as any)._drawingTool;
        expect(dt._options.pointValue).toBe(5);
        // 显式传入的 options 优先于合约默认 ✓
        (box as any)._setActiveTool(LongPosition, btn, { pointValue: 2 });
        expect((box as any).activeOptions.pointValue).toBe(2);
        // 非仓位工具不注入 ✓
        expect((box as any)._withContractDefaults(
            class Dummy {}, { width: 3 }).pointValue).toBeUndefined();
    });
});

describe('仓位一键放置与五条边拖动 ✓', () => {
    beforeEach(() => {
        installDom();
        (globalThis as any).window.handlerInFocus = 'tb';
        (globalThis as any).window.setCursor = () => undefined;
    });

    it('多头 / 空头单击一次即生成默认目标与止损 ✓', async () => {
        const { box } = makeBox();
        const dt = (box as any)._drawingTool;
        dt.beginDrawing(LongPosition);
        dt._onClick({
            paneIndex: 0, point: { x: 10, y: 300 },
            logical: 0, time: 60,
        });
        expect(box.drawingCount()).toBe(1);
        const long = box['_drawingTool'].drawings[0];
        expect(long._type).toBe('LongPosition');
        expect(long.points).toHaveLength(3);
        const entry = (long.points[0] as any).price;
        const target = (long.points[1] as any).price;
        const stop = (long.points[2] as any).price;
        expect(target).toBeGreaterThan(entry);
        expect(stop).toBeLessThan(entry);
        // 默认 2:1 盈亏比 ✓
        expect((target - entry) / (entry - stop)).toBeCloseTo(2, 1);
        expect((long.points[1] as any).logical)
            .toBeGreaterThan((long.points[0] as any).logical);

        const { box: box2 } = makeBox();
        const dt2 = (box2 as any)._drawingTool;
        dt2.beginDrawing(ShortPosition);
        dt2._onClick({
            paneIndex: 0, point: { x: 10, y: 300 },
            logical: 0, time: 60,
        });
        const short = box2['_drawingTool'].drawings[0];
        expect((short.points[1] as any).price)
            .toBeLessThan((short.points[0] as any).price);
        expect((short.points[2] as any).price)
            .toBeGreaterThan((short.points[0] as any).price);
    });

    it('5 条边独立拖动：target / stop / entry / left / right / body ✓', async () => {
        const { box } = makeBox();
        expect(box.addDrawingData({
            type: 'LongPosition',
            points: [
                { time: 60, logical: 0, price: 100 },
                { time: 120, logical: 2, price: 120 },
                { time: 120, logical: 2, price: 90 },
            ],
            options: {},
        })).toBe(true);
        const d: any = box['_drawingTool'].drawings[0];
        const view: any = d._paneViews[0];
        const setViews = (): void => {
            view._p1 = { x: 100, y: 300 };
            view._p2 = { x: 200, y: 200 };
            view._p3 = { x: 200, y: 400 };
        };
        const drag = (x: number, y: number, diff: any): void => {
            setViews();
            d._latestHoverPoint = { x, y };
            d._onMouseDown();
            d._onDrag(diff);
        };
        // target（上边）只改目标价 ✓
        drag(150, 200, { logical: 0, price: 10 });
        expect((d.points[1] as any).price).toBeCloseTo(130);
        expect((d.points[0] as any).price).toBeCloseTo(100);
        expect((d.points[2] as any).price).toBeCloseTo(90);
        // stop（下边）只改止损价 ✓
        drag(150, 400, { logical: 0, price: -5 });
        expect((d.points[2] as any).price).toBeCloseTo(85);
        // entry（入场线）只改入场价 ✓
        drag(150, 300, { logical: 0, price: 2 });
        expect((d.points[0] as any).price).toBeCloseTo(102);
        // left / right 只改对应边界点的 x（logical）✓
        drag(100, 300, { logical: 1, price: 0 });
        expect((d.points[0] as any).logical).toBeCloseTo(1);
        expect((d.points[1] as any).logical).toBeCloseTo(2);
        expect((d.points[2] as any).logical).toBeCloseTo(2);
        drag(200, 300, { logical: 1, price: 0 });
        expect((d.points[0] as any).logical).toBeCloseTo(1);
        expect((d.points[1] as any).logical).toBeCloseTo(3);
        expect((d.points[2] as any).logical).toBeCloseTo(3);
        // body 整体平移 ✓
        const before = d.points.map((p: any) => ({ ...p }));
        drag(150, 350, { logical: 1, price: 3 });
        for (let i = 0; i < 3; i += 1) {
            expect((d.points[i] as any).logical)
                .toBeCloseTo(before[i].logical + 1);
            expect((d.points[i] as any).price)
                .toBeCloseTo(before[i].price + 3);
        }
    });
});
