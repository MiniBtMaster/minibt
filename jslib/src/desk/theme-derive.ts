/**
 * 主题派生引擎：任意「底色 + 强调色 + 对比度」→ 一整套 desk 主题 token ✓
 *
 * 思路照 TalyxTerminal（`sdk/ui/src/ui/theme.ts` 的 **OKLCH 双极派生**）：
 *
 *   1. **底色** → 表面阶梯（bg / panel / card / raised），色相跟着用户选的底色走
 *   2. **对比度**（0..100，50 = 默认）→ 文字 2 档 + 线/网格/交互的 alpha：
 *      每条都用 `ensureContrast()` 保 WCAG 对比度下限（浅底 + 灰字永远不会出现 ✗）
 *   3. **强调色** → accent / accent-ink（强调色上的字用黑还是白）/ active / shadow
 *   4. 涨跌色 / 图表 / 表格 / 终端 ANSI 全部按新底色**重新保对比度**
 *
 * ⚠️ 纯函数、零 DOM 依赖（vitest 直接调）；
 * ⚠️ `contrast=50 且没自定义底色 / 强调色` → `deriveThemeBundle()` 返回 `null`
 *    （**零覆盖**：5 套内置预设保持像素级不变 ✓）
 */

export type ThemePolarity = 'dark' | 'light';

/** 主题覆盖：`contrast` 0..100（50 = 默认）/ `background` 底色 / `accent` 强调色 */
export interface ThemeOverride {
    contrast: number;
    background: string | null;
    accent: string | null;
}

export const DEFAULT_OVERRIDE: ThemeOverride = {
    contrast: 50, background: null, accent: null,
};

/** desk 色板的最小形状（只列派生要读的字段；`ThemeTokens` 结构兼容 ✓） */
export interface PaletteFields {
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
    mode: ThemePolarity;
}

/** 派生结果：色板 + 额外 CSS 变量（只有覆盖生效时才有键 ✓） */
export interface ThemeBundle<T extends PaletteFields = PaletteFields> {
    tokens: T;
    cssVars: Record<string, string>;
    polarity: ThemePolarity;
}

/* ────────────────────────────── 颜色数学（sRGB ↔ OKLCH / WCAG） ─────────── */

type Rgb = [number, number, number];
type Oklch = [number, number, number];

const clamp = (value: number, min: number, max: number) =>
    Math.min(max, Math.max(min, value));

