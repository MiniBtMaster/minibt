/** 画线文字标签的主题自适应配色（浅色 / Solarized 暖色 / 深色）✓ */
export type DrawingThemeMode = 'dark' | 'light';

export interface DrawingLabelTheme {
    mode: DrawingThemeMode;
    bg: string;
    panel: string;
    border: string;
    text: string;
    muted: string;
    accent: string;
    /** 默认文字标签背景（半透明面板色）✓ */
    background: string;
}

export interface ResolvedLabelColors {
    mode: DrawingThemeMode;
    backgroundColor: string;
    textColor: string;
    borderColor: string;
    autoBackground: boolean;
    autoText: boolean;
    autoMutedText: boolean;
}

interface Rgb {
    r: number;
    g: number;
    b: number;
    a: number;
}

const DARK_FALLBACK: DrawingLabelTheme = {
    mode: 'dark', bg: '#0f1115', panel: '#161a20', border: '#262c36',
    text: '#d8d9db', muted: '#8b93a1', accent: '#2962ff',
    background: 'rgba(22,26,32,0.90)',
};

const LIGHT_FALLBACK: DrawingLabelTheme = {
    mode: 'light', bg: '#f6f7f9', panel: '#ffffff', border: '#e3e6ea',
    text: '#1f2329', muted: '#6b7280', accent: '#1a73e8',
    background: 'rgba(255,255,255,0.94)',
};

const SOLARIZED_FALLBACK: DrawingLabelTheme = {
    mode: 'light', bg: '#fdf6e3', panel: '#fffaf0', border: '#e6dfcb',
    text: '#3b3a32', muted: '#7a7461', accent: '#268bd2',
    background: 'rgba(255,250,240,0.94)',
};

let themeOverride: DrawingLabelTheme | null = null;
let cachedKey = '';
let cachedTheme: DrawingLabelTheme | null = null;

function clampAlpha(value: unknown, fallback = 1): number {
    const n = Number(value);
    if (!Number.isFinite(n)) return fallback;
    return Math.max(0, Math.min(1, n));
}

export function parseColorRgb(value: unknown): Rgb | null {
    const text = String(value ?? '').trim().toLowerCase();
    if (!text) return null;
    if (text === 'white') return { r: 255, g: 255, b: 255, a: 1 };
    if (text === 'black') return { r: 0, g: 0, b: 0, a: 1 };
    if (text === 'transparent') return { r: 0, g: 0, b: 0, a: 0 };
    let m = /^#([0-9a-f]{3})$/.exec(text);
    if (m) {
        const raw = m[1];
        return {
            r: parseInt(raw[0] + raw[0], 16),
            g: parseInt(raw[1] + raw[1], 16),
            b: parseInt(raw[2] + raw[2], 16), a: 1,
        };
    }
    m = /^#([0-9a-f]{6})$/.exec(text);
    if (m) {
        const raw = m[1];
        return {
            r: parseInt(raw.slice(0, 2), 16),
            g: parseInt(raw.slice(2, 4), 16),
            b: parseInt(raw.slice(4, 6), 16), a: 1,
        };
    }
    m = /^#([0-9a-f]{8})$/.exec(text);
    if (m) {
        const raw = m[1];
        return {
            r: parseInt(raw.slice(0, 2), 16),
            g: parseInt(raw.slice(2, 4), 16),
            b: parseInt(raw.slice(4, 6), 16),
            a: parseInt(raw.slice(6, 8), 16) / 255,
        };
    }
    m = /^rgba?\(\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)(?:\s*,\s*([\d.]+))?\s*\)$/
        .exec(text);
    if (m) {
        return {
            r: Math.max(0, Math.min(255, Number(m[1]))),
            g: Math.max(0, Math.min(255, Number(m[2]))),
            b: Math.max(0, Math.min(255, Number(m[3]))),
            a: m[4] === undefined ? 1 : clampAlpha(m[4]),
        };
    }
    return null;
}

export function colorLuminance(value: unknown): number | null {
    const rgb = parseColorRgb(value);
    if (!rgb) return null;
    const linear = [rgb.r, rgb.g, rgb.b].map((part) => {
        const n = part / 255;
        return n <= 0.03928 ? n / 12.92
            : Math.pow((n + 0.055) / 1.055, 2.4);
    });
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2];
}

