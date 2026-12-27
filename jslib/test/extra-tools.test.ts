/** Talyx 复刻：额外画线工具（简单 / 中等 / 复杂）✓ */
import { beforeEach, describe, expect, it } from 'vitest';
import { clickStyleBarMenu, styleBarMenuLabels } from './stylebar-menu';
import { StubElement, installDom } from './dom';
import { ToolBox } from '../src/general/toolbox';

describe('额外画线工具注册表与纯计算', () => {
    it('注册表包含全部新增工具并挂到正确分类 ✓', async () => {
        const registry = await import('../src/drawing/tool-registry');
        const ids = registry.DRAWING_TOOLS.map((tool) => tool.id);
        for (const id of [
            'info_line', 'trend_angle', 'trend_ray', 'path',
            'price_channel', 'regression_trend', 'schiff_pitchfork',
            'rotated_rect', 'arc', 'brush', 'line_brush', 'highlighter',
            'polyline', 'anchored_text', 'arrow_marker',
            'xabcd', 'abcd', 'cypher', 'head_shoulders',
            'elliott_impulse', 'elliott_correction', 'elliott_triangle',
            'forecast', 'long_position', 'short_position', 'anchored_vwap',
            'volume_profile',
        ]) {
            expect(ids).toContain(id);
            const def = registry.DRAWING_TOOLS.find((tool) => tool.id === id)!;
            expect(def.icon).toContain('<svg');
            expect(def.type).toBeTruthy();
        }
        expect(registry.DRAWING_TOOLBAR_GROUPS.map((g) => g.id))
            .toContain('annotation');
        // 构建器都能按保存的 type 还原
        const points = Array.from({ length: 7 }, (_, index) => ({
            time: index + 1, logical: index, price: 100 + index,
        }));
        for (const [type, build] of Object.entries(registry.DRAWING_BUILDERS)) {
            const drawing = build(points, {});
            expect(drawing, type).toBeTruthy();
            expect(typeof (drawing as any)._type).toBe('string');
        }
    });

    it('回归趋势 / 锚定 VWAP 纯计算 ✓', async () => {
        const { buildRegressionChannel, buildAnchoredVwap } =
            await import('../src/shapes/extra-tools');
        const bars = Array.from({ length: 8 }, (_, index) => ({
            time: index + 1, open: 10 + index, high: 11 + index,
            low: 9 + index, close: 10 + index, volume: 100,
        }));
        const regression = buildRegressionChannel(bars, 0, 7)!;
        expect(regression).toBeTruthy();
        expect(regression.slope).toBeCloseTo(1);
        expect(regression.pearson).toBeCloseTo(1);
        expect(regression.sigma).toBeLessThan(1e-9);
        const vwap = buildAnchoredVwap(bars, 2);
        expect(vwap).toHaveLength(6);
        expect(vwap[0].value).toBeCloseTo(12);
        expect(vwap[vwap.length - 1].value).toBeGreaterThan(0);
        // 成交量全 0 → 无值
        const zero = buildAnchoredVwap([
            { time: 1, open: 1, high: 1, low: 1, close: 1, volume: 0 },
        ], 0);
        expect(zero[0].value).toBeNull();
    });

    it('自由手绘抽稀：保留首尾并去掉中间直线上的冗余点 ✓', async () => {
        const { simplifyStrokePoints } =
            await import('../src/shapes/extra-tools');
        const line = Array.from({ length: 20 }, (_, i) => ({ x: i, y: i * 2 }));
        const simplified = simplifyStrokePoints(line, 0.5);
        expect(simplified).toHaveLength(2);
        expect(simplified[0]).toEqual({ x: 0, y: 0 });
        expect(simplified[1]).toEqual({ x: 19, y: 38 });
        const corner = simplifyStrokePoints([
            { x: 0, y: 0 }, { x: 5, y: 0 }, { x: 10, y: 0 },
            { x: 10, y: 5 }, { x: 10, y: 10 },
        ], 0.5);
        expect(corner.length).toBeGreaterThanOrEqual(3);
        expect(corner[0]).toEqual({ x: 0, y: 0 });
        expect(corner[corner.length - 1]).toEqual({ x: 10, y: 10 });
    });

    it('新画线默认样式可保存 / 读取 ✓', async () => {
        const options = await import('../src/drawing/options');
        const before = options.getDrawingDefaults();
        try {
            options.saveDrawingDefaults({
                lineColor: '#ff0000', lineStyle: 2 as any, width: 3,
            });
            expect(options.getDrawingDefaults()).toEqual({
                lineColor: '#ff0000', lineStyle: 2, width: 3,
            });
        } finally {
            options.saveDrawingDefaults(before);
        }
    });
});