/** `#rgb` / `#rgba` / `#rrggbb` / `#rrggbbaa` / `rgb()` → 0..1 sRGB */
export function parseRgb(input: string | null | undefined): Rgb | null {
    const value = String(input || '').trim();
    if (!value) return null;
    if (value.startsWith('#')) {
        const hex = value.slice(1);
        if (hex.length === 3 || hex.length === 4) {
            const r = parseInt(hex[0] + hex[0], 16);
            const g = parseInt(hex[1] + hex[1], 16);
            const b = parseInt(hex[2] + hex[2], 16);
            return Number.isNaN(r) || Number.isNaN(g) || Number.isNaN(b)
                ? null : [r / 255, g / 255, b / 255];
        }
        if (hex.length === 6 || hex.length === 8) {
            const r = parseInt(hex.slice(0, 2), 16);
            const g = parseInt(hex.slice(2, 4), 16);
            const b = parseInt(hex.slice(4, 6), 16);
            return Number.isNaN(r) || Number.isNaN(g) || Number.isNaN(b)
                ? null : [r / 255, g / 255, b / 255];
        }
        return null;
    }
    const rgb = /^rgba?\(\s*([\d.]+)\s*[,\s]\s*([\d.]+)\s*[,\s]\s*([\d.]+)/i
        .exec(value);
    if (!rgb) return null;
    return [
        clamp(Number(rgb[1]) / 255, 0, 1),
        clamp(Number(rgb[2]) / 255, 0, 1),
        clamp(Number(rgb[3]) / 255, 0, 1),
    ];
}

/** 任意 hex → `#RRGGBB`（非法 / 空 → null）✓ */
export function normalizeHexColor(input: string | null | undefined):
    string | null {
    if (!input) return null;
    const trimmed = String(input).trim();
    if (!/^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$/
        .test(trimmed)) return null;
    const hex = trimmed.slice(1);
    if (hex.length === 3 || hex.length === 4) {
        return `#${hex[0]}${hex[0]}${hex[1]}${hex[1]}${hex[2]}${hex[2]}`
            .toUpperCase();
    }
    return `#${hex.slice(0, 6)}`.toUpperCase();
}

const srgbToLinear = (c: number) =>
    c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
const linearToSrgb = (c: number) =>
    c <= 0.0031308 ? 12.92 * c : 1.055 * (c ** (1 / 2.4)) - 0.055;

function rgbToHex([r, g, b]: Rgb): string {
    const ch = (v: number) =>
        Math.round(clamp(v, 0, 1) * 255).toString(16).padStart(2, '0');
    return `#${ch(r)}${ch(g)}${ch(b)}`.toUpperCase();
}

function rgbToRgba([r, g, b]: Rgb, alpha: number): string {
    const a = Math.round(clamp(alpha, 0, 1) * 1000) / 1000;
    return `rgba(${Math.round(clamp(r, 0, 1) * 255)}, `
        + `${Math.round(clamp(g, 0, 1) * 255)}, `
        + `${Math.round(clamp(b, 0, 1) * 255)}, ${a})`;
}

function rgbToOklch([r, g, b]: Rgb): Oklch {
    const lr = srgbToLinear(r), lg = srgbToLinear(g), lb = srgbToLinear(b);
    const l = Math.cbrt(0.4122214708 * lr + 0.5363325363 * lg
        + 0.0514459929 * lb);
    const m = Math.cbrt(0.2119034982 * lr + 0.6806995451 * lg
        + 0.1073969566 * lb);
    const s = Math.cbrt(0.0883024619 * lr + 0.2817188376 * lg
        + 0.6299787005 * lb);
    const L = 0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s;
    const a = 1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s;
    const b_ = 0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s;
    const C = Math.hypot(a, b_);
    const H = C < 1e-6 ? 0 : (Math.atan2(b_, a) * 180 / Math.PI + 360) % 360;
    return [L, C, H];
}

function oklchToLinearRgb(L: number, C: number, H: number): Rgb {
    const rad = (H * Math.PI) / 180;
    const a = C * Math.cos(rad), b_ = C * Math.sin(rad);
    const l_ = L + 0.3963377774 * a + 0.2158037573 * b_;
    const m_ = L - 0.1055613458 * a - 0.0638541728 * b_;
    const s_ = L - 0.0894841775 * a - 1.2914855480 * b_;
    const l = l_ * l_ * l_, m = m_ * m_ * m_, s = s_ * s_ * s_;
    return [
        +4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
        -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
        -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s,
    ];
}

const inGamut = ([r, g, b]: Rgb): boolean =>
    r >= -0.0005 && r <= 1.0005 && g >= -0.0005 && g <= 1.0005
    && b >= -0.0005 && b <= 1.0005;

/** OKLCH → sRGB（超色域时二分降 chroma，色相不变 ✓） */
function oklchToRgb(L: number, C: number, H: number): Rgb {
    const l = clamp(L, 0, 1);
    let c = Math.max(0, C);
    let lin = oklchToLinearRgb(l, c, H);
    if (!inGamut(lin) && c > 0) {
        let low = 0, high = c;
        for (let step = 0; step < 14; step++) {
            const mid = (low + high) / 2;
            const test = oklchToLinearRgb(l, mid, H);
            if (inGamut(test)) { low = mid; lin = test; } else { high = mid; }
        }
    }
    return [
        clamp(linearToSrgb(clamp(lin[0], 0, 1)), 0, 1),
        clamp(linearToSrgb(clamp(lin[1], 0, 1)), 0, 1),
        clamp(linearToSrgb(clamp(lin[2], 0, 1)), 0, 1),
    ];
}

function relativeLuminance([r, g, b]: Rgb): number {
    return 0.2126 * srgbToLinear(r) + 0.7152 * srgbToLinear(g)
        + 0.0722 * srgbToLinear(b);
}

/** WCAG 对比度（1..21）✓ */
export function contrastRatio(a: Rgb, b: Rgb): number {
    const la = relativeLuminance(a), lb = relativeLuminance(b);
    return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05);
}