export function colorToRgba(value: unknown, alpha: number,
                            fallback = '#161a20'): string {
    const rgb = parseColorRgb(value) || parseColorRgb(fallback)
        || { r: 22, g: 26, b: 32, a: 1 };
    const a = clampAlpha(alpha, rgb.a);
    return `rgba(${Math.round(rgb.r)},${Math.round(rgb.g)},`
        + `${Math.round(rgb.b)},${Number(a.toFixed(2))})`;
}

function canonicalColor(value: unknown): string {
    const text = String(value ?? '').trim().toLowerCase()
        .replace(/\s+/g, '');
    const m = /^rgba?\(([^)]+)\)$/.exec(text);
    if (m) {
        const parts = m[1].split(',');
        if (parts.length === 4) {
            let alpha = parts[3];
            if (alpha.startsWith('.')) alpha = '0' + alpha;
            return `rgba(${parts[0]},${parts[1]},${parts[2]},${alpha})`;
        }
        return `rgba(${parts[0]},${parts[1]},${parts[2]},1)`;
    }
    if (/^#[0-9a-f]{3}$/.test(text)) {
        return '#' + text.slice(1).split('').map((c) => c + c).join('');
    }
    return text;
}

const AUTO_BACKGROUNDS = new Set([
    'rgba(20,24,31,0.85)', 'rgba(20,24,31,0.88)',
    'rgba(20,24,31,0.78)', 'rgba(20,24,31,0.92)',
    'rgba(20,24,31,0.82)',
    'rgba(38,42,52,0.95)', 'rgba(38,42,52,0.92)',
    'rgba(15,20,27,0.92)', 'rgba(22,26,32,0.85)',
    'rgba(22,26,32,0.9)', 'rgba(22,26,32,0.90)',
    '#14181f', '#161a20', '#1a1f27', '#222833', '#0f1115',
]);

const AUTO_LIGHT_TEXTS = new Set([
    '#f0f2f5', '#ffffff', '#d8d9db', '#dfe5ee', '#eceff4',
    '#e5e9f0', '#f5f5f5', '#f7f9fc', 'rgba(255,255,255,1)',
]);

const AUTO_MUTED_TEXTS = new Set([
    '#9598a1', '#8b93a1', '#6b7280', '#95a1b3', '#a7b0bf',
    '#8794a6', '#7a7461',
]);

export function isAutoLabelBackground(value: unknown): boolean {
    if (value === undefined || value === null || value === '') return true;
    const text = String(value).trim().toLowerCase();
    if (text === 'auto') return true;
    return AUTO_BACKGROUNDS.has(canonicalColor(value));
}

export function isAutoLabelTextColor(value: unknown): boolean {
    if (value === undefined || value === null || value === '') return true;
    const text = String(value).trim().toLowerCase();
    if (text === 'auto') return true;
    return AUTO_LIGHT_TEXTS.has(canonicalColor(value));
}

export function isLegacyMutedTextColor(value: unknown): boolean {
    return AUTO_MUTED_TEXTS.has(canonicalColor(value));
}

function normalizeTheme(raw: Partial<DrawingLabelTheme>,
                        fallback: DrawingLabelTheme): DrawingLabelTheme {
    const mode = raw.mode === 'light' ? 'light' : (raw.mode === 'dark'
        ? 'dark' : fallback.mode);
    const panel = String(raw.panel || fallback.panel).trim();
    const bg = String(raw.bg || fallback.bg).trim();
    const text = String(raw.text || (mode === 'light' ? '#1f2329'
        : '#dfe5ee')).trim();
    const muted = String(raw.muted || fallback.muted).trim();
    const border = String(raw.border || fallback.border).trim();
    const accent = String(raw.accent || fallback.accent).trim();
    return {
        mode, bg, panel, border, text, muted, accent,
        background: raw.background
            || colorToRgba(panel, mode === 'light' ? 0.94 : 0.90, panel),
    };
}

