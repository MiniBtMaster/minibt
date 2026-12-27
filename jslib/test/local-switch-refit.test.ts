/**
 * 本地图表：**同一格换数据集**（CSV→CSV / 在线合约）要按「新数据」重摆视口 ✓
 *
 * 用户 2026-12-25：点自选里别的分组的在线合约（`local_load_symbol`）→
 * 图里只有一根被压扁的 K 线、右边一大片空白。
 * 数据没问题（feed 60s × 10000 正常、本地收藏设置也是 60 × 10000），
 * 问题在视口：`setLocalBars` 只有 `cycle_changed` 才重摆视口 + 重算价格轴，
 * 换数据集时 `cellFitted[cell]` 还是 true → **沿用上一份数据的可视范围** ✗
 */
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { installDom } from './dom';

const SOURCE = readFileSync('src/desk/local-chart-page.ts', 'utf8')
    .replace(/\r\n/g, '\n');
const SHARED = readFileSync('src/desk/chart-page-shared.ts', 'utf8')
    .replace(/\r\n/g, '\n');

const block = (start: string, size: number): string => {
    const at = SOURCE.indexOf(start);
    expect(at).toBeGreaterThan(-1);
    return SOURCE.slice(at, at + size);
};

describe('setLocalBars：换数据集 = 重摆视口 + 重算价格轴', () => {
    it('`refit = cycleChanged || nameChanged`（换数据也算「新数据」）✓', () => {
        const b = block('const nameChanged = !!previousName && !!name', 300);
        expect(b).toContain('const refit = cycleChanged || nameChanged;');
    });

    it('换数据集 → 清掉旧的「待恢复可视根数」+ 重新摆一次视口 ✓', () => {
        const b = block('if (refit) {\n                    // ★ 换数据集', 800);
        expect(b).toContain('if (nameChanged) this.cellVisibleBars[cell] = 0;');
        expect(b).toContain('this.cellFitted[cell] = false;');
        expect(b).toContain('this._fitLocalRange(cell);');
        expect(b).toContain('this._refreshCellPriceScaleAfterCycle(cell);');
    });

    it('换数据集 → 全量写入（不再截 400 根预览）+ 同步渲染 ✓', () => {
        const b = block('const renderCell = (): void => {', 500);
        expect(b).toContain('if (refit) {');
        expect(b).toContain('this._applyCellBars(cell, 0);');
        expect(SOURCE).toContain(
            'if (!refit && ((this.cells.length > 1 && bars.length > 1500)');
    });

    it('「只在第一次摆视口」的老规则仍然保留（同数据集刷新不抢视口）✓',
        () => {
            const b = block('} else if (!this._applyPendingVisibleBars(cell)) {',
                260);
            expect(b).toContain('if (!this.cellFitted[cell] || bars.length === 0)');
        });

    it('安全网：可视范围整体落在新数据之外 → 重新摆到最新 ✓', () => {
        const b = block('private _applyCellBars(', 6000);
        expect(b).toContain('getVisibleLogicalRange');
        expect(b).toContain('(to < 0 || from > count - 1)');
        expect(b).toContain('this._fitLocalRange(index);');
    });
});

describe('_restoreRawMainSeries 要尊重尾部预览窗口', () => {
    it('只把 `cellSeriesStart` 之后那段写进 series（根数才对得上 ✓）',
        async () => {
            installDom();
            const { chartPageSharedMethods } =
                await import('../src/desk/chart-page-shared');
            const written: any[] = [];
            const candle = (time: number) => ({
                time, open: time, high: time, low: time, close: time,
            });
            const fake: any = {
                cells: [{
                    series: { setData: (rows: any[]) => written.push(rows) },
                    ensureVolumeSeries: undefined,
                    volumeSeries: undefined,
                }],
                cellBars: [[candle(1), candle(2), candle(3), candle(4)]],
                cellSeriesStart: [2],
            };
            chartPageSharedMethods._restoreRawMainSeries.call(fake, 0);
            expect(written).toHaveLength(1);
            expect(written[0].map((row: any) => row.time)).toEqual([3, 4]);
        });

    it('没有 cellSeriesStart（实时图表）→ 还是全量 ✓', async () => {
        installDom();
        const { chartPageSharedMethods } =
            await import('../src/desk/chart-page-shared');
        const written: any[] = [];
        const fake: any = {
            cells: [{ series: { setData: (rows: any[]) => written.push(rows) } }],
            cellBars: [[{ time: 1 }, { time: 2 }]],
        };
        chartPageSharedMethods._restoreRawMainSeries.call(fake, 0);
        expect(written[0].map((row: any) => row.time)).toEqual([1, 2]);
    });

    it('源码：`offset` 取 `cellSeriesStart[cell]` ✓', () => {
        const at = SHARED.indexOf('_restoreRawMainSeries(this: any');
        expect(at).toBeGreaterThan(-1);
        const b = SHARED.slice(at, at + 1200);
        expect(b).toContain('this.cellSeriesStart?.[cell]');
        expect(b).toContain('all.slice(offset)');
    });
});
