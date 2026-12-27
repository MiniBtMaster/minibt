/** 第 6 轮 Item 2：自动结构识别（趋势线 / 通道 / 双顶底 / 头肩 / 三角 / 旗形 / 杯柄 / BOS·CHoCH）✓ */
import { ct } from '../desk/chart-text-i18n';
export interface StructureBar {
    time: number;
    open: number;
    high: number;
    low: number;
    close: number;
    volume?: number;
}

export interface StructurePoint {
    time: number;
    logical: number;
    price: number;
}

export interface GeneratedDrawing {
    type: string;
    points: StructurePoint[];
    options: Record<string, any>;
}

export interface DetectedStructure {
    id: string;
    kind: string;
    label: string;
    direction: 'bullish' | 'bearish' | 'neutral';
    confidence: number;
    from: number;
    to: number;
    summary: string;
    drawings: GeneratedDrawing[];
}

interface Swing {
    index: number;
    time: number;
    price: number;
    kind: 'high' | 'low';
}

function finite(value: unknown, fallback = 0): number {
    const n = Number(value);
    return Number.isFinite(n) ? n : fallback;
}

function pointOf(bar: StructureBar, price: number, index: number):
        StructurePoint {
    return { time: finite(bar.time), logical: index,
        price: finite(price) };
}

function fmt(value: number): string {
    if (!Number.isFinite(value)) return '--';
    const abs = Math.abs(value);
    if (abs >= 1000) return value.toFixed(0);
    if (abs >= 10) return value.toFixed(2);
    return value.toFixed(4).replace(/0+$/, '').replace(/\.$/, '');
}

export function findSwingPivots(
    bars: StructureBar[], strength = 2,
): Swing[] {
    const out: Swing[] = [];
    const radius = Math.max(1, Math.floor(Number(strength) || 2));
    const rows = Array.isArray(bars) ? bars : [];
    for (let i = radius; i < rows.length - radius; i += 1) {
        const raw = rows[i];
        if (!raw) continue;
        const high = finite(raw.high), low = finite(raw.low);
        if (!(high > 0) && !(low > 0)) continue;
        let isHigh = true, isLow = true;
        for (let j = i - radius; j <= i + radius; j += 1) {
            if (j === i) continue;
            const other = rows[j];
            if (!other) continue;
            if (finite(other.high) > high) isHigh = false;
            if (finite(other.low) < low) isLow = false;
        }
        if (isHigh) {
            out.push({ index: i, time: finite(raw.time), price: high,
                kind: 'high' });
        }
        if (isLow) {
            out.push({ index: i, time: finite(raw.time), price: low,
                kind: 'low' });
        }
    }
    return out;
}

function pctDiff(a: number, b: number): number {
    const base = Math.max(Math.abs(a), Math.abs(b), 1e-9);
    return Math.abs(a - b) / base;
}

