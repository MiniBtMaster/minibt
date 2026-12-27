/**
 * 懒加载 bundle 用的轻量 UI 词典注册客户端（Phase 0）✓
 *
 * 不重复打包 `ui-i18n.ts`（公共词典 + DOM 层仍在 desk.js 里），
 * 只把页面词典推进 `globalThis.__deskUiEnBundles`，并通知已安装的 DOM 层重扫。
 *
 * 用法（页面 bundle）：
 *   import { registerUiEnBundle } from './ui-i18n-client';
 *   import { SETTINGS_EN } from './i18n/settings-dict';
 *   registerUiEnBundle(SETTINGS_EN);
 */
export type UiEnDict = Record<string, string>;

interface SharedUiBundleRoot {
    __deskUiEnBundles?: UiEnDict[];
    __deskUiEnVersion?: number;
    __deskUiI18nRefresh?: () => void;
}

/** 注册页面级 UI 词典（返回取消注册函数，测试 / 热重载用）✓ */
export function registerUiEnBundle(dict: UiEnDict): () => void {
    if (!dict || typeof dict !== 'object') return () => { /* noop */ };
    const root = globalThis as unknown as SharedUiBundleRoot;
    const list = Array.isArray(root.__deskUiEnBundles)
        ? root.__deskUiEnBundles : (root.__deskUiEnBundles = []);
    list.push(dict);
    root.__deskUiEnVersion = (Number(root.__deskUiEnVersion) || 0) + 1;
    try { root.__deskUiI18nRefresh?.(); } catch { /* ignore */ }
    return () => {
        const at = list.indexOf(dict);
        if (at >= 0) list.splice(at, 1);
        root.__deskUiEnVersion = (Number(root.__deskUiEnVersion) || 0) + 1;
        try { root.__deskUiI18nRefresh?.(); } catch { /* ignore */ }
    };
}