import { LineStyle } from "lightweight-charts";
import type { DrawingVisibility } from './visibility';


export interface DrawingOptions {
    lineColor: string;
    lineStyle: LineStyle
    width: number;
    /** Optional label text (shown in-pane and/or on the price axis). */
    text?: string;
    /** Draw `text` inside the pane, pinned to the left edge of the visible range. */
    labelVisible?: boolean;
    /** Draw `text` on the price (Y) axis. */
    axisLabelVisible?: boolean;
    /** Background of the in-pane label (falls back to `lineColor`). */
    labelBackgroundColor?: string;
    /** Text color of the in-pane label (falls back to white). */
    labelTextColor?: string;
    /** Font of the in-pane label (falls back to `12px sans-serif`). */
    labelFont?: string;
    /** P5：可配置读数 / 箭头 / 标签 / 统计位置（Measure / Range 类共用）✓ */
    showPriceRange?: boolean;
    showPercentChange?: boolean;
    showBarsRange?: boolean;
    showDateTimeRange?: boolean;
    showAngle?: boolean;
    showDistance?: boolean;
    startEnd?: 'normal' | 'arrow';
    endEnd?: 'normal' | 'arrow';
    showMiddlePoint?: boolean;
    showPriceLabels?: boolean;
    statsPosition?: 'left' | 'center' | 'right';
    textPosition?: 'left' | 'center' | 'right';
    showAlwaysStats?: boolean;
    textColor?: string;
    backgroundColor?: string;
    fontSize?: number;
    /** P8：按周期 / 单位区间的可见性（隐藏时保留数据）✓ */
    visibility?: DrawingVisibility;
    /** P9：填充透明度（覆盖 fillColor 自带 alpha）✓ */
    fillOpacity?: number;
    /** B8 对象树自定义名称 / 单条隐藏 ✓ */
    name?: string;
    hidden?: boolean;
    group?: string;
    /** Item 3：中轴线 / 文字位置与垂直对齐 ✓ */
    showMiddleLine?: boolean;
    middleLineColor?: string;
    middleLineWidth?: number;
    middleLineStyle?: LineStyle;
    textVerticalAlignment?: 'top' | 'middle' | 'bottom';
}

export const defaultOptions: DrawingOptions = {
    lineColor: '#1E80F0',
    lineStyle: LineStyle.Solid,
    width: 4,
    axisLabelVisible: true,
    labelVisible: false,
};

/** 新画线默认样式（用户在样式条里「设为默认」后生效，下次新画线使用）✓ */
const DRAWING_DEFAULTS_KEY = 'minibt.desk.chart.drawingDefaults';

export interface DrawingStyleDefaults {
    lineColor: string;
    lineStyle: LineStyle;
    width: number;
    /** O10 全局默认线条透明度 / 填充透明度（0.05..1）✓ */
    opacity?: number;
    fillOpacity?: number;
}

let defaultLineOpacity = 1;
let defaultFillOpacity = 1;

function clampDefaultOpacity(value: unknown): number | null {
    const number = Number(value);
    if (!Number.isFinite(number)) return null;
    return Math.max(0.05, Math.min(1, Math.round(number * 100) / 100));
}

/** 规范化外部保存的默认样式（非法字段回退默认值）✓ */
export function normalizeDrawingDefaults(
    raw: unknown,
): DrawingStyleDefaults {
    const fallback: DrawingStyleDefaults = {
        lineColor: '#1E80F0',
        lineStyle: LineStyle.Solid,
        width: 4,
    };
    const data = raw && typeof raw === 'object'
        ? raw as Partial<Record<keyof DrawingStyleDefaults, unknown>>
        : {};
    const color = String(data.lineColor || '').trim();
    const lineColor = /^#[0-9a-f]{6}$/i.test(color) ? color : fallback.lineColor;
    const style = Number(data.lineStyle);
    const lineStyle = Number.isFinite(style)
        ? Math.max(0, Math.min(4, Math.round(style))) as LineStyle
        : fallback.lineStyle;
    const width = Number(data.width);
    const out: DrawingStyleDefaults = {
        lineColor,
        lineStyle,
        width: Number.isFinite(width)
            ? Math.max(1, Math.min(12, Math.round(width))) : fallback.width,
    };
    if (data.opacity !== undefined && data.opacity !== null) {
        const opacity = clampDefaultOpacity(data.opacity);
        if (opacity !== null) out.opacity = opacity;
    }
    if (data.fillOpacity !== undefined && data.fillOpacity !== null) {
        const fillOpacity = clampDefaultOpacity(data.fillOpacity);
        if (fillOpacity !== null) out.fillOpacity = fillOpacity;
    }
    return out;
}

export function getDrawingDefaults(): DrawingStyleDefaults {
    const out: DrawingStyleDefaults = {
        lineColor: defaultOptions.lineColor,
        lineStyle: defaultOptions.lineStyle,
        width: defaultOptions.width,
    };
    if (defaultLineOpacity !== 1) out.opacity = defaultLineOpacity;
    if (defaultFillOpacity !== 1) out.fillOpacity = defaultFillOpacity;
    return out;
}

