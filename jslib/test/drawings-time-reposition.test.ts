// 重开图表：画线必须按**时间**对齐（用户 2026-11-26，`tradingview/1.png`）
//
// 现象：当前图表用画线工具画的线准确；**重新打开同周期同合约**的图表后，
// 加载出来的画线起点跑到了另一个日期上（两张图都一样）。
//
// 根因：`loadDrawings()` 在页面刚打开、`series.data()` 还空着时执行 →
// `timeToLogical()` 返回 null → `clampLogical(x, 0)` 把序号夹成 0（全挤到最左）
// 或沿用旧窗口的 bar 序号；之后再也没有人按时间对齐 ✗
//
// 修法：
//  1. 没有 bar 时 `repositionOnTime()` 直接返回（保住保存的 time / logical）；
//  2. `ToolBox.repositionDrawings()` → K 线到齐后由宿主再对齐一次（按 time 重算序号）。
import { beforeAll, describe, expect, it, vi } from 'vitest';

type Tool = import('../src/drawing/drawing-tool').DrawingTool;

function fakeSeries(times: number[]) {
    const bars = times.map((time) => ({ time }));
    return {
        data: () => bars,
        attachPrimitive: () => undefined,
        detachPrimitive: () => undefined,
    };
}

function fakeSource() {
    return {
        chart: {} as never,
        addClickListener: () => undefined,
        addCrosshairListener: () => undefined,
    };
}

function fakeDrawing(points: Array<{ time: number | null; logical: number; price: number }>) {
    const target = {
        points: points.map((point) => ({ ...point })),
        updatePoints: (...next: unknown[]) => {
            next.forEach((point, index) => {
                if (point != null) target.points[index] = point as never;
            });
        },
    };
    return target as unknown as import('../src/drawing/drawing').Drawing
        & typeof target;
}

let MakeTool: typeof import('../src/drawing/drawing-tool').DrawingTool;

beforeAll(async () => {
    const mod = await import('../src/drawing/drawing-tool');
    MakeTool = mod.DrawingTool;
});

describe('画线按时间对齐', () => {
    it('数据还没到 → 保留保存的坐标（不能夹成 0）', () => {
        const tool: Tool = new MakeTool(fakeSource() as never,
                                       fakeSeries([]) as never);
        const drawing = fakeDrawing([
            { time: 1000, logical: 962, price: 8385.69 },
            { time: 2000, logical: 973, price: 8850.7 },
        ]);
        tool.addNewDrawing(drawing);
        tool.repositionOnTime();
        expect(drawing.points[0].logical).toBe(962);
        expect(drawing.points[1].logical).toBe(973);
        expect(drawing.points[0].time).toBe(1000);
    });

    it('K 线到齐 → 按 time 重算序号（旧窗口的序号不能用）', () => {
        // 新窗口从 1000 开始，每根 +60 秒 → 1000 在第 0 根，2000 在第 16 根
        const times = Array.from({ length: 40 }, (_v, index) => 1000 + index * 60);
        const tool: Tool = new MakeTool(fakeSource() as never,
                                       fakeSeries(times) as never);
        const drawing = fakeDrawing([
            { time: 1000, logical: 962, price: 1 },
            { time: 1960, logical: 973, price: 2 },   // 落在第 16 根上
        ]);
        tool.addNewDrawing(drawing);
        tool.repositionOnTime();
        expect(drawing.points[0].logical).toBe(0);
        expect(drawing.points[1].logical).toBe(16);
        // 时间锚不能丢（下次再对齐还要用 ✓）
        expect(drawing.points[0].time).toBe(1000);
    });

    it('没有时间锚的点仍按旧序号整根夹回范围（不丢线）', () => {
        const times = Array.from({ length: 10 }, (_v, index) => 1000 + index * 60);
        const tool: Tool = new MakeTool(fakeSource() as never,
                                       fakeSeries(times) as never);
        const drawing = fakeDrawing([
            { time: null, logical: 500, price: 1 },
            { time: null, logical: 510, price: 2 },
        ]);
        tool.addNewDrawing(drawing);
        tool.repositionOnTime();
        expect(drawing.points[0].logical).toBe(0);
        expect(drawing.points[1].logical).toBe(9);
    });
});

describe('DrawingsSync.reposition', () => {
    beforeAll(() => {
        (globalThis as unknown as { window: unknown }).window = {
            setTimeout: () => 0,
            callbackFunction: () => undefined,
        };
    });

    it('逐格调用 ToolBox.repositionDrawings()', async () => {
        const { DrawingsSync } = await import('../src/desk/drawings-sync');
        const calls: string[] = [];
        const makeHandler = (id: string) => ({
            id,
            toolBox: {
                div: { style: { display: '' } },
                loadDrawings: () => undefined,
                clearDrawings: () => undefined,
                repositionDrawings: () => { calls.push(id); },
            },
            createToolBox: () => undefined,
        });
        const sync = new DrawingsSync({
            cells: () => [
                { id: 'a', key: 'X|60', handler: makeHandler('a') },
                { id: 'b', key: 'Y|300', handler: makeHandler('b') },
            ],
            save: vi.fn(),
        });
        sync.refresh();
        sync.reposition();
        expect(calls).toEqual(['a', 'b']);
    });
});

describe('画线自检（ensure）', () => {
    it('缓存有内容、画布空了 → 重新加载并写日志', async () => {
        const { DrawingsSync } = await import('../src/desk/drawings-sync');
        const logs: string[] = [];
        let count = 2;
        const box = {
            div: { style: { display: '' } },
            loaded: [] as unknown[],
            loadDrawings(items: unknown[]) { this.loaded = items; count = items.length; },
            clearDrawings() { this.loaded = []; count = 0; },
            drawingCount: () => count,
            drawingBusy: () => false,
            repositionDrawings: () => undefined,
        };
        const handler = {
            id: 'h1', toolBox: box, createToolBox: () => undefined,
        };
        const sync = new DrawingsSync({
            cells: () => [{ id: 'h1', key: 'X|300', handler }],
            save: vi.fn(),
            log: (text: string) => logs.push(text),
        });
        sync.refresh();
        sync.apply({ key: 'X|300', items: [{ type: 'TrendLine' },
                                          { type: 'GannFan' }] });
        expect(count).toBe(2);
        // 模拟「过一会画线消失」（某个路径把画布清了）
        box.clearDrawings();
        expect(count).toBe(0);
        sync.ensure();
        expect(count).toBe(2);                       // 自动补回来了 ✓
        expect(logs.some((line) => line.includes('画线自愈'))).toBe(true);
    });

    it('正在画的时候不去重载（不打断用户 ✓）', async () => {
        const { DrawingsSync } = await import('../src/desk/drawings-sync');
        let count = 0;
        const box = {
            div: { style: { display: '' } },
            loadDrawings: () => { count += 1; },
            clearDrawings: () => undefined,
            drawingCount: () => count,
            drawingBusy: () => true,
            repositionDrawings: () => undefined,
        };
        const handler = { id: 'h2', toolBox: box, createToolBox: () => undefined };
        const sync = new DrawingsSync({
            cells: () => [{ id: 'h2', key: 'X|300', handler }],
            save: vi.fn(),
        });
        sync.refresh();
        sync.apply({ key: 'X|300', items: [{ type: 'TrendLine' }] });
        const before = count;
        sync.ensure();
        expect(count).toBe(before);
    });
});
