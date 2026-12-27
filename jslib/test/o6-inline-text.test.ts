/** O6 文本 DOM 原地编辑（Enter 确认 / Shift+Enter 换行 / Esc 取消 / blur 确认）✓ */
import { beforeEach, describe, expect, it } from 'vitest';
import { StubElement, installDom } from './dom';
import { ToolBox } from '../src/general/toolbox';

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
        data: () => [{ time: 60, open: 1, high: 2, low: 1, close: 2 }],
        dataByIndex: () => ({ time: 60 }),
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
    return { box, source };
}

describe('O6 文本原地编辑 ✓', () => {
    beforeEach(() => {
        installDom();
        (globalThis as any).window.handlerInFocus = 'tb';
        (globalThis as any).window.setCursor = () => undefined;
    });

    it('Enter 提交多行文本，Esc 取消，blur 提交 ✓', () => {
        const { box } = makeBox();
        expect(box.addDrawingData({
            type: 'TextDrawing',
            points: [{ time: 60, logical: 0, price: 10 }],
            options: { text: '旧' },
        })).toBe(true);
        const drawing = box['_drawingTool'].drawings[0];
        const body = (globalThis as any).document.body;

        expect(box.editDrawingText(drawing)).toBe(true);
        let editor = body.querySelector('.drawing-text-editor');
        expect(editor).toBeTruthy();
        expect(editor.value).toBe('旧');
        editor.value = '第一行\n第二行';
        // Shift+Enter 不提交 ✓
        editor.dispatch('keydown', { key: 'Enter', shiftKey: true });
        expect(body.querySelector('.drawing-text-editor')).toBeTruthy();
        expect(drawing._options.text).toBe('旧');
        editor.dispatch('keydown', { key: 'Enter', shiftKey: false });
        expect(drawing._options.text).toBe('第一行\n第二行');
        expect(body.querySelector('.drawing-text-editor')).toBeNull();

        // Esc 取消，不落盘 ✓
        box.editDrawingText(drawing);
        editor = body.querySelector('.drawing-text-editor');
        editor.value = '取消内容';
        editor.dispatch('keydown', { key: 'Escape' });
        expect(drawing._options.text).toBe('第一行\n第二行');
        expect(body.querySelector('.drawing-text-editor')).toBeNull();

        // blur 提交 ✓
        box.editDrawingText(drawing);
        editor = body.querySelector('.drawing-text-editor');
        editor.value = '失焦提交';
        editor.dispatch('blur', {});
        expect(drawing._options.text).toBe('失焦提交');
        expect(body.querySelector('.drawing-text-editor')).toBeNull();

        // 非文本类画线不可编辑 ✓
        box.addDrawingData({
            type: 'HorizontalLine',
            points: [{ time: null, logical: 0, price: 10 }],
            options: {},
        });
        const line = box['_drawingTool'].drawings[1];
        expect(box.editDrawingText(line)).toBe(false);
    });
});

describe('A1 注解创建不再使用 prompt ✓', () => {
    beforeEach(() => {
        installDom();
        (globalThis as any).window.handlerInFocus = 'tb';
        (globalThis as any).window.setCursor = () => undefined;
    });

    it('选择文本工具直接带默认文字，画完进入原地编辑 ✓', async () => {
        const { box } = makeBox();
        const calls: string[] = [];
        (globalThis as any).window.prompt = (label: string) => {
            calls.push(label);
            return '不应调用';
        };
        const registry = await import('../src/drawing/tool-registry');
        const def = registry.DRAWING_TOOLS.find((item) => item.id === 'text')!;
        const state = (box as any).groupStates.find((group: any) =>
            group.defs.some((item: any) => item.id === 'text'));
        expect(state).toBeTruthy();
        (box as any)._selectGroupTool(state, def);
        expect(calls).toHaveLength(0);
        expect((box as any).activeOptions?.text).toBe('文本');
        const dt = (box as any)._drawingTool;
        dt._onClick({ paneIndex: 0, point: { x: 10, y: 100 },
            time: 60, logical: 0 });
        expect(calls).toHaveLength(0);
        expect(box.drawingCount()).toBe(1);
        const drawing = box['_drawingTool'].drawings[0];
        expect(drawing._options.text).toBe('文本');
        const body = (globalThis as any).document.body;
        const editor = body.querySelector('.drawing-text-editor');
        expect(editor).toBeTruthy();
        editor.value = '直接编辑';
        editor.dispatch('keydown', { key: 'Enter', shiftKey: false });
        expect(drawing._options.text).toBe('直接编辑');
    });
});
