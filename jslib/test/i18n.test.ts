/**
 * desk i18n 基础设施（2026-12-24）✓
 *
 * - 语言归一化 / 切换 / 回退 / 插值
 * - zh / en 字典 key 对齐
 * - 设置 app_lang 与编辑器核心文案接入（源码检查）
 */
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import {
    I18N_DICTS, getAppLanguage, missingTranslationKeys,
    normalizeAppLanguage, setAppLanguage, t,
} from '../src/desk/i18n';

const SETTINGS = readFileSync('src/desk/settings-page.ts', 'utf8');
const APP = readFileSync('src/desk/app.ts', 'utf8');
const PANEL = readFileSync('src/desk/editor-panel.ts', 'utf8');
const BUNDLE = readFileSync('src/desk/editor-bundle.ts', 'utf8');
const PREFS = readFileSync('../minibt/desk/user_prefs.py', 'utf8');

describe('i18n 核心', () => {
    it('只认 zh / en，缺省或坏值回退 zh', () => {
        expect(normalizeAppLanguage('en')).toBe('en');
        expect(normalizeAppLanguage('EN-us')).toBe('en');
        expect(normalizeAppLanguage('zh')).toBe('zh');
        expect(normalizeAppLanguage('fr')).toBe('zh');
        expect(normalizeAppLanguage(null)).toBe('zh');
    });

    it('字典 key 完全对齐（zh 是基准）', () => {
        expect(missingTranslationKeys()).toEqual([]);
        for (const key of Object.keys(I18N_DICTS.zh)) {
            expect(I18N_DICTS.en[key]).toBeTruthy();
        }
    });

    it('切换语言后 t() 返回对应文案，并同步 html lang', () => {
        const fakeDoc = { documentElement: { lang: '' } };
        setAppLanguage('en', fakeDoc);
        expect(getAppLanguage()).toBe('en');
        expect(fakeDoc.documentElement.lang).toBe('en');
        expect(t('editor.toolbar.problems')).toBe('Problems');

        setAppLanguage('zh', fakeDoc);
        expect(fakeDoc.documentElement.lang).toBe('zh-CN');
        expect(t('editor.toolbar.problems')).toBe('问题');
    });

    it('支持 {name} 插值，未知 key 原样返回不抛错', () => {
        setAppLanguage('en');
        expect(t('editor.toolbar.problems.n', { n: 3 }))
            .toBe('Problems 3');
        expect(t('not.exist.key')).toBe('not.exist.key');
        setAppLanguage('zh');
    });
});

describe('i18n 接线（源码检查）', () => {
    it('设置 app_lang 持久化白名单 + 设置页语言选择', () => {
        expect(PREFS).toContain("'app_lang'");
        expect(SETTINGS).toContain("'app_lang'");
        expect(SETTINGS).toContain("app.language");
        expect(APP).toContain('setAppLanguage');
    });

    it('编辑器核心文案走字典', () => {
        expect(BUNDLE).toContain("t('editor.placeholder'");
        expect(PANEL).toContain("t('editor.toolbar.problems'");
        expect(PANEL).toContain("t('editor.menu.vscode'");
        expect(PANEL).toContain("t('editor.status.noProblems'");
    });
});
