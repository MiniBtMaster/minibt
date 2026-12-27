/** 图表左上角 K 线信息的「⋯」菜单：十字线 / 跟踪提示 / 标记 / 背景 ✓ */
import { chartOptions } from './theme';
import {
    DEFAULT_COMPARE_CANDLE_STYLE, normalizeCompareCandleStyle,
    type CompareCandleStyle,
} from './compare-core';

export type ChartGroup = 'realtime' | 'local';
export type CrosshairModeName = 'normal' | 'magnet' | 'magnet-ohlc' | 'hidden';
export type MarkerShape = 'none' | 'arrowUp' | 'arrowDown' | 'circle' | 'square';
export type MarkerPosition = 'aboveBar' | 'belowBar' | 'inBar';
export type MarkerNoteType =
    'text' | 'note' | 'price-note' | 'pin' | 'table' | 'callout'
    | 'comment' | 'price-label' | 'signpost' | 'flag' | 'image';

export interface BackgroundShade {
    mode: 'none' | 'solid' | 'gradient';
    color1: string;
    color2: string;
    opacity: number;
}

export interface ChartViewSettings {
    crosshair: CrosshairModeName;
    tooltip: boolean;
    /** 准星磁吸是否吸附指标（默认 false：只吸附主 K）✓ */
    snapIndicator: boolean;
    background: BackgroundShade;
    compareCandle: CompareCandleStyle;
}

export interface MarkerPick {
    shape: MarkerShape;
    color: string;
    position: MarkerPosition;
    text: string;
    /** 标记图标大小（LWC marker size；默认 1）✓ */
    iconSize?: number;
    /** 标记文字（不是图标）字号 / 粗细 ✓ */
    fontSize: number;
    fontWeight: 'normal' | 'bold';
}

export interface MarkerRecord extends MarkerPick {
    id?: string;
    time: number;
    /** 图标标记：emoji / 贴纸 id / 单色图标 id + 点击位置价格 ✓ */
    emoji?: string;
    sticker?: string;
    glyph?: string;
    /** 图标显示缩放倍数（选中后拖拽方框手柄调整）✓ */
    iconScale?: number;
    price?: number;
    /** 副图标记 / 图标：所属指标 pane key（主图不填）✓ */
    pane?: string;
    /** 文本 / 笔记类注解（DOM 覆盖层，不走 LWC series markers）✓ */
    noteType?: MarkerNoteType;
    /** 图片注解：data URL ✓ */
    image?: string;
    /** 表格注解：二维文本 ✓ */
    table?: string[][];
}

export const VIEW_SETTING_KEYS: Record<ChartGroup, string> = {
    realtime: 'chart_view_realtime',
    local: 'chart_view_local',
};

export const MARKER_SETTING_KEYS: Record<ChartGroup, string> = {
    realtime: 'chart_markers_realtime',
    local: 'chart_markers_local',
};

export function markerSettingKey(group: ChartGroup): string {
    return MARKER_SETTING_KEYS[group];
}

