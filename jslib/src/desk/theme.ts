/** 应用主题注册表 + 色板：desk 壳 / 表格 / 图表 / 终端 / 图表设置都从这里读 ✓ */
import {
    DEFAULT_THEME, hasThemeOverride, isThemeId, resolveTheme,
    themeOverrideState, type ThemeId, type ThemeSetting,
} from './theme-mode';
import {
    deriveThemeBundle, surfacePolarity, type ThemeOverride,
} from './theme-derive';

// ★ 主题模式查询已拆到 `theme-mode.ts`（轻量、无色板）；这里转出保持旧导入兼容 ✓
export {
    DEFAULT_THEME, THEME_IDS, hasThemeOverride, isLightTheme, isSystemDark,
    isThemeId, normalizeThemeSetting, resolveTheme, setThemeOverrideState,
    themeMode, themeOverrideState,
} from './theme-mode';
export type { ThemeOverrideState } from './theme-mode';
export { normalizeHexColor, surfaceContrastColors, surfacePolarity }
    from './theme-derive';
export type { ThemeOverride } from './theme-derive';
export type { DeskTheme, ThemeId, ThemeSetting } from './theme-mode';

export interface ThemeOption {
    id: ThemeSetting;
    label: string;
    /** 英文标签（en 界面用；zh 用 label）✓ */
    labelEn: string;
    mode: 'dark' | 'light';
    hint: string;
    hintEn: string;
}

export const THEME_OPTIONS: ThemeOption[] = [
    { id: 'graphite', label: '石墨深色', labelEn: 'Graphite Dark', mode: 'dark',
      hint: '柔和的深灰（新安装默认）',
      hintEn: 'Soft dark gray (default for new installs)' },
    { id: 'dark', label: '经典深色', labelEn: 'Classic Dark', mode: 'dark',
      hint: '原来的纯黑深色',
      hintEn: 'Original pure-black dark theme' },
    { id: 'light', label: '浅色', labelEn: 'Light', mode: 'light',
      hint: '明亮的浅色主题',
      hintEn: 'Bright light theme' },
    { id: 'nord', label: 'Nord', labelEn: 'Nord', mode: 'dark',
      hint: '蓝灰调深色，适合长时间看盘',
      hintEn: 'Blue-gray dark theme, easy on the eyes for long sessions' },
    { id: 'solarized-light', label: 'Solarized 暖色',
      labelEn: 'Solarized Warm', mode: 'light',
      hint: '暖色护眼浅色主题',
      hintEn: 'Warm, eye-friendly light theme' },
    { id: 'system', label: '跟随系统', labelEn: 'Follow System', mode: 'dark',
      hint: '系统深色用石墨深色，系统浅色用浅色',
      hintEn: 'Graphite Dark in dark mode, Light in light mode' },
];

export interface ThemeTokens {
    id: ThemeId;
    label: string;
    mode: 'dark' | 'light';
    bg: string;
    panel: string;
    border: string;
    text: string;
    muted: string;
    accent: string;
    hover: string;
    active: string;
    up: string;
    down: string;
    primaryA: string;
    primaryB: string;
    primaryShadow: string;
    scrollbar: string;
    gridBg: string;
    gridHeaderBg: string;
    gridHeaderText: string;
    gridText: string;
    gridMuted: string;
    gridBorder: string;
    gridRowHover: string;
    gridStriped: string;
    gridLine: string;
    tickerBg: string;
    tickerText: string;
    tickerMuted: string;
    tickerBorder: string;
    tickerHover: string;
    chartBg: string;
    chartText: string;
    chartGrid: string;
    chartBorder: string;
    chartUp: string;
    chartDown: string;
    chartSeparator: string;
    uiClickBg: string;
    uiActiveBg: string;
    uiMutedBg: string;
    uiActiveColor: string;
    terminalBg: string;
    terminalFg: string;
    terminalCursor: string;
    terminalCursorAccent: string;
    terminalSelection: string;
    terminalAnsi: string[];
}

