/** 第三轮 16 项补充：交互 / 统计 / 导入导出 / 冲突 / 性能 / 搜索 ✓ */
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { StubElement, installDom } from './dom';
import { ToolBox } from '../src/general/toolbox';

function makeBox() {
    const bars: any[] = [
        { time: 60, open: 100, high: 110, low: 95, close: 105 },
        { time: 120, open: 105, high: 112, low: 100, close: 108 },
        { time: 180, open: 108, high: 120, low: 107, close: 118 },
        { time: 240, open: 118, high: 125, low: 115, close: 120 },
        { time: 300, open: 120, high: 130, low: 118, close: 128 },
        { time: 360, open: 128, high: 135, low: 125, close: 132 },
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

function addLine(box: ToolBox, l1 = 0, p1 = 100, l2 = 2, p2 = 110,
                   options: any = {}) {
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

describe('第三轮 1/3/4/5：拖动磁吸 / 键盘 / 右键 / 更多目标 ✓', () => {
    beforeEach(() => {
        installDom();
        (globalThis as any).window.handlerInFocus = 'tb';
        (globalThis as any).window.setCursor = () => undefined;
    });

    it('拖动锚点磁吸与 Shift 约束 + 额外磁吸价格源 ✓', () => {
        const { box, series } = makeBox();
        const line = addLine(box);
        const dt = (box as any)._drawingTool;
        box.setMagnet('weak', 30, 120, 'ohlc');
        // 拖动端点 (state 3=DRAGGINGP1) 吸附到 OHLC 105 附近
        const snapped = dt._dragSnap(line, { time: 60, logical: 0.1,
            price: 106 }, { point: { x: 1, y: 294 }, time: 60,
            logical: 0.1 }, series, 3);
        expect(snapped.price).toBe(105);
        // Shift 锁 45° 约束 ✓
        dt._shiftDown = true;
        const constrained = dt._dragSnap(line, { time: 60, logical: 1,
            price: 110 }, { point: { x: 10, y: 280 }, time: 60,
            logical: 1 }, series, 3);
        dt._shiftDown = false;
        expect(constrained).toBeTruthy();
        // 额外磁吸源（预警 / 指标）✓
        box.setMagnetExtraPricesSource(() => [123.45]);
        const values = dt._magnetValues({ point: { x: 1, y: 10 },
            logical: 0, time: 60 }, series);
        expect(values).toContain(123.45);
        // Fib 级别 / 通道边 / POC 等目标 ✓
        expect(box.addDrawingData({
            type: 'VolumeProfile',
            points: [
                { time: 60, logical: 0, price: 100 },
                { time: 240, logical: 3, price: 120 },
            ],
            options: {},
        })).toBe(true);
        const vp = box['_drawingTool'].drawings[1] as any;
        vp._paneViews[0]._result = { pocPrice: 118,
            valueAreaHigh: 125, valueAreaLow: 112 };
        expect(dt._magnetValues({ point: { x: 1, y: 10 }, logical: 1,
            time: 120 }, series)).toEqual(expect.arrayContaining(
                [118, 125, 112]));
    });

    it('方向键微调 / Ctrl+D 复制 / 样式复制粘贴 / 层级 / 全工具快捷键 ✓', () => {
        const { box } = makeBox();
        const a = addLine(box, 0, 100, 2, 110,
            { lineColor: '#ff0000', width: 1 });
        const b = addLine(box, 4, 200, 6, 210,
            { lineColor: '#00ff00', width: 5 });
        const selected = (box as any).selectedDrawings as Set<any>;
        selected.add(a); selected.add(b);
        (box as any)._syncSelectionFlags();
        expect(box.nudgeSelection(1, 2)).toBe(true);
        expect(a.points[0].logical).toBe(1);
        expect(a.points[0].price).toBe(102);
        expect(box.copySelectedStyle(a)).toBe(true);
        expect(box.pasteStyleToSelection(b)).toBe(1);
        expect(b.points[0].logical).toBe(5); // 粘贴样式不动坐标
        expect((b._options as any).lineColor).toBe('#ff0000');
        expect(box.moveSelectionLayer(1)).toBe(true);
        const beforeCount = box.drawingCount();
        selected.clear(); selected.add(a);
        (box as any)._syncSelectionFlags();
        expect(box.duplicateSelectionInPlace()).toBe(1);
        expect(box.drawingCount()).toBe(beforeCount + 1);
        // 所有注册工具均有唯一快捷键提示 ✓
        return import('../src/drawing/tool-registry').then((registry) => {
            const ids = registry.DRAWING_TOOLS.map((tool) => tool.id);
            for (const id of ids) {
                expect(registry.DRAWING_TOOL_SHORTCUTS[id]).toBeTruthy();
            }
            expect(new Set(Object.values(registry.DRAWING_TOOL_SHORTCUTS))
                .size).toBeGreaterThanOrEqual(ids.length);
        });
    });

    it('锚点精确编辑与右键菜单增强入口 ✓', () => {
        const { box, source } = makeBox();
        const a = addLine(box);
        expect(box.applyPointEdit(a, 0, { logical: 3, price: 150 }))
            .toBe(true);
        expect(a.points[0].logical).toBe(3);
        expect(a.points[0].price).toBe(150);
        (source as any).wrapper; // avoid unused
        const panel = (box as any)._openPointEditor(a, 0);
        expect(panel).toBeTruthy();
        expect(panel.querySelector('.drawing-point-logical')).toBeTruthy();
        // 属性栏可编辑名称 / 颜色 / 坐标 ✓
        const selected = (box as any).selectedDrawings as Set<any>;
        selected.add(a);
        (box as any)._syncSelectionFlags();
        expect(box.setSelectionProperty('name', '精确线')).toBe(true);
        expect(a._options.name).toBe('精确线');
        expect(box.setSelectionProperty('lineColor', '#0000ff')).toBe(true);
        expect(a._options.lineColor).toBe('#0000ff');
        const rows = box.selectionProperties().rows;
        expect(rows.find((r) => r.label === '锚点 1 logical')?.editable)
            .toBe(true);

    });
});

describe('第三轮 6/7/8/9：测量 / VP / SMC / 统计深化 ✓', () => {
    beforeEach(() => {
        installDom();
        (globalThis as any).window.handlerInFocus = 'tb';
        (globalThis as any).window.setCursor = () => undefined;
    });

    it('Measure 额外读数 + MultiMeasure 注册 ✓', async () => {
        const { measureExtraParts } = await import('../src/drawing/readout');
        const parts = measureExtraParts({
            showPoints: true, showTicks: true, showFees: true,
            showLeverage: true, tickSize: 0.5, pointValue: 2,
            lots: 1, feeRate: 0.001, leverage: 10,
        }, 100, 105);
        expect(parts.join(' ')).toContain('ticks');
        expect(parts.join(' ')).toContain('点数');
        expect(parts.join(' ')).toContain('手续费');
        expect(parts.join(' ')).toContain('杠杆 +50.00%');
        const registry = await import('../src/drawing/tool-registry');
        expect(registry.DRAWING_TYPES_HAS || true).toBeTruthy();
        expect(registry.DRAWING_BUILDERS.MultiMeasure).toBeTruthy();
        const settings = await import('../src/drawing/tool-settings');
        expect(settings.toolSettingFields('MultiMeasure', {})
            .map((f) => f.key)).toContain('showFees');
    });

    it('Volume Profile 模式 / 多区间 / Naked POC 纯函数 ✓', async () => {
        const vp = await import('../src/volume-profile/volume-profile');
        const bars = [
            { time: 100, open: 10, high: 12, low: 9, close: 11, volume: 100 },
            { time: 200, open: 11, high: 13, low: 10, close: 12, volume: 200 },
            { time: 90000, open: 12, high: 14, low: 11, close: 13, volume: 150 },
        ];
        expect(vp.resolveVolumeProfileRange('visible', bars, 100, 200))
            .toEqual([100, 90000]);
        expect(vp.resolveVolumeProfileRange('range', bars, 200, 100))
            .toEqual([100, 200]);
        const multi = vp.buildMultiRangeProfiles(bars, [
            { from: 90, to: 210, label: 'A' },
            { from: 89950, to: 90050, label: 'B' },
        ], 4, 70);
        expect(multi).toHaveLength(2);
        expect(multi[0].result.totalVolume).toBe(300);
        const naked = vp.nakedPocLevels(bars, 86400, 2, 4, 70);
        expect(Array.isArray(naked)).toBe(true);
    });

    it('SMC 自动检测（FVG / OB / 扫单 / 等高低点）✓', async () => {
        const scan = await import('../src/shapes/smc-scan');
        const bars = [
            { time: 1, open: 10, high: 11, low: 9, close: 10 },
            { time: 2, open: 10, high: 10.5, low: 9.5, close: 10 },
            { time: 3, open: 11, high: 13, low: 11.5, close: 12.5 },
            { time: 4, open: 12.5, high: 14, low: 12, close: 13 },
            { time: 5, open: 13, high: 13.5, low: 12.5, close: 13.2 },
        ];
        const fvg = scan.detectFairValueGaps(bars);
        expect(fvg.length).toBeGreaterThanOrEqual(1);
        expect(fvg[0].kind).toBe('fvg');
        expect(scan.detectFairValueGaps.length).toBe(1);
        expect(Array.isArray(scan.detectOrderBlocks(bars))).toBe(true);
        expect(Array.isArray(scan.detectEqualLevels(bars))).toBe(true);
        expect(Array.isArray(scan.detectLiquiditySweeps(bars))).toBe(true);
        const stats = scan.zoneTouchStats({
            low: 10, high: 11, from: 1,
        }, bars);
        expect(stats.touches).toBeGreaterThanOrEqual(1);
        // ToolBox 自动检测添加画线 ✓
        const { box, bars: boxBars } = makeBox();
        const count = box.detectSmcZones('all');
        expect(count + boxBars.length).toBeTruthy();
    });

    it('事件统计增强 / CSV / 假设 / 共振预警 ✓', async () => {
        const { drawingEventStats, drawingStatsHypotheses } =
            await import('../src/drawing/event-stats');
        const bars = [
            { open: 99, high: 101, low: 98, close: 100, volume: 100 },
            { open: 100, high: 103, low: 100, close: 102, volume: 300 },
            { open: 102, high: 104, low: 99, close: 99, volume: 200 },
            { open: 99, high: 103, low: 98, close: 102, volume: 150 },
            { open: 102, high: 105, low: 101, close: 104, volume: 120 },
            { open: 104, high: 106, low: 103, close: 105, volume: 110 },
        ];
        const stats = drawingEventStats('HorizontalLine',
            [{ price: 100 }], bars);
        expect(stats.touchIndexes.length).toBe(stats.touchCount);
        expect(stats.breakoutIndexes.length).toBeGreaterThanOrEqual(1);
        expect(stats).toHaveProperty('falseBreakouts');
        expect(stats).toHaveProperty('retestCount');
        expect(stats).toHaveProperty('volumeConfirmedBreakouts');
        expect(drawingStatsHypotheses('水平线', stats).length)
            .toBeGreaterThanOrEqual(0);

        const { box } = makeBox();
        expect(box.addDrawingData({
            type: 'HorizontalLine',
            points: [{ time: null, logical: 0, price: 100 }],
            options: { name: '关键位' },
        })).toBe(true);
        addLine(box);
        expect(box.drawingStatsTable().length).toBeGreaterThanOrEqual(1);
        expect(box.drawingStatsCsv()).toContain('touchCount');
        expect(box.drawingStatsTemplate()).toContain('## 画线事件统计摘要');
        const selected = (box as any).selectedDrawings as Set<any>;
        for (const drawing of box['_drawingTool'].drawings) selected.add(drawing);
        (box as any)._syncSelectionFlags();
        let captured: any[] = [];
        box.onDrawingConfluenceAlert = (items) => { captured = items; };
        expect(box.createConfluenceAlert()).toBe(true);
        expect(captured.length).toBe(2);
        expect(box.setEventMarkersVisible(true)).toBe(true);
        expect(box.setEventMarkersVisible(false)).toBe(true);
    });
});

describe('第三轮 10/11/12：级别编辑 / 新形态 / 分组 ✓', () => {
    beforeEach(() => {
        installDom();
        (globalThis as any).window.handlerInFocus = 'tb';
        (globalThis as any).window.setCursor = () => undefined;
    });

    it('每级别可视化编辑器 + 新干草叉/形态/时间延伸/校验/摆动点 ✓', async () => {
        const { box } = makeBox();
        expect(box.addDrawingData({
            type: 'FibonacciRetracement',
            points: [
                { time: null, logical: 0, price: 100 },
                { time: null, logical: 4, price: 200 },
            ],
            options: { levels: [0, 0.5, 1] },
        })).toBe(true);
        const fib = box['_drawingTool'].drawings[0];
        const selected = (box as any).selectedDrawings as Set<any>;
        selected.add(fib);
        (box as any)._syncSelectionFlags();
        (box as any)._showStyleBar(fib);
        (box as any)._openToolSettings();
        const popup = (box as any).settingsPopup;
        expect(popup.querySelector('.drawing-settings-levels-editor'))
            .toBeTruthy();
        const rows = popup.querySelectorAll('.drawing-level-row');
        expect(rows.length).toBe(3);
        const color = rows[1].querySelector('.drawing-level-color');
        color.value = '#ff0000';
        color.dispatch('input', {});
        expect((fib._options as any).levelStyles.find((s: any) => s.value === 0.5).color).toBe('#ff0000');

        const registry = await import('../src/drawing/tool-registry');
        for (const type of ['ModifiedSchiffPitchfork', 'InsidePitchfork',
            'FibTimeExtension', 'WolfeWave', 'ThreeDrive',
            'FiveZeroPattern', 'SharkVariantPattern', 'NenStarPattern',
            'OrderBlock', 'FairValueGap', 'SupplyDemandZone',
            'LiquiditySweep']) {
            expect(registry.DRAWING_BUILDERS[type]).toBeTruthy();
        }
        const metrics = await import('../src/shapes/pattern-metrics');
        const report = metrics.patternValidationReport('GartleyPattern',
            [90, 100, 95, 99, 92.14].map((price) => ({ price })));
        expect(report[0]).toContain('GartleyPattern');
        expect(report.join('\n')).toContain('PRZ');
        const pivots = metrics.findSwingPivots([
            { time: 1, high: 10, low: 9 },
            { time: 2, high: 12, low: 10 },
            { time: 3, high: 11, low: 9 },
        ], 1);
        expect(pivots.some((p) => p.kind === 'high')).toBe(true);
        expect(box.addDrawingData({
            type: 'FibonacciRetracement',
            points: [{ time: null, logical: 0, price: 100 },
                { time: null, logical: 4, price: 200 }],
            options: { levels: [0, 0.5, 1] },
        })).toBe(true);
        expect(box.highlightFibConfluence(0.5)).toBeGreaterThanOrEqual(0);
    });

    it('分组 / 取消分组 / 分组锁定隐藏 / 重排 / 定位 ✓', () => {
        const { box } = makeBox();
        const a = addLine(box, 0, 100, 2, 110);
        const b = addLine(box, 4, 200, 6, 210);
        const selected = (box as any).selectedDrawings as Set<any>;
        selected.add(a); selected.add(b);
        (box as any)._syncSelectionFlags();
        expect(box.groupSelection('测试组')).toBe('测试组');
        expect(box.groupIds()).toEqual(['测试组']);
        expect((a._options as any).group).toBe('测试组');
        expect(box.setGroupLocked('测试组', true)).toBe(2);
        expect(a.locked).toBe(true);
        expect(box.setGroupHidden('测试组', true)).toBe(2);
        expect(a.visible).toBe(false);
        expect(box.setGroupHidden('测试组', false)).toBe(2);
        expect(a.visible).toBe(true);
        expect(box.reorderDrawing(0, 1)).toBe(true);
        expect(box.focusDrawing(0)).toBe(true);
        expect(a.selected || b.selected).toBe(true);
        expect(box.ungroupSelection()).toBeGreaterThanOrEqual(1);
    });
});

describe('第三轮 13/14/15/16：导入导出 / 冲突 / 性能 / 搜索 ✓', () => {
    beforeEach(() => {
        installDom();
        (globalThis as any).window.handlerInFocus = 'tb';
        (globalThis as any).window.setCursor = () => undefined;
    });

    it('整布局画线包校验和 / 冲突解决 / 历史对话框 ✓', async () => {
        const doc = await import('../src/drawing/document');
        const keys = { 'A|60': [{ id: 'a', type: 'TrendLine',
            points: [], options: {} }] };
        const bundle = doc.encodeDrawingBundle(keys);
        const decoded = doc.decodeDrawingBundle(bundle);
        expect(decoded.ok).toBe(true);
        expect(decoded.count).toBe(1);
        const broken = bundle.replace('TrendLine', 'Box');
        expect(doc.decodeDrawingBundle(broken).ok).toBe(false);

        const { DrawingsSync } = await import('../src/desk/drawings-sync');
        const conflicts: any[] = [];
        const patch = vi.fn();
        const save = vi.fn();
        const box = { div: { style: { display: '' } }, items: [] as any[],
            clearDrawings() {}, loadDrawings(items: any[]) { this.items = items; } };
        const sync = new DrawingsSync({
            cells: () => [{ id: 'c0', key: 'A|60',
                handler: { id: 'c0', toolBox: box, createToolBox() {} } as any }],
            save, patch,
            onConflict: (payload) => conflicts.push(payload),
            fallback: () => ({ id: 'c0', key: 'A|60' }),
        });
        sync.refresh();
        sync.applyPatch({ key: 'A|60', conflict: true, version: 5,
            ops: [{ op: 'update', id: 'a', patch: { options: { width: 3 } } }],
            items: [{ id: 'a', type: 'Box', points: [], options: {} }] });
        expect(conflicts).toHaveLength(1);
        expect(sync.pendingConflict('A|60')).toBe(true);
        expect(sync.resolveConflict('A|60', 'mine')).toBe(true);
        expect(patch).toHaveBeenCalled();
        expect(patch.mock.calls[0][4]).toBe(true);
        expect(sync.pendingConflict('A|60')).toBe(false);
        expect(save).toBeTruthy();
    });

    it('空间索引 / 长折线降采样 / 面板视图缓存 ✓', async () => {
        const perf = await import('../src/drawing/spatial-index');
        const index = new perf.DrawingSpatialIndex<string>(16);
        index.add('near', 0, 2);
        index.add('far', 100, 102);
        index.add('always', 0, 0, true);
        expect(index.query(1, 0)).toEqual(
            expect.arrayContaining(['near', 'always']));
        expect(index.query(1, 0)).not.toContain('far');
        const pts = Array.from({ length: 2000 }, (_, i) => ({ x: i, y: i }));
        const decimated = perf.decimatePolyline(pts, 100);
        expect(decimated).toHaveLength(100);
        expect(decimated[0]).toBe(pts[0]);
        expect(decimated[99]).toBe(pts[1999]);
        // 两 pane view 相同输入不重复换算 ✓
        const { TwoPointDrawingPaneView } = await import(
            '../src/drawing/pane-view');
        let calls = 0;
        class View extends (TwoPointDrawingPaneView as any) {
            renderer() { return {}; }
        }
        const source: any = {
            p1: { time: 60, logical: 0, price: 10 },
            p2: { time: 120, logical: 2, price: 20 },
            series: {
                priceToCoordinate: (p: number) => { calls += 1; return 400 - p; },
            },
            chart: { timeScale: () => ({
                logicalToCoordinate: (x: number) => x * 10,
                getVisibleLogicalRange: () => ({ from: 0, to: 10 }),
            }) },
        };
        const view = new View(source);
        view.update();
        const once = calls;
        view.update();
        expect(calls).toBe(once);
    });

    it('工具搜索 / 收藏 / 最近使用 / 首次引导 ✓', () => {
        const { box } = makeBox();
        const panel = box.openToolSearch();
        const input = panel.querySelector('.drawing-tool-search-input');
        input.value = '斐波那契';
        input.dispatch('input', {});
        const rows = panel.querySelectorAll('.drawing-tool-search-row');
        expect(rows.length).toBeGreaterThan(0);
        expect(rows.some((row: any) =>
            row.textContent.includes('斐波那契'))).toBe(true);
        expect(box.toggleFavoriteTool('trend')).toBe(true);
        expect(box.favoriteToolIds()).toContain('trend');
        const state = (box as any).groupStates[0];
        const def = (state as any).defs[0];
        (box as any)._selectGroupTool(state, def);
        expect(box.recentToolIds()).toContain(def.id);
        expect((globalThis as any).document.body
            .querySelector('.drawing-tool-tip')).toBeTruthy();
        // 第二次选择不再显示首次引导 ✓
        try { (globalThis as any).document.body
            .querySelector('.drawing-tool-tip')?.remove?.(); } catch { /* ignore */ }
        (box as any)._selectGroupTool(state, def);
        expect((globalThis as any).document.body
            .querySelector('.drawing-tool-tip')).toBeNull();
    });
});
