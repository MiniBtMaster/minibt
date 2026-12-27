/**
 * 图表 Canvas 自绘文字语言辅助（Phase 0 骨架；Phase 4/5 接入画布自绘文字）✓
 *
 * 图表（Lightweight Charts + 自绘层）里的坐标轴 / 测量浮层 / VP 标签等不走 DOM，
 * 无法被 ui-i18n 的 DOM 翻译层覆盖；这里提供最小统一入口：
 *
 *   const label = `${ct('测量')} ${formatNumber(v)}`;
 *
 * - zh：原样返回中文源文案；
 * - en：经 desk.js 的 translateUiText（globalThis.__deskUiI18nTranslate）翻译；
 *   未命中则原样返回（不猜语义，避免破坏合约代码 / 用户文字）；
 * - 不直接 import `ui-i18n.ts`：避免把整份公共词典重复打进图表 bundle。
 */
import { getAppLanguage, type AppLanguage } from './app-language';
import { formatNumber } from './desk-format';

interface SharedChartI18nRoot {
    __deskUiI18nTranslate?: (text: string) => string;
}

/** 把一段界面文字按当前语言翻译（Canvas 自绘文字用）✓ */
export function chartText(text: string, lang?: AppLanguage): string {
    const source = String(text ?? '');
    if (!source) return source;
    if ((lang || getAppLanguage()) !== 'en') return source;
    const root = globalThis as unknown as SharedChartI18nRoot;
    const translate = root.__deskUiI18nTranslate;
    if (typeof translate !== 'function') return source;
    try {
        return translate(source);
    } catch {
        return source;
    }
}

/** 简短别名（Canvas 绘制代码里更短） */
export const ct = chartText;

/**
 * 带命名参数的翻译（原生 confirm / prompt 等非 DOM 文案用）✓
 * 先把 `{v1}` 等占位符填成中文实参，再交给 DOM 翻译层按模板词典翻译。
 */
export function ctf(source: string,
                    params?: Record<string, string | number>): string {
    let text = String(source ?? '');
    if (params) {
        text = text.replace(/\{(\w+)\}/g, (whole, name: string) => (
            params[name] === undefined ? whole : String(params[name])
        ));
    }
    return chartText(text);
}

/** 语言感知数字（Canvas 自绘价格 / 计数用，内部复用 desk-format）✓ */
export function ctNumber(value: unknown, digits?: number): string {
    return formatNumber(value, { digits });
}