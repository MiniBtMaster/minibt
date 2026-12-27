/** 画线三期：注解画笔 / 每工具设置 / 布局持久同步 ✓ */
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { clickStyleBarMenu, styleBarMenuLabels } from './stylebar-menu';
import { StubElement, installDom } from './dom';
import { ToolBox } from '../src/general/toolbox';
import { Drawing } from '../src/drawing/drawing';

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
            { time: 120, open: 2, high: 4, low: 2, close: 3 },
            { time: 180, open: 3, high: 5, low: 3, close: 4 },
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

function hover(_box: any, source: any, drawing: any): void {
    (Drawing as any).hoveredObject = drawing;
    source.wrapper.dispatch('pointerdown', { button: 0 });
}

describe('注解类画笔工具 Text / Note / Callout / Comment / PriceLabel ✓', () => {
    beforeEach(() => {
        installDom();
        (globalThis as any).window.handlerInFocus = 'tb';
        (globalThis as any).window.setCursor = () => undefined;
    });

    it('注册表 / 构建器 / 可编辑文本类型齐全 ✓', async () => {
        const registry = await import('../src/drawing/tool-registry');
        const settings = await import('../src/drawing/tool-settings');
        const ids = registry.DRAWING_TOOLS.map((item) => item.id);
        for (const id of ['text', 'note', 'callout', 'comment',
            'price_label']) {
            expect(ids).toContain(id);
        }
        const points = [
            { time: 60, logical: 0, price: 10 },
            { time: 120, logical: 1, price: 12 },
        ];
        for (const [type, build] of Object.entries(registry.DRAWING_BUILDERS)) {
            const drawing = build(points, {});
            expect(drawing, type).toBeTruthy();
        }
        expect(registry.DRAWING_BUILDERS.TextDrawing(points, {})._type)
            .toBe('TextDrawing');
        expect(registry.DRAWING_BUILDERS.CalloutDrawing(points, {})._type)
            .toBe('CalloutDrawing');
        expect(settings.isEditableTextType('TextDrawing')).toBe(true);
        expect(settings.isEditableTextType('AnchoredText')).toBe(true);
        expect(settings.isEditableTextType('TrendLine')).toBe(false);
    });

    it('样式条「文字」与双击画线都能编辑注解文本 ✓', async () => {
        const { box, source } = makeBox();
        box.addDrawingData({
            type: 'TextDrawing',
            points: [{ time: 60, logical: 0, price: 10 }],
            options: { text: '旧文本' },
        });
        const drawing = box['_drawingTool'].drawings[0];
        hover(box, source, drawing);
        const bar = (globalThis as any).document.body
            .querySelector('.drawing-style-bar');
        const textBtn = bar.querySelector('.drawing-style-text');
        expect(textBtn.style.display).toBe('');
        textBtn.click();
        let editor = (globalThis as any).document.body
            .querySelector('.drawing-text-editor');
        expect(editor).toBeTruthy();
        editor.value = '新文本';
        editor.dispatch('keydown', { key: 'Enter', shiftKey: false });
        expect(drawing._options.text).toBe('新文本');
        // 双击再次编辑 ✓
        source.wrapper.dispatch('dblclick', {});
        editor = (globalThis as any).document.body
            .querySelector('.drawing-text-editor');
        expect(editor).toBeTruthy();
        editor.value = '双击修改';
        editor.dispatch('keydown', { key: 'Enter', shiftKey: false });
        expect(drawing._options.text).toBe('双击修改');
        // Note / Callout / Price label 都能创建 ✓
        for (const type of ['NoteDrawing', 'CommentDrawing',
            'PriceLabelDrawing']) {
            expect(box.addDrawingData({
                type,
                points: [{ time: 120, logical: 1, price: 12 }],
                options: { text: type },
            })).toBe(true);
        }
        expect(box.drawingCount()).toBe(4);
    });
});

