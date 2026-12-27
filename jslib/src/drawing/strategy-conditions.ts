/** 第 6 轮 Item 11：画线条件 → 策略 / 回测 / 自动下单 ✓ */
export interface ConditionDrawing {
    id?: string;
    type?: string;
    _type?: string;
    name?: string;
    points?: Array<{ time?: number; logical?: number; price?: number }>;
    options?: Record<string, any>;
    [key: string]: any;
}

export interface DrawingCondition {
    id: string;
    drawingId: string;
    drawingType: string;
    label: string;
    kind: 'touch' | 'breakout' | 'retest' | 'close_above'
        | 'close_below';
    side: 'buy' | 'sell' | 'both';
    price: number | null;
    tolerancePct: number;
    touchCount: number;
    symbol?: string;
    [key: string]: any;
}

export interface ConditionGroup {
    logic: 'and' | 'or';
    conditions: DrawingCondition[];
}

export interface StrategyConditionOptions {
    name?: string;
    symbol?: string;
    logic?: 'and' | 'or';
    side?: 'buy' | 'sell' | 'both';
    orderSize?: number;
    autoOrder?: boolean;
    initialCapital?: number;
    stopLossPct?: number;
    takeProfitPct?: number;
}

function finite(value: unknown, fallback = NaN): number {
    const n = Number(value);
    return Number.isFinite(n) ? n : fallback;
}

function drawingLabel(item: ConditionDrawing): string {
    return String(item.options?.name || item.name
        || item.options?.text || item.id || item.type || '画线');
}

function primaryPrice(item: ConditionDrawing): number | null {
    const points = Array.isArray(item.points) ? item.points : [];
    if (!points.length) return null;
    const type = String(item.type || item._type || '');
    if (type === 'TrendLine' || type === 'RayLine'
            || type === 'ExtendedLine') {
        // 用最后一点价格作为近似触发价；回测时由 evaluator 按时间线性插值
        const last = points[points.length - 1];
        const price = finite(last?.price);
        return Number.isFinite(price) ? price : null;
    }
    const values = points.map((p) => finite(p?.price))
        .filter(Number.isFinite);
    return values.length ? values[values.length - 1] : null;
}

export function buildDrawingConditions(
    items: ConditionDrawing[],
    options: StrategyConditionOptions = {},
): ConditionGroup {
    const conditions: DrawingCondition[] = [];
    for (const item of items || []) {
        const type = String(item?.type || item?._type || '');
        const id = String(item?.id || `drawing-${conditions.length + 1}`);
        const price = primaryPrice(item);
        const label = drawingLabel(item);
        const side = String(options.side || 'both');
        const push = (kind: DrawingCondition['kind']) => {
            conditions.push({
                id: `${id}:${kind}`,
                drawingId: id,
                drawingType: type,
                label,
                kind,
                side: side === 'buy' || side === 'sell' ? side : 'both',
                price,
                tolerancePct: 0.1,
                touchCount: 1,
                ...(options.symbol ? { symbol: options.symbol } : {}),
            });
        };
        push('touch');
        push('breakout');
        if (String(item?.options?.condition || '').includes('retest')) {
            push('retest');
        }
    }
    return { logic: options.logic === 'or' ? 'or' : 'and',
        conditions };
}

export function conditionSummary(group: ConditionGroup): string {
    const rows = (group.conditions || []).map((cond) =>
        `${cond.label}(${cond.kind}${cond.price !== null
            ? `@${cond.price}` : ''})`);
    return `${group.logic.toUpperCase()}: ${rows.join(
        group.logic === 'or' ? ' OR ' : ' AND ')}`;
}

function linePriceAtBar(
    item: ConditionDrawing, bar: Record<string, any>,
    bars: Array<Record<string, any>>,
): number | null {
    const points = item.points || [];
    const p1 = points[0], p2 = points[1];
    if (!p1 || !Number.isFinite(Number(p1.price))) return null;
    const type = String(item.type || item._type || '');
    if (type === 'HorizontalLine' || !p2) return Number(p1.price);
    const t1 = finite(p1.time), t2 = finite(p2.time);
    const bt = finite(bar.time);
    if (Number.isFinite(t1) && Number.isFinite(t2) && t2 !== t1) {
        const k = (bt - t1) / (t2 - t1);
        if (type === 'TrendLine' && (k < 0 || k > 1)) return null;
        if ((type === 'RayLine' || type === 'ExtendedLine') && k < 0) {
            return null;
        }
        return finite(p1.price) + (finite(p2.price) - finite(p1.price)) * k;
    }
    const idx = bars.indexOf(bar);
    const l1 = finite(p1.logical), l2 = finite(p2.logical);
    if (idx >= 0 && Number.isFinite(l1) && Number.isFinite(l2)
            && l2 !== l1) {
        const k = (idx - l1) / (l2 - l1);
        if (type === 'TrendLine' && (k < 0 || k > 1)) return null;
        return finite(p1.price) + (finite(p2.price) - finite(p1.price)) * k;
    }
    return null;
}

