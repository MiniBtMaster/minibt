import { beforeEach, describe, expect, it } from 'vitest';
import { installDom } from './dom';
import { Drawing, InteractionState } from '../src/drawing/drawing';
import { DrawingTool } from '../src/drawing/drawing-tool';
import { InfoLine, XABCDPattern } from '../src/shapes/extra-tools';

function chartStub(rect = { left: 100, top: 20, width: 400, height: 300 }) {
    const pane = {
        paneIndex: () => 0,
        getHTMLElement: () => ({ getBoundingClientRect: () => rect }),
    };
    const chart: any = {
        applyOptions: () => undefined,
        chartElement: () => ({ getBoundingClientRect: () => rect }),
        timeScale: () => ({
            coordinateToLogical: (x: number) => x / 10,
            logicalToCoordinate: (x: number) => x * 10,
            coordinateToTime: (x: number) => 60 + x,
            timeToCoordinate: (t: number) => Number(t) - 60,
            options: () => ({ barSpacing: 10 }),
            getVisibleLogicalRange: () => ({ from: 0, to: 50 }),
        }),
        panes: () => [pane],
    };
    const series: any = {
        getPane: () => pane,
        priceToCoordinate: (p: number) => 300 - p,
        coordinateToPrice: (y: number) => 300 - y,
        data: () => [],
    };
    return { chart, series };
}

describe('drawing selection / direct hit testing', () => {
    beforeEach(() => {
        installDom();
        Drawing.hoveredObject = null;
        Drawing.lastHoveredObject = null;
    });

    it('picks the topmost drawing directly from client coordinates', () => {
        const { chart, series } = chartStub();
        const source: any = {
            chart, wrapper: undefined,
            addClickListener: () => undefined,
            addCrosshairListener: () => undefined,
        };
        const tool = new DrawingTool(source, series);
        const make = (name: string): any => ({
            _type: name, visible: true, isAttached: () => true,
            chart, series, _state: InteractionState.NONE,
            _mouseIsOverDrawing: (param: any) =>
                param.point.x >= 20 && param.point.x <= 80
                && param.point.y >= 10 && param.point.y <= 60,
            _moveToState(state: number) { this._state = state; },
        });
        const bottom = make('A');
        const top = make('B');
        (tool as any)._drawings.push(bottom, top);
        // client (130,50) → pane local (30,30)，两条都命中 → 取顶层 B ✓
        expect(tool.pickDrawingAtClientPoint(130, 50)).toBe(top);
        // 命中区域外返回 null ✓
        expect(tool.pickDrawingAtClientPoint(105, 25)).toBeNull();
        // 直接激活 hover 后同一手势可以立即拖动 / 显示控制点 ✓
        const hit = tool.activateHoverAtClientPoint(130, 50);
        expect(hit).toBe(top);
        expect((top as any)._state).toBe(InteractionState.HOVERING);
        expect(Drawing.hoveredObject).toBe(top);
    });

    it('multi-point pattern hits filled region, vertices and summary label', () => {
        const pattern = new XABCDPattern([
            { time: null, logical: 0 as any, price: 0 },
            { time: null, logical: 1 as any, price: 1 },
            { time: null, logical: 2 as any, price: 0 },
            { time: null, logical: 3 as any, price: 1 },
            { time: null, logical: 4 as any, price: 0 },
        ], {});
        const view = (pattern as any)._paneViews[0];
        view.views = [
            { x: 0, y: 100 }, { x: 100, y: 0 }, { x: 200, y: 100 },
            { x: 300, y: 0 }, { x: 400, y: 100 },
        ];
        const hit = (x: number, y: number) =>
            (pattern as any)._mouseIsOverDrawing({ point: { x, y } });
        // 蓝色填充三角形内部 ✓
        expect(hit(100, 60)).toBe(true);
        // 顶点 / D 点字母标签 ✓
        expect(hit(400, 100)).toBe(true);
        // 右下角形态摘要 / 目标标签区域 ✓
        expect(hit(440, 130)).toBe(true);
        // 远离形态的空白区域不应误命中 ✓
        expect(hit(40, 20)).toBe(false);
    });

    it('line tools hit near the segment instead of stealing via bbox', () => {
        const line = new InfoLine(
            { time: null, logical: 0 as any, price: 0 },
            { time: null, logical: 10 as any, price: 10 },
            {},
        );
        const view = (line as any)._paneViews[0];
        view._p1 = { x: 0, y: 0 };
        view._p2 = { x: 100, y: 100 };
        const hit = (x: number, y: number) =>
            (line as any)._mouseIsOverDrawing({ point: { x, y } });
        expect(hit(50, 50)).toBe(true);
        expect(hit(100, 0)).toBe(false);
        // 中间读数标签可点 ✓
        expect(hit(50, 56)).toBe(true);
    });
});