/** 把 OKLCH 的 L 往「更有对比度」的方向推，直到达到 `minRatio` ✓ */
function ensureContrast([L, C, H]: Oklch, bg: Rgb, minRatio: number,
                        lightBg: boolean): Rgb {
    let candidate = oklchToRgb(L, C, H);
    if (contrastRatio(candidate, bg) >= minRatio) return candidate;
    let low = lightBg ? 0.02 : L;
    let high = lightBg ? L : 0.99;
    for (let step = 0; step < 16; step++) {
        const mid = (low + high) / 2;
        const rgb = oklchToRgb(mid, C, H);
        if (contrastRatio(rgb, bg) >= minRatio) {
            candidate = rgb;
            if (lightBg) low = mid; else high = mid;
        } else if (lightBg) high = mid; else low = mid;
    }
    return candidate;
}

/** 底色是浅色还是深色（OKLCH 的 L ≥ 0.62 判浅色 ✓） */
export function surfacePolarity(color: string): ThemePolarity {
    const rgb = parseRgb(color);
    if (!rgb) return 'dark';
    return rgbToOklch(rgb)[0] >= 0.62 ? 'light' : 'dark';
}

/** 压在 `fill` 上的字用白还是深色（谁对比度高用谁 ✓） */
export function contrastInk(fill: string): string {
    const rgb = parseRgb(fill);
    if (!rgb) return '#FFFFFF';
    const white: Rgb = [1, 1, 1];
    const dark: Rgb = [22 / 255, 7 / 255, 0];
    return contrastRatio(dark, rgb) > contrastRatio(white, rgb)
        ? '#160700' : '#FFFFFF';
}

/** 任意底色上的「低饱和强调色 / 文字」高可读配色（画布 + 迷你走势用 ✓） */
export interface SurfaceContrast {
    polarity: ThemePolarity;
    text: string;
    muted: string;
    grid: string;
    border: string;
    series: string[];
}

export function surfaceContrastColors(bg: string,
                                      accent: string = ''): SurfaceContrast {
    const rgb = parseRgb(bg) || [11 / 255, 11 / 255, 13 / 255];
    const [L, C, H] = rgbToOklch(rgb);
    const polarity: ThemePolarity = L >= 0.62 ? 'light' : 'dark';
    const isLight = polarity === 'light';
    const tintC = Math.min(C, 0.02);
    const ink: Rgb = isLight ? [24 / 255, 21 / 255, 18 / 255] : [1, 1, 1];
    const seeds = accent && parseRgb(accent)
        ? [accent] : (isLight
            ? ['#2563EB', '#0891B2', '#C27012', '#7C3AED', '#A17A0A']
            : ['#83B1F7', '#67C8DE', '#E2A35A', '#C59BEF', '#E3D477']);
    const series = seeds.map((hex) => {
        const seed = parseRgb(hex) || [0.4, 0.6, 1];
        return rgbToHex(ensureContrast(rgbToOklch(seed), rgb,
            isLight ? 3.2 : 3.6, isLight));
    });
    return {
        polarity,
        text: rgbToHex(ensureContrast(
            [isLight ? 0.34 : 0.82, tintC, H], rgb, 5.5, isLight)),
        muted: rgbToHex(ensureContrast(
            [isLight ? 0.50 : 0.60, tintC, H], rgb, 3.6, isLight)),
        grid: rgbToRgba(ink, isLight ? 0.075 : 0.055),
        border: rgbToRgba(ink, isLight ? 0.16 : 0.12),
        series,
    };
}

