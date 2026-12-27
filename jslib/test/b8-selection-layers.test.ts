/** B8 全选 / 框选 / 层级 / 重命名 / 单条显隐 ✓ */
import { beforeEach, describe, expect, it } from 'vitest';
import { StubElement, installDom } from './dom';
import { ToolBox } from '../src/general/toolbox';

function makeBox() {
    const bars = [
        { time: 60, open: 1, high: 2, low: 1, close: 2 },
        { time: 120, open: 2, high: 3, low: 2, close: 3 },
    ];
    const series = {
        primitives: [] as unknown[],
        attachPrimitive(p: any) {
            this.primitives.push(p);
            p.attached?.({ chart: {
                applyOptions: () => undefined,
                timeScale: () => ({
                    logicalToCoordinate: (x: number) => x * 10,
                    coordinateToLogical: (x: number) => x / 10,
                    timeToCoordinate: (t: number) => t,
                }),
            }, series: this, requestUpdate: () => undefined });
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
        volumeSeries: undefined,
        addClickListener: () => undefined,
        addCrosshairListener: () => undefined,
        addDblClickListener: (fn: any) => { source._dbl = fn; },
    };
    const box = new ToolBox('tb', source, series, []);
    return { box };
}

function addLine(box: ToolBox, l: number, price: number) {
    expect(box.addDrawingData({
        type: 'TrendLine',
        points: [
            { time: 60, logical: l, price },
            { time: 120, logical: l + 1, price: price + 1 },
        ],
        options: {},
    })).toBe(true);
    return box['_drawingTool'].drawings[
        box['_drawingTool'].drawings.length - 1];
}

describe('B8 选择与层级 ✓', () => {
    beforeEach(() => {
        installDom();
        (globalThis as any).window.handlerInFocus = 'tb';
        (globalThis as any).window.setCursor = () => undefined;
    });

    it('全选 / 框选 / 清空选择 ✓', () => {
        const { box } = makeBox();
        const a = addLine(box, 0, 10);
        const b = addLine(box, 5, 20);
        expect(box.selectAll()).toBe(2);
        expect((box as any).selectedDrawings.has(a)).toBe(true);
        expect((box as any).selectedDrawings.has(b)).toBe(true);
        box.clearSelection();
        expect((box as any).selectedDrawings.size).toBe(0);
        const count = box.selectDrawingsInRect({
            left: 50, top: 385, right: 130, bottom: 395,
        });
        expect(count).toBe(1);
        expect((box as any).selectedDrawings.has(a)).toBe(true);
        expect((box as any).selectedDrawings.has(b)).toBe(false);
    });

    it('置顶 / 置底 / 重命名 / 单条显隐持久化 ✓', () => {
        const { box } = makeBox();
        const a = addLine(box, 0, 10);
        const b = addLine(box, 5, 20);
        expect(box.bringToFront(a)).toBe(true);
        expect(box['_drawingTool'].drawings[1]).toBe(a);
        expect(box.bringToBack(a)).toBe(true);
        expect(box['_drawingTool'].drawings[0]).toBe(a);

        expect(box.renameDrawing(0, '支撑线')).toBe(true);
        expect(box.drawingItems()[0].label).toBe('支撑线');
        expect(box.drawingDataArray()[0].name).toBe('支撑线');
        expect(box.setDrawingVisible(0, false)).toBe(true);
        expect(a.visible).toBe(false);
        expect(box.drawingItems()[0].visible).toBe(false);
        expect(box.drawingDataArray()[0].hidden).toBe(true);
        const data = box.drawingDataArray();
        const { box: box2 } = makeBox();
        box2.loadDrawings(data);
        const restored = box2['_drawingTool'].drawings[0];
        expect(restored.visible).toBe(false);
        expect(restored._options.name).toBe('支撑线');
        expect(box.setDrawingVisible(0, true)).toBe(true);
        expect(a.visible).toBe(true);
        expect(b.visible).toBe(true);
        expect(box.drawingDataArray()[0].hidden).toBeUndefined();
        void b;
    });
});
