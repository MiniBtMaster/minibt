import { beforeEach, describe, expect, it } from 'vitest';
import {
    contrastInk, contrastRatio, deriveThemeBundle, hasOverride,
    normalizeHexColor, normalizeOverride, parseRgb, surfacePolarity,
} from '../src/desk/theme-derive';
import {
    gridPalette, themeCssVars, themeMode, themeTokens, setThemeOverrideState,
} from '../src/desk/theme';

/** 相对亮度 → 对比度（测试里自己算一遍，别用被测代码自证 ✓） */
function ratio(a: string, b: string): number {
    const lum = (hex: string) => {
        const rgb = parseRgb(hex)!;
        const lin = rgb.map((c) => (c <= 0.04045
            ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
        return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2];
    };
    const la = lum(a), lb = lum(b);
    return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05);
}

beforeEach(() => {
    setThemeOverrideState({ contrast: 50, background: null, accent: null,
        polarity: '' });
});

describe('颜色数学', () => {
    it('normalizeHexColor 归一化 #rgb / #rrggbbaa', () => {
        expect(normalizeHexColor('#abc')).toBe('#AABBCC');
        expect(normalizeHexColor('#2962ff')).toBe('#2962FF');
        expect(normalizeHexColor('#11223380')).toBe('#112233');
        expect(normalizeHexColor('red')).toBeNull();
        expect(normalizeHexColor('')).toBeNull();
    });

    it('surfacePolarity 按 OKLCH 亮度判浅/深', () => {
        expect(surfacePolarity('#FFFFFF')).toBe('light');
        expect(surfacePolarity('#F3F1ED')).toBe('light');
        expect(surfacePolarity('#0F1115')).toBe('dark');
        expect(surfacePolarity('#161A20')).toBe('dark');
        // OKLCH 的 L ≥ 0.62 才算浅色（中灰 #808080 的 L≈0.60 → 仍算深色 ✓）
        expect(surfacePolarity('#808080')).toBe('dark');
        expect(surfacePolarity('#9E9E9E')).toBe('light');
        expect(surfacePolarity('#222222')).toBe('dark');
    });

    it('contrastInk 在浅色 / 深色填充上给不同字色', () => {
        expect(contrastInk('#FFFFFF')).toBe('#160700');
        expect(contrastInk('#000000')).toBe('#FFFFFF');
        expect(contrastInk('#2962FF')).toBe('#FFFFFF');
    });

    it('contrastRatio 黑白 = 21:1', () => {
        expect(contrastRatio([1, 1, 1], [0, 0, 0])).toBeCloseTo(21, 1);
    });

    it('normalizeOverride 兜默认 + 夹 0..100', () => {
        expect(normalizeOverride(null)).toEqual({
            contrast: 50, background: null, accent: null });
        expect(normalizeOverride({ contrast: 999 }).contrast).toBe(100);
        expect(normalizeOverride({ contrast: -5 }).contrast).toBe(0);
        expect(normalizeOverride({ background: 'bogus' }).background)
            .toBeNull();
        expect(normalizeOverride({ background: '#102030' }).background)
            .toBe('#102030');
        expect(hasOverride(normalizeOverride(null))).toBe(false);
        expect(hasOverride(normalizeOverride({ contrast: 60 }))).toBe(true);
    });
});

