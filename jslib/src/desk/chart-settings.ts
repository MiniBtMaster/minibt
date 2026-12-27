/** 图表设置（K 线信息「⋯ → 设置」）——实时 / 本地各自一套 ✓ */
import { chartPalette, themeMode } from './theme';
import {
    CROSSHAIR_MODES, defaultChartView, normalizeChartView,
    type BackgroundShade, type ChartGroup, type CrosshairModeName,
} from './chart-view';
import {
    DEFAULT_COMPARE_CANDLE_STYLE, normalizeCompareCandleStyle,
    type CompareCandleStyle,
} from './compare-core';
import { defaultChartTimezone, normalizeChartTimezone } from './chart-timezone';

export interface ChartAxesSettings {
    autoScale: boolean;
    /** real-log：OHLC 实际取 ln 后再按普通坐标显示（含指标 / 策略）✓ */
    mode: 'normal' | 'log' | 'percent' | 'real-log';
    borderVisible: boolean;
    ticksVisible: boolean;
    entireTextOnly: boolean;
    /** 主图 Y 轴圆圈加号（价格操作）开关，默认开 ✓ */
    plusButton: boolean;
    /** 右侧价格轴顶部下拉按钮（普通 / 对数 / 百分比）显示开关 ✓ */
    axisDropdown: boolean;
    top: number;
    bottom: number;
}

export interface ChartLayoutSettings {
    /** 使用主题默认网格（勾选时忽略下面自定义值）✓ */
    gridDefault: boolean;
    gridVert: string;
    gridHorz: string;
    gridVertStyle: string;
    gridHorzStyle: string;
    gridVertOpacity: number;
    gridHorzOpacity: number;
    paneSeparator: string;
    top: number;
    bottom: number;
}

export interface ChartColorSettings {
    borderUp: string;
    borderDown: string;
    wickUp: string;
    wickDown: string;
    /** 使用 pylightcharts 默认蜡烛图样式（默认 true；勾选时忽略主体 / 边框 / 影线 / 透明度）✓ */
    useDefault: boolean;
    /** 主图蜡烛图透明度（0~1，默认 1；useDefault=false 时生效）✓ */
    opacity: number;
}

export interface ChartExtraSettings {
    axes: ChartAxesSettings;
    layout: ChartLayoutSettings;
    colors: ChartColorSettings;
}

export interface ChartSettingsSnapshot {
    extra: ChartExtraSettings;
    bodyUp: string;
    bodyDown: string;
    tickets: boolean;
    positionLine: boolean;
    orderLine: boolean;
    alertLines: boolean;
    events: boolean;
    taBadge: boolean;
    watermark: boolean;
    background: BackgroundShade;
    crosshair: CrosshairModeName;
    tooltip: boolean;
    snapIndicator: boolean;
    compareCandle: CompareCandleStyle;
    paneRatio: number;
    /** 图表显示时区（IANA 名；每张图独立，默认来自全局默认图表样式）✓ */
    timezone: string;
}

export interface ChartSettingsContext {
    values: ChartSettingsSnapshot;
    /** 主题感知的默认设置（模板「应用默认」/ 蜡烛图「恢复默认」用）✓ */
    defaults?: ChartSettingsSnapshot;
    /** 弹窗标题 / 说明（单图设置 / 全局默认样式共用 ✓） */
    title?: string;
    subtitle?: string;
    onExtra: (extra: ChartExtraSettings) => void;
    onBodyColors: (up: string, down: string) => void;
    onSetting: (key: string, value: unknown) => void;
    onBackground: (background: BackgroundShade) => void;
    onTickets: (on: boolean) => void;
    onPositionLine: (on: boolean) => void;
    onOrderLine: (on: boolean) => void;
    onAlertLines: (on: boolean) => void;
    onEvents: (on: boolean) => void;
    /** 显式批量操作（单图弹窗才显示；全局默认弹窗不显示）✓ */
    onApplyAll?: () => void;
    onSetDefault?: () => void;
}

export function defaultChartExtra(): ChartExtraSettings {
    return {
        axes: {
            autoScale: true, mode: 'normal', borderVisible: true,
            ticksVisible: false, entireTextOnly: false, plusButton: true,
            axisDropdown: true, top: 0.2, bottom: 0.1,
        },
        layout: {
            gridDefault: true, gridVert: '#2a2e39', gridHorz: '#2a2e39',
            gridVertStyle: 'solid', gridHorzStyle: 'solid',
            gridVertOpacity: 1, gridHorzOpacity: 1,
            paneSeparator: 'rgba(148,163,184,.45)', top: 0.2, bottom: 0.1,
        },
        colors: {
            borderUp: '', borderDown: '', wickUp: '', wickDown: '',
            useDefault: true, opacity: 1,
        },
    };
}