/* ───────────────────────────────── 覆盖归一化 ───────────────────────────── */

export function normalizeOverride(raw: Partial<ThemeOverride> | null
    | undefined): ThemeOverride {
    const value = raw || {};
    const contrastRaw = Number(value.contrast);
    const contrast = Number.isFinite(contrastRaw)
        ? clamp(Math.round(contrastRaw), 0, 100) : DEFAULT_OVERRIDE.contrast;
    return {
        contrast,
        background: normalizeHexColor(value.background as string | null),
        accent: normalizeHexColor(value.accent as string | null),
    };
}

/** 有没有真正在覆盖（没覆盖 → 走内置预设，一像素都不许变 ✓） */
export function hasOverride(override: ThemeOverride): boolean {
    return override.contrast !== DEFAULT_OVERRIDE.contrast
        || !!override.background || !!override.accent;
}

/* ─────────────────────────────────── 派生 ──────────────────────────────── */

/**
 * 算出一整套 token + 额外 CSS 变量。
 *
 * @param base 用户选的**预设**色板（id / label / mode 沿用它的）
 * @param ref  语义参考色板（极性一致的那套内置色板：涨跌色 / ANSI 从这里取）
 * @param override 覆盖（对比度 / 底色 / 强调色）
 * @returns `null` = 没有覆盖（调用方直接用预设 ✓）
 */