/** 标准 16 色（dark / light 各一套；其它主题覆写）✓ */
const ANSI_DARK = [
    '#20242c', '#ef5350', '#26a69a', '#e5c07b', '#61afef', '#c678dd',
    '#56b6c2', '#d8d9db', '#7f8c98', '#ff6b6b', '#4dd0a5', '#ffd166',
    '#82b1ff', '#e39ff6', '#7fdde8', '#ffffff',
];
const ANSI_LIGHT = [
    '#1f242b', '#c62828', '#2e7d32', '#9a6700', '#1565c0', '#6a1b9a',
    '#00707a', '#5f6b7a', '#8a97a6', '#e53935', '#43a047', '#c99a00',
    '#1e88e5', '#8e24aa', '#00a3ad', '#1f242b',
];

const TOKENS: Record<ThemeId, ThemeTokens> = {
    dark: {
        id: 'dark', label: '经典深色', mode: 'dark',
        bg: '#0f1115', panel: '#161a20', border: '#262c36',
        text: '#d8d9db', muted: '#8b93a1', accent: '#2962ff',
        hover: '#1e242d', active: '#263041', up: '#ef5350', down: '#26a69a',
        primaryA: '#0ea5e9', primaryB: '#2563eb',
        primaryShadow: 'rgba(37, 99, 235, .24)', scrollbar: '#3a3f4b',
        gridBg: '#0f1115', gridHeaderBg: '#161a20', gridHeaderText: '#8b93a1',
        gridText: '#d8d9db', gridMuted: '#8b93a1', gridBorder: '#262c36',
        gridRowHover: '#1e242d', gridStriped: 'rgba(255,255,255,0.02)',
        gridLine: 'rgba(255,255,255,0.04)',
        tickerBg: '#0f1115', tickerText: '#d8d9db', tickerMuted: '#8b93a1',
        tickerBorder: '#262c36', tickerHover: 'rgba(255,255,255,0.06)',
        chartBg: '#0f1115', chartText: '#d8d9db',
        chartGrid: 'rgba(255,255,255,0.05)', chartBorder: '#262c36',
        chartUp: '#ef5350', chartDown: '#26a69a',
        chartSeparator: 'rgba(148,163,184,0.45)',
        uiClickBg: '#262c36', uiActiveBg: 'rgba(41, 98, 255, 0.35)',
        uiMutedBg: 'rgba(41, 98, 255, 0.16)', uiActiveColor: '#ffffff',
        terminalBg: '#0f1115', terminalFg: '#d8d9db', terminalCursor: '#26a69a',
        terminalCursorAccent: '#0f1115',
        terminalSelection: 'rgba(38, 166, 154, .32)', terminalAnsi: ANSI_DARK,
    },
    graphite: {
        id: 'graphite', label: '石墨深色', mode: 'dark',
        bg: '#1a1f27', panel: '#222833', border: '#343d4b',
        text: '#dfe5ee', muted: '#95a1b3', accent: '#3b82f6',
        hover: '#2a3240', active: '#30425f', up: '#ef5350', down: '#26a69a',
        primaryA: '#38bdf8', primaryB: '#3b82f6',
        primaryShadow: 'rgba(59, 130, 246, .25)', scrollbar: '#465264',
        gridBg: '#1a1f27', gridHeaderBg: '#242b36', gridHeaderText: '#95a1b3',
        gridText: '#dfe5ee', gridMuted: '#95a1b3', gridBorder: '#343d4b',
        gridRowHover: '#2a3240', gridStriped: 'rgba(255,255,255,0.025)',
        gridLine: 'rgba(255,255,255,0.055)',
        tickerBg: '#1a1f27', tickerText: '#dfe5ee', tickerMuted: '#95a1b3',
        tickerBorder: '#343d4b', tickerHover: 'rgba(255,255,255,0.06)',
        chartBg: '#1a1f27', chartText: '#dfe5ee',
        chartGrid: 'rgba(255,255,255,0.055)', chartBorder: '#343d4b',
        chartUp: '#ef5350', chartDown: '#26a69a',
        chartSeparator: 'rgba(148,163,184,0.5)',
        uiClickBg: '#343d4b', uiActiveBg: 'rgba(59, 130, 246, 0.34)',
        uiMutedBg: 'rgba(59, 130, 246, 0.16)', uiActiveColor: '#ffffff',
        terminalBg: '#1a1f27', terminalFg: '#dfe5ee', terminalCursor: '#3b82f6',
        terminalCursorAccent: '#1a1f27',
        terminalSelection: 'rgba(59, 130, 246, .30)',
        terminalAnsi: [
            '#252b35', '#ef5350', '#26a69a', '#e5c07b', '#61afef', '#c678dd',
            '#56b6c2', '#dfe5ee', '#8794a6', '#ff6b6b', '#4dd0a5', '#ffd166',
            '#82b1ff', '#e39ff6', '#7fdde8', '#ffffff',
        ],
    },
    light: {
        id: 'light', label: '浅色', mode: 'light',
        bg: '#f6f7f9', panel: '#ffffff', border: '#e3e6ea',
        text: '#1f2329', muted: '#6b7280', accent: '#1a73e8',
        hover: '#eef1f5', active: '#e6efff', up: '#d93b3b', down: '#1f9d55',
        primaryA: '#38bdf8', primaryB: '#1a73e8',
        primaryShadow: 'rgba(26, 115, 232, .22)', scrollbar: '#c9ced6',
        gridBg: '#ffffff', gridHeaderBg: '#f1f3f6', gridHeaderText: '#6b7280',
        gridText: '#1f2329', gridMuted: '#6b7280', gridBorder: '#e3e6ea',
        gridRowHover: '#eef1f5', gridStriped: 'rgba(0,0,0,0.03)',
        gridLine: 'rgba(0,0,0,0.06)',
        tickerBg: '#f7f8fa', tickerText: '#1f2329', tickerMuted: '#6b7280',
        tickerBorder: '#e3e6ea', tickerHover: 'rgba(0,0,0,0.045)',
        chartBg: '#ffffff', chartText: '#1f2329',
        chartGrid: 'rgba(0,0,0,0.06)', chartBorder: '#e3e6ea',
        chartUp: '#d93b3b', chartDown: '#1f9d55',
        // ★ 保留这个字面量（历史测试 / 浅色分隔线颜色约定 ✓）
        chartSeparator: 'rgba(224,227,235,0.95)',
        uiClickBg: '#e3e6ea', uiActiveBg: 'rgba(26, 115, 232, 0.22)',
        uiMutedBg: 'rgba(26, 115, 232, 0.10)', uiActiveColor: '#ffffff',
        terminalBg: '#f6f7f9', terminalFg: '#1f242b', terminalCursor: '#1f242b',
        terminalCursorAccent: '#f6f7f9',
        terminalSelection: 'rgba(21, 101, 192, .22)', terminalAnsi: ANSI_LIGHT,
    },
    nord: {
        id: 'nord', label: 'Nord', mode: 'dark',
        bg: '#2e3440', panel: '#3b4252', border: '#4c566a',
        text: '#eceff4', muted: '#a7b0bf', accent: '#88c0d0',
        hover: '#434c5e', active: '#4d5d75', up: '#e06c75', down: '#98c379',
        primaryA: '#88c0d0', primaryB: '#5e81ac',
        primaryShadow: 'rgba(136, 192, 208, .24)', scrollbar: '#5b667a',
        gridBg: '#2e3440', gridHeaderBg: '#3b4252', gridHeaderText: '#a7b0bf',
        gridText: '#eceff4', gridMuted: '#a7b0bf', gridBorder: '#4c566a',
        gridRowHover: '#434c5e', gridStriped: 'rgba(255,255,255,0.03)',
        gridLine: 'rgba(216,222,233,0.07)',
        tickerBg: '#2e3440', tickerText: '#eceff4', tickerMuted: '#a7b0bf',
        tickerBorder: '#4c566a', tickerHover: 'rgba(255,255,255,0.06)',
        chartBg: '#2e3440', chartText: '#eceff4',
        chartGrid: 'rgba(216,222,233,0.07)', chartBorder: '#4c566a',
        chartUp: '#e06c75', chartDown: '#98c379',
        chartSeparator: 'rgba(163,190,140,0.35)',
        uiClickBg: '#4c566a', uiActiveBg: 'rgba(136, 192, 208, 0.30)',
        uiMutedBg: 'rgba(136, 192, 208, 0.15)', uiActiveColor: '#ffffff',
        terminalBg: '#2e3440', terminalFg: '#eceff4', terminalCursor: '#88c0d0',
        terminalCursorAccent: '#2e3440',
        terminalSelection: 'rgba(136, 192, 208, .30)',
        terminalAnsi: [
            '#3b4252', '#bf616a', '#a3be8c', '#ebcb8b', '#81a1c1', '#b48ead',
            '#88c0d0', '#e5e9f0', '#4c566a', '#d08770', '#8fbcbb', '#d8b36a',
            '#5e81ac', '#b48ead', '#8fbcbb', '#ffffff',
        ],
    },
    'solarized-light': {
        id: 'solarized-light', label: 'Solarized 暖色', mode: 'light',
        bg: '#fdf6e3', panel: '#fffaf0', border: '#e6dfcb',
        text: '#3b3a32', muted: '#7a7461', accent: '#268bd2',
        hover: '#f1ead7', active: '#e9e3d1', up: '#dc322f', down: '#859900',
        primaryA: '#268bd2', primaryB: '#1a6fb5',
        primaryShadow: 'rgba(38, 139, 210, .20)', scrollbar: '#c9c1aa',
        gridBg: '#fffaf0', gridHeaderBg: '#f5eedb', gridHeaderText: '#7a7461',
        gridText: '#3b3a32', gridMuted: '#7a7461', gridBorder: '#e6dfcb',
        gridRowHover: '#f1ead7', gridStriped: 'rgba(0,0,0,0.025)',
        gridLine: 'rgba(101,123,131,0.12)',
        tickerBg: '#fdf6e3', tickerText: '#3b3a32', tickerMuted: '#7a7461',
        tickerBorder: '#e6dfcb', tickerHover: 'rgba(0,0,0,0.045)',
        chartBg: '#fdf6e3', chartText: '#3b3a32',
        chartGrid: 'rgba(101,123,131,0.12)', chartBorder: '#e6dfcb',
        chartUp: '#dc322f', chartDown: '#859900',
        chartSeparator: 'rgba(222,216,196,0.95)',
        uiClickBg: '#e6dfcb', uiActiveBg: 'rgba(38, 139, 210, 0.20)',
        uiMutedBg: 'rgba(38, 139, 210, 0.10)', uiActiveColor: '#ffffff',
        terminalBg: '#fdf6e3', terminalFg: '#3b3a32', terminalCursor: '#268bd2',
        terminalCursorAccent: '#fdf6e3',
        terminalSelection: 'rgba(38, 139, 210, .22)',
        terminalAnsi: [
            '#073642', '#dc322f', '#859900', '#b58900', '#268bd2', '#d33682',
            '#2aa198', '#eee8d5', '#586e75', '#cb4b16', '#93a1a1', '#d8b36a',
            '#6c9bd2', '#b48ead', '#2aa198', '#fdf6e3',
        ],
    },
};

