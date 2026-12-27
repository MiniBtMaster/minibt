/**
 * Phase 0：i18n 基础层接线（源码检查）✓
 */
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';

const APP = readFileSync('src/desk/app.ts', 'utf8');
const SETTINGS = readFileSync('src/desk/settings-page.ts', 'utf8');
const UI = readFileSync('src/desk/ui-i18n.ts', 'utf8');

describe('Phase 0 接线（源码检查）', () => {
    it('app.ts：语言切换走 _applyLanguageChange（失焦 + 强制重绘 + 标题同步）', () => {
        expect(APP).toContain('_applyLanguageChange');
        expect(APP).toContain('settingsPage?.element.contains(active)');
        expect(APP).toContain('settings.refreshForLanguage');
        expect(APP).toContain('_applyDocumentTitle');
        expect(APP).toContain('normalizeAppLanguage(values.app_lang)');
        expect(APP).toContain('if (nextLang !== getAppLanguage())');
        expect(APP).toContain('document.title = translateUiText(source)');
        // boot 补丁的窗口标题也走统一入口
        expect(APP).toContain('if (patch.title) this._applyDocumentTitle(');
    });

    it('settings-page.ts：提供 refreshForLanguage 强制重绘（清 pendingRepaint）', () => {
        expect(SETTINGS).toContain('refreshForLanguage(): void');
        expect(SETTINGS).toContain('this.pendingRepaint = false;');
    });

    it('ui-i18n.ts：模板 / 页面词典 / skip 祖先检查 / 全局翻译入口', () => {
        expect(UI).toContain('export function translateTemplate');
        expect(UI).toContain('export function registerI18nBundle');
        expect(UI).toContain("el.closest(SKIP_SELECTOR)");
        expect(UI).toContain('data-i18n-skip="1"');
        expect(UI).toContain('__deskUiI18nTranslate');
        expect(UI).toContain('__deskUiEnBundles');
    });
});