describe('派生引擎', () => {
    const dark = themeTokens('graphite');

    it('没覆盖 → 返回 null（预设不许变 ✓）', () => {
        expect(deriveThemeBundle(dark, dark, null)).toBeNull();
        expect(deriveThemeBundle(dark, dark,
            { contrast: 50, background: null, accent: null })).toBeNull();
    });

    it('自定义底色：底色就是这个色，极性跟着底色走', () => {
        const bundle = deriveThemeBundle(dark, dark,
            { contrast: 50, background: '#F5F0E6', accent: null })!;
        expect(bundle).not.toBeNull();
        expect(bundle.polarity).toBe('light');
        expect(bundle.tokens.bg).toBe('#F5F0E6');
        expect(bundle.tokens.mode).toBe('light');
        // 文字必须够黑（浅底上不许糊）✓
        expect(ratio(bundle.tokens.text, bundle.tokens.bg)).toBeGreaterThan(6);
        expect(ratio(bundle.tokens.muted, bundle.tokens.bg))
            .toBeGreaterThan(3.5);
        // 面板要跟底色「有层次」（不是同一个色）
        expect(bundle.tokens.panel).not.toBe(bundle.tokens.bg);
    });

    it('深色自定义底色：极性仍是 dark，文字是亮的', () => {
        const bundle = deriveThemeBundle(dark, dark,
            { contrast: 50, background: '#101820', accent: null })!;
        expect(bundle.polarity).toBe('dark');
        expect(bundle.tokens.panel).not.toBe('#101820');
        expect(ratio(bundle.tokens.text, bundle.tokens.bg))
            .toBeGreaterThan(7);
    });

    it('对比度 0 → 100：文字对比度单调升高 ✓', () => {
        const soft = deriveThemeBundle(dark, dark,
            { contrast: 0, background: '#101820', accent: null })!;
        const sharp = deriveThemeBundle(dark, dark,
            { contrast: 100, background: '#101820', accent: null })!;
        const rSoft = ratio(soft.tokens.text, soft.tokens.bg);
        const rSharp = ratio(sharp.tokens.text, sharp.tokens.bg);
        expect(rSharp).toBeGreaterThanOrEqual(rSoft);
        expect(rSharp).toBeGreaterThan(7);
    });

    it('自定义强调色：accent 用它，强调色上的字有对比度', () => {
        const bundle = deriveThemeBundle(dark, dark,
            { contrast: 50, background: null, accent: '#E05A14' })!;
        expect(bundle.tokens.accent).not.toBe(dark.accent);
        expect(ratio(bundle.tokens.accent, bundle.tokens.panel))
            .toBeGreaterThan(2.5);
        expect(bundle.cssVars['--desk-accent-ink'])
            .toBe(contrastInk(bundle.tokens.accent));
        // 强调色派生到激活态 / 终端光标
        expect(bundle.tokens.uiActiveBg).toContain('rgba(');
        expect(bundle.tokens.terminalCursor).toBe(bundle.tokens.accent);
    });

    it('涨跌色在自定义底色上仍有对比度（红涨绿跌方向不变）✓', () => {
        const bundle = deriveThemeBundle(dark, dark,
            { contrast: 50, background: '#EFEFEF', accent: null })!;
        expect(ratio(bundle.tokens.up, bundle.tokens.bg)).toBeGreaterThan(2.5);
        expect(ratio(bundle.tokens.down, bundle.tokens.bg))
            .toBeGreaterThan(2.5);
        // 红 > 绿（红涨）—— 用 R/B 关系判断，别依赖字面量
        const up = parseRgb(bundle.tokens.up)!;
        const down = parseRgb(bundle.tokens.down)!;
        expect(up[0]).toBeGreaterThan(up[1]);
        expect(down[1]).toBeGreaterThan(down[0]);
    });

    it('图表 / 表格 / 终端 token 全部跟着派生', () => {
        const bundle = deriveThemeBundle(dark, dark,
            { contrast: 50, background: '#20242C', accent: null })!;
        expect(bundle.tokens.chartBg).toBe(bundle.tokens.bg);
        expect(bundle.tokens.gridBg).toBe(bundle.tokens.bg);
        expect(bundle.tokens.tickerBg).toBe(bundle.tokens.panel);
        expect(bundle.tokens.terminalBg).toBe(bundle.tokens.bg);
        expect(bundle.tokens.terminalAnsi.length)
            .toBe(dark.terminalAnsi.length);
        // 额外 CSS 变量（只有覆盖时才有）
        expect(Object.keys(bundle.cssVars)).toContain('--desk-panel-2');
        expect(Object.keys(bundle.cssVars)).toContain('--desk-accent-ink');
    });
});

