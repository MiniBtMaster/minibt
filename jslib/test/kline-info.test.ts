import { describe, expect, it } from 'vitest';
import { formatKlineInfo, symbolBadgeHtml } from '../src/desk/kline-info';

describe('kline info', () => {
    it('一行包含图标 / 名称 / 周期 / 市场 / OHLC / 涨跌', () => {
        const html = formatKlineInfo({
            symbol: 'DCE.v2701',
            name: 'V2701',
            cycle: '1分',
            market: 'DCE',
            decimals: 3,
            previousClose: 8386,
            bar: {
                time: 1765500000, open: 8389, high: 8395,
                low: 8388, close: 8391, volume: 3918,
            },
        });
        expect(html).toContain('desk-kline-badge');
        expect(html).toContain('V2701');
        expect(html).toContain('1分');
        expect(html).toContain('DCE');
        expect(html).toContain('开8389.000');
        expect(html).toContain('高8395.000');
        expect(html).toContain('低8388.000');
        expect(html).toContain('收8391.000');
        expect(html).toContain('量3918');
        expect(html).toContain('涨跌+5.000');
        expect(html).not.toContain('日期 = ');
        expect(html).not.toContain('开 = ');
        expect(html).not.toContain('涨跌 = ');
        expect(html).toContain('+0.06%');
        expect(html).not.toContain('<br');
    });

    it('图标取合约首字母并稳定配色', () => {
        expect(symbolBadgeHtml('DCE.v2701')).toContain('>V</span>');
        expect(symbolBadgeHtml('DCE.v2701')).toBe(
            symbolBadgeHtml('DCE.v2701'));
    });
});
