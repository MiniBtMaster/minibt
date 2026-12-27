/** 第 6 轮 Item 3：画线回放（逐根出现）与历史验证统计 ✓ */
export interface ReplayBar {
    time: number;
    open: number;
    high: number;
    low: number;
    close: number;
    volume?: number;
}

export interface ReplayPoint {
    time?: number | string;
    logical?: number;
    price?: number;
    [key: string]: any;
}

export interface ReplayDrawingItem {
    id?: string;
    type?: string;
    _type?: string;
    name?: string;
    points?: ReplayPoint[];
    options?: Record<string, any>;
    [key: string]: any;
}

export interface DrawingPerformance {
    id: string;
    type: string;
    label: string;
    readyTime: number | null;
    barsAfter: number;
    touched: boolean;
    touches: number;
    breakoutsUp: number;
    breakoutsDown: number;
    falseBreakouts: number;
    retests: number;
    maxUpPct: number;
    maxDownPct: number;
    summary: string;
}

function toSeconds(value: unknown): number | null {
    const n = Number(value);
    if (!Number.isFinite(n) || n <= 0) return null;
    return n > 1e12 ? n / 1000 : n;
}

export function itemType(item: ReplayDrawingItem): string {
    return String(item?.type || item?._type || '');
}

export function anchorTimes(item: ReplayDrawingItem): number[] {
    const out: number[] = [];
    for (const point of item?.points || []) {
        if (!point) continue;
        const t = toSeconds(point.time);
        if (t !== null) out.push(t);
    }
    return out;
}

/** 画线全部锚点确认的时间（最早可完整显示的时刻）✓ */
export function drawingReadyTime(item: ReplayDrawingItem): number | null {
    const times = anchorTimes(item);
    if (!times.length) return null;
    return Math.max(...times);
}

export interface ReplayClipResult {
    visible: ReplayDrawingItem[];
    partial: ReplayDrawingItem[];
    hidden: number;
}

function lineValueAt(item: ReplayDrawingItem, bar: ReplayBar,
                     bars: ReplayBar[]): number | null {
    const type = itemType(item);
    const points = item?.points || [];
    const p1 = points[0];
    const p2 = points[1];
    if (!p1 || !Number.isFinite(Number(p1.price))) return null;
    if (type === 'HorizontalLine') return Number(p1.price);
    if (!p2 || !Number.isFinite(Number(p2.price))) return null;
    const price1 = Number(p1.price), price2 = Number(p2.price);
    const t1 = toSeconds(p1.time);
    const t2 = toSeconds(p2.time);
    const bt = Number(bar.time);
    if (t1 !== null && t2 !== null && t2 !== t1) {
        const k = (bt - t1) / (t2 - t1);
        if (type === 'TrendLine' && (k < 0 || k > 1)) return null;
        if ((type === 'RayLine' || type === 'ExtendedLine') && k < 0) {
            return null;
        }
        return price1 + (price2 - price1) * k;
    }
    const idx = bars.findIndex((row) => Number(row.time) === bt);
    const l1 = Number(p1.logical);
    const l2 = Number(p2.logical);
    if (idx >= 0 && Number.isFinite(l1) && Number.isFinite(l2)
            && l2 !== l1) {
        const k = (idx - l1) / (l2 - l1);
        if (type === 'TrendLine' && (k < 0 || k > 1)) return null;
        if ((type === 'RayLine' || type === 'ExtendedLine') && k < 0) {
            return null;
        }
        return price1 + (price2 - price1) * k;
    }
    return null;
}

function itemPriceRange(item: ReplayDrawingItem): [number, number] | null {
    const prices = (item?.points || []).map((point) =>
        Number(point?.price)).filter((value) => Number.isFinite(value));
    if (!prices.length) return null;
    return [Math.min(...prices), Math.max(...prices)];
}