export function deriveThemeBundle<T extends PaletteFields>(
    base: T, ref: PaletteFields, rawOverride: Partial<ThemeOverride> | null
        | undefined): ThemeBundle<T> | null {
    const override = normalizeOverride(rawOverride);
    if (!hasOverride(override)) return null;

    const polarity: ThemePolarity = override.background
        ? surfacePolarity(override.background) : ref.mode;
    const isLight = polarity === 'light';
    const cNorm = (override.contrast - 50) / 50;      // -1 柔 … 0 标准 … +1 锐

    /* ① 表面阶梯 --------------------------------------------------------- */
    const baseBg = parseRgb(ref.bg) || [11 / 255, 11 / 255, 13 / 255];
    const basePanel = parseRgb(ref.panel) || baseBg;
    const [bgL0, bgC0, bgH0] = rgbToOklch(baseBg);
    const [panelL0] = rgbToOklch(basePanel);
    const height = isLight ? -1 : 1;                  // 面板比底色「离文字近」的方向
    const sep0 = Math.abs(panelL0 - bgL0) || 0.03;
    const step = clamp(sep0 * (1 + cNorm * 0.45), 0.008, 0.14);

    let bgL = bgL0, bgC = bgC0, bgH = bgH0;
    if (override.background) {
        const [L0, C0, H0] = rgbToOklch(parseRgb(override.background)!);
        bgL = clamp(L0 + (isLight ? cNorm * 0.02 : -cNorm * 0.03), 0.02, 0.99);
        bgC = C0;
        bgH = H0;
    } else if (cNorm !== 0) {
        // 没自定义底色 → 拿预设底色当基准，按对比度轻微推 L（不换色相 ✓）
        bgL = clamp(bgL0 + (isLight ? cNorm * 0.02 : -cNorm * 0.035), 0.02, 0.99);
    }
    const bgRgb: Rgb = oklchToRgb(bgL, bgC, bgH);
    const panelL = clamp(bgL + height * step, 0.02, 0.995);
    const cardL = clamp(panelL + height * step * 0.5, 0.02, 0.995);
    const raisedL = clamp(panelL + height * step * 1.5, 0.02, 0.995);
    const panelRgb = oklchToRgb(panelL, Math.min(bgC * 0.9, 0.05), bgH);
    const cardRgb = oklchToRgb(cardL, Math.min(bgC * 0.85, 0.05), bgH);
    const raisedRgb = oklchToRgb(raisedL, Math.min(bgC * 0.75, 0.05), bgH);

    const ink: Rgb = isLight ? [24 / 255, 21 / 255, 18 / 255] : [1, 1, 1];
    const alphaScale = 1 + cNorm * 0.42;
    const tintC = Math.min(bgC * 0.9, 0.02);

    /* ② 文字 2 档（有对比度下限，浅底灰字不会糊 ✗） ----------------------- */
    const [t1L0, , t1H] = rgbToOklch(parseRgb(ref.text) || [0.9, 0.9, 0.9]);
    const [t2L0] = rgbToOklch(parseRgb(ref.muted) || [0.6, 0.6, 0.6]);
    const t1Min = isLight ? (cNorm < 0 ? 7.5 : 10.0) : (cNorm < 0 ? 7.5 : 10.5);
    const t2Min = cNorm < 0 ? 4.5 : 5.2;
    const text = rgbToHex(ensureContrast(
        [clamp(t1L0 + (isLight ? -cNorm * 0.05 : cNorm * 0.04), 0.05, 0.99),
            tintC, t1H || bgH], panelRgb, t1Min, isLight));
    const muted = rgbToHex(ensureContrast(
        [clamp(t2L0 + (isLight ? -cNorm * 0.05 : cNorm * 0.05), 0.08, 0.95),
            tintC, t1H || bgH], panelRgb, t2Min, isLight));
    const text3 = rgbToHex(ensureContrast(
        [clamp(t2L0 + (isLight ? 0.06 : -0.08), 0.08, 0.95), tintC, bgH],
        panelRgb, 3.0, isLight));

    // 线 / 交互（alpha 跟着对比度放大）
    const border = rgbToRgba(ink, (isLight ? 0.13 : 0.11) * alphaScale);
    const line2 = rgbToRgba(ink, (isLight ? 0.20 : 0.17) * alphaScale);
    const hover = rgbToRgba(ink, (isLight ? 0.05 : 0.055)
        * (1 + cNorm * 0.22));
    const clickBg = rgbToRgba(ink, (isLight ? 0.09 : 0.085)
        * (1 + cNorm * 0.22));
    const mutedBg = rgbToRgba(ink, (isLight ? 0.04 : 0.045)
        * (1 + cNorm * 0.22));
    const gridLine = rgbToRgba(ink, (isLight ? 0.04 : 0.04) * alphaScale);
    const gridStriped = rgbToRgba(ink, (isLight ? 0.02 : 0.02) * alphaScale);
    const chartGrid = rgbToRgba(ink, (isLight ? 0.065 : 0.055) * alphaScale);
    const separator = rgbToRgba(ink, (isLight ? 0.18 : 0.16) * alphaScale);

    /* ③ 强调色 ----------------------------------------------------------- */
    const accentSeed = override.accent || normalizeHexColor(ref.accent)
        || (isLight ? '#2962FF' : '#2962FF');
    const accentRgb = parseRgb(accentSeed) || [0.16, 0.38, 1];
    const [accL, accC, accH] = rgbToOklch(accentRgb);
    // 强调色本身（画线 / 边框用）过 3:1；当文字用再保 4.5:1 ✓
    const accentSolid = rgbToHex(ensureContrast([accL, accC, accH], panelRgb,
        3.0, isLight));
    const accentText = rgbToHex(ensureContrast(
        [clamp(accL + (isLight ? -0.08 : 0.10), 0.30, 0.90), accC, accH],
        panelRgb, 4.5, isLight));
    const accentInk = contrastInk(accentSolid);
    const active = rgbToRgba(accentRgb, isLight ? 0.14 : 0.18);
    const accentWash = rgbToRgba(accentRgb, isLight ? 0.10 : 0.14);

    /* ④ 涨跌色（保对比度；红涨绿跌的方向沿用预设 ✓） --------------------- */
    const upRgb = ensureContrast(rgbToOklch(parseRgb(ref.up)
        || [0.94, 0.33, 0.31]), bgRgb, 3.2, isLight);
    const downRgb = ensureContrast(rgbToOklch(parseRgb(ref.down)
        || [0.15, 0.65, 0.6]), bgRgb, 3.2, isLight);
    const up = rgbToHex(upRgb);
    const down = rgbToHex(downRgb);
    const warnRgb = ensureContrast([0.78, 0.13, 78], bgRgb, 3.2, isLight);

    /* ⑤ 终端 / 其它派生 ------------------------------------------------- */
    const terminalBgRgb = isLight
        ? oklchToRgb(clamp(bgL - 0.03, 0.02, 0.99), bgC, bgH) : bgRgb;
    const ansi = (ref.terminalAnsi || []).map((hex) => hex);
    const terminalAnsi = ansi.length
        ? ansi.map((hex) => {
            const seed = parseRgb(hex);
            return seed
                ? rgbToHex(ensureContrast(rgbToOklch(seed), terminalBgRgb,
                    3.0, isLight))
                : hex;
        })
        : [];

    const tokens: PaletteFields = {
        ...ref,
        ...base,
        mode: polarity,
        bg: rgbToHex(bgRgb),
        panel: rgbToHex(panelRgb),
        border,
        text,
        muted,
        accent: accentSolid,
        hover,
        active,
        up,
        down,
        primaryA: accentText,
        primaryB: accentSolid,
        primaryShadow: rgbToRgba(accentRgb, 0.26),
        scrollbar: rgbToRgba(ink, (isLight ? 0.24 : 0.26) * alphaScale),
        gridBg: rgbToHex(bgRgb),
        gridHeaderBg: rgbToHex(panelRgb),
        gridHeaderText: muted,
        gridText: text,
        gridMuted: muted,
        gridBorder: border,
        gridRowHover: hover,
        gridStriped,
        gridLine,
        tickerBg: rgbToHex(panelRgb),
        tickerText: text,
        tickerMuted: muted,
        tickerBorder: border,
        tickerHover: hover,
        chartBg: rgbToHex(bgRgb),
        chartText: text,
        chartGrid,
        chartBorder: border,
        chartUp: up,
        chartDown: down,
        chartSeparator: separator,
        uiClickBg: clickBg,
        uiActiveBg: active,
        uiMutedBg: mutedBg,
        uiActiveColor: accentText,
        terminalBg: rgbToHex(terminalBgRgb),
        terminalFg: text,
        terminalCursor: accentSolid,
        terminalCursorAccent: accentInk,
        terminalSelection: rgbToRgba(accentRgb, 0.28),
        terminalAnsi,
    } as PaletteFields;

    const cssVars: Record<string, string> = {
        // 只有覆盖生效时才写的额外变量（预设默认 = 不写 ✓）
        '--desk-panel-2': rgbToHex(cardRgb),
        '--desk-surface-2': rgbToHex(raisedRgb),
        '--desk-text-2': muted,
        '--desk-text-3': text3,
        '--desk-line-2': line2,
        '--desk-warn': rgbToHex(warnRgb),
        '--desk-accent-ink': accentInk,
        '--desk-accent-wash': accentWash,
        '--desk-chart-grid': chartGrid,
        '--desk-grid-line': gridLine,
        '--desk-grid-striped': gridStriped,
        '--desk-chart-separator': separator,
        // ★ 编辑器（CodeMirror）的选区 / 搜索高亮：desk.css 里有 `!important`
        //   写死的蓝色 / 琥珀色 → 只有覆盖生效时这几个变量才有值 ✓
        '--desk-editor-selection': rgbToRgba(accentRgb, isLight ? 0.30 : 0.45),
        '--desk-editor-selection-strong':
            rgbToRgba(accentRgb, isLight ? 0.36 : 0.55),
        '--desk-editor-match': rgbToRgba(warnRgb, isLight ? 0.22 : 0.20),
    };

    return { tokens: tokens as unknown as T, cssVars, polarity };
}
