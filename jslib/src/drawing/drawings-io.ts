/** Item 13：画线 JSON / CSV 导入导出（纯函数）✓ */
export interface DrawingIoItem {
    id?: string;
    type: string;
    points?: any[];
    options?: Record<string, any>;
    pane?: string;
    sync?: string;
    hidden?: boolean;
    name?: string;
    [key: string]: any;
}

function csvCell(value: unknown): string {
    const text = String(value ?? '');
    if (/[",\n\r]/.test(text)) {
        return `"${text.replace(/"/g, '""')}"`;
    }
    return text;
}

function parseCsvRows(text: string): string[][] {
    const rows: string[][] = [];
    let row: string[] = [];
    let cell = '';
    let quoted = false;
    const source = String(text || '').replace(/^\ufeff/, '');
    for (let i = 0; i < source.length; i += 1) {
        const ch = source[i];
        if (quoted) {
            if (ch === '"') {
                if (source[i + 1] === '"') {
                    cell += '"';
                    i += 1;
                } else {
                    quoted = false;
                }
            } else {
                cell += ch;
            }
            continue;
        }
        if (ch === '"') {
            quoted = true;
        } else if (ch === ',') {
            row.push(cell);
            cell = '';
        } else if (ch === '\n' || ch === '\r') {
            if (ch === '\r' && source[i + 1] === '\n') i += 1;
            row.push(cell);
            cell = '';
            if (row.some((value) => value.length > 0)) rows.push(row);
            row = [];
        } else {
            cell += ch;
        }
    }
    if (cell.length || row.length) {
        row.push(cell);
        if (row.some((value) => value.length > 0)) rows.push(row);
    }
    return rows;
}

export function exportDrawingsJson(items: DrawingIoItem[]): string {
    return JSON.stringify({
        format: 'minibt-drawings',
        version: 1,
        exportedAt: new Date().toISOString(),
        items: Array.isArray(items) ? items : [],
    }, null, 2);
}

export function exportDrawingsCsv(items: DrawingIoItem[]): string {
    const header = ['id', 'type', 'name', 'pane', 'sync', 'hidden',
        'points', 'options'];
    const lines = [header.join(',')];
    for (const item of items || []) {
        if (!item || !item.type) continue;
        lines.push([
            item.id || '',
            item.type || '',
            item.name || item.options?.name || '',
            item.pane || '',
            item.sync || '',
            item.hidden ? '1' : '',
            JSON.stringify(item.points || []),
            JSON.stringify(item.options || {}),
        ].map(csvCell).join(','));
    }
    return lines.join('\n');
}

export function parseDrawingsImport(
    text: string,
    format: 'json' | 'csv' = 'json',
): DrawingIoItem[] {
    const source = String(text || '').trim();
    if (!source) return [];
    if (format === 'csv') {
        const rows = parseCsvRows(source);
        if (!rows.length) return [];
        const headers = rows[0].map((cell) => cell.trim().toLowerCase());
        const indexOf = (name: string): number => headers.indexOf(name);
        const out: DrawingIoItem[] = [];
        for (const row of rows.slice(1)) {
            const cell = (name: string): string => {
                const index = indexOf(name);
                return index >= 0 ? String(row[index] ?? '') : '';
            };
            const type = cell('type').trim();
            if (!type) continue;
            let points: any[] = [];
            let options: Record<string, any> = {};
            try { points = JSON.parse(cell('points') || '[]'); } catch { points = []; }
            try { options = JSON.parse(cell('options') || '{}'); } catch { options = {}; }
            if (!Array.isArray(points)) points = [];
            if (!options || typeof options !== 'object') options = {};
            const name = cell('name').trim();
            if (name) options = { ...options, name };
            const item: DrawingIoItem = {
                type, points, options: { ...options },
            };
            const id = cell('id').trim();
            if (id) item.id = id;
            const pane = cell('pane').trim();
            if (pane) item.pane = pane;
            const sync = cell('sync').trim();
            if (sync) item.sync = sync;
            if (cell('hidden').trim() === '1'
                    || cell('hidden').trim().toLowerCase() === 'true') {
                item.hidden = true;
            }
            out.push(item);
        }
        return out;
    }
    const parsed = JSON.parse(source);
    if (parsed && typeof parsed === 'object'
            && (parsed.format === 'minibt-drawings'
                || Array.isArray(parsed.items) || Array.isArray(parsed))) {
        // 继续走下方 minibt 格式
    } else {
        const tv = parseTradingViewDrawings(source);
        if (tv.length) return tv;
    }
    const rawItems = Array.isArray(parsed)
        ? parsed
        : (parsed && Array.isArray(parsed.items) ? parsed.items : []);
    const out: DrawingIoItem[] = [];
    for (const raw of rawItems) {
        if (!raw || typeof raw !== 'object') continue;
        const item = { ...(raw as Record<string, any>) } as DrawingIoItem;
        if (!item.type) continue;
        if (!Array.isArray(item.points)) item.points = [];
        if (!item.options || typeof item.options !== 'object') {
            item.options = {};
        } else item.options = { ...item.options };
        if (item.name) item.options.name = item.name;
        out.push(item);
    }
    return out;
}

function tvTime(value: any): any {
    const n = Number(value);
    if (!Number.isFinite(n)) return value;
    return n > 1e12 ? Math.floor(n / 1000) : n;
}

function tvPoint(raw: any): Record<string, any> | null {
    if (Array.isArray(raw)) {
        const time = tvTime(raw[0]);
        const price = Number(raw[1]);
        if (!Number.isFinite(price)) return null;
        return { time, price };
    }
    if (!raw || typeof raw !== 'object') return null;
    const out: Record<string, any> = {};
    if (raw.time !== undefined) out.time = tvTime(raw.time);
    if (raw.logical !== undefined) out.logical = Number(raw.logical);
    const price = Number(raw.price);
    if (Number.isFinite(price)) out.price = price;
    if (out.time === undefined && out.logical === undefined
            && !Number.isFinite(price)) return null;
    return out;
}

const TV_TYPE_MAP: Record<string, string> = {
    LineToolTrendLine: 'TrendLine',
    LineToolRay: 'TrendLine',
    LineToolExtended: 'ExtendedLine',
    LineToolHorizontalLine: 'HorizontalLine',
    LineToolHorizontalRay: 'RayLine',
    LineToolVerticalLine: 'VerticalLine',
    LineToolCrossLine: 'CrossLine',
    LineToolRectangle: 'Box',
    LineToolTriangle: 'Triangle',
    LineToolArrow: 'Arrow',
    LineToolEllipse: 'Ellipse',
    LineToolCircle: 'Circle',
    LineToolParallelChannel: 'ParallelChannel',
    LineToolPriceChannel: 'ParallelChannel',
    LineToolFibRetracement: 'FibonacciRetracement',
    LineToolFibExtension: 'FibonacciExtension',
    LineToolFibChannel: 'FibChannel',
    LineToolFibTimeZone: 'FibTimeZone',
    LineToolGannFan: 'GannFan',
    LineToolText: 'TextDrawing',
    LineToolNote: 'NoteDrawing',
    LineToolCallout: 'CalloutDrawing',
    LineToolPriceLabel: 'PriceLabelDrawing',
    LineToolBrush: 'Brush',
    LineToolHighlighter: 'Highlighter',
    LineToolMeasure: 'Measure',
    LineToolPosition: 'LongPosition',
    LineToolLongPosition: 'LongPosition',
    LineToolShortPosition: 'ShortPosition',
    LineToolXABCDPattern: 'XABCDPattern',
    LineToolHeadAndShoulders: 'HeadShoulders',
};

function tvType(raw: any): string {
    const type = String(raw?.type || raw?.toolType || raw?.name || '');
    if (TV_TYPE_MAP[type]) return TV_TYPE_MAP[type];
    const lower = type.toLowerCase();
    if (lower.includes('trendline') || lower.includes('trend_line')) {
        return 'TrendLine';
    }
    if (lower.includes('horizontal')) return 'HorizontalLine';
    if (lower.includes('vertical')) return 'VerticalLine';
    if (lower.includes('rectangle') || lower.includes('box')) return 'Box';
    if (lower.includes('fib') && lower.includes('ext')) {
        return 'FibonacciExtension';
    }
    if (lower.includes('fib')) return 'FibonacciRetracement';
    if (lower.includes('channel')) return 'ParallelChannel';
    if (lower.includes('ellipse')) return 'Ellipse';
    if (lower.includes('text')) return 'TextDrawing';
    if (lower.includes('brush')) return 'Brush';
    return String(raw?.type || '');
}

/** 解析 TradingView 风格画线 JSON（sources / shapes / drawings / 数组）✓ */
export function parseTradingViewDrawings(text: string): DrawingIoItem[] {
    const raw = String(text || '').trim();
    if (!raw) return [];
    let parsed: any;
    try { parsed = JSON.parse(raw); } catch { return []; }
    const sources: any[] = [];
    const collect = (value: any) => {
        if (!value) return;
        if (Array.isArray(value)) {
            for (const row of value) sources.push(row);
            return;
        }
        if (Array.isArray(value.sources)) {
            for (const row of value.sources) sources.push(row);
            return;
        }
        if (Array.isArray(value.drawings)) {
            for (const row of value.drawings) sources.push(row);
            return;
        }
        if (Array.isArray(value.shapes)) {
            for (const row of value.shapes) sources.push(row);
            return;
        }
    };
    if (Array.isArray(parsed)) {
        for (const row of parsed) sources.push(row);
    } else if (parsed && typeof parsed === 'object') {
        collect(parsed);
        if (Array.isArray(parsed.charts)) {
            for (const chart of parsed.charts) collect(chart);
        }
        if (parsed.layout && typeof parsed.layout === 'object') {
            collect(parsed.layout);
        }
    }
    if (!sources.length) return [];
    const out: DrawingIoItem[] = [];
    for (const source of sources) {
        if (!source || typeof source !== 'object') continue;
        const type = tvType(source);
        if (!type) continue;
        const rawPoints = Array.isArray(source.points) ? source.points
            : (Array.isArray(source.point) ? [source.point] : []);
        let points = rawPoints.map(tvPoint).filter(Boolean) as any[];
        if (!points.length && source.point) {
            const one = tvPoint(source.point);
            if (one) points = [one];
        }
        if (!points.length) continue;
        // ParallelChannel 需要 3 点；TV 只给两条基线时补一个偏移点
        if (type === 'ParallelChannel' && points.length === 2) {
            const p1 = points[0], p2 = points[1];
            points = [p1, p2, { ...p2, price: Number(p2.price) * 1.01 }];
        }
        if (type === 'FibonacciExtension' && points.length === 2) {
            points.push({ ...points[1], price: Number(points[1].price) * 1.01 });
        }
        const opts: Record<string, any> = {};
        const style = source.style || source.options || {};
        const color = String(style.color || source.color
            || source.lineColor || '');
        if (color) opts.lineColor = color;
        const width = Number(style.linewidth ?? style.width
            ?? source.linewidth ?? source.width);
        if (Number.isFinite(width) && width > 0) opts.width = width;
        const lineStyle = Number(style.linestyle ?? style.lineStyle
            ?? source.lineStyle);
        if (Number.isFinite(lineStyle)) opts.lineStyle = lineStyle;
        const text = source.text ?? style.text ?? source.label;
        if (text !== undefined && text !== null && String(text) !== '') {
            opts.text = String(text);
        }
        const fill = style.backgroundColor ?? style.fillColor
            ?? source.backgroundColor;
        if (fill) {
            opts.fillColor = String(fill);
            opts.backgroundColor = String(fill);
        }
        const font = Number(style.fontSize ?? source.fontSize);
        if (Number.isFinite(font) && font > 0) opts.fontSize = font;
        if (source.name && !opts.text) opts.name = String(source.name);
        opts.tags = ['imported', 'tradingview'];
        const item: DrawingIoItem = {
            type, points, options: opts,
        };
        if (source.id !== undefined) item.id = String(source.id);
        if (source.filled === true || source.hidden === true) {
            item.hidden = true;
        }
        out.push(item);
    }
    return out;
}

/** 导出 TradingView 兼容 JSON（尽量保留线型 / 颜色 / 点位）✓ */
export function exportTradingViewDrawings(items: DrawingIoItem[]): string {
    const reverse: Record<string, string> = {
        TrendLine: 'LineToolTrendLine', ExtendedLine: 'LineToolExtended',
        HorizontalLine: 'LineToolHorizontalLine',
        RayLine: 'LineToolHorizontalRay',
        VerticalLine: 'LineToolVerticalLine', CrossLine: 'LineToolCrossLine',
        Box: 'LineToolRectangle', Triangle: 'LineToolTriangle',
        Arrow: 'LineToolArrow', Ellipse: 'LineToolEllipse',
        Circle: 'LineToolCircle', ParallelChannel: 'LineToolParallelChannel',
        FibonacciRetracement: 'LineToolFibRetracement',
        FibonacciExtension: 'LineToolFibExtension',
        FibChannel: 'LineToolFibChannel', FibTimeZone: 'LineToolFibTimeZone',
        GannFan: 'LineToolGannFan', TextDrawing: 'LineToolText',
        NoteDrawing: 'LineToolNote', CalloutDrawing: 'LineToolCallout',
        PriceLabelDrawing: 'LineToolPriceLabel', Brush: 'LineToolBrush',
        Highlighter: 'LineToolHighlighter', Measure: 'LineToolMeasure',
        LongPosition: 'LineToolLongPosition',
        ShortPosition: 'LineToolShortPosition',
        XABCDPattern: 'LineToolXABCDPattern',
        HeadShoulders: 'LineToolHeadAndShoulders',
    };
    const sources = (items || []).filter((item) => item && item.type)
        .map((item) => {
            const options = item.options || {};
            const points = (item.points || []).map((point: any) => ({
                time: point?.time, price: point?.price,
            }));
            return {
                id: item.id,
                type: reverse[item.type] || item.type,
                points,
                style: {
                    color: options.lineColor,
                    linewidth: options.width,
                    linestyle: options.lineStyle,
                    backgroundColor: options.fillColor
                        || options.backgroundColor,
                    fontSize: options.fontSize,
                },
                text: options.text,
                name: options.name || item.name,
            };
        });
    return JSON.stringify({
        format: 'tradingview-drawings',
        version: 1,
        exportedAt: new Date().toISOString(),
        sources,
    }, null, 2);
}

function htmlEscape(value: unknown): string {
    return String(value ?? '').replace(/&/g, '&amp;')
        .replace(/</g, '&lt;').replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;');
}

/** 生成可打印 / 另存 PDF 的画线报告 HTML ✓ */
export function exportDrawingsReportHtml(
    items: DrawingIoItem[], meta: Record<string, any> = {},
): string {
    const rows = (items || []).map((item, index) => {
        const opts = item.options || {};
        const pts = (item.points || []).map((p: any) => {
            const time = p?.time ?? p?.logical ?? '';
            const price = Number(p?.price);
            return `${time}@${Number.isFinite(price)
                ? price.toPrecision(8).replace(/\.?0+$/, '') : '--'}`;
        }).join(' → ');
        return `<tr>
<td>${index + 1}</td>
<td>${htmlEscape(item.type)}</td>
<td>${htmlEscape(opts.name || item.name || opts.text || '')}</td>
<td>${htmlEscape(opts.group || '')}</td>
<td>${htmlEscape((opts.tags || []).join(', '))}</td>
<td>${htmlEscape(pts)}</td>
<td>${htmlEscape(opts.lineColor || '')}</td>
</tr>`;
    }).join('\n');
    const title = htmlEscape(meta.title || 'minibt desk 画线报告');
    const generated = new Date().toLocaleString('zh-CN', { hour12: false });
    return `<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"/>
<title>${title}</title>
<style>
body { font-family: -apple-system, "Segoe UI", sans-serif; margin: 24px; color: #1f2328; }
h1 { font-size: 20px; margin: 0 0 6px; }
.meta { color: #666; font-size: 12px; margin-bottom: 16px; }
table { border-collapse: collapse; width: 100%; font-size: 12px; }
th, td { border: 1px solid #d0d7de; padding: 6px 8px; text-align: left; vertical-align: top; }
th { background: #f6f8fa; }
@media print { body { margin: 12mm; } button { display: none; } }
</style></head><body>
<h1>${title}</h1>
<div class="meta">${htmlEscape(meta.symbol || '')}
${meta.cycle ? ` · 周期 ${htmlEscape(meta.cycle)}` : ''}
 · 共 ${(items || []).length} 条 · 生成于 ${htmlEscape(generated)}</div>
<table><thead><tr><th>#</th><th>类型</th><th>名称 / 文字</th><th>分组</th><th>标签</th><th>锚点</th><th>颜色</th></tr></thead>
<tbody>${rows || '<tr><td colspan="7">当前没有画线</td></tr>'}</tbody></table>
${meta.print === false ? '' : '<p><button onclick="window.print()">打印 / 另存 PDF</button></p>'}
</body></html>`;
}