export function normalizeChartExtra(value: unknown): ChartExtraSettings {
    const base = defaultChartExtra();
    const raw = (value && typeof value === 'object' ? value : {}) as
        Record<string, unknown>;
    const axes = (raw.axes && typeof raw.axes === 'object' ? raw.axes : {}) as
        Record<string, unknown>;
    const layout = (raw.layout && typeof raw.layout === 'object'
        ? raw.layout : {}) as Record<string, unknown>;
    const colors = (raw.colors && typeof raw.colors === 'object'
        ? raw.colors : {}) as Record<string, unknown>;
    const mode = String(axes.mode || 'normal');
    const number = (value: unknown, fallback: number) => {
        const n = Number(value);
        return Number.isFinite(n) ? n : fallback;
    };
    return {
        axes: {
            autoScale: axes.autoScale !== false,
            mode: mode === 'log' || mode === 'percent'
                || mode === 'real-log' ? mode : 'normal',
            borderVisible: axes.borderVisible !== false,
            ticksVisible: axes.ticksVisible === true,
            entireTextOnly: axes.entireTextOnly === true,
            plusButton: axes.plusButton !== false,
            axisDropdown: axes.axisDropdown !== false,
            top: Math.max(0, Math.min(0.9, number(axes.top, base.axes.top))),
            bottom: Math.max(0, Math.min(0.9,
                number(axes.bottom, base.axes.bottom))),
        },
        layout: {
            gridDefault: layout.gridDefault !== false,
            gridVert: String(layout.gridVert || base.layout.gridVert),
            gridHorz: String(layout.gridHorz || base.layout.gridHorz),
            gridVertStyle: String(layout.gridVertStyle
                || base.layout.gridVertStyle),
            gridHorzStyle: String(layout.gridHorzStyle
                || base.layout.gridHorzStyle),
            gridVertOpacity: Math.max(0, Math.min(1,
                number(layout.gridVertOpacity, 1))),
            gridHorzOpacity: Math.max(0, Math.min(1,
                number(layout.gridHorzOpacity, 1))),
            paneSeparator: String(layout.paneSeparator
                || base.layout.paneSeparator),
            top: Math.max(0, Math.min(0.9,
                number(layout.top, base.layout.top))),
            bottom: Math.max(0, Math.min(0.9,
                number(layout.bottom, base.layout.bottom))),
        },
        colors: {
            borderUp: String(colors.borderUp || ''),
            borderDown: String(colors.borderDown || ''),
            wickUp: String(colors.wickUp || ''),
            wickDown: String(colors.wickDown || ''),
            useDefault: colors.useDefault !== false,
            opacity: Math.max(0, Math.min(1, number(colors.opacity, 1))),
        },
    };
}

export function defaultChartSettingsSnapshot(options?: {
    theme?: string;
    taBadge?: boolean;
}): ChartSettingsSnapshot {
    const theme = options?.theme || 'graphite';
    const pal = chartPalette(theme);
    void themeMode(theme);
    const view = defaultChartView();
    return {
        // ★ 默认修正：价格坐标 = 普通；背景类型 = 默认（none）✓
        extra: defaultChartExtra(),
        bodyUp: pal.up,
        bodyDown: pal.down,
        tickets: false,
        positionLine: true,
        orderLine: true,
        alertLines: true,
        events: true,
        taBadge: options?.taBadge === true,
        watermark: true,
        background: {...view.background, mode: 'none'},
        crosshair: 'normal',
        tooltip: false,
        snapIndicator: false,
        compareCandle: {...DEFAULT_COMPARE_CANDLE_STYLE},
        paneRatio: 3,
        timezone: defaultChartTimezone(),
    };
}

function normalizePaneRatioValue(value: unknown): number {
    const ratio = Math.round(Number(value));
    return [2, 3, 4, 5].includes(ratio) ? ratio : 3;
}

export function normalizeChartSettingsSnapshot(
        value: unknown,
        fallback?: ChartSettingsSnapshot): ChartSettingsSnapshot {
    const base = fallback || defaultChartSettingsSnapshot();
    const raw = (value && typeof value === 'object' ? value : {}) as
        Record<string, unknown>;
    const bool = (key: string, def: boolean): boolean =>
        typeof raw[key] === 'boolean' ? raw[key] as boolean : def;
    const background = raw.background && typeof raw.background === 'object'
        ? normalizeChartView({background: raw.background}).background
        : {...base.background};
    const crosshairRaw = String(raw.crosshair || base.crosshair || 'normal');
    const crosshair = CROSSHAIR_MODES.some(
        (item) => item.value === crosshairRaw)
        ? crosshairRaw as CrosshairModeName : 'normal';
    const compareRaw = raw.compareCandle && typeof raw.compareCandle === 'object'
        ? normalizeCompareCandleStyle(raw.compareCandle)
        : {...base.compareCandle};
    return {
        extra: normalizeChartExtra(raw.extra ?? base.extra),
        bodyUp: String(raw.bodyUp || base.bodyUp),
        bodyDown: String(raw.bodyDown || base.bodyDown),
        tickets: bool('tickets', base.tickets),
        positionLine: bool('positionLine', base.positionLine),
        orderLine: bool('orderLine', base.orderLine),
        alertLines: bool('alertLines', base.alertLines),
        events: bool('events', base.events),
        taBadge: bool('taBadge', base.taBadge),
        watermark: bool('watermark', base.watermark),
        background,
        crosshair,
        tooltip: bool('tooltip', base.tooltip),
        snapIndicator: bool('snapIndicator', base.snapIndicator),
        compareCandle: compareRaw,
        paneRatio: normalizePaneRatioValue(
            raw.paneRatio ?? base.paneRatio),
        timezone: normalizeChartTimezone(raw.timezone, base.timezone),
    };
}

