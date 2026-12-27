/**
 * Phase 0：语言感知格式化工具（desk-format）✓
 */
import { afterEach, describe, expect, it } from 'vitest';
import { setAppLanguage } from '../src/desk/app-language';
import {
    formatDateTime, formatDuration, formatNumber, formatRelative, localeTag,
} from '../src/desk/desk-format';

afterEach(() => { setAppLanguage('zh'); });

describe('desk-format：数字 / 日期 / 时长 / 相对时间（Phase 0）', () => {
    it('localeTag 随界面语言切换（en → en-US，zh → zh-CN）', () => {
        setAppLanguage('zh');
        expect(localeTag()).toBe('zh-CN');
        setAppLanguage('en');
        expect(localeTag()).toBe('en-US');
        expect(localeTag('zh')).toBe('zh-CN');
    });

    it('formatNumber：千分位 + 固定小数位 + 无效值兜底', () => {
        expect(formatNumber(12345.678)).toBe('12,345.678');
        expect(formatNumber(12345.678, { digits: 2 })).toBe('12,345.68');
        expect(formatNumber('1,234.5')).toBe('1,234.5');
        expect(formatNumber(0)).toBe('0');
        expect(formatNumber(null)).toBe('—');
        expect(formatNumber('abc', { fallback: 'N/A' })).toBe('N/A');
        // 中英分组一致
        setAppLanguage('en');
        expect(formatNumber(3000)).toBe('3,000');
    });

    it('formatDateTime：中英统一 YYYY-MM-DD HH:mm:ss（24h）+ 可选秒/仅日期', () => {
        const raw = '2026-12-24 22:55:09';
        expect(formatDateTime(raw)).toBe('2026-12-24 22:55:09');
        expect(formatDateTime(raw, { seconds: false })).toBe('2026-12-24 22:55');
        expect(formatDateTime(raw, { dateOnly: true })).toBe('2026-12-24');
        expect(formatDateTime(new Date(2026, 0, 2, 3, 4, 5))).toBe('2026-01-02 03:04:05');
        expect(formatDateTime('not-a-date')).toBe('not-a-date');
        expect(formatDateTime('', { fallback: '--' })).toBe('--');
        setAppLanguage('en');
        expect(formatDateTime(raw)).toBe('2026-12-24 22:55:09');
    });

    it('formatDuration：zh 中文单位 / en 单复数完整写法 / 紧凑标签', () => {
        setAppLanguage('zh');
        expect(formatDuration(45)).toBe('45 秒');
        expect(formatDuration(125)).toBe('2 分钟');
        expect(formatDuration(3600)).toBe('1 小时');
        expect(formatDuration(2 * 86400)).toBe('2 天');
        expect(formatDuration(-30)).toBe('-30 秒');
        expect(formatDuration(null)).toBe('—');

        setAppLanguage('en');
        expect(formatDuration(1)).toBe('1 second');
        expect(formatDuration(45)).toBe('45 seconds');
        expect(formatDuration(125)).toBe('2 minutes');
        expect(formatDuration(3600)).toBe('1 hour');
        expect(formatDuration(2 * 86400)).toBe('2 days');
        expect(formatDuration(45, { compact: true })).toBe('45s');
        expect(formatDuration(125, { compact: true })).toBe('2m');
        expect(formatDuration(3600, { compact: true })).toBe('1h');
        expect(formatDuration(2 * 86400, { compact: true })).toBe('2d');
    });

    it('formatRelative：刚刚 / 分钟前 / 小时前 / 今天 / 昨天 / 更早日期（中英）', () => {
        const now = new Date(2026, 11, 24, 22, 55, 0);
        const at = (h: number, m: number, s = 0): number =>
            new Date(2026, 11, 24, h, m, s).getTime();

        // zh
        expect(formatRelative(at(22, 54, 30), { now })).toBe('刚刚');
        expect(formatRelative(at(22, 50), { now })).toBe('5 分钟前');
        expect(formatRelative(at(20, 55), { now })).toBe('2 小时前');
        expect(formatRelative(new Date(2026, 11, 23, 16, 55), { now }))
            .toBe('昨天 16:55');
        expect(formatRelative(new Date(2026, 11, 25, 9, 0), { now }))
            .toBe('明天 09:00');
        expect(formatRelative(new Date(2026, 2, 5, 8, 9), { now }))
            .toBe('03-05 08:09');
        expect(formatRelative(new Date(2025, 11, 31, 9, 0), { now }))
            .toBe('2025-12-31 09:00');

        // en
        const en = { now, lang: 'en' as const };
        expect(formatRelative(at(22, 54, 30), en)).toBe('Just now');
        expect(formatRelative(at(22, 54), en)).toBe('1 minute ago');
        expect(formatRelative(at(22, 50), en)).toBe('5 minutes ago');
        expect(formatRelative(at(20, 55), en)).toBe('2 hours ago');
        expect(formatRelative(new Date(2026, 11, 23, 16, 55), en))
            .toBe('Yesterday 16:55');
        expect(formatRelative(new Date(2026, 11, 25, 9, 0), en))
            .toBe('Tomorrow 09:00');
        expect(formatRelative(new Date(2026, 2, 5, 8, 9), en))
            .toBe('03-05 08:09');
        expect(formatRelative(new Date(2025, 11, 31, 9, 0), en))
            .toBe('2025-12-31 09:00');
    });
});