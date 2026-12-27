/**
 * Phase 3：行情报价页 / 报价面板 / 筛选器 / 热力图中英双语覆盖 ✓
 */
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { setAppLanguage } from '../src/desk/app-language';
import { registerUiEnBundle } from '../src/desk/ui-i18n-client';
import { translateUiText } from '../src/desk/ui-i18n';
import {
    QUOTE_PAGE_EN, quotePageT, setQuotePageEnDict,
} from '../src/desk/i18n/quote-page-dict';
import { QUOTE_PANEL_EN, quotePanelT } from '../src/desk/i18n/quote-panel-dict';
import { SCREENER_EN, screenerT, screenerErrorT } from '../src/desk/i18n/screener-dict';
import { HEATMAP_EN, heatmapT } from '../src/desk/i18n/heatmap-dict';

const CJK = /[\u4e00-\u9fff]/;
const DESK = resolve(__dirname, '..', 'src', 'desk');
const PANELS = resolve(__dirname, '..', 'src', 'panels');

const DICTS: Array<{ name: string; dict: Record<string, string> }> = [
    { name: 'QUOTE_PAGE_EN', dict: QUOTE_PAGE_EN },
    { name: 'QUOTE_PANEL_EN', dict: QUOTE_PANEL_EN },
    { name: 'SCREENER_EN', dict: SCREENER_EN },
    { name: 'HEATMAP_EN', dict: HEATMAP_EN },
];