export interface ChartSettingsTemplate {
    name: string;
    values: ChartSettingsSnapshot;
}

export const CHART_SETTINGS_TEMPLATES_KEY =
    'minibt.desk.chartSettings.templates';

export function normalizeChartSettingsTemplates(
        value: unknown): ChartSettingsTemplate[] {
    if (!Array.isArray(value)) return [];
    const out: ChartSettingsTemplate[] = [];
    const seen = new Set<string>();
    for (const item of value) {
        if (!item || typeof item !== 'object') continue;
        const raw = item as Record<string, unknown>;
        const name = String(raw.name || '').trim();
        if (!name || seen.has(name)) continue;
        seen.add(name);
        out.push({
            name,
            values: normalizeChartSettingsSnapshot(raw.values),
        });
        if (out.length >= 30) break;
    }
    return out;
}

export function loadChartSettingsTemplates(): ChartSettingsTemplate[] {
    let remote: unknown = null;
    try {
        const desk = (window as unknown as {
            __desk?: {settingsValues?: Record<string, unknown>};
        }).__desk;
        remote = desk?.settingsValues?.chart_settings_templates;
    } catch { remote = null; }
    const fromRemote = normalizeChartSettingsTemplates(remote);
    if (fromRemote.length) return fromRemote;
    try {
        const local = JSON.parse(window.localStorage.getItem(
            CHART_SETTINGS_TEMPLATES_KEY) || 'null');
        const fromLocal = normalizeChartSettingsTemplates(local);
        if (fromLocal.length) return fromLocal;
    } catch { /* ignore */ }
    return fromRemote;
}

export function saveChartSettingsTemplates(
        templates: ChartSettingsTemplate[],
        onSetting?: (key: string, value: unknown) => void):
        ChartSettingsTemplate[] {
    const clean = normalizeChartSettingsTemplates(templates);
    try {
        window.localStorage.setItem(CHART_SETTINGS_TEMPLATES_KEY,
            JSON.stringify(clean));
    } catch { /* ignore */ }
    try {
        const desk = (window as unknown as {
            __desk?: {settingsValues?: Record<string, unknown>};
        }).__desk;
        if (desk?.settingsValues) {
            desk.settingsValues.chart_settings_templates = clean;
        }
    } catch { /* ignore */ }
    onSetting?.('chart_settings_templates', clean);
    return clean;
}

export function loadChartExtra(group: ChartGroup): ChartExtraSettings {
    try {
        return normalizeChartExtra(JSON.parse(window.localStorage.getItem(
            `minibt.desk.chartExtra.${group}`) || 'null'));
    } catch {
        return defaultChartExtra();
    }
}

export function saveChartExtra(group: ChartGroup,
                               extra: ChartExtraSettings): void {
    const clean = normalizeChartExtra(extra);
    try {
        window.localStorage.setItem(`minibt.desk.chartExtra.${group}`,
            JSON.stringify(clean));
    } catch { /* ignore */ }
    try {
        window.dispatchEvent(new CustomEvent('minibt-chart-extra', {
            detail: {group, extra: clean},
        }));
    } catch { /* ignore */ }
}

export function extraSettingKey(group: ChartGroup): string {
    return `chart_extra_${group}`;
}

export function gridStyleValue(style: string): number {
    if (style === 'dotted') return 1;
    if (style === 'dashed') return 2;
    if (style === 'large-dashed') return 3;
    if (style === 'sparse-dotted') return 4;
    return 0;
}

export function colorWithOpacity(color: string, opacity: number): string {
    const text = String(color || '').trim();
    const alpha = Math.max(0, Math.min(1, Number(opacity)));
    const match = /^#([0-9a-f]{6})$/i.exec(text);
    if (!match) return text || `rgba(127,127,127,${alpha})`;
    const hex = match[1];
    return `rgba(${parseInt(hex.slice(0, 2), 16)},`
        + `${parseInt(hex.slice(2, 4), 16)},`
        + `${parseInt(hex.slice(4, 6), 16)},${alpha})`;
}

export function priceModeValue(mode: string): number {
    // real-log 是数据转换后的普通坐标（不要再用 LWC 显示层 log）✓
    return mode === 'log' ? 1 : mode === 'percent' ? 2 : 0;
}
