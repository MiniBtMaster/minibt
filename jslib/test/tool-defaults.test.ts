/** P7 每工具默认样式 / 参数 ✓ */
import { beforeEach, describe, expect, it } from 'vitest';
import { clickStyleBarMenu, styleBarMenuLabels } from './stylebar-menu';
import { StubElement, installDom } from './dom';
import { ToolBox } from '../src/general/toolbox';
import { Drawing } from '../src/drawing/drawing';
import { TrendLine } from '../src/trend-line/trend-line';
import { Box } from '../src/box/box';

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
    return { box, source };
}

describe('每工具默认样式 / 参数 options API ✓', () => {
    it('保存 / 合并 / 全局兜底 / 替换 / 清除 ✓', async () => {
        installDom();
        const opts = await import('../src/drawing/options');
        const beforeGlobal = opts.getDrawingDefaults();
        try {
            opts.clearToolDrawingDefaults();
            opts.saveDrawingDefaults({
                lineColor: '#111111', lineStyle: 2 as any, width: 3,
            });
            opts.saveToolDrawingDefaults('TrendLine', {
                lineColor: '#ff0000', width: 7, levels: [0, 0.5, 1],
            });
            expect(opts.getToolDrawingDefaults('TrendLine')).toMatchObject({
                lineColor: '#ff0000', width: 7,
                levels: [0, 0.5, 1],
            });
            // 全局兜底 + 工具覆盖 ✓
            const merged = opts.getDrawingDefaultsFor('TrendLine');
            expect(merged.lineColor).toBe('#ff0000');
            expect(merged.lineStyle).toBe(2);
            expect(merged.width).toBe(7);
            expect(merged.levels).toEqual([0, 0.5, 1]);
            // 未单独设置的工具有全局兜底 ✓
            expect(opts.getDrawingDefaultsFor('Box').lineColor).toBe('#111111');
            // 合并保存不会丢已有字段 ✓
            opts.saveToolDrawingDefaults('TrendLine', { width: 9 });
            expect(opts.getToolDrawingDefaults('TrendLine').lineColor)
                .toBe('#ff0000');
            expect(opts.getToolDrawingDefaults('TrendLine').width).toBe(9);
            // 文本不进入默认值 ✓
            opts.saveToolDrawingDefaults('TextDrawing', {
                text: '临时文字', fontSize: 16,
            });
            expect(opts.getToolDrawingDefaults('TextDrawing').text)
                .toBeUndefined();
            expect(opts.getToolDrawingDefaults('TextDrawing').fontSize)
                .toBe(16);
            // 替换 map ✓
            opts.replaceToolDrawingDefaults({
                Box: { lineColor: '#00ff00', width: 5 },
            });
            expect(opts.getToolDrawingDefaults('TrendLine')).toEqual({});
            expect(opts.getToolDrawingDefaults('Box')).toMatchObject({
                lineColor: '#00ff00', width: 5,
            });
            expect(opts.getAllToolDrawingDefaults()).toHaveProperty('Box');
            opts.clearToolDrawingDefaults('Box');
            expect(opts.getToolDrawingDefaults('Box')).toEqual({});
        } finally {
            opts.clearToolDrawingDefaults();
            opts.saveDrawingDefaults(beforeGlobal);
        }
    });
});

describe('新建画线自动应用每工具默认值 ✓', () => {
    beforeEach(() => {
        installDom();
        (globalThis as any).window.handlerInFocus = 'tb';
        (globalThis as any).window.setCursor = () => undefined;
    });

    it('TrendLine 使用自己的默认样式；显式 options 优先于每工具默认 ✓', async () => {
        const opts = await import('../src/drawing/options');
        const beforeGlobal = opts.getDrawingDefaults();
        try {
            opts.clearToolDrawingDefaults();
            opts.saveToolDrawingDefaults('TrendLine', {
                lineColor: '#ff0000', width: 7,
            });
            opts.saveToolDrawingDefaults('Box', {
                lineColor: '#00ff00', width: 5,
            });
            const { box } = makeBox();
            const dt = (box as any)._drawingTool;
            dt.beginDrawing(TrendLine);
            dt._onClick({ paneIndex: 0, point: { x: 0, y: 390 },
                logical: 0, time: 60 });
            dt._onClick({ paneIndex: 0, point: { x: 20, y: 380 },
                logical: 2, time: 120 });
            expect(box.drawingCount()).toBe(1);
            const trend = box['_drawingTool'].drawings[0];
            expect(trend._options.lineColor).toBe('#ff0000');
            expect(trend._options.width).toBe(7);
            // 显式传入颜色优先，其他仍继承每工具默认 ✓
            const { box: box2 } = makeBox();
            const dt2 = (box2 as any)._drawingTool;
            dt2.beginDrawing(TrendLine, { lineColor: '#0000ff' });
            dt2._onClick({ paneIndex: 0, point: { x: 0, y: 390 },
                logical: 0, time: 60 });
            dt2._onClick({ paneIndex: 0, point: { x: 20, y: 380 },
                logical: 2, time: 120 });
            const explicit = box2['_drawingTool'].drawings[0];
            expect(explicit._options.lineColor).toBe('#0000ff');
            expect(explicit._options.width).toBe(7);
            // 另一个工具用自己的默认 ✓
            const { box: box3 } = makeBox();
            const dt3 = (box3 as any)._drawingTool;
            dt3.beginDrawing(Box);
            dt3._onClick({ paneIndex: 0, point: { x: 0, y: 390 },
                logical: 0, time: 60 });
            dt3._onClick({ paneIndex: 0, point: { x: 20, y: 380 },
                logical: 2, time: 120 });
            const boxDrawing = box3['_drawingTool'].drawings[0];
            expect(boxDrawing._options.lineColor).toBe('#00ff00');
            expect(boxDrawing._options.width).toBe(5);
        } finally {
            opts.clearToolDrawingDefaults();
            opts.saveDrawingDefaults(beforeGlobal);
        }
    });

    it('样式条「默认」保存当前工具快照并通知宿主 ✓', async () => {
        const opts = await import('../src/drawing/options');
        const beforeGlobal = opts.getDrawingDefaults();
        try {
            opts.clearToolDrawingDefaults();
            const { box, source } = makeBox();
            const toolMaps: Array<Record<string, any>> = [];
            const globalDefaults: any[] = [];
            box.onDrawingToolDefaults = (value: any) => toolMaps.push(value);
            box.onDrawingDefaults = (value: any) => globalDefaults.push(value);
            expect(box.addHorizontalLine(88)).toBe(true);
            const drawing = box['_drawingTool'].drawings[0];
            drawing.applyOptions({
                lineColor: '#ff8800', lineStyle: 2 as any, width: 5,
            });
            (Drawing as any).hoveredObject = drawing;
            source.wrapper.dispatch('pointerdown', { button: 0 });
            const bar = (globalThis as any).document.body
                .querySelector('.drawing-style-bar');
            expect(clickStyleBarMenu(box, '默认')).toBe(true);
            expect(globalDefaults[0]).toEqual({
                lineColor: '#ff8800', lineStyle: 2, width: 5,
            });
            expect(toolMaps).toHaveLength(1);
            expect(toolMaps[0].HorizontalLine).toMatchObject({
                lineColor: '#ff8800', lineStyle: 2, width: 5,
            });
            expect(opts.getToolDrawingDefaults('HorizontalLine').width).toBe(5);
        } finally {
            opts.clearToolDrawingDefaults();
            opts.saveDrawingDefaults(beforeGlobal);
        }
    });
});