/** 当前覆盖（底色 / 对比度 / 强调色）→ `deriveThemeBundle` 的入参 ✓ */
function overrideInput(): ThemeOverride {
    const state = themeOverrideState();
    return {
        contrast: state.contrast,
        background: state.background,
        accent: state.accent,
    };
}

/**
 * 主题色板（**带上覆盖派生**）✓
 *
 * * 没覆盖（对比度 50 + 无自定义底色 / 强调色）→ 直接返回内置预设
 *   （5 套预设**逐字节不变**，`GRID_DARK` 这些常量也不变 ✓）
 * * 有覆盖 → 用 `theme-derive.ts` 按「预设当基准 + 底色 / 对比度 / 强调色」
 *   派生一整套（文字 / 线 / 涨跌 / 图表 / 表格 / 终端全部重新保对比度 ✓）
 */
export function themeTokens(theme: unknown): ThemeTokens {
    let text = String(theme || '').trim();
    if (text === 'system') text = resolveTheme('system');
    if (!isThemeId(text)) text = DEFAULT_THEME;
    const preset = TOKENS[text as ThemeId] || TOKENS[DEFAULT_THEME];
    const override = overrideInput();
    const state = themeOverrideState();
    if (state.contrast === 50 && !state.background && !state.accent) {
        return preset;
    }
    const polarity = state.background
        ? surfacePolarity(state.background) : preset.mode;
    const ref = polarity === preset.mode
        ? preset : TOKENS[polarity === 'light' ? 'light' : 'dark'];
    const bundle = deriveThemeBundle(preset, ref, override);
    return bundle ? bundle.tokens : preset;
}

