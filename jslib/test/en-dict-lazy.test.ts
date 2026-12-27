/**
 * 第二十八期：图表 / 设置英文词典懒加载（en-dict-global / *-en-loader）✓
 */
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { installDom } from './dom';
import { setAppLanguage } from '../src/desk/app-language';
import { setLazyEnDict, hasLazyEnDict } from '../src/desk/i18n/en-dict-global';
import { chartT } from '../src/desk/i18n/chart-dict';
import { settingsT } from '../src/desk/i18n/settings-dict';
import { ensureChartEnDict } from '../src/desk/chart-en-loader';
import { ensureSettingsEnDict } from '../src/desk/settings-en-loader';
import { ensureAppEnDict } from '../src/desk/app-en-loader';
import { ensureAuxEnDict } from '../src/desk/aux-en-loader';
import { ensureQuotePageEnDict } from '../src/desk/quote-page-loader';
import { appT } from '../src/desk/i18n/app-dict';
import { quotePageT, setQuotePageEnDict } from '../src/desk/i18n/quote-page-dict';

function scripts(): any[] {
    return ((document.head as any).children as any[])
        .filter((node: any) => node.tagName === 'script');
}

beforeEach(() => {
    installDom();
    delete (window as any).DeskChartEn;
    delete (window as any).DeskSettingsEn;
    delete (window as any).DeskAppEn;
    delete (window as any).DeskAuxEn;
    delete (window as any).DeskQuotePageEn;
    setLazyEnDict('chart', {});
    setLazyEnDict('settings', {});
    setLazyEnDict('app', {});
    setQuotePageEnDict({});
    setAppLanguage('zh');
});

afterEach(() => {
    setAppLanguage('zh');
    setLazyEnDict('chart', {});
    setLazyEnDict('settings', {});
    setLazyEnDict('app', {});
    setQuotePageEnDict({});
});

describe('英文词典懒加载', () => {
    it('未注入时 en 安全回退原文；注入后 appT / chartT / settingsT / quotePageT 翻译生效', () => {
        setAppLanguage('en');
        expect(hasLazyEnDict('chart')).toBe(false);
        expect(chartT('已同步 {v1}', { v1: 3 })).toBe('已同步 3');
        expect(settingsT('关于')).toBe('关于');
        expect(appT('首页')).toBe('首页');
        expect(quotePageT('关闭')).toBe('关闭');
        setLazyEnDict('chart', { '已同步 {v1}': 'Synced {v1}' });
        setLazyEnDict('settings', { '关于': 'About' });
        setLazyEnDict('app', { '首页': 'Home' });
        setQuotePageEnDict({ '关闭': 'Off' });
        expect(hasLazyEnDict('chart')).toBe(true);
        expect(chartT('已同步 {v1}', { v1: 3 })).toBe('Synced 3');
        expect(settingsT('关于')).toBe('About');
        expect(appT('首页')).toBe('Home');
        expect(quotePageT('关闭')).toBe('Off');
        // zh 下依旧原样返回
        setAppLanguage('zh');
        expect(chartT('已同步 {v1}', { v1: 3 })).toBe('已同步 3');
        expect(settingsT('关于')).toBe('关于');
        expect(appT('首页')).toBe('首页');
        expect(quotePageT('关闭')).toBe('关闭');
    });

    it('中文界面：ensure*EnDict 直接 resolve 且不插脚本', async () => {
        setAppLanguage('zh');
        await expect(ensureChartEnDict()).resolves.toBeUndefined();
        await expect(ensureSettingsEnDict()).resolves.toBeUndefined();
        expect(scripts().length).toBe(0);
    });

    it('加载失败只 warn，不抛（页面仍可打开，文案回退中文）', async () => {
        setAppLanguage('en');
        const warn = console.warn;
        const calls: unknown[] = [];
        console.warn = (...args: unknown[]) => { calls.push(args); };
        try {
            const promise = ensureChartEnDict();
            const script = scripts().find((node) =>
                String(node.src || '').includes('desk-chart-en.js'));
            expect(script).toBeTruthy();
            script.onerror();
            await expect(promise).resolves.toBeUndefined();
            expect(calls.length).toBeGreaterThan(0);
        } finally {
            console.warn = warn;
        }
    });

    it('英文界面：按需插脚本，onload 后 resolve（chart / settings 各自独立）', async () => {
        setAppLanguage('en');
        const chartPromise = ensureChartEnDict();
        const settingsPromise = ensureSettingsEnDict();
        const list = scripts();
        const chartScript = list.find((node) =>
            String(node.src || '').includes('desk-chart-en.js'));
        const settingsScript = list.find((node) =>
            String(node.src || '').includes('desk-settings-en.js'));
        expect(chartScript).toBeTruthy();
        expect(settingsScript).toBeTruthy();
        // 模拟 chunk 执行（挂全局）→ 触发 onload
        (window as any).DeskChartEn = { CHART_EN: { '关于': 'About' } };
        (window as any).DeskSettingsEn = { SETTINGS_EN: { '保存': 'Save' } };
        chartScript.onload();
        settingsScript.onload();
        await chartPromise;
        await settingsPromise;
        // 已加载 → 再次调用不再插脚本
        const before = scripts().length;
        await ensureChartEnDict();
        await ensureSettingsEnDict();
        expect(scripts().length).toBe(before);
    });

    it('英文界面：app / quote 词典也按需插脚本（desk-app-en.js / desk-quote-en.js）', async () => {
        setAppLanguage('en');
        const appPromise = ensureAppEnDict();
        const quotePromise = ensureQuotePageEnDict();
        const list = scripts();
        const appScript = list.find((node) =>
            String(node.src || '').includes('desk-app-en.js'));
        const quoteScript = list.find((node) =>
            String(node.src || '').includes('desk-quote-en.js'));
        expect(appScript).toBeTruthy();
        expect(quoteScript).toBeTruthy();
        (window as any).DeskAppEn = { APP_EN: { '首页': 'Home' } };
        (window as any).DeskQuotePageEn = { QUOTE_PAGE_EN: { '关闭': 'Off' } };
        appScript.onload();
        quoteScript.onload();
        await appPromise;
        const quoteBundle = await quotePromise;
        expect(quoteBundle?.QUOTE_PAGE_EN?.['关闭']).toBe('Off');
        // 已加载 → 不再插脚本
        const before = scripts().length;
        await ensureAppEnDict();
        await ensureQuotePageEnDict();
        expect(scripts().length).toBe(before);
    });

    it('英文界面：aux 词典（home + workspace）也按需加载（desk-aux-en.js）', async () => {
        setAppLanguage('en');
        const promise = ensureAuxEnDict();
        const script = scripts().find((node) =>
            String(node.src || '').includes('desk-aux-en.js'));
        expect(script).toBeTruthy();
        (window as any).DeskAuxEn = {
            HOME_EN: { '自选行情': 'Watchlist' },
            WORKSPACE_EN: { '打开 ›': 'Open ›' },
        };
        script.onload();
        await promise;
        const before = scripts().length;
        await ensureAuxEnDict();
        expect(scripts().length).toBe(before);
    });
});