describe('DrawingTool 多点 / 自由手绘 / 双击结束 ✓', () => {
    beforeEach(() => {
        installDom();
        (globalThis as any).window.handlerInFocus = 'tb';
        (globalThis as any).window.setCursor = () => undefined;
    });

    function makeBox() {
        const series = {
            primitives: [] as unknown[],
            attachPrimitive(p: any) { this.primitives.push(p); p.attached?.({
                chart: {}, series: this, requestUpdate: () => undefined }); },
            detachPrimitive(p: any) { const i = this.primitives.indexOf(p); if (i >= 0) this.primitives.splice(i, 1); p.detached?.(); },
            subscribeDataChanged: () => undefined,
            getPane: () => ({ paneIndex: () => 0 }),
            priceToCoordinate: (p: number) => 400 - p,
            coordinateToPrice: (y: number) => 400 - y,
            data: () => [{ time: 1, open: 1, high: 2, low: 1, close: 2 },
                { time: 2, open: 2, high: 3, low: 2, close: 3 }],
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
        return { box, source, series, ToolBox };
    }

    it('Path 多点折线：多次点击追加点，双击完成 ✓', async () => {
        const { PathDrawing } = await import('../src/shapes/extra-tools');
        const { box, source } = makeBox();
        const dt = (box as any)._drawingTool;
        dt.beginDrawing(PathDrawing);
        const click = (logical: number, price: number) => dt._onClick({
            paneIndex: 0, point: { x: logical * 10, y: 400 - price },
            time: logical + 1, logical,
        });
        click(0, 10);
        click(1, 20);
        click(2, 15);
        expect(dt._activeDrawing.points).toHaveLength(3);
        source._dbl?.();
        expect(box.drawingCount()).toBe(1);
        const saved = box['_drawingTool'].drawings[0];
        expect(saved._type).toBe('PathDrawing');
        expect(saved.points).toHaveLength(3);
    });

    it('形态工具（5 点）按次点击完成后自动结束 ✓', async () => {
        const { XABCDPattern } = await import('../src/shapes/extra-tools');
        const { box } = makeBox();
        const dt = (box as any)._drawingTool;
        dt.beginDrawing(XABCDPattern);
        for (let i = 0; i < 5; i += 1) {
            dt._onClick({
                paneIndex: 0, point: { x: i * 10, y: 390 - i * 5 },
                time: i + 1, logical: i,
            });
        }
        expect(box.drawingCount()).toBe(1);
        expect(box['_drawingTool'].drawings[0]._type).toBe('XABCDPattern');
    });

    it('Shift 多选 + 批量删除 ✓', async () => {
        const { box, source } = makeBox();
        expect(box.addHorizontalLine(12.5)).toBe(true);
        expect(box.addHorizontalLine(13.5)).toBe(true);
        const drawings = box['_drawingTool'].drawings;
        const { Drawing } = await import('../src/drawing/drawing');
        (Drawing as any).hoveredObject = drawings[0];
        source.wrapper.dispatch('pointerdown', { shiftKey: true, preventDefault() {}, stopPropagation() {} });
        (Drawing as any).hoveredObject = drawings[1];
        source.wrapper.dispatch('pointerdown', { shiftKey: true, preventDefault() {}, stopPropagation() {} });
        const bar = (globalThis as any).document.body
            .querySelector('.drawing-style-bar');
        expect(bar.textContent).toContain('已选 2');
        bar.querySelector('.drawing-style-delete')!.click();
        expect(box.drawingCount()).toBe(0);
    });

    it('连续画线：画完后保留当前工具；关闭后恢复普通模式 ✓', async () => {
        const { box } = makeBox();
        box.setKeepDrawing(true);
        expect(box.keepDrawingOn).toBe(true);
        const groups = box.div.querySelectorAll('.toolbox-group');
        const lines = groups.find((g) =>
            (g as any).dataset?.group === 'lines')!;
        lines.querySelector('.toolbox-group-main')!.click();
        const dt = (box as any)._drawingTool;
        const click = (logical: number, price: number) => dt._onClick({
            paneIndex: 0, point: { x: logical * 10, y: 400 - price },
            time: logical + 1, logical,
        });
        click(0, 10);
        click(1, 20);
        expect(box.drawingCount()).toBe(1);
        expect((box as any).activeIcon).toBeTruthy();
        expect(dt._isDrawing).toBe(true);
        box.setKeepDrawing(false);
        click(2, 15);
        // 已连线的下一次画线被关闭连续模式后完成即退出
        click(3, 25);
        expect((box as any).activeIcon).toBeNull();
    });

    it('画线样式条：颜色 / 线宽 / 线型 / 锁定 / 预警 / 同步 / 删除 ✓', async () => {
        const { box, source } = makeBox();
        const alerts: any[] = [];
        const syncs: any[] = [];
        box.onDrawingAlert = (drawing: any) => alerts.push(drawing);
        box.onDrawingSync = (drawing: any) => syncs.push(drawing);
        expect(box.addHorizontalLine(12.5)).toBe(true);
        const drawing = box['_drawingTool'].drawings[0];
        const { Drawing } = await import('../src/drawing/drawing');
        (Drawing as any).hoveredObject = drawing;
        source.wrapper.dispatch('pointerdown', { button: 0 });
        const bar = (globalThis as any).document.body
            .querySelector('.drawing-style-bar');
        expect(bar).toBeTruthy();
        expect(bar.style.display).toBe('flex');
        const width = bar.querySelector('.drawing-style-width')!;
        width.value = '3';
        width.dispatch('change', {});
        expect(drawing._options.width).toBe(3);
        expect(clickStyleBarMenu(box, '锁定')).toBe(true);
        expect((drawing as any).locked).toBe(true);
        expect(clickStyleBarMenu(box, '预警')).toBe(true);
        expect(alerts[0]).toBe(drawing);
        expect(clickStyleBarMenu(box, '同步')).toBe(true);
        expect(syncs[0]).toBe(drawing);
        bar.querySelector('.drawing-style-delete')!.click();
        expect(box.drawingCount()).toBe(1);
        expect((drawing as any).locked).toBe(true);
        drawing.setLocked(false);
        box['_drawingTool'].delete(drawing);
        expect(box.drawingCount()).toBe(0);
    });

    it('样式条改为左键点击出现，悬停不自动弹出 ✓', async () => {
        const { box, source } = makeBox();
        expect(box.addHorizontalLine(12.5)).toBe(true);
        const drawing = box['_drawingTool'].drawings[0];
        const { Drawing } = await import('../src/drawing/drawing');
        // 悬停不弹出
        (Drawing as any).hoveredObject = drawing;
        source.wrapper.dispatch('pointermove', {});
        expect((box as any).styleBar).toBeNull();
        // 右键不弹出
        source.wrapper.dispatch('pointerdown', { button: 2 });
        expect((box as any).styleBar).toBeNull();
        // 左键才出现
        source.wrapper.dispatch('pointerdown', { button: 0 });
        const bar = (box as any).styleBar;
        expect(bar).toBeTruthy();
        expect(bar.style.display).toBe('flex');
        expect((drawing as any).selected).toBe(true);
        // 鼠标离开设置条不会立刻收起（已选中）
        bar.dispatch('pointerleave', {});
        await new Promise((resolve) => setTimeout(resolve, 360));
        expect(bar.style.display).toBe('flex');
        // 复制/粘贴/删除改为图标按钮；更多按钮含属性菜单 ✓
        expect((bar.querySelector('.drawing-style-copy') as any)
            .innerHTML).toContain('<svg');
        expect((bar.querySelector('.drawing-style-paste') as any)
            .innerHTML).toContain('<svg');
        expect((bar.querySelector('.drawing-style-delete') as any)
            .innerHTML).toContain('<svg');
        expect(bar.querySelector('.drawing-style-more')).toBeTruthy();
        expect(bar.querySelector('.drawing-style-lock')).toBeFalsy();
        expect(clickStyleBarMenu(box, '属性')).toBe(true);
        const props = (box as any).propsPanel as HTMLElement;
        expect(props).toBeTruthy();
        expect(props.style.display).toBe('');
        expect(props.textContent).toContain('画线属性');
        expect((globalThis as any).document.body.querySelector(
            '.drawing-inspector-panel')).toBeFalsy();
        props.querySelector('.drawing-props-close')!.click();
        expect(props.style.display).toBe('none');
        expect(bar.style.display).toBe('flex');
        // 按鼠标坐标打开属性面板 ✓
        box.openPropsPanel({ x: 123, y: 45 });
        expect(props.style.left).toBe('125px');
        expect(props.style.top).toBe('47px');
        box.closePropsPanel();
    });

    it('样式条两个下拉菜单在弹层交互期间不会收起 ✓', async () => {
        const { box, source } = makeBox();
        expect(box.addHorizontalLine(12.5)).toBe(true);
        const drawing = box['_drawingTool'].drawings[0];
        const { Drawing } = await import('../src/drawing/drawing');
        (Drawing as any).hoveredObject = drawing;
        source.wrapper.dispatch('pointerdown', { button: 0 });
        const bar = (box as any).styleBar;
        const widthSelect = bar.querySelector('.drawing-style-width')!;
        const lineSelect = bar.querySelector('.drawing-style-line')!;
        // 模拟失焦/未选中状态，仅靠下拉菜单交互保持展开
        (box as any).selectedDrawings.clear();
        widthSelect.dispatch('pointerdown', { target: widthSelect });
        bar.dispatch('pointerleave', {});
        await new Promise((resolve) => setTimeout(resolve, 360));
        expect(bar.style.display).toBe('flex');
        widthSelect.value = '3';
        widthSelect.dispatch('change', {});
        await new Promise((resolve) => setTimeout(resolve, 620));
        expect(bar.style.display).toBe('none');
        // 线型下拉同样能保持展开并完成选择
        (box as any)._showStyleBar(drawing);
        lineSelect.dispatch('pointerdown', { target: lineSelect });
        bar.dispatch('pointerleave', {});
        await new Promise((resolve) => setTimeout(resolve, 360));
        expect(bar.style.display).toBe('flex');
        lineSelect.value = '2';
        lineSelect.dispatch('change', {});
        expect(drawing._options.lineStyle).toBe(2);
    });

    it('铅笔 / 荧光笔标记为 freehand，Path / 折线为 multiClick ✓', async () => {
        const tools = await import('../src/shapes/extra-tools');
        expect((tools.BrushDrawing as any).freehand).toBe(true);
        expect((tools.HighlighterDrawing as any).freehand).toBe(true);
        expect((tools.LineBrush as any).freehand).toBeFalsy();
        expect((tools.PathDrawing as any).multiClick).toBe(true);
        expect((tools.XABCDPattern as any).requiredPoints).toBe(5);
    });
});