export function themeCssVars(theme: unknown): Record<string, string> {
    const t = themeTokens(theme);
    const base: Record<string, string> = {
        '--desk-bg': t.bg,
        '--desk-panel': t.panel,
        '--desk-border': t.border,
        '--desk-text': t.text,
        '--desk-muted': t.muted,
        '--desk-accent': t.accent,
        '--desk-hover': t.hover,
        '--desk-active': t.active,
        '--desk-up': t.up,
        '--desk-down': t.down,
        '--desk-primary-a': t.primaryA,
        '--desk-primary-b': t.primaryB,
        '--desk-primary-shadow': t.primaryShadow,
        '--desk-scrollbar': t.scrollbar,
    };
    // ★ 覆盖生效时再补一批变量（`--desk-panel-2` / `--desk-text-2` /
    //   `--desk-accent-ink` …）—— 预设默认**一个都不写**（保持像素级不变 ✓）
    const state = themeOverrideState();
    if (state.contrast === 50 && !state.background && !state.accent) {
        return base;
    }
    const presetText = (() => {
        let id = String(theme || '').trim();
        if (id === 'system') id = resolveTheme('system');
        if (!isThemeId(id)) id = DEFAULT_THEME;
        return TOKENS[id as ThemeId] || TOKENS[DEFAULT_THEME];
    })();
    const polarity = state.background
        ? surfacePolarity(state.background) : presetText.mode;
    const ref = polarity === presetText.mode
        ? presetText : TOKENS[polarity === 'light' ? 'light' : 'dark'];
    const bundle = deriveThemeBundle(presetText, ref, overrideInput());
    return bundle ? { ...base, ...bundle.cssVars } : base;
}