function detectTrend(bars: StructureBar[], swings: Swing[]):
        DetectedStructure[] {
    const out: DetectedStructure[] = [];
    const highs = swings.filter((s) => s.kind === 'high').slice(-4);
    const lows = swings.filter((s) => s.kind === 'low').slice(-4);
    const tryLine = (points: Swing[], direction: 'bullish' | 'bearish') => {
        if (points.length < 2) return;
        const a = points[points.length - 2];
        const b = points[points.length - 1];
        if (b.time <= a.time) return;
        const rising = b.price > a.price;
        if ((direction === 'bullish' && !rising)
                || (direction === 'bearish' && rising)) return;
        const opts = {
            lineColor: direction === 'bullish' ? '#26a69a' : '#ef5350',
            width: 2,
            name: direction === 'bullish' ? ct('上升趋势线') : ct('下降趋势线'),
            group: ct('自动结构'),
            tags: ['auto', 'structure', 'trend'],
            autoStructure: true,
        };
        out.push({
            id: `struct-trend-${a.index}-${b.index}`,
            kind: 'trendline',
            label: direction === 'bullish' ? ct('上升趋势线') : ct('下降趋势线'),
            direction,
            confidence: 0.72,
            from: a.time, to: b.time,
            summary: ct(`连接 ${a.time} → ${b.time} (${fmt(a.price)} → ${fmt(b.price)})`),
            drawings: [{ type: 'TrendLine', points: [
                pointOf(bars[a.index], a.price, a.index),
                pointOf(bars[b.index], b.price, b.index),
            ], options: opts }],
        });
    };
    tryLine(lows, 'bullish');
    tryLine(highs, 'bearish');
    // 水平支撑 / 阻力（两个相近摆动点）
    const equalHigh = highs.length >= 2
        ? [highs[0], highs[highs.length - 1]] : [];
    if (equalHigh.length === 2
            && pctDiff(equalHigh[0].price, equalHigh[1].price) <= 0.008) {
        const a = equalHigh[0], b = equalHigh[1];
        out.push({
            id: `struct-sr-${a.index}-${b.index}`,
            kind: 'support-resistance',
            label: ct('水平阻力'), direction: 'bearish', confidence: 0.68,
            from: a.time, to: b.time,
            summary: ct(`阻力 ${fmt((a.price + b.price) / 2)}`),
            drawings: [{ type: 'HorizontalLine', points: [
                pointOf(bars[b.index], (a.price + b.price) / 2, b.index),
            ], options: { lineColor: '#ef5350', width: 2,
                text: ct('阻力'), group: ct('自动结构'),
                tags: ['auto', 'structure', 'sr'] } }],
        });
    }
    const equalLow = lows.length >= 2
        ? [lows[0], lows[lows.length - 1]] : [];
    if (equalLow.length === 2
            && pctDiff(equalLow[0].price, equalLow[1].price) <= 0.008) {
        const a = equalLow[0], b = equalLow[1];
        out.push({
            id: `struct-sup-${a.index}-${b.index}`,
            kind: 'support-resistance',
            label: ct('水平支撑'), direction: 'bullish', confidence: 0.68,
            from: a.time, to: b.time,
            summary: ct(`支撑 ${fmt((a.price + b.price) / 2)}`),
            drawings: [{ type: 'HorizontalLine', points: [
                pointOf(bars[b.index], (a.price + b.price) / 2, b.index),
            ], options: { lineColor: '#26a69a', width: 2,
                text: ct('支撑'), group: ct('自动结构'),
                tags: ['auto', 'structure', 'sr'] } }],
        });
    }
    return out;
}

function detectChannel(bars: StructureBar[], swings: Swing[]):
        DetectedStructure[] {
    const highs = swings.filter((s) => s.kind === 'high');
    const lows = swings.filter((s) => s.kind === 'low');
    if (highs.length < 2 || lows.length < 2) return [];
    const h1 = highs[highs.length - 2], h2 = highs[highs.length - 1];
    const l1 = lows[lows.length - 2], l2 = lows[lows.length - 1];
    if (!(h2.time > h1.time) || !(l2.time > l1.time)) return [];
    const dh = (h2.price - h1.price) / Math.max(h2.time - h1.time, 1);
    const dl = (l2.price - l1.price) / Math.max(l2.time - l1.time, 1);
    const dir = dh + dl >= 0 ? 'bullish' : 'bearish';
    if ((dh >= 0) !== (dl >= 0) && Math.abs(dh - dl) > 1e-6) {
        // 明显收敛 / 发散不是平行通道
    }
    const midPrice = (l1.price + l2.price) / 2;
    const upperPrice = (h1.price + h2.price) / 2;
    const width = Math.max(upperPrice - midPrice, 0);
    if (!(width > 0)) return [];
    const p1 = pointOf(bars[l1.index], l1.price, l1.index);
    const p2 = pointOf(bars[l2.index], l2.price, l2.index);
    const p3 = pointOf(bars[h2.index], l2.price + width, h2.index);
    return [{
        id: `struct-channel-${l1.index}-${h2.index}`,
        kind: 'channel', label: dir === 'bullish' ? ct('上升通道') : ct('下降通道'),
        direction: dir, confidence: 0.66,
        from: Math.min(l1.time, h1.time), to: Math.max(l2.time, h2.time),
        summary: ct(`通道宽度 ${fmt(width)}`),
        drawings: [{ type: 'ParallelChannel',
            points: [p1, p2, p3],
            options: { group: ct('自动结构'), width: 2,
                lineColor: dir === 'bullish' ? '#26a69a' : '#ef5350',
                fillColor: dir === 'bullish'
                    ? 'rgba(38,166,154,.10)' : 'rgba(239,83,80,.10)',
                tags: ['auto', 'structure', 'channel'] } }],
    }];
}