export function evaluateDrawingConditions(
    group: ConditionGroup,
    itemMap: Map<string, ConditionDrawing>,
    bars: Array<Record<string, any>>,
): Array<{ index: number; time: number; side: 'buy' | 'sell';
    matched: string[] }> {
    const rows = (bars || []).slice().sort((a, b) =>
        Number(a.time) - Number(b.time));
    const list = group?.conditions || [];
    const logic = group?.logic === 'or' ? 'or' : 'and';
    const out: Array<{ index: number; time: number; side: 'buy' | 'sell';
        matched: string[] }> = [];
    if (!list.length) return out;
    let prevState: Record<string, { side: number; touches: number }> = {};
    for (let i = 1; i < rows.length; i += 1) {
        const bar = rows[i], prev = rows[i - 1];
        const matched: string[] = [];
        let buyHits = 0, sellHits = 0;
        for (const condition of list) {
            const item = itemMap.get(condition.drawingId);
            if (!item) continue;
            const line = linePriceAtBar(item, bar, rows);
            const level = line !== null ? line : condition.price;
            if (level === null || !Number.isFinite(level)) continue;
            const tol = Math.abs(level) * (Number(condition.tolerancePct) || 0)
                / 100 + Math.abs(level) * 1e-9;
            const high = finite(bar.high), low = finite(bar.low);
            const close = finite(bar.close);
            const prevClose = finite(prev.close);
            const hit = low - tol <= level && high + tol >= level;
            const prevAbove = prevClose > level + tol;
            const above = close > level + tol;
            const below = close < level - tol;
            const prevStateRow = prevState[condition.id] || { side: 0,
                touches: 0 };
            let ok = false;
            let side: 'buy' | 'sell' = 'buy';
            if (condition.kind === 'touch') {
                if (hit) {
                    prevStateRow.touches += 1;
                    ok = prevStateRow.touches >= condition.touchCount;
                }
            } else if (condition.kind === 'breakout') {
                if (above && !prevAbove) { ok = true; side = 'buy'; }
                if (below && prevClose >= level - tol) {
                    ok = true; side = 'sell';
                }
            } else if (condition.kind === 'close_above') {
                if (above) { ok = true; side = 'buy'; }
            } else if (condition.kind === 'close_below') {
                if (below) { ok = true; side = 'sell'; }
            } else if (condition.kind === 'retest') {
                const crossed = above && prevStateRow.side < 0
                    || below && prevStateRow.side > 0;
                if (hit && crossed) { ok = true; }
            }
            if (above) prevStateRow.side = 1;
            else if (below) prevStateRow.side = -1;
            prevState[condition.id] = prevStateRow;
            if (!ok) continue;
            if (condition.side === 'buy' && side === 'sell') continue;
            if (condition.side === 'sell' && side === 'buy') continue;
            matched.push(condition.id);
            if (side === 'buy') buyHits += 1;
            else sellHits += 1;
        }
        const fired = logic === 'or' ? matched.length > 0
            : matched.length === list.length;
        if (fired) {
            const side = buyHits >= sellHits ? 'buy' : 'sell';
            out.push({ index: i, time: Number(bar.time),
                side, matched });
        }
    }
    return out;
}

export function exportConditionsJson(group: ConditionGroup,
                                     options: StrategyConditionOptions = {}): string {
    return JSON.stringify({
        format: 'minibt-drawing-conditions',
        version: 1,
        exportedAt: new Date().toISOString(),
        ...options,
        group,
    }, null, 2);
}

export function parseConditionsJson(text: string): {
    ok: boolean; group?: ConditionGroup;
    options?: StrategyConditionOptions; error?: string;
} {
    try {
        const parsed = JSON.parse(String(text || ''));
        if (!parsed || !parsed.group
                || !Array.isArray(parsed.group.conditions)) {
            return { ok: false, error: '条件格式不正确' };
        }
        return {
            ok: true,
            group: {
                logic: parsed.group.logic === 'or' ? 'or' : 'and',
                conditions: parsed.group.conditions.map((row: any) => ({
                    ...row,
                })),
            },
            options: {
                name: parsed.name, symbol: parsed.symbol,
                orderSize: parsed.orderSize, autoOrder: parsed.autoOrder,
                initialCapital: parsed.initialCapital,
                stopLossPct: parsed.stopLossPct,
                takeProfitPct: parsed.takeProfitPct,
            },
        };
    } catch (error) {
        return { ok: false, error: String(error) };
    }
}

function pyString(value: unknown): string {
    return JSON.stringify(String(value ?? ''));
}

