/**
 * 主题模式（深 / 浅）轻量查询 ✓
 *
 * `theme.ts` 带着整套色板（~11KB 渲染体积）；筛选器 / 策略实验室 / TV 页等
 * 只需要 `themeMode()` 判断深浅色，单独放这里避免把整个色板拖进懒加载包 ✓
 */
export type ThemeId =
    'graphite' | 'dark' | 'light' | 'nord' | 'solarized-light';
export type ThemeSetting = ThemeId | 'system';
/** 兼容旧代码里的 `DeskTheme`（运行时值现在是完整主题 ID）✓ */
export type DeskTheme = ThemeId;

/**
 * 主题覆盖（用户 2026-12-26）：底色 / 对比度 / 强调色 ✓
 *
 * ★ 只放**归一化后的纯数据**（+ 算好的极性）—— 这里不引色板 / OKLCH 数学，
 *   否则 `theme-mode.ts` 会把整套色板拖进懒加载包（它是「轻量入口」✗）
 */
export interface ThemeOverrideState {
    /** 0..100，50 = 默认（不覆盖） */
    contrast: number;
    /** 自定义底色 `#RRGGBB` / null（不覆盖） */
    background: string | null;
    /** 自定义强调色 `#RRGGBB` / null（不覆盖） */
    accent: string | null;
    /** 底色决定的极性；`''` = 用预设自己的 ✓ */
    polarity: 'dark' | 'light' | '';
}

const OVERRIDE_DEFAULT: ThemeOverrideState = {
    contrast: 50, background: null, accent: null, polarity: '',
};
/**
 * ★ 2026-12-26：状态存 **globalThis**，不是模块变量 ✗
 *
 * 每个页面都是**独立的 rollup 入口**（`desk.js` / `desk-editor.js` /
 * `desk-quote.js` …）→ 同一个 `theme-mode.ts` 会被各自打一份，**模块状态
 * 互不相通**。以前 `app.ts` 调 `setThemeOverrideState()` 只改了 `desk.js`
 * 那一份 → 懒加载包里的 `hasThemeOverride()` 永远是 false
 * （编辑器正文白底、xterm / 表格也拿不到派生色 ✗ 用户 2026-12-26 实测）。
 * 挂到 `globalThis` 之后所有 bundle 看到的是同一个对象 ✓
 */
const OVERRIDE_SLOT = '__deskThemeOverrideState';

function overrideSlot(): Record<string, unknown> {
    const bag = globalThis as unknown as Record<string, unknown>;
    let value = bag[OVERRIDE_SLOT];
    if (!value || typeof value !== 'object') {
        value = { ...OVERRIDE_DEFAULT };
        bag[OVERRIDE_SLOT] = value;
    }
    return value as Record<string, unknown>;
}

let overrideState: ThemeOverrideState = { ...OVERRIDE_DEFAULT };

/** 设置覆盖（app.ts 切主题时调；空 = 恢复默认 → 预设像素级不变 ✓） */
export function setThemeOverrideState(
    raw: Partial<ThemeOverrideState> | null | undefined): ThemeOverrideState {
    const value = raw || {};
    const contrast = Number(value.contrast);
    const background = /^#[0-9a-fA-F]{6}$/.test(String(value.background || ''))
        ? String(value.background).toUpperCase() : null;
    const accent = /^#[0-9a-fA-F]{6}$/.test(String(value.accent || ''))
        ? String(value.accent).toUpperCase() : null;
    const polarity = value.polarity === 'light' || value.polarity === 'dark'
        ? value.polarity : '';
    overrideState = {
        contrast: Number.isFinite(contrast)
            ? Math.min(100, Math.max(0, Math.round(contrast))) : 50,
        background, accent, polarity,
    };
    const bag = overrideSlot();
    bag.contrast = overrideState.contrast;
    bag.background = overrideState.background;
    bag.accent = overrideState.accent;
    bag.polarity = overrideState.polarity;
    return overrideState;
}

/** 当前覆盖状态（`theme.ts` 派生时读它 ✓） */
export function themeOverrideState(): ThemeOverrideState {
    const bag = overrideSlot();
    const contrast = Number(bag.contrast);
    return {
        contrast: Number.isFinite(contrast) ? contrast : 50,
        background: typeof bag.background === 'string' && bag.background
            ? bag.background : null,
        accent: typeof bag.accent === 'string' && bag.accent
            ? bag.accent : null,
        polarity: bag.polarity === 'light' || bag.polarity === 'dark'
            ? bag.polarity : '',
    };
}

/**
 * 读当前生效的主题 CSS 变量（画布类用：它们吃不到 CSS，
 * 但可以用 `getComputedStyle` 拿到 `applyTheme()` 写进去的值）✓
 *
 * 好处：**不把整套色板拖进懒加载包**（`theme-mode.ts` 保持轻量），
 * 而且自动跟随「底色 / 强调色 / 对比度」派生 ✓
 */
export function themeCssVar(name: string, fallback: string = ''): string {
    try {
        if (typeof document === 'undefined'
                || typeof getComputedStyle !== 'function') return fallback;
        const value = getComputedStyle(document.documentElement)
            .getPropertyValue(name).trim();
        return value || fallback;
    } catch {
        return fallback;
    }
}


/** 有没有真正在覆盖（= 需要派生；否则直接用内置预设 ✓） */
export function hasThemeOverride(): boolean {
    const state = themeOverrideState();
    return state.contrast !== 50 || !!state.background || !!state.accent;
}

export const THEME_IDS: ThemeId[] = [
    'graphite', 'dark', 'light', 'nord', 'solarized-light',
];
export const DEFAULT_THEME: ThemeId = 'graphite';

/** 浅色模式的主题（其余都是深色）✓ */
const LIGHT_THEMES: ReadonlySet<string> = new Set(['light', 'solarized-light']);

export function isThemeId(value: unknown): value is ThemeId {
    return THEME_IDS.includes(String(value || '') as ThemeId);
}

export function normalizeThemeSetting(value: unknown): ThemeSetting {
    const text = String(value || '').trim();
    if (text === 'system') return 'system';
    if (isThemeId(text)) return text;
    return DEFAULT_THEME;
}

export function isSystemDark(): boolean {
    try {
        const media = typeof window !== 'undefined'
            ? window.matchMedia?.('(prefers-color-scheme: dark)') : null;
        if (media) return media.matches !== false;
    } catch { /* ignore */ }
    return true;
}

export function resolveTheme(setting: unknown, systemDark = isSystemDark()):
ThemeId {
    const picked = normalizeThemeSetting(setting);
    if (picked === 'system') return systemDark ? 'graphite' : 'light';
    return picked;
}

/** 主题是深色还是浅色（不依赖 `TOKENS` 色板 ✓） */
export function themeMode(theme: unknown): 'dark' | 'light' {
    // ★ 自定义底色 → **极性跟着底色走**（浅底就是浅色主模式 ✓）
    const state = themeOverrideState();
    if (state.background && state.polarity) {
        return state.polarity;
    }
    return LIGHT_THEMES.has(resolveTheme(theme)) ? 'light' : 'dark';
}

export function isLightTheme(theme: unknown): boolean {
    return resolveTheme(theme) === 'light' || themeMode(theme) === 'light';
}