function detectDoublePatterns(bars: StructureBar[], swings: Swing[]):
        DetectedStructure[] {
    const out: DetectedStructure[] = [];
    const highs = swings.filter((s) => s.kind === 'high');
    const lows = swings.filter((s) => s.kind === 'low');
    const pair = (rows: Swing[], kind: 'double-top' | 'double-bottom') => {
        if (rows.length < 2) return;
        const a = rows[rows.length - 2], b = rows[rows.length - 1];
        if (b.time <= a.time || b.index - a.index < 2) return;
        if (pctDiff(a.price, b.price) > 0.012) return;
        const between = bars.slice(a.index + 1, b.index);
        if (!between.length) return;
        const neck = kind === 'double-top'
            ? Math.min(...between.map((bar) => finite(bar.low)))
            : Math.max(...between.map((bar) => finite(bar.high)));
        const level = (a.price + b.price) / 2;
        const label = kind === 'double-top' ? ct('双顶') : ct('双底');
        const options = {
            group: ct('自动结构'), width: 2,
            lineColor: kind === 'double-top' ? '#ef5350' : '#26a69a',
            fillColor: kind === 'double-top'
                ? 'rgba(239,83,80,.12)' : 'rgba(38,166,154,.12)',
            text: label, tags: ['auto', 'structure', kind],
        };
        out.push({
            id: `struct-${kind}-${a.index}-${b.index}`,
            kind, label,
            direction: kind === 'double-top' ? 'bearish' : 'bullish',
            confidence: 0.7, from: a.time, to: b.time,
            summary: ct(`${label} ${fmt(level)} · 颈线 ${fmt(neck)}`),
            drawings: [
                { type: 'Box', points: [
                    pointOf(bars[a.index], Math.min(level, neck), a.index),
                    pointOf(bars[b.index], Math.max(level, neck), b.index),
                ], options },
                { type: 'HorizontalLine', points: [
                    pointOf(bars[b.index], neck, b.index),
                ], options: { group: ct('自动结构'), lineColor: '#f5a623',
                    lineStyle: 2, width: 1, text: ct('颈线'),
                    tags: ['auto', 'structure'] } },
            ],
        });
    };
    pair(highs, 'double-top');
    pair(lows, 'double-bottom');
    return out;
}

