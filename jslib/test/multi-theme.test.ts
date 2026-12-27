import { describe, expect, it } from 'vitest';
import {
    DEFAULT_THEME, THEME_IDS, THEME_OPTIONS, chartOptions, chartPalette,
    gridPalette, isThemeId, normalizeThemeSetting, resolveTheme, themeCssVars,
    themeMode, themeTokens, uiPalette,
} from '../src/desk/theme';
import {
    chartBackgroundOptions, defaultChartView, normalizeChartView,
} from '../src/desk/chart-view';

describe('应用主题注册表（多主题 + 跟随系统）', () => {
    it('默认主题是新安装的石墨深色，兼容旧 dark / light', () => {
        expect(DEFAULT_THEME).toBe('graphite');
        expect(THEME_IDS).toEqual([
            'graphite', 'dark', 'light', 'nord', 'solarized-light',
        ]);
        expect(THEME_OPTIONS.map((item) => item.id)).toContain('system');
        expect(isThemeId('graphite')).toBe(true);
        expect(isThemeId('nord')).toBe(true);
        expect(isThemeId('unknown')).toBe(false);
        expect(normalizeThemeSetting('bogus')).toBe('graphite');
        expect(normalizeThemeSetting('system')).toBe('system');
    });

    it('跟随系统按 prefers-color-scheme 解析为石墨或浅色', () => {
        expect(resolveTheme('system', true)).toBe('graphite');
        expect(resolveTheme('system', false)).toBe('light');
        expect(resolveTheme('graphite', false)).toBe('graphite');
        expect(resolveTheme('solarized-light', true)).toBe('solarized-light');
    });

    it('每个主题都有各自 token / CSS 变量 / 深浅模式', () => {
        const backgrounds = new Set(THEME_IDS.map((id) => themeTokens(id).bg));
        expect(backgrounds.size).toBe(THEME_IDS.length);
        expect(themeCssVars('graphite')['--desk-bg']).toBe('#1a1f27');
        expect(themeCssVars('nord')['--desk-bg']).toBe('#2e3440');
        expect(themeCssVars('solarized-light')['--desk-bg']).toBe('#fdf6e3');
        expect(themeMode('graphite')).toBe('dark');
        expect(themeMode('dark')).toBe('dark');
        expect(themeMode('light')).toBe('light');
        expect(themeMode('nord')).toBe('dark');
        expect(themeMode('solarized-light')).toBe('light');
        expect(gridPalette('nord').background).toBe('#2e3440');
        expect(chartPalette('solarized-light').background).toBe('#fdf6e3');
        expect(uiPalette('solarized-light').background).toBe('#fffaf0');
        expect(chartOptions('graphite').layout).toBeTruthy();
    });
});

describe('图表背景规则：默认跟随主题，自定义色不跟随', () => {
    it('背景为默认（none）→ 跟随应用主题背景', () => {
        const view = defaultChartView();
        expect(view.background.mode).toBe('none');
        const graphite = chartBackgroundOptions(view, 'graphite') as
            Record<string, unknown>;
        const light = chartBackgroundOptions(view, 'light') as
            Record<string, unknown>;
        expect(graphite.color).toBe('#1a1f27');
        expect(light.color).toBe('#ffffff');
        expect(chartBackgroundOptions(view, 'nord')).toMatchObject({
            color: '#2e3440',
        });
        expect(chartBackgroundOptions(view, 'solarized-light')).toMatchObject({
            color: '#fdf6e3',
        });
    });

    it('背景选单色 / 渐变色 → 保持自己的颜色，不随应用主题变化', () => {
        const solidView = normalizeChartView({
            background: { mode: 'solid', color1: '#ff0000', opacity: 0.2 },
        });
        const gradientView = normalizeChartView({
            background: {
                mode: 'gradient', color1: '#ff0000', color2: '#0000ff',
                opacity: 0.5,
            },
        });
        for (const theme of THEME_IDS) {
            expect(chartBackgroundOptions(solidView, theme)).toEqual({
                type: 'solid', color: 'rgba(255,0,0,0.2)',
            });
            expect(chartBackgroundOptions(gradientView, theme)).toEqual({
                type: 'gradient',
                topColor: 'rgba(255,0,0,0.5)',
                bottomColor: 'rgba(0,0,255,0.5)',
            });
        }
    });
});
