/** Fib / Gann 级别设置通用模型与解析（Talyx OverlaySettings 风格 ✓） */
import { LineStyle } from 'lightweight-charts';

export interface LevelStyle {
    value: number;
    visible?: boolean;
    color?: string;
    text?: string;
    lineWidth?: number;
    lineStyle?: LineStyle;
}

export interface LevelDrawingOptions {
    levelStyles?: LevelStyle[];
    reverse?: boolean;
    extendLeft?: boolean;
    extendRight?: boolean;
    logLevels?: boolean;
    showBackground?: boolean;
    showLevels?: boolean;
    showLabels?: boolean;
    showPrices?: boolean;
    showTrendLine?: boolean;
    fillBackground?: boolean;
    labelFormat?: 'ratio' | 'percent';
    labelPosition?: 'left' | 'center' | 'right';
    labelAlignment?: 'top' | 'bottom';
    trendLineColor?: string;
    trendLineWidth?: number;
    trendLineStyle?: LineStyle;
}

export const LINE_STYLE_OPTIONS: Array<{ value: string; label: string }> = [
    { value: 'solid', label: '实线' },
    { value: 'dotted', label: '点线' },
    { value: 'dashed', label: '虚线' },
    { value: 'large_dashed', label: '长虚线' },
    { value: 'sparse_dotted', label: '稀疏点线' },
];

export function parseLineStyle(value: unknown): LineStyle | undefined {
    if (value === undefined || value === null || value === '') return undefined;
    const text = String(value).trim().toLowerCase();
    const map: Record<string, LineStyle> = {
        solid: LineStyle.Solid,
        dotted: LineStyle.Dotted,
        dashed: LineStyle.Dashed,
        large_dashed: LineStyle.LargeDashed,
        largedashed: LineStyle.LargeDashed,
        sparse_dotted: LineStyle.SparseDotted,
        sparsedotted: LineStyle.SparseDotted,
    };
    if (text in map) return map[text];
    const numeric = Number(text);
    if (Number.isFinite(numeric)) {
        return Math.max(0, Math.min(4, Math.round(numeric))) as LineStyle;
    }
    return undefined;
}

/** `ratio=color|style|width|text|on/off`（多项用 `;` / 换行分隔）✓ */
export function parseLevelStyles(text: unknown): LevelStyle[] {
    const raw = String(text ?? '').trim();
    if (!raw) return [];
    const out: LevelStyle[] = [];
    for (const line of raw.split(/[;\n]+/)) {
        const part = line.trim();
        if (!part) continue;
        const eq = part.indexOf('=');
        if (eq <= 0) continue;
        const ratio = Number(part.slice(0, eq).trim());
        if (!Number.isFinite(ratio)) continue;
        const fields = part.slice(eq + 1).split('|').map((item) => item.trim());
        const style: LevelStyle = { value: ratio };
        const [color, lineStyle, width, customText, visible] = fields;
        if (color) style.color = color;
        const ls = parseLineStyle(lineStyle);
        if (ls !== undefined) style.lineStyle = ls;
        const lineWidth = Number(width);
        if (Number.isFinite(lineWidth) && lineWidth > 0) {
            style.lineWidth = Math.max(0.5, Math.min(12, lineWidth));
        }
        if (customText) style.text = customText;
        const flag = String(visible || '').trim().toLowerCase();
        if (['off', 'false', '0', 'hide', 'hidden', '隐藏', 'no']
            .includes(flag)) {
            style.visible = false;
        } else if (flag) {
            style.visible = true;
        }
        out.push(style);
    }
    return out;
}

export function serializeLevelStyles(styles: unknown): string {
    if (!Array.isArray(styles)) return '';
    return (styles as LevelStyle[])
        .filter((item) => item && Number.isFinite(Number(item.value)))
        .map((item) => {
            const ls = item.lineStyle === undefined ? ''
                : (Object.entries({
                    solid: LineStyle.Solid, dotted: LineStyle.Dotted,
                    dashed: LineStyle.Dashed,
                    large_dashed: LineStyle.LargeDashed,
                    sparse_dotted: LineStyle.SparseDotted,
                }).find(([, value]) => Number(value) === Number(item.lineStyle))?.[0]
                    || String(item.lineStyle));
            return `${item.value}=${item.color || ''}|${ls || ''}`
                + `|${item.lineWidth ?? ''}|${item.text || ''}`
                + `|${item.visible === false ? 'off' : 'on'}`;
        })
        .join('; ');
}

