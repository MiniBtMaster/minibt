/** 图表左上角 K 线信息（TradingView 同款一行） */
import { defaultChartTimezone, formatChartDateTime } from './chart-timezone';

export interface KlineInfoOptions {
    symbol: string;
    name?: string;
    cycle: string;
    market?: string;
    /** 该图显示时区 / 数据内部基准时区（默认都按当前语言默认时区）✓ */
    timezone?: string;
    baseTimezone?: string;
    bar?: {
        time?: number; open?: number; high?: number; low?: number;
        close?: number; volume?: number;
    } | null;
    previousClose?: number | null;
    decimals?: number;
}

const BADGE_COLORS = ['#9c27b0', '#2196f3', '#8d6e63', '#26a69a', '#e91e63',
                      '#7e57c2', '#42a5f5', '#ef5350', '#ffa726', '#66bb6a'];

function badgeColor(symbol: string): string {
    let hash = 0;
    for (let index = 0; index < symbol.length; index += 1) {
        hash = (hash * 31 + symbol.charCodeAt(index)) % 9973;
    }
    return BADGE_COLORS[hash % BADGE_COLORS.length];
}

function esc(text: string): string {
    return String(text).replace(/[&<>"]/g, (char) => ({
        '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;',
    }[char] || char));
}

function fmt(value: unknown, decimals: number): string {
    const number = Number(value);
    return Number.isFinite(number) ? number.toFixed(decimals) : '--';
}

function stamp(value: number | undefined,
               timezone: string, baseTimezone: string): string {
    const number = Number(value);
    if (!Number.isFinite(number) || number <= 0) return '--';
    return formatChartDateTime(number, baseTimezone, timezone, false);
}

/** 合约首字母圆标（和本地数据搜索里的 badge 同一套配色 ✓） */
export function symbolBadgeHtml(symbol: string): string {
    const code = String(symbol || '?');
    const tail = code.split('.').pop() || '?';
    return `<span class="desk-kline-badge" style="background:${badgeColor(code)}">`
        + `${esc((tail || '?').slice(0, 1).toUpperCase())}</span>`;
}

/** 生成一行 K 线信息 HTML（不含外层 span） */
export function formatKlineInfo(options: KlineInfoOptions): string {
    const symbol = String(options.symbol || '');
    const tail = symbol.split('.').pop() || symbol;
    const market = options.market
        || (symbol.includes('.') ? symbol.split('.')[0].toUpperCase() : '本地');
    const name = String(options.name || tail || '--');
    const decimals = Math.max(0, Math.min(6, Number(options.decimals ?? 2)));
    const bar = options.bar || {};
    const close = Number(bar.close);
    const previous = Number(options.previousClose);
    const change = Number.isFinite(close) && Number.isFinite(previous)
        ? close - previous : NaN;
    const pct = Number.isFinite(change) && previous
        ? (change / previous) * 100 : NaN;
    const color = change >= 0 ? 'up' : 'down';
    const changeText = Number.isFinite(change)
        ? `${change >= 0 ? '+' : ''}${change.toFixed(decimals)}`
        : '--';
    const pctText = Number.isFinite(pct)
        ? `${pct >= 0 ? '+' : ''}${pct.toFixed(2)}%` : '--';
    return `${symbolBadgeHtml(symbol)}`
        + `<b class="desk-kline-name">${esc(name)}</b>`
        + `<span class="desk-kline-meta">${esc(options.cycle || '')}</span>`
        + `<span class="desk-kline-meta">${esc(market)}</span>`
        + `<span class="desk-kline-meta desk-kline-value">${esc(stamp(
            bar.time,
            String(options.timezone || defaultChartTimezone()),
            String(options.baseTimezone || options.timezone
                || defaultChartTimezone())))}</span>`
        + ` <span class="desk-kline-value">开${fmt(bar.open, decimals)}</span>`
        + ` <span class="desk-kline-value">高${fmt(bar.high, decimals)}</span>`
        + ` <span class="desk-kline-value">低${fmt(bar.low, decimals)}</span>`
        + ` <span class="desk-kline-value">收${fmt(bar.close, decimals)}</span>`
        + ` <span class="desk-kline-value">量${Number.isFinite(Number(bar.volume))
            ? Math.round(Number(bar.volume)) : '--'}</span>`
        + ` <span class="desk-kline-change ${color} desk-kline-change-value">涨跌${changeText}`
        + `（${pctText}）</span>`;
}
