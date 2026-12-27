/**
 * Phase 0：图表 Canvas 自绘文字辅助（chart-text-i18n 骨架）✓
 */
import { afterEach, describe, expect, it } from 'vitest';
import { setAppLanguage } from '../src/desk/app-language';
import { chartText, ct, ctNumber } from '../src/desk/chart-text-i18n';

const root = globalThis as unknown as {
    __deskUiI18nTranslate?: (text: string) => string;
};

afterEach(() => {
    setAppLanguage('zh');
    root.__deskUiI18nTranslate = undefined;
});

describe('chart-text-i18n：Canvas 自绘文字（Phase 0 骨架）', () => {
    it('zh 原样返回；en 经全局 translateUiText 翻译，未命中/无翻译器时原样返回', () => {
        setAppLanguage('zh');
        expect(ct('测量')).toBe('测量');

        setAppLanguage('en');
        // 没有全局翻译器（例如单元测试 / 字典还没加载）→ 原样返回，不抛错
        expect(ct('测量')).toBe('测量');
        root.__deskUiI18nTranslate = (text) => (text === '测量' ? 'Measure' : text);
        expect(chartText('测量')).toBe('Measure');
        expect(chartText('用户自定义')).toBe('用户自定义');
        expect(chartText('测量', 'zh')).toBe('测量');
    });

    it('ctNumber：语言感知千分位数字', () => {
        setAppLanguage('en');
        expect(ctNumber(1234.5)).toBe('1,234.5');
        expect(ctNumber(1234.567, 2)).toBe('1,234.57');
        expect(ctNumber('abc')).toBe('—');
    });
});