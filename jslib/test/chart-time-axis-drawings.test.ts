/**
 * 时间轴压缩 —— **画线 / 标记** 的时间映射 + **typedSeries**（美国线 / 柱状 /
 * 平均K / 成交量蜡烛 / HL / footprint / 折线）也跟着压 ✓
 *
 * 画线落盘一律**真实时间**；压缩后图表 time scale 用的是**画布时间** →
 * 读写两侧都得换一次，不然画线定位 / 拖动全挤到一起 ✗
 */
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { installDom } from './dom';

const rd = (path: string) => readFileSync(path, 'utf8').replace(/\r\n/g, '\n');
const TOOL = rd('src/drawing/drawing-tool.ts');
const DRAW = rd('src/drawing/drawing.ts');
const BOX = rd('src/general/toolbox.ts');
const PAGE = rd('src/desk/chart-page.ts');
const LOCAL = rd('src/desk/local-chart-page.ts');
const SHARED = rd('src/desk/chart-page-shared.ts');

describe('画线 / 标记：真实 ↔ 画布 时间映射 ✓', () => {
    it('★ 注册表（time-map）：按 chart 注册，没注册 → 原样 ✓', async () => {
        installDom();
        const mod = await import('../src/drawing/time-map');
        const chart: any = {};
        expect(mod.chartTimeMapped(chart)).toBe(false);
        expect(mod.chartTimeOf(chart, 1000)).toBe(1000);
        expect(mod.realTimeOf(chart, 1000)).toBe(1000);
        mod.setChartTimeMap(chart, {
            toChart: (t) => t / 2, toReal: (t) => t * 2,
        });
        expect(mod.chartTimeMapped(chart)).toBe(true);
        expect(mod.chartTimeOf(chart, 1000)).toBe(500);
        expect(mod.realTimeOf(chart, 500)).toBe(1000);
        // 另一张图不受影响（WeakMap 按 chart 分开 ✓）
        const other: any = {};
        expect(mod.chartTimeMapped(other)).toBe(false);
        expect(mod.chartTimeOf(other, 1000)).toBe(1000);
        // 非法值不换算（0 / null / NaN 原样）✓
        expect(mod.chartTimeOf(chart, null)).toBe(null);
        expect(mod.chartTimeOf(chart, 0)).toBe(0);
        expect(mod.chartTimeOf(chart, undefined)).toBe(undefined);
        // 清掉 → 回到恒等 ✓
        mod.setChartTimeMap(chart, null);
        expect(mod.chartTimeMapped(chart)).toBe(false);
        expect(mod.chartTimeOf(chart, 1000)).toBe(1000);
    });

    it('★ 读：point.time（真实）→ 画布时间再 timeToCoordinate ✓', () => {
        // drawing-tool：4 处 timeToCoordinate + 1 处 anchor
        expect(TOOL.match(/chartTimeOf\(drawing\.chart, point\.time\)/g)?.length)
            .toBeGreaterThanOrEqual(1);
        expect(TOOL).toContain('chartTimeOf(drawing.chart, p1.time)');
        expect(TOOL).toContain('chartTimeOf(drawing.chart, p2.time)');
        expect(TOOL).toContain('chartTimeOf(this._chart, anchorPoint.time)');
        expect(TOOL).toContain('chartTimeOf(this._chart, anchor.time)');
        // toolbox：4 处（旋转 / 包围盒 / 标签定位 / 截图范围）
        expect((BOX.match(/chartTimeOf\(drawing\.chart, point\.time\)/g) || [])
            .length).toBe(4);
    });

    it('★ 写：chart 给的是画布时间 → 落盘一律换回真实时间 ✓', () => {
        // _eventToPoint 收 chart 参数 + realTimeOf
        expect(DRAW).toContain('series: ISeriesApi<SeriesType>,');
        expect(DRAW).toContain('chart?: unknown) {');
        expect(DRAW).toContain('const time = chart ? realTimeOf(chart, rawTime) : rawTime;');
        expect(DRAW).toContain('realTimeOf((this as any).chart, bar.time)');
        expect(DRAW).toContain('Drawing._eventToPoint(\n            param, this.series, (this as any).chart);');
        // drawing-tool：传 chart + coordinateToTime → 真实时间
        expect(TOOL).toContain('Drawing._eventToPoint(\n                param, series, this._chart);');
        expect(TOOL).toContain('as unknown as MouseEventParams, this._series, this._chart);');
        expect(TOOL).toContain('param, target.series, this._chart);');
        expect(TOOL).toContain('(point as any).time = realTimeOf(this._chart, raw);');
        expect(TOOL).toContain('time = realTimeOf(this._chart,');
    });

    it('★ 两个图表页都按 chart 注册（多格各自一套）✓', () => {
        expect(PAGE).toContain("import { setChartTimeMap } from '../drawing/time-map';");
        expect(LOCAL).toContain("import { setChartTimeMap } from '../drawing/time-map';");
        expect(PAGE).toContain('setChartTimeMap(');
        expect(PAGE).toContain('toChart: (time: number) => axis.toVirtual(time),');
        expect(PAGE).toContain('toReal: (time: number) => axis.toReal(time),');
        expect(LOCAL).toContain('private _syncChartTimeMap(cell: number): void {');
        expect(LOCAL).toContain('this._syncChartTimeMap(cell);');
    });
});