export function levelStyleFor(
    options: { levelStyles?: LevelStyle[] } | null | undefined,
    ratio: number,
): LevelStyle | undefined {
    const list = options?.levelStyles;
    if (!Array.isArray(list)) return undefined;
    return list.find((item) =>
        Math.abs(Number(item?.value) - Number(ratio)) < 1e-6);
}

/** Fib 级别价格 / 反向 / 对数插值（p1 → p2 按 ratio）✓ */
export function levelPrice(
    price1: number,
    price2: number,
    ratio: number,
    options?: { reverse?: boolean; logLevels?: boolean } | null,
): number {
    const r = Number(options?.reverse) ? 1 - Number(ratio) : Number(ratio);
    if (options?.logLevels && price1 > 0 && price2 > 0) {
        return Math.exp(Math.log(price1) * (1 - r) + Math.log(price2) * r);
    }
    return price1 + (price2 - price1) * r;
}

/** 级别标签文本（比例/百分比 + 价格 + 自定义文字）✓ */
export function levelLabel(
    ratio: number,
    price: number,
    options: {
        labelFormat?: 'ratio' | 'percent';
        showLevels?: boolean;
        showPrices?: boolean;
        levelStyles?: LevelStyle[];
    },
    fallback?: string,
): string {
    const style = levelStyleFor(options, ratio);
    const head = style?.text || fallback || '';
    const parts: string[] = [];
    if (head) parts.push(head);
    if (options.showLevels !== false) {
        parts.push(options.labelFormat === 'ratio'
            ? String(Number(Number(ratio).toFixed(6)))
            : `${(Number(ratio) * 100).toFixed(1)}%`);
    }
    if (options.showPrices !== false) {
        const abs = Math.abs(price);
        const text = abs >= 1000 ? price.toFixed(2)
            : price.toPrecision(8).replace(/\.?0+$/, '');
        parts.push(`(${text})`);
    }
    return parts.join(' ').trim();
}

/** Item 6：最近级别线 index（像素容差内）✓ */
export function nearestLevelIndex(
    levels: readonly number[],
    yOf: (ratio: number) => number,
    pointerY: number,
    tolerance = 7,
): number | null {
    const sorted = [...levels].sort((a, b) => a - b);
    let bestIndex: number | null = null;
    let bestGap = tolerance;
    sorted.forEach((ratio, index) => {
        const y = yOf(ratio);
        if (!Number.isFinite(y)) return;
        const gap = Math.abs(y - pointerY);
        if (gap <= bestGap) { bestGap = gap; bestIndex = index; }
    });
    return bestIndex;
}

/** Item 6：替换 levels 中某级别数值，同时更新 levelStyles 对应项 ✓ */
export function updateConfigurableLevel(
    options: { levels?: number[]; levelStyles?: LevelStyle[] },
    oldRatio: number,
    newRatio: number,
    listKey: 'levels' | 'ratios' = 'levels',
): Record<string, any> {
    const raw = Number(newRatio);
    if (!Number.isFinite(raw)) return {};
    const clean = Math.max(-16, Math.min(16, Math.round(raw * 1e6) / 1e6));
    const current = Array.isArray((options as any)[listKey])
        ? (options as any)[listKey] as number[] : [];
    const next = current.map((value) =>
        Math.abs(Number(value) - Number(oldRatio)) < 1e-9
            ? clean : Number(value));
    const patch: Record<string, any> = { [listKey]: next };
    if (Array.isArray(options.levelStyles) && options.levelStyles.length) {
        patch.levelStyles = options.levelStyles.map((style) => ({
            ...style,
            value: Math.abs(Number(style.value) - Number(oldRatio)) < 1e-9
                ? clean : Number(style.value),
        }));
    }
    return patch;
}
