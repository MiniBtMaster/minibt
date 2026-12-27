/** Item 8：SMC 自动扫描（FVG / 订单块 / 等高低点 / 流动性扫单 / 触碰统计）✓ */
export interface SmcBar {
    time: number; open: number; high: number; low: number; close: number;
    volume?: number;
}

export interface SmcZone {
    kind: 'fvg' | 'order_block' | 'liquidity' | 'equal_highs' | 'equal_lows';
    direction: 'bullish' | 'bearish' | 'neutral';
    from: number; to: number; low: number; high: number;
    index: number; time: number; label: string;
}

export function detectFairValueGaps(
    bars: SmcBar[], minGapPct = 0,
): SmcZone[] {
    const out: SmcZone[] = [];
    for (let i = 2; i < bars.length; i += 1) {
        const a = bars[i - 2], c = bars[i];
        const gapUp = c.low - a.high;
        const gapDown = a.low - c.high;
        const minGap = Math.abs(Number(c.close) || 1) * minGapPct / 100;
        if (gapUp > minGap) {
            let filled = false;
            for (let j = i + 1; j < bars.length; j += 1) {
                if (bars[j].low <= a.high) { filled = true; break; }
            }
            if (!filled) out.push({ kind: 'fvg', direction: 'bullish',
                from: c.time, to: bars[bars.length - 1].time,
                low: a.high, high: c.low, index: i, time: c.time,
                label: 'Bullish FVG' });
        } else if (gapDown > minGap) {
            let filled = false;
            for (let j = i + 1; j < bars.length; j += 1) {
                if (bars[j].high >= a.low) { filled = true; break; }
            }
            if (!filled) out.push({ kind: 'fvg', direction: 'bearish',
                from: c.time, to: bars[bars.length - 1].time,
                low: c.high, high: a.low, index: i, time: c.time,
                label: 'Bearish FVG' });
        }
    }
    return out.slice(-10);
}

export function detectOrderBlocks(
    bars: SmcBar[], lookback = 100,
): SmcZone[] {
    if (bars.length < 4) return [];
    const start = Math.max(0, bars.length - lookback);
    const out: SmcZone[] = [];
    for (let i = start + 1; i < bars.length - 1; i += 1) {
        const prev = bars[i - 1], bar = bars[i];
        const body = Math.abs(bar.close - bar.open);
        const prevBody = Math.abs(prev.close - prev.open);
        if (body > prevBody * 1.5 && bar.close > bar.open
                && prev.close < prev.open && prev.low > 0) {
            out.push({ kind: 'order_block', direction: 'bullish',
                from: prev.time, to: bar.time,
                low: prev.low, high: prev.high, index: i - 1,
                time: prev.time, label: 'Bullish OB' });
        } else if (body > prevBody * 1.5 && bar.close < bar.open
                && prev.close > prev.open) {
            out.push({ kind: 'order_block', direction: 'bearish',
                from: prev.time, to: bar.time,
                low: prev.low, high: prev.high, index: i - 1,
                time: prev.time, label: 'Bearish OB' });
        }
    }
    return out.slice(-8);
}

export function detectEqualLevels(
    bars: SmcBar[], tolerancePct = 0.001, lookback = 100,
): SmcZone[] {
    const rows = bars.slice(-Math.max(3, lookback));
    const highs: number[] = [];
    const lows: number[] = [];
    for (let i = 1; i < rows.length - 1; i += 1) {
        const cur = rows[i];
        if (cur.high >= rows[i - 1].high && cur.high >= rows[i + 1].high) {
            highs.push(cur.high);
        }
        if (cur.low <= rows[i - 1].low && cur.low <= rows[i + 1].low) {
            lows.push(cur.low);
        }
    }
    const out: SmcZone[] = [];
    const add = (values: number[], kind: 'equal_highs' | 'equal_lows',
                direction: 'bullish' | 'bearish') => {
        for (let i = 0; i < values.length; i += 1) {
            for (let j = i + 1; j < values.length; j += 1) {
                const a = values[i], b = values[j];
                const tol = Math.max(Math.abs(a), 1e-9) * tolerancePct;
                if (Math.abs(a - b) <= tol) {
                    out.push({ kind, direction,
                        from: rows[0].time, to: rows[rows.length - 1].time,
                        low: Math.min(a, b), high: Math.max(a, b),
                        index: rows.length - 1, time: rows[rows.length - 1].time,
                        label: kind === 'equal_highs'
                            ? 'Equal Highs' : 'Equal Lows' });
                }
            }
        }
    };
    add(highs, 'equal_highs', 'bearish');
    add(lows, 'equal_lows', 'bullish');
    return out.slice(-6);
}