export function normalizeMarkerStore(value: unknown):
Record<string, MarkerRecord[]> {
    const raw = (value && typeof value === 'object' ? value : {}) as
        Record<string, unknown>;
    const out: Record<string, MarkerRecord[]> = {};
    for (const [symbol, items] of Object.entries(raw)) {
        if (!Array.isArray(items)) continue;
        out[symbol] = items.filter((item) => item && typeof item === 'object')
            .map((item) => {
                const row = item as Record<string, unknown>;
                const shape = String(row.shape || 'arrowUp');
                const position = String(row.position || 'aboveBar');
                const fontSize = Number(row.fontSize);
                const iconScale = Number(row.iconScale);
                const noteType = String(row.noteType || '');
                const noteTypes: MarkerNoteType[] = [
                    'text', 'note', 'price-note', 'pin', 'table', 'callout',
                    'comment', 'price-label', 'signpost', 'flag', 'image',
                ];
                const table = Array.isArray(row.table)
                    ? row.table.slice(0, 12).map((line) =>
                        Array.isArray(line)
                            ? line.slice(0, 8).map((cell) => String(cell ?? ''))
                            : [])
                    : null;
                const validNote = noteTypes.includes(noteType as MarkerNoteType);
                const imageNote = validNote && noteType === 'image';
                return {
                    id: String(row.id || `m_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`),
                    time: Number(row.time),
                    shape: (['none', 'arrowUp', 'arrowDown', 'circle', 'square']
                        .includes(shape) ? shape : 'arrowUp') as MarkerShape,
                    color: String(row.color || '#2962ff'),
                    position: (['aboveBar', 'belowBar', 'inBar']
                        .includes(position) ? position : 'aboveBar') as MarkerPosition,
                    // 图片注解不携带文件名 / 图表名（旧数据也清掉）✓
                    text: imageNote ? '' : String(row.text || ''),
                    iconSize: Number.isFinite(Number(row.iconSize))
                        ? Math.max(0.5, Math.min(10, Number(row.iconSize))) : 1,
                    fontSize: Number.isFinite(fontSize)
                        ? Math.max(8, Math.min(40, fontSize)) : 13,
                    fontWeight: (row.fontWeight === 'bold' ? 'bold' : 'normal') as 'normal' | 'bold',
                    iconScale: Number.isFinite(iconScale)
                        ? Math.max(0.25, Math.min(8, iconScale)) : 1,
                    ...(row.emoji ? {emoji: String(row.emoji)} : {}),
                    ...(row.sticker ? {sticker: String(row.sticker)} : {}),
                    ...(row.glyph ? {glyph: String(row.glyph)} : {}),
                    ...(row.pane ? {pane: String(row.pane)} : {}),
                    ...(Number.isFinite(Number(row.price))
                        ? {price: Number(row.price)} : {}),
                    ...(validNote
                        ? {noteType: noteType as MarkerNoteType} : {}),
                    ...(typeof row.image === 'string' && row.image
                        ? {image: row.image} : {}),
                    ...(table ? {table} : {}),
                };
            })
            .filter((row) => Number.isFinite(row.time));
    }
    return out;
}

/** 图标记录（emoji / 贴纸 / 单色图标）；普通文字/箭头标记为 false ✓ */
export function isMarkerIconRecord(record: {
    emoji?: string; sticker?: string; glyph?: string;
} | null | undefined): boolean {
    return !!(record && (record.emoji || record.sticker || record.glyph));
}

/** 「清除图标」：只移除图标，保留普通标记（文字 / 箭头等）✓ */
export function removeMarkerIcons(
        store: Record<string, MarkerRecord[]>):
        Record<string, MarkerRecord[]> {
    const out: Record<string, MarkerRecord[]> = {};
    for (const [symbol, list] of Object.entries(store || {})) {
        if (!Array.isArray(list)) continue;
        const kept = list.filter((item) => !isMarkerIconRecord(item));
        if (kept.length) out[symbol] = kept;
    }
    return out;
}

/** 「清除标记」：只移除普通标记，保留所有图标（清除图标由单独菜单负责）✓ */
export function removeMarkersKeepIcons(
        store: Record<string, MarkerRecord[]>):
        Record<string, MarkerRecord[]> {
    const out: Record<string, MarkerRecord[]> = {};
    for (const [symbol, list] of Object.entries(store || {})) {
        if (!Array.isArray(list)) continue;
        const kept = list.filter((item) => isMarkerIconRecord(item));
        if (kept.length) out[symbol] = kept;
    }
    return out;
}

function markerStorageKey(group: ChartGroup): string {
    return `minibt.desk.markers.${group}`;
}

export function loadMarkerStore(group: ChartGroup):
Record<string, MarkerRecord[]> {
    try {
        return normalizeMarkerStore(JSON.parse(
            window.localStorage.getItem(markerStorageKey(group)) || '{}'));
    } catch {
        return {};
    }
}

export function saveMarkerStore(group: ChartGroup,
                                 store: Record<string, MarkerRecord[]>): void {
    const clean = normalizeMarkerStore(store);
    try {
        window.localStorage.setItem(markerStorageKey(group),
            JSON.stringify(clean));
    } catch { /* ignore */ }
    try {
        window.dispatchEvent(new CustomEvent('minibt-chart-markers', {
            detail: {group, store: clean},
        }));
    } catch { /* ignore */ }
}

export const CROSSHAIR_MODES: Array<{
    value: CrosshairModeName; label: string;
}> = [
    {value: 'normal', label: '标准'},
    {value: 'magnet', label: '磁吸（跟随收盘价）'},
    {value: 'magnet-ohlc', label: '磁吸 OHLC（跟随开高低收最近值）'},
    {value: 'hidden', label: '隐藏'},
];

