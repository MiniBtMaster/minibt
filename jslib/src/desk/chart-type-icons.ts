/**
 * 图表类型图标（18px，Talyx 线稿风格）
 *
 * 每个图表类型两套：light（浅色 / Solarized 暖色主题）与 dark（深色主题）。
 * 使用显式描边 / 填充颜色，保证在不同主题的工具栏和菜单里都清晰可辨。
 */
import { hasThemeOverride, themeMode, themeTokens } from './theme';

export type ChartTypeIconMode = 'light' | 'dark';

export const CHART_TYPE_ICON_KINDS = [
    'bar', 'candle', 'hollow', 'black-gold', 'volume-candle',
    'line', 'line-markers', 'step-line', 'area', 'hlc-area',
    'baseline', 'columns', 'high-low', 'heikin-ashi',
    'renko', 'kagi', 'pnf', 'line-break', 'range', 'footprint',
] as const;

interface IconPalette {
    stroke: string;
    muted: string;
    up: string;
    down: string;
    accent: string;
    fill: string;
    gold: string;
}

const LIGHT_PALETTE: IconPalette = {
    stroke: '#263241', muted: '#66758a', up: '#d93b3b',
    down: '#1f9d55', accent: '#1a73e8', fill: '#3b4a5e',
    gold: '#b8860b',
};

const DARK_PALETTE: IconPalette = {
    stroke: '#e5e9f0', muted: '#8b98aa', up: '#ff6b6b',
    down: '#2dd4a7', accent: '#6ea8ff', fill: '#c7d0dd',
    gold: '#f5c542',
};

type IconPainter = (p: IconPalette) => string;