/** 回放截断：readyTime <= cutoff 才显示；支持双点线端点裁剪 ✓ */
export function clipDrawingsForReplay(
    items: ReplayDrawingItem[], cutoff: number | null | undefined,
    mode: 'anchor' | 'progressive' = 'anchor',
): ReplayClipResult {
    const all = Array.isArray(items) ? items : [];
    const limit = toSeconds(cutoff);
    if (limit === null) return { visible: all.slice(), partial: [],
        hidden: 0 };
    const visible: ReplayDrawingItem[] = [];
    const partial: ReplayDrawingItem[] = [];
    let hidden = 0;
    for (const item of all) {
        const times = anchorTimes(item);
        if (!times.length) { visible.push(item); continue; }
        const ready = Math.max(...times);
        if (ready <= limit) { visible.push(item); continue; }
        const points = item.points || [];
        const p1 = points[0], p2 = points[1];
        const t1 = toSeconds(p1?.time), t2 = toSeconds(p2?.time);
        if (mode === 'progressive' && points.length === 2
                && t1 !== null && t2 !== null && t1 <= limit && t2 > limit) {
            const k = (limit - t1) / (t2 - t1);
            const price = Number(p1.price) + (Number(p2.price)
                - Number(p1.price)) * k;
            const logical = Number.isFinite(Number(p1.logical))
                && Number.isFinite(Number(p2.logical))
                ? Number(p1.logical) + (Number(p2.logical)
                    - Number(p1.logical)) * k
                : p1.logical;
            partial.push({
                ...item,
                points: [
                    { ...p1 },
                    { ...p2, time: limit, price, logical },
                ],
            });
            continue;
        }
        hidden += 1;
    }
    return { visible, partial, hidden };
}

/** 单条画线在后续 K 线上的触碰 / 突破 / 假突破 / 回踩 / 最大有利不利波动 ✓ */
export function verifyDrawingPerformance(
    item: ReplayDrawingItem, bars: ReplayBar[],
    tolerancePct = 0.001,
): DrawingPerformance {
    const type = itemType(item);
    const label = String(item?.options?.name || item?.name
        || item?.id || type || '画线');
    const readyTime = drawingReadyTime(item);
    const sorted = (bars || []).slice().sort((a, b) =>
        Number(a.time) - Number(b.time));
    const after = readyTime === null ? sorted
        : sorted.filter((bar) => Number(bar.time) > readyTime);
    let touches = 0, breakoutsUp = 0, breakoutsDown = 0;
    let falseBreakouts = 0, retests = 0;
    let maxUpPct = 0, maxDownPct = 0;
    const range = itemPriceRange(item);
    let firstBreakIndex = -1;
    let sideBefore = 0;
    for (let i = 0; i < after.length; i += 1) {
        const bar = after[i];
        const line = lineValueAt(item, bar, sorted);
        if (line !== null && Number.isFinite(line)) {
            const tol = Math.abs(line) * tolerancePct;
            const hit = bar.low - tol <= line && bar.high + tol >= line;
            if (hit) {
                touches += 1;
                if (firstBreakIndex >= 0) retests += 1;
            }
            const side = bar.close > line + tol ? 1
                : (bar.close < line - tol ? -1 : 0);
            if (side !== 0 && sideBefore !== 0 && side !== sideBefore) {
                if (side > 0) breakoutsUp += 1;
                else breakoutsDown += 1;
                if (firstBreakIndex < 0) firstBreakIndex = i;
            }
            if (side !== 0 && sideBefore === 0) {
                const prevSide = i > 0 ? (after[i - 1].close > line ? 1
                    : (after[i - 1].close < line ? -1 : 0)) : 0;
                if (prevSide !== 0 && prevSide !== side) {
                    if (side > 0) breakoutsUp += 1;
                    else breakoutsDown += 1;
                    if (firstBreakIndex < 0) firstBreakIndex = i;
                }
            }
            if (side !== 0) sideBefore = side;
            if (firstBreakIndex >= 0 && i > firstBreakIndex
                    && i <= firstBreakIndex + 6) {
                const sideAtBreak = breakoutsUp >= breakoutsDown ? 1 : -1;
                if (side !== sideAtBreak && side !== 0) {
                    falseBreakouts += 1;
                    firstBreakIndex = -1;
                }
            }
        } else if (range) {
            const [lo, hi] = range;
            const tol = Math.max(Math.abs(hi), 1) * tolerancePct;
            if (bar.low - tol <= hi && bar.high + tol >= lo) touches += 1;
        }
        if (line !== null && Number.isFinite(line) && line !== 0) {
            maxUpPct = Math.max(maxUpPct,
                (bar.high - line) / Math.abs(line) * 100);
            maxDownPct = Math.max(maxDownPct,
                (line - bar.low) / Math.abs(line) * 100);
        } else if (range) {
            const mid = (range[0] + range[1]) / 2;
            if (!(mid > 0)) continue;
            maxUpPct = Math.max(maxUpPct, (bar.high - mid) / mid * 100);
            maxDownPct = Math.max(maxDownPct, (mid - bar.low) / mid * 100);
        }
    }
    const summary = `${label}：${after.length} 根 · 触碰 ${touches}`
        + ` · 突破 ${breakoutsUp}/${breakoutsDown}`
        + ` · 假突破 ${falseBreakouts} · 回踩 ${retests}`;
    return {
        id: String(item?.id || ''), type, label, readyTime,
        barsAfter: after.length, touched: touches > 0, touches,
        breakoutsUp, breakoutsDown, falseBreakouts, retests,
        maxUpPct: Number(maxUpPct.toFixed(2)),
        maxDownPct: Number(maxDownPct.toFixed(2)), summary,
    };
}

