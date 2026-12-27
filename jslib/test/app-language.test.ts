/**
 * Phase 0：语言切换事件 + onLanguageChange 订阅（app-language）✓
 */
import { afterEach, describe, expect, it, vi } from 'vitest';
import {
    LANGUAGE_CHANGE_EVENT, getAppLanguage, onLanguageChange, setAppLanguage,
    type AppLanguage,
} from '../src/desk/app-language';

const fakeDoc = () => ({ documentElement: { lang: '' } });

afterEach(() => {
    setAppLanguage('zh');
    vi.restoreAllMocks();
});

describe('app-language：切换事件（Phase 0）', () => {
    it('setAppLanguage 只在语言真正变化时同步 html lang 并通知订阅者', () => {
        setAppLanguage('zh');
        const seen: AppLanguage[] = [];
        const off = onLanguageChange((lang) => { seen.push(lang); });

        expect(setAppLanguage('en', fakeDoc())).toBe('en');
        expect(seen).toEqual(['en']);
        // 重复设置同一语言 → 不重复触发
        setAppLanguage('en', fakeDoc());
        expect(seen).toEqual(['en']);

        expect(setAppLanguage('zh', fakeDoc())).toBe('zh');
        expect(seen).toEqual(['en', 'zh']);

        // 取消订阅后不再收到
        off();
        setAppLanguage('en', fakeDoc());
        expect(seen).toEqual(['en', 'zh']);
        setAppLanguage('zh');
    });

    it('向 window 派发 desk:language-changed 事件（detail.lang = 新语言）', () => {
        setAppLanguage('zh');
        const captured: any[] = [];
        const previousWindow = (globalThis as any).window;
        (globalThis as any).window = {
            dispatchEvent: (event: any) => { captured.push(event); return true; },
        };
        try {
            setAppLanguage('en');
            expect(captured.length).toBe(1);
            expect(captured[0].type).toBe(LANGUAGE_CHANGE_EVENT);
            expect(captured[0].type).toBe('desk:language-changed');
            expect(captured[0].detail).toEqual({ lang: 'en' });
            expect(getAppLanguage()).toBe('en');
            // 同语言重复设置 → 不再派发
            setAppLanguage('en');
            expect(captured.length).toBe(1);
        } finally {
            setAppLanguage('zh');
            (globalThis as any).window = previousWindow;
        }
    });

    it('单个订阅者抛错不影响其它订阅者与 language 状态', () => {
        setAppLanguage('zh');
        const seen: string[] = [];
        const off1 = onLanguageChange(() => { throw new Error('boom'); });
        const off2 = onLanguageChange((lang) => { seen.push(`ok:${lang}`); });
        expect(() => setAppLanguage('en')).not.toThrow();
        expect(seen).toEqual(['ok:en']);
        off1();
        off2();
        setAppLanguage('zh');
    });
});