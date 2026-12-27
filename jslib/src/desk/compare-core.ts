/** 比较商品纯逻辑 / 类型：无 lightweight-charts 依赖，随图表核心包打包 ✓
 *  `CompareSeries` 类在 `compare.ts`，由 `desk-chart-compare.js` 按需加载。 */
import { symbolBadgeHtml } from './kline-info';
import type { ChartTimeAxis } from './chart-time-axis';

export type CompareMode = 'same' | 'price' | 'candles' | 'candles-same';

export interface CompareBar {
    time: number;
    open: number;
    high: number;
    low: number;
    close: number;
    volume?: number;
}

export interface CompareCandleStyle {
    useDefault: boolean;
    opacity: number;
    bodyUp: string;
    bodyDown: string;
    borderUp: string;
    borderDown: string;
    wickUp: string;
    wickDown: string;
}

export const DEFAULT_COMPARE_CANDLE_STYLE: CompareCandleStyle = {
    useDefault: true,
    opacity: 0.6,
    bodyUp: '#2196f3',
    bodyDown: '#e91e63',
    borderUp: '#2196f3',
    borderDown: '#e91e63',
    wickUp: '#2196f3',
    wickDown: '#e91e63',
};

export function normalizeCompareCandleStyle(
        value: unknown): CompareCandleStyle {
    const raw = (value && typeof value === 'object' ? value : {}) as
        Record<string, unknown>;
    const opacity = Number(raw.opacity);
    return {
        useDefault: raw.useDefault !== false,
        opacity: Number.isFinite(opacity)
            ? Math.max(0, Math.min(1, opacity)) : 0.6,
        bodyUp: String(raw.bodyUp || DEFAULT_COMPARE_CANDLE_STYLE.bodyUp),
        bodyDown: String(raw.bodyDown || DEFAULT_COMPARE_CANDLE_STYLE.bodyDown),
        borderUp: String(raw.borderUp || DEFAULT_COMPARE_CANDLE_STYLE.borderUp),
        borderDown: String(raw.borderDown
            || DEFAULT_COMPARE_CANDLE_STYLE.borderDown),
        wickUp: String(raw.wickUp || DEFAULT_COMPARE_CANDLE_STYLE.wickUp),
        wickDown: String(raw.wickDown || DEFAULT_COMPARE_CANDLE_STYLE.wickDown),
    };
}

export function candleColor(color: string, opacity: number): string {
    const text = String(color || '').trim();
    const alpha = Math.max(0, Math.min(1, opacity));
    const match = /^#([0-9a-f]{6})$/i.exec(text);
    if (!match) return text;
    const hex = match[1];
    return `rgba(${parseInt(hex.slice(0, 2), 16)},`
        + `${parseInt(hex.slice(2, 4), 16)},`
        + `${parseInt(hex.slice(4, 6), 16)},${alpha})`;
}

/**
 * 时间轴压缩时把比较商品 bars 映射到主图的**画布时间** ✓
 *
 * 主图 K 线 / 指标在压缩开启时都写在虚拟时间上；比较商品若仍用真实时间
 * 写入第二组 series，LWC 会把时间轴拉到真实日期（例如 12-25），主图的
 * 虚拟 K 线（例如 12-17）就被挤出可视区 → 主 K 线“消失”，十字线换算也
 * 一直被夹到最后 → 指标标签静止（用户实测 2026-12-27 ✗）。
 * 这里按主图时间轴把比较 bars 对齐到最近的主图槽位，并过滤主图时间段外
 * 的点 / 合并同一槽位，保证 LWC setData 时间严格递增 ✓。
 */
export function alignCompareBarsToMain(
    bars: CompareBar[],
    mainBars: Array<{ time?: unknown }>,
    axis: ChartTimeAxis | null | undefined,
): CompareBar[] {
    const list = Array.isArray(bars) ? bars : [];
    if (!axis || !axis.compressed || !list.length) return list;
    if (!Array.isArray(mainBars) || !mainBars.length) return [];
    const first = Number(mainBars[0]?.time);
    const last = Number(mainBars[mainBars.length - 1]?.time);
    if (!Number.isFinite(first) || !Number.isFinite(last)) return list;
    const out: CompareBar[] = [];
    for (const bar of list) {
        const raw = Number(bar?.time);
        if (!Number.isFinite(raw) || raw < first || raw > last) continue;
        const mapped = Number(axis.toVirtual(raw));
        if (!Number.isFinite(mapped)) continue;
        const row = {...bar, time: mapped};
        const tail = out[out.length - 1];
        if (tail && mapped === tail.time) {
            out[out.length - 1] = row;      // 同一主图槽位：以后一根为准
        } else if (!tail || mapped > tail.time) {
            out.push(row);
        }
    }
    return out;
}

/** 回放时把比较商品 bars 截到主图当前时间段（左右都对齐）✓
 *
 * 若两边时间戳完全对不上（不同数据源起点 / 时区），按主图已播比例兜底。
 */