describe('每工具设置面板（Talyx settings）✓', () => {
    beforeEach(() => {
        installDom();
        (globalThis as any).window.handlerInFocus = 'tb';
        (globalThis as any).window.setCursor = () => undefined;
    });

    it('设置字段与解析：Fib / Gann / Regression / VolumeProfile / Position / Text ✓', async () => {
        const settings = await import('../src/drawing/tool-settings');
        const fib = settings.toolSettingFields('FibonacciRetracement', {});
        expect(fib.map((f) => f.key)).toEqual(expect.arrayContaining([
            'levels', 'showLabels', 'fillBackground',
        ]));
        expect(settings.toolSettingPatch('FibonacciRetracement', {
            levels: '0, 0.5, 1, 1.618', showLabels: false,
        })).toEqual({ levels: [0, 0.5, 1, 1.618], showLabels: false });
        expect(settings.toolSettingFields('GannFan', {})
            .map((f) => f.key)).toContain('ratios');
        const reg = settings.toolSettingPatch('RegressionTrend', {
            source: 'hlc3', upperDeviation: '3', lowerEnabled: false,
        });
        expect(reg).toEqual({ source: 'hlc3', upperDeviation: 3,
            lowerEnabled: false });
        const vp = settings.toolSettingFields('VolumeProfile', {});
        expect(vp.map((f) => f.key)).toEqual(expect.arrayContaining([
            'bins', 'valueAreaPercent', 'opacity', 'upVolumeColor',
            'downVolumeColor', 'pocColor',
        ]));
        expect(settings.toolSettingPatch('VolumeProfile', {
            bins: 40, valueAreaPercent: 68, opacity: 0.5,
        })).toEqual({ bins: 40, valueAreaPercent: 68, opacity: 0.5 });
        const pos = settings.toolSettingFields('LongPosition', {});
        expect(pos.map((f) => f.key)).toEqual(expect.arrayContaining([
            'accountSize', 'lotSize', 'riskPercent', 'showStatistics',
        ]));
        const text = settings.toolSettingFields('TextDrawing', {});
        expect(text.map((f) => f.key)).toEqual(expect.arrayContaining([
            'text', 'textColor', 'backgroundColor', 'fontSize',
            'fontWeight', 'fontStyle',
        ]));
        // 回归计算支持数据源选择 ✓
        const tools = await import('../src/shapes/extra-tools');
        const bars = Array.from({ length: 8 }, (_, i) => ({
            time: i + 1, open: 10, high: 20, low: 0, close: 10,
            volume: 1,
        }));
        const close = tools.buildRegressionChannel(bars, 0, 7, 'close')!;
        const hlc3 = tools.buildRegressionChannel(bars, 0, 7, 'hlc3')!;
        expect(close.slope).toBeCloseTo(0);
        expect(hlc3.slope).toBeCloseTo(0);
        expect(tools.regressionSourceValue(bars[0], 'hl2')).toBe(10);
        expect(tools.regressionSourceValue(bars[0], 'ohlc4')).toBe(10);
    });

    it('样式条「设置」弹窗修改 Fib 级别并落盘 ✓', async () => {
        const { box, source } = makeBox();
        box.addDrawingData({
            type: 'FibonacciRetracement',
            points: [
                { time: 60, logical: 0, price: 10 },
                { time: 180, logical: 2, price: 20 },
            ],
            options: {},
        });
        const drawing = box['_drawingTool'].drawings[0];
        hover(box, source, drawing);
        const bar = (globalThis as any).document.body
            .querySelector('.drawing-style-bar');
        expect(styleBarMenuLabels(box)).toContain('设置');
        expect(clickStyleBarMenu(box, '设置')).toBe(true);
        const popup = (globalThis as any).document.body
            .querySelector('.drawing-settings-popup');
        expect(popup).toBeTruthy();
        const rows = popup.querySelectorAll('.drawing-settings-row');
        const levelsRow = rows.find((row: any) =>
            row.textContent.includes('级别'))!;
        const input = levelsRow.querySelector('.drawing-settings-input');
        input.value = '0, 0.5, 1, 1.618';
        input.dispatch('change', {});
        expect(drawing._options.levels).toEqual([0, 0.5, 1, 1.618]);
        const labelRow = rows.find((row: any) =>
            row.textContent.includes('显示级别标签'))!;
        const checkbox = labelRow.querySelector('.drawing-settings-input');
        checkbox.checked = false;
        checkbox.dispatch('change', {});
        expect(drawing._options.showLabels).toBe(false);
        // 修改回归趋势数据源 ✓
        const { box: box2, source: source2 } = makeBox();
        box2.addDrawingData({
            type: 'RegressionTrend',
            points: [
                { time: 60, logical: 0, price: 10 },
                { time: 180, logical: 2, price: 20 },
            ],
            options: {},
        });
        const reg = box2['_drawingTool'].drawings[0];
        hover(box2, source2, reg);
        expect(clickStyleBarMenu(box2, '设置')).toBe(true);
        const popup2 = (box2 as any).settingsPopup;
        const sourceRow = popup2.querySelectorAll('.drawing-settings-row')
            .find((row: any) => row.textContent.includes('数据源'))!;
        const select = sourceRow.querySelector('.drawing-settings-input');
        select.value = 'hlc3';
        select.dispatch('change', {});
        expect(reg._options.source).toBe('hlc3');
    });
});

