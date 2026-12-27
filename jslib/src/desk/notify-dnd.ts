/** 通知免打扰：交易时段（含节假日 / 半日市 / 美股夏令时）与自定义时段判断 ✓ */
import { MARKET_HOLIDAY_DATA } from './market-holidays-data';

export const DND_MARKET_LABELS: Record<string, string> = {
    all: '全部市场', CN: 'A股', HK: '港股', US: '美股(北京时间)',
};
export const DND_MODE_LABELS: Record<string, string> = {
    window: '自定义时段', trading: '仅交易时段', all: '全天',
};

/** 主要节假日与半日市（ISO 日期；后端同一份 JSON 生成的静态数据 ✓） */
const HOLIDAY_DATA = MARKET_HOLIDAY_DATA as unknown as {
    holidays?: Record<string, string[]>;
    half_days?: Record<string, string[]>;
};
const MARKET_HOLIDAYS: Record<string, string[]> = {
    CN: HOLIDAY_DATA.holidays?.CN || [],
    HK: HOLIDAY_DATA.holidays?.HK || [],
    US: HOLIDAY_DATA.holidays?.US || [],
};
const MARKET_HALF_DAYS: Record<string, string[]> = {
    CN: HOLIDAY_DATA.half_days?.CN || [],
    HK: HOLIDAY_DATA.half_days?.HK || [],
    US: HOLIDAY_DATA.half_days?.US || [],
};

export interface MarketHolidayOverride {
    holidays?: Record<string, string[]>;
    half_days?: Record<string, string[]>;
}

/** 后端下发的日历覆盖（`market_calendar` 补丁；null = 用生成的数据） ✓ */
let runtimeHolidayData: MarketHolidayOverride | null = null;

export function setMarketHolidayData(
        data: MarketHolidayOverride | null): void {
    runtimeHolidayData = data && typeof data === 'object' ? data : null;
}

export function marketHolidayOverride(): MarketHolidayOverride | null {
    return runtimeHolidayData;
}

function holidayList(market: string,
                     section: 'holidays' | 'half_days'): string[] {
    const override = runtimeHolidayData?.[section]?.[market];
    if (Array.isArray(override) && override.length) {
        return override.map((item) => String(item));
    }
    const base = section === 'holidays' ? MARKET_HOLIDAYS : MARKET_HALF_DAYS;
    return base[market] || [];
}

function clockMinutes(value: unknown, fallback: number): number {
    const match = /^(\d{1,2}):(\d{2})$/.exec(String(value || '').trim());
    if (!match) return fallback;
    const hours = Math.max(0, Math.min(23, Number(match[1])));
    const minutes = Math.max(0, Math.min(59, Number(match[2])));
    return hours * 60 + minutes;
}

function monthDay(date: Date): string {
    const pad = (value: number) => String(value).padStart(2, '0');
    return `${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

function isoDate(date: Date): string {
    return `${date.getFullYear()}-${monthDay(date)}`;
}

/** 日期是否在列表中：ISO 日期优先；缺失年份回退到最近年度同月日 ✓ */
function dayListed(list: string[], date: Date): boolean {
    if (!list.length) return false;
    const iso = isoDate(date);
    if (!list.some((item) => item.length >= 10)) {
        return list.includes(iso.slice(5));
    }
    const year = iso.slice(0, 4);
    if (list.some((item) => item.startsWith(`${year}-`))) {
        return list.includes(iso);
    }
    const years = [...new Set(list.map((item) => item.slice(0, 4)))]
        .filter(Boolean).sort();
    const fallback = years.filter((item) => item <= year).pop()
        || years[0] || '';
    return !!fallback && list.some((item) =>
        item.startsWith(`${fallback}-`) && item.slice(5) === iso.slice(5));
}

function isHoliday(market: string, date: Date): boolean {
    return dayListed(holidayList(market, 'holidays'), date);
}

function isHalfDay(market: string, date: Date): boolean {
    return dayListed(holidayList(market, 'half_days'), date);
}

/** 美国夏令时：3 月第二个周日 ~ 11 月第一个周日（按本地日期近似） */
function usDstActive(date: Date): boolean {
    const year = date.getFullYear();
    const nthSunday = (month: number, nth: number): number => {
        const first = new Date(year, month, 1);
        const offset = (7 - first.getDay()) % 7;
        return new Date(year, month, 1 + offset + 7 * (nth - 1)).getTime();
    };
    const stamp = date.getTime();
    return stamp >= nthSunday(2, 2) && stamp < nthSunday(10, 1);
}

export function marketTradingActive(market: string,
                                    now = Date.now()): boolean {
    const date = new Date(now);
    const day = date.getDay();
    const cur = date.getHours() * 60 + date.getMinutes();
    const markets = market === 'all' ? ['CN', 'HK', 'US'] : [market];
    return markets.some((item) => {
        if (item === 'CN') {
            if (day < 1 || day > 5 || isHoliday('CN', date)) return false;
            return (cur >= 9 * 60 + 15 && cur < 11 * 60 + 30)
                || (cur >= 13 * 60 && cur < 15 * 60);
        }
        if (item === 'HK') {
            if (day < 1 || day > 5 || isHoliday('HK', date)) return false;
            const half = isHalfDay('HK', date);
            return (cur >= 9 * 60 + 30 && cur < 12 * 60)
                || (!half && cur >= 13 * 60 && cur < 16 * 60);
        }
        const dst = usDstActive(date);
        const openMin = dst ? 21 * 60 + 30 : 22 * 60 + 30;
        const prev = new Date(now - 24 * 3600 * 1000);
        const prevDst = usDstActive(prev);
        const prevHalf = isHalfDay('US', prev);
        const closeMin = prevDst
            ? (prevHalf ? 60 : 4 * 60)
            : (prevHalf ? 120 : 5 * 60);
        if (cur >= openMin) {
            return day >= 1 && day <= 5 && !isHoliday('US', date);
        }
        if (cur < closeMin) {
            if (day < 2 || day > 6) return false;
            return !isHoliday('US', prev);
        }
        return false;
    });
}

export function notifyDndActive(cfg: unknown, kind: 'probe' | 'alert',
                                now = Date.now()): boolean {
    if (!cfg || typeof cfg !== 'object') return false;
    const src = cfg as Record<string, unknown>;
    const flag = kind === 'probe' ? src.enabled : src.alertEnabled;
    if (!(flag === true || flag === 1
        || String(flag).toLowerCase() === 'true')) {
        return false;
    }
    const mode = String(src.mode || 'window');
    if (mode === 'all') return true;
    if (mode === 'trading') {
        return marketTradingActive(String(src.market || 'all'), now);
    }
    const date = new Date(now);
    const cur = date.getHours() * 60 + date.getMinutes();
    const start = clockMinutes(src.start, 22 * 60);
    const end = clockMinutes(src.end, 8 * 60);
    if (start === end) return false;
    return start < end
        ? (cur >= start && cur < end)
        : (cur >= start || cur < end);
}