export function verifyDrawingsPerformance(
    items: ReplayDrawingItem[], bars: ReplayBar[], tolerancePct = 0.001,
): {
    rows: DrawingPerformance[];
    summary: {
        total: number; touched: number; breakouts: number;
        falseBreakouts: number; retests: number;
    };
} {
    const rows = (items || []).map((item) =>
        verifyDrawingPerformance(item, bars, tolerancePct));
    return {
        rows,
        summary: {
            total: rows.length,
            touched: rows.filter((row) => row.touched).length,
            breakouts: rows.reduce((sum, row) =>
                sum + row.breakoutsUp + row.breakoutsDown, 0),
            falseBreakouts: rows.reduce((sum, row) =>
                sum + row.falseBreakouts, 0),
            retests: rows.reduce((sum, row) => sum + row.retests, 0),
        },
    };
}


function csvCell(value: unknown): string {
    const text = String(value ?? '');
    return /[",\n\r]/.test(text)
        ? `"${text.replace(/"/g, '""')}"` : text;
}

function htmlEscape(value: unknown): string {
    return String(value ?? '').replace(/&/g, '&amp;')
        .replace(/</g, '&lt;').replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;');
}

/** 最后一轮 Item 3：回放复盘 CSV / JSON / HTML 报告 + PI 文本模板 ✓ */
export function replayReportCsv(
    items: ReplayDrawingItem[], bars: ReplayBar[],
    tolerancePct = 0.001,
): string {
    const report = verifyDrawingsPerformance(items, bars, tolerancePct);
    const header = ['id', 'type', 'label', 'readyTime', 'barsAfter',
        'touches', 'breakoutsUp', 'breakoutsDown', 'falseBreakouts',
        'retests', 'maxUpPct', 'maxDownPct', 'summary'];
    const lines = [header.join(',')];
    for (const row of report.rows) {
        lines.push([
            row.id, row.type, row.label, row.readyTime ?? '',
            row.barsAfter, row.touches, row.breakoutsUp, row.breakoutsDown,
            row.falseBreakouts, row.retests, row.maxUpPct, row.maxDownPct,
            row.summary,
        ].map(csvCell).join(','));
    }
    return lines.join('\n');
}

export function replayReportJson(
    items: ReplayDrawingItem[], bars: ReplayBar[],
    meta: Record<string, any> = {}, tolerancePct = 0.001,
): string {
    const report = verifyDrawingsPerformance(items, bars, tolerancePct);
    return JSON.stringify({
        format: 'minibt-drawing-replay-report',
        version: 1,
        exportedAt: new Date().toISOString(),
        ...meta,
        summary: report.summary,
        rows: report.rows,
    }, null, 2);
}

export function replayReportHtml(
    items: ReplayDrawingItem[], bars: ReplayBar[],
    meta: Record<string, any> = {}, tolerancePct = 0.001,
): string {
    const report = verifyDrawingsPerformance(items, bars, tolerancePct);
    const rows = report.rows.map((row) => `<tr>
<td>${htmlEscape(row.label)}</td><td>${htmlEscape(row.type)}</td>
<td>${row.readyTime ?? ''}</td><td>${row.barsAfter}</td>
<td>${row.touches}</td><td>${row.breakoutsUp}/${row.breakoutsDown}</td>
<td>${row.falseBreakouts}</td><td>${row.retests}</td>
<td>${row.maxUpPct}% / ${row.maxDownPct}%</td>
</tr>`).join('\n');
    const title = htmlEscape(meta.title || '画线回放复盘报告');
    return `<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"/><title>${title}</title>
<style>
body{font-family:-apple-system,"Segoe UI",sans-serif;margin:24px;color:#1f2328}
h1{font-size:20px;margin:0 0 6px}.meta{color:#666;font-size:12px;margin-bottom:12px}
.summary{background:#f6f8fa;padding:8px 12px;border-radius:6px;margin-bottom:14px;font-size:12px}
table{border-collapse:collapse;width:100%;font-size:12px}
th,td{border:1px solid #d0d7de;padding:6px 8px;text-align:left}
th{background:#f6f8fa}@media print{body{margin:12mm}button{display:none}}
</style></head><body>
<h1>${title}</h1>
<div class="meta">${htmlEscape(meta.symbol || '')}${meta.cycle
        ? ` · 周期 ${htmlEscape(meta.cycle)}` : ''} · 生成于 ${
        htmlEscape(new Date().toLocaleString('zh-CN', { hour12: false }))}</div>
<div class="summary">共 ${report.summary.total} 条画线 · 触碰 ${report.summary.touched}
 · 突破 ${report.summary.breakouts} · 假突破 ${report.summary.falseBreakouts}
 · 回踩 ${report.summary.retests}</div>
<table><thead><tr><th>名称</th><th>类型</th><th>确认时间</th><th>后续 K 线</th>
<th>触碰</th><th>突破(上/下)</th><th>假突破</th><th>回踩</th><th>最大波动(上/下)</th>
</tr></thead><tbody>${rows || '<tr><td colspan="9">没有画线</td></tr>'}</tbody></table>
<p><button onclick="window.print()">打印 / 另存 PDF</button></p>
</body></html>`;
}

/** 可直接贴给 PI 助手的复盘模板文本 ✓ */
export function replayStatsTemplate(
    items: ReplayDrawingItem[], bars: ReplayBar[],
    meta: Record<string, any> = {}, tolerancePct = 0.001,
): string {
    const report = verifyDrawingsPerformance(items, bars, tolerancePct);
    const lines = [
        `【画线回放复盘】${String(meta.symbol || '')}`
            + `${meta.cycle ? ` · ${meta.cycle}` : ''}`,
        `汇总：共 ${report.summary.total} 条 · 触碰 ${report.summary.touched}`
            + ` · 突破 ${report.summary.breakouts}`
            + ` · 假突破 ${report.summary.falseBreakouts}`
            + ` · 回踩 ${report.summary.retests}`,
    ];
    for (const row of report.rows.slice(0, 30)) {
        lines.push(`- ${row.summary}`
            + ` · 最大上/下 ${row.maxUpPct}%/${row.maxDownPct}%`);
    }
    lines.push('请基于以上画线表现，给出：有效画线类型、主要失效原因、'
        + '下一步可执行的交易计划与风险控制建议。');
    return lines.join('\n');
}
