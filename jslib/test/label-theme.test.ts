import { describe, expect, it, beforeEach, afterEach } from 'vitest';
import {
    resolveLabelColors, resolveContrastText, setDrawingThemeOverride,
    isAutoLabelBackground, isAutoLabelTextColor,
} from '../src/drawing/label-theme';

function theme(overrides: any) {
    return {
        mode: 'light', bg: '#f6f7f9', panel: '#ffffff',
        border: '#e3e6ea', text: '#1f2329', muted: '#6b7280',
        accent: '#1a73e8', background: 'rgba(255,255,255,0.94)',
        ...overrides,
    };
}

describe('drawing label theme adaptation', () => {
    beforeEach(() => setDrawingThemeOverride(null));
    afterEach(() => setDrawingThemeOverride(null));

    it('recognizes legacy dark defaults as auto colors', () => {
        expect(isAutoLabelBackground(undefined)).toBe(true);
        expect(isAutoLabelBackground('rgba(20,24,31,.85)')).toBe(true);
        expect(isAutoLabelBackground('rgba(20, 24, 31, 0.85)')).toBe(true);
        expect(isAutoLabelBackground('rgba(38,42,52,.95)')).toBe(true);
        expect(isAutoLabelBackground('#ff0000')).toBe(false);
        expect(isAutoLabelTextColor('#f0f2f5')).toBe(true);
        expect(isAutoLabelTextColor('#FFFFFF')).toBe(true);
        expect(isAutoLabelTextColor('#123456')).toBe(false);
    });

    it('light theme resolves default dark label to light background + dark text', () => {
        setDrawingThemeOverride(theme({}) as any);
        const out = resolveLabelColors({
            backgroundColor: 'rgba(20,24,31,.85)',
            textColor: '#f0f2f5',
        });
        expect(out.mode).toBe('light');
        expect(out.autoBackground).toBe(true);
        expect(out.autoText).toBe(true);
        expect(out.backgroundColor).toBe('rgba(255,255,255,0.94)');
        expect(out.textColor).toBe('#1f2329');
        expect(out.borderColor).toBe('#e3e6ea');
    });

    it('solarized warm theme resolves warm panel background + dark text', () => {
        setDrawingThemeOverride(theme({
            bg: '#fdf6e3', panel: '#fffaf0', border: '#e6dfcb',
            text: '#3b3a32', muted: '#7a7461', accent: '#268bd2',
            background: 'rgba(255,250,240,0.94)',
        }) as any);
        const out = resolveLabelColors({
            backgroundColor: 'rgba(20, 24, 31, 0.85)',
            textColor: '#FFFFFF',
        });
        expect(out.backgroundColor).toBe('rgba(255,250,240,0.94)');
        expect(out.textColor).toBe('#3b3a32');
        const muted = resolveLabelColors({ textColor: '#9598A1' });
        expect(muted.textColor).toBe('#7a7461');
    });

    it('keeps custom backgrounds but enforces readable text contrast', () => {
        setDrawingThemeOverride(theme({}) as any);
        // 白底白字 → 自动改为深色字 ✓
        const white = resolveLabelColors({
            backgroundColor: '#ffffff', textColor: '#ffffff',
        });
        expect(white.autoBackground).toBe(false);
        expect(white.backgroundColor).toBe('#ffffff');
        expect(white.textColor).toBe('#1f2329');
        expect(resolveContrastText('#fff', '#ffffff')).toBe('#1f2329');
        // 黑底黑字 → 自动改为浅色字 ✓
        const black = resolveLabelColors({
            backgroundColor: '#000000', textColor: '#000000',
        });
        expect(black.textColor).not.toBe('#000000');
        // 红底白字保留 ✓
        const red = resolveLabelColors({
            backgroundColor: '#d93b3b', textColor: '#ffffff',
        });
        expect(red.backgroundColor).toBe('#d93b3b');
        expect(red.textColor).toBe('#ffffff');
    });

    it('dark theme keeps light text on adaptive dark panel background', () => {
        setDrawingThemeOverride(theme({
            mode: 'dark', bg: '#1a1f27', panel: '#222833',
            border: '#343d4b', text: '#dfe5ee', muted: '#95a1b3',
            accent: '#3b82f6', background: 'rgba(34,40,51,0.90)',
        }) as any);
        const out = resolveLabelColors({
            backgroundColor: 'rgba(20,24,31,.85)',
            textColor: '#f0f2f5',
        });
        expect(out.mode).toBe('dark');
        expect(out.backgroundColor).toBe('rgba(34,40,51,0.90)');
        expect(out.textColor).toBe('#dfe5ee');
    });
});