describe('布局级持久画线同步 ✓', () => {
    beforeEach(() => {
        installDom();
        (globalThis as any).window.handlerInFocus = 'tb';
        (globalThis as any).window.setCursor = () => undefined;
    });

    it('开启布局同步后新画线带 sync:layout 和稳定 id ✓', async () => {
        const { box } = makeBox();
        box.setLayoutSync(true);
        const dt = (box as any)._drawingTool;
        const { TrendLine } = await import('../src/trend-line/trend-line');
        dt.beginDrawing(TrendLine);
        dt._onClick({ paneIndex: 0, point: { x: 0, y: 390 },
            time: 60, logical: 0 });
        dt._onClick({ paneIndex: 0, point: { x: 20, y: 380 },
            time: 120, logical: 2 });
        expect(box.drawingCount()).toBe(1);
        const drawing = box['_drawingTool'].drawings[0];
        expect((drawing as any)._sync).toBe('layout');
        expect((drawing as any)._id).toBeTruthy();
        const data = box.drawingDataArray()[0];
        expect(data.sync).toBe('layout');
        expect(data.id).toBeTruthy();
    });

    it('markAll / applyLayoutSyncSet：合并、更新、移除且幂等 ✓', async () => {
        const { box: target } = makeBox();
        const points = [
            { time: 60, logical: 0, price: 10 },
            { time: 120, logical: 1, price: 12 },
        ];
        expect(target.applyLayoutSyncSet([{
            id: 'dw-1', type: 'TrendLine', points, options: {},
            sync: 'layout',
        }])).toBe(true);
        expect(target.drawingCount()).toBe(1);
        expect((target['_drawingTool'].drawings[0] as any)._id).toBe('dw-1');
        // 重复推送幂等 ✓
        expect(target.applyLayoutSyncSet([{
            id: 'dw-1', type: 'TrendLine', points, options: {},
            sync: 'layout',
        }])).toBe(false);
        expect(target.drawingCount()).toBe(1);
        // 内容变化 → 更新同一条，不重复增加 ✓
        expect(target.applyLayoutSyncSet([{
            id: 'dw-1', type: 'TrendLine',
            points: points.map((p) => ({ ...p, price: p.price + 5 })),
            options: { lineColor: '#ff0000' }, sync: 'layout',
        }])).toBe(true);
        expect(target.drawingCount()).toBe(1);
        expect(target['_drawingTool'].drawings[0]._options.lineColor)
            .toBe('#ff0000');
        expect((target['_drawingTool'].drawings[0].points[0] as any).price)
            .toBe(15);
        // 源端移除 → 目标同步移除 ✓
        expect(target.applyLayoutSyncSet([])).toBe(true);
        expect(target.drawingCount()).toBe(0);
    });

    it('共享页方法：布局同步只复制到其它键，标记已有 / 停止同步 ✓', async () => {
        const shared = await import('../src/desk/chart-page-shared');
        (globalThis as any).window.localStorage.clear();
        const calls: Array<Array<Record<string, any>>> = [];
        const other = {
            applyLayoutSyncSet: (items: Array<Record<string, any>>) => {
                calls.push(items);
                return true;
            },
        };
        const same = { applyLayoutSyncSet: vi.fn() };
        const fake: any = {
            cells: [
                { toolBox: same },
                { toolBox: other },
            ],
            _drawingKey: (index: number) => (index === 0 ? 'A|60' : 'B|60'),
            _layoutSyncing: false,
            _drawingKeyOfActive: 'A|60',
        };
        for (const [key, fn] of Object.entries(
            shared.chartPageSharedMethods)) {
            (fake as any)[key] = fn;
        }
        expect(fake._layoutSyncOn()).toBe(false);
        fake._applyLayoutSync(true);
        expect(fake._layoutSyncOn()).toBe(true);
        expect(fake._toggleLayoutSync).toBeTruthy();
        fake._syncLayoutDrawings('A|60', [
            { id: 'x1', type: 'TrendLine', points: [], options: {},
                sync: 'layout' },
            { id: 'x2', type: 'Box', points: [], options: {} },
        ]);
        expect(same.applyLayoutSyncSet).not.toHaveBeenCalled();
        expect(calls).toHaveLength(1);
        expect(calls[0]).toHaveLength(1);
        expect(calls[0][0].id).toBe('x1');
        // 关闭开关后恢复 false ✓
        fake._applyLayoutSync(false);
        expect(fake._layoutSyncOn()).toBe(false);
        expect(fake.railSyncButton).toBeUndefined();
    });
});

