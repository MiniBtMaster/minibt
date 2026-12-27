/**
 * desk 语言感知格式化工具（Phase 0 i18n）✓
 *
 * 统一中英格式口径（见 MINIBT_DESK_I18N_PLAN.md §1.4）：
 * - 数字：千分位（en-US / zh-CN 同为逗号分组）；
 * - 日期时间：中英统一 `YYYY-MM-DD HH:mm:ss`（24 小时制，避免 12/24 歧义）；
 * - 时长 / 相对时间：中文用中文单位，英文用英文单位（完整写法单复数正确；紧凑标签用 s/m/h/d）。
 *
 * 用法示例（后续页面迁移时替换硬编码 `toLocaleString('zh-CN')`）：
 *   formatNumber(12345.678)          → "12,345.678"
 *   formatDateTime('2026-12-24 22:55:00') → "2026-12-24 22:55:00"
 *   formatDuration(125)              → zh "2 分钟" / en "2 minutes"
 *   formatRelative(ts)               → zh "3 分钟前" / en "3 minutes ago"
 */
import { getAppLanguage, type AppLanguage } from './app-language';

/** 当前语言对应的 BCP-47 locale 标签（en → en-US，zh → zh-CN）✓ */
export function localeTag(lang?: AppLanguage): string {
    return (lang || getAppLanguage()) === 'en' ? 'en-US' : 'zh-CN';
}

function isEnglish(lang?: AppLanguage): boolean {
    return (lang || getAppLanguage()) === 'en';
}

function toFiniteNumber(value: unknown): number | null {
    if (typeof value === 'number') return Number.isFinite(value) ? value : null;
    if (typeof value === 'string') {
        const text = value.trim().replace(/,/g, '');
        if (!text) return null;
        const number = Number(text);
        return Number.isFinite(number) ? number : null;
    }
    return null;
}

function toDate(value: unknown): Date | null {
    if (value instanceof Date) {
        return Number.isNaN(value.getTime()) ? null : value;
    }
    if (typeof value === 'number') {
        if (!Number.isFinite(value)) return null;
        const date = new Date(value);
        return Number.isNaN(date.getTime()) ? null : date;
    }
    if (typeof value === 'string') {
        const text = value.trim();
        if (!text) return null;
        // `YYYY-MM-DD[ HH:mm[:ss]]` 按本地时间解析（避免无时区 ISO 被当成 UTC）
        const match = text.match(
            /^(\d{4})[-/](\d{1,2})[-/](\d{1,2})(?:[ T](\d{1,2}):(\d{2})(?::(\d{2}))?)?$/);
        if (match) {
            const date = new Date(
                Number(match[1]), Number(match[2]) - 1, Number(match[3]),
                Number(match[4] || 0), Number(match[5] || 0), Number(match[6] || 0),
            );
            return Number.isNaN(date.getTime()) ? null : date;
        }
        const date = new Date(text);
        return Number.isNaN(date.getTime()) ? null : date;
    }
    return null;
}

function pad2(value: number): string {
    return value < 10 ? `0${value}` : String(value);
}

export interface FormatNumberOptions {
    /** 固定小数位（不传则按原值，最多保留 6 位小数） */
    digits?: number;
    /** 无效值（null / '' / 非数字）的兜底文案，默认 `—` */
    fallback?: string;
    lang?: AppLanguage;
}

/** 千分位数字格式化（语言感知；中英分组一致）✓ */
export function formatNumber(value: unknown, options: FormatNumberOptions = {}): string {
    const number = toFiniteNumber(value);
    if (number === null) return options.fallback ?? '—';
    const digits = options.digits;
    const intlOptions: Intl.NumberFormatOptions = digits === undefined
        ? { maximumFractionDigits: 6 }
        : {
            minimumFractionDigits: Math.max(0, Math.floor(digits)),
            maximumFractionDigits: Math.max(0, Math.floor(digits)),
        };
    try {
        return new Intl.NumberFormat(localeTag(options.lang), intlOptions).format(number);
    } catch {
        return String(number);
    }
}

export interface FormatDateTimeOptions {
    /** 是否显示秒（默认 true → `YYYY-MM-DD HH:mm:ss`） */
    seconds?: boolean;
    /** 只显示日期 `YYYY-MM-DD` */
    dateOnly?: boolean;
    /** 无效值兜底（默认原样返回字符串 / 空串） */
    fallback?: string;
    /** 中英格式相同；保留参数便于统一签名 */
    lang?: AppLanguage;
}

