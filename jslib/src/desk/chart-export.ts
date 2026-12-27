/** A9 图表导出增强：当前窗口闭合 K 线 + 指标列 → CSV / JSON / Parquet ✓ */

export interface ExportBar {
    time: number;
    open?: number;
    high?: number;
    low?: number;
    close?: number;
    volume?: number;
}

export interface ExportIndicator {
    key?: string;
    label?: string;
    data?: Array<[number, number | null] | { time?: number; value?: number | null }>;
    kind?: string;
}

export interface VisibleLogicalRange {
    from: number;
    to: number;
}

export interface ChartExportTable {
    columns: string[];
    rows: Array<Record<string, unknown>>;
    matrix: unknown[][];
    /** 导出覆盖的原数组下标（含） */
    start: number;
    end: number;
    barsCount: number;
}

export interface ChartExportMeta {
    symbol?: string;
    cycle?: number;
    source?: string;
}

function finite(value: unknown): value is number {
    return typeof value === 'number' && Number.isFinite(value);
}

/** 把可视逻辑区间（含本地预览偏移）换算成完整 bars 的下标范围 ✓ */
export function resolveExportWindow(
    total: number,
    range: VisibleLogicalRange | null | undefined,
    offset = 0,
    fallback = 300,
): { start: number; end: number } {
    const count = Math.max(0, Math.floor(Number(total) || 0));
    if (!count) return { start: 0, end: -1 };
    const shift = Math.floor(Number(offset) || 0);
    if (range && finite(Number(range.from)) && finite(Number(range.to))) {
        let first = Math.floor(Number(range.from)) + shift;
        let last = Math.floor(Number(range.to)) + shift;
        if (first > last) [first, last] = [last, first];
        first = Math.max(0, Math.min(count - 1, first));
        last = Math.max(0, Math.min(count - 1, last));
        if (last >= first) return { start: first, end: last };
    }
    const shown = Math.max(1, Math.min(count, Math.floor(Number(fallback) || 300)));
    return { start: Math.max(0, count - shown), end: count - 1 };
}

