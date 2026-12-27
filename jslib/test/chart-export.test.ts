import { describe, expect, it } from 'vitest';
import { installDom } from './dom';
import {
    buildChartExport, exportFileName, resolveExportWindow, tableToCsv,
    tableToJson,
} from '../src/desk/chart-export';
import { chartPageSharedMethods } from '../src/desk/chart-page-shared';
import * as chartReportBundle from '../src/desk/chart-report-bundle';

function bars(count: number) {
    return Array.from({ length: count }, (_item, index) => ({
        time: 1_700_000_000 + index * 60,
        open: 10 + index,
        high: 12 + index,
        low: 9 + index,
        close: 11 + index,
        volume: 100 + index,
    }));
}

describe('A9 图表导出：纯函数', () => {
    it('可视区间 / 偏移 / 闭合 K 线窗口', () => {
        expect(resolveExportWindow(100, { from: 10, to: 20 }, 0))
            .toEqual({ start: 10, end: 20 });
        expect(resolveExportWindow(100, { from: 10, to: 20 }, 5))
            .toEqual({ start: 15, end: 25 });
        expect(resolveExportWindow(100, null, 0, 50))
            .toEqual({ start: 50, end: 99 });
        expect(resolveExportWindow(0, null)).toEqual({ start: 0, end: -1 });
    });

    it('导出当前窗口 + 指标列（指标按时间对齐、缺失为空）', () => {
        const rows = bars(10);
        const indicators = [
            {
                key: 'ma', label: '均线', kind: 'line',
                data: [[rows[3].time, 1.5], [rows[4].time, 2.5]],
            },
            {
                key: 'ma2', label: '均线', kind: 'line',
                data: [{ time: rows[4].time, value: 3.5 }],
            },
            { key: 'sig', label: '信号', kind: 'marker', data: [] },
        ];
        const table = buildChartExport(rows, indicators, {
            range: { from: 2, to: 6 },
        });
        expect(table.barsCount).toBe(5);
        expect(table.columns).toEqual([
            'time', 'datetime', 'open', 'high', 'low', 'close', 'volume',
            '均线', '均线_2',
        ]);
        expect(table.rows[0].open).toBe(12);
        expect(table.rows[0].均线).toBeNull();
        expect(table.rows[1].均线).toBe(1.5);
        expect(table.rows[2].均线).toBe(2.5);
        expect(table.rows[2].均线_2).toBe(3.5);
        // 实时窗口包含最后一根 → 剔除正在走的那根；本地静态数据保留 ✓
        const live = buildChartExport(rows, [], {
            range: { from: 7, to: 9 }, closedOnly: true,
        });
        expect(live.barsCount).toBe(2);
        expect(live.end).toBe(8);
        const local = buildChartExport(rows, [], {
            range: { from: 7, to: 9 }, closedOnly: false,
        });
        expect(local.barsCount).toBe(3);
        expect(local.end).toBe(9);
    });

    it('CSV / JSON / 文件名', () => {
        const table = buildChartExport(bars(3), [
            { key: 'x', label: 'a,b', data: [[bars(3)[1].time, 9]] },
        ], { range: { from: 0, to: 2 }, closedOnly: false });
        const csv = tableToCsv(table);
        expect(csv.split('\n')[0]).toContain('a_b');
        expect(csv).toContain('9');
        const json = JSON.parse(tableToJson(table, {
            symbol: 'SHFE.demo', cycle: 60,
        }));
        expect(json.symbol).toBe('SHFE.demo');
        expect(json.rows.length).toBe(3);
        expect(json.rows[1].a_b).toBe(9);
        expect(exportFileName('SHFE.demo', 60, 'parquet',
            new Date(2026, 0, 2, 3, 4, 5)))
            .toBe('SHFE.demo-60-20260102-030405.parquet');
    });
});

describe('A9 图表导出：页面方法', () => {
    it('exportChartData 组装 export_csv 请求（CSV/JSON/Parquet）', () => {
        installDom();
        (window as any).DeskChartReport = chartReportBundle;
        const rows = bars(10);
        const calls: Array<Record<string, any>> = [];
        const page: any = {
            __localChartPage: false,
            activeCell: 0,
            cells: [{
                chart: { timeScale: () => ({
                    getVisibleLogicalRange: () => ({ from: 2, to: 6 }),
                }) },
            }],
            cellBars: [rows],
            bars: rows,
            cellSymbols: ['SHFE.demo'],
            cellItems: [[{
                key: 'ma', label: 'MA5', kind: 'line',
                data: [[rows[3].time, 12.3]],
            }]],
            cycleOfCell: () => 60,
            options: {
                symbol: 'SHFE.demo',
                onCommand: (cmd: string, payload: Record<string, any>) => {
                    calls.push({ cmd, ...payload });
                },
            },
            toast: () => undefined,
        };
        Object.setPrototypeOf(page, chartPageSharedMethods);
        expect(page.exportChartData('csv')).toBe(true);
        expect(page.exportChartData('json')).toBe(true);
        expect(page.exportChartData('parquet')).toBe(true);
        expect(calls.map((row) => row.cmd)).toEqual([
            'export_csv', 'export_csv', 'export_csv',
        ]);
        expect(calls[0].format).toBe('csv');
        expect(calls[0].text).toContain('MA5');
        expect(calls[0].rows).toBe(5);        // 2..6 都是闭合 K 线
        expect(calls[1].format).toBe('json');
        expect(JSON.parse(calls[1].text).rows.length).toBe(5);
        expect(calls[2].format).toBe('parquet');
        expect(calls[2].columns).toContain('MA5');
        expect(calls[2].rows.length).toBe(5);
        expect(calls[0].name).toMatch(/^SHFE\.demo-60-\d{8}-\d{6}\.csv$/);
    });
});
