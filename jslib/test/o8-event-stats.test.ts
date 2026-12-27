/** O8 画线事件统计 / 价格挖掘 ✓ */
import { beforeEach, describe, expect, it } from 'vitest';
import { clickStyleBarMenu, styleBarMenuLabels } from './stylebar-menu';
import { StubElement, installDom } from './dom';
import { ToolBox } from '../src/general/toolbox';
import { drawingEventStats, supportsEventStats } from '../src/drawing/event-stats';

function makeBox() {
    const bars = [
        { time: 60, open: 99, high: 100, low: 98, close: 99 },
        { time: 120, open: 99, high: 102, low: 100, close: 101 },
        { time: 180, open: 101, high: 103, low: 100, close: 102 },
        { time: 240, open: 102, high: 104, low: 101, close: 103 },
        { time: 300, open: 103, high: 105, low: 102, close: 104 },
        { time: 360, open: 104, high: 106, low: 103, close: 105 },
        { time: 420, open: 105, high: 107, low: 104, close: 106 },
        { time: 480, open: 106, high: 108, low: 105, close: 107 },
    ];
    const volumes = bars.map((bar, i) => ({
        time: bar.time, value: i === 0 ? 100 : (i === 1 ? 300 : 100),
    }));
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
        data: () => bars,
        dataByIndex: (i: number) => bars[i],
    };
    const volumeSeries = { data: () => volumes };
    const source: any = {
        chart: {
            timeScale: () => ({
                logicalToCoordinate: (x: number) => x * 10,
                coordinateToLogical: (x: number) => x / 10,
                timeToCoordinate: (t: number) => t,
            }),
            applyOptions: () => undefined,
        },
        wrapper: new StubElement('div'),
        volumeSeries,
        addClickListener: () => undefined,
        addCrosshairListener: () => undefined,
        addDblClickListener: (fn: any) => { source._dbl = fn; },
    };
    const box = new ToolBox('tb', source, series, []);
    return { box };
}

describe('O8 画线事件统计纯函数 ✓', () => {
    it('触碰次数 / 实时距离 / 突破后涨跌幅 ✓', () => {
        const bars = [
            { open: 99, high: 100, low: 98, close: 99, volume: 100 },
            { open: 99, high: 102, low: 100, close: 101, volume: 300 },
            { open: 101, high: 103, low: 100, close: 102, volume: 100 },
            { open: 102, high: 104, low: 101, close: 103, volume: 100 },
            { open: 103, high: 105, low: 102, close: 104, volume: 100 },
            { open: 104, high: 106, low: 103, close: 105, volume: 100 },
            { open: 105, high: 107, low: 104, close: 106, volume: 100 },
            { open: 106, high: 108, low: 105, close: 107, volume: 100 },
        ];
        const stats = drawingEventStats('HorizontalLine',
            [{ time: null, logical: 0, price: 100 }], bars);
        expect(stats.linePrice).toBe(100);
        expect(stats.lastPrice).toBe(107);
        expect(stats.distance).toBe(7);
        expect(stats.distancePct).toBeCloseTo(7, 5);
        expect(stats.touchCount).toBe(3);
        expect(stats.breakoutCount).toBe(1);
        expect(stats.upBreakouts).toBe(1);
        expect(stats.downBreakouts).toBe(0);
        expect(stats.followThrough5).toBeCloseTo((106 - 101) / 101 * 100, 3);
        expect(stats.summary).toContain('触碰 3 次');
        expect(stats.summary).toContain('距离 +7.00%');
        expect(stats.summary).toContain('突破 1 次');
        expect(stats.touchVolumeRatio).toBeCloseTo(
            ((100 + 300 + 100) / 3) / (1000 / 8), 4);
        expect(drawingEventStats('HorizontalLine', [], bars).summary)
            .toBe('暂无 K 线数据');

        const trend = drawingEventStats('TrendLine', [
            { logical: 0, price: 100 }, { logical: 2, price: 120 },
        ], bars);
        expect(trend.linePrice).toBeCloseTo(100 + 20 * (7 / 2), 5);
        expect(supportsEventStats('TrendLine')).toBe(true);
        expect(supportsEventStats('Box')).toBe(false);
    });
});