function detectHeadShoulders(bars: StructureBar[], swings: Swing[]):
        DetectedStructure[] {
    const highs = swings.filter((s) => s.kind === 'high');
    const lows = swings.filter((s) => s.kind === 'low');
    if (highs.length < 3 || lows.length < 2) return [];
    const triple = highs.slice(-3);
    const [ls, h, rs] = triple;
    if (!(h.price > ls.price && h.price > rs.price)) return [];
    if (pctDiff(ls.price, rs.price) > 0.035) return [];
    const neckLeft = lows.filter((s) => s.index > ls.index
        && s.index < h.index).pop();
    const neckRight = lows.filter((s) => s.index > h.index
        && s.index < rs.index).pop();
    const lowBefore = lows.filter((s) => s.index < ls.index).pop();
    const lowAfter = lows.filter((s) => s.index > rs.index)[0];
    const neckPrice = neckLeft && neckRight
        ? (neckLeft.price + neckRight.price) / 2
        : Math.min(...bars.slice(ls.index, rs.index + 1)
            .map((bar) => finite(bar.low)));
    const leftBar = bars[Math.max(0, (lowBefore?.index ?? 0))];
    const rightBar = bars[Math.min(bars.length - 1,
        lowAfter?.index ?? rs.index + 1)];
    const points = [
        pointOf(leftBar, lowBefore?.price ?? ls.price * 0.98,
            lowBefore?.index ?? 0),
        pointOf(bars[ls.index], ls.price, ls.index),
        pointOf(bars[neckLeft?.index ?? h.index - 1], neckPrice,
            neckLeft?.index ?? h.index - 1),
        pointOf(bars[h.index], h.price, h.index),
        pointOf(bars[neckRight?.index ?? h.index + 1], neckPrice,
            neckRight?.index ?? h.index + 1),
        pointOf(bars[rs.index], rs.price, rs.index),
        pointOf(rightBar, lowAfter?.price ?? rs.price * 0.98,
            lowAfter?.index ?? rightBar ? bars.indexOf(rightBar) : rs.index),
    ];
    return [{
        id: `struct-hs-${ls.index}-${rs.index}`,
        kind: 'head-shoulders', label: ct('头肩顶'),
        direction: 'bearish', confidence: 0.66,
        from: ls.time, to: rs.time,
        summary: ct(`头肩顶 头 ${fmt(h.price)} 颈线 ${fmt(neckPrice)}`),
        drawings: [{
            type: 'HeadShoulders', points,
            options: { group: ct('自动结构'), width: 2,
                lineColor: '#ef5350', fillColor: 'rgba(239,83,80,.10)',
                tags: ['auto', 'structure', 'head-shoulders'] },
        }, {
            type: 'HorizontalLine',
            points: [pointOf(bars[rs.index], neckPrice, rs.index)],
            options: { group: ct('自动结构'), lineColor: '#f5a623',
                lineStyle: 2, width: 1, text: ct('颈线'),
                tags: ['auto', 'structure'] },
        }],
    }];
}

function detectTriangle(bars: StructureBar[], swings: Swing[]):
        DetectedStructure[] {
    const highs = swings.filter((s) => s.kind === 'high').slice(-3);
    const lows = swings.filter((s) => s.kind === 'low').slice(-3);
    if (highs.length < 2 || lows.length < 2) return [];
    const h1 = highs[0], h2 = highs[highs.length - 1];
    const l1 = lows[0], l2 = lows[lows.length - 1];
    const upperDown = h2.price < h1.price;
    const lowerUp = l2.price > l1.price;
    if (!(upperDown && lowerUp)) return [];
    const options = { group: ct('自动结构'), width: 2,
        lineColor: '#ab47bc', tags: ['auto', 'structure', 'triangle'] };
    return [{
        id: `struct-triangle-${h1.index}-${l2.index}`,
        kind: 'triangle', label: ct('对称三角形'),
        direction: 'neutral', confidence: 0.68,
        from: Math.min(h1.time, l1.time),
        to: Math.max(h2.time, l2.time),
        summary: ct(`高点下移 / 低点上移`),
        drawings: [
            { type: 'TrendLine', points: [
                pointOf(bars[h1.index], h1.price, h1.index),
                pointOf(bars[h2.index], h2.price, h2.index),
            ], options },
            { type: 'TrendLine', points: [
                pointOf(bars[l1.index], l1.price, l1.index),
                pointOf(bars[l2.index], l2.price, l2.index),
            ], options },
        ],
    }];
}