export function clipReplayCompareBars(
        mainBars: Array<{time: number}>,
        compareBars: CompareBar[],
        fullMainCount = mainBars.length): CompareBar[] {
    if (!mainBars.length || !compareBars.length) return [];
    const firstTime = Number(mainBars[0]?.time) || 0;
    const lastTime = Number(mainBars[mainBars.length - 1]?.time) || 0;
    if (lastTime <= 0) return [];
    const lo = firstTime > 0 ? firstTime : -Infinity;
    let clipped = compareBars.filter((bar) => {
        const time = Number(bar.time);
        return Number.isFinite(time) && time >= lo && time <= lastTime;
    });
    if (!clipped.length) {
        const total = Math.max(1, Number(fullMainCount) || mainBars.length);
        const ratio = Math.max(0, Math.min(1, mainBars.length / total));
        clipped = compareBars.slice(0, Math.max(1,
            Math.round(compareBars.length * ratio)));
    }
    return clipped;
}

export interface ComparePayload {
    symbol: string;
    name?: string;
    cycle?: number;
    mode?: string;
    bars?: CompareBar[];
    /** 左轴边框色：跟随主图右侧价格轴，浅色主题下不要用黑色 ✓ */
    borderColor?: string;
    /** 比较蜡烛图样式（透明度 / 主体边框影线）✓ */
    candleStyle?: CompareCandleStyle;
}

/**
 * 比较商品候选校验：不能选当前图表合约自身；切换时也不能选当前已比较合约 ✓
 *
 * 返回空字符串 = 可以选择；否则返回给用户看的中文原因。
 */
export function compareSymbolBlockReason(
        symbol: string,
        mainSymbol: string,
        currentCompare = '',
        switching = false): string {
    const target = String(symbol || '');
    const main = String(mainSymbol || '');
    const current = String(currentCompare || '');
    if (!target) return '比较商品无效';
    if (main && target === main) return '比较商品不能选择当前图表合约自身';
    if (switching && current && target === current) {
        return '当前已比较该合约，无需切换';
    }
    return '';
}

/** 比较商品搜索候选过滤：排除当前图表合约（切换时再排除当前比较合约）✓ */
export function filterCompareCandidates<T extends { symbol?: unknown }>(
        items: T[],
        mainSymbol: string,
        currentCompare = '',
        switching = false): T[] {
    return (items || []).filter((item) => !compareSymbolBlockReason(
        String(item?.symbol || ''), mainSymbol,
        switching ? currentCompare : '', switching));
}


function legendEscape(value: string): string {
    return String(value).replace(/[&<>"]/g, (char) => ({
        '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;',
    }[char] || char));
}

/** 比较商品在 TradingView 指标标签里的最后一行 ✓ */
export function compareLegendHtml(info: ComparePayload,
                                 cycleText: string,
                                 atTime?: number | null): string {
    const bars = info.bars || [];
    let index = bars.length - 1;
    const time = Number(atTime);
    if (Number.isFinite(time)) {
        const exact = bars.findIndex((bar) => Number(bar.time) === time);
        if (exact >= 0) {
            index = exact;
        } else {
            // 比较商品时间点可能因周期边界差一根 → 取最近 ✓
            let best = Infinity;
            bars.forEach((bar, at) => {
                const diff = Math.abs(Number(bar.time) - time);
                if (diff < best) { best = diff; index = at; }
            });
        }
    }
    const last = bars[index];
    const previous = bars[index - 1]?.close;
    if (!last) return '';
    const close = Number(last.close);
    const prev = Number(previous);
    const change = Number.isFinite(close) && Number.isFinite(prev)
        ? close - prev : NaN;
    const pct = Number.isFinite(change) && prev
        ? (change / prev) * 100 : NaN;
    const up = Number.isFinite(change) ? change >= 0 : true;
    const symbol = String(info.symbol || '');
    const name = String(info.name || symbol.split('.').pop() || symbol);
    const market = symbol.includes('.')
        ? symbol.split('.')[0].toUpperCase() : '本地';
    const price = Number.isFinite(close)
        ? close.toLocaleString(undefined, {
            minimumFractionDigits: 2, maximumFractionDigits: 2,
        }) : '--';
    const changeText = Number.isFinite(change)
        ? `${change >= 0 ? '+' : ''}${change.toFixed(2)} `
            + `(${pct >= 0 ? '+' : ''}${pct.toFixed(2)}%)`
        : '--';
    return `${symbolBadgeHtml(symbol)}`
        + `<b class="desk-tv-compare-name">${legendEscape(name)}</b>`
        + `<span class="desk-tv-compare-meta">`
        + `${legendEscape(cycleText)}</span>`
        + `<span class="desk-tv-compare-meta">${legendEscape(market)}</span>`
        + `<b class="desk-tv-compare-price">${price}</b>`
        + `<span class="desk-kline-change ${up ? 'up' : 'down'}">`
        + `${changeText}</span>`;
}

export function compareBarsSignature(bars: CompareBar[]): string {
    const count = bars.length;
    if (!count) return '0';
    const first = bars[0];
    const last = bars[count - 1];
    return [
        count, Number(first?.time) || 0, Number(last?.time) || 0,
        Number(last?.open) || 0, Number(last?.high) || 0,
        Number(last?.low) || 0, Number(last?.close) || 0,
    ].join('|');
}