const ICONS: Record<string, IconPainter> = {
    bar: (p) => `
        <path stroke="${p.stroke}" d="M5 3v12M5 6H3.8M5 12h1.2M9 4v10M9 7H7.6M9 11h1.6M13 2v14M13 5h-1.4M13 11h1.5"/>`,
    candle: (p) => `
        <path stroke="${p.muted}" d="M5.5 2v2.5M5.5 12v2.5M12.5 3v2M12.5 12.5v2"/>
        <rect x="3.7" y="4.5" width="3.6" height="7.5" rx=".4" fill="${p.up}" stroke="${p.up}"/>
        <rect x="10.7" y="5" width="3.6" height="7.5" rx=".4" fill="none" stroke="${p.down}"/>`,
    hollow: (p) => `
        <path stroke="${p.muted}" d="M5.5 2v2.5M5.5 12v2.5M12.5 3v2M12.5 12.5v2"/>
        <rect x="3.7" y="4.5" width="3.6" height="7.5" rx=".4" fill="none" stroke="${p.up}"/>
        <rect x="10.7" y="5" width="3.6" height="7.5" rx=".4" fill="none" stroke="${p.down}"/>`,
    'black-gold': (p) => `
        <path stroke="${p.gold}" d="M5.5 2v2.5M5.5 12v2.5M12.5 3v2M12.5 12.5v2"/>
        <rect x="3.7" y="4.5" width="3.6" height="7.5" rx=".4" fill="${p.gold}" stroke="${p.gold}"/>
        <rect x="10.7" y="5" width="3.6" height="7.5" rx=".4" fill="none" stroke="${p.gold}"/>
        <path stroke="${p.gold}" stroke-width="1" d="M2.5 15.5h13"/>`,
    'volume-candle': (p) => `
        <path stroke="${p.muted}" d="M4.5 3v3M4.5 12v2.5M9 2v2M9 12.5v3M13.5 4v2.5M13.5 13v2"/>
        <rect x="3" y="6" width="3" height="6" rx=".4" fill="${p.up}" fill-opacity=".45" stroke="${p.up}"/>
        <rect x="7.5" y="4" width="3" height="8.5" rx=".4" fill="${p.up}" stroke="${p.up}"/>
        <rect x="12" y="6.5" width="3" height="6.5" rx=".4" fill="${p.down}" fill-opacity=".35" stroke="${p.down}"/>`,
    line: (p) => `
        <polyline points="2,13.5 6,8 9.5,11 16,4" fill="none" stroke="${p.accent}" stroke-width="1.8"/>`,
    'line-markers': (p) => `
        <polyline points="2,13.5 6,8 9.5,11 16,4" fill="none" stroke="${p.accent}" stroke-width="1.6"/>
        <circle cx="6" cy="8" r="1.6" fill="${p.fill}" stroke="${p.accent}" stroke-width="1"/>
        <circle cx="9.5" cy="11" r="1.6" fill="${p.fill}" stroke="${p.accent}" stroke-width="1"/>`,
    'step-line': (p) => `
        <polyline points="2,13.5 5.5,13.5 5.5,8 9.5,8 9.5,11 13,11 13,4 16,4"
            fill="none" stroke="${p.accent}" stroke-width="1.7"/>`,
    area: (p) => `
        <path d="M2 13.5 6 8l3.5 3L16 4v9.5H2z" fill="${p.accent}" fill-opacity=".28" stroke="none"/>
        <polyline points="2,13.5 6,8 9.5,11 16,4" fill="none" stroke="${p.accent}" stroke-width="1.8"/>`,
    'hlc-area': (p) => `
        <polyline points="2,9.5 6,4.5 10,7.5 16,2.5" fill="none" stroke="${p.up}" stroke-width="1.2"/>
        <polyline points="2,14.5 6,11 10,13.5 16,8" fill="none" stroke="${p.down}" stroke-width="1.2"/>
        <path d="M2 9.5 6 4.5l4 3 6-5v5.5l-6 5.5-4-2.5-4 4z" fill="${p.accent}" fill-opacity=".25" stroke="none"/>
        <polyline points="2,12 6,8 10,10.5 16,5.5" fill="none" stroke="${p.accent}" stroke-width="1.5"/>`,
    baseline: (p) => `
        <path stroke="${p.muted}" stroke-dasharray="1.5 2" d="M2 9h14"/>
        <polyline points="2,12 6,5.5 10,10.5 16,4" fill="none" stroke="${p.accent}" stroke-width="1.7"/>
        <circle cx="6" cy="5.5" r="1.3" fill="${p.up}" stroke="${p.up}"/>
        <circle cx="13" cy="6.2" r="1.3" fill="${p.down}" stroke="${p.down}"/>`,
    columns: (p) => `
        <path stroke="${p.up}" stroke-width="2.4" d="M4.5 15V9.5"/>
        <path stroke="${p.accent}" stroke-width="2.4" d="M8.5 15V5.5"/>
        <path stroke="${p.down}" stroke-width="2.4" d="M12.5 15V8.5"/>
        <path stroke="${p.muted}" stroke-width="2.4" d="M15.5 15V4"/>`,
    'high-low': (p) => `
        <path stroke="${p.up}" stroke-width="2" d="M5 4v9"/>
        <path stroke="${p.down}" stroke-width="2" d="M9 6v8"/>
        <path stroke="${p.accent}" stroke-width="2" d="M13 3v7"/>`,
    'heikin-ashi': (p) => `
        <path stroke="${p.muted}" d="M5.5 2v2.5M5.5 12v2.5M12.5 3v2M12.5 12.5v2"/>
        <rect x="3.7" y="4.5" width="3.6" height="7.5" rx=".4" fill="none" stroke="${p.accent}"/>
        <rect x="10.7" y="5" width="3.6" height="7.5" rx=".4" fill="${p.accent}" stroke="${p.accent}"/>`,
    renko: (p) => `
        <rect x="2.2" y="11" width="4" height="4" rx=".3" fill="${p.down}" fill-opacity=".55" stroke="${p.down}"/>
        <rect x="6.9" y="7" width="4" height="4" rx=".3" fill="${p.up}" fill-opacity=".6" stroke="${p.up}"/>
        <rect x="11.6" y="3" width="4" height="4" rx=".3" fill="${p.up}" fill-opacity=".25" stroke="${p.up}"/>`,
    kagi: (p) => `
        <polyline points="3,15 3,7.5 7.2,7.5 7.2,11.2 11.2,11.2 11.2,3 15,3 15,9.5"
            fill="none" stroke="${p.stroke}" stroke-width="1.2"/>
        <path stroke="${p.up}" stroke-width="2" d="M3 15V7.5M11.2 11.2V3h3.8"/>
        <path stroke="${p.down}" stroke-width="1.2" d="M7.2 7.5v3.7M15 3v6.5"/>`,
    pnf: (p) => `
        <path stroke="${p.up}" fill="none" d="m2.7 4 3.4 3.4M6.1 4 2.7 7.4M2.7 9.2l3.4 3.4M6.1 9.2 2.7 12.6"/>
        <circle cx="12.2" cy="5.6" r="2.1" fill="none" stroke="${p.down}"/>
        <circle cx="12.2" cy="11.2" r="2.1" fill="none" stroke="${p.down}"/>`,
    'line-break': (p) => `
        <rect x="2.2" y="9" width="3" height="6" rx=".3" fill="${p.down}" fill-opacity=".35" stroke="${p.down}"/>
        <rect x="6.2" y="5.2" width="3" height="6" rx=".3" fill="${p.up}" fill-opacity=".35" stroke="${p.up}"/>
        <rect x="10.2" y="2.8" width="3" height="4.4" rx=".3" fill="${p.accent}" stroke="${p.accent}"/>
        <rect x="14.2" y="6.2" width="2.2" height="5" rx=".3" fill="none" stroke="${p.up}"/>`,
    range: (p) => `
        <path stroke="${p.muted}" d="M5 3v2M5 12.5v2M12.5 2.5v2M12.5 13v2"/>
        <rect x="3.4" y="5" width="3.2" height="7.5" rx=".3" fill="${p.up}" fill-opacity=".35" stroke="${p.up}"/>
        <rect x="10.9" y="4.5" width="3.2" height="8.5" rx=".3" fill="${p.down}" fill-opacity=".35" stroke="${p.down}"/>`,
    footprint: (p) => `
        <path stroke="${p.muted}" d="M3.2 3v12"/>
        <rect x="2.5" y="5.2" width="1.5" height="7.6" fill="${p.accent}" stroke="none"/>
        <path stroke="${p.up}" stroke-width="1.5" d="M6.2 5h8.4M6.2 8h5.6"/>
        <path stroke="${p.down}" stroke-width="1.5" d="M6.2 11h9.2M6.2 14h4.6"/>`,
};