function detectFlag(bars: StructureBar[]):
        DetectedStructure[] {
    if (bars.length < 18) return [];
    const impulseBars = bars.slice(-18, -8);
    const flagBars = bars.slice(-8);
    const start = impulseBars[0], end = impulseBars[impulseBars.length - 1];
    if (!start || !end) return [];
    const impulsePct = (end.close - start.close) / Math.max(start.close, 1e-9);
    if (Math.abs(impulsePct) < 0.025) return [];
    const high = Math.max(...flagBars.map((b) => b.high));
    const low = Math.min(...flagBars.map((b) => b.low));
    const rangePct = (high - low) / Math.max(end.close, 1e-9);
    if (!(rangePct <= Math.abs(impulsePct) * 0.65)) return [];
    const dir = impulsePct > 0 ? 'bullish' : 'bearish';
    const lastIndex = bars.length - 1;
    return [{
        id: `struct-flag-${bars.length - 18}`,
        kind: 'flag', label: dir === 'bullish' ? ct('上升旗形') : ct('下降旗形'),
        direction: dir, confidence: 0.63,
        from: start.time, to: flagBars[flagBars.length - 1].time,
        summary: ct(`旗杆 ${(impulsePct * 100).toFixed(2)}% · 整理 ${(rangePct * 100).toFixed(2)}%`),
        drawings: [
            { type: 'TrendLine', points: [
                pointOf(start, start.close, bars.indexOf(start)),
                pointOf(end, end.close, bars.indexOf(end)),
            ], options: { group: ct('自动结构'), width: 2,
                lineColor: dir === 'bullish' ? '#26a69a' : '#ef5350',
                tags: ['auto', 'structure', 'flag'] } },
            { type: 'Box', points: [
                pointOf(flagBars[0], low, bars.indexOf(flagBars[0])),
                pointOf(flagBars[flagBars.length - 1], high, lastIndex),
            ], options: { group: ct('自动结构'),
                lineColor: '#f5a623',
                fillColor: 'rgba(245,166,35,.10)',
                text: ct('旗形'),
                tags: ['auto', 'structure', 'flag'] } },
        ],
    }];
}

function detectCupHandle(bars: StructureBar[]):
        DetectedStructure[] {
    if (bars.length < 24) return [];
    const rows = bars.slice(-32);
    const len = rows.length;
    const left = rows.slice(0, 5);
    const middle = rows.slice(7, Math.max(8, len - 7));
    const right = rows.slice(len - 9, len - 4);
    const handle = rows.slice(len - 4);
    if (!left.length || !middle.length || !right.length || !handle.length) {
        return [];
    }
    const leftHigh = Math.max(...left.map((b) => b.high));
    const rightHigh = Math.max(...right.map((b) => b.high));
    const cupLow = Math.min(...middle.map((b) => b.low));
    const handleLow = Math.min(...handle.map((b) => b.low));
    if (!(cupLow < Math.min(leftHigh, rightHigh) * 0.96)) return [];
    if (pctDiff(leftHigh, rightHigh) > 0.03) return [];
    if (!(handleLow > cupLow)) return [];
    const options = { group: ct('自动结构'), width: 2, lineColor: '#26a69a',
        fillColor: 'rgba(38,166,154,.10)', text: ct('杯柄'),
        tags: ['auto', 'structure', 'cup-handle'] };
    return [{
        id: `struct-cup-${rows[0].time}-${rows[len - 1].time}`,
        kind: 'cup-handle', label: ct('杯柄形态'),
        direction: 'bullish', confidence: 0.6,
        from: rows[0].time, to: rows[len - 1].time,
        summary: ct(`杯底 ${fmt(cupLow)} · 柄底 ${fmt(handleLow)}`),
        drawings: [{
            type: 'Box', points: [
                pointOf(rows[0], cupLow, bars.indexOf(rows[0])),
                pointOf(rows[len - 1], Math.max(leftHigh, rightHigh),
                    bars.indexOf(rows[len - 1])),
            ], options,
        }, {
            type: 'TrendLine', points: [
                pointOf(rows[0], leftHigh, bars.indexOf(rows[0])),
                pointOf(rows[len - 1], rightHigh,
                    bars.indexOf(rows[len - 1])),
            ], options: { group: ct('自动结构'), lineColor: '#26a69a',
                width: 1, lineStyle: 2,
                tags: ['auto', 'structure', 'cup-handle'] },
        }],
    }];
}

