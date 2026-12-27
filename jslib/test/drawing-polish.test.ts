/** 画线打磨：默认样式设置页 / 复制粘贴 / 跨格跨窗口同步 / 笔压可变宽度 ✓ */
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { clickStyleBarMenu, styleBarMenuLabels } from './stylebar-menu';
import { StubElement, installDom } from './dom';
import { ToolBox } from '../src/general/toolbox';

function makeBox() {
    const series = {
        primitives: [] as unknown[],
        attachPrimitive(p: any) {
            this.primitives.push(p);
            p.attached?.({ chart: {}, series: this,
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
        data: () => [
            { time: 60, open: 1, high: 2, low: 1, close: 2 },
            { time: 120, open: 2, high: 3, low: 2, close: 3 },
        ],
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

describe('画线默认样式设置页入口', () => {
    it('设置页展示颜色 / 线型 / 线宽并回写 drawing_defaults ✓', async () => {
        installDom();
        const { SettingsPage, drawingDefaultsOf } =
            await import('../src/desk/settings-page');
        const panel = await import('../src/desk/settings-chart-panel');
        expect(drawingDefaultsOf({ lineColor: 'bad', lineStyle: 99,
            width: 99 })).toEqual({
            lineColor: '#1E80F0', lineStyle: 4, width: 12,
        });
        const picked: Array<[string, unknown]> = [];
        const page = new SettingsPage({
            theme: 'dark',
            values: {
                drawing_defaults: {
                    lineColor: '#112233', lineStyle: 2, width: 7,
                },
            },
            onSetting: (key, value) => picked.push([key, value]),
            onCommand: () => undefined,
        });
        (page as any)._chartRenderers = {
            chartConfig: panel.renderChartConfig,
            chartColors: panel.renderChartColors,
        };
        page.show('chart-config');
        const body = (page as any).body as StubElement;
        const rows = body.querySelectorAll('.desk-settings-row');
        const widthRow = rows.find((row) =>
            row.textContent.includes('默认线宽'));
        expect(widthRow).toBeTruthy();
        const widthSelect = widthRow!.querySelectorAll(
            '.desk-settings-select')[0];
        widthSelect.value = '9';
        widthSelect.dispatch('change', {});
        expect(picked[picked.length - 1]).toEqual(['drawing_defaults', {
            lineColor: '#112233', lineStyle: 2, width: 9,
        }]);
        const colorRow = rows.find((row) =>
            row.textContent.includes('默认画线颜色'));
        const custom = colorRow!.querySelectorAll(
            '.desk-settings-input')[0];
        custom.value = '#445566';
        custom.dispatch('input', {});
        expect((picked[picked.length - 1][1] as any).lineColor)
            .toBe('#445566');
        const styleRow = rows.find((row) =>
            row.textContent.includes('默认线型'));
        const styleSelect = styleRow!.querySelectorAll(
            '.desk-settings-select')[0];
        styleSelect.value = '3';
        styleSelect.dispatch('change', {});
        expect((picked[picked.length - 1][1] as any).lineStyle).toBe(3);
    });

    it('设置拿到的默认样式能作用到新建画线 ✓', async () => {
        installDom();
        const options = await import('../src/drawing/options');
        const before = options.getDrawingDefaults();
        try {
            options.saveDrawingDefaults({
                lineColor: '#abcdef', lineStyle: 2 as any, width: 6,
            });
            const { box } = makeBox();
            const dt = (box as any)._drawingTool;
            const { TrendLine } = await import('../src/trend-line/trend-line');
            dt.beginDrawing(TrendLine);
            expect(dt._options.lineColor).toBe('#abcdef');
            expect(dt._options.lineStyle).toBe(2);
            expect(dt._options.width).toBe(6);
        } finally {
            options.saveDrawingDefaults(before);
        }
    });
});

describe('画线批量复制 / 粘贴', () => {
    beforeEach(() => {
        installDom();
        (globalThis as any).window.handlerInFocus = 'tb';
        (globalThis as any).window.setCursor = () => undefined;
    });

    it('多选复制后粘贴到另一个工具箱，粘贴有偏移且保留样式 ✓', async () => {
        const { box, source } = makeBox();
        expect(box.addHorizontalLine(100)).toBe(true);
        expect(box.addHorizontalLine(200)).toBe(true);
        const drawings = box['_drawingTool'].drawings;
        const { Drawing } = await import('../src/drawing/drawing');
        (Drawing as any).hoveredObject = drawings[0];
        source.wrapper.dispatch('pointerdown', {
            shiftKey: true, preventDefault() {}, stopPropagation() {},
        });
        (Drawing as any).hoveredObject = drawings[1];
        source.wrapper.dispatch('pointerdown', {
            shiftKey: true, preventDefault() {}, stopPropagation() {},
        });
        const bar = (globalThis as any).document.body
            .querySelector('.drawing-style-bar');
        const copy = bar.querySelector('.drawing-style-copy');
        expect(copy).toBeTruthy();
        copy!.click();
        expect(bar.querySelector('.drawing-style-count')!.textContent)
            .toContain('已复制 2');
        const copied = await import('../src/drawing/drawing-clipboard');
        expect(copied.readDrawingClipboard()).toHaveLength(2);

        const { box: target } = makeBox();
        const paste = bar.querySelector('.drawing-style-paste');
        expect(paste).toBeTruthy();
        expect(target.pasteClipboard()).toBe(2);
        expect(target.drawingCount()).toBe(2);
        const prices = target['_drawingTool'].drawings
            .map((item: any) => item.points[0].price).sort((a: number, b: number) =>
                a - b);
        expect(prices[0]).toBeCloseTo(100.08);
        expect(prices[1]).toBeCloseTo(200.16);
        // 再次粘贴继续递增偏移，避免重叠 ✓
        expect(target.pasteClipboard()).toBe(2);
        expect(target.drawingCount()).toBe(4);
        // 键盘 Ctrl+C / Ctrl+V 走同一套逻辑 ✓
        let prevented = false;
        (box as any)._onDocumentKey({
            metaKey: true, ctrlKey: false, altKey: false, shiftKey: false,
            code: 'KeyC', target: { tagName: 'DIV' },
            preventDefault: () => { prevented = true; },
        });
        expect(prevented).toBe(true);
        const { box: target2 } = makeBox();
        let pastedPrevented = false;
        (target2 as any)._onDocumentKey({
            metaKey: false, ctrlKey: true, altKey: false, shiftKey: false,
            code: 'KeyV', target: { tagName: 'DIV' },
            preventDefault: () => { pastedPrevented = true; },
        });
        expect(pastedPrevented).toBe(true);
        expect(target2.drawingCount()).toBe(2);
    });

    it('跨窗口粘贴：剪贴板通过 localStorage 读取 ✓', async () => {
        const { box } = makeBox();
        expect(box.addHorizontalLine(55)).toBe(true);
        const drawing = box['_drawingTool'].drawings[0];
        const { Drawing } = await import('../src/drawing/drawing');
        (Drawing as any).hoveredObject = drawing;
        const { copyDrawingClipboard } = await import(
            '../src/drawing/drawing-clipboard');
        expect(copyDrawingClipboard([box.drawingDataOf(drawing)])).toBe(1);
        const raw = (globalThis as any).window.localStorage.getItem(
            'minibt.desk.chart.drawingClipboard');
        expect(raw).toContain('HorizontalLine');
        const { box: other } = makeBox();
        expect(other.pasteClipboard()).toBe(1);
        expect(other.drawingCount()).toBe(1);
    });
});

describe('自由手绘笔压可变宽度', () => {
    beforeEach(() => {
        installDom();
        (globalThis as any).window.handlerInFocus = 'tb';
        (globalThis as any).window.setCursor = () => undefined;
    });

    it('触控笔 pressure 写入点数据，宽度随笔压变化 ✓', async () => {
        const tools = await import('../src/shapes/extra-tools');
        expect(tools.pressureScaledWidth(10, 0.5)).toBeCloseTo(10);
        expect(tools.pressureScaledWidth(10, 1))
            .toBeGreaterThan(tools.pressureScaledWidth(10, 0.2));
        const ribbon = tools.buildPressureRibbon([
            { x: 0, y: 0, pressure: 0.2 },
            { x: 10, y: 0, pressure: 0.9 },
            { x: 20, y: 0, pressure: 0.5 },
        ], 10);
        expect(ribbon).toBeTruthy();
        expect(ribbon!.radii[1]).toBeGreaterThan(ribbon!.radii[0]);
        expect(ribbon!.radii[0]).toBeGreaterThan(0);

        const { box, source } = makeBox();
        const dt = (box as any)._drawingTool;
        dt.beginDrawing(tools.BrushDrawing);
        source.wrapper.dispatch('pointerdown', {
            button: 0, clientX: 10, clientY: 100,
            pointerType: 'pen', pressure: 0.9, preventDefault() {},
        });
        source.wrapper.dispatch('pointermove', {
            clientX: 30, clientY: 100,
            pointerType: 'pen', pressure: 0.2,
        });
        source.wrapper.dispatch('pointermove', {
            clientX: 50, clientY: 100,
            pointerType: 'pen', pressure: 0.7,
        });
        (dt as any)._freehandUpHandler();
        expect(box.drawingCount()).toBe(1);
        const drawing = box['_drawingTool'].drawings[0];
        expect(drawing._type).toBe('Brush');
        expect(drawing.points.length).toBeGreaterThanOrEqual(3);
        expect((drawing.points[0] as any).pressure).toBeCloseTo(0.9);
        expect((drawing.points[drawing.points.length - 1] as any).pressure)
            .toBeCloseTo(0.7);
        expect(tools.hasVariablePressure(drawing.points)).toBe(true);
        // 鼠标默认 0.5，不触发粗细抖动 ✓
        const { box: mouseBox, source: mouseSource } = makeBox();
        const mouseDt = (mouseBox as any)._drawingTool;
        mouseDt.beginDrawing(tools.BrushDrawing);
        mouseSource.wrapper.dispatch('pointerdown', {
            button: 0, clientX: 10, clientY: 100,
            pointerType: 'mouse', pressure: 0.5, preventDefault() {},
        });
        mouseSource.wrapper.dispatch('pointermove', {
            clientX: 35, clientY: 100,
            pointerType: 'mouse', pressure: 0.5,
        });
        (mouseDt as any)._freehandUpHandler();
        const mouseDrawing = mouseBox['_drawingTool'].drawings[0];
        expect((mouseDrawing.points[0] as any).pressure).toBeCloseTo(0.5);
        expect(tools.hasVariablePressure(mouseDrawing.points)).toBe(false);
        // 几何共线的笔压变化也不能被抽稀丢掉 ✓
        const simplified = tools.simplifyStrokePoints([
            { x: 0, y: 0, pressure: 0.5 },
            { x: 5, y: 0, pressure: 0.2 },
            { x: 10, y: 0, pressure: 0.9 },
            { x: 15, y: 0, pressure: 0.5 },
        ], 0.5);
        expect(simplified.length).toBeGreaterThan(2);
    });
});

describe('样式条默认按钮同步设置', () => {
    beforeEach(() => {
        installDom();
        (globalThis as any).window.handlerInFocus = 'tb';
        (globalThis as any).window.setCursor = () => undefined;
    });

    it('点「默认」保存默认样式并通知宿主回写 drawing_defaults ✓', async () => {
        const options = await import('../src/drawing/options');
        const before = options.getDrawingDefaults();
        try {
            const { box, source } = makeBox();
            const sent: any[] = [];
            box.onDrawingDefaults = (value: any) => sent.push(value);
            expect(box.addHorizontalLine(88)).toBe(true);
            const drawing = box['_drawingTool'].drawings[0];
            drawing.applyOptions({ lineColor: '#ff8800', lineStyle: 2,
                width: 5 });
            const { Drawing } = await import('../src/drawing/drawing');
            (Drawing as any).hoveredObject = drawing;
            source.wrapper.dispatch('pointerdown', { button: 0 });
            const bar = (globalThis as any).document.body
                .querySelector('.drawing-style-bar');
            expect(clickStyleBarMenu(box, '默认')).toBe(true);
            expect(sent[0]).toEqual({
                lineColor: '#ff8800', lineStyle: 2, width: 5,
            });
            expect(options.getDrawingDefaults()).toEqual({
                lineColor: '#ff8800', lineStyle: 2, width: 5,
            });
        } finally {
            options.saveDrawingDefaults(before);
        }
    });
});

describe('跨页画线同步：保存回声不重载源格', () => {
    beforeEach(() => {
        installDom();
    });

    it('同键其它格自动更新，后端回声跳过源格 ✓', async () => {
        const { DrawingsSync } = await import('../src/desk/drawings-sync');
        const makeBox = () => ({
            div: { style: { display: '' } },
            items: [] as unknown[],
            cleared: 0,
            loadDrawings(items: unknown[]) { this.items = items; },
            clearDrawings() { this.items = []; this.cleared += 1; },
        });
        const sourceBox = makeBox();
        const otherBox = makeBox();
        const sourceHandler: any = { id: 'src-0', toolBox: sourceBox,
            createToolBox: () => undefined };
        const otherHandler: any = { id: 'src-1', toolBox: otherBox,
            createToolBox: () => undefined };
        const save = vi.fn();
        const sync = new DrawingsSync({
            cells: () => [
                { id: 'src-0', key: 'A|60', handler: sourceHandler },
                { id: 'src-1', key: 'A|60', handler: otherHandler },
            ],
            save,
            fallback: () => ({ id: 'src-0', key: 'A|60' }),
        });
        sync.refresh();
        const cb = (window as unknown as {
            callbackFunction: (message: string) => void;
        }).callbackFunction;
        const items = [{ type: 'TrendLine', points: [],
            options: { lineColor: '#ff0000' } }];
        cb(`save_drawingssrc-0_~_${JSON.stringify(items)}`);
        expect(save).toHaveBeenCalledTimes(1);
        expect(save).toHaveBeenCalledWith('A|60', items);
        // 源格画布已是最新 → 不 clear/load；同键其它格自动更新 ✓
        expect(sourceBox.cleared).toBe(0);
        expect(otherBox.cleared).toBe(1);
        expect(otherBox.items).toHaveLength(1);
        // 后端回声同样不重载源格 / 其它格 ✓
        sync.apply({ key: 'A|60', items });
        expect(sourceBox.cleared).toBe(0);
        expect(otherBox.cleared).toBe(1);
        // 外部窗口推来不同内容 → 两个格都更新 ✓
        sync.apply({ key: 'A|60', items: [{ type: 'Box' }] });
        expect(sourceBox.cleared).toBe(1);
        expect(sourceBox.items[0]).toMatchObject({ type: 'Box' });
    });
});
