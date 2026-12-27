import { beforeEach, describe, expect, it } from 'vitest';
import { ToolBox } from '../src/general/toolbox';
import { HorizontalLine } from '../src/horizontal-line/horizontal-line';
import { StubElement, installDom } from './dom';

let dom: any;
let messages: string[];

class FakeSeries {
    options = () => ({priceScaleId: 'right', visible: true});
    primitives: unknown[] = [];
    pane: number;
    constructor(pane = 0) { this.pane = pane; }
    attachPrimitive(primitive: any): void {
        this.primitives.push(primitive);
        primitive.attached?.({
            chart: {} as never,
            series: this as never,
            requestUpdate: () => undefined,
        });
    }
    detachPrimitive(primitive: any): void {
        const at = this.primitives.indexOf(primitive);
        if (at >= 0) this.primitives.splice(at, 1);
        primitive.detached?.();
    }
    subscribeDataChanged(): void { /* noop */ }
    getPane(): {paneIndex: () => number} {
        return {paneIndex: () => this.pane};
    }
    priceToCoordinate(price: number): number { return price * 10; }
    coordinateToPrice(y: number): number { return y / 10; }
    data(): Array<{time: number}> { return [{time: 1}, {time: 2}]; }
    options1(): unknown { return this.options(); }
}

function makeBox() {
    const main = new FakeSeries(0);
    const sub = new FakeSeries(1);
    const source = {
        chart: {
            timeScale: () => ({logicalToCoordinate: () => 10}),
        } as never,
        wrapper: new StubElement('div') as unknown as HTMLElement,
        addClickListener: () => undefined,
        addCrosshairListener: () => undefined,
    };
    const box = new ToolBox('t1', source as never, main as never, []);
    return {box, main, sub};
}

beforeEach(() => {
    dom = installDom();
    messages = dom.messages;
    (globalThis as any).window.handlerInFocus = 't1';
});

describe('ToolBox 副图水平线', () => {
    it('副图水平线挂到副图 series、保存带 pane，清除也能删掉', () => {
        const {box, main, sub} = makeBox();
        box.setPaneSeriesResolver((key) => key === 'pta_macd' ? sub as never : null);
        expect(box.addHorizontalLine(2.5, 'pta_macd', sub as never)).toBe(true);
        expect(main.primitives.length).toBe(0);
        expect(sub.primitives.length).toBe(1);
        const saved = messages.map((m) => m.slice(m.indexOf('_~_') + 3))
            .filter(Boolean).pop() || '[]';
        const rows = JSON.parse(saved);
        expect(rows[0].type).toBe('HorizontalLine');
        expect(rows[0].pane).toBe('pta_macd');
        expect(rows[0].points[0].price).toBe(2.5);

        box.clearDrawings();
        expect(sub.primitives.length).toBe(0);
    });

    it('工具箱在副图点击：新建画线挂到副图 series 并保存 pane', () => {
        const {box, sub} = makeBox();
        (globalThis as any).window.setCursor = () => undefined;
        box.setPaneSeriesResolver((key) => key === 'pta_macd' ? sub as never : null);
        box.setPaneTargetResolver((pane) => pane === 1
            ? {key: 'pta_macd', series: sub as never} : null);
        const dt = (box as unknown as {
            _drawingTool: {
                beginDrawing: (type: unknown) => void;
                _onClick: (param: unknown) => void;
            };
        })._drawingTool;
        dt.beginDrawing(HorizontalLine);
        dt._onClick({
            paneIndex: 1, point: {x: 10, y: 50}, time: 1, logical: 1,
        });
        expect(box.drawingCount()).toBe(1);
        expect(sub.primitives.length).toBe(1);
        const saved = messages.map((m) => m.slice(m.indexOf('_~_') + 3))
            .filter(Boolean).pop() || '[]';
        const rows = JSON.parse(saved);
        expect(rows[0].type).toBe('HorizontalLine');
        expect(rows[0].pane).toBe('pta_macd');
        box.clearDrawings();
        expect(sub.primitives.length).toBe(0);
    });

    it('指标还没就绪时先暂存，pane 出现后自动挂上，不会丢保存', () => {
        const {box, sub} = makeBox();
        const rows = [{
            type: 'HorizontalLine',
            points: [{time: null, logical: 0, price: 1.25}],
            options: {},
            pane: 'pta_macd',
        }];
        box.loadDrawings(rows);
        expect(sub.primitives.length).toBe(0);
        // 即使主图没有画线，暂存项也计入 drawingCount，避免自愈把它清掉
        expect(box.drawingCount()).toBe(1);
        box.saveDrawings();
        const saved = messages.map((m) => m.slice(m.indexOf('_~_') + 3))
            .filter(Boolean).pop() || '[]';
        expect(JSON.parse(saved)[0].pane).toBe('pta_macd');

        box.setPaneSeriesResolver((key) => key === 'pta_macd' ? sub as never : null);
        expect(sub.primitives.length).toBe(1);
        expect(box.drawingCount()).toBe(1);
    });
});