function detectBosChoch(bars: StructureBar[], swings: Swing[]):
        DetectedStructure[] {
    const out: DetectedStructure[] = [];
    const highs = swings.filter((s) => s.kind === 'high');
    const lows = swings.filter((s) => s.kind === 'low');
    if (bars.length < 10) return out;
    let trend = 0;
    for (const swing of highs.slice(-3)) {
        const after = bars.slice(swing.index + 1);
        const breakBar = after.find((bar) => finite(bar.close)
            > swing.price * 1.0005);
        if (!breakBar) continue;
        const idx = bars.indexOf(breakBar);
        const kind = trend < 0 ? 'CHoCH' : 'BOS';
        trend = 1;
        out.push({
            id: `struct-${kind.toLowerCase()}-up-${swing.index}`,
            kind: kind === 'CHoCH' ? 'choch' : 'bos',
            label: kind === 'CHoCH' ? ct('CHoCH 看涨') : ct('BOS 看涨'),
            direction: 'bullish', confidence: kind === 'BOS' ? 0.65 : 0.7,
            from: swing.time, to: breakBar.time,
            summary: ct(`${kind} 突破 ${fmt(swing.price)}`),
            drawings: [{
                type: 'TrendLine', points: [
                    pointOf(bars[swing.index], swing.price, swing.index),
                    pointOf(breakBar, finite(breakBar.high), idx),
                ], options: { group: ct('自动结构'), lineColor: '#26a69a',
                    width: 2, tags: ['auto', 'structure', kind.toLowerCase()] },
            }, {
                type: 'PriceLabelDrawing', points: [
                    pointOf(breakBar, finite(breakBar.high), idx),
                ], options: { group: ct('自动结构'), text: kind,
                    textColor: '#ffffff', backgroundColor: '#26a69a',
                    tags: ['auto', 'structure'] },
            }],
        });
        break;
    }
    for (const swing of lows.slice(-3)) {
        const after = bars.slice(swing.index + 1);
        const breakBar = after.find((bar) => finite(bar.close)
            < swing.price * 0.9995);
        if (!breakBar) continue;
        const idx = bars.indexOf(breakBar);
        const kind = trend > 0 ? 'CHoCH' : 'BOS';
        trend = -1;
        out.push({
            id: `struct-${kind.toLowerCase()}-down-${swing.index}`,
            kind: kind === 'CHoCH' ? 'choch' : 'bos',
            label: kind === 'CHoCH' ? ct('CHoCH 看跌') : ct('BOS 看跌'),
            direction: 'bearish', confidence: kind === 'BOS' ? 0.65 : 0.7,
            from: swing.time, to: breakBar.time,
            summary: ct(`${kind} 跌破 ${fmt(swing.price)}`),
            drawings: [{
                type: 'TrendLine', points: [
                    pointOf(bars[swing.index], swing.price, swing.index),
                    pointOf(breakBar, finite(breakBar.low), idx),
                ], options: { group: ct('自动结构'), lineColor: '#ef5350',
                    width: 2, tags: ['auto', 'structure', kind.toLowerCase()] },
            }, {
                type: 'PriceLabelDrawing', points: [
                    pointOf(breakBar, finite(breakBar.low), idx),
                ], options: { group: ct('自动结构'), text: kind,
                    textColor: '#ffffff', backgroundColor: '#ef5350',
                    tags: ['auto', 'structure'] },
            }],
        });
        break;
    }
    return out;
}

export interface StructureScanOptions {
    kinds?: string[];
    max?: number;
    sensitivity?: number;
    swingStrength?: number;
    minConfidence?: number;
}

export interface StructureFollowup {
    status: 'active' | 'triggered' | 'invalidated';
    label: string;
    lastPrice: number | null;
    distancePct: number | null;
}

