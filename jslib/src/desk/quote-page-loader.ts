/** 行情报价页按需加载：desk-quote.js ✓ */
import { getAppLanguage } from './app-language';
import { loadPageBundle } from './lazy-page';

export interface QuotePageBundle {
    QuotePage: typeof import('./quote-page').QuotePage;
}

export interface QuotePageEnBundle {
    QUOTE_PAGE_EN: Record<string, string>;
}

let enDictionary: Promise<QuotePageEnBundle | null> | null = null;

/**
 * 英文词典 chunk（`desk-quote-en.js`）：只有英文界面才下载 ✓
 *
 * 中文界面直接返回已 resolve 的 null（不浪费一次请求）；
 * 注入后 `quotePageT` 从共享全局读到词典，同时触发 DOM 重扫翻译 ✓
 */
export function ensureQuotePageEnDict(): Promise<QuotePageEnBundle | null> {
    if (getAppLanguage() !== 'en') return Promise.resolve(null);
    if (!enDictionary) {
        enDictionary = loadPageBundle<QuotePageEnBundle>(
            'quote-page-en', 'desk-quote-en.js', 'DeskQuotePageEn')
            .catch((error) => {
                enDictionary = null;
                console.warn('[desk] 行情报价英文词典加载失败', error);
                return null;
            });
    }
    return enDictionary;
}

export function loadQuotePageBundle(): Promise<QuotePageBundle> {
    // ★ 英文界面：先等词典 chunk 就绪，再实例化页面（否则首帧文案是中文 ✓）
    return ensureQuotePageEnDict().then(() => loadPageBundle<QuotePageBundle>(
        'quote-page', 'desk-quote.js', 'DeskQuoteBundle'));
}