export const MARKER_SHAPES: Array<{value: MarkerShape; label: string}> = [
    {value: 'none', label: '无图标'},
    {value: 'arrowUp', label: '向上箭头'},
    {value: 'arrowDown', label: '向下箭头'},
    {value: 'circle', label: '圆点'},
    {value: 'square', label: '方块'},
];

export const MARKER_POSITIONS: Array<{value: MarkerPosition; label: string}> = [
    {value: 'aboveBar', label: 'K 线上方'},
    {value: 'belowBar', label: 'K 线下方'},
    {value: 'inBar', label: 'K 线内部'},
];

export function defaultChartView(): ChartViewSettings {
    return {
        crosshair: 'normal',
        tooltip: false,
        snapIndicator: false,
        background: {
            mode: 'none', color1: '#2962ff', color2: '#0f1115', opacity: 0.12,
        },
        compareCandle: {...DEFAULT_COMPARE_CANDLE_STYLE},
    };
}

export function normalizeChartView(value: unknown): ChartViewSettings {
    const raw = (value && typeof value === 'object' ? value : {}) as
        Record<string, unknown>;
    const background = (raw.background && typeof raw.background === 'object'
        ? raw.background : {}) as Record<string, unknown>;
    const crosshair = String(raw.crosshair || 'normal');
    const mode = String(background.mode || 'none');
    const opacity = Number(background.opacity);
    return {
        crosshair: CROSSHAIR_MODES.some((item) => item.value === crosshair)
            ? crosshair as CrosshairModeName : 'normal',
        tooltip: raw.tooltip === true,
        snapIndicator: raw.snapIndicator === true,
        background: {
            mode: mode === 'solid' || mode === 'gradient' ? mode : 'none',
            color1: String(background.color1 || '#2962ff'),
            color2: String(background.color2 || '#0f1115'),
            opacity: Number.isFinite(opacity)
                ? Math.max(0, Math.min(1, opacity)) : 0.12,
        },
        compareCandle: normalizeCompareCandleStyle(raw.compareCandle),
    };
}

function storageKey(group: ChartGroup): string {
    return `minibt.desk.chartView.${group}`;
}

export function loadChartView(group: ChartGroup): ChartViewSettings {
    try {
        return normalizeChartView(JSON.parse(
            window.localStorage.getItem(storageKey(group)) || 'null'));
    } catch {
        return defaultChartView();
    }
}

/** 本地即时保存 + 同组其它页通过事件同步；后端仍由 set_setting 落盘 ✓ */
export function saveChartView(group: ChartGroup,
                               view: ChartViewSettings): void {
    const clean = normalizeChartView(view);
    try {
        window.localStorage.setItem(storageKey(group), JSON.stringify(clean));
    } catch { /* ignore */ }
    try {
        window.dispatchEvent(new CustomEvent('minibt-chart-view', {
            detail: {group, view: clean},
        }));
    } catch { /* ignore */ }
}

export function crosshairModeValue(value: CrosshairModeName): number {
    if (value === 'magnet') return 1;
    if (value === 'hidden') return 2;
    if (value === 'magnet-ohlc') return 3;
    return 0;
}

function rgba(color: string, opacity: number): string {
    const text = String(color || '').trim();
    const alpha = Math.max(0, Math.min(1, opacity));
    const match = /^#([0-9a-f]{6})$/i.exec(text);
    if (!match) return text || `rgba(41,98,255,${alpha})`;
    const hex = match[1];
    return `rgba(${parseInt(hex.slice(0, 2), 16)},`
        + `${parseInt(hex.slice(2, 4), 16)},`
        + `${parseInt(hex.slice(4, 6), 16)},${alpha})`;
}

export function chartBackgroundOptions(view: ChartViewSettings,
                                       theme: string):
Record<string, unknown> {
    const bg = view.background;
    if (bg.mode === 'none') {
        return (chartOptions(theme).layout as Record<string, unknown>)
            .background as Record<string, unknown>;
    }
    if (bg.mode === 'gradient') {
        return {
            // LWC 5.x 的 ColorType 是字符串 `'gradient'` / `'solid'`；
            // 旧版写 1 / 0 会导致双色渐变被忽略（单色碰巧被兼容）✓
            type: 'gradient',
            topColor: rgba(bg.color1, bg.opacity),
            bottomColor: rgba(bg.color2, bg.opacity),
        };
    }
    return {type: 'solid', color: rgba(bg.color1, bg.opacity)};
}

export function viewSettingKey(group: ChartGroup): string {
    return VIEW_SETTING_KEYS[group];
}
