import { describe, expect, it } from 'vitest';
import {
    CHART_TIMEZONE_OPTIONS, chartBaseTimezone, defaultChartTimezone,
    formatChartDateTime, formatChartTick, normalizeChartTimezone,
} from '../src/desk/chart-timezone';
import { formatKlineInfo } from '../src/desk/kline-info';

describe('图表时区转换 ✓', () => {
    it('中文默认东八区 / 英文默认 UTC；非法值回退', () => {
        expect(defaultChartTimezone('zh')).toBe('Asia/Shanghai');
        expect(defaultChartTimezone('en')).toBe('UTC');
        expect(normalizeChartTimezone('Asia/Shanghai')).toBe('Asia/Shanghai');
        expect(normalizeChartTimezone('bad/zone', 'UTC')).toBe('UTC');
        expect(CHART_TIMEZONE_OPTIONS.some((item) =>
            item.value === 'Asia/Shanghai')).toBe(true);
    });

    it('国内期货内部东八区墙上时间：东八区 20:59 / UTC 12:59 ✓', () => {
        const internal = Date.UTC(2026, 11, 17, 20, 59) / 1000;
        expect(formatChartDateTime(internal, 'Asia/Shanghai',
            'Asia/Shanghai')).toBe('2026-12-17 20:59');
        expect(formatChartDateTime(internal, 'Asia/Shanghai', 'UTC'))
            .toBe('2026-12-17 12:59');
    });

    it('本地 CSV 真实 UTC 12:59 → 默认东八区显示 20:59 ✓', () => {
        const internal = Date.UTC(2026, 11, 17, 12, 59) / 1000;
        expect(formatChartDateTime(internal, 'UTC', 'Asia/Shanghai'))
            .toBe('2026-12-17 20:59');
        expect(formatChartMode(internal)).toBe('2026-12-17 12:59');
    });

    it('纽约夏令时 / 冬令时按 IANA 规则转换', () => {
        const summer = Date.UTC(2026, 6, 1, 12, 0) / 1000;
        expect(formatChartDateTime(summer, 'UTC', 'America/New_York'))
            .toBe('2026-07-01 08:00');
        const winter = Date.UTC(2026, 11, 17, 12, 0) / 1000;
        expect(formatChartDateTime(winter, 'UTC', 'America/New_York'))
            .toBe('2026-12-17 07:00');
    });

    it('时间轴刻度与 K 线信息使用同一时区', () => {
        const internal = Date.UTC(2026, 11, 17, 20, 59) / 1000;
        expect(formatChartTick(internal, 3, 'Asia/Shanghai', 'Asia/Shanghai'))
            .toBe('20:59');
        expect(formatChartTick(internal, 3, 'Asia/Shanghai', 'UTC'))
            .toBe('12:59');
        const html = formatKlineInfo({
            symbol: 'DCE.l2701', name: '塑料2701', cycle: '1分', market: 'DCE',
            timezone: 'Asia/Shanghai', baseTimezone: 'Asia/Shanghai',
            bar: { time: internal, open: 1, high: 2, low: 1, close: 2 },
        });
        expect(html).toContain('2026-12-17 20:59');
    });

    it('品种基准时区映射', () => {
        expect(chartBaseTimezone('DCE.l2701')).toBe('Asia/Shanghai');
        expect(chartBaseTimezone('HK.00700')).toBe('Asia/Hong_Kong');
        expect(chartBaseTimezone('US.AAPL')).toBe('America/New_York');
        expect(chartBaseTimezone('BINANCE.BTCUSDT')).toBe('Asia/Shanghai');
        expect(chartBaseTimezone('DCE_l2701_60', true)).toBe('UTC');
    });
});

function formatChartMode(internal: number): string {
    return formatChartDateTime(internal, 'UTC', 'UTC');
}
