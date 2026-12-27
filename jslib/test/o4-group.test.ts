/** O4 多选整体移动 / 对齐 / 等距分布 ✓ */
import { beforeEach, describe, expect, it } from 'vitest';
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
        timeScale: () => ({
            logicalToCoordinate: (x: number) => x * 10,
            coordinateToLogical: (x: number) => x / 10,
        }),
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

function addLine(box: ToolBox, l1: number, p1: number,
                   l2: number, p2: number) {
    expect(box.addDrawingData({
        type: 'TrendLine',
        points: [
            { time: null, logical: l1, price: p1 },
            { time: null, logical: l2, price: p2 },
        ],
        options: {},
    })).toBe(true);
    return box['_drawingTool'].drawings[
        box['_drawingTool'].drawings.length - 1];
}

describe('O4 多选整体移动 / 对齐 / 等距分布 ✓', () => {
    beforeEach(() => {
        installDom();
        (globalThis as any).window.handlerInFocus = 'tb';
        (globalThis as any).window.setCursor = () => undefined;
    });

    it('多选整体拖动：所有选中画线同步平移 ✓', () => {
        const { box } = makeBox();
        const a = addLine(box, 0, 10, 2, 12);
        const b = addLine(box, 4, 20, 6, 22);
        const selected = (box as any).selectedDrawings as Set<Drawing>;
        selected.add(a); selected.add(b);
        (a as any)._state = 2; // InteractionState.DRAGGING
        const diff = { logical: 3, price: 5 };
        let handled = false;
        for (const hook of (Drawing as any)._groupDragHooks) {
            if (hook(a, diff)) { handled = true; break; }
        }
        expect(handled).toBe(true);
        expect(a.points.map((p: any) => [p.logical, p.price]))
            .toEqual([[3, 15], [5, 17]]);
        expect(b.points.map((p: any) => [p.logical, p.price]))
            .toEqual([[7, 25], [9, 27]]);
        // 仅选中一条时不拦截（正常单条拖动）✓
        selected.delete(b);
        handled = false;
        for (const hook of (Drawing as any)._groupDragHooks) {
            if (hook(a, diff)) { handled = true; break; }
        }
        expect(handled).toBe(false);
    });

    it('对齐左 / 右 / 垂直居中 + 等距分布 ✓', () => {
        const { box } = makeBox();
        const a = addLine(box, 0, 10, 1, 10);
        const b = addLine(box, 3, 20, 4, 20);
        const c = addLine(box, 8, 30, 9, 30);
        const selected = (box as any).selectedDrawings as Set<Drawing>;
        selected.add(a); selected.add(b); selected.add(c);

        expect(box.alignSelected('left')).toBe(true);
        expect(a.points[0].logical).toBe(0);
        expect(b.points[0].logical).toBe(0);
        expect(c.points[0].logical).toBe(0);

        // 重新设置坐标测等距分布 ✓
        box['_drawingTool'].drawings.length = 0;
        selected.clear();
        const d1 = addLine(box, 0, 10, 1, 10);
        const d2 = addLine(box, 3, 20, 4, 20);
        const d3 = addLine(box, 8, 30, 9, 30);
        selected.add(d1); selected.add(d2); selected.add(d3);
        expect(box.distributeSelected('h')).toBe(true);
        expect([d1.points[0].logical, d2.points[0].logical,
            d3.points[0].logical]).toEqual([0, 4, 8]);

        // 垂直居中：价格中心对齐到全局中心 (10+30)/2 = 20 ✓
        expect(box.alignSelected('centerV')).toBe(true);
        for (const d of [d1, d2, d3]) {
            const mid = (Number(d.points[0].price)
                + Number(d.points[1].price)) / 2;
            expect(mid).toBeCloseTo(20, 5);
        }
    });

    it('样式条多选时显示对齐/分布按钮 ✓', () => {
        const { box } = makeBox();
        const a = addLine(box, 0, 10, 1, 10);
        const b = addLine(box, 3, 20, 4, 20);
        const selected = (box as any).selectedDrawings as Set<Drawing>;
        selected.add(a); selected.add(b);
        (box as any)._showStyleBar(a);
        const group = (box as any).styleBar.querySelector(
            '.drawing-style-align-group');
        expect(group.style.display).toBe('');
        const btns = group.querySelectorAll('.drawing-style-align');
        expect(btns).toHaveLength(13);
        const left = btns.find((btn: any) => btn.dataset.mode === 'left');
        left.click();
        expect(a.points[0].logical).toBe(0);
        expect(b.points[0].logical).toBe(0);
        // 两条时分布按钮禁用 ✓
        const dist = btns.find((btn: any) =>
            btn.dataset.mode === 'distributeH');
        expect(dist.disabled).toBe(true);
    });
});
