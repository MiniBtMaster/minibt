/**
 * 时间轴压缩（去休市缺口）接线：本地图表写入/读取两侧 + 落盘一律真实时间 ✓
 *
 * 用户 2026-12-26：5 分钟期货数据日内 69 根 K 线占 288 个时间槽 → 画布 3/4 空白。
 */
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { installDom } from './dom';

const LOCAL = readFileSync('src/desk/local-chart-page.ts', 'utf8')
    .replace(/\r\n/g, '\n');
const SHARED = readFileSync('src/desk/chart-page-shared.ts', 'utf8')
    .replace(/\r\n/g, '\n');
const IND = readFileSync('src/desk/indicator.ts', 'utf8')
    .replace(/\r\n/g, '\n');

describe('时间轴压缩：本地图表接线 ✓', () => {
    it('★ 写入侧：K 线 / 成交量 / 增量 update 都用画布时间 ✓', () => {
        expect(LOCAL).toContain(
            "import { buildTimeAxis, type ChartTimeAxis } from './chart-time-axis';");
        // 按整段 source 建轴 → shown 取 virtualAt(start + i)（预览 / 整段一致）
        expect(LOCAL).toContain('const gapAxis = this._gapAllowed()');
        expect(LOCAL).toContain('useAxis ? (gapAxis as ChartTimeAxis).virtualAt(start + i)');
        // 增量 update 也要换算（否则新来的 K 线时间对不上 → LWC 报错）
        expect(LOCAL).toContain('const when = axis ? axis.virtualAt(first + k)');
        // bars 一变就重建轴
        expect(LOCAL).toContain('this._refreshTimeAxis(0);');
        // 重建布局时要把轴清掉
        expect(LOCAL).toContain('this.cellTimeAxes.length = 0;');
    });

    it('★ 读取侧：画布时间一律换回真实时间（图例 / 表格 / 落盘）✓', () => {
        // 十字线图例 + 表格二分
        expect(LOCAL).toContain('? this._toRealTime(cell, stampTime) : null;');
        expect(LOCAL).toContain('this._syncTableMouse(this._toRealTime(cell, stamp), cell);');
        // 联动十字线 / 点击
        expect(LOCAL).toContain('? this._toRealTime(index, linkTime) : param.time');
        expect(LOCAL).toContain('? this._toRealTime(index, clickTime)');
        // 新建画线 / 标记（落盘）
        expect(LOCAL).toContain('time = this._toRealTime(cell, Number(found));');
        // 拖动已有标记
        expect(LOCAL).toContain('record.time = this._toRealTime(cell, Number(t));');
        // 反过来：已有的真实时间 → 画布时间再定位
        expect(LOCAL).toContain('this._toChartTime(cell, Number(record.time))');
        expect(LOCAL).toContain('this._toChartTime(0, Number(time))');
    });

    it('★ 共享层：画线 / 标记落盘前也换真实时间（实时图表恒等）✓', () => {
        expect(SHARED).toContain('_realTimeOf(this: any, cell: number, time: any): any {');
        expect(SHARED).toContain('this._addIconAt(cell, this._realTimeOf(cell, param.time),');
        expect(SHARED).toContain('this._addMarkerAt(cell, this._realTimeOf(cell, param.time),');
    });

    it('_realTimeOf：没有 _toRealTime（实时图表）→ 原样返回 ✓', async () => {
        installDom();
        const M = (await import('../src/desk/chart-page-shared'))
            .chartPageSharedMethods as any;
        const plain: any = {};
        expect(M._realTimeOf.call(plain, 0, 1700000000)).toBe(1700000000);
        const local: any = { _toRealTime: (cell: number, t: number) => t + cell };
        expect(M._realTimeOf.call(local, 2, 100)).toBe(102);
        // 空 / 0 → 不乱换算 ✓
        expect(M._realTimeOf.call(local, 2, null)).toBe(null);
    });

    it('★ 指标线：点和柱的时间跟着 K 线走 ✓', () => {
        expect(IND).toContain('private gapAxis: ChartTimeAxis | null = null;');
        expect(IND).toContain('private _chartTime(time: number): number {');
        expect(IND).toContain('this._mapRows(rows) as Array<');
        expect(IND).toContain('this._chartTime(Number(row[0]))');
        expect(IND).toContain('const time = this._chartTime(rawTime);');
        expect(IND).toContain("import { buildTimeAxis, type ChartTimeAxis } from './chart-time-axis';");
    });

    it('整表 replace 后补回指标线（防"指标全没了"复发）✓', () => {
        expect(LOCAL).toContain('private _lastIndicatorPayloads: Array<IndicatorPayload | null> = [];');
        expect(LOCAL).toContain('this._lastIndicatorPayloads[Math.max(0, Number(cell) || 0)] = payload;');
        expect(LOCAL).toContain('if (replace) this._reapplyIndicatorPayloads();');
    });

    it('★ 切页卡顿：settings 没变就不许重画（887ms×4 → 3.5s 卡顿）✓', () => {
        const app = readFileSync('src/desk/app.ts', 'utf8');
        expect(app).toContain('this._settingsChanged = changed;');
        expect(app).toContain('const changedMap = (this._settingsChanged || values) as');
        // 开关幂等 + 不走整表 replace（否则指标线会被 prune 掉 ✓）
        expect(LOCAL).toContain('if (next === this.compressGaps) return;');
        expect(LOCAL).not.toContain('this.setBars(this.bars.slice(), true);');
    });

    it('★ 第 2 格起（_applyCellBars）也要压缩，不然 K 线和指标线错位 ✓', () => {
        // 用户 2026-12-26 截图：pp2609_60（多布局第 2 格）K 线还有缺口、指标线却是连续的
        const at = LOCAL.indexOf('private _applyCellBars(');
        expect(at).toBeGreaterThan(0);
        const block = LOCAL.slice(at, at + 4000);
        expect(block).toContain('buildTimeAxis(all.map((bar) => Number(bar.time)))');
        expect(block).toContain('this.cellTimeAxes[index] = useAxis ? gapAxis : null;');
        expect(block).toContain('useAxis ? (gapAxis as ChartTimeAxis).virtualAt(start + i)');
        expect(block).toContain('const candles = data.map((bar, i) => ({');
        expect(block).toContain('})?.setBars?.(useAxis ? all : data);');
    });

    it('★ 设置页开关 chart_compress_gaps（默认开）→ 图表页跟着切 ✓', () => {
        const app = readFileSync('src/desk/app.ts', 'utf8');
        const settings = readFileSync('src/desk/settings-page.ts', 'utf8');
        const prefs = readFileSync('../minibt/desk/user_prefs.py', 'utf8');
        expect(app).toContain("const chartKeys = ['chart_compress_gaps',\n");
        expect(app).toContain("'chart_status_auto_hide_seconds', 'chart_color_up',");
        expect(settings).toContain("this._row('chart_compress_gaps', '去掉 K 线的休市空档',");
        expect(prefs).toContain("'chart_compress_gaps',");
        // 图表页收到设置 → 立刻重画
        expect(LOCAL).toContain("if ('chart_compress_gaps' in values) {");
    });

    it('开关：默认开 + 可关闭（设置里切回真实时间轴）✓', () => {
        expect(LOCAL).toContain("window.localStorage?.getItem('minibt.desk.chart.compressGaps')");
        expect(LOCAL).toContain('setCompressGaps(on: boolean): void {');
        expect(LOCAL).toContain('compressGapsOn(): boolean {');
        expect(LOCAL).toContain('return raw === null || raw === undefined || raw === \'\' ? true : raw !== \'0\';');
    });
});


describe('实时图表指标图层与 K 线同步 ✓', () => {
    it('实时页第 1 格必须同步 layers[0]（不是只同步兜底 this.indicators）', () => {
        const page = readFileSync('src/desk/chart-page.ts', 'utf8');
        expect(page).toContain('const layer0 = this.layers[0] || this.indicators;');
        expect(page).toContain('})?.setBars?.(this.bars);');
        expect(page).toContain('const layer = this.layers[cell] || this.indicators;');
    });
});
