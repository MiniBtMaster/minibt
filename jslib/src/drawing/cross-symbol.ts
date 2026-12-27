/** 第 6 轮 Item 7：跨品种画线映射（比例 / 区间 / 时区归一 / 价差比值）✓ */
export interface CrossSymbolMeta {
    symbol?: string;
    /** 价格映射锚点：sourcePrice → targetPrice（区间映射用两端）✓ */
    basePrice?: number;
    endPrice?: number;
    targetBasePrice?: number;
    targetEndPrice?: number;
    /** 时间映射锚点（可选；不传则保留原时间 / logical）✓ */
    baseTime?: number;
    endTime?: number;
    targetBaseTime?: number;
    targetEndTime?: number;
    /** 价格直接比例（ratio 模式）✓ */
    ratio?: number;
    offset?: number;
    baseLogical?: number;
    endLogical?: number;
    targetBaseLogical?: number;
    targetEndLogical?: number;
}

export interface CrossMapOptions {
    mode?: 'range' | 'ratio' | 'offset';
    clearIds?: boolean;
    newId?: (() => string) | null;
    labelSuffix?: string;
}

export interface PriceTransform {
    scale: number;
    offset: number;
    map: (price: number) => number;
}

function finite(value: unknown, fallback = NaN): number {
    const n = Number(value);
    return Number.isFinite(n) ? n : fallback;
}

export function buildPriceTransform(
    from: CrossSymbolMeta, to: CrossSymbolMeta,
    mode: 'range' | 'ratio' | 'offset' = 'range',
): PriceTransform {
    if (mode === 'ratio' || (from.ratio !== undefined
            && to.basePrice === undefined)) {
        const ratio = finite(from.ratio, finite(to.ratio, 1));
        const offset = finite(from.offset, 0);
        return { scale: ratio, offset,
            map: (price) => price * ratio + offset };
    }
    if (mode === 'offset') {
        const offset = finite(to.offset, finite(from.offset, 0));
        return { scale: 1, offset, map: (price) => price + offset };
    }
    const fBase = finite(from.basePrice);
    const fEnd = finite(from.endPrice);
    const tBase = finite(to.targetBasePrice ?? to.basePrice);
    const tEnd = finite(to.targetEndPrice ?? to.endPrice);
    if (Number.isFinite(fBase) && Number.isFinite(fEnd)
            && Number.isFinite(tBase) && Number.isFinite(tEnd)
            && Math.abs(fEnd - fBase) > 1e-12) {
        const scale = (tEnd - tBase) / (fEnd - fBase);
        const offset = tBase - fBase * scale;
        return { scale, offset, map: (price) => price * scale + offset };
    }
    // 缺少区间锚点时退化为最近的 close 比例
    if (Number.isFinite(fBase) && Number.isFinite(tBase) && fBase !== 0) {
        const scale = tBase / fBase;
        return { scale, offset: 0, map: (price) => price * scale };
    }
    return { scale: 1, offset: 0, map: (price) => price };
}

export function buildTimeTransform(from: CrossSymbolMeta,
                                  to: CrossSymbolMeta): {
    logicalScale: number; logicalOffset: number;
    timeScale: number; timeOffset: number;
    hasLogical: boolean; hasTime: boolean;
} {
    const fl1 = finite(from.baseLogical), fl2 = finite(from.endLogical);
    const tl1 = finite(to.targetBaseLogical ?? to.baseLogical);
    const tl2 = finite(to.targetEndLogical ?? to.endLogical);
    const hasLogical = Number.isFinite(fl1) && Number.isFinite(fl2)
        && Number.isFinite(tl1) && Number.isFinite(tl2)
        && Math.abs(fl2 - fl1) > 1e-9;
    const logicalScale = hasLogical ? (tl2 - tl1) / (fl2 - fl1) : 1;
    const logicalOffset = hasLogical ? tl1 - fl1 * logicalScale : 0;
    const ft1 = finite(from.baseTime), ft2 = finite(from.endTime);
    const tt1 = finite(to.targetBaseTime ?? to.baseTime);
    const tt2 = finite(to.targetEndTime ?? to.endTime);
    const hasTime = Number.isFinite(ft1) && Number.isFinite(ft2)
        && Number.isFinite(tt1) && Number.isFinite(tt2)
        && Math.abs(ft2 - ft1) > 1e-9;
    const timeScale = hasTime ? (tt2 - tt1) / (ft2 - ft1) : 1;
    const timeOffset = hasTime ? tt1 - ft1 * timeScale : 0;
    return { logicalScale, logicalOffset, timeScale, timeOffset,
        hasLogical, hasTime };
}

