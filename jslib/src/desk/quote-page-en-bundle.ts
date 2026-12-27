/**
 * 行情报价页英文词典（懒加载 chunk `desk-quote-en.js`）✓
 *
 * `QUOTE_PAGE_EN` 有 ~836 条（gzip 后约 17KB）：中文界面根本用不到，却一直
 * 跟着 `desk-quote.js` 下载。现在拆成本 chunk：
 *
 *  - 英文界面：`quote-page-loader.ts` 先加载本 chunk 再实例化 QuotePage ✓
 *  - 中文界面：永不下载（`desk-quote.js` 直接轻装上阵 ✓）
 *  - 运行中切到英文：`app.ts` 调 `ensureQuotePageEnDict()` 加载本 chunk，
 *    `registerUiEnBundle` 会触发 `refreshDomLanguage()` 重扫 DOM ✓
 */
import {
    QUOTE_PAGE_EN, setQuotePageEnDict,
} from './i18n/quote-page-dict';
import { registerUiEnBundle } from './ui-i18n-client';

setQuotePageEnDict(QUOTE_PAGE_EN);
registerUiEnBundle(QUOTE_PAGE_EN);

const bundle = { QUOTE_PAGE_EN };

(window as unknown as { DeskQuotePageEn?: typeof bundle }).DeskQuotePageEn =
    bundle;
