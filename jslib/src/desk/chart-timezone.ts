/** 图表时区（每张图独立设置；默认来自全局默认图表样式）✓
 *
 * 后端给的 K 线时间目前是「数据来源本地墙上时间」编码成 UTC 秒（例如国内期货
 * 东八区 20:59 → 秒数按 UTC 看也是 20:59；本地 CSV 是真实 UTC 秒）。这里统一
 * 用 `baseTimezone` 还原真实时刻，再按图表选择的显示时区格式化；只改显示，
 * 不改内部时间戳 / 画线 / 指标 ✓
 */
import { getAppLanguage, type AppLanguage } from './app-language';

export interface ChartTimezoneOption {
    value: string;
    label: string;
}

export const CHART_TIMEZONE_OPTIONS: ChartTimezoneOption[] = [
    { value: 'Asia/Shanghai', label: 'UTC+8 · Shanghai / Beijing' },
    { value: 'Asia/Hong_Kong', label: 'UTC+8 · Hong Kong' },
    { value: 'Asia/Tokyo', label: 'UTC+9 · Tokyo' },
    { value: 'UTC', label: 'UTC · Coordinated Universal Time' },
    { value: 'Europe/London', label: 'UTC+0/+1 · London' },
    { value: 'Europe/Berlin', label: 'UTC+1/+2 · Berlin' },
    { value: 'Europe/Paris', label: 'UTC+1/+2 · Paris' },
    { value: 'America/New_York', label: 'UTC-5/-4 · New York' },
    { value: 'America/Chicago', label: 'UTC-6/-5 · Chicago' },
    { value: 'Australia/Sydney', label: 'UTC+10/+11 · Sydney' },
];

/** 中文默认东八区（国内期货）；英文默认 UTC（全球中性）✓ */
export function defaultChartTimezone(lang?: AppLanguage): string {
    return (lang || getAppLanguage()) === 'en' ? 'UTC' : 'Asia/Shanghai';
}

export function isValidTimezone(value: unknown): boolean {
    const text = String(value || '').trim();
    if (!text) return false;
    try {
        new Intl.DateTimeFormat('en-US', { timeZone: text }).format(new Date());
        return true;
    } catch {
        return false;
    }
}

export function normalizeChartTimezone(
        value: unknown, fallback?: string): string {
    const text = String(value || '').trim();
    if (isValidTimezone(text)) return text;
    const fb = String(fallback || '').trim();
    if (isValidTimezone(fb)) return fb;
    return defaultChartTimezone();
}

/** 图表当前数据源 / 品种的时区（数据内部时间以该时区的墙上时间编码）✓ */
export function chartBaseTimezone(symbol: string, local = false): string {
    if (local) return 'UTC';
    const text = String(symbol || '').trim().toUpperCase();
    if (!text) return defaultChartTimezone();
    const head = text.split('.')[0] || '';
    if (head === 'HK' || head === 'HKEX') return 'Asia/Hong_Kong';
    if (head === 'US' || ['NASDAQ', 'NYSE', 'AMEX'].includes(head)) {
        return 'America/New_York';
    }
    if (['SSE', 'SZSE', 'SH', 'SZ', 'BSE', 'DCE', 'SHFE', 'CZCE',
         'CFFEX', 'INE', 'GFEX'].includes(head)) {
        return 'Asia/Shanghai';
    }
    // 加密源当前同样按 TZ_OFFSET_HOURS（默认 +8）平移 → 内部是北京时间墙上时钟
    if (/^(BINANCE|BYBIT|OKX)/.test(head)) return 'Asia/Shanghai';
    if (head === 'FX' || head === 'GLOBAL_FX') return 'UTC';
    if (head === 'GLOBAL') {
        const tail = text.slice(text.indexOf('.') + 1);
        if (/(N225|TOPX|JP)/.test(tail)) return 'Asia/Tokyo';
        if (/(HSI|HSCEI|HK50)/.test(tail)) return 'Asia/Hong_Kong';
        if (/(FTSE|UKX)/.test(tail)) return 'Europe/London';
        if (/(DAX|SX5E)/.test(tail)) return 'Europe/Berlin';
        if (/(CAC|FCHI)/.test(tail)) return 'Europe/Paris';
        if (/(ASX|AXJO)/.test(tail)) return 'Australia/Sydney';
        if (/(SPX|NDX|DJI|VIX|RUT|US\.)/.test(tail)) {
            return 'America/New_York';
        }
        if (/(GOLD|GC|SI|CL|NG|HG|ZS|ZC|ZW)/.test(tail)) {
            return 'America/New_York';
        }
        return 'UTC';
    }
    return 'UTC';
}

interface Parts {
    year: number;
    month: number;
    day: number;
    hour: number;
    minute: number;
    second: number;
}