describe('theme.ts 接线', () => {
    it('无覆盖：色板与变量跟以前一模一样（像素级不变 ✓）', () => {
        const tokens = themeTokens('graphite');
        expect(tokens.bg).toBe('#1a1f27');          // graphite 的底色 ✓
        const vars = themeCssVars('graphite');
        expect(Object.keys(vars).length).toBe(14);
        expect(vars['--desk-bg']).toBe(tokens.bg);
        expect(vars['--desk-accent']).toBe(tokens.accent);
        // 另外 4 套预设也不受影响
        expect(themeTokens('light').mode).toBe('light');
        expect(gridPalette('nord').background).toBe(themeTokens('nord').gridBg);
    });

    it('设了覆盖：themeTokens / themeCssVars / themeMode 一起跟着变', () => {
        setThemeOverrideState({ contrast: 50, background: '#F7F4EE',
            accent: '#E05A14', polarity: 'light' });
        const tokens = themeTokens('graphite');
        expect(tokens.bg).toBe('#F7F4EE');
        expect(tokens.mode).toBe('light');
        expect(themeMode('graphite')).toBe('light');      // 极性跟着底色 ✓
        const vars = themeCssVars('graphite');
        expect(Object.keys(vars).length).toBeGreaterThan(14);
        expect(vars['--desk-bg']).toBe('#F7F4EE');
        expect(vars['--desk-panel-2']).toBeTruthy();
        expect(gridPalette('graphite').background).toBe('#F7F4EE');
    });

    it('只调对比度（没底色）也会派生，且不改极性', () => {
        setThemeOverrideState({ contrast: 90, background: null, accent: null,
            polarity: '' });
        const tokens = themeTokens('graphite');
        expect(tokens.mode).toBe('dark');
        expect(tokens.bg).not.toBe('#1a1f27');
        expect(themeMode('graphite')).toBe('dark');
    });

    it('覆盖状态挂 globalThis（每个 bundle 各打一份 theme-mode，必须共享 ✓）', () => {
        setThemeOverrideState({ contrast: 60, background: '#101820',
            accent: null, polarity: 'dark' });
        const bag = (globalThis as unknown as Record<string, Record<string,
            unknown>>).__deskThemeOverrideState;
        expect(bag).toBeTruthy();
        expect(bag.contrast).toBe(60);
        expect(bag.background).toBe('#101820');
        // 模拟「另一个 bundle」：直接改 globalThis 的槽 → 读状态也要跟着变 ✓
        bag.background = '#F7F4EE';
        bag.polarity = 'light';
        bag.contrast = 50;      // 对比度 50 时选的底色就是底色（一个色阶都不差）
        expect(themeTokens('graphite').bg).toBe('#F7F4EE');
        expect(themeMode('graphite')).toBe('light');
        setThemeOverrideState({ contrast: 50, background: null, accent: null,
            polarity: '' });
        expect((globalThis as unknown as Record<string,
            Record<string, unknown>>).__deskThemeOverrideState
            .background).toBeNull();
    });

    it('清掉覆盖后回到预设（可逆 ✓）', () => {
        // 对比度 50 时：选的底色就是底色（一个色阶都不差 ✓）
        setThemeOverrideState({ contrast: 50, background: '#F7F4EE',
            accent: '#E05A14', polarity: 'light' });
        expect(themeTokens('graphite').bg).toBe('#F7F4EE');
        // 对比度 ≠ 50 时：底色会跟着对比度微调（更锐 = 更亮一点）✓
        setThemeOverrideState({ contrast: 80, background: '#F7F4EE',
            accent: null, polarity: 'light' });
        expect(themeTokens('graphite').bg).not.toBe('#F7F4EE');
        setThemeOverrideState({ contrast: 50, background: null, accent: null,
            polarity: '' });
        expect(themeTokens('graphite').bg).toBe('#1a1f27');
        expect(themeMode('graphite')).toBe('dark');
        expect(Object.keys(themeCssVars('graphite')).length).toBe(14);
    });
});
