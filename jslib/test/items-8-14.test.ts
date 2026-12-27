/** 画线补充 8-14：属性栏 / 多选变换 / 仓位一键 / 命中裁剪 / 文档回放 / 导入导出 / 条件预警 ✓ */
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { clickStyleBarMenu, styleBarMenuLabels } from './stylebar-menu';
import { StubElement, installDom } from './dom';
import { ToolBox } from '../src/general/toolbox';

function makeBox() {
    const bars: any[] = [
        { time: 60, open: 1, high: 2, low: 1, close: 2 },
        { time: 120, open: 2, high: 3, low: 2, close: 3 },
        { time: 180, open: 3, high: 4, low: 3, close: 4 },
        { time: 240, open: 4, high: 5, low: 4, close: 5 },
    ];
    const chart: any = {
        applyOptions: () => undefined,
        timeScale: () => ({
            logicalToCoordinate: (x: number) => x * 10,
            coordinateToLogical: (x: number) => x / 10,
            timeToCoordinate: (t: number) => (Number(t) - 60) / 60 * 10,
            options: () => ({ barSpacing: 10 }),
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

function addLine(box: ToolBox, l1: number, p1: number,
                   l2: number, p2: number, options: any = {}) {
    expect(box.addDrawingData({
        type: 'TrendLine',
        points: [
            { time: null, logical: l1, price: p1 },
            { time: null, logical: l2, price: p2 },
        ],
        options,
    })).toBe(true);
    return box['_drawingTool'].drawings[
        box['_drawingTool'].drawings.length - 1] as any;
}

describe('Item 8 选中画线属性栏 ✓', () => {
    beforeEach(() => {
        installDom();
        (globalThis as any).window.handlerInFocus = 'tb';
        (globalThis as any).window.setCursor = () => undefined;
    });

    it('单选显示锚点/ID/样式，多选显示混合态；面板随选择更新 ✓', () => {
        const { box } = makeBox();
        const a = addLine(box, 0, 10, 2, 12, {
            lineColor: '#ff0000', width: 3, name: '支撑',
        });
        const b = addLine(box, 4, 20, 6, 22, {
            lineColor: '#00ff00', width: 5,
        });
        box.loadDrawings([]); // no-op guard
        const selected = (box as any).selectedDrawings as Set<any>;
        selected.add(a);
        (box as any)._syncSelectionFlags();
        // 左键选中不再自动弹出属性面板，需点样式条「属性」打开 ✓
        expect((box as any).propsPanel).toBeFalsy();
        box.openPropsPanel();
        const single = box.selectionProperties();
        expect(single.count).toBe(1);
        expect(single.mixed).toBe(false);
        const rows = Object.fromEntries(single.rows.map((r) => [r.label, r.value]));
        expect(rows['ID']).toBeTruthy();
        expect(rows['名称']).toBe('支撑');
        expect(rows['颜色']).toBe('#ff0000');
        expect(rows['线宽']).toBe('3px');
        expect(rows['锚点']).toContain('L0.0');
        const panel = (box as any).propsPanel as HTMLElement;
        expect(panel).toBeTruthy();
        expect(panel.textContent).toContain('画线属性 · 已选 1 条');

        selected.add(b);
        (box as any)._syncSelectionFlags();
        const multi = box.selectionProperties();
        expect(multi.count).toBe(2);
        expect(multi.mixed).toBe(true);
        const mrows = Object.fromEntries(multi.rows.map((r) => [r.label, r.value]));
        expect(mrows['类型']).toBe('趋势线');
        expect(mrows['颜色']).toBe('混合');
        expect(mrows['线宽']).toBe('混合');
        expect(panel.textContent).toContain('已选 2 条');

        // 重命名 / 单条隐藏后刷新属性面板 ✓
        box.renameDrawing(0, '新名称');
        box.setDrawingVisible(1, false);
        expect(box.selectionProperties().rows.find((r) =>
            r.label === '名称')!.value).toBe('混合');
        expect(box.selectionProperties().rows.find((r) =>
            r.label === '当前可见数')!.value).toBe('1/2');
        selected.delete(b);
        (box as any)._syncSelectionFlags();
        const nameRow = panel.querySelectorAll('.drawing-props-row')
            .find((row: any) => row.dataset?.prop === 'name')!;
        expect(nameRow.querySelector('.drawing-props-input').value)
            .toBe('新名称');
        // 关闭面板按钮只收起面板，不丢当前选中 ✓
        panel.querySelector('.drawing-props-close')!.click();
        expect(single && box.selectionProperties().count).toBe(1);
        expect(panel.style.display).toBe('none');
        // 再次打开仍可编辑；清除选中会隐藏 / 关闭面板 ✓
        box.openPropsPanel();
        expect(panel.style.display).toBe('');
        box.clearSelection();
        expect((box as any).propsPanelOpen).toBe(false);
        expect(panel.style.display).toBe('none');
    });
});

describe('Item 9 多选变换增强 ✓', () => {
    beforeEach(() => {
        installDom();
        (globalThis as any).window.handlerInFocus = 'tb';
        (globalThis as any).window.setCursor = () => undefined;
    });

    it('整组缩放 / 旋转 / 网格复制，样式条提供按钮 ✓', () => {
        const { box } = makeBox();
        const a = addLine(box, 0, 10, 2, 12);
        const b = addLine(box, 4, 20, 6, 22);
        const selected = (box as any).selectedDrawings as Set<any>;
        selected.add(a); selected.add(b);
        (box as any)._syncSelectionFlags();
        expect(box.scaleSelected(2)).toBe(true);
        // 中心 (L3, P16) 不变，坐标相对中心放大 2 倍 ✓
        expect(a.points[0].logical).toBeCloseTo(-3, 5);
        expect(a.points[0].price).toBeCloseTo(4, 5);
        expect(b.points[1].logical).toBeCloseTo(9, 5);
        expect(b.points[1].price).toBeCloseTo(28, 5);
        // 旋转 90°（像素空间，绕中心）✓
        box['_drawingTool'].drawings.length = 0;
        selected.clear();
        const c = addLine(box, 0, 10, 0, 10);
        const d = addLine(box, 4, 20, 4, 20);
        selected.add(c); selected.add(d);
        (box as any)._syncSelectionFlags();
        expect(box.rotateSelected(90)).toBe(true);
        // 组中心像素 (20,385)：c(0,390) -> (15,365) => L1.5 P35；
        // d(40,380) -> (25,405) => L2.5 P-5 ✓
        expect(c.points[0].logical).toBeCloseTo(1.5, 4);
        expect(c.points[0].price).toBeCloseTo(35, 4);
        expect(d.points[0].logical).toBeCloseTo(2.5, 4);
        expect(d.points[0].price).toBeCloseTo(-5, 4);
        // 网格复制：2 个 × (2×2 - 1) = 6 条新画线，保存只触发一次 ✓
        const cb = vi.fn();
        (globalThis as any).window.callbackFunction = cb;
        const count = box.duplicateSelectionGrid(2, 2, 1);
        expect(count).toBe(6);
        expect(box['_drawingTool'].drawings).toHaveLength(8);
        expect(cb).toHaveBeenCalledTimes(1);
        const ids = new Set(box['_drawingTool'].drawings.map((item: any) =>
            item._id).filter(Boolean));
        expect(ids.size).toBe(8);
        // 样式条多选含旋转/缩放/网格按钮 ✓
        (box as any)._showStyleBar(c);
        const group = (box as any).styleBar.querySelector(
            '.drawing-style-align-group');
        const modes = group.querySelectorAll('.drawing-style-align')
            .map((btn: any) => btn.dataset.mode);
        for (const mode of ['rotateLeft', 'rotateRight', 'scaleUp',
            'scaleDown', 'gridCopy']) {
            expect(modes).toContain(mode);
        }
    });
});

describe('Item 10 仓位一键放置对齐 Talyx ✓', () => {
    beforeEach(() => installDom());

    it('pane 高度 10% 目标止损，20 根宽度约束 ✓', async () => {
        const { series, chart } = makeBox();
        const { LongPosition } = await import('../src/shapes/extra-tools');
        const pos = new LongPosition(
            { time: null, logical: 10 as any, price: 100 },
            { time: null, logical: 10 as any, price: 100 },
            { time: null, logical: 10 as any, price: 100 });
        pos.attached({ chart, series, requestUpdate: () => undefined });
        pos.applyOneClick({ time: null, logical: 10 as any, price: 100 });
        const points = pos.points as any[];
        // paneHeight 400 → ±40px = ±40 价格；宽度 160px / spacing 8 = 20 根 ✓
        expect(points[1].logical).toBeCloseTo(30, 5);
        expect(points[1].price).toBeCloseTo(140, 5);
        expect(points[2].logical).toBeCloseTo(30, 5);
        expect(points[2].price).toBeCloseTo(60, 5);
    });
});

describe('Item 11 命中/性能裁剪 ✓', () => {
    beforeEach(() => {
        installDom();
        (globalThis as any).window.handlerInFocus = 'tb';
        (globalThis as any).window.setCursor = () => undefined;
    });

    it('远离指针的画线跳过 hover 命中，近处仍正常 ✓', async () => {
        const { box } = makeBox();
        const near = addLine(box, 0, 10, 2, 12);
        const far = addLine(box, 50, 200, 52, 202);
        const nearSpy = vi.spyOn(near, '_handleHoverInteraction');
        const farSpy = vi.spyOn(far, '_handleHoverInteraction');
        const dt = (box as any)._drawingTool;
        dt._onMouseMove({
            paneIndex: 0, point: { x: 5, y: 389 },
            logical: 0.5, time: 60, seriesData: new Map(),
        });
        expect(nearSpy).toHaveBeenCalled();
        expect(farSpy).not.toHaveBeenCalled();
    });
});

describe('Item 12 前端文档补丁回放 ✓', () => {
    it('replayPatchHistory 按版本回放 ops 序列，结果与逐次应用一致 ✓', async () => {
        const { replayPatchHistory } = await import(
            '../src/drawing/document');
        const initial = [{ id: 'a', type: 'TrendLine',
            points: [{ logical: 0, price: 10 }], options: {} }];
        const history = [
            { version: 1, ops: [
                { op: 'add' as const, item: { id: 'b', type: 'Box',
                    points: [], options: {} } },
            ] },
            { version: 2, ops: [
                { op: 'update' as const, id: 'a',
                    patch: { options: { lineColor: '#ff0000' } } },
                { op: 'reorder' as const, ids: ['b', 'a'] },
            ] },
            { version: 3, ops: [
                { op: 'delete' as const, id: 'b' },
            ] },
        ];
        const result = replayPatchHistory(initial, history);
        expect(result.versions).toEqual([1, 2, 3]);
        expect(result.items).toHaveLength(1);
        expect(result.items[0].id).toBe('a');
        expect(result.items[0].options!.lineColor).toBe('#ff0000');
    });
});

describe('Item 13 画线导入导出 JSON / CSV / 跨格复制 ✓', () => {
    beforeEach(() => {
        installDom();
        (globalThis as any).window.handlerInFocus = 'tb';
        (globalThis as any).window.setCursor = () => undefined;
    });

    it('JSON / CSV 往返，保留 name/hidden/options；replace 清空；跨 ToolBox 复制 ✓', () => {
        const { box } = makeBox();
        const { box: target } = makeBox();
        addLine(box, 0, 10, 2, 12, {
            lineColor: '#ff0000', width: 4, name: '斜线"一"',
        });
        box.setDrawingVisible(0, true);
        // 第二条隐藏
        addLine(box, 3, 30, 5, 32, { lineColor: '#00ff00' });
        box.setDrawingVisible(1, false);

        const json = box.exportDrawingsJson();
        const parsed = JSON.parse(json);
        expect(parsed.format).toBe('minibt-drawings');
        expect(parsed.items).toHaveLength(2);
        expect(parsed.items[0].options.name).toBe('斜线"一"');
        expect(parsed.items[1].hidden).toBe(true);

        expect(target.importDrawingsText(json, 'json', 'merge')).toBe(2);
        expect(target['_drawingTool'].drawings).toHaveLength(2);
        const restored = target['_drawingTool'].drawings[1] as any;
        expect(restored.visible).toBe(false);
        expect((target['_drawingTool'].drawings[0] as any)._options.name)
            .toBe('斜线"一"');

        const csv = box.exportDrawingsCsv();
        expect(csv.split('\n')[0]).toBe(
            'id,type,name,pane,sync,hidden,points,options');
        const { box: csvBox } = makeBox();
        addLine(csvBox, 9, 99, 10, 100);
        expect(csvBox.importDrawingsText(csv, 'csv', 'replace')).toBe(2);
        expect(csvBox['_drawingTool'].drawings).toHaveLength(2);
        expect((csvBox['_drawingTool'].drawings[0] as any)._options.name)
            .toBe('斜线"一"');
        expect(csvBox['_drawingTool'].drawings[1].visible).toBe(false);

        // 跨 ToolBox 复制 ✓
        const { box: copied } = makeBox();
        expect(box.copyDrawingsToBox(copied, 'merge')).toBe(2);
        expect(copied['_drawingTool'].drawings).toHaveLength(2);
        // 非法 / 空内容返回 0 ✓
        expect(copied.importDrawingsText('', 'json')).toBe(0);
        expect(copied.importDrawingsText('not json', 'json')).toBe(0);
    });
});

describe('Item 14 触线 N / 突破幅度预警 / PI 模板 ✓', () => {
    beforeEach(() => {
        installDom();
        (globalThis as any).window.handlerInFocus = 'tb';
        (globalThis as any).window.setCursor = () => undefined;
    });

    it('统计面板配置 N / 根数 / 阈值并触发预警；模板可复制给 PI ✓', () => {
        const { box } = makeBox();
        expect(box.addDrawingData({
            type: 'HorizontalLine',
            points: [{ time: null, logical: 0, price: 100 }],
            options: { name: '关键位' },
        })).toBe(true);
        const drawing = box['_drawingTool'].drawings[0];
        const alerts: any[] = [];
        box.onDrawingAlert = ((d: any, level?: string, mode?: string,
            options?: Record<string, any>) => {
            alerts.push({ d, level, mode, options });
        }) as any;
        const templates: string[] = [];
        box.onDrawingStatsTemplate = (text) => templates.push(text);
        (box as any)._showStyleBar(drawing);
        expect(clickStyleBarMenu(box, '统计')).toBe(true);
        const panel = (box as any).statsPopup;
        const touchN = panel.querySelector('.drawing-stats-touch-n');
        const horizon = panel.querySelector('.drawing-stats-breakout-horizon');
        const pct = panel.querySelector('.drawing-stats-breakout-pct');
        touchN.value = '3';
        horizon.value = '10';
        pct.value = '1.5';
        panel.querySelector('.drawing-stats-alert-touch').click();
        panel.querySelector('.drawing-stats-alert-breakout-move').click();
        expect(alerts.map((row) => row.mode)).toEqual([
            'touch', 'breakout_move']);
        expect(alerts[0].options).toEqual({ touchCount: 3 });
        expect(alerts[1].options).toEqual({ horizon: 10, minPct: 1.5 });

        const template = box.drawingStatsTemplate();
        expect(template).toContain('## 画线事件统计摘要');
        expect(template).toContain('关键位');
        expect(template).toContain('触碰');
        panel.querySelector('.drawing-stats-copy-template').click();
        expect(templates[0]).toBe(template);
    });
});
