/** P9 选择与编辑交互细节：每条画线独立 sync / 填充透明度 / 多行文本 / 手绘保护与缓存 ✓ */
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

function showBar(box: any, source: any, drawing: any): any {
    (Drawing as any).hoveredObject = drawing;
    source.wrapper.dispatch('pointerdown', { button: 0 });
    return (globalThis as any).document.body.querySelector('.drawing-style-bar');
}

describe('P9 每条画线独立 layout 同步开关 ✓', () => {
    beforeEach(() => {
        installDom();
        (globalThis as any).window.handlerInFocus = 'tb';
        (globalThis as any).window.setCursor = () => undefined;
    });

    it('样式条「同步」开启 / 停止单条画线 sync:layout ✓', async () => {
        const { box, source } = makeBox();
        expect(box.addHorizontalLine(77)).toBe(true);
        const drawing = box['_drawingTool'].drawings[0];
        const synced: any[] = [];
        box.onDrawingSync = (item: any) => synced.push(item);
        const bar = showBar(box, source, drawing);
        expect(bar.querySelector('.drawing-style-sync')).toBeFalsy();
        expect(clickStyleBarMenu(box, '同步')).toBe(true);
        expect((drawing as any)._sync).toBe('layout');
        expect(synced).toHaveLength(1);
        expect(box.drawingDataArray()[0].sync).toBe('layout');
        // 再点一次（菜单变为「已同步（点击取消）」）= 停止同步此画线 ✓
        expect(clickStyleBarMenu(box, '已同步')).toBe(true);
        expect((drawing as any)._sync).toBeUndefined();
        expect(synced).toHaveLength(1);
        expect(box.drawingCount()).toBe(1);
    });
});

describe('P9 填充透明度 / 多行文本 ✓', () => {
    beforeEach(() => {
        installDom();
        (globalThis as any).window.handlerInFocus = 'tb';
        (globalThis as any).window.setCursor = () => undefined;
    });

    it('带填充画线显示填充透明度滑块并落盘 fillOpacity ✓', () => {
        const { box, source } = makeBox();
        expect(box.addDrawingData({
            type: 'Box',
            points: [
                { time: 60, logical: 0, price: 10 },
                { time: 120, logical: 2, price: 12 },
            ],
            options: {},
        })).toBe(true);
        const drawing = box['_drawingTool'].drawings[0];
        const bar = showBar(box, source, drawing);
        const slider = bar.querySelector('.drawing-style-fill-opacity');
        expect(slider.style.display).toBe('');
        slider.value = '0.4';
        slider.dispatch('input', {});
        expect((drawing as any)._options.fillOpacity).toBeCloseTo(0.4);
        // 无填充画线隐藏滑块 ✓
        const { box: box2, source: source2 } = makeBox();
        box2.addHorizontalLine(12);
        const line = box2['_drawingTool'].drawings[0];
        showBar(box2, source2, line);
        const bar2 = (box2 as any).styleBar;
        expect(bar2.querySelector('.drawing-style-fill-opacity').style.display)
            .toBe('none');
    });

    it('文本设置支持多行（textarea）并保留换行 ✓', async () => {
        const settings = await import('../src/drawing/tool-settings');
        const fields = settings.toolSettingFields('TextDrawing', {});
        const textField = fields.find((field) => field.key === 'text')!;
        expect(textField.type).toBe('textarea');
        const patch = settings.toolSettingPatch('TextDrawing', {
            text: '第一行\n第二行',
        });
        expect(patch.text).toBe('第一行\n第二行');
    });
});

describe('P9 自由手绘保护与抽稀缓存 ✓', () => {
    beforeEach(() => {
        installDom();
        (globalThis as any).window.handlerInFocus = 'tb';
        (globalThis as any).window.setCursor = () => undefined;
    });

    it('最小 1.5px 采样步长 + 4096 点上限 ✓', async () => {
        const { BrushDrawing } = await import('../src/shapes/extra-tools');
        const { box, source } = makeBox();
        const dt = (box as any)._drawingTool;
        dt.beginDrawing(BrushDrawing);
        source.wrapper.dispatch('pointerdown', {
            button: 0, clientX: 10, clientY: 100,
            pointerType: 'pen', pressure: 0.6, preventDefault() {},
        });
        const drawing = dt._activeDrawing;
        const before = drawing.points.length;
        // 1px 移动 < 1.5px 步长 → 丢弃 ✓
        source.wrapper.dispatch('pointermove', {
            clientX: 11, clientY: 100, pointerType: 'pen', pressure: 0.6,
        });
        expect(drawing.points.length).toBe(before);
        // 5px 移动 → 采样 ✓
        source.wrapper.dispatch('pointermove', {
            clientX: 15, clientY: 100, pointerType: 'pen', pressure: 0.6,
        });
        expect(drawing.points.length).toBe(before + 1);
        // 达到 4096 点后不再追加 ✓
        drawing._points.length = 4096;
        source.wrapper.dispatch('pointermove', {
            clientX: 60, clientY: 100, pointerType: 'pen', pressure: 0.6,
        });
        expect(drawing._points.length).toBe(4096);
    });

    it('simplifyStroke 相同像素点集复用缓存 ✓', async () => {
        const { BrushDrawing } = await import('../src/shapes/extra-tools');
        const drawing = new BrushDrawing([
            { time: 60 as any, logical: 0 as any, price: 10 },
            { time: 120 as any, logical: 2 as any, price: 12 },
        ]);
        const points = Array.from({ length: 10 }, (_, i) => ({
            x: i * 2, y: i * 2, pressure: 0.5,
        }));
        const first = drawing.simplifyStroke(points, 1.35);
        const second = drawing.simplifyStroke(points, 1.35);
        expect(second).toBe(first);
        expect(first.length).toBeLessThan(points.length);
        // 端点变化 → 缓存失效 ✓
        const moved = points.map((p) => ({ ...p, x: p.x + 1 }));
        const third = drawing.simplifyStroke(moved, 1.35);
        expect(third).not.toBe(first);
    });
});
