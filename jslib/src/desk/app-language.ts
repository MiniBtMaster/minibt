/**
 * 应用语言状态（轻量、可跨懒加载 chunk 共享 ✓ 2026-12-24）
 *
 * 所有 chunk（desk.js / settings / editor-panel / editor-bundle）各自打包一份
 * 代码，但语言状态放在 `globalThis.__deskI18nState` 上，保证切换一次全站生效。
 *
 * Phase 0（i18n 双语计划）：
 * - `setAppLanguage()` 在语言真正变化时派发 `desk:language-changed` 事件
 *   （window 事件 + 共享监听列表），单例界面/页面据此重绘 t() 文案；
 * - `onLanguageChange(cb)` 供各模块订阅（跨 chunk 共享，回调挂在 globalThis 上）。
 */
export type AppLanguage = 'zh' | 'en';

export type I18nParams = Record<string, string | number | boolean>;

export type LanguageChangeListener = (lang: AppLanguage) => void;

/** 语言切换事件名（window 事件；detail.lang = 新语言） */
export const LANGUAGE_CHANGE_EVENT = 'desk:language-changed';

interface SharedLanguageState {
    lang?: AppLanguage;
    listeners?: LanguageChangeListener[];
}

function state(): SharedLanguageState {
    const root = globalThis as unknown as {
        __deskI18nState?: SharedLanguageState;
    };
    if (!root.__deskI18nState) root.__deskI18nState = {};
    return root.__deskI18nState;
}

export function normalizeAppLanguage(value: unknown): AppLanguage {
    const text = String(value || '').trim().toLowerCase();
    return text === 'en' || text === 'en-us' || text === 'en-gb' ? 'en' : 'zh';
}

export function getAppLanguage(): AppLanguage {
    const current = state().lang;
    if (current) return current;
    try {
        const docLang = typeof document !== 'undefined'
            ? String(document.documentElement?.lang || '').toLowerCase() : '';
        if (docLang.startsWith('en')) return 'en';
    } catch { /* ignore */ }
    return 'zh';
}

/** 通知所有订阅者 + 派发 window 事件（不抛错，单个回调失败不影响其它）✓ */
function notifyLanguageChange(lang: AppLanguage): void {
    const listeners = state().listeners;
    if (listeners && listeners.length) {
        for (const cb of Array.from(listeners)) {
            try { cb(lang); } catch { /* ignore */ }
        }
    }
    try {
        if (typeof window !== 'undefined'
            && typeof window.dispatchEvent === 'function') {
            const detail = { lang };
            const event = typeof CustomEvent === 'function'
                ? new CustomEvent(LANGUAGE_CHANGE_EVENT, { detail })
                : { type: LANGUAGE_CHANGE_EVENT, detail };
            window.dispatchEvent(event as Event);
        }
    } catch { /* ignore 老内核 / 测试 stub */ }
}

export function setAppLanguage(
    value: unknown,
    root?: { documentElement?: { lang?: string } } | null,
): AppLanguage {
    const lang = normalizeAppLanguage(value);
    const previous = state().lang;
    state().lang = lang;
    const doc = root || (typeof document !== 'undefined' ? document : null);
    try {
        if (doc?.documentElement) {
            doc.documentElement.lang = lang === 'en' ? 'en' : 'zh-CN';
        }
    } catch { /* ignore non-DOM environments */ }
    if (previous !== lang) notifyLanguageChange(lang);
    return lang;
}

/**
 * 订阅界面语言变化（返回取消订阅函数）✓
 *
 * 只对「语言真正变化」触发（重复设置同一语言不触发）。
 */
export function onLanguageChange(cb: LanguageChangeListener): () => void {
    if (typeof cb !== 'function') return () => { /* noop */ };
    const current = state();
    if (!current.listeners) current.listeners = [];
    current.listeners.push(cb);
    return () => {
        const list = state().listeners;
        if (!list) return;
        const at = list.indexOf(cb);
        if (at >= 0) list.splice(at, 1);
    };
}