/** 日期时间格式化：中英统一 `YYYY-MM-DD HH:mm:ss`（24 小时制）✓ */
export function formatDateTime(value: unknown, options: FormatDateTimeOptions = {}): string {
    const date = toDate(value);
    if (!date) {
        if (options.fallback !== undefined) return options.fallback;
        return typeof value === 'string' ? value : '';
    }
    const day = `${date.getFullYear()}-${pad2(date.getMonth() + 1)}-${pad2(date.getDate())}`;
    if (options.dateOnly) return day;
    const hm = `${pad2(date.getHours())}:${pad2(date.getMinutes())}`;
    return options.seconds === false
        ? `${day} ${hm}` : `${day} ${hm}:${pad2(date.getSeconds())}`;
}

export interface FormatDurationOptions {
    /** 紧凑标签：en `3s / 2m / 1h / 2d`，zh `3 秒 / 2 分钟 / 1 小时 / 2 天`（默认 false = 完整写法） */
    compact?: boolean;
    lang?: AppLanguage;
}

/** 时长格式化（输入秒数；取最大整单位并四舍五入）✓ */
export function formatDuration(seconds: unknown, options: FormatDurationOptions = {}): string {
    const value = toFiniteNumber(seconds);
    if (value === null) return '—';
    const abs = Math.abs(value);
    let amount: number;
    let unit: 's' | 'm' | 'h' | 'd';
    if (abs < 60) {
        amount = Math.round(abs);
        unit = amount >= 60 ? 'm' : 's';
        if (unit === 'm') amount = 1;
    } else if (abs < 3600) {
        amount = Math.round(abs / 60);
        unit = 'm';
        if (amount >= 60) { amount = 1; unit = 'h'; }
    } else if (abs < 86400) {
        amount = Math.round(abs / 3600);
        unit = 'h';
        if (amount >= 24) { amount = 1; unit = 'd'; }
    } else {
        amount = Math.round(abs / 86400);
        unit = 'd';
    }
    const sign = value < 0 && amount > 0 ? '-' : '';
    const en = isEnglish(options.lang);
    const compact = options.compact === true;
    if (en) {
        if (compact) return `${sign}${amount}${unit}`;
        const names: Record<typeof unit, string> = {
            s: 'second', m: 'minute', h: 'hour', d: 'day',
        };
        return `${sign}${amount} ${names[unit]}${amount === 1 ? '' : 's'}`;
    }
    const zhNames: Record<typeof unit, string> = {
        s: '秒', m: '分钟', h: '小时', d: '天',
    };
    return `${sign}${amount} ${zhNames[unit]}`;
}

export interface FormatRelativeOptions {
    /** 参考时间（默认当前时间；测试可传固定值） */
    now?: number | Date;
    lang?: AppLanguage;
}

/** 相对时间格式化（刚刚 / N 分钟前 / N 小时前 / 今天 HH:mm / 昨天 HH:mm / MM-DD HH:mm）✓ */
export function formatRelative(value: unknown, options: FormatRelativeOptions = {}): string {
    const date = toDate(value);
    if (!date) return typeof value === 'string' ? value : '';
    const now = toDate(options.now ?? Date.now()) || new Date();
    const en = isEnglish(options.lang);
    const diff = now.getTime() - date.getTime();
    const hm = `${pad2(date.getHours())}:${pad2(date.getMinutes())}`;
    if (diff >= 0 && diff < 60_000) return en ? 'Just now' : '刚刚';
    if (diff >= 0 && diff < 3_600_000) {
        const minutes = Math.max(1, Math.floor(diff / 60_000));
        return en
            ? `${minutes} minute${minutes === 1 ? '' : 's'} ago`
            : `${minutes} 分钟前`;
    }
    if (diff >= 0 && diff < 86_400_000) {
        const hours = Math.max(1, Math.floor(diff / 3_600_000));
        return en
            ? `${hours} hour${hours === 1 ? '' : 's'} ago`
            : `${hours} 小时前`;
    }
    const startOfDay = (d: Date): number =>
        new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
    const dayDiff = Math.round((startOfDay(now) - startOfDay(date)) / 86_400_000);
    if (dayDiff === 0) return en ? `Today ${hm}` : `今天 ${hm}`;
    if (dayDiff === 1) return en ? `Yesterday ${hm}` : `昨天 ${hm}`;
    if (dayDiff === -1) return en ? `Tomorrow ${hm}` : `明天 ${hm}`;
    const monthDay = `${pad2(date.getMonth() + 1)}-${pad2(date.getDate())} ${hm}`;
    if (date.getFullYear() === now.getFullYear()) return monthDay;
    return `${date.getFullYear()}-${monthDay}`;
}