function zonedParts(ms: number, timeZone: string): Parts {
    const fmt = new Intl.DateTimeFormat('en-GB', {
        timeZone,
        year: 'numeric', month: '2-digit', day: '2-digit',
        hour: '2-digit', minute: '2-digit', second: '2-digit',
        hourCycle: 'h23',
    });
    const out: Record<string, string> = {};
    for (const part of fmt.formatToParts(new Date(ms))) {
        if (part.type && part.type !== 'literal') out[part.type] = part.value;
    }
    const num = (key: string): number => Number(out[key] || 0) || 0;
    return {
        year: num('year'), month: num('month'), day: num('day'),
        hour: num('hour') % 24, minute: num('minute'), second: num('second'),
    };
}

/** 指定时区在给定时刻相对 UTC 的秒偏移（含 DST）✓ */
export function timezoneOffsetSeconds(timeZone: string, ms: number): number {
    const tz = normalizeChartTimezone(timeZone);
    if (tz === 'UTC') return 0;
    const p = zonedParts(ms, tz);
    const asUtc = Date.UTC(p.year, p.month - 1, p.day,
        p.hour, p.minute, p.second);
    const floorMs = Math.floor(ms / 1000) * 1000;
    return Math.round((asUtc - floorMs) / 1000);
}

/** 内部时间（baseTimeZone 墙上时间编码成 UTC 秒）→ 真实 Unix 秒 ✓ */
export function chartTimeToInstant(
        timeSeconds: number, baseTimezone: string): number {
    const value = Number(timeSeconds);
    if (!Number.isFinite(value)) return value;
    const base = normalizeChartTimezone(baseTimezone);
    if (base === 'UTC') return value;
    const guessMs = value * 1000;
    let offset = timezoneOffsetSeconds(base, guessMs);
    let real = value - offset;
    const offset2 = timezoneOffsetSeconds(base, real * 1000);
    if (offset2 !== offset) real = value - offset2;
    return real;
}

/** 内部时间 → 目标显示时区的墙上时间 parts ✓ */
export function chartDisplayParts(
        timeSeconds: number, baseTimezone: string,
        displayTimezone: string): Parts {
    const real = chartTimeToInstant(timeSeconds, baseTimezone);
    return zonedParts(real * 1000, normalizeChartTimezone(displayTimezone));
}

function pad2(value: number): string {
    return String(value).padStart(2, '0');
}

export function formatChartDateTime(
        timeSeconds: number, baseTimezone: string,
        displayTimezone: string, seconds = false): string {
    const value = Number(timeSeconds);
    if (!Number.isFinite(value) || value <= 0) return '--';
    const p = chartDisplayParts(value, baseTimezone, displayTimezone);
    return `${p.year}-${pad2(p.month)}-${pad2(p.day)} `
        + `${pad2(p.hour)}:${pad2(p.minute)}`
        + (seconds ? `:${pad2(p.second)}` : '');
}

/** LWC 时间轴刻度格式化（TickMarkType: 0 年 / 1 月 / 2 日 / 3 时分 / 4 时分秒）✓ */
export function formatChartTick(
        timeSeconds: number, tickMarkType: number,
        baseTimezone: string, displayTimezone: string,
        lang?: AppLanguage): string {
    const value = Number(timeSeconds);
    if (!Number.isFinite(value)) return '';
    const p = chartDisplayParts(value, baseTimezone, displayTimezone);
    const english = (lang || getAppLanguage()) === 'en';
    const type = Number(tickMarkType) || 0;
    if (type === 0) return String(p.year);
    if (type === 1) {
        const months = english
            ? ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun',
               'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
            : ['1月', '2月', '3月', '4月', '5月', '6月',
               '7月', '8月', '9月', '10月', '11月', '12月'];
        return months[Math.max(0, Math.min(11, p.month - 1))];
    }
    if (type === 2) return english ? String(p.day) : `${p.day}日`;
    if (type === 4) {
        return `${pad2(p.hour)}:${pad2(p.minute)}:${pad2(p.second)}`;
    }
    return `${pad2(p.hour)}:${pad2(p.minute)}`;
}

/** 十字线竖标签时间：完整日期 + 秒 ✓ */
export function formatChartCrosshairTime(
        timeSeconds: number, baseTimezone: string,
        displayTimezone: string): string {
    return formatChartDateTime(timeSeconds, baseTimezone, displayTimezone, true);
}

export function timezoneOffsetLabel(timeZone: string, at = new Date()): string {
    const tz = normalizeChartTimezone(timeZone);
    const offset = timezoneOffsetSeconds(tz, at.getTime()) / 3600;
    if (!Number.isFinite(offset) || offset === 0) return 'UTC';
    const sign = offset > 0 ? '+' : '';
    const text = Number.isInteger(offset) ? String(offset) : offset.toFixed(1);
    return `UTC${sign}${text}`;
}

export function chartTimezoneLabel(timeZone: string): string {
    const tz = normalizeChartTimezone(timeZone);
    if (tz === 'UTC') return 'UTC';
    return `${timezoneOffsetLabel(tz)} · ${tz.split('/').pop()!.replace('_', ' ')}`;
}
