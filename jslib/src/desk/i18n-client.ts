/**
 * 轻量 i18n 客户端（给编辑器 bundle 等懒加载 chunk 用，不重复打包字典 ✓）
 *
 * 字典由 `i18n.ts`（editor-panel / settings 等先加载的 chunk）挂到
 * `globalThis.__deskI18n.t`；万一全局还没就绪则回退 key，不抛错。
 */
import type { I18nParams } from './app-language';

interface SharedI18nRuntime {
    t?: (key: string, params?: I18nParams) => string;
}

export function t(key: string, params?: I18nParams): string {
    const runtime = (globalThis as unknown as {
        __deskI18n?: SharedI18nRuntime;
    }).__deskI18n;
    if (typeof runtime?.t === 'function') return runtime.t(key, params);
    if (!params) return key;
    return key.replace(/\{(\w+)\}/g, (match, name) => {
        const value = params[name];
        return value === undefined || value === null ? match : String(value);
    });
}

export const tr = t;
