/** Phase 3 i18n dictionary: right-side Level 2 quote panel. */
import { getAppLanguage } from '../app-language';

export const QUOTE_PANEL_EN: Record<string, string> = {
    "最新": "Last",
    "涨跌": "Chg",
    "涨跌幅": "Chg %",
    "昨结": "Prev Settle",
    "结算": "Settle",
    "今开": "Open",
    "最高": "High",
    "最低": "Low",
    "成交量": "Volume",
    "持仓量": "Open Interest",
    "额": "Amount",
    "时间": "Time",
    "价格": "Price",
    "手数": "Size",
    "方向": "Side",
    "买": "Buy",
    "卖": "Sell",
    "平": "Close",
    "多": "Long",
    "空": "Short",
    "中性": "Neutral",
    "买盘": "Buy",
    "卖盘": "Sell",
    "{v1}亿": "{v1}B",
    "{v1}万": "{v1}K",
    "二级报价": "Level 2 Quote",
    "收起 / 展开 5 档买卖": "Collapse / expand 5 levels",
    "卖{v1}": "Ask {v1}",
    "买{v1}": "Bid {v1}",
    "买 {v1}": "Bid {v1}",
    "卖 {v1}": "Ask {v1}",
    "失衡 {v1}{v2}%": "Imbalance {v1}{v2}%",
    "点差 {v1}": "Spread {v1}",
    "点一下：把 {v1} 填到下单价格框（卖出价 → 买入）": "Click to fill {v1} into the order price box (ask price → buy)",
    "点一下：把 {v1} 填到下单价格框（买入价 → 卖出）": "Click to fill {v1} into the order price box (bid price → sell)",
};

/** Translate a static UI string or template for the current language (en only). */
export function quotePanelT(source: string, params?: Record<string, string | number>): string {
    const raw = String(source ?? '');
    const en = getAppLanguage() === 'en' && /[\u4e00-\u9fff]/.test(raw)
        ? (QUOTE_PANEL_EN[raw] ?? raw) : raw;
    if (!params) return en;
    return en.replace(/\{(\w+)\}/g, (whole, name: string) => (
        params[name] === undefined ? whole : String(params[name])
    ));
}