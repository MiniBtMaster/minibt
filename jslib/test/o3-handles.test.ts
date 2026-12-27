/** O3 画线可见控制手柄：矩形四角/四边、趋势线端点圆环、通道边线手柄 ✓ */
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { installDom } from './dom';
import { Box } from '../src/box/box';
import { BoxPaneRenderer } from '../src/box/pane-renderer';
import { ChannelPaneRenderer } from '../src/channel/pane-renderer';
import { TrendLinePaneRenderer } from '../src/trend-line/pane-renderer';
import { defaultOptions } from '../src/drawing/options';

function fakeCtx() {
    return {
        save: vi.fn(), restore: vi.fn(), beginPath: vi.fn(),
        arc: vi.fn(), fill: vi.fn(), stroke: vi.fn(),
        rect: vi.fn(), fillRect: vi.fn(), strokeRect: vi.fn(),
        moveTo: vi.fn(), lineTo: vi.fn(), closePath: vi.fn(),
        measureText: () => ({ width: 10 }), fillText: vi.fn(),
        setLineDash: vi.fn(),
    };
}

function render(renderer: any) {
    const ctx = fakeCtx();
    const target = {
        useBitmapCoordinateSpace: (cb: any) => cb({
            context: ctx, horizontalPixelRatio: 1, verticalPixelRatio: 1,
            bitmapSize: { width: 400, height: 400 },
            mediaSize: { width: 400, height: 400 },
        }),
    };
    renderer.draw(target);
    return ctx;
}

describe('O3 可见控制手柄 ✓', () => {
    beforeEach(() => {
        installDom();
    });

    it('矩形：四角圆环 + 四边中点方形手柄；趋势线端点圆环；通道双边手柄 ✓', () => {
        const boxCtx = render(new BoxPaneRenderer(
            { x: 20, y: 20 }, { x: 120, y: 80 },
            { ...defaultOptions, fillColor: '#fff' } as any, true));
        // 4 角 × 3 次 arc（外圈 fill / 描边 / 内点）= 12
        expect(boxCtx.arc).toHaveBeenCalledTimes(8);
        // 4 边中点 × rect
        expect(boxCtx.rect).toHaveBeenCalledTimes(4);

        const trendCtx = render(new TrendLinePaneRenderer(
            { x: 10, y: 10 }, { x: 90, y: 60 },
            { ...defaultOptions }, true));
        expect(trendCtx.arc).toHaveBeenCalledTimes(4);

        const channelCtx = render(new ChannelPaneRenderer(
            { x: 10, y: 10 }, { x: 90, y: 30 }, { x: 10, y: 50 },
            { ...defaultOptions, fillEnabled: false } as any, true));
        // 5 个圆环（p1/p2/平行边两端/p3）× 3 arc
        expect(channelCtx.arc).toHaveBeenCalledTimes(10);
        // 2 条边中点方形手柄
        expect(channelCtx.rect).toHaveBeenCalledTimes(2);
    });

    it('矩形边中点拖动：只移动该边对应坐标 ✓', () => {
        const box = new Box(
            { time: 60 as any, logical: 0 as any, price: 10 },
            { time: 120 as any, logical: 2 as any, price: 20 });
        box.attached({
            chart: { applyOptions: () => undefined } as any,
            series: {
                subscribeDataChanged: () => undefined,
                dataByIndex: (i: number) => ({ time: 60 + i * 60 }),
            } as any,
            requestUpdate: () => undefined,
        });
        const view = (box as any)._paneViews[0];
        view._p1 = { x: 0, y: 200 };
        view._p2 = { x: 200, y: 100 };
        // 顶边中点 (100, 100) → top edge ✓
        (box as any)._latestHoverPoint = { x: 100, y: 100 };
        (box as any)._onMouseDown();
        expect((box as any)._boxEdge).toBe('top');
        (box as any)._onDrag({ logical: 0, price: 5 });
        expect(box.p1.price).toBe(10);
        expect(box.p2.price).toBe(25);
        // 左边中点 (0, 150) → left edge ✓
        (box as any)._boxEdge = null;
        (box as any)._latestHoverPoint = { x: 0, y: 150 };
        (box as any)._onMouseDown();
        expect((box as any)._boxEdge).toBe('left');
        (box as any)._onDrag({ logical: 1, price: 0 });
        expect(box.p1.logical).toBe(1);
        expect(box.p2.logical).toBe(2);
    });
});

describe('B7 通道边中点拖动 / 悬停光标 ✓', () => {
    beforeEach(() => installDom());

    it('拖平行边中点调整宽度，拖基准边中点整体平移 ✓', async () => {
        const { ParallelChannel } = await import('../src/channel/channel');
        const channel = new ParallelChannel(
            { time: 60 as any, logical: 0 as any, price: 100 },
            { time: 120 as any, logical: 2 as any, price: 110 },
            { time: 60 as any, logical: 0 as any, price: 120 });
        channel.attached({
            chart: { applyOptions: () => undefined } as any,
            series: {
                subscribeDataChanged: () => undefined,
                dataByIndex: (i: number) => ({ time: 60 + i * 60 }),
            } as any,
            requestUpdate: () => undefined,
        });
        const view = (channel as any)._paneViews[0];
        view._p1 = { x: 0, y: 200 };
        view._p2 = { x: 200, y: 160 };
        view._p3 = { x: 0, y: 120 };
        // 基准线中点 (100,180)；平行边中点: slope=-0.2, q1y=120, q2y=80,
        // 中点 (100,100) ✓
        const cursor = channel._hoverCursorAt({
            point: { x: 100, y: 100 },
        } as any);
        expect(cursor).toBe('ns-resize');
        (channel as any)._latestHoverPoint = { x: 100, y: 100 };
        (channel as any)._onMouseDown();
        expect((channel as any)._edgeMode).toBe('parallel');
        const p3Before = channel.p3.price;
        (channel as any)._onDrag({ logical: 0, price: 5 });
        expect(channel.p3.price).toBe(p3Before + 5);
        expect(channel.p1.price).toBe(100);
        // 基准边中点整体平移 ✓
        (channel as any)._edgeMode = null;
        (channel as any)._state = 0;
        view._p1 = { x: 0, y: 200 };
        view._p2 = { x: 200, y: 160 };
        view._p3 = { x: 0, y: 120 };
        (channel as any)._latestHoverPoint = { x: 100, y: 180 };
        (channel as any)._onMouseDown();
        expect((channel as any)._edgeMode).toBe('base');
        (channel as any)._onDrag({ logical: 1, price: 5 });
        expect(channel.p1.price).toBe(105);
        expect(channel.p2.price).toBe(115);
        expect(channel.p3.price).toBe(p3Before + 10);
    });
});