/** 导出用时间格式（本地时区，带秒）✓ */
export function formatExportTime(seconds: number): string {
    const value = Number(seconds);
    if (!Number.isFinite(value)) return '';
    const date = new Date(value * 1000);
    const pad = (number: number): string => String(number).padStart(2, '0');
    return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-`
        + `${pad(date.getDate())} ${pad(date.getHours())}:`
        + `${pad(date.getMinutes())}:${pad(date.getSeconds())}`;
}

function indicatorValues(
    indicator: ExportIndicator,
): Map<number, number | null> {
    const map = new Map<number, number | null>();
    const data = indicator?.data;
    if (!Array.isArray(data)) return map;
    for (const point of data) {
        if (Array.isArray(point)) {
            const time = Number(point[0]);
            if (!Number.isFinite(time)) continue;
            const raw = point[1];
            const value = raw === null || raw === undefined
                ? null : Number(raw);
            map.set(time, value !== null && Number.isFinite(value) ? value : null);
        } else if (point && typeof point === 'object') {
            const time = Number((point as { time?: number }).time);
            if (!Number.isFinite(time)) continue;
            const raw = (point as { value?: number | null }).value;
            const value = raw === null || raw === undefined
                ? null : Number(raw);
            map.set(time, value !== null && Number.isFinite(value) ? value : null);
        }
    }
    return map;
}

function columnName(raw: string, used: Set<string>): string {
    const base = String(raw || 'indicator').trim()
        .replace(/[\s,]+/g, '_').replace(/[^\w.\-\u4e00-\u9fff]/g, '_')
        || 'indicator';
    let name = base;
    let index = 2;
    while (used.has(name)) {
        name = `${base}_${index}`;
        index += 1;
    }
    used.add(name);
    return name;
}

/** 构造当前窗口闭合 K 线 + 指标列的导出表 ✓ */
export function buildChartExport(
    bars: ExportBar[],
    indicators: ExportIndicator[] | undefined,
    options: {
        range?: VisibleLogicalRange | null;
        offset?: number;
        fallback?: number;
        closedOnly?: boolean;
    } = {},
): ChartExportTable {
    const rowsInput = Array.isArray(bars) ? bars : [];
    const total = rowsInput.length;
    if (!total) {
        return {
            columns: ['time', 'datetime', 'open', 'high', 'low', 'close',
                'volume'],
            rows: [], matrix: [], start: 0, end: -1, barsCount: 0,
        };
    }
    const window = resolveExportWindow(
        total, options.range, options.offset || 0, options.fallback || 300);
    let { start, end } = window;
    // 闭合 K 线：实时最后一根可能还在走 → 默认剔除（本地静态数据由调用方关掉）
    if (options.closedOnly !== false && end >= total - 1 && total > 1) {
        end = total - 2;
    }
    if (end < start) end = start;
    const used = new Set<string>(['time', 'datetime', 'open', 'high', 'low',
        'close', 'volume']);
    const indicatorCols: Array<{
        name: string;
        values: Map<number, number | null>;
    }> = [];
    for (const indicator of indicators || []) {
        if (!indicator || indicator.kind === 'marker'
                || indicator.kind === 'table') {
            continue;
        }
        const values = indicatorValues(indicator);
        if (!values.size) continue;
        indicatorCols.push({
            name: columnName(
                String(indicator.label || indicator.key || 'indicator'), used),
            values,
        });
    }
    const columns = ['time', 'datetime', 'open', 'high', 'low', 'close',
        'volume', ...indicatorCols.map((item) => item.name)];
    const rows: Array<Record<string, unknown>> = [];
    const matrix: unknown[][] = [];
    for (let index = start; index <= end; index += 1) {
        const bar = rowsInput[index] || { time: 0 };
        const time = Number(bar.time);
        const row: Record<string, unknown> = {
            time,
            datetime: formatExportTime(time),
            open: bar.open ?? null,
            high: bar.high ?? null,
            low: bar.low ?? null,
            close: bar.close ?? null,
            volume: bar.volume ?? null,
        };
        const line = [time, row.datetime, bar.open ?? null, bar.high ?? null,
            bar.low ?? null, bar.close ?? null, bar.volume ?? null];
        for (const column of indicatorCols) {
            const value = column.values.has(time)
                ? column.values.get(time) : null;
            row[column.name] = value;
            line.push(value ?? null);
        }
        rows.push(row);
        matrix.push(line);
    }
    return { columns, rows, matrix, start, end, barsCount: rows.length };
}

function csvCell(value: unknown): string {
    if (value === null || value === undefined) return '';
    const text = String(value);
    if (/[",\r\n]/.test(text)) return `"${text.replace(/"/g, '""')}"`;
    return text;
}

export function tableToCsv(table: ChartExportTable): string {
    const lines = [table.columns.map(csvCell).join(',')];
    for (const row of table.matrix) {
        lines.push(row.map(csvCell).join(','));
    }
    return `${lines.join('\n')}\n`;
}

export function tableToJson(table: ChartExportTable,
                            meta: ChartExportMeta = {}): string {
    return JSON.stringify({
        symbol: String(meta.symbol || ''),
        cycle: Number(meta.cycle || 0) || null,
        source: String(meta.source || 'chart'),
        exportedAt: formatExportTime(Date.now() / 1000),
        bars: table.barsCount,
        columns: table.columns,
        rows: table.rows,
    }, null, 2);
}

export function exportFileName(symbol: string, cycle: number,
                               format: 'csv' | 'json' | 'parquet',
                               stamp = new Date()): string {
    const clean = String(symbol || 'chart').replace(/[^\w.\-]+/g, '_')
        .replace(/^_+|_+$/g, '') || 'chart';
    const pad = (number: number): string => String(number).padStart(2, '0');
    const at = `${stamp.getFullYear()}${pad(stamp.getMonth() + 1)}`
        + `${pad(stamp.getDate())}-${pad(stamp.getHours())}`
        + `${pad(stamp.getMinutes())}${pad(stamp.getSeconds())}`;
    const cyclePart = Number(cycle) > 0 ? `-${Math.round(Number(cycle))}` : '';
    return `${clean}${cyclePart}-${at}.${format}`;
}