function placeholders(text: string): string[] {
    return [...text.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort();
}

function readSource(name: string, dir = DESK): string {
    return readFileSync(resolve(dir, name), 'utf8');
}

describe('Phase 3：词典完整性与辅助函数 ✓', () => {
    it('所有 Phase 3 词典 en 值非空、无中文残留、占位符与 key 一致', () => {
        const issues: string[] = [];
        for (const { name, dict } of DICTS) {
            for (const [key, value] of Object.entries(dict)) {
                if (!value.trim()) issues.push(`${name} empty: ${key}`);
                if (CJK.test(value)) {
                    issues.push(`${name} CJK leak: ${JSON.stringify(key)} → ${JSON.stringify(value)}`);
                }
                const a = placeholders(key).join(',');
                const b = placeholders(value).join(',');
                if (a !== b) {
                    issues.push(`${name} placeholders: ${JSON.stringify(key)} [${a}] → [${b}]`);
                }
            }
        }
        expect(issues).toEqual([]);
    });

    it('en：所有 Phase 3 静态词条经 translateUiText 输出英文；zh 保持中文', () => {
        for (const { dict } of DICTS) registerUiEnBundle(dict);
        setAppLanguage('en');
        const untranslated: string[] = [];
        for (const { name, dict } of DICTS) {
            for (const key of Object.keys(dict)) {
                if (key.includes('{')) continue;
                const out = translateUiText(key);
                if (out === key || CJK.test(out)) {
                    untranslated.push(`${name}: ${JSON.stringify(key)} → ${JSON.stringify(out)}`);
                }
            }
        }
        expect(untranslated).toEqual([]);
        setAppLanguage('zh');
        expect(translateUiText('二级报价')).toBe('二级报价');
        expect(translateUiText('筛选器')).toBe('筛选器');
        expect(translateUiText('全部行情缓存')).toBe('全部行情缓存');
    });

    it('辅助函数按语言填充占位符；中文模板也正确填参', () => {
        // 英文词典改为懒加载 chunk 注入共享全局 → 测试里手工注入 ✓
        setQuotePageEnDict(QUOTE_PAGE_EN);
        setAppLanguage('en');
        expect(quotePageT('关闭')).toBe('Off');
        expect(quotePageT('已关闭')).toBe('Disabled');
        expect(quotePageT('{v1}规则已更新：{v2}', { v1: 'Industry', v2: '银行' }))
            .toBe('Industry rule updated: 银行');
        expect(quotePanelT('买{v1}', { v1: 1 })).toBe('Bid 1');
        expect(quotePanelT('失衡 {v1}{v2}%', { v1: '+', v2: '3.2' }))
            .toBe('Imbalance +3.2%');
        expect(screenerT('命中 {v1} / {v2} 条（返回 {v3}）', {
            v1: 12, v2: 30, v3: 12,
        })).toBe('12 hits / 30 total (returned 12)');
        expect(screenerErrorT('脚本不能为空')).toBe('Script cannot be empty');
        expect(screenerErrorT('涨跌幅% 不支持区间')).toBe('Change % does not support ranges');
        expect(screenerErrorT('脚本太长（最多 8000 字符）'))
            .toBe('Script is too long (max 8000 characters)');
        expect(heatmapT('{v1}只', { v1: 5 })).toBe('5 symbols');
        expect(heatmapT('加权 {v1}{v2}%', { v1: '+', v2: '1.25' }))
            .toBe('Weighted +1.25%');

        setAppLanguage('zh');
        expect(quotePageT('关闭')).toBe('关闭');
        expect(quotePageT('已关闭')).toBe('已关闭');
        expect(quotePageT('{v1}规则已更新：{v2}', { v1: '行业', v2: '银行' }))
            .toBe('行业规则已更新：银行');
        expect(quotePanelT('买 {v1}', { v1: '1.20万' })).toBe('买 1.20万');
        expect(screenerT('失败：{v1}', { v1: '脚本不能为空' })).toBe('失败：脚本不能为空');
        expect(screenerErrorT('脚本不能为空')).toBe('脚本不能为空');
        expect(heatmapT('{v1}只', { v1: 5 })).toBe('5只');
    });

    it('模板捕获的中文片段（状态词 / 组合词）在英文句中也被翻译', () => {
        for (const { dict } of DICTS) registerUiEnBundle(dict);
        setAppLanguage('en');
        expect(translateUiText('通知中心（免打扰：探测+预警）'))
            .toBe('Notification Center (DND: Probe+Alert)');
        expect(translateUiText('已把 3 个筛选结果回填到热力图'))
            .toBe('Backfilled 3 screener results to heatmap');
        expect(translateUiText('已取消筛选（显示已扫描部分结果）'))
            .toBe('Screening cancelled (showing partial scanned results)');
        expect(translateUiText('命中 12 个')).toBe('12 hits');
        // 用户自定义分组名等未知中文数据不应被猜译
        expect(translateUiText('我的自选分组A')).toBe('我的自选分组A');
    });
});

describe('Phase 3：业务模块接线与源码护栏 ✓', () => {
    it('行情报价页注册 QUOTE_PAGE_EN，CSV 表头 / 热力图摘要 / 通知中心按语言输出', () => {
        const page = readSource('quote-page.ts');
        expect(page).toContain("from './i18n/quote-page-dict'");
        // ★ 词典注册已拆到懒加载包 `desk-quote-en.js` ✓
        const enBundle = readSource('quote-page-en-bundle.ts');
        expect(enBundle).toContain('registerUiEnBundle(QUOTE_PAGE_EN)');
        expect(enBundle).toContain('setQuotePageEnDict(QUOTE_PAGE_EN)');
        expect(page).toContain("quotePageT('分组,代码,名称,权重,涨跌幅,最新价,标记')");
        expect(page).toContain("getAppLanguage() === 'en'");
        expect(page).toContain('Please analyze this market heatmap');
        expect(page).toContain("quotePageT('仅交易时段({v1})'");
        // 保留既有 Python 源码断言的 token
        for (const token of ['热力图', '正在加载合约…', '分组,代码,名称,权重,涨跌幅,最新价,标记']) {
            expect(page).toContain(token);
        }
    });

    it('报价面板注册 QUOTE_PANEL_EN，五档 / 信息字段 / tooltip 走翻译', () => {
        const panel = readSource('quote-panel.ts');
        expect(panel).toContain("from './i18n/quote-panel-dict'");
        expect(panel).toContain('registerUiEnBundle(QUOTE_PANEL_EN)');
        expect(panel).toContain("quotePanelT('二级报价')");
        expect(panel).toContain("quotePanelT('卖{v1}'");
        expect(panel).toContain("quotePanelT('买{v1}'");
        expect(panel).toContain("quotePanelT('买 {v1}'");
        expect(panel).toContain("quotePanelT('点差 {v1}'");
        expect(panel).toContain('levelTip(price, side)');
        expect(panel).toContain('quotePanelT(tick.direction');
    });

    it('筛选器页注册 SCREENER_EN，骨架 / 字段 / 算子 / 警告 / 错误走翻译', () => {
        const page = readSource('screener-page.ts');
        expect(page).toContain("from './i18n/screener-dict'");
        expect(page).toContain('registerUiEnBundle(SCREENER_EN)');
        expect(page).toContain("t('筛选器')");
        expect(page).toContain("screenerT('历史扫描中… 0 / {v1}'");
        expect(page).toContain('screenerErrorT(String(result.error))');
        expect(page).toContain('screenerT(item.label)');
        expect(page).toContain('esc(screenerT(');
        expect(page).toContain("screenerT('已载入预设：{v1}'");
        expect(page).not.toMatch(/window\.confirm\(/);
    });

    it('热力图面板注册 HEATMAP_EN，Canvas 文本与 DOM 浮层均由 heatmapT 输出', () => {
        const heatmap = readSource('heatmap.ts', PANELS);
        expect(heatmap).toContain("from '../desk/i18n/heatmap-dict'");
        expect(heatmap).toContain('registerUiEnBundle(HEATMAP_EN)');
        expect(heatmap).toContain("ctx.fillText(heatmapT('持')");
        expect(heatmap).toContain("heatmapT('停')");
        expect(heatmap).toContain("heatmapT('{v1}只'");
        expect(heatmap).toContain("heatmapT('加权 {v1}{v2}%'");
        expect(heatmap).toContain("heatmapT('点击标签下钻')");
        expect(heatmap).toContain('getAppLanguage() === \'en\'');
    });

    it('ui-i18n 支持翻译模板捕获片段，且保持用户数据原样', () => {
        const i18n = readSource('ui-i18n.ts');
        expect(i18n).toContain('translateCapturedValue');
        expect(i18n).toContain("trimmed.split('+')");
    });
});