function wrapSvg(content: string, size: number): string {
    return `<svg width="${size}" height="${size}" viewBox="0 0 18 18" `
        + `fill="none" stroke-linecap="round" stroke-linejoin="round" `
        + `stroke-width="1.35" aria-hidden="true">${content}</svg>`;
}

export function chartTypeIconMode(theme: unknown): ChartTypeIconMode {
    try {
        return themeMode(theme) === 'light' ? 'light' : 'dark';
    } catch {
        return 'dark';
    }
}

/** 自定义配色 → 图标调色板也跟着派生（涨跌 / 强调 / 文字都跟外壳一致 ✓） */
function iconPalette(theme: unknown): IconPalette {
    const mode = chartTypeIconMode(theme);
    const base = mode === 'light' ? LIGHT_PALETTE : DARK_PALETTE;
    if (!hasThemeOverride()) return base;
    const t = themeTokens(theme);
    return { ...base, stroke: t.text, muted: t.muted, up: t.up, down: t.down,
        accent: t.accent, fill: t.muted };
}

export function chartTypeIcon(kind: string, theme?: unknown, size = 18): string {
    const key = String(kind || 'candle');
    const painter = ICONS[key] || ICONS.candle;
    return wrapSvg(painter(iconPalette(theme)), size);
}

/** 一个类型的浅色 / 深色两套图标（菜单和工具栏都按应用主题选择）✓ */
export function chartTypeIconSet(kind: string): {
    light: string; dark: string;
} {
    const key = String(kind || 'candle');
    const painter = ICONS[key] || ICONS.candle;
    return {
        light: wrapSvg(painter(LIGHT_PALETTE), 18),
        dark: wrapSvg(painter(DARK_PALETTE), 18),
    };
}

/** 短周期标签：1m / 3m / 15m / 1h / 1D ✓ */
export function cycleShortLabel(cycle: number): string {
    const value = Math.max(1, Math.round(Number(cycle) || 60));
    if (value % 86400 === 0) return `${value / 86400}D`;
    if (value % 3600 === 0) return `${value / 3600}h`;
    if (value % 60 === 0) return `${value / 60}m`;
    return `${value}s`;
}

/** 菜单行尾「收藏 / 取消收藏」星标 ✓ */
export function chartFavoriteStarIcon(active = false, size = 14): string {
    return `<svg width="${size}" height="${size}" viewBox="0 0 24 24" `
        + `fill="${active ? 'currentColor' : 'none'}" stroke="currentColor" `
        + `stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" `
        + `aria-hidden="true"><path d="m12 2.8 2.8 5.7 6.3.9-4.6 4.5 `
        + `1.1 6.3L12 17.3l-5.6 2.9 1.1-6.3L2.9 9.4l6.3-.9z"/></svg>`;
}


export function cycleToolbarIcon(theme?: unknown, size = 18): string {
    const p = chartTypeIconMode(theme) === 'light'
        ? LIGHT_PALETTE : DARK_PALETTE;
    return wrapSvg(`
        <circle cx="9" cy="9" r="6.2" stroke="${p.stroke}"/>
        <path stroke="${p.accent}" d="M9 5.2V9l2.7 1.7"/>
        <path stroke="${p.muted}" stroke-width="1" d="M9 1.8v1.6M9 14.6v1.6M1.8 9h1.6M14.6 9h1.6"/>`, size);
}

export function cycleFavoriteIcon(cycle: number, theme?: unknown,
                                  active = false, size = 16): string {
    const p = chartTypeIconMode(theme) === 'light'
        ? LIGHT_PALETTE : DARK_PALETTE;
    const label = cycleShortLabel(cycle);
    const ring = active ? p.accent : p.muted;
    const ink = active ? p.accent : p.stroke;
    const fontSize = label.length > 2 ? 4.5 : 5.2;
    return wrapSvg(`
        <circle cx="9" cy="9" r="6.6" stroke="${ring}"${active
            ? ` fill="${p.accent}" fill-opacity=".14"` : ''}/>
        <text x="9" y="11.1" text-anchor="middle" font-family="Arial, sans-serif"
            font-size="${fontSize}" font-weight="700" fill="${ink}"
            stroke="none">${label}</text>`, size);
}