/** 最后一轮 Item 5：已添加结构的后续状态跟踪 ✓ */
export function structureFollowupStatus(
    structure: Pick<DetectedStructure, 'direction' | 'drawings'>,
    bars: StructureBar[],
): StructureFollowup {
    const rows = bars || [];
    const last = rows.length ? finite(rows[rows.length - 1].close, NaN) : NaN;
    const prices: number[] = [];
    let lastTime = 0;
    for (const drawing of structure?.drawings || []) {
        for (const point of drawing.points || []) {
            if (Number.isFinite(Number(point.price))) {
                prices.push(Number(point.price));
            }
            lastTime = Math.max(lastTime, finite(point.time));
        }
    }
    if (!Number.isFinite(last) || !prices.length) {
        return { status: 'active', label: ct('等待 K 线'),
            lastPrice: Number.isFinite(last) ? last : null,
            distancePct: null };
    }
    const high = Math.max(...prices), low = Math.min(...prices);
    const after = rows.filter((bar) => finite(bar.time) > lastTime);
    const direction = String(structure?.direction || 'neutral');
    let status: StructureFollowup['status'] = 'active';
    if (direction === 'bullish') {
        if (last > high * 1.0005) status = 'triggered';
        else if (last < low * 0.9995) status = 'invalidated';
    } else if (direction === 'bearish') {
        if (last < low * 0.9995) status = 'triggered';
        else if (last > high * 1.0005) status = 'invalidated';
    } else if (last > high || last < low) status = 'triggered';
    if (!after.length && status === 'triggered') status = 'active';
    const ref = status === 'triggered' ? (direction === 'bearish' ? low : high)
        : (last < low ? low : (last > high ? high : last));
    const distancePct = Math.abs(ref) > 1e-9
        ? (last - ref) / Math.abs(ref) * 100 : null;
    const label = status === 'triggered' ? ct('已触发')
        : (status === 'invalidated' ? ct('已失效') : ct('跟踪中'));
    return { status, label, lastPrice: last, distancePct };
}

if (typeof window !== 'undefined') {
    (window as any).__structureFollowup = structureFollowupStatus;
}

export function detectMarketStructures(
    bars: StructureBar[], options?: StructureScanOptions,
): DetectedStructure[] {
    const rows = Array.isArray(bars) ? bars : [];
    if (rows.length < 10) return [];
    const sensitivity = Math.max(0.2, Math.min(3,
        Number(options?.sensitivity) || 1));
    const strength = Math.max(1, Math.min(6, Math.round(
        Number(options?.swingStrength)
        || (sensitivity >= 2 ? 3 : sensitivity <= 0.6 ? 1 : 2))));
    const swings = findSwingPivots(rows, strength);
    const all: DetectedStructure[] = [
        ...detectTrend(rows, swings),
        ...detectChannel(rows, swings),
        ...detectDoublePatterns(rows, swings),
        ...detectHeadShoulders(rows, swings),
        ...detectTriangle(rows, swings),
        ...detectFlag(rows),
        ...detectCupHandle(rows),
        ...detectBosChoch(rows, swings),
    ];
    const wanted = Array.isArray(options?.kinds) && options!.kinds!.length
        ? new Set(options!.kinds!.map((kind) => String(kind))) : null;
    const minConfidence = Math.max(0, Math.min(1,
        Number(options?.minConfidence) || 0));
    const filtered = all.filter((item) =>
        (!wanted || wanted.has(item.kind))
        && item.confidence * (0.75 + sensitivity * 0.25) >= minConfidence)
        .map((item) => ({
            ...item,
            confidence: Math.min(0.99, Number((item.confidence
                * (0.75 + sensitivity * 0.25)).toFixed(2))),
        }));
    const seen = new Set<string>();
    const unique = filtered.filter((item) => {
        const key = `${item.kind}|${item.from}|${item.to}|${item.label}`;
        if (seen.has(key)) return false;
        seen.add(key);
        return true;
    }).sort((a, b) => b.confidence - a.confidence);
    const max = Math.max(1, Math.min(50, Number(options?.max) || 24));
    return unique.slice(0, max);
}

if (typeof window !== 'undefined') {
    (window as any).__detectStructures = detectMarketStructures;
}