/** 生成可直接放到 my_strategies 的 minibt 策略模板（纯条件驱动）✓ */
export function exportStrategyPython(
    group: ConditionGroup, options: StrategyConditionOptions = {},
): string {
    const name = String(options.name || 'drawing_conditions_strategy')
        .replace(/[^\w\u4e00-\u9fa5]+/g, '_');
    const symbol = String(options.symbol || '');
    const size = finite(options.orderSize, 1) || 1;
    const autoOrder = options.autoOrder === true;
    const lines: string[] = [];
    lines.push(`# -*- coding: utf-8 -*-`);
    lines.push(`"""由 minibt desk 画线条件生成：${conditionSummary(group)}"""`);
    lines.push(`from minibt import BtStrategy, PlotInfo`);
    lines.push('');
    lines.push(`SYMBOL = ${pyString(symbol)}`);
    lines.push(`ORDER_SIZE = ${size}`);
    lines.push(`AUTO_ORDER = ${autoOrder ? 'True' : 'False'}`);
    lines.push(`CONDITION_LOGIC = ${pyString(group.logic)}`);
    lines.push(`CONDITIONS = [`);
    for (const cond of group.conditions || []) {
        lines.push(`    ${JSON.stringify({
            id: cond.id, drawing_id: cond.drawingId,
            drawing_type: cond.drawingType, kind: cond.kind,
            side: cond.side, price: cond.price,
            tolerance_pct: cond.tolerancePct,
            touch_count: cond.touchCount,
        })},`);
    }
    lines.push(`]`);
    lines.push('');
    lines.push(`class ${name}(BtStrategy):`);
    lines.push(`    def __init__(self, symbol=SYMBOL):`);
    lines.push(`        super().__init__(symbol=symbol)`);
    lines.push(`        self.condition_state = {}`);
    lines.push('');
    lines.push(`    def next(self, klines):`);
    lines.push(`        if len(klines) < 2:`);
    lines.push(`            return`);
    lines.push(`        bar = klines.iloc[-1]`);
    lines.push(`        prev = klines.iloc[-2]`);
    lines.push(`        matched = []`);
    lines.push(`        side_hits = []`);
    lines.push(`        for cond in CONDITIONS:`);
    lines.push(`            level = cond.get("price")`);
    lines.push(`            if level is None:`);
    lines.push(`                continue`);
    lines.push(`            tol = abs(level) * cond.get("tolerance_pct", 0.1) / 100.0`);
    lines.push(`            hit = bar["low"] - tol <= level <= bar["high"] + tol`);
    lines.push(`            above = bar["close"] > level + tol`);
    lines.push(`            below = bar["close"] < level - tol`);
    lines.push(`            prev_above = prev["close"] > level + tol`);
    lines.push(`            ok = False`);
    lines.push(`            side = "buy"`);
    lines.push(`            kind = cond.get("kind")`);
    lines.push(`            key = cond.get("id", "")`);
    lines.push(`            state = self.condition_state.setdefault(key, {"touches": 0, "side": 0})`);
    lines.push(`            if kind == "touch" and hit:`);
    lines.push(`                state["touches"] = state.get("touches", 0) + 1`);
    lines.push(`                ok = state["touches"] >= cond.get("touch_count", 1)`);
    lines.push(`            elif kind in ("breakout", "close_above") and above and not prev_above:`);
    lines.push(`                ok = True`);
    lines.push(`            elif kind in ("breakout", "close_below") and below and prev["close"] >= level - tol:`);
    lines.push(`                ok = True`);
    lines.push(`                side = "sell"`);
    lines.push(`            elif kind == "close_above" and above:`);
    lines.push(`                ok = True`);
    lines.push(`            elif kind == "close_below" and below:`);
    lines.push(`                ok = True`);
    lines.push(`                side = "sell"`);
    lines.push(`            elif kind == "retest" and hit:`);
    lines.push(`                crossed = (above and state.get("side", 0) < 0) or (below and state.get("side", 0) > 0)`);
    lines.push(`                ok = crossed`);
    lines.push(`            if above:`);
    lines.push(`                state["side"] = 1`);
    lines.push(`            elif below:`);
    lines.push(`                state["side"] = -1`);
    lines.push(`            if ok:`);
    lines.push(`                matched.append(key)`);
    lines.push(`                side_hits.append(side)`);
    lines.push(`        fired = (len(matched) > 0) if CONDITION_LOGIC == "or" else (len(matched) == len(CONDITIONS))`);
    lines.push(`        if not fired:`);
    lines.push(`            return`);
    lines.push(`        side = "buy" if side_hits.count("buy") >= side_hits.count("sell") else "sell"`);
    lines.push(`        self.signal = side`);
    lines.push(`        if AUTO_ORDER:`);
    lines.push(`            self.send_order(None, side, ORDER_SIZE)`);
    lines.push('');
    lines.push(`        return side`);
    lines.push('');
    return lines.join('\n');
}
