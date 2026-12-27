/** 画线补充 1-7：Shift 约束 / 持久选中 / 中轴文字 / 派生手柄 / 子 bar / 级别拖动 / 精确命中 ✓ */
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { clickStyleBarMenu, styleBarMenuLabels } from './stylebar-menu';
import { StubElement, installDom } from './dom';
import { ToolBox } from '../src/general/toolbox';

function makeBox(extraBars = 0) {
    const bars: any[] = [
        { time: 60, open: 1, high: 2, low: 1, close: 2 },
        { time: 120, open: 2, high: 3, low: 2, close: 3 },
        { time: 180, open: 3, high: 4, low: 3, close: 4 },
        { time: 240, open: 4, high: 5, low: 4, close: 5 },
    ];
    for (let i = 0; i < extraBars; i += 1) {
        bars.push({ time: 300 + i * 60, open: 5, high: 6, low: 4, close: 5 });
    }
    const chart: any = {
        applyOptions: () => undefined,
        timeScale: () => ({
            logicalToCoordinate: (x: number) => x * 10,
            coordinateToLogical: (x: number) => x / 10,
            timeToCoordinate: (t: number) => (Number(t) - 60) / 60 * 10,
            options: () => ({ barSpacing: 8 }),
        }),
        panes: () => [{ getHeight: () => 400 }],
        chartElement: () => ({ clientHeight: 400, clientWidth: 600 }),
    };
    const series: any = {
        primitives: [] as unknown[],
        attachPrimitive(p: any) {
            this.primitives.push(p);
            p.attached?.({ chart, series: this,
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
        data: () => bars,
        dataByIndex: (i: number) => bars[Math.round(i)] || bars[bars.length - 1],
    };
    const source: any = {
        chart,
        wrapper: new StubElement('div'),
        volumeSeries: undefined,
        addClickListener: () => undefined,
        addCrosshairListener: () => undefined,
        addDblClickListener: (fn: any) => { source._dbl = fn; },
    };
    const box = new ToolBox('tb', source, series, []);
    return { box, source, series, chart, bars };
}

function fakeCtx() {
    const texts: string[] = [];
    return {
        texts,
        ctx: {
            save: vi.fn(), restore: vi.fn(), beginPath: vi.fn(),
            arc: vi.fn(), fill: vi.fn(), stroke: vi.fn(), rect: vi.fn(),
            fillRect: vi.fn(), strokeRect: vi.fn(), moveTo: vi.fn(),
            lineTo: vi.fn(), closePath: vi.fn(), setLineDash: vi.fn(),
            measureText: (text: string) => ({ width: String(text).length * 6 }),
            fillText: vi.fn((text: string) => { texts.push(String(text)); }),
            strokeStyle: '', fillStyle: '', lineWidth: 1,
            globalAlpha: 1, font: '', textBaseline: '', textAlign: '',
        } as any,
    };
}

function draw(renderer: any) {
    const fake = fakeCtx();
    renderer.draw({
        useBitmapCoordinateSpace: (cb: any) => cb({
            context: fake.ctx, horizontalPixelRatio: 1, verticalPixelRatio: 1,
            bitmapSize: { width: 600, height: 400 },
            mediaSize: { width: 600, height: 400 },
        }),
    } as any);
    return fake;
}

describe('Item 1 Shift 约束绘制 ✓', () => {
    beforeEach(() => {
        installDom();
        (globalThis as any).window.handlerInFocus = 'tb';
        (globalThis as any).window.setCursor = () => undefined;
    });

    it('矩形锁正方形；趋势线锁 45°；Shift 同时关闭磁吸 ✓', async () => {
        const { box } = makeBox();
        const dt = (box as any)._drawingTool;
        const { Box } = await import('../src/box/box');
        dt.beginDrawing(Box);
        dt._onClick({ paneIndex: 0, point: { x: 0, y: 100 },
            time: 60, logical: 0 });
        dt._shiftDown = true;
        dt._magnetBypass = true;
        dt._onClick({ paneIndex: 0, point: { x: 100, y: 40 },
            time: 120, logical: 10 });
        dt._shiftDown = false;
        dt._magnetBypass = false;
        const boxDrawing: any = dt.drawings[0];
        expect(boxDrawing.points[1].logical).toBeCloseTo(10, 5);
        expect(boxDrawing.points[1].price).toBeCloseTo(400, 5);

        const { TrendLine } = await import('../src/trend-line/trend-line');
        dt.beginDrawing(TrendLine);
        dt._onClick({ paneIndex: 0, point: { x: 0, y: 100 },
            time: 60, logical: 0 });
        dt._shiftDown = true;
        dt._onClick({ paneIndex: 0, point: { x: 100, y: 20 },
            time: 120, logical: 10 });
        dt._shiftDown = false;
        const line: any = dt.drawings[1];
        const dxPx = (Number(line.points[1].logical)
            - Number(line.points[0].logical)) * 10;
        const dyPx = Number(line.points[1].price)
            - Number(line.points[0].price);
        expect(Math.abs(dxPx - dyPx)).toBeLessThan(0.05);
    });
});

describe('Item 2 持久选中态 + Esc 取消 ✓', () => {
    beforeEach(() => {
        installDom();
        (globalThis as any).window.handlerInFocus = 'tb';
        (globalThis as any).window.setCursor = () => undefined;
    });

    it('左键画线持久选中并显示悬浮设置条，点空白清除；Esc 取消半成品 / 拖动 ✓', async () => {
        const { box, source } = makeBox();
        expect(box.addDrawingData({
            type: 'HorizontalLine',
            points: [{ time: null, logical: 0, price: 100 }],
            options: {},
        })).toBe(true);
        const drawing = box['_drawingTool'].drawings[0];
        const { Drawing } = await import('../src/drawing/drawing');
        (Drawing as any).hoveredObject = drawing;
        source.wrapper.dispatch('pointerdown', {
            shiftKey: false, button: 0, clientX: 20, clientY: 20,
        });
        expect(drawing.selected).toBe(true);
        expect((box as any).propsPanel).toBeFalsy();
        expect((box as any).styleBar.style.display).toBe('flex');
        // 更多菜单「属性」打开旧属性面板（不弹统一 Inspector）✓
        expect(clickStyleBarMenu(box, '属性')).toBe(true);
        expect((box as any).propsPanel).toBeTruthy();
        expect((box as any).propsPanel.style.display).toBe('');
        expect((globalThis as any).document.body.querySelector(
            '.drawing-inspector-panel')).toBeFalsy();
        (box as any).propsPanel.querySelector('.drawing-props-close')!.click();
        expect((box as any).propsPanel.style.display).toBe('none');
        // 点空白清除选中 ✓
        (Drawing as any).hoveredObject = null;
        source.wrapper.dispatch('pointerdown', {
            shiftKey: false, button: 0, clientX: 20, clientY: 20,
        });
        expect(drawing.selected).toBe(false);
        expect((box as any).styleBar.style.display).toBe('none');

        // Esc 取消半成品绘制 ✓
        const dt = (box as any)._drawingTool;
        const { TrendLine } = await import('../src/trend-line/trend-line');
        dt.beginDrawing(TrendLine);
        dt._onClick({ paneIndex: 0, point: { x: 0, y: 100 },
            time: 60, logical: 0 });
        expect(dt.isBusy()).toBe(true);
        expect(box.drawingCount()).toBe(1);
        (box as any)._onDocumentKey({ key: 'Escape',
            preventDefault: () => undefined });
        expect(dt.isBusy()).toBe(false);
        expect(box.drawingCount()).toBe(1);

        // Esc 取消拖动交互 ✓
        (drawing as any)._state = 2;
        (box as any)._onDocumentKey({ key: 'Escape',
            preventDefault: () => undefined });
        expect((drawing as any)._state).toBe(0);
    });
});

describe('Item 3 中轴线 / 文字位置与垂直对齐 ✓', () => {
    beforeEach(() => installDom());

    it('Box / 通道渲染中轴线与文字；设置面板可编辑 ✓', async () => {
        const { defaultOptions } = await import('../src/drawing/options');
        const { BoxPaneRenderer } = await import('../src/box/pane-renderer');
        const options = { ...defaultOptions,
            showMiddleLine: true, middleLineColor: '#ff0000',
            text: '框内文字', textColor: '#00ff00',
            textPosition: 'left', textVerticalAlignment: 'top',
            backgroundColor: '#14181f' } as any;
        const boxFake = draw(new BoxPaneRenderer(
            { x: 20, y: 20 }, { x: 120, y: 100 }, options, true));
        expect(boxFake.texts).toContain('框内文字');
        expect(boxFake.ctx.setLineDash).toHaveBeenCalled();
        expect(boxFake.ctx.fillText).toHaveBeenCalled();

        const { ChannelPaneRenderer } = await import('../src/channel/pane-renderer');
        const channelFake = draw(new ChannelPaneRenderer(
            { x: 10, y: 30 }, { x: 110, y: 30 }, { x: 10, y: 10 },
            options, true));
        expect(channelFake.texts).toContain('框内文字');
        expect(channelFake.ctx.setLineDash).toHaveBeenCalled();

        const settings = await import('../src/drawing/tool-settings');
        const keys = settings.toolSettingFields('Box', {}).map((f) => f.key);
        expect(keys).toContain('showMiddleLine');
        expect(keys).toContain('textVerticalAlignment');
        expect(keys).toContain('textPosition');
        expect(settings.toolSettingFields('ParallelChannel', {})
            .map((f) => f.key)).toContain('middleLineStyle');
    });
});

describe('Item 4 旋转矩形 / 椭圆派生手柄拖动 ✓', () => {
    beforeEach(() => installDom());

    it('旋转矩形派生角点可拖；椭圆边中点拖动只改该边 ✓', async () => {
        const { RotatedRectangle } = await import('../src/shapes/extra-tools');
        const { series, chart } = makeBox();
        const rect = new RotatedRectangle(
            { time: 60 as any, logical: 0 as any, price: 200 },
            { time: 120 as any, logical: 20 as any, price: 200 },
            { time: 60 as any, logical: 0 as any, price: 300 });
        rect.attached({ chart, series, requestUpdate: () => undefined });
        const view = (rect as any)._paneViews[0];
        view._p1 = { x: 0, y: 200 };
        view._p2 = { x: 200, y: 200 };
        view._p3 = { x: 0, y: 100 };
        expect(rect._hoverCursorAt({ point: { x: 200, y: 100 } } as any))
            .toBe('crosshair');
        (rect as any)._latestHoverPoint = { x: 200, y: 100 };
        (rect as any)._onMouseDown();
        expect((rect as any)._dragDerived).toBe('c2');
        (rect as any)._latestHoverPoint = { x: 260, y: 60 };
        (rect as any)._onDrag({ logical: 0, price: 0 });
        expect((rect.p3 as any).logical).toBeCloseTo(6, 5);
        expect(rect.p3.price).toBeCloseTo(340, 5);

        const { Ellipse } = await import('../src/shapes/two-point-shapes');
        const ellipse = new Ellipse(
            { time: 60 as any, logical: 0 as any, price: 100 },
            { time: 120 as any, logical: 10 as any, price: 200 });
        ellipse.attached({ chart, series, requestUpdate: () => undefined });
        const ev = (ellipse as any)._paneViews[0];
        ev._p1 = { x: 0, y: 300 };
        ev._p2 = { x: 100, y: 200 };
        expect(ellipse._hoverCursorAt({ point: { x: 0, y: 250 } } as any))
            .toBe('ew-resize');
        (ellipse as any)._latestHoverPoint = { x: 0, y: 250 };
        (ellipse as any)._onMouseDown();
        const before = [ellipse.p1.logical, ellipse.p2.logical];
        (ellipse as any)._onDrag({ logical: 2, price: 0 });
        const after = [ellipse.p1.logical, ellipse.p2.logical];
        expect(after[0]).toBe(before[0] + 2);
        expect(after[1]).toBe(before[1]);
    });
});

describe('Item 5 自由手绘保留子 bar 时间 ✓', () => {
    beforeEach(() => {
        installDom();
        (globalThis as any).window.handlerInFocus = 'tb';
        (globalThis as any).window.setCursor = () => undefined;
    });

    it('子 bar 偏移在拖动 / repositionOnTime 后保留；采样点带 timeFraction ✓', () => {
        const { box, series } = makeBox();
        expect(box.addDrawingData({
            type: 'Brush',
            points: [
                { time: 60, logical: 0.4, price: 10,
                    subBar: true, timeFraction: 0.4 },
                { time: 120, logical: 1.2, price: 11,
                    subBar: true, timeFraction: 0.2 },
            ],
            options: {},
        })).toBe(true);
        const dt = (box as any)._drawingTool;
        const drawing: any = dt.drawings[0];
        dt.repositionOnTime();
        expect(drawing.points[0].logical).toBeCloseTo(0.4, 5);
        expect(drawing.points[1].logical).toBeCloseTo(1.2, 5);
        (drawing as any)._state = 2;
        (drawing as any)._dragIndex = -1;
        drawing._onDrag({ logical: 1, price: 0 });
        expect(drawing.points[0].logical).toBeCloseTo(1.4, 5);
        expect(drawing.points[0].timeFraction).toBeCloseTo(0.4, 5);
        expect(drawing.points[0].time).toBe(120);
        // _pointerPoint 采样带 subBar / timeFraction ✓
        const point = dt._pointerPoint({
            clientX: 24, clientY: 100, pressure: 0.5,
            pointerType: 'mouse',
        });
        expect(point.subBar).toBe(true);
        expect(point.timeFraction).toBeCloseTo(0.4, 5);
        void series;
    });
});

describe('Item 6 Fib / Gann 级别线直接拖动 ✓', () => {
    beforeEach(() => installDom());

    it('斐波那契回撤级别拖动；Gann 射线拖动改 ratio ✓', async () => {
        const levelUtils = await import('../src/drawing/level-utils');
        expect(levelUtils.nearestLevelIndex([0, 0.5, 1],
            (r) => 200 - 100 * r, 152)).toBe(1);
        expect(levelUtils.updateConfigurableLevel({
            levels: [0, 0.5, 1],
            levelStyles: [{ value: 0.5, color: '#f00' }],
        }, 0.5, 0.7)).toMatchObject({
            levels: [0, 0.7, 1],
            levelStyles: [{ value: 0.7, color: '#f00' }],
        });

        const { series, chart } = makeBox();
        const { FibonacciRetracement } = await import(
            '../src/fibonacci/fibonacci');
        const fib = new FibonacciRetracement(
            { time: 60 as any, logical: 0 as any, price: 100 },
            { time: 120 as any, logical: 10 as any, price: 200 },
            { levelStyles: [{ value: 0.5, color: '#f00' }] });
        fib.attached({ chart, series, requestUpdate: () => undefined });
        const fv = (fib as any)._paneViews[0];
        fv._p1 = { x: 0, y: 200 };
        fv._p2 = { x: 100, y: 100 };
        expect(fib._hoverCursorAt({ point: { x: 30, y: 150 } } as any))
            .toBe('ns-resize');
        (fib as any)._latestHoverPoint = { x: 30, y: 150 };
        (fib as any)._onMouseDown();
        expect((fib as any)._dragLevelRatio).toBe(0.5);
        (fib as any)._onDrag({ logical: 0, price: 20 });
        expect((fib._options.levels as number[])).toContain(0.7);
        expect((fib._options as any).levelStyles[0].value).toBeCloseTo(0.7, 5);

        const { GannFan } = await import('../src/gann-fan/gann-fan');
        const fan = new GannFan(
            { time: 60 as any, logical: 0 as any, price: 200 },
            { time: 120 as any, logical: 20 as any, price: 300 });
        fan.attached({ chart, series, requestUpdate: () => undefined });
        const gv = (fan as any)._paneViews[0];
        gv._p1 = { x: 0, y: 200 };
        gv._p2 = { x: 200, y: 100 };
        (fan as any)._latestHoverPoint = { x: 100, y: 150 };
        (fan as any)._onMouseDown();
        expect((fan as any)._dragRatio).toBe(1);
        (fan as any)._latestHoverPoint = { x: 100, y: 120 };
        (fan as any)._onDrag({ logical: 0, price: 0 });
        expect((fan._options.ratios as number[])).toContain(1.6);
    });
});

describe('Item 7 几何级精确命中 ✓', () => {
    beforeEach(() => installDom());

    it('点线段/多边形/椭圆三角/通道精确命中，包围盒空白处不命中 ✓', async () => {
        const hit = await import('../src/drawing/hit');
        expect(hit.pointNearSegment({ x: 5, y: 5 }, { x: 0, y: 0 },
            { x: 10, y: 10 }, 1)).toBe(true);
        expect(hit.pointNearSegment({ x: 0, y: 10 }, { x: 0, y: 0 },
            { x: 10, y: 10 }, 1)).toBe(false);
        expect(hit.pointInPolygon({ x: 2, y: 2 },
            [{ x: 0, y: 0 }, { x: 10, y: 0 }, { x: 0, y: 10 }]))
            .toBe(true);

        const { series, chart } = makeBox();
        const { Ellipse, Arrow } = await import(
            '../src/shapes/two-point-shapes');
        const ellipse = new Ellipse(
            { time: 60 as any, logical: 0 as any, price: 100 },
            { time: 120 as any, logical: 10 as any, price: 200 });
        ellipse.attached({ chart, series, requestUpdate: () => undefined });
        const ev = (ellipse as any)._paneViews[0];
        ev._p1 = { x: 0, y: 300 };
        ev._p2 = { x: 100, y: 200 };
        expect((ellipse as any)._mouseIsOverDrawing(
            { point: { x: 50, y: 250 } })).toBe(true);
        expect((ellipse as any)._mouseIsOverDrawing(
            { point: { x: 5, y: 205 } })).toBe(false);

        const arrow = new Arrow(
            { time: 60 as any, logical: 0 as any, price: 100 },
            { time: 120 as any, logical: 10 as any, price: 200 });
        arrow.attached({ chart, series, requestUpdate: () => undefined });
        const av = (arrow as any)._paneViews[0];
        av._p1 = { x: 0, y: 300 };
        av._p2 = { x: 100, y: 300 };
        expect((arrow as any)._mouseIsOverDrawing(
            { point: { x: 50, y: 302 } })).toBe(true);
        expect((arrow as any)._mouseIsOverDrawing(
            { point: { x: 50, y: 260 } })).toBe(false);

        const { Triangle } = await import('../src/triangle/triangle');
        const tri = new Triangle(
            { time: 60 as any, logical: 0 as any, price: 100 },
            { time: 120 as any, logical: 20 as any, price: 100 },
            { time: 60 as any, logical: 0 as any, price: 200 });
        tri.attached({ chart, series, requestUpdate: () => undefined });
        const tv = (tri as any)._paneViews[0];
        tv._p1 = { x: 0, y: 300 };
        tv._p2 = { x: 200, y: 300 };
        tv._p3 = { x: 0, y: 100 };
        expect((tri as any)._mouseIsOverDrawing(
            { point: { x: 30, y: 280 } })).toBe(true);
        expect((tri as any)._mouseIsOverDrawing(
            { point: { x: 180, y: 120 } })).toBe(false);

        const { ParallelChannel } = await import('../src/channel/channel');
        const channel = new ParallelChannel(
            { time: 60 as any, logical: 0 as any, price: 100 },
            { time: 120 as any, logical: 20 as any, price: 100 },
            { time: 60 as any, logical: 0 as any, price: 150 });
        channel.attached({ chart, series, requestUpdate: () => undefined });
        const cv = (channel as any)._paneViews[0];
        cv._p1 = { x: 0, y: 300 };
        cv._p2 = { x: 200, y: 300 };
        cv._p3 = { x: 0, y: 200 };
        expect((channel as any)._mouseIsOverDrawing(
            { point: { x: 100, y: 250 } })).toBe(true);
        expect((channel as any)._mouseIsOverDrawing(
            { point: { x: 100, y: 100 } })).toBe(false);

        const { XABCDPattern } = await import('../src/shapes/extra-tools');
        const xabcd = new XABCDPattern([
            { time: 60 as any, logical: 0 as any, price: 100 },
            { time: 60 as any, logical: 10 as any, price: 200 },
            { time: 60 as any, logical: 0 as any, price: 150 },
            { time: 60 as any, logical: 10 as any, price: 160 },
            { time: 60 as any, logical: 20 as any, price: 100 },
        ] as any);
        xabcd.attached({ chart, series, requestUpdate: () => undefined });
        const xv = (xabcd as any)._paneViews[0];
        xv.views = [
            { x: 0, y: 300 }, { x: 100, y: 200 }, { x: 0, y: 250 },
            { x: 100, y: 240 }, { x: 200, y: 300 },
        ];
        expect((xabcd as any)._mouseIsOverDrawing(
            { point: { x: 30, y: 270 } })).toBe(true);
        expect((xabcd as any)._mouseIsOverDrawing(
            { point: { x: 300, y: 100 } })).toBe(false);
    });
});