export function readDrawingLabelTheme(): DrawingLabelTheme {
    if (themeOverride) return { ...themeOverride };
    try {
        if (typeof document === 'undefined') return { ...DARK_FALLBACK };
        const root = document.documentElement;
        const body = document.body;
        const key = `${body?.getAttribute?.('data-desk-theme') || ''}|`
            + `${root?.getAttribute?.('data-desk-theme') || ''}|`
            + `${String(body?.className || '')}|${String(root?.className || '')}`;
        if (cachedTheme && key === cachedKey) return { ...cachedTheme };
        let style: CSSStyleDeclaration | null = null;
        try {
            const host = body || root;
            if (host && typeof window !== 'undefined'
                    && typeof window.getComputedStyle === 'function') {
                style = window.getComputedStyle(host as Element);
            }
        } catch { style = null; }
        const prop = (name: string): string => {
            try {
                return String(style?.getPropertyValue?.(name) || '').trim();
            } catch { return ''; }
        };
        const reading = (body?.getAttribute?.('data-desk-theme')
            || root?.getAttribute?.('data-desk-theme') || '').toLowerCase();
        const classLight = /theme-light/.test(String(root?.className || ''))
            || /theme-light/.test(String(body?.className || ''));
        let fallback = DARK_FALLBACK;
        if (reading === 'solarized-light') fallback = SOLARIZED_FALLBACK;
        else if (reading === 'light' || classLight) fallback = LIGHT_FALLBACK;
        const panel = prop('--desk-panel') || fallback.panel;
        const text = prop('--desk-text') || fallback.text;
        const bg = prop('--desk-bg') || fallback.bg;
        const border = prop('--desk-border') || fallback.border;
        const muted = prop('--desk-muted') || fallback.muted;
        const accent = prop('--desk-accent') || fallback.accent;
        let mode: DrawingThemeMode = fallback.mode;
        if (reading === 'light' || reading === 'solarized-light'
                || classLight) {
            mode = 'light';
        } else if (reading) {
            mode = 'dark';
        } else {
            const lum = colorLuminance(panel);
            if (lum !== null) mode = lum > 0.62 ? 'light' : 'dark';
        }
        const resolved = normalizeTheme({
            mode, bg, panel, border, text, muted, accent,
        }, fallback);
        cachedKey = key;
        cachedTheme = resolved;
        return { ...resolved };
    } catch {
        return { ...DARK_FALLBACK };
    }
}

/** 测试 / 特殊嵌入用：强制主题（传 null 恢复自动读取）✓ */
export function setDrawingThemeOverride(theme: DrawingLabelTheme | null): void {
    themeOverride = theme ? { ...theme } : null;
}

export function resetDrawingThemeCache(): void {
    cachedKey = '';
    cachedTheme = null;
}

export function ensureReadableTextColor(
    textColor: unknown, backgroundColor: unknown, theme: DrawingLabelTheme,
): string {
    const bgLum = colorLuminance(backgroundColor);
    const fgLum = colorLuminance(textColor);
    const raw = String(textColor ?? '').trim() || theme.text;
    if (bgLum !== null && fgLum !== null) {
        if (bgLum > 0.62 && fgLum > 0.78) {
            return theme.mode === 'light' ? theme.text : '#1f2329';
        }
        if (bgLum < 0.35 && fgLum < 0.28) {
            return theme.mode === 'dark' ? theme.text : '#f7f9fc';
        }
    }
    return raw;
}

/** 解析标签背景 / 文字颜色：自动继承当前主题，并保证浅底不配白字 ✓ */
export function resolveLabelColors(
    options: Record<string, any> | null | undefined,
    fallback?: { background?: string; textColor?: string },
): ResolvedLabelColors {
    const opts = options || {};
    const theme = readDrawingLabelTheme();
    const rawBg = opts.backgroundColor ?? opts.labelBackgroundColor
        ?? fallback?.background ?? '';
    const autoBackground = isAutoLabelBackground(rawBg);
    let backgroundColor = autoBackground ? theme.background : String(rawBg);
    const rawText = opts.textColor ?? opts.labelTextColor
        ?? opts.labelColor ?? fallback?.textColor ?? '';
    const autoMutedText = !isAutoLabelTextColor(rawText)
        && isLegacyMutedTextColor(rawText);
    const autoText = isAutoLabelTextColor(rawText);
    let textColor: string;
    if (autoText) {
        textColor = autoBackground ? theme.text
            : (String(rawText ?? '').trim() || '#f0f2f5');
    } else if (autoMutedText) {
        textColor = theme.muted;
    } else {
        textColor = String(rawText);
    }
    textColor = ensureReadableTextColor(textColor, backgroundColor, theme);
    const borderColor = autoBackground ? theme.border
        : colorToRgba(theme.border, 0.9);
    return {
        mode: theme.mode, backgroundColor, textColor, borderColor,
        autoBackground, autoText, autoMutedText,
    };
}

export function resolveContrastText(
    explicit: unknown, backgroundColor: string,
    fallback = '#f0f2f5',
): string {
    const theme = readDrawingLabelTheme();
    const color = String(explicit ?? '').trim() || fallback;
    return ensureReadableTextColor(color, backgroundColor, theme);
}