export function themeOptionLabel(setting: ThemeSetting): string {
    const found = THEME_OPTIONS.find((item) => item.id === setting);
    if (found) {
        const en = (globalThis as unknown as {
            __deskI18nState?: { lang?: string };
        }).__deskI18nState?.lang === 'en';
        return en ? found.labelEn : found.label;
    }
    return themeTokens(setting).label;
}

/**
 * 下拉 / 弹窗类**小控件**的配色（用户 2026-12-26）✓
 *
 * 这些控件（指标选择器 / 符号搜索 / 模板选择器 / 指标参数 / 参数气泡 / 预警对话框）
 * 以前各写了一套深/浅双色板 `PALS[mode]`，只跟**极性**走 → 自定义底色下色差明显 ✗
 * 现在：**没覆盖**就原样用那份双色板（预设像素级不变 ✓），
 *       **有覆盖**就走 `themeTokens()` 的派生色（跟外壳一致）✓
 */
export function pickerPalette<T extends Record<string, string>>(
    theme: unknown, base: T): T {
    if (!hasThemeOverride()) return base;
    const t = themeTokens(theme);
    return {
        bg: t.panel, text: t.text, muted: t.muted, border: t.border,
        input: t.bg, hover: t.hover, active: t.active, accent: t.accent,
    } as unknown as T;
}

