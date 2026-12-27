/**
 * 后端消息统一渲染（Phase 9）✓
 *
 * 后端补丁可携带结构化消息字段：
 *   - `text` / `message`：中文渲染结果（中文界面直接显示）
 *   - `i18nKey`：中文源模板（占位符 `{v1}` / `{v2}` …）
 *   - `params`：占位符参数（英文界面翻译模板后再替换）
 *   - `titleI18nKey` / `titleParams`：alert 标题的可选结构化字段
 *
 * 英文界面优先用 `i18nKey + params` 翻译；旧后端 / 未结构化消息回退到
 * `translateUiText(text)`（精确词条 → 模板 → 动态模式）。参数值里的 UI 文案
 * （例如嵌套的风控拒单原因）会再走一遍 `translateUiText`，合约名 / 路径等
 * 用户数据不会被精确词条命中，保持原样。
 */
import { getAppLanguage } from '../app-language';
import { translateUiText } from '../ui-i18n';

export type BackendParamMap = Record<string, string | number>;

export interface BackendMessagePatch {
    text?: unknown;
    message?: unknown;
    title?: unknown;
    detail?: unknown;
    error?: unknown;
    i18nKey?: unknown;
    params?: unknown;
    titleI18nKey?: unknown;
    titleParams?: unknown;
}

function normalizeParams(raw: unknown): BackendParamMap | undefined {
    if (!raw || typeof raw !== 'object') return undefined;
    const out: BackendParamMap = {};
    for (const [key, value] of Object.entries(raw as Record<string, unknown>)) {
        if (value === undefined || value === null) continue;
        out[key] = typeof value === 'number' ? value : String(value);
    }
    return Object.keys(out).length ? out : undefined;
}

function translateParamValue(value: string | number): string {
    const text = String(value);
    if (getAppLanguage() !== 'en') return text;
    if (!/[\u4e00-\u9fff]/.test(text)) return text;
    return translateUiText(text);
}

function fillParams(template: string, params?: BackendParamMap,
                    translateValues = false): string {
    if (!params) return template;
    return template.replace(/\{(\w+)\}/g, (whole, name: string) => {
        if (!Object.prototype.hasOwnProperty.call(params, name)) return whole;
        const value = params[name];
        return translateValues ? translateParamValue(value) : String(value);
    });
}

/** 翻译一段纯文本（英文界面）；中文界面 / 空串原样返回。 */
export function backendTranslateText(source: unknown,
                                     params?: BackendParamMap): string {
    const raw = source === undefined || source === null ? '' : String(source);
    if (!raw) return '';
    if (getAppLanguage() !== 'en') return fillParams(raw, params);
    let out = translateUiText(raw);
    if (out === raw && raw.includes('；')) {
        // 登录失败提示等后端把多条建议用「；」拼成一段 → 逐段翻译后合并 ✓
        let changed = false;
        const parts = raw.split('；').map((part) => {
            const trimmed = part.trim();
            const hit = translateUiText(trimmed);
            if (hit !== trimmed) changed = true;
            return hit !== trimmed ? hit : part;
        });
        if (changed) out = parts.join('; ');
    }
    return fillParams(out, params, true);
}

/**
 * 读取并渲染后端补丁里的文本字段。
 * `field='text'` 或 `'message'` 时使用 `i18nKey + params`；其它字段（title/detail/error）
 * 走纯文本翻译兜底。
 */
export function backendText(patch: BackendMessagePatch | null | undefined,
                            field: 'text' | 'message' | 'title' | 'detail'
                            | 'error' = 'text',
                            fallback = ''): string {
    const source = patch && typeof patch === 'object'
        ? (patch as Record<string, unknown>)[field] : undefined;
    const raw = source === undefined || source === null
        ? '' : String(source);
    const structured = field === 'text' || field === 'message'
        || field === 'error';
    const key = structured ? String(patch?.i18nKey || '') : '';
    const params = structured ? normalizeParams(patch?.params) : undefined;

    if (getAppLanguage() !== 'en') {
        return raw || fallback;
    }
    if (key) {
        const translatedKey = translateUiText(key);
        if (translatedKey !== key) {
            return fillParams(translatedKey, params, true);
        }
    }
    const base = raw || key || fallback;
    if (!base) return '';
    return backendTranslateText(base, params);
}

/** 渲染 alert 标题（支持 `titleI18nKey` + `titleParams`）。 */
export function backendTitle(patch: BackendMessagePatch | null | undefined,
                             fallback = ''): string {
    const raw = patch?.title === undefined || patch?.title === null
        ? '' : String(patch.title);
    const key = String(patch?.titleI18nKey || '');
    const params = normalizeParams(patch?.titleParams);
    if (getAppLanguage() !== 'en') return raw || fallback;
    if (key) {
        const translatedKey = translateUiText(key);
        if (translatedKey !== key) {
            return fillParams(translatedKey, params, true);
        }
    }
    const base = raw || key || fallback;
    if (!base) return '';
    return fillParams(translateUiText(base), params, true);
}