export function detectLiquiditySweeps(
    bars: SmcBar[], lookback = 60,
): SmcZone[] {
    const rows = bars.slice(-Math.max(5, lookback));
    const out: SmcZone[] = [];
    for (let i = 3; i < rows.length; i += 1) {
        const cur = rows[i];
        const priorHighs = rows.slice(Math.max(0, i - 20), i)
            .map((b) => b.high);
        const priorLows = rows.slice(Math.max(0, i - 20), i)
            .map((b) => b.low);
        const swingHigh = Math.max(...priorHighs);
        const swingLow = Math.min(...priorLows);
        if (cur.high > swingHigh && cur.close < swingHigh) {
            out.push({ kind: 'liquidity', direction: 'bearish',
                from: cur.time, to: cur.time,
                low: swingHigh, high: cur.high, index: i, time: cur.time,
                label: 'Sell-side Sweep' });
        } else if (cur.low < swingLow && cur.close > swingLow) {
            out.push({ kind: 'liquidity', direction: 'bullish',
                from: cur.time, to: cur.time,
                low: cur.low, high: swingLow, index: i, time: cur.time,
                label: 'Buy-side Sweep' });
        }
    }
    return out.slice(-8);
}

export function zoneTouchStats(
    zone: { low: number; high: number; from: number },
    bars: SmcBar[],
): { touches: number; failures: number; retests: number } {
    let touches = 0, failures = 0, retests = 0;
    let touchedOnce = false;
    for (const bar of bars) {
        if (bar.time < Number(zone.from || 0)) continue;
        const hit = bar.low <= zone.high && bar.high >= zone.low;
        if (hit) {
            touches += 1;
            if (touchedOnce) retests += 1;
            touchedOnce = true;
        } else if (touchedOnce && ((bar.close > zone.high && bar.low > zone.high)
                || (bar.close < zone.low && bar.high < zone.low))) {
            failures += 1;
        }
    }
    return { touches, failures, retests };
}

/** Item 1：观察区间后续 K 线，判断 SMC 区域状态（active/filled/mitigated/invalid）✓ */
export function smcZoneStatus(
    zone: { kind: string; from: number; low: number; high: number;
        direction?: string },
    bars: SmcBar[],
): 'active' | 'filled' | 'mitigated' | 'invalid' {
    const after = (bars || []).filter((bar) => bar.time > zone.from);
    if (!after.length) return 'active';
    let touches = 0;
    let closedThrough = 0;
    for (const bar of after) {
        const hit = bar.low <= zone.high && bar.high >= zone.low;
        if (hit) touches += 1;
        if (bar.low > zone.high || bar.high < zone.low) closedThrough += 1;
    }
    if (zone.kind === 'fvg') {
        return touches > 0 ? 'filled' : 'active';
    }
    if (zone.kind === 'order_block' || zone.kind === 'liquidity') {
        if (touches === 0) return 'active';
        if (closedThrough >= 2) return 'invalid';
        return touches >= 2 ? 'mitigated' : 'filled';
    }
    if (zone.kind === 'equal_highs' || zone.kind === 'equal_lows') {
        return touches > 0 && closedThrough > touches ? 'filled' : 'active';
    }
    return 'active';
}

if (typeof window !== 'undefined') {
    (window as any).__smcStatus = smcZoneStatus;
}
