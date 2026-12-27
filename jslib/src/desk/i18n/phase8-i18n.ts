/**
 * Lightweight translator for lazily-loaded Phase 8 pages (news / symbol info /
 * logs / workspace / PI assistant UI). Uses the shared
 * `__deskUiI18nTranslate` hook exposed by ui-i18n.ts (desk.js), so page bundles
 * do not pull the full UI i18n module or the dictionary into their own chunk.
 * Returns the source unchanged in Chinese mode / before the dictionary chunk is
 * ready (safe fallback).
 */
import { getAppLanguage } from '../app-language';

interface SharedUiTranslateRoot {
    __deskUiI18nTranslate?: (text: string) => string;
}

export function p8T(source: string,
                    params?: Record<string, string | number>): string {
    const raw = String(source ?? '');
    let out = raw;
    if (getAppLanguage() === 'en' && /[\u4e00-\u9fff]/.test(raw)) {
        const root = globalThis as unknown as SharedUiTranslateRoot;
        const fn = root.__deskUiI18nTranslate;
        if (typeof fn === 'function') {
            try {
                out = fn(raw);
            } catch {
                out = raw;
            }
        }
    }
    if (!params) return out;
    return out.replace(/\{(\w+)\}/g, (whole, name: string) =>
        (params[name] === undefined ? whole : String(params[name])));
}