describe('O8 ToolBox 统计面板与摘要 ✓', () => {
    beforeEach(() => {
        installDom();
        (globalThis as any).window.handlerInFocus = 'tb';
        (globalThis as any).window.setCursor = () => undefined;
    });

    it('样式条「统计」打开面板；drawingStatsOf / 摘要可用于对象树 / PI ✓', () => {
        const { box } = makeBox();
        expect(box.addDrawingData({
            type: 'HorizontalLine',
            points: [{ time: 60, logical: 0, price: 100 }],
            options: {},
        })).toBe(true);
        const drawing = box['_drawingTool'].drawings[0];
        const stats = box.drawingEventStats(drawing)!;
        expect(stats.touchCount).toBeGreaterThanOrEqual(2);
        expect(stats.summary).toContain('触碰');
        (box as any)._showStyleBar(drawing);
        expect(styleBarMenuLabels(box)).toContain('统计');
        expect(clickStyleBarMenu(box, '统计')).toBe(true);
        const popup = (box as any).statsPopup;
        expect(popup).toBeTruthy();
        const text = popup.textContent;
        expect(text).toContain('事件统计');
        expect(text).toContain('触碰次数');
        expect(text).toContain('突破后 5 根');
        popup.querySelector('.drawing-stats-close').click();
        expect((box as any).statsPopup).toBeNull();

        const of = box.drawingStatsOf(0)!;
        expect(of.summary).toBe(stats.summary);
        expect(of.touchCount).toBe(stats.touchCount);
        expect(box.drawingStatsSummary()).toContain('水平线');
        // 不支持的画线类型隐藏统计按钮 ✓
        expect(box.addDrawingData({
            type: 'TextDrawing',
            points: [{ time: 60, logical: 0, price: 10 }],
            options: { text: 'x' },
        })).toBe(true);
        const textDrawing = box['_drawingTool'].drawings[1];
        expect(box.drawingStatsOf(1)).toBeNull();
        (box as any)._showStyleBar(textDrawing);
        expect(styleBarMenuLabels(box)).not.toContain('统计');
    });
});

describe('A5 统计面板实时刷新 + 触线 / 突破预警按钮 ✓', () => {
    beforeEach(() => {
        installDom();
        (globalThis as any).window.handlerInFocus = 'tb';
        (globalThis as any).window.setCursor = () => undefined;
    });

    it('refreshStatsPopup 更新数值；按钮触发对应预警模式 ✓', () => {
        const { box } = makeBox();
        expect(box.addDrawingData({
            type: 'HorizontalLine',
            points: [{ time: 60, logical: 0, price: 100 }],
            options: {},
        })).toBe(true);
        const drawing = box['_drawingTool'].drawings[0];
        const alerts: any[] = [];
        box.onDrawingAlert = ((d: any, level?: string, mode?: string) => {
            alerts.push([d, level, mode]);
        }) as any;
        (box as any)._showStyleBar(drawing);
        expect(clickStyleBarMenu(box, '统计')).toBe(true);
        const panel = (box as any).statsPopup;
        expect(panel).toBeTruthy();
        expect((box as any).statsTimer).toBeDefined();
        panel.querySelector('.drawing-stats-alert-touch').click();
        panel.querySelector('.drawing-stats-alert-breakout').click();
        expect(alerts.map((row) => row[2])).toEqual(['touch', 'breakout']);
        const series = (box as any)._drawingTool._series;
        const statValue = (name: string): string => {
            const row = panel.querySelectorAll('.drawing-stats-row')
                .find((item: any) => item.dataset?.stat === name)!;
            return row.querySelector('.drawing-stats-value').textContent;
        };
        const before = statValue('lastPrice');
        series.data = () => [
            { time: 60, open: 99, high: 100, low: 98, close: 99 },
            { time: 120, open: 99, high: 102, low: 100, close: 101 },
            { time: 180, open: 101, high: 103, low: 100, close: 102 },
            { time: 240, open: 102, high: 104, low: 101, close: 103 },
            { time: 300, open: 103, high: 105, low: 102, close: 104 },
            { time: 360, open: 104, high: 106, low: 103, close: 105 },
            { time: 420, open: 105, high: 107, low: 104, close: 106 },
            { time: 480, open: 106, high: 108, low: 105, close: 120 },
        ];
        // box 的 series 与 drawing 的 series 是同一个桩对象 ✓
        expect(box.refreshStatsPopup()).toBe(true);
        const after = statValue('lastPrice');
        expect(after).not.toBe(before);
        expect(Number(after)).toBe(120);
        (box as any)._closeStatsPopup();
        expect((box as any).statsTimer).toBeUndefined();
        expect((box as any).statsPopup).toBeNull();
    });
});
