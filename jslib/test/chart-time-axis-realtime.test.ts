/**
 * 时间轴压缩（去休市缺口）—— **实时图表**（chart-page.ts）接线 ✓
 *
 * 之前只有本地图表（local-chart-page.ts）接了压缩；实时图表还是真实时间轴，
 * 5 分钟期货数据照样全是休市空档。这一组测试把「写入侧 / 读取侧 / 开关 /
 * 热力图映射」四块钉住，防止以后改回去 ✗
 */
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { installDom } from './dom';

const PAGE = readFileSync('src/desk/chart-page.ts', 'utf8')
    .replace(/\r\n/g, '\n');
const HEAT = readFileSync('src/desk/heat-overlay.ts', 'utf8')
    .replace(/\r\n/g, '\n');
const IND = readFileSync('src/desk/indicator.ts', 'utf8')
    .replace(/\r\n/g, '\n');
const LOCAL = readFileSync('src/desk/local-chart-page.ts', 'utf8')
    .replace(/\r\n/g, '\n');

describe('时间轴压缩：实时图表接线 ✓', () => {
    it('★ 开关：和本地图表共用同一个 localStorage 键（默认开）✓', () => {
        expect(PAGE).toContain(
            "import { COMPRESS_GAPS_KEY, axisForBars, readCompressGapsPref,");
        expect(PAGE).toContain('private compressGaps = readCompressGapsPref();');
        expect(PAGE).toContain('setCompressGaps(on: boolean): void {');
        expect(PAGE).toContain('compressGapsOn(): boolean {');
        // 设置页 → 立刻重画
        expect(PAGE).toContain("if ('chart_compress_gaps' in values) {");
        expect(PAGE).toContain('if (on !== this.compressGaps) this.setCompressGaps(on);');
        // 幂等：值没变不许重画 ✓
        expect(PAGE).toContain('if (next === this.compressGaps) return;');
    });

    it('★ 写入侧：K 线 / 成交量 / 增量 update 全部用画布时间 ✓', () => {
        expect(PAGE).toContain(
            'private readonly cellTimeAxes: Array<ChartTimeAxis | null> = [];');
        expect(PAGE).toContain('private _candlesFor(cell: number, rows: ChartBar[]):');
        expect(PAGE).toContain(
            'time: (axis ? axis.virtualAt(i) : Number(bar.time)) as never,');
        // 整表 setData（setBars / _applyCellBars 两条路）
        expect(PAGE).toContain(
            'const candles = this._candlesFor(0, this.cellBars[0] || this.bars);');
        expect(PAGE).toContain('const cellCandles = this._candlesFor(index, cellData);');
        expect(PAGE).toContain('const candles = this._candlesFor(index, data);');
        // 增量 update（格 1 的 _updateTail + 其它格的 _applyCellBars）
        expect(PAGE).toContain('const when = axis ? axis.virtualAt(first + k)');
        // 时间轴跟着 bars 走
        expect(PAGE).toContain('this._refreshTimeAxis(0);');
        expect(PAGE).toContain('this._refreshTimeAxis(index);');
    });

    it('★ 读取侧：画布时间一律换回真实时间（图例 / 标记 / 联动落盘）✓', () => {
        // 十字线图例
        expect(PAGE).toContain('? this._toRealTime(cell, rawStampTime) : rawStampTime;');
        // VP / 表格查表（按真实时间二分）
        expect(PAGE).toContain('? this._toRealTime(cell, rawStamp) : rawStamp;');
        // 新建标记（落盘）
        expect(PAGE).toContain('time = this._toRealTime(cell, Number(found));');
        // 拖动已有标记
        expect(PAGE).toContain('record.time = this._toRealTime(cell, Number(t));');
        // 反过来：记录里的真实时间 → 画布时间再定位
        expect(PAGE).toContain('this._toChartTime(cell, Number(record.time))');
        // 多格联动十字线 / 点击
        expect(PAGE).toContain('? this._toRealTime(index, Number(linkRaw))');
        expect(PAGE).toContain('? this._toRealTime(index, rawClick) : rawClick;');
    });

    it('★ _gapAllowed：只有砖形图系（投影时间）不压，其余图型都压 ✓', () => {
        expect(PAGE).toContain('private _gapAllowed(): boolean {');
        expect(PAGE).toContain(
            "return !isBrickChartKind(String(this.chartType || ''));");
        expect(PAGE).toContain('this.cellBars[cell] || this.bars, this._gapAllowed());');
    });

    it('★ 指标图层跟着**同一个**开关（关掉 → 指标线也别压）✓', () => {
        expect(IND).toContain('private compressGaps = true;');
        expect(IND).toContain('private _refreshGapAxis(): void {');
        expect(IND).toContain('setCompressGaps(on: boolean): void {');
        expect(IND).toContain('compressGapsOn(): boolean {');
        // setBars 走统一的 _refreshGapAxis（不再自己 try/catch 算一遍）
        expect(IND).toContain('        this._refreshGapAxis();');
        // 两个图表页都把开关传进指标图层
        expect(PAGE).toContain('?.setCompressGaps?.(\n'
            + '                this._gapAllowed());');
        expect(LOCAL).toContain('})?.setCompressGaps?.(this._gapAllowed());');
    });

    it('★ 热力图（自绘层）：K 线压缩后时间也要映射 ✓', () => {
        expect(HEAT).toContain(
            'private timeMap: ((time: number) => number) | null = null;');
        expect(HEAT).toContain(
            'setTimeMap(mapper: ((time: number) => number) | null): void {');
        // 隐藏线序列 + 画布 x 坐标两处都要映射
        expect(HEAT).toContain('time: this._axisTime(bar.time) as never,');
        expect(HEAT).toContain('this._axisTime(time) as never);');
        // 页面按格注入
        expect(PAGE).toContain('this.heatOverlays[cell]?.setTimeMap(mapper);');
        expect(PAGE).toContain('this._syncOverlayTimeMaps(0);');
    });
});