describe('typedSeries（美国线 / 柱状 / 平均K / 成交量蜡烛…）也压 ✓', () => {
    it('★ _setSeriesData：每格一个 mapTime，全部 setData 都过一遍 ✓', () => {
        expect(SHARED).toContain('const mapTime = (time: unknown): number => {');
        expect(SHARED).toContain('time: mapTime(bar.time) as never,');
        expect(SHARED).toContain('time: mapTime(bar.time) as never, value: bar.close,');
        expect(SHARED).toContain('time: mapTime(row.time) })) as never);');
        // 砖形图切回来也别用裸时间 ✓
        expect(SHARED).toContain('handler.series?.setData?.(raw.map((bar: any) => ({\n'
            + '                    time: mapTime(bar.time) as never,');
    });

    it('★ 只有砖形图系（投影时间）不压，其余图型一起压 ✓', () => {
        expect(PAGE).toContain("import { isBrickChartKind } from './chart-projection';");
        expect(LOCAL).toContain("import { isBrickChartKind } from './chart-projection';");
        expect((PAGE.match(
            /return !isBrickChartKind\(String\(this\.chartType \|\| ''\)\);/g)
            || []).length).toBe(1);
        expect((LOCAL.match(
            /return !isBrickChartKind\(String\(this\.chartType \|\| ''\)\);/g)
            || []).length).toBe(1);
        // 不再按 typedSeries.size 一刀切 ✗
        expect(PAGE).not.toContain('return !(this.typedSeries && this.typedSeries.size);');
        expect(LOCAL).not.toContain('return !(typed && typed.size);');
    });
});

describe('读取侧补漏：凡是从图表读回来的时间都要换真实时间 ✓', () => {
    it('★ 跟踪提示框：`seriesData.time` 是画布时间 → 换回真实时间（日期才对）✓', () => {
        expect(PAGE).toContain('const stamp = this._toRealTime(cell, Number(data.time));');
        expect(LOCAL).toContain('const stamp = this._toRealTime(cell, Number(data.time));');
    });

    it('★ 日历徽标 / 资讯钉：bar 时间是真实时间 → 换画布时间再定位 ✓', () => {
        expect(PAGE).toContain('this._toChartTime(0, Number(time)));');
        expect(PAGE).toContain('this._toChartTime(0, Number(bars[index].time)));');
    });

    it('★ 多格联动：给对方的十字线位置用**对方格**的画布时间 ✓', () => {
        expect(PAGE).toContain('otherIndex, Number(time)) as never,');
        expect(LOCAL).toContain('otherIndex, Number(bar.time)) as never,');
    });

    it('★ 可视区间：range 是画布时间 → 换真实时间（回读也换）✓', () => {
        expect(PAGE).toContain('from = this._toRealTime(index,');
        expect(PAGE).toContain('const aFrom = this._toRealTime(');
        expect(LOCAL).toContain('from = this._toRealTime(index,');
        expect(LOCAL).toContain('const aFrom = this._toRealTime(');
    });

    it('★ 共享层：磁吸比 bar / 磁吸指标源都用真实时间 ✓', () => {
        expect(SHARED).toContain('const stamp = Number(this._realTimeOf(cell, Number(time)));');
        expect(SHARED).toContain('const targetTime = Number(\n                this._realTimeOf(cell, param?.time));');
    });
});

describe('VP 成交量分布（自绘层）也跟着压缩 ✓', () => {
    it('★ 隐藏线序列用画布时间 + 页面注入映射 ✓', () => {
        const VP = readFileSync('src/desk/vp-overlay.ts', 'utf8')
            .replace(/\r\n/g, '\n');
        expect(VP).toContain(
            'private timeMap: ((time: number) => number) | null = null;');
        expect(VP).toContain(
            'setTimeMap(mapper: ((time: number) => number) | null): void {');
        expect(VP).toContain('time: this._axisTime(bar.time) as never,');
        expect(PAGE).toContain('this.vpOverlays[cell]?.setTimeMap(mapper);');
        expect(LOCAL).toContain('this.vpOverlays[cell]?.setTimeMap(axis');
        expect(LOCAL).toContain(
            'this._syncChartTimeMap(cell);        // ★ 时间轴压缩：新层也要映射 ✓');
    });
});