/** 映射单条画线（价差 / 比值模式通过 customPriceMap 传入计算）✓ */
export function mapDrawingItem(
    item: Record<string, any>, from: CrossSymbolMeta, to: CrossSymbolMeta,
    options: CrossMapOptions & {
        customPriceMap?: (price: number) => number;
    } = {},
): Record<string, any> {
    const mode = options.mode || 'range';
    const priceTx = buildPriceTransform(from, to, mode);
    const timeTx = buildTimeTransform(from, to);
    const mapPrice = options.customPriceMap || priceTx.map;
    const source = JSON.parse(JSON.stringify(item || {}));
    const points = Array.isArray(source.points) ? source.points : [];
    source.points = points.map((point: any) => {
        if (!point || typeof point !== 'object') return point;
        const out: Record<string, any> = { ...point };
        const price = Number(point.price);
        if (Number.isFinite(price)) out.price = mapPrice(price);
        const logical = Number(point.logical);
        if (timeTx.hasLogical && Number.isFinite(logical)) {
            out.logical = logical * timeTx.logicalScale
                + timeTx.logicalOffset;
        }
        const time = Number(point.time);
        if (timeTx.hasTime && Number.isFinite(time)) {
            out.time = time * timeTx.timeScale + timeTx.timeOffset;
        }
        return out;
    });
    source.options = { ...(source.options || {}) };
    if (options.labelSuffix) {
        const baseLabel = String(source.options.name
            || source.name || source.options.text || '');
        source.options.name = `${baseLabel}${options.labelSuffix}`;
    }
    source.options.tags = [
        ...(Array.isArray(source.options.tags)
            ? source.options.tags : []), 'mapped',
    ];
    source.options.crossMapped = {
        symbol: String(to.symbol || ''),
        mode,
        scale: priceTx.scale,
        offset: priceTx.offset,
        ...(from.symbol ? { sourceSymbol: String(from.symbol) } : {}),
    };
    if (options.clearIds !== false) {
        delete source.id;
    }
    return source;
}

export function mapDrawingsToSymbol(
    items: unknown[], from: CrossSymbolMeta, to: CrossSymbolMeta,
    options: CrossMapOptions & {
        customPriceMap?: (price: number) => number;
    } = {},
): Record<string, any>[] {
    return (Array.isArray(items) ? items : [])
        .map((item) => mapDrawingItem(item as Record<string, any>, from, to,
            options));
}

/** 把主图价格映射为「主图/比较商品」比值价格（用于比值图映射）✓ */
export function mapDrawingsToRatio(
    items: unknown[], series: Array<{ time?: number; close?: number }>,
    compareSeries: Array<{ time?: number; close?: number }>,
    targetSymbol = 'ratio',
): Record<string, any>[] {
    const mainMap = new Map<number, number>();
    for (const bar of series || []) {
        const t = finite(bar.time);
        if (Number.isFinite(t)) mainMap.set(t, finite(bar.close));
    }
    const ratioByTime = new Map<number, number>();
    for (const bar of compareSeries || []) {
        const t = finite(bar.time);
        const c = finite(bar.close);
        const m = mainMap.get(t);
        if (Number.isFinite(t) && Number.isFinite(c) && c !== 0
                && m !== undefined && Number.isFinite(m)) {
            ratioByTime.set(t, m / c);
        }
    }
    const fromMeta: CrossSymbolMeta = {
        basePrice: 0, endPrice: 1,
        baseTime: Math.min(...ratioByTime.keys()),
        endTime: Math.max(...ratioByTime.keys()),
        targetBaseTime: Math.min(...ratioByTime.keys()),
        targetEndTime: Math.max(...ratioByTime.keys()),
    };
    return mapDrawingsToSymbol(items, fromMeta, { symbol: targetSymbol }, {
        mode: 'range',
        customPriceMap: (price: number) => {
            // 比值模式下：用价格相对首尾区间线性映射到对应比值区间
            const times = [...ratioByTime.keys()].sort((a, b) => a - b);
            if (!times.length) return price;
            const ratios = times.map((t) => ratioByTime.get(t)!);
            const lo = Math.min(...ratios), hi = Math.max(...ratios);
            const base = finite(fromMeta.basePrice, 0);
            const end = finite(fromMeta.endPrice, 1);
            const k = end === base ? 0 : (price - base) / (end - base);
            return lo + (hi - lo) * Math.max(0, Math.min(1, k));
        },
    });
}

export function buildCrossMetaFromBars(
    bars: Array<{ time?: number; close?: number }>,
    symbol = '',
): CrossSymbolMeta {
    const rows = (bars || []).filter((bar) =>
        Number.isFinite(Number(bar.time))
        && Number.isFinite(Number(bar.close)));
    if (!rows.length) return { symbol };
    const first = rows[0], last = rows[rows.length - 1];
    const baseTime = Number(first.time), endTime = Number(last.time);
    return {
        symbol,
        basePrice: Number(first.close), endPrice: Number(last.close),
        baseTime, endTime,
        baseLogical: 0, endLogical: rows.length - 1,
    };
}

export function attachTargetMeta(
    from: CrossSymbolMeta, to: CrossSymbolMeta,
): CrossSymbolMeta {
    return {
        ...to,
        targetBasePrice: to.basePrice,
        targetEndPrice: to.endPrice,
        targetBaseTime: to.baseTime,
        targetEndTime: to.endTime,
        targetBaseLogical: to.baseLogical,
        targetEndLogical: to.endLogical,
    };
}
