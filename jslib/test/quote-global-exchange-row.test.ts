import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { installDom } from './dom';
import { setAppLanguage } from '../src/desk/app-language';
import { QuotePage } from '../src/desk/quote-page';
import {
    QUOTE_PAGE_EN, quotePageT, setQuotePageEnDict,
} from '../src/desk/i18n/quote-page-dict';

beforeEach(() => {
    installDom();
    setAppLanguage('en');
    setQuotePageEnDict(QUOTE_PAGE_EN);
});

afterEach(() => {
    setAppLanguage('zh');
    setQuotePageEnDict({});
});

function makePage(): { page: any; sent: any[] } {
    const page: any = Object.create(QuotePage.prototype);
    const sent: any[] = [];
    page.filter = { market: '', type: '', exchange: '', text: '' };
    page.categoryRow = document.createElement('div');
    page.typeRow = document.createElement('div');
    page.exchangeRow = document.createElement('div');
    page._syncDeltaAlertSelects = () => {};
    page.options = { onFilterChange: (filter: any) => sent.push(filter) };
    return { page, sent };
}

describe('行情报价页：全球市场隐藏交易所行 + 交易所标签英文', () => {
    it('切到全球：隐藏交易所行并清空 exchange；切回期货恢复显示', () => {
        const { page, sent } = makePage();
        page.setCategories([
            { key: '', label: '全部' },
            { key: 'futures', label: '期货' },
            { key: 'global', label: '全球' },
        ], '');
        page.setTypes([{ key: 'FUT', label: '期货' }], 'FUT');
        page.setExchanges([
            { key: 'CFFEX', label: '中金所' },
            { key: 'INE', label: '能源交易所(原油)' },
        ], 'CFFEX');
        expect(page.filter).toMatchObject({
            market: '', type: 'FUT', exchange: 'CFFEX',
        });
        expect(page.exchangeRow.style.display).toBe('');

        const globalChip = page.categoryRow.children
            .find((item: any) => item.dataset.key === 'global');
        globalChip.click();
        expect(page.filter.market).toBe('global');
        expect(page.filter.exchange).toBe('');
        expect(page.exchangeRow.style.display).toBe('none');
        expect(sent[sent.length - 1]).toMatchObject({
            market: 'global', exchange: '',
        });

        page.setTypes([{ key: 'GLOBAL_INDEX', label: '指数' }], 'GLOBAL_INDEX');
        page.setExchanges([], '');
        expect(page.exchangeRow.style.display).toBe('none');
        expect(page.filter.type).toBe('GLOBAL_INDEX');

        const futuresChip = page.categoryRow.children
            .find((item: any) => item.dataset.key === 'futures');
        futuresChip.click();
        page.setTypes([{ key: 'FUT', label: '期货' }], 'FUT');
        page.setExchanges([
            { key: 'CFFEX', label: '中金所' },
            { key: 'GFEX', label: '广州期货交易所' },
        ], 'CFFEX');
        expect(page.exchangeRow.style.display).toBe('');
        expect(page.exchangeRow.querySelector('.desk-chip').textContent)
            .toBe('CFFEX');
    });

    it('行情 / 类型 / 交易所标签走英文词典（含 All-* / Futures-* 漏译项）', () => {
        const expected: Array<[string, string]> = [
            ['能源交易所(原油)', 'INE (Crude Oil)'],
            ['广州期货交易所', 'GFEX'],
            ['港股期权', 'HK Options'],
            ['美股期权', 'US Options'],
            ['币安U本位', 'Binance USDT-M'],
            ['欧易U本位', 'OKX USDT-M'],
            ['Bybit U本位', 'Bybit USDT-M'],
            ['币安币本位', 'Binance COIN-M'],
            ['指数', 'Index'],
            ['期权', 'Options'],
            ['现货', 'Spot'],
        ];
        for (const [zh, en] of expected) {
            expect(quotePageT(zh), zh).toBe(en);
        }
        const { page } = makePage();
        page.setTypes([
            { key: 'INDEX', label: '指数' },
            { key: 'OPTION', label: '期权' },
        ], 'INDEX');
        page.setExchanges([
            { key: 'INE', label: '能源交易所(原油)' },
            { key: 'GFEX', label: '广州期货交易所' },
            { key: 'HK_SECURITY', label: '港股期权' },
            { key: 'US_SECURITY', label: '美股期权' },
        ], 'INE');
        const labels = page.exchangeRow.children
            .map((node: any) => node.textContent);
        expect(labels).toEqual([
            'INE (Crude Oil)', 'GFEX', 'HK Options', 'US Options',
        ]);
        expect(page.exchangeRow.children[0].title)
            .toBe('Show only contracts in "INE (Crude Oil)"');
    });
});