export interface GridPalette {
    background: string;
    headerBackground: string;
    headerText: string;
    text: string;
    muted: string;
    border: string;
    rowHover: string;
    striped: string;
    gridLine: string;
    scrollbar: string;
    accent: string;
    positive: string;
    negative: string;
}

export function tickerPalette(theme: unknown): {
    background: string; text: string; muted: string; border: string;
    hover: string; positive: string; negative: string;
} {
    const t = themeTokens(theme);
    return {
        background: t.tickerBg, text: t.tickerText, muted: t.tickerMuted,
        border: t.tickerBorder, hover: t.tickerHover,
        positive: t.up, negative: t.down,
    };
}

export function gridPalette(theme: unknown): GridPalette {
    const t = themeTokens(theme);
    return {
        background: t.gridBg,
        headerBackground: t.gridHeaderBg,
        headerText: t.gridHeaderText,
        text: t.gridText,
        muted: t.gridMuted,
        border: t.gridBorder,
        rowHover: t.gridRowHover,
        striped: t.gridStriped,
        gridLine: t.gridLine,
        scrollbar: t.scrollbar,
        accent: t.accent,
        positive: t.up,
        negative: t.down,
    };
}

export interface ChartPalette {
    background: string;
    text: string;
    grid: string;
    border: string;
    up: string;
    down: string;
}

export function chartPalette(theme: unknown): ChartPalette {
    const t = themeTokens(theme);
    return {
        background: t.chartBg, text: t.chartText, grid: t.chartGrid,
        border: t.chartBorder, up: t.chartUp, down: t.chartDown,
    };
}

export interface UiPalette {
    background: string;
    hoverBackground: string;
    clickBackground: string;
    activeBackground: string;
    mutedBackground: string;
    border: string;
    color: string;
    activeColor: string;
}

export function uiPalette(theme: unknown): UiPalette {
    const t = themeTokens(theme);
    return {
        background: t.mode === 'dark' ? t.bg : t.panel,
        hoverBackground: t.hover,
        clickBackground: t.uiClickBg,
        activeBackground: t.uiActiveBg,
        mutedBackground: t.uiMutedBg,
        border: t.border,
        color: t.text,
        activeColor: t.uiActiveColor,
    };
}

/** LWC 的 `applyOptions` 参数（背景 / 文字 / 网格 / 边框）✓ */
export function chartOptions(theme: unknown): Record<string, unknown> {
    const t = themeTokens(theme);
    const pal = chartPalette(theme);
    return {
        layout: {
            background: { type: 0 /* ColorType.Solid */, color: pal.background },
            textColor: pal.text,
            attributionLogo: false,
            panes: {
                enableResize: true,
                separatorColor: t.id === 'light'
                    ? 'rgba(224,227,235,0.95)'
                    : (t.id === 'dark'
                        ? 'rgba(148,163,184,0.45)' : t.chartSeparator),
                separatorHoverColor: 'rgba(56,189,248,0.55)',
            },
        },
        grid: {
            vertLines: { color: pal.grid },
            horzLines: { color: pal.grid },
        },
        rightPriceScale: { borderColor: pal.border },
        leftPriceScale: { borderColor: pal.border },
        timeScale: { borderColor: pal.border },
    };
}

/** 兼容旧导出名（测试 / 外部代码可能引用）✓ */
export const GRID_DARK: GridPalette = gridPalette('dark');
export const GRID_LIGHT: GridPalette = gridPalette('light');
export const TICKER_DARK = tickerPalette('dark');
export const TICKER_LIGHT = tickerPalette('light');
export const CHART_DARK: ChartPalette = chartPalette('dark');
export const CHART_LIGHT: ChartPalette = chartPalette('light');
export const UI_DARK: UiPalette = uiPalette('dark');
export const UI_LIGHT: UiPalette = uiPalette('light');
