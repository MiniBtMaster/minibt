/** 交易日历本地覆盖 JSON 解析 / 导入前预览 ✓ */
import { MARKET_HOLIDAY_DATA } from './market-holidays-data';

export type CalendarOverrideSection = 'holidays' | 'half_days';

export interface CalendarOverridePreview {
    ok: boolean;
    reason: string;
    market: string;
    section: CalendarOverrideSection;
    days: string[];
    bad: string[];
    years: number[];
    from: string;
    to: string;
    conflicts: string[];
    newDays: string[];
    keptBuiltin: string[];
}

const ISO_RE = /^\d{4}-\d{2}-\d{2}$/;

function validDate(text: string): boolean {
    if (!ISO_RE.test(text)) return false;
    const year = Number(text.slice(0, 4));
    const month = Number(text.slice(5, 7));
    const day = Number(text.slice(8, 10));
    if (!Number.isFinite(year) || !Number.isFinite(month)
        || !Number.isFinite(day)) return false;
    const date = new Date(Date.UTC(year, month - 1, day));
    return date.getUTCFullYear() === year
        && date.getUTCMonth() === month - 1
        && date.getUTCDate() === day;
}

export function builtinDays(market: string,
                             section: CalendarOverrideSection): Set<string> {
    const data = MARKET_HOLIDAY_DATA as unknown as {
        holidays?: Record<string, string[]>;
        half_days?: Record<string, string[]>;
    };
    const map = section === 'half_days'
        ? (data.half_days || {}) : (data.holidays || {});
    return new Set(map[market] || []);
}

export function parseCalendarOverridePreview(
        text: string, market: string,
        defaultSection: CalendarOverrideSection = 'holidays'):
        CalendarOverridePreview {
    const code = String(market || 'CN').toUpperCase();
    const fallbackSection: CalendarOverrideSection =
        defaultSection === 'half_days' ? 'half_days' : 'holidays';
    let parsed: unknown;
    try {
        parsed = JSON.parse(text);
    } catch {
        return {
            ok: false, reason: 'parse', market: code,
            section: fallbackSection,
            days: [], bad: [], years: [], from: '', to: '', conflicts: [],
            newDays: [], keptBuiltin: [],
        };
    }
    let section: CalendarOverrideSection = fallbackSection;
    let source: unknown = parsed;
    if (source && typeof source === 'object' && !Array.isArray(source)) {
        const record = source as Record<string, unknown>;
        if (record.holidays && typeof record.holidays === 'object') {
            section = 'holidays';
            source = record.holidays;
        } else if (record.half_days
            && typeof record.half_days === 'object') {
            section = 'half_days';
            source = record.half_days;
        }
    }
    let days: unknown = null;
    if (Array.isArray(source)) {
        days = source;
    } else if (source && typeof source === 'object') {
        const record = source as Record<string, unknown>;
        days = record[code] ?? record[code.toLowerCase()]
            ?? Object.values(record).find((value) => Array.isArray(value));
    }
    if (!Array.isArray(days) || !days.length) {
        return {
            ok: false, reason: 'empty', market: code, section,
            days: [], bad: [], years: [], from: '', to: '', conflicts: [],
            newDays: [], keptBuiltin: [],
        };
    }
    const cleaned = days.map((item) => String(item ?? '').trim())
        .filter(Boolean);
    const valid: string[] = [];
    const bad: string[] = [];
    for (const item of cleaned) {
        if (validDate(item)) valid.push(item);
        else bad.push(item);
    }
    const unique = [...new Set(valid)].sort();
    const builtin = builtinDays(code, section);
    const uniqueSet = new Set(unique);
    const conflicts = unique.filter((day) => builtin.has(day));
    const newDays = unique.filter((day) => !builtin.has(day));
    const keptBuiltin = [...builtin].filter((day) => !uniqueSet.has(day))
        .sort();
    const years = [...new Set(unique.map((item) => Number(item.slice(0, 4))))]
        .filter((year) => Number.isFinite(year)).sort((a, b) => a - b);
    return {
        ok: bad.length === 0 && unique.length > 0,
        reason: bad.length ? 'bad-date' : (unique.length ? '' : 'empty'),
        market: code,
        section,
        days: unique,
        bad,
        years,
        from: unique[0] || '',
        to: unique[unique.length - 1] || '',
        conflicts,
        newDays,
        keptBuiltin,
    };
}