export function saveDrawingDefaults(patch: Partial<DrawingStyleDefaults>): void {
    if (patch.lineColor) defaultOptions.lineColor = String(patch.lineColor);
    if (patch.lineStyle !== undefined && patch.lineStyle !== null) {
        defaultOptions.lineStyle = Number(patch.lineStyle) as LineStyle;
    }
    if (patch.width !== undefined && Number.isFinite(Number(patch.width))) {
        defaultOptions.width = Math.max(1, Math.min(12, Number(patch.width)));
    }
    defaultLineOpacity = (patch.opacity === undefined
        || patch.opacity === null)
        ? 1 : (clampDefaultOpacity(patch.opacity) ?? 1);
    defaultFillOpacity = (patch.fillOpacity === undefined
        || patch.fillOpacity === null)
        ? 1 : (clampDefaultOpacity(patch.fillOpacity) ?? 1);
    try {
        if (typeof window !== 'undefined' && window.localStorage) {
            window.localStorage.setItem(DRAWING_DEFAULTS_KEY,
                JSON.stringify(getDrawingDefaults()));
        }
    } catch { /* ignore */ }
}

export function loadDrawingDefaults(): void {
    try {
        if (typeof window === 'undefined' || !window.localStorage) return;
        const raw = window.localStorage.getItem(DRAWING_DEFAULTS_KEY);
        if (!raw) return;
        const data = JSON.parse(raw) as Partial<DrawingStyleDefaults>;
        if (data && typeof data === 'object') {
            if (data.lineColor) defaultOptions.lineColor = String(data.lineColor);
            if (data.lineStyle !== undefined && data.lineStyle !== null) {
                defaultOptions.lineStyle = Number(data.lineStyle) as LineStyle;
            }
            if (data.width !== undefined && Number.isFinite(Number(data.width))) {
                defaultOptions.width = Math.max(1, Math.min(12, Number(data.width)));
            }
            if (data.opacity !== undefined && data.opacity !== null) {
                const opacity = clampDefaultOpacity(data.opacity);
                defaultLineOpacity = opacity === null ? 1 : opacity;
            }
            if (data.fillOpacity !== undefined && data.fillOpacity !== null) {
                const fillOpacity = clampDefaultOpacity(data.fillOpacity);
                defaultFillOpacity = fillOpacity === null ? 1 : fillOpacity;
            }
        }
    } catch { /* ignore */ }
}

loadDrawingDefaults();

// ---------------------------------------------------------------------------
// P7：每工具默认样式 / 参数（Talyx display.drawingDefaults 风格 ✓）
// ---------------------------------------------------------------------------
const TOOL_DEFAULTS_KEY = 'minibt.desk.chart.drawingToolDefaults';
let toolDefaults: Record<string, Record<string, any>> = {};

function cloneMap(value: unknown): Record<string, Record<string, any>> {
    const out: Record<string, Record<string, any>> = {};
    if (!value || typeof value !== 'object') return out;
    for (const [type, raw] of Object.entries(value as Record<string, unknown>)) {
        if (!type || !raw || typeof raw !== 'object') continue;
        try {
            out[type] = JSON.parse(JSON.stringify(raw)) as Record<string, any>;
        } catch { /* ignore bad entry */ }
    }
    return out;
}

function persistToolDefaults(): void {
    try {
        if (typeof window !== 'undefined' && window.localStorage) {
            window.localStorage.setItem(TOOL_DEFAULTS_KEY,
                JSON.stringify(toolDefaults));
        }
    } catch { /* ignore */ }
}

export function loadToolDrawingDefaults(): void {
    try {
        if (typeof window === 'undefined' || !window.localStorage) return;
        const raw = window.localStorage.getItem(TOOL_DEFAULTS_KEY);
        if (!raw) return;
        toolDefaults = cloneMap(JSON.parse(raw));
    } catch { /* ignore */ }
}

export function getToolDrawingDefaults(type: string): Record<string, any> {
    const key = String(type || '');
    const value = toolDefaults[key];
    if (!value) return {};
    try { return JSON.parse(JSON.stringify(value)) as Record<string, any>; }
    catch { return { ...value }; }
}

export function getAllToolDrawingDefaults(): Record<string, Record<string, any>> {
    return cloneMap(toolDefaults);
}

export function replaceToolDrawingDefaults(
    value: unknown,
): Record<string, Record<string, any>> {
    toolDefaults = cloneMap(value);
    persistToolDefaults();
    return getAllToolDrawingDefaults();
}

export function clearToolDrawingDefaults(type?: string): void {
    if (type) delete toolDefaults[String(type)];
    else toolDefaults = {};
    persistToolDefaults();
}

/** 新建画线：全局默认样式兜底 + 该工具独立默认值覆盖 ✓ */
export function getDrawingDefaultsFor(
    type?: string,
): DrawingStyleDefaults & Record<string, any> {
    const global = getDrawingDefaults();
    const perTool = type ? getToolDrawingDefaults(type) : {};
    return { ...global, ...perTool };
}

/** 保存某工具默认值（合并，不删除未提及字段）✓ */
export function saveToolDrawingDefaults(
    type: string,
    patch: Record<string, any>,
): Record<string, Record<string, any>> {
    const key = String(type || '').trim();
    if (!key || !patch || typeof patch !== 'object') {
        return getAllToolDrawingDefaults();
    }
    let clean: Record<string, any>;
    try { clean = JSON.parse(JSON.stringify(patch)) as Record<string, any>; }
    catch { clean = { ...patch }; }
    delete clean.text;
    toolDefaults[key] = { ...(toolDefaults[key] || {}), ...clean };
    persistToolDefaults();
    return getAllToolDrawingDefaults();
}

loadToolDrawingDefaults();