describe('时间轴压缩：辅助函数（chart-time-axis）✓', () => {
    it('readCompressGapsPref：没写过 → true；"0" → false ✓', async () => {
        installDom();
        const mod = await import('../src/desk/chart-time-axis');
        const store = new Map<string, string>();
        (globalThis as any).window.localStorage = {
            getItem: (k: string) => (store.has(k) ? store.get(k) : null),
            setItem: (k: string, v: string) => { store.set(k, String(v)); },
        };
        expect(mod.readCompressGapsPref()).toBe(true);
        store.set(mod.COMPRESS_GAPS_KEY, '0');
        expect(mod.readCompressGapsPref()).toBe(false);
        store.set(mod.COMPRESS_GAPS_KEY, '1');
        expect(mod.readCompressGapsPref()).toBe(true);
        store.delete(mod.COMPRESS_GAPS_KEY);
        expect(mod.readCompressGapsPref()).toBe(true);
    });

    it('axisForBars：有缺口 → 画布时间等距；等距 / 条数对不上 → null ✓', async () => {
        installDom();
        const mod = await import('../src/desk/chart-time-axis');
        const bars = [
            { time: 1700000000 }, { time: 1700000300 }, { time: 1700000600 },
            { time: 1700020000 }, { time: 1700020300 },   // 中间休市 5 小时
        ];
        const axis = mod.axisForBars(bars, true);
        expect(axis).not.toBeNull();
        expect(axis!.compressed).toBe(true);
        expect(axis!.step).toBe(300);
        expect(axis!.count).toBe(5);
        // 画布时间等距（第 4 根紧接着第 3 根）
        expect(axis!.virtualAt(3) - axis!.virtualAt(2)).toBe(300);
        // 反向换回真实时间
        expect(axis!.toReal(axis!.virtualAt(3))).toBe(1700020000);
        // 开关关掉 → 不压
        expect(mod.axisForBars(bars, false)).toBeNull();
        // 等距数据（没有缺口）→ 不压
        expect(mod.axisForBars([
            { time: 1700000000 }, { time: 1700000300 },
        ], true)).toBeNull();
        // 条数对不上（有重复时间）→ 也不压
        expect(mod.axisForBars([
            { time: 1700000000 }, { time: 1700000300 },
            { time: 1700000000 }, { time: 1700020000 },
        ], true)).toBeNull();
    });
});
