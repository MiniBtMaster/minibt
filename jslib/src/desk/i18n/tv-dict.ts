/**
 * 「指标和策略」列表页（tv-page.ts）英文字典（Phase 6）✓
 *
 * 中文界面（zh）原样返回中文；英文界面（en）按精确词条 → 模板规则翻译。
 */
import { getAppLanguage } from '../app-language';
import type { UiEnDict } from '../ui-i18n-client';

export const TV_EN: UiEnDict = {
    '回到顶部': 'Back to top',
    '全部分组（{v1}）': 'All groups ({v1})',
    '＋ 添加指标和策略': '+ Add Indicator / Strategy',
    '－ 删除指标和策略': '− Remove Indicator / Strategy',
    '我的{v1}': 'My {v1}',
    '缩略图生成中…': 'Generating thumbnail…',
    '截图生成中…': 'Generating screenshot…',
    '（暂无简介）': '(No description)',
    '取消收藏': 'Unfavorite',
    '加入收藏': 'Add to favorites',
    '打开指标': 'Open Indicator',
    '打开策略': 'Open Strategy',
    '在图表上使用': 'Use on Chart',
    '重载图表': 'Reload Chart',
    '正在重新计算并生成卡片截图…':
        'Recalculating indicators / strategies and regenerating card screenshots…',
    '（没有打开的本地 / 实时图表）': '(No local / live charts open)',
    '还没有添加过指标 / 策略分组': 'No indicator / strategy groups added yet',
    '把「{v1}」加到当前图表': 'Add "{v1}" to the current chart',
    '＋ 在图表上使用': '+ Use on Chart',
    '参数个数': 'Parameters',
    '热门': 'Hot',
    '收藏': 'Favorites',
    '指标和策略': 'Indicators & Strategies',
    '搜索指标（名称 / 分组 / 简介）…': 'Search indicators (name / group / description)…',
    '刷新': 'Refresh',
    '重新拉取列表': 'Re-fetch list',
    '重新计算指标 / 策略并重新生成卡片截图':
        'Recalculate indicators / strategies and regenerate card screenshots',
    '默认本地数据：这些指标 / 策略画在哪个数据集上（点这里搜索 / 更换）':
        'Default local dataset: which dataset these indicators / strategies '
        + 'are drawn on (click to search / change)',
    '搜索本地数据（CSV 名称）…': 'Search local data (CSV name)…',
    '＋ 数据文件夹': '+ Data folder',
    '共 {v1} 个本地 CSV · ↑↓ 选择 · Enter 确认 · Esc 关闭':
        '{v1} local CSVs · ↑↓ to select · Enter to confirm · Esc to close',
    '上一页': 'Previous page',
    '下一页': 'Next page',
    '第 {v1} / {v2} 页': 'Page {v1} of {v2}',
    '{v1} · 默认': '{v1} · Default',
    '（{v1}）': ' ({v1})',
    '{v1}（{v2}）': '{v1} ({v2})',
    '没有匹配的指标（换个关键词试试）': 'No matching indicators (try another keyword)',
    '策略': 'Strategy',
    '指标': 'Indicator',
    '默认': 'Default',
};

/** 「N 个指标」计数文案（避免通用模板在 DOM 翻译层抢占选择器的更具体模板） */
export function tvCount(total: number): string {
    return getAppLanguage() === 'en'
        ? `${total} indicators` : `${total} 个指标`;
}

interface TemplateRule {
    re: RegExp;
    names: string[];
    en: string;
}

function escapeRegExp(text: string): string {
    return text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

function compileTemplate(source: string, en: string): TemplateRule | null {
    let pattern = '^';
    let last = 0;
    const names: string[] = [];
    const placeholder = /\{(\w+)\}/g;
    let match: RegExpExecArray | null;
    while ((match = placeholder.exec(source))) {
        pattern += escapeRegExp(source.slice(last, match.index));
        pattern += '(.+?)';
        names.push(match[1]);
        last = match.index + match[0].length;
    }
    if (!names.length) return null;
    pattern += `${escapeRegExp(source.slice(last))}$`;
    try {
        return { re: new RegExp(pattern), names, en };
    } catch {
        return null;
    }
}

let templateRules: TemplateRule[] | null = null;

function rules(): TemplateRule[] {
    if (templateRules) return templateRules;
    const out: TemplateRule[] = [];
    for (const source of Object.keys(TV_EN)) {
        if (!/\{\w+\}/.test(source)) continue;
        const rule = compileTemplate(source, TV_EN[source]);
        if (rule) out.push(rule);
    }
    templateRules = out;
    return out;
}

function fill(text: string, params?: Record<string, string | number>): string {
    if (!params) return text;
    return text.replace(/\{(\w+)\}/g, (whole, name: string) => (
        params[name] === undefined ? whole : String(params[name])
    ));
}

/** 翻译「指标和策略」列表页文案（仅 en 生效；zh 原样返回）。 */
export function tvT(source: string, params?: Record<string, string | number>): string {
    const raw = String(source ?? '');
    if (!raw) return raw;
    if (getAppLanguage() !== 'en' || !/[\u4e00-\u9fff]/.test(raw)) {
        return fill(raw, params);
    }
    const exact = TV_EN[raw];
    if (exact !== undefined) return fill(exact, params);
    const trimmed = raw.trim();
    for (const rule of rules()) {
        const matched = trimmed.match(rule.re);
        if (!matched) continue;
        const values: Record<string, string | number> = {};
        for (let i = 0; i < rule.names.length; i += 1) {
            values[rule.names[i]] = matched[i + 1];
        }
        if (params) Object.assign(values, params);
        return fill(rule.en, values);
    }
    return fill(raw, params);
}