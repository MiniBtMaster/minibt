/**
 * Lightweight translator for lazily-loaded Phase 7 pages (lab / strategy / suite).
 * Uses the shared `__deskUiI18nTranslate` hook exposed by ui-i18n.ts (desk.js), so
 * page bundles do not pull the full UI i18n module or the dictionary into their
 * own chunk. Returns the source unchanged in Chinese mode / before the dictionary
 * chunk is ready (safe fallback).
 */
import { getAppLanguage } from '../app-language';

interface SharedUiTranslateRoot {
    __deskUiI18nTranslate?: (text: string) => string;
}

export function p7T(source: string): string {
    const raw = String(source ?? '');
    if (getAppLanguage() !== 'en' || !/[\u4e00-\u9fff]/.test(raw)) return raw;
    const root = globalThis as unknown as SharedUiTranslateRoot;
    const fn = root.__deskUiI18nTranslate;
    if (typeof fn !== 'function') return raw;
    try {
        return fn(raw);
    } catch {
        return raw;
    }
}