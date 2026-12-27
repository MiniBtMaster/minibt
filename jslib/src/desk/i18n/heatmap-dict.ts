/** Auto-generated Phase 3 i18n dictionary (see scripts / plan). */
import { getAppLanguage } from '../app-language';

export const HEATMAP_EN: Record<string, string> = {
    "{v1} {v2}{v3}% {v4}只": "{v1} {v2}{v3}% {v4} symbols",
    "停": "Halt",
    "涨": "Up",
    "跌": "Down",
    "持": "Held",
    "{v1}万亿": "{v1}T",
    "{v1}亿": "{v1}B",
    "{v1}万": "{v1}K",
    "市值": "Market Cap",
    "等权": "Equal Weight",
    "区间成交额": "Interval Amount",
    "{v1}% {v2}只": "{v1}% {v2} symbols",
    "{v1}只": "{v1} symbols",
    "涨 {v1} · 跌 {v2} · 平 {v3}": "Up {v1} · Down {v2} · Flat {v3}",
    "点击下钻": "Click to drill down",
    "上涨 {v1}": "Advancing {v1}",
    "下跌 {v1}": "Declining {v1}",
    "平盘 {v1}": "Unchanged {v1}",
    "涨停 {v1}": "Limit up {v1}",
    "跌停 {v1}": "Limit down {v1}",
    "<div>最强 {v1}": "<div>Strongest {v1}",
    "<div>最弱 {v1}": "<div>Weakest {v1}",
    "<div><b>{v1}</b> · {v2}只</div>": "<div><b>{v1}</b> · {v2} symbols</div>",
    "· 盈亏 {v1}": "· P&L {v1}",
    "<div>持仓 {v1} {v2}手": "<div>Position {v1} {v2} lots",
    "· 成本 {v1}{v2}{v3}</div>": "· Cost {v1}{v2}{v3}</div>",
    "市场默认": "Market Default",
    "行业规则": "Industry Rule",
    "分组规则": "Group Rule",
    "自选规则": "Watchlist Rule",
    "规则": "Rule",
    "放量{v1}倍": "Volume {v1}×",
    "命中 {v1} 个</span>": "{v1} hits</span>",
    "· 命中 {v1} 个": "· {v1} hits",
    ">规则 {v1}": ">Rule {v1}",
    "· 已高亮": "· Highlighted",
    "· 已筛选": "· Filtered",
    "· 点击查看审计（Shift 只看 / Alt 高亮）": "· Click to view audit (Shift = only / Alt = highlight)",
    "成交量": "Volume",
    "成交额": "Amount",
    "点击标签下钻": "Click label to drill down",
    "加权 {v1}{v2}%": "Weighted {v1}{v2}%",
    "点击查看同规则标的列表": "Click to view symbols with the same rule",
    "点击定位到审计记录": "Click to locate the audit record",
    "关闭": "Off",
    "多": "Long",
    "空": "Short",
    "平": "Flat",
    "规则 {v1}": "Rule {v1}",
    "持仓 {v1} {v2}手": "Position {v1} {v2} lots",
    "成本 {v1}": "Cost {v1}",
    "盈亏 {v1}": "P&L {v1}",
    "命中 {v1} 个": "{v1} hits",
    "已高亮": "Highlighted",
    "已筛选": "Filtered",
    "点击查看审计（Shift 只看 / Alt 高亮）": "Click to view audit (Shift = only / Alt = highlight)",
};

/** Translate a static UI string or template for the current language (en only). */
export function heatmapT(source: string, params?: Record<string, string | number>): string {
    const raw = String(source ?? '');
    const en = getAppLanguage() === 'en' && /[\u4e00-\u9fff]/.test(raw)
        ? (HEATMAP_EN[raw] ?? raw) : raw;
    if (!params) return en;
    return en.replace(/\{(\w+)\}/g, (whole, name: string) => (
        params[name] === undefined ? whole : String(params[name])
    ));
}
