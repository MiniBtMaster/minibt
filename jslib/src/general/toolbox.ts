import { DrawingTool, DrawingEventSource } from "../drawing/drawing-tool";
import { TrendLine } from "../trend-line/trend-line";
import { Box } from "../box/box";
import { Drawing } from "../drawing/drawing";
import { chartTimeOf } from "../drawing/time-map";
import {
    saveDrawingDefaults, saveToolDrawingDefaults, type DrawingOptions,
} from "../drawing/options";
import { copyDrawingClipboard, readDrawingClipboard } from "../drawing/drawing-clipboard";
import {
    isEditableTextType, toolSettingFields, toolSettingPatch,
    type ToolSettingField,
} from "../drawing/tool-settings";
import {
    drawingAlertLabel, isDrawingAlertType,
} from "../drawing/drawing-alert";
import {
    VISIBILITY_UNITS, isDrawingVisibleOnCycle, parseVisibility,
    serializeVisibility,
} from "../drawing/visibility";
import {
    drawingEventStats, drawingStatsHypotheses, supportsEventStats,
} from "../drawing/event-stats";
import { DrawingEventOverlay } from "../drawing/event-overlay";
import { newDrawingId } from "../drawing/document";
import { timeToLogical, toSeconds } from "../drawing/data-source";
import { evaluatePropFormula } from "../drawing/prop-expression";
if (typeof window !== 'undefined') {
    (window as any).__evalPropFormula = evaluatePropFormula;
}
import {
    detectEqualLevels, detectFairValueGaps, detectLiquiditySweeps,
    detectOrderBlocks,
} from "../shapes/smc-scan";
import {
    findSwingPivots, patternValidationReport,
} from "../shapes/pattern-metrics";
import {
    parseLevelStyles, serializeLevelStyles,
} from "../drawing/level-utils";
import {
    exportDrawingsCsv, exportDrawingsJson, parseDrawingsImport,
    exportTradingViewDrawings, exportDrawingsReportHtml,
    type DrawingIoItem,
} from "../drawing/drawings-io";
import {
    applyStylePreset as applyStylePresetDefaults,
    captureCurrentStylePreset, deleteStylePreset as deleteStylePresetStore,
    exportStylePresetsJson, importStylePresetsJson, listStylePresets,
    reorderStylePresets, saveStylePreset,
    type DrawingStylePreset,
} from "../drawing/style-presets";
import {
    detectMarketStructures, structureFollowupStatus,
    type DetectedStructure,
} from "../shapes/structure-scan";
import {
    drawingReadyTime, replayReportCsv, replayReportHtml, replayReportJson,
    replayStatsTemplate,
    verifyDrawingsPerformance as verifyReplayPerformance,
    type DrawingPerformance,
} from "../drawing/replay-verify";
import {
    buildTradePlanOrderPayload, tradePlanMetrics,
    type TradePlanMetrics,
} from "../shapes/trade-plan";
import {
    clearSnapSettings, getSnapSettingsForTool, SNAP_CATEGORY_LABELS,
    setSnapSettings as saveSnapSettings, type SnapCategory,
} from "../drawing/snap-enhanced";
import {
    mapDrawingsToSymbol as mapCrossDrawings, type CrossMapOptions,
    type CrossSymbolMeta,
} from "../drawing/cross-symbol";
import {
    computeDynamicVarsFromBars, expandDynamicText,
    setDynamicTextVars as applyDynamicTextVars, type DynamicTextVars,
} from "../drawing/dynamic-text";
import { benchmarkDrawings } from "../drawing/perf";
import {
    buildDrawingConditions, evaluateDrawingConditions as evalConditions,
    exportStrategyPython, type ConditionGroup,
    type StrategyConditionOptions,
} from "../drawing/strategy-conditions";
import { resetLabelFrame } from "../drawing/label-layout";
import {
    applyInspectorPatchToItems, INSPECTOR_FIELDS, INSPECTOR_SCOPES,
    inspectorMixedValue, normalizeInspectorDraft,
    type DrawingInspectorPatch,
} from "../drawing/inspector";
import {
    filterItemsForSync, mergeSyncScopeItems, normalizeSyncFilter,
    type SyncFilter,
} from "../drawing/sync-scope";
import { ContextMenu } from "../context-menu/context-menu";
import { showMenu } from "../desk/menu";
import { GlobalParams } from "./global-params";
import { ISeriesApi, LineStyle, SeriesType } from "lightweight-charts";
import { HorizontalLine } from "../horizontal-line/horizontal-line";
import { RayLine } from "../horizontal-line/ray-line";
import { VerticalLine } from "../vertical-line/vertical-line";
import { FibonacciRetracement } from "../fibonacci/fibonacci";
import { Measure } from "../measure/measure";
import { ParallelChannel } from "../channel/channel";
import { Position } from "../position/position";
import { AndrewsPitchfork } from "../pitchfork/pitchfork";
import { Triangle } from "../triangle/triangle";
import { FibonacciExtension } from "../fib-extension/fibonacci-extension";
import { GannFan } from "../gann-fan/gann-fan";
import { CursorGuide, type CursorMode } from "../drawing/cursor-guide";
import {
    DRAWING_CATEGORY_LABEL, DRAWING_TOOLS, DRAWING_BUILDERS,
    DRAWING_TYPE_LABELS, DRAWING_TOOLBAR_GROUPS, DRAWING_TOOL_SHORTCUTS,
    type DrawingCategory, type DrawingToolDef, type DrawingToolbarGroup,
} from "../drawing/tool-registry";


function parseShortcutChord(label: string | undefined): {
    code: string; shift: boolean;
} | null {
    const text = String(label || '').trim();
    if (!text) return null;
    const parts = text.split('+').map((part) => part.trim());
    const key = parts[parts.length - 1] || '';
    if (!key) return null;
    const shift = parts.includes('Shift');
    const code = /^[0-9]$/.test(key) ? `Digit${key}`
        : (key.length === 1 ? `Key${key.toUpperCase()}` : key);
    return { code, shift };
}

interface Icon {
    div: HTMLDivElement,
    group: SVGGElement,
    type: new (...args: any[]) => Drawing
}

declare const window: GlobalParams

/** 旧 tooltip 文案（中文 · 英文）：分组按钮 / 分类菜单沿用 ✓ */
/** 给 svg 包一层 <g>（旧 e2e / CSS 按 svg > g 取图标颜色和几何 ✓） */
function wrapSvgGroup(html: string): string {
    const text = String(html || '');
    if (/<g[\s>]/.test(text)) return text;
    return text.replace(/^(<svg[^>]*>)([\s\S]*)(<\/svg>)$/,
        '$1<g>$2</g>$3');
}

const TOOL_TIPS: Record<string, string> = {
    TrendLine: '趋势线 · TrendLine',
    HorizontalLine: '水平线 · Horizontal Line',
    RayLine: '射线 · Ray',
    Box: '矩形 · Box',
    VerticalLine: '垂直线 · Vertical Line',
    FibonacciRetracement: '斐波那契回撤 · Fibonacci',
    Measure: '测量 · Measure',
    ParallelChannel: '平行通道 · Parallel Channel',
    Position: '仓位（多/空） · Position',
    AndrewsPitchfork: '安德鲁斯干草叉 · Andrews Pitchfork',
    Triangle: '三角形 · Triangle',
    FibonacciExtension: '斐波那契扩展 · Fibonacci Extension',
    GannFan: '江恩扇形 · Gann Fan',
    VolumeProfile: '成交量分布 · Volume Profile',
};

const TOOL_SEARCH_ALIASES: Record<string, string> = {
    trend: 'qushi qs trendline',
    ray: 'shexian sx ray',
    horizontal: 'shuiping sp hline',
    vertical: 'chuizhi cz vline',
    box: 'juxing jx rectangle rect',
    channel: 'tongdao td channel',
    pitchfork: 'gancaocha gcc pitchfork',
    fib: 'feibonaqi fbnq fibonacci',
    fib_ext: 'feibonaqi kuozhan fbnqkz extension',
    fib_time: 'feibonaqi shiqu fbnqsq time',
    gann: 'jiang shan js gann fan',
    triangle: 'sanjiaoxing sjx triangle',
    measure: 'celiang cl measure',
    position: 'cangwei cw position long short',
    info_line: 'xinxixian xxx info line',
    text: 'wenben wb text',
    note: 'biji bj note',
    callout: 'biaozhu bz callout',
    comment: 'pinglun pl comment',
    arrow_marker: 'jiantou jt arrow marker',
    xabcd: 'xingtailiebiao xt xabcd',
    abcd: 'abcd xingtai xt',
    cypher: 'cypher saifu',
    gartley: 'gartley jiate',
    bat: 'bat bianfu',
    butterfly: 'butterfly hudie',
    crab: 'crab pangxie',
    shark: 'shark shayu',
    head_shoulders: 'toujian tj head shoulders',
    elliott_impulse: 'ailvte tuidonglang alt',
    elliott_correction: 'ailvte tiaozhenglang alt',
    elliott_triangle: 'ailvte sanjiaoxing alt',
    order_block: 'dingdankuai ddk orderblock ob smc',
    fair_value_gap: 'jiagelongkou jglk fvg gap smc',
    supply_demand: 'gongxujuxu gxq supplydemand smc',
    liquidity_sweep: 'liudongxing sadan ldxsd sweep smc',
    wolfe: 'wolfe wave wolf',
    three_drive: 'three drive sand x',
    five_zero: 'five zero 50 pattern',
    nen_star: 'nen star',
    volume_profile: 'chengjiaoliangfenbu cjlfp vp volume profile',
    multi_measure: 'duoduan celiang ddcl multi measure',
    anchored_vwap: 'maoding vwap vwap',
};

const TOOL_KEY_CODES: Record<string, string> = {
    trend: 'KeyT', horizontal: 'KeyH', ray: 'KeyR', box: 'KeyB',
    vertical: 'KeyV', fib: 'KeyF', measure: 'KeyM', channel: 'KeyC',
    position: 'KeyP', pitchfork: 'KeyA', triangle: 'KeyG',
    fib_ext: 'KeyX', gann: 'KeyN',
};

interface ToolbarGroupState {
    meta: DrawingToolbarGroup;
    defs: DrawingToolDef[];
    current: DrawingToolDef;
    element: HTMLDivElement;
    button: HTMLDivElement;
    more: HTMLButtonElement;
}

export class ToolBox {
    private static readonly TREND_SVG: string = '<rect x="3.84" y="13.67" transform="matrix(0.7071 -0.7071 0.7071 0.7071 -5.9847 14.4482)" width="21.21" height="1.56"/><path d="M23,3.17L20.17,6L23,8.83L25.83,6L23,3.17z M23,7.41L21.59,6L23,4.59L24.41,6L23,7.41z"/><path d="M6,20.17L3.17,23L6,25.83L8.83,23L6,20.17z M6,24.41L4.59,23L6,21.59L7.41,23L6,24.41z"/>';
    private static readonly HORZ_SVG: string = '<rect x="4" y="14" width="9" height="1"/><rect x="16" y="14" width="9" height="1"/><path d="M11.67,14.5l2.83,2.83l2.83-2.83l-2.83-2.83L11.67,14.5z M15.91,14.5l-1.41,1.41l-1.41-1.41l1.41-1.41L15.91,14.5z"/>';
    private static readonly RAY_SVG: string = '<rect x="8" y="14" width="17" height="1"/><path d="M3.67,14.5l2.83,2.83l2.83-2.83L6.5,11.67L3.67,14.5z M7.91,14.5L6.5,15.91L5.09,14.5l1.41-1.41L7.91,14.5z"/>';
    private static readonly BOX_SVG: string = '<rect x="8" y="6" width="12" height="1"/><rect x="9" y="22" width="11" height="1"/><path d="M3.67,6.5L6.5,9.33L9.33,6.5L6.5,3.67L3.67,6.5z M7.91,6.5L6.5,7.91L5.09,6.5L6.5,5.09L7.91,6.5z"/><path d="M19.67,6.5l2.83,2.83l2.83-2.83L22.5,3.67L19.67,6.5z M23.91,6.5L22.5,7.91L21.09,6.5l1.41-1.41L23.91,6.5z"/><path d="M19.67,22.5l2.83,2.83l2.83-2.83l-2.83-2.83L19.67,22.5z M23.91,22.5l-1.41,1.41l-1.41-1.41l1.41-1.41L23.91,22.5z"/><path d="M3.67,22.5l2.83,2.83l2.83-2.83L6.5,19.67L3.67,22.5z M7.91,22.5L6.5,23.91L5.09,22.5l1.41-1.41L7.91,22.5z"/><rect x="22" y="9" width="1" height="11"/><rect x="6" y="9" width="1" height="11"/>';
    private static readonly VERT_SVG: string = ToolBox.RAY_SVG;
    private static readonly FIB_SVG: string = '<rect x="4" y="7" width="20" height="1.5"/><rect x="4" y="14" width="20" height="1.5"/><rect x="4" y="21" width="20" height="1.5"/>';
    private static readonly MEASURE_SVG: string = '<path d="M4 20.5l16.5-16.5 1.5 1.5L5.5 22z"/><path d="M17 4h4v4l-2-2-2 2z"/>';
    private static readonly CHANNEL_SVG: string = '<path d="M3 17l14-14 2 2-14 14z"/><path d="M7 21l14-14 2 2-14 14z"/>';
    private static readonly POSITION_SVG: string = '<rect x="5" y="4" width="18" height="9"/><rect x="5" y="15" width="18" height="9"/>';
    private static readonly PITCHFORK_SVG: string = '<path d="M4 22 L24 4 l1.6 1.6 L6 24z"/><path d="M4 16 L20 2 l1.6 1.6 L6 18z"/><path d="M4 28 L28 6 l1.6 1.6 L6 30z"/>';
    private static readonly TRIANGLE_SVG: string = '<path d="M4 22 L14 5 L24 22 Z"/>';
    private static readonly FIB_EXT_SVG: string = '<rect x="4" y="6" width="20" height="1.5"/><rect x="4" y="13" width="20" height="1.5"/><rect x="4" y="20" width="20" height="1.5"/><path d="M4 4 L14 12 L4 26" fill="none" stroke="currentColor" stroke-width="1.5"/>';
    // 9 rays from a single point (the Gann angles 1x8 ... 8x1, with the 1x1 balance
    // line through the middle). Drawn with strokes, so each path needs
    // `stroke="currentColor"`: the toolbox colours its icons by setting `fill` on
    // the group, which on its own leaves a line-only icon completely blank.
    private static readonly GANN_SVG: string =
        '<circle cx="3" cy="26" r="1.7"/>' +
        '<path d="M3 26 L27 23" stroke="currentColor" stroke-width="0.9" fill="none"/>' +
        '<path d="M3 26 L27 20" stroke="currentColor" stroke-width="0.9" fill="none"/>' +
        '<path d="M3 26 L27 18" stroke="currentColor" stroke-width="0.9" fill="none"/>' +
        '<path d="M3 26 L27 14" stroke="currentColor" stroke-width="0.9" fill="none"/>' +
        '<path d="M3 26 L27 2" stroke="currentColor" stroke-width="1.5" fill="none"/>' +
        '<path d="M3 26 L16 1" stroke="currentColor" stroke-width="0.9" fill="none"/>' +
        '<path d="M3 26 L11 1" stroke="currentColor" stroke-width="0.9" fill="none"/>' +
        '<path d="M3 26 L9 1" stroke="currentColor" stroke-width="0.9" fill="none"/>' +
        '<path d="M3 26 L6 1" stroke="currentColor" stroke-width="0.9" fill="none"/>';

    div: HTMLDivElement;
    private activeIcon: Icon | null = null;
    private groupStates: ToolbarGroupState[] = [];
    private cursorButton: HTMLDivElement | null = null;
    private groupMenu: HTMLDivElement | null = null;
    private groupMenuCleanup: (() => void) | null = null;
    private readonly wrapper?: HTMLElement;
    private styleBar: HTMLDivElement | null = null;
    private selectedDrawing: Drawing | null = null;
    private readonly selectedDrawings = new Set<Drawing>();
    private styleBarHover = false;
    private styleBarFocused = false;
    private styleBarDropdown = false;
    private styleHideTimer: number | undefined;
    private keepDrawing = false;
    private pasteCount = 0;
    private settingsPopup: HTMLDivElement | null = null;
    private layoutSyncOn = false;
    private contractMeta: { pointValue?: number; marginRate?: number;
        symbol?: string } = {};
    private timeframeCycle = 0;
    private drawingsVisibleOn = true;
    private settingsCleanup: (() => void) | null = null;
    private magnetPreview: HTMLDivElement | null = null;
    private textEditor: HTMLTextAreaElement | null = null;
    private textEditorCleanup: (() => void) | null = null;
    private statsPopup: HTMLDivElement | null = null;
    private statsTarget: Drawing | null = null;
    private statsTimer: number | undefined;
    private statsRows: Array<{ key: string; value: HTMLElement }> = [];
    private pendingTextEdit = false;
    private propsPanel: HTMLDivElement | null = null;
    private propsPanelOpen = false;
    private propsPanelAt: { x: number; y: number } | null = null;
    private styleMenuPointer: { x: number; y: number } | null = null;
    private styleMenuPointerCleanup: (() => void) | null = null;
    private priceTick = 0;
    private eventOverlay: DrawingEventOverlay | null = null;
    onPositionBracketChange: ((drawing: Drawing) => void) | null = null;
    /** 第 6 轮：交易计划 / 全局浏览器 / 样式主题回调 ✓ */
    onTradePlan: ((payload: Record<string, any>) => void) | null = null;
    onRequestGlobalBrowser: (() => void) | null = null;
    onApplyStylePreset: ((preset: DrawingStylePreset) => void) | null = null;
    /** 最后一轮：统一 Inspector / 下载 / PI 复盘 / 同步状态 ✓ */
    onInspectorApply: ((patch: DrawingInspectorPatch,
        scope: string) => number) | null = null;
    onDownloadText: ((name: string, text: string,
        mime?: string) => boolean) | null = null;
    onSendPiReport: ((text: string) => void) | null = null;
    private lastDetectedStructures: DetectedStructure[] = [];
    private stylePresetSelect: HTMLSelectElement | null = null;
    private inspectorPanel: HTMLDivElement | null = null;
    private dynamicTextTimer: number | undefined;
    private dynamicIndicators: Record<string, number> = {};
    private activeType: (new (...args: any[]) => Drawing) | null = null;
    private activeOptions: Partial<DrawingOptions> | undefined;
    onDrawingAlert: ((drawing: Drawing, level?: string, mode?: string,
        options?: Record<string, any>) => void) | null = null;
    onDrawingStatsTemplate: ((text: string) => void) | null = null;
    onDrawingStatsExportCsv: ((csv: string) => void) | null = null;
    onDrawingConfluenceAlert: ((items: Array<{
        drawing: Drawing; id: string; key?: string;
        type: string; label: string; level?: string;
    }>) => void) | null = null;
    onDrawingSync: ((drawing: Drawing) => void) | null = null;
    onDrawingDefaults: ((value: { lineColor: string; lineStyle: number;
        width: number; opacity?: number; fillOpacity?: number }) => void)
        | null = null;
    onDrawingToolDefaults: ((value: Record<string, Record<string, any>>) => void)
        | null = null;
    onVolumeProfileIntrabar: ((payload: Record<string, any>) => void) | null = null;
    /** A3 CSV 逐笔导入到后端 TickStore（页面注入 symbol）✓ */
    onImportTicksCsv: ((payload: { csv: string; fileName?: string }) => void)
        | null = null;

    private buttons: HTMLDivElement[] = [];

    private _commandFunctions: Function[];
    private _handlerID: string;

    private _drawingTool: DrawingTool;
    /** 副图 pane key → 该 pane 里的 series（宿主 Desk 注入 ✓） */
    private _paneSeriesResolver: ((paneKey: string) => ISeriesApi<SeriesType> | null) | null = null;
    /** 指标还没加载完时先暂存副图画线，pane 出现后再挂上 ✓ */
    private _pendingPaneDrawings: Array<Record<string, any>> = [];
    private readonly cursorGuide: CursorGuide;
    private crosshairStyle = 'classic';
    /** 十字线样式选择后通知宿主（设置是全局的 ✓） */
    onCrosshairChange: ((style: string) => void) | null = null;

    constructor(handlerID: string, source: DrawingEventSource, series: ISeriesApi<SeriesType>, commandFunctions: Function[]) {
        this._handlerID = handlerID;
        this._commandFunctions = commandFunctions;
        this.wrapper = source.wrapper;
        this._drawingTool = new DrawingTool(source, series,
                                            () => this.removeActiveAndSave(),
                                            () => this.saveDrawings());
        this._drawingTool.onMagnetPreview = (point) => {
            this._showMagnetPreview(point);
        };
        Drawing._groupDragHooks.push((drawing, diff) =>
            this._handleGroupDrag(drawing, diff));
        Drawing._dragSnapHooks.push((drawing, point, param, series, state) =>
            this._drawingTool.drawings.includes(drawing)
                ? (this._drawingTool as any)._dragSnap(drawing, point, param,
                    series, state)
                : null);
        Drawing._dragSnapEndHooks.push(() => {
            this._showMagnetPreview(null);
            try {
                (this._drawingTool as any).invalidateSpatialIndex?.();
            } catch { /* ignore */ }
        });
        Drawing._positionBracketHooks.push((drawing: Drawing) => {
            if (this._drawingTool.drawings.includes(drawing)) {
                this.onPositionBracketChange?.(drawing);
            }
        });
        this.cursorGuide = new CursorGuide(source.wrapper);
        this._bindCsvDrop();
        this.div = this._makeToolBox()
        const contextMenu = new ContextMenu(this.saveDrawings, this._drawingTool);
        contextMenu.setHandlers?.({
            onEditPoint: (drawing) => this._openPointEditor(drawing),
            onOpenSettings: (drawing) => {
                this.selectedDrawing = drawing;
                this.selectedDrawings.clear();
                this.selectedDrawings.add(drawing);
                this._syncSelectionFlags();
                this._openToolSettings();
            },
            onCopyStyle: (drawing) => {
                this.selectedDrawing = drawing;
                this.copySelectedStyle(drawing);
                this._flashStyleBar('已复制样式');
            },
            onPasteStyle: (drawing) => {
                const count = this.pasteStyleToSelection(drawing);
                if (count) this._flashStyleBar('已粘贴样式');
            },
            onTransform: (action, drawing) => {
                if (!this.selectedDrawings.has(drawing)) {
                    this.selectedDrawings.clear();
                    this.selectedDrawings.add(drawing);
                    this._syncSelectionFlags();
                }
                if (action === 'rotateLeft') this.rotateSelected(-15);
                else if (action === 'rotateRight') this.rotateSelected(15);
                else if (action === 'scaleUp') this.scaleSelected(1.1);
                else if (action === 'scaleDown') this.scaleSelected(0.9);
                else if (action === 'gridCopy') this.duplicateSelectionGrid(2, 2);
            },
        });
        if (this.wrapper) {
            this.wrapper.addEventListener('pointermove', this._onWrapperMove);
            this.wrapper.addEventListener('pointerleave', this._onWrapperLeave);
            this.wrapper.addEventListener('pointerdown',
                this._onWrapperPointerDown, true);
            this.wrapper.addEventListener('dblclick',
                this._onWrapperDblClick as EventListener);
        }
        document.addEventListener('keydown', this._onDocumentKey);

        commandFunctions.push((event: KeyboardEvent) => {
            if (this._handlerID === window.handlerInFocus
                    && event.altKey && !event.ctrlKey && !event.metaKey
                    && event.code === 'Slash') {
                event.preventDefault();
                this.openToolSearch();
                return true;
            }
            if ((event.metaKey || event.ctrlKey) && event.code === 'KeyZ') {
                // 不要先 pop：delete() 自己会从数组里移除、detach 并触发保存。
                // 以前这里先 pop 掉，delete() 就找不到它（idx == -1 直接返回），
                // 结果图形既不 detach（留在画布上）也不保存。
                const last = this._drawingTool.drawings[this._drawingTool.drawings.length - 1];
                this._drawingTool.delete(last ?? null);
                return true;
            }
            return false;
        });
    }

    toJSON() {
        // Exclude the chart attribute from serialization
        const { ...serialized} = this;
        return serialized;
    }

    private _makeToolBox() {
        const div = document.createElement('div');
        div.classList.add('toolbox');

        // ① 十字光标（取消当前画线工具；右侧箭头展开 5 种鼠标十字线样式 ✓）
        const cursorGroup = document.createElement('div');
        cursorGroup.className = 'toolbox-group toolbox-cursor-group';
        const cursor = document.createElement('div');
        cursor.className = 'toolbox-button toolbox-cursor';
        cursor.title = '十字光标（取消画线工具）';
        cursor.innerHTML = wrapSvgGroup(
            '<svg width="18" height="18" viewBox="0 0 24 24" '
            + 'fill="none" stroke="currentColor" stroke-width="1.7" '
            + 'stroke-linecap="round" aria-hidden="true">'
            + '<path d="M12 3v18M3 12h18"/>'
            + '<circle cx="12" cy="12" r="2.2" fill="var(--desk-panel, #161a20)"/>'
            + '</svg>');
        cursor.addEventListener('click', () => this._cancelActiveTool());
        const cursorMore = this._directionButton('鼠标十字线样式');
        cursorMore.addEventListener('click', (event) => {
            event.preventDefault();
            event.stopPropagation();
            this._openCrosshairMenu(cursorMore);
        });
        cursorGroup.append(cursor, cursorMore);
        this.cursorButton = cursor;
        div.appendChild(cursorGroup);

        const divider = document.createElement('div');
        divider.className = 'toolbox-divider';
        div.appendChild(divider);

        // ② 每个工具分类一个按钮（主按钮 = 当前/上次工具；右下角箭头 = 分类菜单）
        for (const meta of DRAWING_TOOLBAR_GROUPS) {
            const defs = DRAWING_TOOLS.filter((tool) =>
                meta.categories.includes(tool.category));
            if (!defs.length) continue;
            const current = defs.find((tool) => tool.id === meta.defaultTool)
                || defs[0];
            const element = document.createElement('div');
            element.className = 'toolbox-group';
            element.dataset.group = meta.id;
            const button = document.createElement('div');
            button.className = 'toolbox-button toolbox-group-main';
            button.setAttribute('role', 'button');
            button.setAttribute('tabindex', '0');
            this._paintGroupButton(button, current);
            const more = this._directionButton(`${meta.label} · 展开分类`);
            const state: ToolbarGroupState = {
                meta, defs, current, element, button, more,
            };
            button.addEventListener('click', () => this._toggleGroupTool(state));
            button.addEventListener('keydown', (event: KeyboardEvent) => {
                if (event.key === 'Enter' || event.key === ' ') {
                    event.preventDefault();
                    this._toggleGroupTool(state);
                }
            });
            more.addEventListener('click', (event) => {
                event.preventDefault();
                event.stopPropagation();
                this._openGroupMenu(state, more);
            });
            element.append(button, more);
            div.appendChild(element);
            this.groupStates.push(state);
            for (const def of defs) {
                const chord = parseShortcutChord(
                    DRAWING_TOOL_SHORTCUTS[def.id]);
                if (!chord) continue;
                this._commandFunctions.push((event: KeyboardEvent) => {
                    if (this._handlerID !== window.handlerInFocus) return false;
                    if (event.altKey && !!event.shiftKey === chord.shift
                            && !event.ctrlKey && !event.metaKey
                            && event.code === chord.code) {
                        event.preventDefault();
                        this._selectGroupTool(state, def);
                        return true;
                    }
                    return false;
                });
            }
        }

        return div;
    }

    /** 图标右侧的方向按钮（向右箭头；高度与工具按钮一致；悬停才显示 ✓） */
    private _directionButton(title: string): HTMLButtonElement {
        const more = document.createElement('button');
        more.type = 'button';
        more.className = 'toolbox-group-more';
        more.title = title;
        more.setAttribute('aria-label', title);
        more.innerHTML = '<svg width="10" height="10" viewBox="0 0 24 24" '
            + 'fill="none" stroke="currentColor" stroke-width="2.2" '
            + 'stroke-linecap="round" stroke-linejoin="round">'
            + '<path d="m9 6 6 6-6 6"/></svg>';
        return more;
    }

    private _paintGroupButton(button: HTMLDivElement,
                              def: DrawingToolDef): void {
        button.innerHTML = wrapSvgGroup(def.icon);
        const tip = TOOL_TIPS[def.type?.name || ''] || def.label;
        const shortcut = DRAWING_TOOL_SHORTCUTS[def.id] || '';
        button.title = shortcut ? `${tip}（${shortcut}）` : tip;
        button.setAttribute('aria-label', def.label);
        button.dataset.tool = def.id;
        button.classList.add('is-svg');
    }

    private _toggleGroupTool(state: ToolbarGroupState): void {
        if (this.activeIcon && this.activeIcon.div === state.button) {
            this._cancelActiveTool();
            return;
        }
        this._selectGroupTool(state, state.current);
    }

    private _selectGroupTool(state: ToolbarGroupState,
                             def: DrawingToolDef): void {
        let options: Partial<DrawingOptions> | undefined;
        // A1：注解工具不再弹 prompt；先放默认文字，画完直接进入 DOM 原地编辑 ✓
        const defaults: Record<string, string> = {
            anchored_text: '注释',
            arrow_marker: '',
            text: '文本',
            note: '笔记',
            callout: '标注',
            comment: '评论',
        };
        if (Object.prototype.hasOwnProperty.call(defaults, def.id)) {
            options = { text: defaults[def.id] };
            this.pendingTextEdit = true;
        } else {
            this.pendingTextEdit = false;
        }
        state.current = def;
        this._recordRecentTool(def.id);
        this._maybeShowToolTip(def);
        this._paintGroupButton(state.button, def);
        this._setActiveTool(def.type, state.button, options);
    }

    private _setActiveTool(type: new (...args: any[]) => Drawing,
                           button: HTMLDivElement,
                           options?: Partial<DrawingOptions>): void {
        if (this.activeIcon) {
            this.activeIcon.div.classList.remove('active-toolbox-button');
        }
        this.activeIcon = { div: button, group: null as never, type };
        this.activeType = type;
        options = this._withContractDefaults(type, options);
        this.activeOptions = options;
        button.classList.add('active-toolbox-button');
        this.cursorButton?.classList.remove('active-toolbox-button');
        this._drawingTool.stopDrawing();
        this.cursorGuide.setMode('default');
        window.setCursor('crosshair');
        this._drawingTool.beginDrawing(type, options);
    }

    /** O2 三档磁吸：off / weak / strong + 吸附预览圈 ✓ */
    setMagnet(mode: string, weak = 30, strong = 120,
              target = 'ohlc'): void {
        this._drawingTool.setMagnet(mode, weak, strong, target);
    }

    setMagnetExtraPricesSource(
        source: ((param: any) => number[]) | null,
    ): void {
        this._drawingTool.onExtraMagnetPrices = source;
    }

    private _showMagnetPreview(point: { x: number; y: number } | null): void {
        if (!this.magnetPreview) {
            if (!point) return;
            const ring = document.createElement('div');
            ring.className = 'desk-magnet-preview';
            ring.style.display = 'none';
            document.body.appendChild(ring);
            this.magnetPreview = ring;
        }
        const ring = this.magnetPreview;
        if (!point) {
            ring.style.display = 'none';
            return;
        }
        const rect = this.wrapper?.getBoundingClientRect?.();
        ring.style.left = `${Number(rect?.left || 0) + Number(point.x || 0)}px`;
        ring.style.top = `${Number(rect?.top || 0) + Number(point.y || 0)}px`;
        ring.style.display = '';
    }

    setKeepDrawing(on: boolean): void {
        this.keepDrawing = !!on;
    }

    get keepDrawingOn(): boolean {
        return this.keepDrawing;
    }

    /** 浮动设置条只在左键选中画线时显示，悬停不再自动弹出 ✓ */
    private _onWrapperMove = () => {
        if (this.styleBarHover || this.styleBarFocused
                || this.styleBarDropdown) return;
        if (!this.selectedDrawings.size) this._scheduleHideStyleBar();
    }

    private _onWrapperLeave = () => {
        if (!this.styleBarHover && !this.styleBarFocused
                && !this.styleBarDropdown) {
            this._scheduleHideStyleBar();
        }
    }

    private _boxSelectState: { startX: number; startY: number;
        node: HTMLDivElement } | null = null;

    private _syncSelectionFlags(): void {
        for (const drawing of this._drawingTool.drawings) {
            drawing.setSelected?.(this.selectedDrawings.has(drawing));
        }
        this._syncPropsPanel();
    }

    /** Item 16：工具搜索 / 最近使用 / 收藏 / 首次使用引导 ✓ */
    _toolStorage(key: string): string[] {
        try {
            const raw = window.localStorage?.getItem(key);
            const parsed = raw ? JSON.parse(raw) : [];
            return Array.isArray(parsed) ? parsed.map(String) : [];
        } catch { return []; }
    }

    private _saveToolStorage(key: string, values: string[]): void {
        try {
            window.localStorage?.setItem(key, JSON.stringify(values));
        } catch { /* ignore */ }
    }

    /** Item 8：自定义快捷键（带冲突检测）✓ */
    customShortcutMap(): Record<string, string> {
        try {
            const raw = window.localStorage?.getItem(
                'minibt.desk.chart.toolShortcutsCustom');
            const parsed = raw ? JSON.parse(raw) : {};
            return parsed && typeof parsed === 'object' ? parsed : {};
        } catch { return {}; }
    }

    shortcutForTool(id: string): string {
        return this.customShortcutMap()[String(id)]
            || DRAWING_TOOL_SHORTCUTS[String(id)] || '';
    }

    shortcutConflicts(): string[][] {
        const map: Record<string, string> = {
            ...DRAWING_TOOL_SHORTCUTS, ...this.customShortcutMap(),
        };
        const byChord = new Map<string, string[]>();
        for (const [id, chord] of Object.entries(map)) {
            if (!chord) continue;
            const list = byChord.get(chord) || [];
            list.push(id);
            byChord.set(chord, list);
        }
        return [...byChord.values()].filter((ids) => ids.length > 1);
    }

    setCustomShortcut(id: string, chord: string): boolean {
        const clean = String(chord || '').trim();
        if (!clean || !parseShortcutChord(clean)) return false;
        const map = this.customShortcutMap();
        for (const [otherId, otherChord] of Object.entries({
            ...DRAWING_TOOL_SHORTCUTS, ...map,
        })) {
            if (otherId !== String(id) && otherChord === clean) return false;
        }
        map[String(id)] = clean;
        try {
            window.localStorage?.setItem(
                'minibt.desk.chart.toolShortcutsCustom', JSON.stringify(map));
        } catch { /* ignore */ }
        return true;
    }

    resetCustomShortcuts(): void {
        try {
            window.localStorage?.removeItem(
                'minibt.desk.chart.toolShortcutsCustom');
        } catch { /* ignore */ }
    }

    disableToolTips(): void {
        try {
            window.localStorage?.setItem(
                'minibt.desk.chart.toolTipsDisabled', '1');
        } catch { /* ignore */ }
    }

    resetToolTips(): void {
        try {
            window.localStorage?.removeItem('minibt.desk.chart.toolTipsSeen');
            window.localStorage?.removeItem(
                'minibt.desk.chart.toolTipsDisabled');
        } catch { /* ignore */ }
    }

    recentToolIds(): string[] {
        return this._toolStorage('minibt.desk.chart.toolRecent');
    }

    favoriteToolIds(): string[] {
        return this._toolStorage('minibt.desk.chart.toolFavorites');
    }

    toggleFavoriteTool(id: string): boolean {
        const key = 'minibt.desk.chart.toolFavorites';
        const list = this._toolStorage(key);
        const index = list.indexOf(String(id));
        if (index >= 0) list.splice(index, 1);
        else list.unshift(String(id));
        this._saveToolStorage(key, list.slice(0, 30));
        return index < 0;
    }

    private _recordRecentTool(id: string): void {
        const key = 'minibt.desk.chart.toolRecent';
        const list = this._toolStorage(key).filter((item) =>
            item !== String(id));
        list.unshift(String(id));
        this._saveToolStorage(key, list.slice(0, 8));
    }

    private _maybeShowToolTip(def: DrawingToolDef): void {
        try {
            const key = 'minibt.desk.chart.toolTipsSeen';
            const seen = this._toolStorage(key);
            if (seen.includes(def.id)) return;
            seen.push(def.id);
            this._saveToolStorage(key, seen);
            document.body.querySelector('.drawing-tool-tip')?.remove?.();
            const tip = document.createElement('div');
            tip.className = 'drawing-tool-tip';
            const points = (def.type as any)?.requiredPoints ?? 2;
            const mode = (def.type as any)?.multiClick ? '连续点击，双击结束'
                : ((def.type as any)?.freehand ? '按住拖动绘制'
                    : ((def.type as any)?.oneClick ? '单击直接放置'
                        : `依次点击 ${points} 个锚点`));
            tip.textContent = `${def.label}：${mode}；Esc 取消，Shift 约束 / 关闭磁吸`;
            document.body.appendChild(tip);
            window.setTimeout(() => {
                try { tip.remove(); } catch { /* ignore */ }
            }, 2600);
        } catch { /* ignore */ }
    }

    /** Item 16：全部工具搜索面板（Alt+/ 打开）✓ */
    openToolSearch(): HTMLDivElement {
        try { document.body.querySelector('.drawing-tool-search')?.remove?.(); }
        catch { /* ignore */ }
        const panel = document.createElement('div');
        panel.className = 'drawing-tool-search';
        const input = document.createElement('input');
        input.type = 'text';
        input.className = 'drawing-tool-search-input';
        input.placeholder = '搜索画线工具（如 斐波那契 / 仓位 / FVG）…';
        panel.appendChild(input);
        const list = document.createElement('div');
        list.className = 'drawing-tool-search-list';
        panel.appendChild(list);
        const render = () => {
            const query = String(input.value || '').trim().toLowerCase();
            list.textContent = '';
            const matches = (() => {
                if (query) {
                    return DRAWING_TOOLS.filter((def) =>
                        `${def.label} ${def.id} ${def.category} `
                            + `${TOOL_SEARCH_ALIASES[def.id] || ''}`
                            .toLowerCase().includes(query)).slice(0, 40);
                }
                const favs = this.favoriteToolIds();
                const recent = this.recentToolIds();
                const ordered: DrawingToolDef[] = [];
                for (const list of [favs, recent]) {
                    for (const id of list) {
                        const def = DRAWING_TOOLS.find((item) =>
                            item.id === id);
                        if (def && !ordered.includes(def)) ordered.push(def);
                    }
                }
                for (const def of DRAWING_TOOLS) {
                    if (!ordered.includes(def)) ordered.push(def);
                }
                return ordered;
            })();
            if (!query && this.favoriteToolIds().length) {
                const head = document.createElement('div');
                head.className = 'drawing-tool-search-heading';
                head.textContent = '收藏 / 最近使用 / 全部工具';
                list.appendChild(head);
            }
            for (const def of matches) {
                const row = document.createElement('button');
                row.type = 'button';
                row.className = 'drawing-tool-search-row';
                row.dataset.tool = def.id;
                const shortcut = DRAWING_TOOL_SHORTCUTS[def.id] || '';
                row.textContent = `${def.label}`
                    + (shortcut ? `  ${shortcut}` : '');
                row.addEventListener('click', () => {
                    const state = this.groupStates.find((item) =>
                        item.defs.includes(def));
                    if (state) {
                        state.current = def;
                        this._paintGroupButton(state.button, def);
                        this._selectGroupTool(state, def);
                    }
                    try { panel.remove(); } catch { /* ignore */ }
                });
                list.appendChild(row);
            }
        };
        input.addEventListener('input', render);
        render();
        document.body.appendChild(panel);
        try { input.focus?.(); } catch { /* ignore */ }
        return panel;
    }

    setPriceTick(tick: number): void {
        const value = Number(tick);
        this.priceTick = Number.isFinite(value) && value > 0 ? value : 0;
    }

    /** Item 3：键盘方向键微调 ✓ */
    nudgeSelection(logicalStep: number, priceStep: number): boolean {
        const targets = this._styleTargets();
        if (!targets.length) return false;
        if (!logicalStep && !priceStep) return false;
        for (const drawing of targets) {
            drawing.translateBy(Number(logicalStep) || 0,
                Number(priceStep) || 0);
        }
        this.saveDrawings();
        this._syncStyleBar();
        this._syncPropsPanel();
        return true;
    }

    /** Item 3：Ctrl+D 原地复制选中画线（复制品成为新选中）✓ */
    duplicateSelectionInPlace(): number {
        const targets = this._styleTargets();
        if (!targets.length) return 0;
        const items = targets.map((drawing) => this.drawingDataOf(drawing));
        const created: Drawing[] = [];
        for (const item of items) {
            const clone: Record<string, any> = {
                ...item,
                id: newDrawingId(),
                points: (item.points || []).map((point: any) =>
                    point && typeof point === 'object' ? { ...point } : point),
                options: { ...(item.options || {}) },
            };
            if (this.addDrawingData(clone, { silent: true })) {
                const drawing = this._drawingTool.drawings[
                    this._drawingTool.drawings.length - 1];
                if (drawing) created.push(drawing);
            }
        }
        if (created.length) {
            this.selectedDrawings.clear();
            for (const drawing of created) this.selectedDrawings.add(drawing);
            this._syncSelectionFlags();
            this._showStyleBar(created[created.length - 1]);
            this.saveDrawings();
            this._syncStyleBar();
        }
        return created.length;
    }

    /** Item 3：复制 / 粘贴画线样式（Ctrl+Shift+C / V）✓ */
    copySelectedStyle(drawing?: Drawing | null): boolean {
        const target = drawing || this._styleTargets()[0];
        if (!target) return false;
        const options = target._options as any;
        const snapshot: Record<string, any> = {};
        for (const key of ['lineColor', 'lineStyle', 'width',
            'fillColor', 'fillOpacity', 'textColor', 'backgroundColor',
            'fontSize', 'fontWeight', 'fontStyle', 'levelStyles',
            'showLabels', 'labelFormat']) {
            if (options[key] !== undefined) snapshot[key] = options[key];
        }
        if ((target as any)._styleOpacity !== undefined) {
            snapshot._styleOpacity = (target as any)._styleOpacity;
        }
        snapshot._baseLineColor = (target as any)._baseLineColor;
        try {
            window.localStorage?.setItem(
                'minibt.desk.chart.drawingStyleClipboard',
                JSON.stringify(snapshot));
        } catch { /* ignore */ }
        return true;
    }

    pasteStyleToSelection(drawing?: Drawing | null): number {
        let snapshot: Record<string, any> | null = null;
        try {
            const raw = window.localStorage?.getItem(
                'minibt.desk.chart.drawingStyleClipboard');
            if (raw) snapshot = JSON.parse(raw);
        } catch { snapshot = null; }
        if (!snapshot) return 0;
        const targets = drawing ? [drawing] : this._styleTargets();
        if (!targets.length) return 0;
        const patch: Record<string, any> = {};
        for (const key of ['lineColor', 'lineStyle', 'width',
            'fillColor', 'fillOpacity', 'textColor', 'backgroundColor',
            'fontSize', 'fontWeight', 'fontStyle', 'levelStyles',
            'showLabels', 'labelFormat']) {
            if (snapshot[key] !== undefined) patch[key] = snapshot[key];
        }
        for (const target of targets) {
            if (snapshot._styleOpacity !== undefined) {
                (target as any)._styleOpacity = snapshot._styleOpacity;
            }
            if (snapshot._baseLineColor !== undefined) {
                (target as any)._baseLineColor = snapshot._baseLineColor;
            }
            target.applyOptions(patch as any);
        }
        this.saveDrawings();
        this._syncStyleBar();
        this._syncPropsPanel();
        return targets.length;
    }

    /** Item 3：Alt+↑/↓ 层级上移 / 下移一层 ✓ */
    moveSelectionLayer(direction: 1 | -1): boolean {
        const targets = this._styleTargets();
        if (!targets.length) return false;
        const list = direction > 0 ? targets : targets.slice().reverse();
        let moved = false;
        for (const target of list) {
            moved = (direction > 0
                ? this._drawingTool.moveForward(target)
                : this._drawingTool.moveBackward(target)) || moved;
        }
        if (moved) this.saveDrawings();
        return moved;
    }

    /** Item 8/2：选中画线属性（多选混合态 + 可编辑）✓ */
    selectionProperties(): {
        count: number; mixed: boolean;
        rows: Array<{ label: string; value: string; key?: string;
            editable?: boolean; type?: string; raw?: any;
            pointIndex?: number; field?: string }>;
    } {
        const targets = this._styleTargets();
        const rows: Array<{ label: string; value: string; key?: string;
            editable?: boolean; type?: string; raw?: any;
            pointIndex?: number; field?: string }> = [];
        if (!targets.length) return { count: 0, mixed: false, rows };
        let mixed = false;
        const unique = (values: string[]): string => {
            const set = new Set(values);
            if (set.size <= 1) return values[0] ?? '--';
            mixed = true;
            return '混合';
        };
        const edit = (label: string, value: string, key: string,
                      type: string, raw?: any) => {
            rows.push({ label, value, key, editable: true, type,
                raw: value === '混合' ? undefined : raw });
        };
        const enabled = targets.filter((d) => d.visible !== false);
        const first = targets[0];
        const typeLabel = (drawing: Drawing): string =>
            DRAWING_TYPE_LABELS[String(drawing._type || '')]
            || String(drawing._type || '画线');
        rows.push({ label: '选中', value: `${targets.length} 条` });
        rows.push({ label: '类型', value: unique(targets.map(typeLabel)) });
        if (targets.length === 1) {
            rows.push({ label: 'ID', value: String((first as any)._id || '--') });
            const points = (first.points || []).filter(Boolean);
            const pts = points.slice(0, 6).map((point: any) => {
                const logical = Number(point.logical);
                const price = Number(point.price);
                return `L${Number.isFinite(logical) ? logical.toFixed(1) : '--'}`
                    + ` @ ${Number.isFinite(price) ? price.toPrecision(6).replace(/\.?0+$/, '') : '--'}`;
            });
            rows.push({ label: '锚点', value: pts.join('  |  ') || '--' });
            points.slice(0, 8).forEach((point: any, index: number) => {
                rows.push({ label: `锚点 ${index + 1} logical`,
                    value: String(point.logical), key: 'anchor',
                    editable: true, type: 'number',
                    pointIndex: index, field: 'logical', raw: point.logical });
                rows.push({ label: `锚点 ${index + 1} price`,
                    value: String(point.price), key: 'anchor',
                    editable: true, type: 'number',
                    pointIndex: index, field: 'price', raw: point.price });
                rows.push({ label: `锚点 ${index + 1} time`,
                    value: point.time === null || point.time === undefined
                        ? '' : String(point.time),
                    key: 'anchor', editable: true, type: 'text',
                    pointIndex: index, field: 'time',
                    raw: point.time ?? '' });
            });
            if (isEditableTextType(String(first._type || ''))) {
                edit('文字', String((first._options as any)?.text ?? ''),
                    'text', 'textarea',
                    String((first._options as any)?.text ?? ''));
            }
        }
        edit('名称', unique(targets.map((d) =>
            String((d._options as any)?.name || ''))), 'name', 'text',
            String((first._options as any)?.name || ''));
        const colorValues = targets.map((d) => {
            const raw = String(d._options.lineColor || '');
            const base = String((d as any)._baseLineColor || raw);
            if (/^#[0-9a-f]{3,6}$/i.test(base)) return this._hexColor(base);
            const parsed = this._parseColor(raw);
            if (!parsed) return '#1E80F0';
            const hex = (value: number) => value.toString(16)
                .padStart(2, '0');
            return `#${hex(parsed.r)}${hex(parsed.g)}${hex(parsed.b)}`;
        });
        edit('颜色', unique(colorValues), 'lineColor', 'color', colorValues[0]);
        const styleValues = targets.map((d) =>
            String(Number(d._options.lineStyle ?? 0)));
        edit('线型', unique(styleValues), 'lineStyle', 'select',
            Number(styleValues[0]));
        const widthValues = targets.map((d) =>
            `${Number(d._options.width) || 2}px`);
        edit('线宽', unique(widthValues), 'width', 'number',
            Number(first._options.width) || 2);
        const opacityValues = targets.map((d) => {
            const parsed = this._parseColor(String(d._options.lineColor || ''));
            return Math.round(Number((d as any)._styleOpacity
                ?? parsed?.a ?? 1) * 100) / 100;
        });
        edit('透明度',
            unique(opacityValues.map((v) => `${Math.round(v * 100)}%`)),
            'opacity', 'number', opacityValues[0]);
        const fillValues = targets.map((d) =>
            Math.round(Number((d._options as any).fillOpacity ?? 1) * 100) / 100);
        edit('填充透明度',
            unique(fillValues.map((v) => `${Math.round(v * 100)}%`)),
            'fillOpacity', 'number', fillValues[0]);
        const lockValues = targets.map((d) => d.locked ? '是' : '否');
        edit('锁定', unique(lockValues), 'locked', 'checkbox',
            targets.every((d) => d.locked));
        const syncValues = targets.map((d) =>
            (d as any)._sync === 'layout' ? '是' : '否');
        edit('布局同步', unique(syncValues), 'sync', 'checkbox',
            targets.every((d) => (d as any)._sync === 'layout'));
        const visibleValues = targets.map((d) =>
            d.visible !== false ? '是' : '否');
        edit('可见', unique(visibleValues), 'visible', 'checkbox',
            targets.every((d) => d.visible !== false));
        rows.push({ label: '当前可见数',
            value: `${enabled.length}/${targets.length}` });
        rows.push({ label: '周期可见性', value: unique(targets.map((d) =>
            serializeVisibility((d._options as any)?.visibility)
            || '全部周期')) });
        const stats = targets.length === 1
            ? this.drawingEventStats(first)?.summary || '' : '';
        if (stats) rows.push({ label: '事件统计', value: stats });
        return { count: targets.length, mixed, rows };
    }

    private _syncPropsPanel(): void {
        try {
            if (!this.propsPanelOpen) {
                if (this.propsPanel) this.propsPanel.style.display = 'none';
                return;
            }
            this._renderPropsPanel();
        } catch { /* ignore */ }
    }

    /** 打开旧属性面板；传入鼠标坐标时按鼠标位置显示 ✓ */
    openPropsPanel(at?: { x: number; y: number } | null): HTMLDivElement | null {
        if (!this._styleTargets().length) return null;
        this.propsPanelOpen = true;
        this.propsPanelAt = at && Number.isFinite(Number(at.x))
            && Number.isFinite(Number(at.y))
            ? { x: Number(at.x), y: Number(at.y) } : null;
        try { this.inspectorPanel?.remove?.(); } catch { /* ignore */ }
        this.inspectorPanel = null;
        try { this._renderPropsPanel(); } catch { /* ignore */ }
        return this.propsPanel;
    }

    closePropsPanel(): void {
        this.propsPanelOpen = false;
        this.propsPanelAt = null;
        if (this.propsPanel) this.propsPanel.style.display = 'none';
    }

    /** Item 2：属性栏 / 右键编辑写回单条或多选 ✓ */
    setSelectionProperty(key: string, value: any,
                         extra?: { pointIndex?: number; field?: string }): boolean {
        const targets = this._styleTargets();
        if (!targets.length) return false;
        let changed = false;
        for (const drawing of targets) {
            const options: any = { ...(drawing._options as any) };
            if (key === 'name') {
                const clean = String(value ?? '').trim();
                if (clean) options.name = clean; else delete options.name;
                (drawing as any)._options = options;
                drawing.refresh?.();
                changed = true;
            } else if (key === 'text') {
                drawing.applyOptions({ text: String(value ?? '') } as any);
                changed = true;
            } else if (key === 'lineColor') {
                const color = this._hexColor(String(value || '#1E80F0'));
                const alpha = Number((drawing as any)._styleOpacity ?? 1);
                (drawing as any)._baseLineColor = color;
                drawing.applyOptions({ lineColor: alpha < 1
                    ? this._withAlpha(color, alpha) : color } as any);
                changed = true;
            } else if (key === 'lineStyle') {
                drawing.applyOptions({ lineStyle:
                    Math.max(0, Math.min(4, Number(value) || 0)) as any });
                changed = true;
            } else if (key === 'width') {
                drawing.applyOptions({ width: Math.max(1,
                    Math.min(12, Number(value) || 2)) } as any);
                changed = true;
            } else if (key === 'opacity') {
                const alpha = Math.max(0.05, Math.min(1,
                    Number(value) || 1));
                const base = String((drawing as any)._baseLineColor
                    || drawing._options.lineColor || '#1E80F0');
                (drawing as any)._styleOpacity = alpha;
                drawing.applyOptions({ lineColor:
                    this._withAlpha(base, alpha) } as any);
                changed = true;
            } else if (key === 'fillOpacity') {
                drawing.applyOptions({ fillOpacity: Math.max(0.05,
                    Math.min(1, Number(value) || 1)) } as any);
                changed = true;
            } else if (key === 'locked') {
                drawing.setLocked?.(!!value);
                changed = true;
            } else if (key === 'sync') {
                if (value) (drawing as any)._sync = 'layout';
                else delete (drawing as any)._sync;
                changed = true;
            } else if (key === 'visible') {
                drawing.setHidden?.(!value);
                changed = true;
            } else if (key === 'anchor' && extra) {
                const point = (drawing.points || [])[
                    Number(extra.pointIndex) || 0] as any;
                if (!point) continue;
                const field = String(extra.field || '');
                if (field === 'time') {
                    const text = String(value ?? '').trim();
                    point.time = text === '' ? null : text;
                    changed = true;
                } else {
                    const numeric = Number(value);
                    if (!Number.isFinite(numeric)) continue;
                    if (field === 'logical') {
                        this._setPointLogicalPrice(drawing, point, numeric,
                            Number(point.price));
                    } else if (field === 'price') {
                        this._setPointLogicalPrice(drawing, point,
                            Number(point.logical), numeric);
                    }
                    changed = true;
                }
                drawing.refresh?.();
            }
        }
        if (changed) {
            this.saveDrawings();
            this._syncStyleBar();
            this._syncPropsPanel();
        }
        return changed;
    }

    /** Item 4：锚点坐标编辑弹窗（右键菜单入口）✓ */
    private _openPointEditor(drawing: Drawing | null,
                             pointIndex = 0): HTMLDivElement | null {
        if (!drawing) return null;
        const point = (drawing.points || [])[pointIndex] as any;
        if (!point) return null;
        try { document.body.querySelector('.drawing-point-editor')?.remove?.(); }
        catch { /* ignore */ }
        const panel = document.createElement('div');
        panel.className = 'drawing-point-editor';
        const title = document.createElement('div');
        title.className = 'drawing-point-editor-title';
        title.textContent = `编辑锚点 ${pointIndex + 1}`;
        panel.appendChild(title);
        const inputs: Record<string, HTMLInputElement> = {};
        for (const [field, value] of [
            ['logical', point.logical], ['price', point.price],
            ['time', point.time ?? ''],
        ] as Array<[string, any]>) {
            const row = document.createElement('label');
            row.className = 'drawing-point-editor-row';
            const label = document.createElement('span');
            label.textContent = field;
            const input = document.createElement('input');
            input.className = 'drawing-settings-input '
                + `drawing-point-${field}`;
            input.type = field === 'time' ? 'text' : 'number';
            input.step = 'any';
            input.value = String(value ?? '');
            inputs[field] = input;
            row.append(label, input);
            panel.appendChild(row);
        }
        const actions = document.createElement('div');
        actions.className = 'drawing-point-editor-actions';
        const save = document.createElement('button');
        save.type = 'button';
        save.className = 'drawing-point-save';
        save.textContent = '保存';
        save.addEventListener('click', () => {
            this.applyPointEdit(drawing, pointIndex, {
                logical: Number(inputs.logical.value),
                price: Number(inputs.price.value),
                time: inputs.time.value,
            });
            try { panel.remove(); } catch { /* ignore */ }
        });
        const cancel = document.createElement('button');
        cancel.type = 'button';
        cancel.className = 'drawing-point-cancel';
        cancel.textContent = '取消';
        cancel.addEventListener('click', () => {
            try { panel.remove(); } catch { /* ignore */ }
        });
        actions.append(save, cancel);
        panel.appendChild(actions);
        document.body.appendChild(panel);
        return panel;
    }

    /** Item 4：精确编辑某条画线的锚点 ✓ */
    applyPointEdit(drawing: Drawing, pointIndex: number,
                   fields: { logical?: number; price?: number;
                       time?: string | number | null }): boolean {
        const point = (drawing.points || [])[pointIndex] as any;
        if (!point) return false;
        if (fields.logical !== undefined && Number.isFinite(Number(fields.logical))) {
            this._setPointLogicalPrice(drawing, point, Number(fields.logical),
                Number(fields.price ?? point.price));
        }
        if (fields.price !== undefined && Number.isFinite(Number(fields.price))) {
            this._setPointLogicalPrice(drawing, point,
                Number(fields.logical ?? point.logical), Number(fields.price));
        }
        if (fields.time !== undefined) {
            const text = String(fields.time ?? '').trim();
            point.time = text === '' ? null
                : (Number.isFinite(Number(text)) ? Number(text) : text);
        }
        drawing.refresh?.();
        this.saveDrawings();
        this._syncStyleBar();
        this._syncPropsPanel();
        return true;
    }

    private _renderPropsPanel(): void {
        if (!this.propsPanelOpen) {
            if (this.propsPanel) this.propsPanel.style.display = 'none';
            return;
        }
        const props = this.selectionProperties();
        if (!props.count) {
            this.propsPanelOpen = false;
            if (this.propsPanel) this.propsPanel.style.display = 'none';
            return;
        }
        if (!this.propsPanel) {
            const panel = document.createElement('div');
            panel.className = 'drawing-props-panel';
            document.body.appendChild(panel);
            this.propsPanel = panel;
        }
        const panel = this.propsPanel;
        panel.textContent = '';
        const head = document.createElement('div');
        head.className = 'drawing-props-title';
        head.textContent = `画线属性 · 已选 ${props.count} 条`
            + (props.mixed ? '（混合）' : '');
        const close = document.createElement('button');
        close.type = 'button';
        close.className = 'drawing-props-close';
        close.textContent = '×';
        close.title = '关闭属性面板';
        close.addEventListener('click', () => this.closePropsPanel());
        head.appendChild(close);
        panel.appendChild(head);
        for (const row of props.rows) {
            const line = document.createElement('div');
            line.className = 'drawing-props-row';
            const key = document.createElement('span');
            key.className = 'drawing-props-label';
            key.textContent = row.label;
            if (row.editable) {
                line.classList.add('drawing-props-editable');
                line.dataset.prop = String(row.key || '');
                const commit = (raw: any): void => {
                    let value = raw;
                    if (row.value === '混合'
                            && String(raw ?? '').trim() === '') return;
                    if (row.type === 'number') {
                        const fn = (window as any).__evalPropFormula;
                        const parsed = fn
                            ? fn(String(raw ?? ''),
                                Number(row.raw ?? 0),
                                { tick: this.priceTick > 0
                                    ? this.priceTick : 1 })
                            : Number(raw);
                        if (parsed === null || parsed === undefined
                                || !Number.isFinite(Number(parsed))) return;
                        value = Number(parsed);
                    }
                    this.setSelectionProperty(String(row.key), value, {
                        pointIndex: row.pointIndex, field: row.field,
                    });
                };
                const bindScrub = (input: HTMLInputElement,
                                   step: number): void => {
                    let dragging = false;
                    let lastX = 0;
                    let startValue = 0;
                    input.addEventListener('pointerdown', (event: any) => {
                        if (input.readOnly || step <= 0) return;
                        dragging = true;
                        lastX = Number(event.clientX || 0);
                        startValue = Number(input.value) || 0;
                    });
                    const move = (event: any) => {
                        if (!dragging) return;
                        const dx = Number(event.clientX || 0) - lastX;
                        if (!dx) return;
                        const next = startValue + dx * step;
                        input.value = String(Math.round(next * 1e6) / 1e6);
                        commit(input.value);
                        startValue = Number(input.value) || startValue;
                        lastX = Number(event.clientX || 0);
                    };
                    const up = () => { dragging = false; };
                    try {
                        document.addEventListener('pointermove', move);
                        document.addEventListener('pointerup', up);
                    } catch { /* ignore */ }
                };
                if (row.type === 'checkbox') {
                    const input = document.createElement('input');
                    input.type = 'checkbox';
                    input.className = 'drawing-props-input';
                    input.checked = !!row.raw;
                    input.addEventListener('change', () =>
                        commit(!!input.checked));
                    line.append(key, input);
                } else if (row.type === 'select') {
                    const select = document.createElement('select');
                    select.className = 'drawing-props-input';
                    for (const [value, label] of [
                        ['0', '实线'], ['1', '点线'], ['2', '虚线'],
                        ['3', '长虚线'], ['4', '稀疏点线'],
                    ]) {
                        const option = document.createElement('option');
                        option.value = value;
                        option.textContent = label;
                        select.appendChild(option);
                    }
                    select.value = String(row.raw ?? 0);
                    select.addEventListener('change', () =>
                        commit(select.value));
                    line.append(key, select);
                } else if (row.type === 'textarea') {
                    const area = document.createElement('textarea');
                    area.className = 'drawing-props-input';
                    area.rows = 2;
                    area.value = String(row.raw ?? '');
                    area.placeholder = row.value === '混合' ? '混合' : '';
                    area.addEventListener('change', () => commit(area.value));
                    line.append(key, area);
                } else {
                    const input = document.createElement('input');
                    input.className = 'drawing-props-input';
                    input.type = row.type === 'color' ? 'color'
                        : (row.type === 'number' ? 'number' : 'text');
                    if (row.type === 'number') {
                        input.step = row.key === 'opacity'
                            || row.key === 'fillOpacity' ? '0.05' : '1';
                        if (row.key === 'opacity' || row.key === 'fillOpacity') {
                            input.min = '0.05';
                            input.max = '1';
                        }
                    }
                    if (row.type === 'color') {
                        input.value = /^#[0-9a-f]{6}$/i.test(String(row.raw || ''))
                            ? String(row.raw) : '#1E80F0';
                    } else {
                        input.value = row.raw === undefined
                            ? '' : String(row.raw);
                        if (row.value === '混合') input.placeholder = '混合';
                    }
                    input.addEventListener('change', () => commit(input.value));
                    line.append(key, input);
                }
            } else {
                const value = document.createElement('span');
                value.className = 'drawing-props-value';
                value.textContent = row.value;
                line.append(key, value);
            }
            panel.appendChild(line);
        }
        panel.style.display = '';
        try {
            const rect = this.wrapper?.getBoundingClientRect?.();
            const width = 248;
            const height = panel.offsetHeight || 260;
            const at = this.propsPanelAt;
            if (at) {
                panel.style.left = `${Math.max(8, Math.min(
                    at.x + 2, Number(window.innerWidth || 1200) - width - 8))}px`;
                panel.style.top = `${Math.max(8, Math.min(
                    at.y + 2, Number(window.innerHeight || 800) - height - 8))}px`;
            } else if (rect && Number(rect.width) > 0) {
                panel.style.left = `${Math.max(8, Math.min(
                    Number(rect.right) - width - 12,
                    Number(window.innerWidth || 1200) - width - 8))}px`;
                panel.style.top = `${Math.max(8, Math.min(
                    Number(rect.top) + 54,
                    Number(window.innerHeight || 800) - height - 8))}px`;
            } else {
                panel.style.left = '300px';
                panel.style.top = '80px';
            }
        } catch { /* ignore */ }
    }

    private _setPointLogicalPrice(drawing: Drawing, point: any,
        logical: number, price: number): void {
        if (!point || !Number.isFinite(logical) || !Number.isFinite(price)) {
            return;
        }
        point.logical = logical as any;
        point.price = price;
        try {
            const bar = (drawing as any).series?.dataByIndex?.(
                Math.round(logical));
            if (bar?.time !== undefined && bar?.time !== null) {
                point.time = bar.time;
            }
        } catch { /* ignore */ }
    }

    /** Item 9：多选缩放（绕组中心）✓ */
    scaleSelected(factor: number): boolean {
        const scale = Number(factor);
        if (!Number.isFinite(scale) || scale <= 0.05 || scale > 20) return false;
        const targets = this._styleTargets();
        if (!targets.length) return false;
        let minL = Infinity, maxL = -Infinity;
        let minP = Infinity, maxP = -Infinity;
        for (const drawing of targets) {
            for (const point of drawing.points || []) {
                if (!point) continue;
                const l = Number(point.logical), p = Number(point.price);
                if (!Number.isFinite(l) || !Number.isFinite(p)) continue;
                minL = Math.min(minL, l); maxL = Math.max(maxL, l);
                minP = Math.min(minP, p); maxP = Math.max(maxP, p);
            }
        }
        if (!Number.isFinite(minL) || !Number.isFinite(minP)) return false;
        if (Math.abs(scale - 1) < 1e-9) return false;
        const centerL = (minL + maxL) / 2;
        const centerP = (minP + maxP) / 2;
        for (const drawing of targets) {
            for (const point of drawing.points || []) {
                if (!point) continue;
                const l = Number(point.logical), p = Number(point.price);
                if (!Number.isFinite(l) || !Number.isFinite(p)) continue;
                this._setPointLogicalPrice(drawing, point,
                    centerL + (l - centerL) * scale,
                    centerP + (p - centerP) * scale);
            }
            drawing.refresh();
        }
        this.saveDrawings();
        this._syncStyleBar();
        this._syncPropsPanel();
        return true;
    }

    /** Item 9：多选旋转（像素空间绕组中心旋转）✓ */
    rotateSelected(degrees: number): boolean {
        const deg = Number(degrees);
        if (!Number.isFinite(deg) || Math.abs(deg) < 1e-6) return false;
        const targets = this._styleTargets();
        if (!targets.length) return false;
        const ref = targets[0];
        let ts: any, series: any;
        try {
            ts = ref.chart.timeScale();
            series = ref.series;
        } catch { return false; }
        const coords: Array<{ drawing: Drawing; point: any;
            x: number; y: number }> = [];
        for (const drawing of targets) {
            for (const point of drawing.points || []) {
                if (!point) continue;
                try {
                    const x = Number(point.time
                        ? ts.timeToCoordinate(
                            chartTimeOf(drawing.chart, point.time))
                        : ts.logicalToCoordinate(point.logical));
                    const y = Number(series.priceToCoordinate(point.price));
                    if (Number.isFinite(x) && Number.isFinite(y)) {
                        coords.push({ drawing, point, x, y });
                    }
                } catch { /* ignore */ }
            }
        }
        if (!coords.length) return false;
        const cx = coords.reduce((sum, item) => sum + item.x, 0)
            / coords.length;
        const cy = coords.reduce((sum, item) => sum + item.y, 0)
            / coords.length;
        const rad = deg * Math.PI / 180;
        const cos = Math.cos(rad), sin = Math.sin(rad);
        for (const item of coords) {
            const dx = item.x - cx, dy = item.y - cy;
            const nx = cx + dx * cos - dy * sin;
            const ny = cy + dx * sin + dy * cos;
            try {
                const logical = Number(ts.coordinateToLogical(nx));
                const price = Number(series.coordinateToPrice(ny));
                this._setPointLogicalPrice(item.drawing, item.point,
                    logical, price);
            } catch { /* ignore */ }
        }
        for (const drawing of targets) drawing.refresh();
        this.saveDrawings();
        this._syncStyleBar();
        this._syncPropsPanel();
        return true;
    }

    /** Item 9：复制选中画线并按网格排列（含原组为 0,0）✓ */
    duplicateSelectionGrid(rows = 2, cols = 2,
                           gapLogical?: number): number {
        const r = Math.max(1, Math.floor(Number(rows) || 1));
        const c = Math.max(1, Math.floor(Number(cols) || 1));
        if (r * c <= 1) return 0;
        const targets = this._styleTargets();
        if (!targets.length) return 0;
        let minL = Infinity, maxL = -Infinity;
        let minP = Infinity, maxP = -Infinity;
        for (const drawing of targets) {
            for (const point of drawing.points || []) {
                if (!point) continue;
                const l = Number(point.logical), p = Number(point.price);
                if (!Number.isFinite(l) || !Number.isFinite(p)) continue;
                minL = Math.min(minL, l); maxL = Math.max(maxL, l);
                minP = Math.min(minP, p); maxP = Math.max(maxP, p);
            }
        }
        if (!Number.isFinite(minL) || !Number.isFinite(minP)) return 0;
        const width = Math.max(1, maxL - minL);
        const height = Math.max(1e-6, maxP - minP);
        const stepL = width + (gapLogical !== undefined
            ? Number(gapLogical) || 0 : Math.max(1, width * 0.15));
        const stepP = height * 1.2;
        const items = targets.map((drawing) => this.drawingDataOf(drawing));
        let count = 0;
        for (let row = 0; row < r; row += 1) {
            for (let col = 0; col < c; col += 1) {
                if (row === 0 && col === 0) continue;
                for (const item of items) {
                    const cloned: Record<string, any> = {
                        ...item,
                        points: (item.points || []).map((raw: any) => {
                            if (!raw || typeof raw !== 'object') return raw;
                            const point = { ...raw };
                            if (typeof point.logical === 'number') {
                                point.logical += col * stepL;
                            }
                            if (typeof point.price === 'number') {
                                point.price -= row * stepP;
                            }
                            return point;
                        }),
                        options: { ...(item.options || {}) },
                    };
                    delete cloned.id;
                    delete cloned.hidden;
                    cloned.id = newDrawingId();
                    if (this.addDrawingData(cloned, { silent: true })) {
                        count += 1;
                    }
                }
            }
        }
        if (count) {
            this.saveDrawings();
            this._syncStyleBar();
            this._syncPropsPanel();
        }
        return count;
    }

    /** O4 多选整体拖动：选中多条时拖动任一条，其余同步平移 ✓ */

    /** pointerdown / contextmenu 直接按屏幕坐标命中当前 ToolBox 的画线 ✓ */
    private _pickDrawingAtPointer(event: any): Drawing | null {
        const target = event?.target as Element | null;
        try {
            if (target && typeof target.closest === 'function'
                    && target.closest('.drawing-style-bar, .context-menu,'
                        + ' .drawing-props-panel, .drawing-style-presets-dialog,'
                        + ' .drawing-group-menu, .drawing-snap-settings,'
                        + ' .drawing-settings-panel, .drawing-tool-search')) {
                return null;
            }
        } catch { /* ignore */ }
        const x = Number(event?.clientX);
        const y = Number(event?.clientY);
        if (!Number.isFinite(x) || !Number.isFinite(y)) return null;
        try {
            const tool: any = this._drawingTool;
            const hit = tool?.activateHoverAtClientPoint?.(x, y);
            if (hit && tool.drawings?.includes?.(hit)) return hit;
        } catch { /* ignore */ }
        return null;
    }

    private _onWrapperPointerDown = (event: PointerEvent) => {
        const direct = this._pickDrawingAtPointer(event);
        const hovered = direct || Drawing.hoveredObject;
        const isLeftClick = event.button === 0 || event.button === undefined;
        if (!isLeftClick) return;
        if (event.shiftKey && hovered
                && this._drawingTool.drawings.includes(hovered)) {
            event.preventDefault();
            event.stopPropagation();
            if (this.selectedDrawings.has(hovered)) {
                this.selectedDrawings.delete(hovered);
            } else {
                this.selectedDrawings.add(hovered);
            }
            this._syncSelectionFlags();
            if (this.selectedDrawings.has(hovered)) {
                this._showStyleBar(hovered);
            } else if (!this.selectedDrawings.size) {
                this._hideStyleBarNow();
            } else {
                this._syncStyleBar();
            }
            return;
        }
        if (!event.shiftKey && hovered
                && this._drawingTool.drawings.includes(hovered)) {
            // 左键点击画线才显示悬浮设置条（悬停不弹出）✓
            this.selectedDrawings.clear();
            this.selectedDrawings.add(hovered);
            this._syncSelectionFlags();
            this._showStyleBar(hovered);
            return;
        }
        if (event.shiftKey && !hovered && (event.button === 0
                || event.button === undefined)) {
            event.preventDefault?.();
            event.stopPropagation?.();
            const rect = this.wrapper?.getBoundingClientRect?.();
            const startX = Number(event.clientX || 0);
            const startY = Number(event.clientY || 0);
            const node = document.createElement('div');
            node.className = 'desk-box-select';
            node.style.left = `${startX}px`;
            node.style.top = `${startY}px`;
            node.style.width = '0px';
            node.style.height = '0px';
            document.body.appendChild(node);
            this._boxSelectState = { startX, startY, node };
            const onMove = (move: PointerEvent) => {
                const state = this._boxSelectState;
                if (!state) return;
                const x = Number(move.clientX || 0);
                const y = Number(move.clientY || 0);
                state.node.style.left = `${Math.min(state.startX, x)}px`;
                state.node.style.top = `${Math.min(state.startY, y)}px`;
                state.node.style.width = `${Math.abs(x - state.startX)}px`;
                state.node.style.height = `${Math.abs(y - state.startY)}px`;
            };
            const onUp = (up: PointerEvent) => {
                const state = this._boxSelectState;
                this._boxSelectState = null;
                window.removeEventListener?.('pointermove', onMove);
                window.removeEventListener?.('pointerup', onUp);
                try { state?.node.remove(); } catch { /* ignore */ }
                if (!state || !rect) return;
                const x = Number(up.clientX || 0) - Number(rect.left || 0);
                const y = Number(up.clientY || 0) - Number(rect.top || 0);
                this.selectDrawingsInRect({
                    left: state.startX - Number(rect.left || 0),
                    top: state.startY - Number(rect.top || 0),
                    right: x, bottom: y,
                }, !!(up as any).shiftKey === false && false);
            };
            try {
                window.addEventListener?.('pointermove', onMove as any);
                window.addEventListener?.('pointerup', onUp as any);
            } catch { /* ignore */ }
            return;
        }
        if (!hovered && this.selectedDrawings.size) {
            this.selectedDrawings.clear();
            this._syncSelectionFlags();
            this._hideStyleBarNow();
        }
    }

    private _onDocumentKey = (event: KeyboardEvent) => {
        const target = event.target as HTMLElement | null;
        const tag = String(target?.tagName || '').toUpperCase();
        const typing = tag === 'INPUT' || tag === 'TEXTAREA'
            || tag === 'SELECT'
            || (target as HTMLElement | null)?.isContentEditable === true;
        const codeName = String(event.code || '');
        if ((event.metaKey || event.ctrlKey) && event.shiftKey
                && !event.altKey && !typing) {
            if (codeName === 'KeyC' && this._styleTargets().length) {
                event.preventDefault();
                if (this.copySelectedStyle()) this._flashStyleBar('已复制样式');
                return;
            }
            if (codeName === 'KeyV' && this._boxActive()) {
                const count = this.pasteStyleToSelection();
                if (count) {
                    event.preventDefault();
                    this._flashStyleBar(`已粘贴样式 ${count}`);
                }
                return;
            }
        }
        if ((event.metaKey || event.ctrlKey) && !event.altKey
                && !event.shiftKey && !typing) {
            const code = String(event.code || '');
            if (code === 'KeyD' && this._styleTargets().length) {
                event.preventDefault();
                this.duplicateSelectionInPlace();
                return;
            }
            if (code === 'KeyA' && this._boxActive()) {
                event.preventDefault();
                this.selectAll();
                return;
            }
            if (code === 'KeyC' && this._styleTargets().length) {
                event.preventDefault();
                this.copySelection();
                return;
            }
            if (code === 'KeyV' && this._boxActive()) {
                if (this.pasteClipboard() > 0) {
                    event.preventDefault();
                }
                return;
            }
        }
        if (!typing && this._styleTargets().length && !event.ctrlKey
                && !event.metaKey && String(codeName).startsWith('Arrow')) {
            const code = String(codeName);
            if (event.altKey && (code === 'ArrowUp' || code === 'ArrowDown')) {
                event.preventDefault();
                this.moveSelectionLayer(code === 'ArrowUp' ? 1 : -1);
                return;
            }
            const mult = event.shiftKey ? 10 : (event.altKey ? 0.1 : 1);
            const first = this._styleTargets()[0];
            const firstPrice = Math.abs(Number((first.points || [])
                .find((p: any) => p && Number.isFinite(Number(p.price)))
                ?.price || 1)) || 1;
            const stepPrice = this.priceTick > 0 ? this.priceTick
                : Math.max(firstPrice * 0.001, 1e-6);
            if (code === 'ArrowLeft') {
                event.preventDefault();
                this.nudgeSelection(-1 * mult, 0);
                return;
            }
            if (code === 'ArrowRight') {
                event.preventDefault();
                this.nudgeSelection(1 * mult, 0);
                return;
            }
            if (code === 'ArrowUp') {
                event.preventDefault();
                this.nudgeSelection(0, stepPrice * mult);
                return;
            }
            if (code === 'ArrowDown') {
                event.preventDefault();
                this.nudgeSelection(0, -stepPrice * mult);
                return;
            }
        }
        if (event.key !== 'Escape') return;
        if (this.textEditor) return;
        if (this._drawingTool.isBusy()) {
            event.preventDefault?.();
            this._drawingTool.cancelDrawing();
            this._showMagnetPreview(null);
            return;
        }
        if (this._drawingTool.cancelInteractions?.()) {
            event.preventDefault?.();
            return;
        }
        if (this.selectedDrawings.size) {
            this.selectedDrawings.clear();
            this._syncSelectionFlags();
            this._hideStyleBarNow();
        }
    };

    /** 当前工具箱是否处于活动格（多布局隐藏格的工具箱不抢 Ctrl+V ✓） */
    private _boxActive(): boolean {
        const display = String(this.div?.style?.display || '');
        return display !== 'none';
    }

    /** B8 全选 / 框选 / 层级 / 重命名 / 单条显隐 ✓ */
    selectAll(): number {
        this.selectedDrawings.clear();
        for (const drawing of this._drawingTool.drawings) {
            if (drawing.visible) this.selectedDrawings.add(drawing);
        }
        const list = [...this.selectedDrawings];
        this._syncSelectionFlags();
        if (list.length) this._showStyleBar(list[list.length - 1]);
        return list.length;
    }

    clearSelection(): void {
        this.selectedDrawings.clear();
        this._syncSelectionFlags();
        this._hideStyleBarNow();
    }

    /** 按 wrapper 相对矩形框选画线 ✓ */
    selectDrawingsInRect(rect: { left: number; top: number;
        right: number; bottom: number }, additive = false): number {
        if (!additive) this.selectedDrawings.clear();
        const left = Math.min(rect.left, rect.right);
        const right = Math.max(rect.left, rect.right);
        const top = Math.min(rect.top, rect.bottom);
        const bottom = Math.max(rect.top, rect.bottom);
        for (const drawing of this._drawingTool.drawings) {
            if (!drawing.visible) continue;
            try {
                const ts = drawing.chart.timeScale();
                const series = drawing.series;
                let minX = Infinity, maxX = -Infinity;
                let minY = Infinity, maxY = -Infinity;
                for (const point of drawing.points || []) {
                    if (!point) continue;
                    const x = point.time
                        ? Number(ts.timeToCoordinate(
                            chartTimeOf(drawing.chart, point.time)))
                        : Number(ts.logicalToCoordinate(point.logical));
                    const y = Number(series.priceToCoordinate(point.price));
                    if (!Number.isFinite(x) || !Number.isFinite(y)) continue;
                    minX = Math.min(minX, x); maxX = Math.max(maxX, x);
                    minY = Math.min(minY, y); maxY = Math.max(maxY, y);
                }
                if (!Number.isFinite(minX) || !Number.isFinite(minY)) continue;
                if (maxX >= left && minX <= right
                        && maxY >= top && minY <= bottom) {
                    this.selectedDrawings.add(drawing);
                }
            } catch { /* ignore */ }
        }
        const list = [...this.selectedDrawings];
        this._syncSelectionFlags();
        if (list.length) this._showStyleBar(list[list.length - 1]);
        else this._hideStyleBarNow();
        return list.length;
    }

    bringToFront(drawing?: Drawing | null): boolean {
        const targets = drawing ? [drawing] : this._styleTargets();
        let ok = false;
        for (const target of targets) {
            ok = this._drawingTool.bringToFront(target) || ok;
        }
        if (ok) { this.saveDrawings(); this._syncPropsPanel(); }
        return ok;
    }

    bringToBack(drawing?: Drawing | null): boolean {
        const targets = drawing ? [drawing] : this._styleTargets();
        let ok = false;
        for (const target of targets.slice().reverse()) {
            ok = this._drawingTool.bringToBack(target) || ok;
        }
        if (ok) { this.saveDrawings(); this._syncPropsPanel(); }
        return ok;
    }

    setDrawingVisible(index: number, visible: boolean): boolean {
        const drawing = this._drawingTool.drawings[index];
        if (!drawing) return false;
        drawing.setHidden?.(!visible);
        this.saveDrawings();
        this._syncPropsPanel();
        return true;
    }

    bringToFrontByIndex(index: number): boolean {
        const drawing = this._drawingTool.drawings[index];
        return drawing ? this.bringToFront(drawing) : false;
    }

    bringToBackByIndex(index: number): boolean {
        const drawing = this._drawingTool.drawings[index];
        return drawing ? this.bringToBack(drawing) : false;
    }

    renameDrawing(index: number, name: string): boolean {
        const drawing = this._drawingTool.drawings[index];
        if (!drawing) return false;
        const clean = String(name || '').trim().slice(0, 60);
        const options = { ...(drawing._options as any) };
        if (clean) options.name = clean;
        else delete options.name;
        (drawing as any)._options = options;
        drawing.refresh?.();
        this.saveDrawings();
        this._syncPropsPanel();
        return true;
    }

    /** O4 多选整体拖动：选中多条时拖动任一条，其余同步平移 ✓ */
    private _handleGroupDrag(drawing: Drawing,
                            diff: { logical: number; price: number }): boolean {
        if (this.selectedDrawings.size <= 1) return false;
        if (!this.selectedDrawings.has(drawing)) return false;
        if (Number((drawing as any)._state) !== 2) return false; // DRAGGING 仅主体拖动
        for (const item of this.selectedDrawings) {
            item.translateBy(Number(diff.logical) || 0,
                Number(diff.price) || 0);
        }
        return true;
    }

    private _selectionBounds(drawing: Drawing): {
        minL: number; maxL: number; minP: number; maxP: number;
    } | null {
        let minL = Infinity, maxL = -Infinity;
        let minP = Infinity, maxP = -Infinity;
        for (const point of drawing.points || []) {
            if (!point) continue;
            const l = Number(point.logical);
            const p = Number(point.price);
            if (!Number.isFinite(l) || !Number.isFinite(p)) continue;
            minL = Math.min(minL, l); maxL = Math.max(maxL, l);
            minP = Math.min(minP, p); maxP = Math.max(maxP, p);
        }
        if (minL === Infinity || minP === Infinity) return null;
        return { minL, maxL, minP, maxP };
    }

    /** O4 多选对齐：left/right/top/bottom/centerH/centerV ✓ */
    alignSelected(mode: string): boolean {
        const items = this._styleTargets().map((drawing) => ({
            drawing, box: this._selectionBounds(drawing),
        })).filter((item) => item.box) as Array<{
            drawing: Drawing;
            box: { minL: number; maxL: number; minP: number; maxP: number };
        }>;
        if (items.length < 2) return false;
        const globalMinL = Math.min(...items.map((i) => i.box.minL));
        const globalMaxL = Math.max(...items.map((i) => i.box.maxL));
        const globalMinP = Math.min(...items.map((i) => i.box.minP));
        const globalMaxP = Math.max(...items.map((i) => i.box.maxP));
        const midL = (globalMinL + globalMaxL) / 2;
        const midP = (globalMinP + globalMaxP) / 2;
        for (const { drawing, box } of items) {
            let dl = 0, dp = 0;
            if (mode === 'left') dl = globalMinL - box.minL;
            else if (mode === 'right') dl = globalMaxL - box.maxL;
            else if (mode === 'centerH') {
                dl = midL - (box.minL + box.maxL) / 2;
            } else if (mode === 'top') dp = globalMaxP - box.maxP;
            else if (mode === 'bottom') dp = globalMinP - box.minP;
            else if (mode === 'centerV') {
                dp = midP - (box.minP + box.maxP) / 2;
            } else return false;
            drawing.translateBy(dl, dp);
        }
        this.saveDrawings();
        return true;
    }

    /** O4 多选等距分布：axis = 'h' | 'v'（至少 3 条）✓ */
    distributeSelected(axis: 'h' | 'v' = 'h'): boolean {
        const items = this._styleTargets().map((drawing) => ({
            drawing, box: this._selectionBounds(drawing),
        })).filter((item) => item.box) as Array<{
            drawing: Drawing;
            box: { minL: number; maxL: number; minP: number; maxP: number };
        }>;
        if (items.length < 3) return false;
        if (axis === 'v') {
            items.sort((a, b) => a.box.minP - b.box.minP);
            const minP = items[0].box.minP;
            const maxP = items[items.length - 1].box.maxP;
            const total = items.reduce((sum, i) =>
                sum + (i.box.maxP - i.box.minP), 0);
            const gap = (maxP - minP - total) / (items.length - 1);
            let cursor = minP;
            for (const item of items) {
                const height = item.box.maxP - item.box.minP;
                item.drawing.translateBy(0, cursor - item.box.minP);
                cursor += height + gap;
            }
        } else {
            items.sort((a, b) => a.box.minL - b.box.minL);
            const minL = items[0].box.minL;
            const maxL = items[items.length - 1].box.maxL;
            const total = items.reduce((sum, i) =>
                sum + (i.box.maxL - i.box.minL), 0);
            const gap = (maxL - minL - total) / (items.length - 1);
            let cursor = minL;
            for (const item of items) {
                const width = item.box.maxL - item.box.minL;
                item.drawing.translateBy(cursor - item.box.minL, 0);
                cursor += width + gap;
            }
        }
        this.saveDrawings();
        return true;
    }

    /** 复制当前选中的画线（多选 / 悬停单条）到剪贴板 ✓ */
    copySelection(): number {
        const targets = this._styleTargets();
        if (!targets.length) return 0;
        const items = targets.map((drawing) => this.drawingDataOf(drawing));
        const count = copyDrawingClipboard(items);
        if (count) this._flashStyleBar(`已复制 ${count}`);
        return count;
    }

    /** 粘贴剪贴板中的画线（自动小偏移，避免完全重叠；支持跨格 / 跨窗口）✓ */
    pasteClipboard(): number {
        const items = readDrawingClipboard();
        if (!items.length) return 0;
        const step = (this.pasteCount % 10) + 1;
        const offsetLogical = 0.35 * step;
        const offsetPricePct = 0.08 * step;
        let count = 0;
        for (const item of items) {
            if (this.addDrawingData(item, {
                offsetLogical, offsetPricePct, silent: true,
            })) count += 1;
        }
        if (count) {
            this.pasteCount += 1;
            this.saveDrawings();
            this._flashStyleBar(`已粘贴 ${count}`);
        }
        return count;
    }

    private _flashStyleBar(text: string): void {
        const bar = this.styleBar;
        if (!bar) return;
        const count = bar.querySelector<HTMLElement>('.drawing-style-count');
        if (!count) return;
        count.textContent = text;
        count.style.display = '';
    }

    private _onWrapperDblClick = () => {
        const hovered = Drawing.hoveredObject;
        if (!hovered || !this._drawingTool.drawings.includes(hovered)) return;
        if (!isEditableTextType(String(hovered._type || ''))) return;
        this.editDrawingText(hovered);
    };

    /** O6 文本类画线原地 DOM 编辑（双击 / 样式条「文字」，替代 prompt）✓ */
    editDrawingText(drawing: Drawing | null): boolean {
        if (!drawing || !isEditableTextType(String(drawing._type || ''))) {
            return false;
        }
        this._closeTextEditor(false);
        const current = String((drawing._options as any)?.text ?? '');
        const editor = document.createElement('textarea');
        editor.className = 'drawing-text-editor';
        editor.value = current;
        editor.placeholder = '输入文字（Enter 确认，Shift+Enter 换行，Esc 取消）';
        editor.rows = 2;
        document.body.appendChild(editor);
        this.textEditor = editor;
        let finished = false;
        const finish = (commit: boolean): void => {
            if (finished) return;
            finished = true;
            const value = String(editor.value ?? current);
            this._closeTextEditor(true);
            if (!commit) return;
            drawing.applyOptions({
                text: value,
            } as Partial<DrawingOptions>);
            this.saveDrawings();
            this._syncStyleBar();
        };
        const onKey = (event: KeyboardEvent) => {
            if (event.key === 'Escape') {
                event.preventDefault?.();
                event.stopPropagation?.();
                finish(false);
                return;
            }
            if (event.key === 'Enter' && !event.shiftKey) {
                event.preventDefault?.();
                event.stopPropagation?.();
                finish(true);
            }
        };
        const onBlur = () => finish(true);
        editor.addEventListener('keydown', onKey as any);
        editor.addEventListener('blur', onBlur);
        this.textEditorCleanup = () => {
            editor.removeEventListener('keydown', onKey as any);
            editor.removeEventListener('blur', onBlur);
        };
        // 定位到画线附近（没有屏幕坐标时贴样式条 / 图表中心）✓
        try {
            const wrapRect = this.wrapper?.getBoundingClientRect?.();
            let left = Number(wrapRect?.left || 0) + 40;
            let top = Number(wrapRect?.top || 0) + 40;
            try {
                const ts = drawing.chart.timeScale();
                const series = drawing.series;
                const point = (drawing.points || [])[0];
                if (point) {
                    const x = point.time
                        ? Number(ts.timeToCoordinate(
                            chartTimeOf(drawing.chart, point.time)))
                        : Number(ts.logicalToCoordinate(point.logical));
                    const y = Number(series.priceToCoordinate(point.price));
                    if (Number.isFinite(x) && Number.isFinite(y)) {
                        left = Number(wrapRect?.left || 0) + x + 8;
                        top = Number(wrapRect?.top || 0) + y - 18;
                    }
                }
            } catch { /* ignore */ }
            if (this.styleBar && this.styleBar.style.display !== 'none') {
                const rect = this.styleBar.getBoundingClientRect?.();
                if (rect && Number(rect.width) > 0) {
                    left = Number(rect.left || left);
                    top = Number(rect.bottom || 0) + 6;
                }
            }
            editor.style.left = `${Math.max(8, Math.min(left,
                Math.max(8, Number(window.innerWidth || 1200) - 228)))}px`;
            editor.style.top = `${Math.max(8, Math.min(top,
                Math.max(8, Number(window.innerHeight || 800) - 90)))}px`;
        } catch { /* ignore */ }
        try {
            editor.focus();
            if (current) editor.select();
        } catch { /* ignore */ }
        return true;
    }

    private _closeTextEditor(keepEditor?: boolean): void {
        if (this.textEditorCleanup) {
            try { this.textEditorCleanup(); } catch { /* ignore */ }
            this.textEditorCleanup = null;
        }
        if (this.textEditor) {
            try { this.textEditor.remove(); } catch { /* ignore */ }
            this.textEditor = null;
        }
        void keepEditor;
    }

    /** O8 画线事件统计：触碰次数 / 实时距离 / 突破后涨跌幅 ✓ */
    drawingEventStats(drawing?: Drawing | null) {
        const target = drawing || this.selectedDrawing
            || this._styleTargets()[0] || null;
        if (!target) return null;
        let bars: any[] = [];
        try {
            const raw = (this._drawingTool as any)?._series?.data?.();
            bars = Array.isArray(raw) ? raw.map((bar: any) => ({ ...bar })) : [];
        } catch {
            bars = [];
        }
        try {
            const volumeRows = (this._drawingTool as any)?._volumeSeries?.data?.();
            if (Array.isArray(volumeRows) && bars.length) {
                const byTime = new Map<string, number>();
                for (const row of volumeRows) {
                    if (row && typeof row === 'object') {
                        byTime.set(String(row.time), Number(row.value) || 0);
                    }
                }
                for (const bar of bars) {
                    if (bar && bar.volume === undefined) {
                        const volume = byTime.get(String(bar.time));
                        if (volume !== undefined) bar.volume = volume;
                    }
                }
            }
        } catch { /* ignore */ }
        return drawingEventStats(String(target._type || ''),
            (target.points || []) as any, bars);
    }

    drawingStatsOf(index: number): Record<string, any> | null {
        const drawing = this._drawingTool.drawings[index];
        if (!drawing || !supportsEventStats(String(drawing._type || ''))) {
            return null;
        }
        const stats = this.drawingEventStats(drawing);
        if (!stats) return null;
        return {
            summary: stats.summary,
            touchCount: stats.touchCount,
            distancePct: stats.distancePct,
            breakoutCount: stats.breakoutCount,
            followThrough5: stats.followThrough5,
            followThrough10: stats.followThrough10,
        };
    }

    drawingStatsSummary(): string {
        const lines: string[] = [];
        const drawings = this._drawingTool.drawings;
        for (let index = 0; index < drawings.length; index += 1) {
            const drawing = drawings[index];
            if (!supportsEventStats(String(drawing._type || ''))) continue;
            const stats = this.drawingEventStats(drawing);
            if (!stats) continue;
            const label = DRAWING_TYPE_LABELS[String(drawing._type || '')]
                || String(drawing._type || '画线');
            lines.push(`${label}：${stats.summary}`);
        }
        return lines.join('\n');
    }

    private _statsValues(target: Drawing): Array<[string, string]> {
        const stats = this.drawingEventStats(target);
        if (!stats) return [];
        const fmt = (value: number | null, suffix = '%'): string =>
            value === null || !Number.isFinite(value) ? '--'
                : `${value > 0 ? '+' : ''}${value.toFixed(2)}${suffix}`;
        return [
            ['linePrice', stats.linePrice === null ? '--'
                : String(Number(stats.linePrice.toFixed(6)))],
            ['lastPrice', stats.lastPrice === null ? '--'
                : String(Number(stats.lastPrice.toFixed(6)))],
            ['distancePct', fmt(stats.distancePct)],
            ['touchCount', `${stats.touchCount} 次`],
            ['touchVolumeRatio', stats.touchVolumeRatio === null ? '--'
                : `${stats.touchVolumeRatio.toFixed(2)}x`],
            ['breakoutCount', `${stats.breakoutCount} 次（上`
                + `${stats.upBreakouts}/下${stats.downBreakouts}）`],
            ['followThrough5', fmt(stats.followThrough5)],
            ['followThrough10', fmt(stats.followThrough10)],
            ['followThrough20', fmt(stats.followThrough20)],
        ];
    }

    /** A5 统计面板实时刷新（K 线更新 / 手动调用）✓ */
    refreshStatsPopup(): boolean {
        const target = this.statsTarget;
        const panel = this.statsPopup;
        if (!target || !panel) return false;
        const values = new Map(this._statsValues(target));
        for (const row of this.statsRows) {
            const next = values.get(row.key);
            if (next !== undefined && row.value.textContent !== next) {
                row.value.textContent = next;
            }
        }
        return true;
    }

    private _closeStatsPopup(): void {
        if (this.statsTimer !== undefined) {
            window.clearInterval(this.statsTimer);
            this.statsTimer = undefined;
        }
        try { this.statsPopup?.remove(); } catch { /* ignore */ }
        this.statsPopup = null;
        this.statsTarget = null;
        this.statsRows = [];
    }

    private _openDrawingStatsPanel(drawing: Drawing,
                                   anchor: HTMLElement): void {
        this._closeStatsPopup();
        const stats = this.drawingEventStats(drawing);
        if (!stats) return;
        const panel = document.createElement('div');
        panel.className = 'drawing-stats-popup';
        const title = document.createElement('div');
        title.className = 'drawing-stats-title';
        const label = DRAWING_TYPE_LABELS[String(drawing._type || '')]
            || String(drawing._type || '画线');
        title.textContent = `${label} · 事件统计`;
        panel.appendChild(title);
        const values = new Map(this._statsValues(drawing));
        const labels: Array<[string, string, string]> = [
            ['linePrice', '画线当前价', '当前'],
            ['lastPrice', '最新价', '当前'],
            ['distancePct', '实时距离', '实时距离'],
            ['touchCount', '触碰次数', '触碰次数'],
            ['touchVolumeRatio', '触碰量能', '触碰量能'],
            ['breakoutCount', '突破次数', '突破次数'],
            ['followThrough5', '突破后 5 根', '突破后 5 根'],
            ['followThrough10', '突破后 10 根', '突破后 10 根'],
            ['followThrough20', '突破后 20 根', '突破后 20 根'],
        ];
        this.statsRows = [];
        for (const [key, name, short] of labels) {
            const row = document.createElement('div');
            row.className = 'drawing-stats-row';
            row.dataset.stat = key;
            const label = document.createElement('span');
            label.className = 'drawing-stats-label';
            label.textContent = name;
            const val = document.createElement('span');
            val.className = 'drawing-stats-value';
            val.textContent = String(values.get(key) ?? '--');
            row.append(label, val);
            panel.appendChild(row);
            this.statsRows.push({ key, value: val });
            void short;
        }
        const alertRow = document.createElement('div');
        alertRow.className = 'drawing-stats-actions';
        const touchN = document.createElement('input');
        touchN.type = 'number';
        touchN.className = 'drawing-stats-touch-n';
        touchN.min = '1';
        touchN.max = '100';
        touchN.step = '1';
        touchN.value = '1';
        touchN.title = '触碰次数阈值 N';
        const touchBtn = document.createElement('button');
        touchBtn.type = 'button';
        touchBtn.className = 'drawing-stats-alert-touch';
        touchBtn.textContent = '触线预警';
        touchBtn.title = '画线被触碰 N 次时预警';
        touchBtn.addEventListener('click', () => this._emitDrawingAlert(
            drawing, undefined, 'touch', {
                touchCount: Math.max(1, Math.floor(Number(touchN.value) || 1)),
            }));
        const breakBtn = document.createElement('button');
        breakBtn.type = 'button';
        breakBtn.className = 'drawing-stats-alert-breakout';
        breakBtn.textContent = '突破预警';
        breakBtn.title = '价格突破画线时预警';
        breakBtn.addEventListener('click', () =>
            this._emitDrawingAlert(drawing, undefined, 'breakout'));
        alertRow.append(touchN, touchBtn, breakBtn);
        panel.appendChild(alertRow);
        const moveRow = document.createElement('div');
        moveRow.className = 'drawing-stats-actions drawing-stats-move-row';
        const horizon = document.createElement('select');
        horizon.className = 'drawing-stats-breakout-horizon';
        horizon.title = '突破后观察根数';
        for (const value of [5, 10, 20]) {
            const option = document.createElement('option');
            option.value = String(value);
            option.textContent = `${value} 根`;
            horizon.appendChild(option);
        }
        const pct = document.createElement('input');
        pct.type = 'number';
        pct.className = 'drawing-stats-breakout-pct';
        pct.min = '0';
        pct.step = '0.1';
        pct.value = '0.5';
        pct.title = '涨跌幅阈值（%）';
        const moveBtn = document.createElement('button');
        moveBtn.type = 'button';
        moveBtn.className = 'drawing-stats-alert-breakout-move';
        moveBtn.textContent = '突破幅度预警';
        moveBtn.title = '突破后 N 根涨跌幅达到阈值时预警';
        moveBtn.addEventListener('click', () => this._emitDrawingAlert(
            drawing, undefined, 'breakout_move', {
                horizon: Number(horizon.value) || 5,
                minPct: Math.max(0, Number(pct.value) || 0),
            }));
        moveRow.append(horizon, pct, moveBtn);
        panel.appendChild(moveRow);
        const tmplRow = document.createElement('div');
        tmplRow.className = 'drawing-stats-actions';
        const copyBtn = document.createElement('button');
        copyBtn.type = 'button';
        copyBtn.className = 'drawing-stats-copy-template';
        copyBtn.textContent = '复制统计给 PI';
        copyBtn.title = '复制固定模板的统计摘要';
        copyBtn.addEventListener('click', () => {
            const text = this.drawingStatsTemplate();
            this.onDrawingStatsTemplate?.(text);
            try {
                const clipboard = (navigator as any)?.clipboard;
                if (clipboard?.writeText) {
                    void clipboard.writeText(text);
                } else if (typeof window.localStorage !== 'undefined') {
                    window.localStorage.setItem(
                        'minibt.desk.chart.statsTemplate', text);
                }
            } catch { /* ignore */ }
            copyBtn.textContent = '已复制';
            window.setTimeout(() => { copyBtn.textContent = '复制统计给 PI'; },
                1200);
        });
        const exportBtn = document.createElement('button');
        exportBtn.type = 'button';
        exportBtn.className = 'drawing-stats-export-csv';
        exportBtn.textContent = '导出统计 CSV';
        exportBtn.addEventListener('click', () => {
            const csv = this.drawingStatsCsv();
            this.onDrawingStatsExportCsv?.(csv);
            try {
                const blob = new Blob([csv], { type: 'text/csv' });
                const url = (URL as any).createObjectURL?.(blob);
                if (url) {
                    const link = document.createElement('a');
                    link.href = url;
                    link.download = 'drawing-stats.csv';
                    document.body.appendChild(link);
                    link.click?.();
                    try { link.remove(); } catch { /* ignore */ }
                    (URL as any).revokeObjectURL?.(url);
                }
            } catch { /* ignore */ }
        });
        tmplRow.appendChild(copyBtn);
        tmplRow.appendChild(exportBtn);
        panel.appendChild(tmplRow);
        const extraRow = document.createElement('div');
        extraRow.className = 'drawing-stats-actions';
        const marksBtn = document.createElement('button');
        marksBtn.type = 'button';
        marksBtn.className = 'drawing-stats-show-markers';
        marksBtn.textContent = '图上标出事件';
        marksBtn.addEventListener('click', () => {
            const on = marksBtn.classList.toggle('on');
            this.setEventMarkersVisible(on);
        });
        const confluenceBtn = document.createElement('button');
        confluenceBtn.type = 'button';
        confluenceBtn.className = 'drawing-stats-confluence';
        confluenceBtn.textContent = '共振预警';
        confluenceBtn.title = '选中多条画线组合触发（AND）';
        confluenceBtn.addEventListener('click', () =>
            this.createConfluenceAlert());
        const filterSelect = document.createElement('select');
        filterSelect.className = 'drawing-stats-marker-filter';
        filterSelect.title = '图上事件标记筛选';
        for (const [value, label] of [['all', '全部事件'],
            ['touch', '触碰'], ['breakout', '突破'],
            ['false_breakout', '假突破'], ['retest', '回踩']]) {
            const option = document.createElement('option');
            option.value = value;
            option.textContent = label;
            filterSelect.appendChild(option);
        }
        filterSelect.addEventListener('change', () => {
            this.setEventMarkerFilter(String(filterSelect.value || 'all'));
        });
        extraRow.append(marksBtn, confluenceBtn, filterSelect);
        panel.appendChild(extraRow);
        const close = document.createElement('button');
        close.type = 'button';
        close.className = 'drawing-stats-close';
        close.textContent = '关闭';
        close.addEventListener('click', () => this._closeStatsPopup());
        panel.appendChild(close);
        this.statsTarget = drawing;
        if (this.statsTimer !== undefined) window.clearInterval(this.statsTimer);
        this.statsTimer = window.setInterval(() => {
            this.refreshStatsPopup();
        }, 1000);
        document.body.appendChild(panel);
        const rect = anchor.getBoundingClientRect?.()
            || this.styleBar?.getBoundingClientRect?.();
        const width = 250;
        const height = panel.offsetHeight || 260;
        panel.style.left = `${Math.max(8, Math.min(
            Number(rect?.left || 0), Number(window.innerWidth || 1200) - width - 8))}px`;
        panel.style.top = `${Math.max(8, Math.min(
            Number(rect?.bottom || 0) + 6,
            Number(window.innerHeight || 800) - height - 8))}px`;
        this.statsPopup = panel;
    }

    private _emitDrawingAlert(drawing: Drawing, level?: string,
                              mode?: string,
                              options?: Record<string, any>): void {
        if (this.onDrawingAlert) {
            this.onDrawingAlert(drawing, level, mode, options);
            return;
        }
        try {
            window.dispatchEvent(new CustomEvent('minibt-drawing-alert', {
                detail: { drawing, level, mode, options },
            }));
        } catch { /* ignore */ }
    }

    /** Item 14：固定模板的统计摘要（供 PI / 复制）✓ */
    /** Item 12：分组 / 展开隐藏 / 重排 / 定位 ✓ */
    /** Item 5：分组管理增强（新建 / 拖入 / 重命名 / 颜色 / 组样式 / 统计）✓ */
    createGroup(name = ''): string {
        const existing = new Set(this.groupIds());
        if (name && !existing.has(String(name))) return String(name);
        let index = existing.size + 1;
        let label = `组 ${index}`;
        while (existing.has(label)) { index += 1; label = `组 ${index}`; }
        return label;
    }

    assignDrawingToGroup(index: number, group: string): boolean {
        const drawing = this._drawingTool.drawings[index];
        if (!drawing) return false;
        const clean = String(group || '').trim();
        const opts = { ...(drawing._options as any) };
        if (clean) opts.group = clean; else delete opts.group;
        (drawing as any)._options = opts;
        drawing.refresh?.();
        this.saveDrawings();
        this._syncPropsPanel();
        return true;
    }

    renameGroup(oldName: string, newName: string): number {
        const from = String(oldName || ''), to = String(newName || '').trim();
        if (!from || !to || from === to) return 0;
        let count = 0;
        for (const drawing of this._drawingTool.drawings) {
            const opts = drawing._options as any;
            if (String(opts?.group || '') !== from) continue;
            (drawing as any)._options = { ...opts, group: to };
            drawing.refresh?.();
            count += 1;
        }
        if (count) this.saveDrawings();
        return count;
    }

    setGroupColor(group: string, color: string): number {
        let count = 0;
        for (const drawing of this._drawingTool.drawings) {
            const opts = drawing._options as any;
            if (String(opts?.group || '') !== String(group || '')) continue;
            (drawing as any)._options = { ...opts, groupColor: color };
            drawing.refresh?.();
            count += 1;
        }
        if (count) this.saveDrawings();
        return count;
    }

    setGroupStyle(group: string, patchOptions: Record<string, any>): number {
        let count = 0;
        for (const drawing of this._drawingTool.drawings) {
            if (String((drawing._options as any)?.group || '')
                    !== String(group || '')) continue;
            drawing.applyOptions(patchOptions as any);
            count += 1;
        }
        if (count) { this.saveDrawings(); this._syncStyleBar(); }
        return count;
    }

    setGroupCycleVisibility(group: string, text: string): number {
        const vis = parseVisibility(text);
        let count = 0;
        for (const drawing of this._drawingTool.drawings) {
            if (String((drawing._options as any)?.group || '')
                    !== String(group || '')) continue;
            drawing.applyOptions({ visibility: vis } as any);
            count += 1;
        }
        if (count) { this.applyVisibilityForCycle(); this.saveDrawings(); }
        return count;
    }

    groupSummary(group: string): {
        name: string; count: number; locked: boolean; hidden: boolean;
        alerts: number; stats: string; color: string;
    } {
        const rows = this._drawingTool.drawings.filter((drawing) =>
            String((drawing._options as any)?.group || '') === group);
        const stats = rows.map((drawing) => this.drawingEventStats(drawing)?.summary)
            .filter(Boolean);
        return {
            name: group, count: rows.length,
            locked: rows.length > 0 && rows.every((d) => d.locked),
            hidden: rows.length > 0 && rows.every((d) => !d.visible),
            alerts: 0, stats: stats.join(' | '),
            color: String((rows[0]?._options as any)?.groupColor || ''),
        };
    }

    groupSelection(name = ''): string {
        const targets = this._styleTargets();
        if (!targets.length) return '';
        const label = String(name || '').trim()
            || `组 ${new Set(this._drawingTool.drawings.map((d) =>
                String((d._options as any)?.group || '')).filter(Boolean)).size + 1}`;
        for (const drawing of targets) {
            (drawing as any)._options = {
                ...(drawing._options as any), group: label,
            };
            drawing.refresh?.();
        }
        this.saveDrawings();
        this._syncPropsPanel();
        return label;
    }

    ungroupSelection(): number {
        const targets = this._styleTargets();
        let count = 0;
        for (const drawing of targets) {
            if (!(drawing._options as any)?.group) continue;
            const opts = { ...(drawing._options as any) };
            delete opts.group;
            (drawing as any)._options = opts;
            drawing.refresh?.();
            count += 1;
        }
        if (count) { this.saveDrawings(); this._syncPropsPanel(); }
        return count;
    }

    groupIds(): string[] {
        return [...new Set(this._drawingTool.drawings.map((drawing) =>
            String((drawing._options as any)?.group || ''))
            .filter(Boolean))];
    }

    setGroupLocked(group: string, locked: boolean): number {
        let count = 0;
        for (const drawing of this._drawingTool.drawings) {
            if (String((drawing._options as any)?.group || '') !== group) continue;
            drawing.setLocked?.(!!locked);
            count += 1;
        }
        if (count) this.saveDrawings();
        return count;
    }

    setGroupHidden(group: string, hidden: boolean): number {
        let count = 0;
        for (const drawing of this._drawingTool.drawings) {
            if (String((drawing._options as any)?.group || '') !== group) continue;
            drawing.setGroupHidden?.(!!hidden);
            count += 1;
        }
        if (count) { this.saveDrawings(); this._syncPropsPanel(); }
        return count;
    }

    reorderDrawing(from: number, to: number): boolean {
        const list = this._drawingTool.drawings;
        if (from < 0 || from >= list.length || to < 0 || to >= list.length) {
            return false;
        }
        if (from === to) return true;
        const [item] = list.splice(from, 1);
        list.splice(to, 0, item);
        item.refresh?.();
        this.saveDrawings();
        this._syncPropsPanel();
        return true;
    }

    focusDrawing(index: number): boolean {
        const drawing = this._drawingTool.drawings[index];
        if (!drawing) return false;
        this.selectedDrawings.clear();
        this.selectedDrawings.add(drawing);
        this._syncSelectionFlags();
        this._showStyleBar(drawing);
        drawing.refresh?.();
        // ★ 点击对象面板 → 把图表可见范围移到这条画线（之前只选中，
        //   画线在屏幕外时用户还是看不到 ✗）
        this._scrollDrawingIntoView(drawing);
        return true;
    }

    /** 把时间 / 价格可见范围滚动画线所在位置（至少保留原来的视野宽度）✓ */
    private _scrollDrawingIntoView(drawing: Drawing): void {
        const draw: any = drawing as any;
        const points = Array.isArray(draw.points) ? draw.points : [];
        try {
            const chart: any = draw.chart;
            const ts = chart?.timeScale?.();
            if (ts?.setVisibleLogicalRange) {
                const times: number[] = [];
                try {
                    const raw = (draw.series?.data?.()
                        || (this._drawingTool as any)?._series?.data?.()
                        || []) as any[];
                    for (const bar of raw) {
                        const seconds = toSeconds(bar?.time);
                        if (seconds !== null) times.push(seconds);
                    }
                } catch { /* ignore */ }
                let minL = Infinity;
                let maxL = -Infinity;
                for (const point of points) {
                    if (!point) continue;
                    let logical: number | null = null;
                    if (point.time != null && times.length) {
                        const mapped = timeToLogical(times, point.time);
                        if (mapped !== null) logical = mapped;
                    }
                    if (logical === null && Number.isFinite(Number(point.logical))) {
                        logical = Number(point.logical);
                    }
                    if (logical === null) continue;
                    minL = Math.min(minL, logical);
                    maxL = Math.max(maxL, logical);
                }
                if (Number.isFinite(minL) && Number.isFinite(maxL)) {
                    let from = 0;
                    let to = 0;
                    try {
                        const range = ts.getVisibleLogicalRange?.();
                        if (range && Number.isFinite(Number(range.from))
                                && Number.isFinite(Number(range.to))) {
                            from = Number(range.from);
                            to = Number(range.to);
                        }
                    } catch { /* ignore */ }
                    const current = to > from ? (to - from) : 120;
                    const span = Math.max(0, maxL - minL);
                    const width = Math.max(current,
                        span + Math.max(8, span * 0.2));
                    const center = (minL + maxL) / 2;
                    ts.setVisibleLogicalRange({
                        from: center - width / 2,
                        to: center + width / 2,
                    });
                }
            }
        } catch { /* ignore */ }
        try {
            const prices = points
                .map((point: any) => Number(point?.price))
                .filter((value: number) => Number.isFinite(value) && value > 0);
            const ps = draw.series?.priceScale?.();
            if (!prices.length || !ps?.setVisibleRange || !ps?.getVisibleRange) {
                return;
            }
            // ★ autoScale 开启：只做水平定位，价格轴交给自动缩放贴合可见 K 线 ✓
            if (ps.options?.()?.autoScale !== false) {
                return;
            }
            const minP = Math.min(...prices);
            const maxP = Math.max(...prices);
            const range = ps.getVisibleRange();
            const visible = !!range && Number.isFinite(Number(range.from))
                && Number.isFinite(Number(range.to))
                && Number(range.to) > Number(range.from);
            if (visible && minP >= Number(range.from)
                    && maxP <= Number(range.to)) {
                return;
            }
            const span = Math.max(0, maxP - minP);
            const current = visible
                ? Number(range.to) - Number(range.from)
                : 0;
            // 保持当前纵轴跨度优先（只平移）；对象本身范围更大时才按需
            // 适度扩展，避免一条远价位画线把整张图压扁 ✓
            const width = current > 0
                ? Math.max(current, span + Math.max(span * 0.12,
                    current * 0.08, 1e-9))
                : Math.max(span * 1.12, Math.abs(maxP) * 0.005, 1e-9);
            const center = (minP + maxP) / 2;
            ps.setVisibleRange({
                from: center - width / 2,
                to: center + width / 2,
            });
        } catch { /* ignore */ }
    }

    /** Item 3：Naked POC 列表 / 生成水平线 ✓ */
    nakedPocList(drawing?: Drawing | null): Array<{ price: number;
        time: number | null }> {
        const target = drawing || this._styleTargets().find((item) =>
            String(item._type || '') === 'VolumeProfile')
            || this._drawingTool.drawings.find((item) =>
                String(item._type || '') === 'VolumeProfile');
        if (!target) return [];
        const view: any = (target as any)._paneViews?.[0];
        const list = Array.isArray(view?._nakedPocs) ? view._nakedPocs : [];
        return list.map((price: number) => ({ price, time: null }));
    }

    createNakedPocLines(drawing?: Drawing | null): number {
        const list = this.nakedPocList(drawing);
        if (!list.length) return 0;
        let count = 0;
        for (const row of list) {
            if (this.addDrawingData({
                type: 'HorizontalLine',
                points: [{ time: row.time, logical: 0, price: row.price }],
                options: { text: `Naked POC ${row.price}`,
                    lineColor: '#f5a623' },
            }, { silent: true })) count += 1;
        }
        if (count) this.saveDrawings();
        return count;
    }

    openNakedPocPanel(drawing?: Drawing | null): HTMLDivElement {
        try { document.body.querySelector('.drawing-naked-poc-panel')
            ?.remove?.(); } catch { /* ignore */ }
        const panel = document.createElement('div');
        panel.className = 'drawing-naked-poc-panel';
        const title = document.createElement('div');
        title.className = 'drawing-naked-poc-title';
        title.textContent = 'Naked POC 列表';
        panel.appendChild(title);
        const list = this.nakedPocList(drawing);
        if (!list.length) {
            const empty = document.createElement('div');
            empty.textContent = '当前没有 Naked POC';
            panel.appendChild(empty);
        }
        for (const row of list) {
            const line = document.createElement('div');
            line.className = 'drawing-naked-poc-row';
            line.textContent = String(row.price);
            const add = document.createElement('button');
            add.type = 'button';
            add.className = 'drawing-naked-poc-add';
            add.textContent = '生成水平线';
            add.addEventListener('click', () => {
                if (this.addDrawingData({
                    type: 'HorizontalLine',
                    points: [{ time: row.time, logical: 0, price: row.price }],
                    options: { text: `Naked POC ${row.price}`,
                        lineColor: '#f5a623' },
                })) {
                    try { line.remove(); } catch { /* ignore */ }
                }
            });
            line.appendChild(add);
            panel.appendChild(line);
        }
        const close = document.createElement('button');
        close.type = 'button';
        close.className = 'drawing-naked-poc-close';
        close.textContent = '关闭';
        close.addEventListener('click', () => {
            try { panel.remove(); } catch { /* ignore */ }
        });
        panel.appendChild(close);
        document.body.appendChild(panel);
        return panel;
    }

    /** Item 13：把实际持仓 / 浮盈附加到仓位画线显示 ✓ */
    applyLivePositions(rows: Array<{ symbol?: string; qty?: number;
        avgPrice?: number; pnl?: number }>): number {
        const list = Array.isArray(rows) ? rows : [];
        let changed = 0;
        for (const drawing of this._drawingTool.drawings) {
            if (!['LongPosition', 'ShortPosition', 'Position']
                .includes(String(drawing._type || ''))) continue;
            const row = list.find((item) => item && Number(item.qty)
                && (item.symbol === String((drawing._options as any)?.symbol
                    || '')));
            const live = row || list[0];
            if (!live) continue;
            drawing.applyOptions({
                liveQty: Number(live.qty || 0),
                liveEntry: Number(live.avgPrice || 0),
                livePnl: Number(live.pnl || 0),
            } as any);
            changed += 1;
        }
        return changed;
    }

    // ------------------------------------------------------------------
    // 第 6 轮 12 项：样式预设 / 自动结构 / 回放验证 / 交易计划 / 增强吸附 /
    // 全局浏览器 / 跨品种映射 / 动态文本 / 导入导出 / 性能 / 策略条件
    // ------------------------------------------------------------------
    private _seriesBars(): any[] {
        try {
            return (((this._drawingTool as any)._series?.data?.() || []) as any[])
                .map((row: any) => ({
                    time: Number(row.time), open: Number(row.open),
                    high: Number(row.high), low: Number(row.low),
                    close: Number(row.close),
                    volume: Number(row.volume || 0),
                }))
                .filter((row: any) => Number.isFinite(row.time)
                    && Number.isFinite(row.high) && Number.isFinite(row.low)
                    && Number.isFinite(row.close));
        } catch { return []; }
    }

    // ---- Item 1：样式预设 / 主题方案 ----
    stylePresets(): DrawingStylePreset[] {
        return listStylePresets();
    }

    saveCurrentStylePreset(name: string,
                           toolType?: string): DrawingStylePreset | null {
        const type = String(toolType || '').trim();
        const target = this.selectedDrawing
            || [...this.selectedDrawings][0] || null;
        if (target && (!type || type === String(target._type || ''))) {
            const snapshot = { ...(target._options as Record<string, any>) };
            delete snapshot.text;
            return saveStylePreset({
                name, toolType: String(target._type || '') || undefined,
                defaults: snapshot,
            });
        }
        return captureCurrentStylePreset(name, type || undefined);
    }

    applyStylePreset(id: string,
                     options?: { toolType?: string }): DrawingStylePreset | null {
        const preset = applyStylePresetDefaults(id, options);
        if (!preset) return null;
        const scopeType = String(options?.toolType || preset.toolType || '');
        const targets = this._styleTargets().filter((drawing) =>
            !scopeType || String(drawing._type || '') === scopeType);
        for (const target of targets) {
            try { target.applyOptions({ ...preset.defaults } as any); }
            catch { /* ignore */ }
        }
        if (targets.length) {
            this.saveDrawings();
            this._syncStyleBar();
            this._syncPropsPanel();
        }
        try { this.onApplyStylePreset?.(preset); } catch { /* ignore */ }
        return preset;
    }

    deleteStylePreset(id: string): boolean {
        const ok = deleteStylePresetStore(id);
        this._refreshStylePresetSelect();
        return ok;
    }

    moveStylePreset(id: string, dir: -1 | 1): DrawingStylePreset[] {
        const list = listStylePresets().map((row) => row.id);
        const index = list.indexOf(String(id || ''));
        if (index < 0) return listStylePresets();
        const target = index + (dir < 0 ? -1 : 1);
        if (target < 0 || target >= list.length) return listStylePresets();
        [list[index], list[target]] = [list[target], list[index]];
        const next = reorderStylePresets(list);
        this._refreshStylePresetSelect();
        return next;
    }

    exportStylePresets(): string {
        return exportStylePresetsJson();
    }

    importStylePresets(text: string,
                       mode: 'merge' | 'replace' = 'merge'):
            { ok: boolean; added: number; updated: number; error?: string } {
        const result = importStylePresetsJson(text, mode);
        this._refreshStylePresetSelect();
        return result;
    }

    private _refreshStylePresetSelect(): void {
        const select = this.stylePresetSelect;
        if (!select) return;
        const type = String(this.selectedDrawing?._type || '');
        const rows = listStylePresets(type || undefined);
        select.textContent = '';
        const first = document.createElement('option');
        first.value = '';
        first.textContent = rows.length ? '预设…' : '管理预设…';
        select.appendChild(first);
        const manage = document.createElement('option');
        manage.value = '__manage';
        manage.textContent = '管理 / 导入导出…';
        select.appendChild(manage);
        for (const row of rows) {
            const option = document.createElement('option');
            option.value = row.id;
            option.textContent = row.toolType ? `${row.name} · ${row.toolType}`
                : row.name;
            select.appendChild(option);
        }
        select.disabled = false;
    }

    openStylePresets(): HTMLDivElement {
        try { document.body.querySelector('.drawing-style-presets-dialog')
            ?.remove?.(); } catch { /* ignore */ }
        const panel = document.createElement('div');
        panel.className = 'drawing-style-presets-dialog';
        const title = document.createElement('div');
        title.className = 'drawing-style-presets-title';
        title.textContent = '画线样式预设 / 主题方案';
        panel.appendChild(title);
        const nameInput = document.createElement('input');
        nameInput.type = 'text';
        nameInput.className = 'drawing-style-preset-name';
        nameInput.placeholder = '新预设名称（如：红涨绿跌 / 暗色极简）';
        const saveBtn = document.createElement('button');
        saveBtn.type = 'button';
        saveBtn.className = 'drawing-style-preset-save';
        saveBtn.textContent = '保存当前样式';
        saveBtn.addEventListener('click', () => {
            const name = String(nameInput.value || '').trim()
                || `方案 ${listStylePresets().length + 1}`;
            this.saveCurrentStylePreset(name);
            panel.remove();
            this.openStylePresets();
        });
        panel.append(nameInput, saveBtn);
        const list = document.createElement('div');
        list.className = 'drawing-style-presets-list';
        const rows = listStylePresets();
        if (!rows.length) {
            const empty = document.createElement('div');
            empty.textContent = '还没有样式预设：在图上调好样式后点「保存当前样式」';
            list.appendChild(empty);
        }
        rows.forEach((row, index) => {
            const line = document.createElement('div');
            line.className = 'drawing-style-preset-row';
            line.dataset.id = row.id;
            const label = document.createElement('span');
            label.textContent = `${row.name}${row.toolType
                ? ` · ${row.toolType}` : ' · 全局'}`
                + ` · ${row.defaults.lineColor || ''}`;
            const apply = document.createElement('button');
            apply.type = 'button';
            apply.className = 'drawing-style-preset-apply';
            apply.textContent = '应用';
            apply.addEventListener('click', () => {
                this.applyStylePreset(row.id);
                apply.textContent = '已应用';
                window.setTimeout(() => { apply.textContent = '应用'; }, 900);
            });
            const up = document.createElement('button');
            up.type = 'button';
            up.className = 'drawing-style-preset-up';
            up.textContent = '↑';
            up.disabled = index === 0;
            up.addEventListener('click', () => {
                this.moveStylePreset(row.id, -1);
                panel.remove();
                this.openStylePresets();
            });
            const down = document.createElement('button');
            down.type = 'button';
            down.className = 'drawing-style-preset-down';
            down.textContent = '↓';
            down.disabled = index === rows.length - 1;
            down.addEventListener('click', () => {
                this.moveStylePreset(row.id, 1);
                panel.remove();
                this.openStylePresets();
            });
            const del = document.createElement('button');
            del.type = 'button';
            del.className = 'drawing-style-preset-delete';
            del.textContent = '删除';
            del.addEventListener('click', () => {
                this.deleteStylePreset(row.id);
                panel.remove();
                this.openStylePresets();
            });
            line.append(label, apply, up, down, del);
            list.appendChild(line);
        });
        panel.appendChild(list);
        const io = document.createElement('div');
        io.className = 'drawing-style-presets-io';
        const exportBtn = document.createElement('button');
        exportBtn.type = 'button';
        exportBtn.className = 'drawing-style-preset-export';
        exportBtn.textContent = '导出预设';
        exportBtn.addEventListener('click', () => {
            try {
                const text = this.exportStylePresets();
                const blob = new Blob([text], { type: 'application/json' });
                const url = (URL as any).createObjectURL?.(blob);
                if (!url) return;
                const link = document.createElement('a');
                link.href = url;
                link.download = 'minibt-drawing-style-presets.json';
                document.body.appendChild(link);
                link.click?.();
                link.remove?.();
                (URL as any).revokeObjectURL?.(url);
            } catch { /* ignore */ }
        });
        const importBtn = document.createElement('button');
        importBtn.type = 'button';
        importBtn.className = 'drawing-style-preset-import';
        importBtn.textContent = '导入预设';
        importBtn.addEventListener('click', () => {
            try {
                const input = document.createElement('input');
                input.type = 'file';
                input.accept = '.json,application/json';
                input.style.display = 'none';
                input.addEventListener('change', () => {
                    const file = (input as any).files?.[0];
                    if (!file) return;
                    const applyText = (text: string) => {
                        const result = this.importStylePresets(text, 'merge');
                        if (result.ok) {
                            panel.remove();
                            this.openStylePresets();
                        }
                    };
                    if (typeof (file as any).text === 'function') {
                        void (file as any).text().then(applyText);
                        return;
                    }
                    try {
                        const reader = new (window as any).FileReader();
                        reader.onload = () => applyText(String(reader.result || ''));
                        reader.readAsText(file);
                    } catch { /* ignore */ }
                });
                document.body.appendChild(input);
                input.click?.();
            } catch { /* ignore */ }
        });
        io.append(exportBtn, importBtn);
        panel.appendChild(io);
        const close = document.createElement('button');
        close.type = 'button';
        close.className = 'drawing-style-presets-close';
        close.textContent = '关闭';
        close.addEventListener('click', () => panel.remove());
        panel.appendChild(close);
        document.body.appendChild(panel);
        return panel;
    }

    // ---- Item 2：自动结构识别 ----
    scanStructures(kinds?: string[],
                   options?: { max?: number; sensitivity?: number;
                       swingStrength?: number; minConfidence?: number;
                   }): DetectedStructure[] {
        const bars = this._seriesBars();
        this.lastDetectedStructures = detectMarketStructures(bars, {
            kinds, max: options?.max,
            sensitivity: options?.sensitivity,
            swingStrength: options?.swingStrength,
            minConfidence: options?.minConfidence,
        });
        return this.lastDetectedStructures.map((row) => ({
            ...row, drawings: row.drawings.map((d) => ({
                ...d, points: d.points.map((p) => ({ ...p })),
                options: { ...d.options },
            })),
        }));
    }

    addDetectedStructures(ids?: string[]): number {
        if (!this.lastDetectedStructures.length) this.scanStructures();
        const wanted = Array.isArray(ids) && ids.length
            ? new Set(ids.map(String)) : null;
        const existing = new Set(this.drawingDataArray().map((item) =>
            `${item.type}|${(item.points || []).map((p: any) =>
                `${Number(p.time)}:${Number(p.price).toFixed(3)}`).join(',')}`
            + `|${item.options?.text || ''}`));
        let added = 0;
        for (const structure of this.lastDetectedStructures) {
            if (wanted && !wanted.has(structure.id)) continue;
            for (const drawing of structure.drawings) {
                const sig = `${drawing.type}|${drawing.points.map((p) =>
                    `${Number(p.time)}:${Number(p.price).toFixed(3)}`).join(',')}`
                    + `|${drawing.options?.text || ''}`;
                if (existing.has(sig)) continue;
                existing.add(sig);
                if (this.addDrawingData({
                    type: drawing.type,
                    points: drawing.points.map((p) => ({ ...p })),
                    options: {
                        ...drawing.options,
                        tags: [...new Set([
                            ...(Array.isArray(drawing.options.tags)
                                ? drawing.options.tags : []),
                            'auto', 'structure', structure.kind,
                        ])],
                        structureKind: structure.kind,
                        structureDirection: structure.direction,
                        structureStatus: 'active',
                        structureStatusLabel: '跟踪中',
                        confidence: structure.confidence,
                    },
                }, { silent: true })) added += 1;
            }
        }
        if (added) {
            this.saveDrawings();
            this._syncStyleBar();
        }
        return added;
    }

    openStructureScanner(kinds?: string[]): HTMLDivElement {
        try { document.body.querySelector('.drawing-structure-scanner')
            ?.remove?.(); } catch { /* ignore */ }
        const panel = document.createElement('div');
        panel.className = 'drawing-structure-scanner';
        const title = document.createElement('div');
        title.className = 'drawing-structure-title';
        title.textContent = '自动结构识别（可调灵敏度 / 最小置信度 / 类型）';
        panel.appendChild(title);
        const controls = document.createElement('div');
        controls.className = 'drawing-structure-controls';
        const strengthLabel = document.createElement('label');
        strengthLabel.textContent = '摆动强度';
        const strength = document.createElement('input');
        strength.type = 'number';
        strength.className = 'drawing-structure-strength';
        strength.min = '1'; strength.max = '5'; strength.value = '2';
        strengthLabel.appendChild(strength);
        const confLabel = document.createElement('label');
        confLabel.textContent = '最小置信度';
        const conf = document.createElement('input');
        conf.type = 'number';
        conf.className = 'drawing-structure-confidence';
        conf.min = '0'; conf.max = '1'; conf.step = '0.05';
        conf.value = '0';
        confLabel.appendChild(conf);
        const kindFilter = document.createElement('input');
        kindFilter.type = 'text';
        kindFilter.className = 'drawing-structure-kinds';
        kindFilter.placeholder = '类型过滤（逗号分隔，空=全部）';
        controls.append(strengthLabel, confLabel, kindFilter);
        panel.appendChild(controls);
        const list = document.createElement('div');
        list.className = 'drawing-structure-list';
        panel.appendChild(list);
        const status = document.createElement('div');
        status.className = 'drawing-structure-status';
        panel.appendChild(status);
        const render = () => {
            list.textContent = '';
            const kindsList = String(kindFilter.value || '').split(/[,，\s]+/)
                .map((part) => part.trim()).filter(Boolean);
            const rows = this.scanStructures(
                kindsList.length ? kindsList : kinds, {
                    swingStrength: Number(strength.value) || 2,
                    minConfidence: Number(conf.value) || 0,
                });
            if (!rows.length) {
                const empty = document.createElement('div');
                empty.textContent = 'K 线不足或没有识别到明显结构';
                list.appendChild(empty);
                return;
            }
            rows.forEach((row) => {
                const line = document.createElement('label');
                line.className = 'drawing-structure-item';
                line.dataset.id = row.id;
                const check = document.createElement('input');
                check.type = 'checkbox';
                check.className = 'drawing-structure-check';
                check.checked = true;
                const text = document.createElement('span');
                text.textContent = `${row.label} · 置信 ${(row.confidence * 100)
                    .toFixed(0)}% · ${row.summary}`;
                line.append(check, text);
                list.appendChild(line);
            });
        };
        for (const input of [strength, conf]) {
            input.addEventListener('change', render);
        }
        kindFilter.addEventListener('input', render);
        render();
        const actions = document.createElement('div');
        actions.className = 'drawing-structure-actions';
        const add = document.createElement('button');
        add.type = 'button';
        add.className = 'drawing-structure-add';
        add.textContent = '添加勾选';
        add.addEventListener('click', () => {
            const ids: string[] = [];
            for (const row of Array.from(list.querySelectorAll(
                    '.drawing-structure-item')) as HTMLElement[]) {
                const box = row.querySelector(
                    '.drawing-structure-check') as HTMLInputElement | null;
                if (box?.checked) ids.push(String(row.dataset.id || ''));
            }
            const count = this.addDetectedStructures(ids);
            status.textContent = `已添加 ${count} 条结构`;
        });
        const all = document.createElement('button');
        all.type = 'button';
        all.className = 'drawing-structure-add-all';
        all.textContent = '全部添加';
        all.addEventListener('click', () => {
            const count = this.addDetectedStructures();
            status.textContent = `已添加 ${count} 条结构`;
        });
        const refresh = document.createElement('button');
        refresh.type = 'button';
        refresh.className = 'drawing-structure-refresh';
        refresh.textContent = '刷新已添加状态';
        refresh.addEventListener('click', () => {
            const result = this.refreshStructureStatuses();
            status.textContent = `结构状态：跟踪中 ${result.active}`
                + ` · 已触发 ${result.triggered} · 已失效 ${result.invalidated}`
                + `（共 ${result.total} 条）`;
        });
        const close = document.createElement('button');
        close.type = 'button';
        close.className = 'drawing-structure-close';
        close.textContent = '关闭';
        close.addEventListener('click', () => panel.remove());
        actions.append(add, all, refresh, close);
        panel.appendChild(actions);
        document.body.appendChild(panel);
        return panel;
    }

    // ---- Item 3：回放验证 ----
    setReplayCutoff(cutoff: number | null | undefined): number {
        const limit = cutoff === null || cutoff === undefined
            ? null : Number(cutoff);
        let hidden = 0;
        for (const drawing of this._drawingTool.drawings) {
            const ready = drawingReadyTime(this.drawingDataOf(drawing));
            const hide = limit !== null && Number.isFinite(limit)
                && ready !== null && ready > limit;
            drawing.setReplayHidden?.(hide);
            if (hide) hidden += 1;
        }
        this._refreshStylePresetSelect();
        return hidden;
    }

    clearReplayCutoff(): void {
        for (const drawing of this._drawingTool.drawings) {
            drawing.setReplayHidden?.(false);
        }
    }

    replayVerify(tolerancePct = 0.001): {
        rows: DrawingPerformance[];
        summary: { total: number; touched: number; breakouts: number;
            falseBreakouts: number; retests: number };
    } {
        return verifyReplayPerformance(this.drawingDataArray(),
            this._seriesBars(), tolerancePct);
    }

    openReplayVerifyPanel(): HTMLDivElement {
        try { document.body.querySelector('.drawing-replay-verify')
            ?.remove?.(); } catch { /* ignore */ }
        const panel = document.createElement('div');
        panel.className = 'drawing-replay-verify';
        const title = document.createElement('div');
        title.className = 'drawing-replay-verify-title';
        title.textContent = '画线回放 / 历史验证';
        panel.appendChild(title);
        const bars = this._seriesBars();
        const lastTime = bars.length ? Number(bars[bars.length - 1].time) : 0;
        const row = document.createElement('div');
        row.className = 'drawing-replay-verify-controls';
        const cutoff = document.createElement('input');
        cutoff.type = 'number';
        cutoff.className = 'drawing-replay-cutoff';
        cutoff.placeholder = '截断时间戳（秒）';
        cutoff.value = lastTime ? String(lastTime) : '';
        const apply = document.createElement('button');
        apply.type = 'button';
        apply.className = 'drawing-replay-apply';
        apply.textContent = '应用回放截断';
        apply.addEventListener('click', () => {
            const hidden = this.setReplayCutoff(Number(cutoff.value));
            status.textContent = `已隐藏 ${hidden} 条未来画线`;
            refresh();
        });
        const clear = document.createElement('button');
        clear.type = 'button';
        clear.className = 'drawing-replay-clear';
        clear.textContent = '清除截断';
        clear.addEventListener('click', () => {
            this.clearReplayCutoff();
            status.textContent = '已恢复全部画线显示';
            refresh();
        });
        row.append(cutoff, apply, clear);
        panel.appendChild(row);
        const status = document.createElement('div');
        status.className = 'drawing-replay-status';
        status.textContent = '截断后仅显示锚点已确认的画线';
        panel.appendChild(status);
        const list = document.createElement('div');
        list.className = 'drawing-replay-rows';
        panel.appendChild(list);
        const refresh = () => {
            list.textContent = '';
            const report = this.replayVerify();
            const head = document.createElement('div');
            head.className = 'drawing-replay-summary';
            head.textContent = `共 ${report.summary.total} 条 · 触碰 `
                + `${report.summary.touched} · 突破 ${report.summary.breakouts}`
                + ` · 假突破 ${report.summary.falseBreakouts}`
                + ` · 回踩 ${report.summary.retests}`;
            list.appendChild(head);
            for (const item of report.rows) {
                const line = document.createElement('div');
                line.className = 'drawing-replay-row';
                line.textContent = item.summary;
                list.appendChild(line);
            }
        };
        refresh();
        const exports = document.createElement('div');
        exports.className = 'drawing-replay-exports';
        const meta = () => ({
            symbol: this.contractMeta.symbol || '',
            cycle: this.timeframeCycle ? `${this.timeframeCycle}s` : '',
            title: `画线回放复盘 · ${this.contractMeta.symbol || ''}`,
        });
        const makeExport = (label: string, cls: string,
            run: () => void) => {
            const button = document.createElement('button');
            button.type = 'button';
            button.className = cls;
            button.textContent = label;
            button.addEventListener('click', run);
            exports.appendChild(button);
        };
        makeExport('导出 HTML', 'drawing-replay-export-html', () => {
            const text = this.replayReportHtml(meta());
            if (!this.onDownloadText) return;
            this.onDownloadText('drawing-replay-report.html', text,
                'text/html');
            status.textContent = '已导出 HTML 复盘报告（可打印 / 另存 PDF）';
        });
        makeExport('导出 CSV', 'drawing-replay-export-csv', () => {
            if (!this.onDownloadText) return;
            this.onDownloadText('drawing-replay-report.csv',
                this.replayReportCsv(), 'text/csv');
            status.textContent = '已导出 CSV 复盘数据';
        });
        makeExport('导出 JSON', 'drawing-replay-export-json', () => {
            if (!this.onDownloadText) return;
            this.onDownloadText('drawing-replay-report.json',
                this.replayReportJson(meta()), 'application/json');
            status.textContent = '已导出 JSON 复盘报告';
        });
        makeExport('发送复盘给 PI', 'drawing-replay-send-pi', () => {
            const text = this.replayReportTemplate(meta());
            if (this.onSendPiReport) {
                this.onSendPiReport(text);
                status.textContent = '已发送复盘结论给 PI 助手';
            } else {
                try {
                    void navigator.clipboard?.writeText?.(text);
                    status.textContent = '复盘结论已复制，可粘贴给 PI 助手';
                } catch { /* ignore */ }
            }
        });
        panel.appendChild(exports);
        const close = document.createElement('button');
        close.type = 'button';
        close.className = 'drawing-replay-close';
        close.textContent = '关闭';
        close.addEventListener('click', () => panel.remove());
        panel.appendChild(close);
        document.body.appendChild(panel);
        return panel;
    }

    // ---- Item 4：交易计划 ----
    tradePlanOf(drawing?: Drawing | null): TradePlanMetrics | null {
        const target = drawing || this.selectedDrawing
            || [...this.selectedDrawings][0] || null;
        if (!target) return null;
        const pts = (target.points || []).filter(Boolean) as any[];
        if (pts.length < 3) return null;
        const entry = Number(pts[0]?.price);
        const tp = Number(pts[1]?.price);
        const stop = Number(pts[2]?.price);
        if (![entry, tp, stop].every(Number.isFinite)) return null;
        const kind = String(target._type || '').toLowerCase().includes('short')
            ? 'short' : 'long';
        return tradePlanMetrics(kind, entry, tp, stop,
            { ...(this.contractMeta as any), ...(target._options as any) });
    }

    createTradePlanOrders(drawing?: Drawing | null,
        options?: { autoOrder?: boolean }): Record<string, any> | null {
        const payload = this.tradePlanPayload(drawing, options);
        if (!payload) return null;
        const target = drawing || this.selectedDrawing
            || [...this.selectedDrawings][0] || null;
        if (this.onTradePlan) this.onTradePlan(payload);
        else if (target) {
            (target._options as any).tradePlan = payload;
        }
        return payload;
    }

    // ---- Item 5：增强吸附设置 ----
    snapSettings(toolType?: string) {
        return this._drawingTool.setSnapSettings(null, toolType);
    }

    setSnapSettings(patch: Record<string, any>, toolType?: string) {
        const next = this._drawingTool.setSnapSettings(patch as any,
            toolType);
        return next;
    }

    resetSnapSettings(toolType?: string) {
        clearSnapSettings(toolType);
        return this._drawingTool.setSnapSettings(null, toolType);
    }

    openSnapSettings(): HTMLDivElement {
        try { document.body.querySelector('.drawing-snap-settings')
            ?.remove?.(); } catch { /* ignore */ }
        const panel = document.createElement('div');
        panel.className = 'drawing-snap-settings';
        const title = document.createElement('div');
        title.className = 'drawing-snap-title';
        title.textContent = '增强磁吸 / 几何吸附设置';
        panel.appendChild(title);
        const type = document.createElement('select');
        type.className = 'drawing-snap-scope';
        for (const [value, label] of [['', '全局默认'],
            ['__active', '当前工具']]) {
            const option = document.createElement('option');
            option.value = value;
            option.textContent = label;
            type.appendChild(option);
        }
        panel.appendChild(type);
        const body = document.createElement('div');
        body.className = 'drawing-snap-body';
        panel.appendChild(body);
        const render = () => {
            body.textContent = '';
            const scope = type.value === '__active' ? undefined : '';
            const current = this._drawingTool.setSnapSettings(null, scope);
            const defs: Array<[keyof typeof current, string, string]> = [
                ['ohlc', 'K 线 OHLC', ''],
                ['body', 'K 线实体（开/收）', ''],
                ['wick', 'K 线影线（高/低）', ''],
                ['drawings', '画线端点 / 边', ''],
                ['intersections', '画线交点', ''],
                ['indicator', '指标线 / 预警价', ''],
                ['parallel', '平行约束', ''],
                ['perpendicular', '垂直约束', ''],
                ['equidistant', '等距约束', ''],
            ];
            for (const [key, label] of defs) {
                const row = document.createElement('label');
                row.className = 'drawing-snap-row';
                const check = document.createElement('input');
                check.type = 'checkbox';
                check.className = `drawing-snap-toggle`;
                check.dataset.key = String(key);
                check.checked = current[key] === true;
                check.addEventListener('change', () => {
                    this.setSnapSettings({ [key]: check.checked }, scope);
                });
                const span = document.createElement('span');
                span.textContent = label;
                row.append(check, span);
                body.appendChild(row);
            }
            const priorityTitle = document.createElement('div');
            priorityTitle.className = 'drawing-snap-priority-title';
            priorityTitle.textContent = '吸附优先级（从高到低）';
            body.appendChild(priorityTitle);
            const priority = document.createElement('div');
            priority.className = 'drawing-snap-priority';
            for (const cat of current.priority) {
                const button = document.createElement('button');
                button.type = 'button';
                button.className = 'drawing-snap-priority-item';
                button.dataset.key = cat;
                button.textContent = SNAP_CATEGORY_LABELS[cat as SnapCategory]
                    || cat;
                button.title = '点击移到最前';
                button.addEventListener('click', () => {
                    const next = [cat, ...current.priority.filter((x: string) =>
                        x !== cat)];
                    this.setSnapSettings({ priority: next }, scope);
                    render();
                });
                priority.appendChild(button);
            }
            body.appendChild(priority);
        };
        type.addEventListener('change', render);
        render();
        const actions = document.createElement('div');
        actions.className = 'drawing-snap-actions';
        const reset = document.createElement('button');
        reset.type = 'button';
        reset.className = 'drawing-snap-reset';
        reset.textContent = '恢复默认';
        reset.addEventListener('click', () => {
            this.resetSnapSettings(type.value === '__active'
                ? undefined : '');
            render();
        });
        const close = document.createElement('button');
        close.type = 'button';
        close.className = 'drawing-snap-close';
        close.textContent = '关闭';
        close.addEventListener('click', () => panel.remove());
        actions.append(reset, close);
        panel.appendChild(actions);
        document.body.appendChild(panel);
        return panel;
    }

    // ---- Item 6：全局画线浏览器 ----
    requestGlobalBrowser(): void {
        this.onRequestGlobalBrowser?.();
    }

    // ---- Item 7：跨品种映射 ----
    mapDrawingsToSymbol(fromMeta: CrossSymbolMeta, toMeta: CrossSymbolMeta,
        options?: CrossMapOptions & { customPriceMap?: (price: number) => number },
    ): Record<string, any>[] {
        return mapCrossDrawings(this.drawingDataArray(), fromMeta, toMeta,
            options || {});
    }

    addMappedDrawings(items: unknown[]): number {
        if (!Array.isArray(items) || !items.length) return 0;
        const fresh = items.map((raw) => ({
            ...(raw as Record<string, any>),
            id: newDrawingId(),
            options: { ...((raw as Record<string, any>).options || {}) },
        }));
        return this.importDrawingsText(JSON.stringify({ items: fresh }),
            'json', 'merge');
    }

    // ---- Item 8：动态文本 ----
    setDynamicTextVars(vars: DynamicTextVars): void {
        applyDynamicTextVars(vars);
        this.refreshDynamicText();
    }

    refreshDynamicText(): void {
        for (const drawing of this._drawingTool.drawings) {
            try { drawing.refresh?.(); } catch { /* ignore */ }
        }
    }

    updateDynamicTextFromSeries(symbol?: string): DynamicTextVars {
        const bars = this._seriesBars();
        const indicators: Record<string, number> = {
            ...(this.dynamicIndicators || {}),
        };
        const vars = computeDynamicVarsFromBars(bars,
            String(symbol || this.contractMeta.symbol || ''),
            indicators, this.timeframeCycle
                ? `${this.timeframeCycle}s` : '');
        this.setDynamicTextVars(vars);
        return vars;
    }

    previewDynamicText(text: string): string {
        return expandDynamicText(String(text || ''));
    }

    // ---- Item 9：导入导出增强 ----
    exportTradingViewJson(): string {
        return exportTradingViewDrawings(
            this.drawingDataArray() as unknown as DrawingIoItem[]);
    }

    exportDrawingsReportHtml(meta: Record<string, any> = {}): string {
        return exportDrawingsReportHtml(
            this.drawingDataArray() as unknown as DrawingIoItem[], meta);
    }

    // ---- Item 10：性能 / 压测 ----
    runDrawingBenchmark(count = 1200) {
        return benchmarkDrawings(count);
    }

    // ---- Item 11：画线条件策略化 ----
    drawingConditions(selectedOnly = false,
        options: StrategyConditionOptions = {}): ConditionGroup {
        const items = selectedOnly
            ? this._styleTargets().map((drawing) => this.drawingDataOf(drawing))
            : this.drawingDataArray();
        return buildDrawingConditions(items,
            { ...(this.contractMeta as any), ...options });
    }

    exportDrawingStrategyPython(selectedOnly = false,
        options: StrategyConditionOptions = {}): string {
        const group = this.drawingConditions(selectedOnly, options);
        return exportStrategyPython(group, options);
    }

    evaluateDrawingConditions(group: ConditionGroup) {
        const bars = this._seriesBars();
        const map = new Map<string, Record<string, any>>();
        for (const item of this.drawingDataArray()) {
            if (item?.id) map.set(String(item.id), item);
        }
        return evalConditions(group, map, bars);
    }

    // ------------------------------------------------------------------
    // 最后一轮 8 项：统一 Inspector / 交易计划 / 复盘报告 / 同步范围 /
    // 结构状态跟踪 / 动态文本绑定 ✓
    // ------------------------------------------------------------------
    selectedDrawingDataArray(): Array<Record<string, any>> {
        return this._styleTargets().map((drawing) =>
            this.drawingDataOf(drawing));
    }

    inspectorTargets(): Drawing[] {
        const targets = this._styleTargets();
        return targets.length ? targets : this._drawingTool.drawings.slice();
    }

    applyInspectorToDrawing(drawing: Drawing,
        patch: DrawingInspectorPatch): boolean {
        if (!drawing) return false;
        const options: Record<string, any> = {
            ...(drawing._options as Record<string, any>),
        };
        for (const [key, value] of Object.entries(patch.options || {})) {
            if (key === 'tags') {
                options.tags = Array.isArray(value) ? [...value] : [];
            } else if (key === 'visibility') {
                options.visibility = value;
            } else if (key === 'opacity') {
                const opacity = Math.max(0.05, Math.min(1, Number(value) || 1));
                (drawing as any)._styleOpacity = opacity;
                const base = String((drawing as any)._baseLineColor
                    || options.lineColor || '#1E80F0');
                options.lineColor = this._withAlpha(base, opacity);
            } else if (key === 'fillOpacity') {
                options.fillOpacity = Math.max(0.05,
                    Math.min(1, Number(value) || 1));
            } else {
                options[key] = value;
            }
        }
        if (patch.name !== undefined) {
            options.name = patch.name;
            (drawing as any)._name = patch.name;
        }
        if (patch.group !== undefined) options.group = patch.group;
        if (patch.locked !== undefined) {
            options.locked = !!patch.locked;
            drawing.setLocked?.(!!patch.locked);
        }
        if (patch.hidden !== undefined) {
            drawing.setHidden?.(!!patch.hidden);
        }
        if (patch.sync !== undefined) {
            if (patch.sync === 'layout') (drawing as any)._sync = 'layout';
            else delete (drawing as any)._sync;
        }
        try { drawing.applyOptions(options as any); } catch { /* ignore */ }
        try { drawing.refresh?.(); } catch { /* ignore */ }
        return true;
    }

    applyInspectorPatch(patch: DrawingInspectorPatch,
        scope: 'current' | 'layout' | 'key' = 'current'): number {
        if (this.onInspectorApply) {
            return Number(this.onInspectorApply(patch, scope) || 0);
        }
        const targets = this._styleTargets();
        if (!targets.length) return 0;
        let count = 0;
        for (const drawing of targets) {
            if (this.applyInspectorToDrawing(drawing, patch)) count += 1;
        }
        if (count) {
            this.saveDrawings();
            this._syncStyleBar();
            this._syncPropsPanel();
        }
        return count;
    }

    openInspector(): HTMLDivElement {
        try { this.inspectorPanel?.remove?.(); } catch { /* ignore */ }
        const targets = this._styleTargets();
        const items = targets.map((drawing) => this.drawingDataOf(drawing));
        const panel = document.createElement('div');
        panel.className = 'drawing-inspector-panel';
        this.inspectorPanel = panel;
        const title = document.createElement('div');
        title.className = 'drawing-inspector-title';
        title.textContent = `统一画线 Inspector · 已选 ${targets.length} 条`;
        panel.appendChild(title);
        const scopeRow = document.createElement('div');
        scopeRow.className = 'drawing-inspector-scope-row';
        const scopeLabel = document.createElement('span');
        scopeLabel.textContent = '应用范围';
        const scopeSelect = document.createElement('select');
        scopeSelect.className = 'drawing-inspector-scope';
        for (const scope of INSPECTOR_SCOPES) {
            const option = document.createElement('option');
            option.value = scope.value;
            option.textContent = scope.label;
            scopeSelect.appendChild(option);
        }
        scopeRow.append(scopeLabel, scopeSelect);
        panel.appendChild(scopeRow);
        const body = document.createElement('div');
        body.className = 'drawing-inspector-body';
        panel.appendChild(body);
        const inputs = new Map<string, {
            field: typeof INSPECTOR_FIELDS[number];
            input: HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement;
            mixed: boolean;
            touched: boolean;
        }>();
        const groups: Array<[string, string]> = [
            ['basic', '基础 / 动态文本 / 条件'],
            ['style', '线条样式'],
            ['fill', '填充'],
            ['label', '标签 / 富文本'],
            ['state', '状态 / 同步 / 周期可见性'],
        ];
        for (const [groupKey, groupLabel] of groups) {
            const head = document.createElement('div');
            head.className = 'drawing-inspector-group';
            head.textContent = groupLabel;
            body.appendChild(head);
            for (const field of INSPECTOR_FIELDS.filter((row) =>
                row.group === groupKey)) {
                const row = document.createElement('label');
                row.className = 'drawing-inspector-row';
                row.dataset.key = field.key;
                const span = document.createElement('span');
                span.className = 'drawing-inspector-label';
                span.textContent = field.label;
                const mixedValue = inspectorMixedValue(items, field.key);
                const mixed = mixedValue === null;
                let input: HTMLInputElement | HTMLSelectElement
                    | HTMLTextAreaElement;
                if (field.type === 'select') {
                    const select = document.createElement('select');
                    if (mixed) {
                        const first = document.createElement('option');
                        first.value = '';
                        first.textContent = '混合 / 不修改';
                        select.appendChild(first);
                    }
                    for (const option of field.options || []) {
                        const opt = document.createElement('option');
                        opt.value = option.value;
                        opt.textContent = option.label;
                        select.appendChild(opt);
                    }
                    if (!mixed) select.value = String(mixedValue ?? '');
                    select.addEventListener('change', () => {
                        const state = inputs.get(field.key);
                        if (state) state.touched = true;
                    });
                    input = select;
                } else if (field.type === 'textarea') {
                    const area = document.createElement('textarea');
                    area.rows = 2;
                    area.placeholder = mixed ? '混合 / 不修改' : '';
                    area.value = mixed ? '' : String(mixedValue ?? '');
                    area.addEventListener('input', () => {
                        const state = inputs.get(field.key);
                        if (state) state.touched = true;
                    });
                    input = area;
                } else {
                    const el = document.createElement('input');
                    el.type = field.type === 'color' ? 'text'
                        : (field.type === 'checkbox' ? 'checkbox' : field.type);
                    if (field.type === 'number') {
                        if (field.min !== undefined) el.min = String(field.min);
                        if (field.max !== undefined) el.max = String(field.max);
                        if (field.step !== undefined) el.step = String(field.step);
                    }
                    if (field.type === 'checkbox') {
                        el.checked = mixed ? false : mixedValue === true;
                        if (mixed) {
                            try { (el as any).indeterminate = true; } catch { /* ignore */ }
                        }
                        el.addEventListener('change', () => {
                            const state = inputs.get(field.key);
                            if (state) state.touched = true;
                        });
                    } else {
                        el.value = mixed ? '' : String(mixedValue ?? '');
                        el.placeholder = mixed ? '混合 / 不修改'
                            : (field.type === 'color' && !String(mixedValue ?? '').startsWith('#') ? '#1E80F0' : '');
                        el.addEventListener('input', () => {
                            const state = inputs.get(field.key);
                            if (state) state.touched = true;
                        });
                    }
                    input = el;
                }
                input.className = `drawing-inspector-input drawing-inspector-${field.key}`;
                input.dataset.key = field.key;
                row.append(span, input);
                body.appendChild(row);
                inputs.set(field.key, { field, input, mixed, touched: false });
            }
        }
        const actions = document.createElement('div');
        actions.className = 'drawing-inspector-actions';
        const apply = document.createElement('button');
        apply.type = 'button';
        apply.className = 'drawing-inspector-apply';
        apply.textContent = '应用到画线';
        apply.addEventListener('click', () => {
            const draft: Record<string, unknown> = {};
            for (const [key, state] of inputs.entries()) {
                const { field, input, mixed, touched } = state;
                let value: unknown;
                if (field.type === 'checkbox') {
                    if (mixed && !touched) continue;
                    value = (input as HTMLInputElement).checked;
                } else {
                    const raw = String((input as HTMLInputElement).value ?? '');
                    if (mixed && !touched && raw === '') continue;
                    if (raw === '') continue;
                    value = raw;
                }
                draft[key] = value;
            }
            const patch = normalizeInspectorDraft(draft);
            const scope = String(scopeSelect.value || 'current') as
                'current' | 'layout' | 'key';
            const count = this.applyInspectorPatch(patch, scope);
            this._flashStyleBar?.(`已应用 ${count} 条画线`);
            try { this._syncStyleBar(); } catch { /* ignore */ }
            try { this._syncPropsPanel(); } catch { /* ignore */ }
            panel.remove();
            this.inspectorPanel = null;
        });
        const alerts = document.createElement('button');
        alerts.type = 'button';
        alerts.className = 'drawing-inspector-alert';
        alerts.textContent = '批量创建预警';
        alerts.addEventListener('click', () => {
            let count = 0;
            for (const target of this._styleTargets()) {
                if (isDrawingAlertType(String(target._type || ''))) {
                    this._emitDrawingAlert(target);
                    count += 1;
                }
            }
            this._flashStyleBar?.(count
                ? `已发起 ${count} 条画线预警` : '选中画线不支持联动预警');
        });
        const close = document.createElement('button');
        close.type = 'button';
        close.className = 'drawing-inspector-close';
        close.textContent = '关闭';
        close.addEventListener('click', () => {
            panel.remove();
            this.inspectorPanel = null;
        });
        actions.append(apply, alerts, close);
        panel.appendChild(actions);
        document.body.appendChild(panel);
        return panel;
    }

    /** 最后一轮 Item 2：交易计划 payload（不直接发送）✓ */
    tradePlanPayload(drawing?: Drawing | null,
                     options?: { autoOrder?: boolean }):
            Record<string, any> | null {
        const target = drawing || this.selectedDrawing
            || [...this.selectedDrawings][0] || null;
        if (!target) return null;
        const pts = (target.points || []).filter(Boolean) as any[];
        if (pts.length < 3) return null;
        const prices: [number, number, number] = [
            Number(pts[0]?.price), Number(pts[1]?.price),
            Number(pts[2]?.price),
        ];
        if (!prices.every(Number.isFinite)) return null;
        const kind = String(target._type || '').toLowerCase().includes('short')
            ? 'short' : 'long';
        const symbol = String((target._options as any)?.symbol
            || this.contractMeta.symbol || '');
        const payload = buildTradePlanOrderPayload(symbol, kind, {
            ...(this.contractMeta as any), ...(target._options as any),
        }, prices, Number((target._options as any)?.pricePrecision ?? 2));
        return {
            ...payload,
            autoOrder: options?.autoOrder === true,
            oco: true,
            oco_group: `plan:${symbol || 'chart'}`,
            tradePlanAction: 'sync',
        };
    }

    /** 最后一轮 Item 3：回放复盘导出（HTML / CSV / JSON / PI 模板）✓ */
    replayReportHtml(meta: Record<string, any> = {}): string {
        return replayReportHtml(this.drawingDataArray(),
            this._seriesBars(), {
                ...meta,
                symbol: meta.symbol || this.contractMeta.symbol || '',
            });
    }

    replayReportCsv(tolerancePct = 0.001): string {
        return replayReportCsv(this.drawingDataArray(),
            this._seriesBars(), tolerancePct);
    }

    replayReportJson(meta: Record<string, any> = {},
                     tolerancePct = 0.001): string {
        return replayReportJson(this.drawingDataArray(),
            this._seriesBars(), {
                ...meta,
                symbol: meta.symbol || this.contractMeta.symbol || '',
            }, tolerancePct);
    }

    replayReportTemplate(meta: Record<string, any> = {}): string {
        return replayStatsTemplate(this.drawingDataArray(),
            this._seriesBars(), {
                ...meta,
                symbol: meta.symbol || this.contractMeta.symbol || '',
            });
    }

    /** 最后一轮 Item 5：结构识别状态跟踪 ✓ */
    refreshStructureStatuses(): {
        active: number; triggered: number; invalidated: number; total: number;
    } {
        const bars = this._seriesBars();
        const counts = { active: 0, triggered: 0, invalidated: 0, total: 0 };
        let changed = 0;
        for (const drawing of this._drawingTool.drawings) {
            const options = drawing._options as any;
            if (!options?.autoStructure && !options?.structureKind) continue;
            const item = this.drawingDataOf(drawing);
            const followup = structureFollowupStatus({
                direction: options.structureDirection || 'neutral',
                drawings: [{
                    type: String(item.type || ''),
                    points: (item.points || []).map((p: any) => ({
                        time: Number(p.time || 0), price: Number(p.price),
                        logical: Number(p.logical || 0),
                    })),
                    options: item.options || {},
                }],
            }, bars);
            counts.total += 1;
            counts[followup.status] += 1;
            if (options.structureStatus !== followup.status
                    || options.structureStatusLabel !== followup.label) {
                drawing.applyOptions({
                    structureStatus: followup.status,
                    structureStatusLabel: followup.label,
                    structureDistancePct: followup.distancePct,
                } as any);
                changed += 1;
            }
        }
        if (changed) this.saveDrawings();
        return counts;
    }

    /** 最后一轮 Item 7：动态指标值绑定 + 节流刷新 ✓ */
    setDynamicIndicatorValues(values: Record<string, number>): void {
        this.dynamicIndicators = { ...(values || {}) };
        this.scheduleDynamicTextRefresh(80);
    }

    scheduleDynamicTextRefresh(delay = 120): void {
        if (this.dynamicTextTimer !== undefined) {
            try { window.clearTimeout(this.dynamicTextTimer); }
            catch { /* ignore */ }
        }
        this.dynamicTextTimer = window.setTimeout(() => {
            this.dynamicTextTimer = undefined;
            try { this.updateDynamicTextFromSeries(); } catch { /* ignore */ }
        }, Math.max(0, Number(delay) || 0));
    }

    /** 最后一轮 Item 6：同步选中 / 分组 / 布局 ✓ */
    filteredDrawingData(mode: 'all' | 'selected' | 'group',
                        group = ''): Array<Record<string, any>> {
        return filterItemsForSync(this.drawingDataArray(),
            normalizeSyncFilter({ mode, group,
                selectedIds: this._styleTargets().map((drawing) =>
                    String((drawing as any)._id || '')) }));
    }

    mergeSyncScopeIncoming(items: Array<Record<string, any>>,
                           deleteSync = true): number {
        const result = mergeSyncScopeItems(this.drawingDataArray(), items,
            deleteSync);
        if (result.changed) {
            this.importDrawingsText(JSON.stringify({ items: result.items }),
                'json', 'replace');
        }
        return result.added + result.updated + result.removed;
    }

    /** Item 1：SMC 候选预览列表（不直接添加，可勾选）✓ */
    smcCandidates(kind: 'fvg' | 'order_block' | 'liquidity'
                  | 'equal' | 'all' = 'all'): any[] {
        let bars: any[] = [];
        try {
            bars = ((this._drawingTool as any)._series?.data?.() || [])
                .map((row: any) => ({
                    time: Number(row.time), open: Number(row.open),
                    high: Number(row.high), low: Number(row.low),
                    close: Number(row.close), volume: Number(row.volume || 0),
                })).filter((row: any) => Number.isFinite(row.time)
                    && Number.isFinite(row.high) && Number.isFinite(row.low));
        } catch { bars = []; }
        if (!bars.length) return [];
        const zones: any[] = [];
        if (kind === 'all' || kind === 'fvg') zones.push(...detectFairValueGaps(bars));
        if (kind === 'all' || kind === 'order_block') zones.push(...detectOrderBlocks(bars));
        if (kind === 'all' || kind === 'liquidity') zones.push(...detectLiquiditySweeps(bars));
        if (kind === 'all' || kind === 'equal') zones.push(...detectEqualLevels(bars));
        const status = (window as any).__smcStatus || null;
        return zones.map((zone) => ({
            ...zone,
            status: status ? status(zone, bars) : 'active',
        }));
    }

    openSmcDetector(kind: 'fvg' | 'order_block' | 'liquidity'
                    | 'equal' | 'all' = 'all'): HTMLDivElement {
        try { document.body.querySelector('.drawing-smc-detector')?.remove?.(); }
        catch { /* ignore */ }
        const panel = document.createElement('div');
        panel.className = 'drawing-smc-detector';
        const title = document.createElement('div');
        title.className = 'drawing-smc-detector-title';
        title.textContent = 'SMC / 供需区自动检测';
        panel.appendChild(title);
        const zones = this.smcCandidates(kind);
        const list = document.createElement('div');
        list.className = 'drawing-smc-detector-list';
        zones.forEach((zone, index) => {
            const row = document.createElement('label');
            row.className = 'drawing-smc-item';
            row.dataset.index = String(index);
            const check = document.createElement('input');
            check.type = 'checkbox';
            check.className = 'drawing-smc-check';
            check.checked = true;
            const label = document.createElement('span');
            label.textContent = `${zone.label} · ${zone.low.toFixed(2)}`
                + `–${zone.high.toFixed(2)} · ${zone.status}`;
            row.append(check, label);
            list.appendChild(row);
        });
        if (!zones.length) {
            const empty = document.createElement('div');
            empty.textContent = '没有检测到候选区域';
            list.appendChild(empty);
        }
        panel.appendChild(list);
        const actions = document.createElement('div');
        actions.className = 'drawing-smc-actions';
        const add = document.createElement('button');
        add.type = 'button';
        add.className = 'drawing-smc-add';
        add.textContent = '添加勾选区域';
        add.addEventListener('click', () => {
            const chosen = Array.from(
                list.querySelectorAll('.drawing-smc-item'))
                .filter((row: any) => row.querySelector('.drawing-smc-check')
                    ?.checked)
                .map((row: any) => zones[Number(row.dataset.index)])
                .filter(Boolean);
            this._addSmcZones(chosen);
            try { panel.remove(); } catch { /* ignore */ }
        });
        const cancel = document.createElement('button');
        cancel.type = 'button';
        cancel.className = 'drawing-smc-cancel';
        cancel.textContent = '取消';
        cancel.addEventListener('click', () => {
            try { panel.remove(); } catch { /* ignore */ }
        });
        actions.append(add, cancel);
        panel.appendChild(actions);
        document.body.appendChild(panel);
        return panel;
    }

    private _addSmcZones(zones: any[]): number {
        let bars: any[] = [];
        try {
            bars = ((this._drawingTool as any)._series?.data?.() || [])
                .map((row: any) => ({ time: Number(row.time),
                    high: Number(row.high), low: Number(row.low) }))
                .filter((row: any) => Number.isFinite(row.time));
        } catch { bars = []; }
        let count = 0;
        const lastBar = bars[bars.length - 1] || { time: 0 };
        const existing = this._drawingTool.drawings;
        for (const zone of zones || []) {
            const type = zone.kind === 'fvg' ? 'FairValueGap'
                : (zone.kind === 'order_block' ? 'OrderBlock'
                    : (zone.kind === 'liquidity' ? 'LiquiditySweep'
                        : 'SupplyDemandZone'));
            const duplicate = existing.some((drawing: any) => {
                if (String(drawing._type || '') !== type) return false;
                const opts = drawing._options as any;
                return opts?.smc?.kind === zone.kind
                    && Math.abs(Number(opts?.smc?.low) - zone.low) < 1e-6
                    && Math.abs(Number(opts?.smc?.high) - zone.high) < 1e-6;
            });
            if (duplicate) continue;
            const startIdx = Math.max(0, bars.findIndex((b) =>
                b.time >= zone.from));
            const endIdx = Math.max(startIdx, bars.findIndex((b) =>
                b.time >= zone.to));
            if (this.addDrawingData({
                type,
                points: [
                    { time: bars[startIdx]?.time ?? zone.from,
                      logical: startIdx, price: zone.low },
                    { time: bars[endIdx]?.time ?? lastBar.time,
                      logical: endIdx, price: zone.high },
                ],
                options: {
                    text: `${zone.label} · active`,
                    smc: { kind: zone.kind, from: zone.from, to: zone.to,
                        low: zone.low, high: zone.high,
                        direction: zone.direction },
                },
            }, { silent: true })) count += 1;
        }
        if (count) {
            this.saveDrawings();
            this.refreshSmcStatuses();
        }
        return count;
    }

    /** Item 1：刷新 SMC 区域状态文字（filled / mitigated / invalid）✓ */
    refreshSmcStatuses(): number {
        const statusFn = (window as any).__smcStatus;
        let bars: any[] = [];
        try {
            bars = ((this._drawingTool as any)._series?.data?.() || [])
                .map((row: any) => ({ time: Number(row.time),
                    open: Number(row.open), high: Number(row.high),
                    low: Number(row.low), close: Number(row.close) }))
                .filter((row: any) => Number.isFinite(row.time));
        } catch { bars = []; }
        if (!bars.length || typeof statusFn !== 'function') return 0;
        let changed = 0;
        for (const drawing of this._drawingTool.drawings) {
            const opts = drawing._options as any;
            if (!opts?.smc) continue;
            const status = statusFn(opts.smc, bars);
            const label = String(opts.smc.label || opts.text || 'SMC')
                .replace(/ · (active|filled|mitigated|invalid)$/, '');
            const next = `${label} · ${status}`;
            if (String(opts.text || '') !== next) {
                drawing.applyOptions({ text: next } as any);
                changed += 1;
            }
        }
        if (changed) this.saveDrawings();
        return changed;
    }

    /** Item 8：自动检测 SMC 区域并添加到当前格 ✓ */
    detectSmcZones(kind: 'fvg' | 'order_block' | 'liquidity'
                   | 'equal' | 'all' = 'all'): number {
        let bars: any[] = [];
        try {
            bars = ((this._drawingTool as any)._series?.data?.() || [])
                .map((row: any) => ({
                    time: Number(row.time), open: Number(row.open),
                    high: Number(row.high), low: Number(row.low),
                    close: Number(row.close),
                    volume: Number(row.volume || 0),
                })).filter((row: any) => Number.isFinite(row.time)
                    && Number.isFinite(row.high) && Number.isFinite(row.low));
        } catch { bars = []; }
        if (!bars.length) return 0;
        // dynamic import avoided: static imports would circle; use window flags
        return this._addSmcDetected(kind, bars);
    }

    private _addSmcDetected(kind: string, bars: any[]): number {
        try {
            const zones: any[] = [];
            if (kind === 'all' || kind === 'fvg') {
                zones.push(...detectFairValueGaps(bars));
            }
            if (kind === 'all' || kind === 'order_block') {
                zones.push(...detectOrderBlocks(bars));
            }
            if (kind === 'all' || kind === 'liquidity') {
                zones.push(...detectLiquiditySweeps(bars));
            }
            if (kind === 'all' || kind === 'equal') {
                zones.push(...detectEqualLevels(bars));
            }
            let count = 0;
            const lastBar = bars[bars.length - 1];
            for (const zone of zones.slice(0, 12)) {
                const type = zone.kind === 'fvg' ? 'FairValueGap'
                    : (zone.kind === 'order_block' ? 'OrderBlock'
                        : (zone.kind === 'liquidity' ? 'LiquiditySweep'
                            : 'SupplyDemandZone'));
                const startIdx = Math.max(0,
                    bars.findIndex((b) => b.time >= zone.from));
                const endIdx = Math.max(startIdx,
                    bars.findIndex((b) => b.time >= zone.to));
                if (this.addDrawingData({
                    type,
                    points: [
                        { time: bars[startIdx]?.time ?? zone.from,
                          logical: startIdx, price: zone.low },
                        { time: bars[endIdx]?.time ?? lastBar.time,
                          logical: endIdx, price: zone.high },
                    ],
                    options: { text: zone.label },
                }, { silent: true })) count += 1;
            }
            if (count) {
                this.saveDrawings();
                this._syncStyleBar();
            }
            return count;
        } catch { return 0; }
    }

    /** Item 11：根据最近摆动高低点生成形态候选 ✓ */
    addPatternFromSwings(type: string, lookback = 2): number {
        let bars: any[] = [];
        try {
            bars = ((this._drawingTool as any)._series?.data?.() || [])
                .map((row: any) => ({ time: Number(row.time),
                    high: Number(row.high), low: Number(row.low) }))
                .filter((r: any) => Number.isFinite(r.time)
                    && Number.isFinite(r.high) && Number.isFinite(r.low));
        } catch { bars = []; }
        if (bars.length < lookback * 2 + 1) return 0;
        const pivots = findSwingPivots(bars, lookback);
        const spec: Record<string, number> = { XABCDPattern: 5,
            ABCDPattern: 4, CypherPattern: 5, GartleyPattern: 5,
            BatPattern: 5, ButterflyPattern: 5, CrabPattern: 5,
            SharkPattern: 5, HeadShoulders: 7, ElliottImpulse: 6,
            ElliottCorrection: 4, ElliottTriangle: 6, WolfeWave: 5,
            ThreeDrive: 5, FiveZeroPattern: 6, SharkVariantPattern: 5,
            NenStarPattern: 6 };
        const need = spec[type] || 5;
        if (pivots.length < need) return 0;
        const selected = pivots.slice(-need).map((pivot: any) => ({
            time: bars[pivot.index]?.time ?? pivot.time,
            logical: bars[pivot.index] ? pivot.index : 0,
            price: Number(pivot.price),
        }));
        if (selected.some((p: any) => !Number.isFinite(p.price))) return 0;
        this.addDrawingData({ type, points: selected, options: {} });
        return 1;
    }

    /** Item 10：Fib / Gann 级别汇聚区高亮 ✓ */
    highlightFibConfluence(tolerancePct = 0.002): number {
        const values: number[] = [];
        for (const drawing of this._drawingTool.drawings) {
            const type = String(drawing._type || '');
            const pts = (drawing.points || []).filter(Boolean) as any[];
            if (!pts.length) continue;
            if (type === 'HorizontalLine') {
                values.push(Number(pts[0].price));
            } else if (type === 'FibonacciRetracement' && pts.length >= 2) {
                const levels = (drawing._options as any).levels?.length
                    ? (drawing._options as any).levels
                    : [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1];
                for (const ratio of levels) {
                    values.push(Number(pts[0].price) + (Number(pts[1].price)
                        - Number(pts[0].price)) * Number(ratio));
                }
            } else if (type === 'FibonacciExtension' && pts.length >= 3) {
                const levels = (drawing._options as any).levels?.length
                    ? (drawing._options as any).levels
                    : [0, 0.382, 0.618, 1, 1.272, 1.618, 2, 2.618];
                const delta = Number(pts[1].price) - Number(pts[0].price);
                for (const ratio of levels) {
                    values.push(Number(pts[2].price) + delta * Number(ratio));
                }
            }
        }
        const finite = values.filter((v) => Number.isFinite(v));
        const sorted = [...finite].sort((a, b) => a - b);
        const clusters: Array<{ sum: number; count: number; low: number;
            high: number }> = [];
        for (const value of sorted) {
            const last = clusters[clusters.length - 1];
            const tol = Math.max(Math.abs(value), 1e-9) * tolerancePct;
            if (last && value - last.high <= tol) {
                last.sum += value; last.count += 1; last.high = value;
            } else clusters.push({ sum: value, count: 1,
                low: value, high: value });
        }
        const strong = clusters.filter((c) => c.count >= 2);
        let added = 0;
        for (const cluster of strong.slice(0, 10)) {
            const price = cluster.sum / cluster.count;
            if (this.addDrawingData({
                type: 'HorizontalLine',
                points: [{ time: null, logical: 0, price }],
                options: { lineColor: '#f5a623', width: 2,
                    text: `Fib 共振 ×${cluster.count}` },
            }, { silent: true })) added += 1;
        }
        if (added) this.saveDrawings();
        return added;
    }

    /** Item 10：Fib 时间+价格共振区自动画箱 ✓ */
    drawFibConfluenceZone(tolerancePct = 0.002): number {
        const values: number[] = [];
        let minL = Infinity, maxL = -Infinity;
        for (const drawing of this._drawingTool.drawings) {
            const type = String(drawing._type || '');
            const pts = (drawing.points || []).filter(Boolean) as any[];
            if (!pts.length) continue;
            if (['FibonacciRetracement', 'FibonacciExtension',
                'FibChannel', 'GannFan'].includes(type)) {
                for (const pt of pts) {
                    const l = Number(pt.logical);
                    if (Number.isFinite(l)) {
                        minL = Math.min(minL, l);
                        maxL = Math.max(maxL, l);
                    }
                }
            }
            if (type === 'FibonacciRetracement' && pts.length >= 2) {
                const levels = (drawing._options as any).levels?.length
                    ? (drawing._options as any).levels
                    : [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1];
                for (const ratio of levels) {
                    values.push(Number(pts[0].price) + (Number(pts[1].price)
                        - Number(pts[0].price)) * Number(ratio));
                }
            } else if (type === 'FibonacciExtension' && pts.length >= 3) {
                const levels = (drawing._options as any).levels?.length
                    ? (drawing._options as any).levels
                    : [0, 0.382, 0.618, 1, 1.272, 1.618, 2, 2.618];
                const delta = Number(pts[1].price) - Number(pts[0].price);
                for (const ratio of levels) {
                    values.push(Number(pts[2].price) + delta * Number(ratio));
                }
            }
        }
        if (!Number.isFinite(minL) || !Number.isFinite(maxL)) return 0;
        const sorted = values.filter((v) => Number.isFinite(v))
            .sort((a, b) => a - b);
        const clusters: Array<{ sum: number; count: number;
            high: number }> = [];
        for (const value of sorted) {
            const last = clusters[clusters.length - 1];
            const tol = Math.max(Math.abs(value), 1e-9) * tolerancePct;
            if (last && value - last.high <= tol) {
                last.sum += value; last.count += 1; last.high = value;
            } else clusters.push({ sum: value, count: 1, high: value });
        }
        const strong = clusters.filter((c) => c.count >= 2);
        let added = 0;
        for (const cluster of strong.slice(0, 5)) {
            const center = cluster.sum / cluster.count;
            const span = Math.max(Math.abs(center) * tolerancePct * 3, 1e-6);
            if (this.addDrawingData({
                type: 'Box',
                points: [
                    { time: null, logical: minL, price: center - span },
                    { time: null, logical: maxL, price: center + span },
                ],
                options: { fillEnabled: true,
                    fillColor: 'rgba(245,166,35,.18)',
                    lineColor: '#f5a623',
                    text: `Fib 共振区 ×${cluster.count}` },
            }, { silent: true })) added += 1;
        }
        if (added) this.saveDrawings();
        return added;
    }

    /** Item 11：形态校验报告 ✓ */
    patternReport(type: string, drawing?: Drawing | null): string[] {
        const target = drawing || this._styleTargets()[0];
        if (!target) return [];
        return patternValidationReport(type, (target.points || []) as any);
    }

    /** Item 9：统计表格 / CSV / 策略假设 / 图上事件标记 ✓ */
    drawingStatsTable(): Array<Record<string, any>> {
        const rows: Array<Record<string, any>> = [];
        for (const drawing of this._drawingTool.drawings) {
            const type = String(drawing._type || '');
            if (!supportsEventStats(type)) continue;
            const stats = this.drawingEventStats(drawing);
            if (!stats) continue;
            const label = String((drawing._options as any)?.name || '')
                || DRAWING_TYPE_LABELS[type] || type;
            rows.push({
                label, type,
                touchCount: stats.touchCount,
                falseBreakouts: stats.falseBreakouts,
                retestCount: stats.retestCount,
                breakoutCount: stats.breakoutCount,
                volumeConfirmedBreakouts: stats.volumeConfirmedBreakouts,
                touchDeltaRatio: stats.touchDeltaRatio,
                followThrough5: stats.followThrough5,
                followThrough10: stats.followThrough10,
                followThrough20: stats.followThrough20,
                summary: stats.summary,
                hypotheses: drawingStatsHypotheses(type, stats),
            });
        }
        return rows;
    }

    setEventMarkerFilter(filter: string): boolean {
        if (!this.eventOverlay) this.setEventMarkersVisible(true);
        if (!this.eventOverlay) return false;
        this.eventOverlay.setFilter(filter as any);
        return true;
    }

    drawingStatsCsv(): string {
        const rows = this.drawingStatsTable();
        const header = ['label', 'type', 'touchCount', 'falseBreakouts',
            'retestCount', 'breakoutCount', 'volumeConfirmedBreakouts',
            'touchDeltaRatio', 'followThrough5', 'followThrough10',
            'followThrough20', 'summary', 'hypotheses'];
        const esc = (value: any) => {
            const text = value === null || value === undefined ? ''
                : (Array.isArray(value) ? value.join(' | ') : String(value));
            return /[",\n]/.test(text)
                ? `"${text.replace(/"/g, '""')}"` : text;
        };
        return [header.join(','), ...rows.map((row) =>
            header.map((key) => esc(row[key])).join(','))].join('\n');
    }

    drawingStatsHypotheses(): string[] {
        const lines: string[] = [];
        for (const row of this.drawingStatsTable()) {
            for (const item of row.hypotheses || []) lines.push(`- ${item}`);
        }
        return lines;
    }

    setEventMarkersVisible(visible: boolean): boolean {
        try {
            const series = (this._drawingTool as any)._series;
            if (!this.eventOverlay) {
                this.eventOverlay = new DrawingEventOverlay(series,
                    this._drawingTool.drawings);
            }
            this.eventOverlay.setVisible(visible);
            return true;
        } catch { return false; }
    }

    createConfluenceAlert(): boolean {
        const items: Array<{ drawing: Drawing; id: string; type: string;
            label: string }> = [];
        for (const drawing of this._styleTargets()) {
            const type = String(drawing._type || '');
            if (!isDrawingAlertType(type)) continue;
            const id = this.ensureDrawingId(drawing);
            if (!id) continue;
            items.push({ drawing, id, type,
                label: drawingAlertLabel(type) });
        }
        if (items.length < 2 || !this.onDrawingConfluenceAlert) return false;
        this.onDrawingConfluenceAlert(items);
        return true;
    }

    drawingStatsTemplate(): string {
        const lines: string[] = ['## 画线事件统计摘要'];
        let count = 0;
        for (const drawing of this._drawingTool.drawings) {
            const type = String(drawing._type || '');
            if (!supportsEventStats(type)) continue;
            const stats = this.drawingEventStats(drawing);
            if (!stats) continue;
            const label = String((drawing._options as any)?.name || '')
                || DRAWING_TYPE_LABELS[type] || type;
            lines.push(`- ${label}：${stats.summary}`);
            count += 1;
        }
        if (!count) lines.push('- （当前格没有可统计的倾向线 / 水平线 / 通道）');
        return lines.join('\n');
    }

    private _openVolumeAlertMenu(drawing: Drawing,
                                 anchor: HTMLElement): void {
        this._closeGroupMenu();
        const panel = document.createElement('div');
        panel.className = 'drawing-group-menu drawing-alert-level-menu';
        const title = document.createElement('div');
        title.className = 'drawing-group-menu-title';
        title.textContent = '成交量分布预警位';
        panel.appendChild(title);
        for (const [level, text] of [
            ['poc', 'POC 触碰'], ['vah', 'VAH 价值区上沿'],
            ['val', 'VAL 价值区下沿'],
        ] as Array<[string, string]>) {
            const row = document.createElement('button');
            row.type = 'button';
            row.className = 'drawing-group-item';
            row.dataset.level = level;
            row.textContent = text;
            row.addEventListener('click', () => {
                this._closeGroupMenu();
                this._emitDrawingAlert(drawing, level);
            });
            panel.appendChild(row);
        }
        document.body.appendChild(panel);
        const rect = anchor.getBoundingClientRect();
        const width = panel.offsetWidth || 200;
        const height = panel.offsetHeight || 140;
        panel.style.left = `${Math.max(8, Math.min(
            rect.right + 8, window.innerWidth - width - 8))}px`;
        panel.style.top = `${Math.max(8, Math.min(
            rect.top, window.innerHeight - height - 8))}px`;
        const outside = (event: MouseEvent) => {
            const node = event.target as Node | null;
            if (node && (panel.contains(node) || anchor.contains(node))) return;
            this._closeGroupMenu();
        };
        const onKey = (event: KeyboardEvent) => {
            if (event.key === 'Escape') this._closeGroupMenu();
        };
        const cleanup = () => {
            panel.remove();
            document.removeEventListener('mousedown', outside, true);
            document.removeEventListener('keydown', onKey, true);
        };
        this.groupMenu = panel;
        this.groupMenuCleanup = cleanup;
        window.setTimeout(() => {
            if (this.groupMenu !== panel) return;
            document.addEventListener('mousedown', outside, true);
            document.addEventListener('keydown', onKey, true);
        }, 0);
    }

    private _closeToolSettings(): void {
        try { this.settingsCleanup?.(); } catch { /* ignore */ }
        this.settingsCleanup = null;
        if (this.settingsPopup) this.settingsPopup.remove();
        this.settingsPopup = null;
    }

    /** A3 读取 CSV 文件文本（File.text 优先，兼容 FileReader）✓ */
    private _readCsvFile(file: any): Promise<string> {
        if (file && typeof file.text === 'function') {
            return Promise.resolve(file.text()).then((text: any) =>
                String(text ?? ''));
        }
        return new Promise((resolve) => {
            try {
                const reader = new (window as any).FileReader();
                reader.onload = () => resolve(String(reader.result ?? ''));
                reader.onerror = () => resolve('');
                reader.readAsText(file);
            } catch { resolve(''); }
        });
    }

    /** A3 把 CSV 文本写入当前 VolumeProfile（并清空请求缓存立即重算）✓ */
    importVolumeProfileCsvText(text: string, fileName = '',
                               store = false): boolean {
        const csv = String(text ?? '');
        if (!csv.trim()) return false;
        const target = this._styleTargets().find((drawing) =>
            String(drawing._type || '') === 'VolumeProfile') as any;
        if (target) {
            target.applyOptions({ intrabarCsv: csv } as any);
            target._intrabarPendingKey = '';
            target.requestUpdate?.();
            this.saveDrawings();
            this._syncStyleBar();
        }
        if (store && this.onImportTicksCsv) {
            this.onImportTicksCsv({ csv, fileName: String(fileName || '') });
        }
        if (!target && !store) return false;
        return true;
    }

    private _bindCsvDrop(): void {
        const wrapper = this.wrapper;
        if (!wrapper) return;
        const onOver = (event: any) => {
            const types = event?.dataTransfer?.types;
            if (types && Array.from(types).includes('Files')) {
                event.preventDefault?.();
            }
        };
        const onDrop = (event: any) => {
            const file = event?.dataTransfer?.files?.[0];
            if (!file) return;
            event.preventDefault?.();
            void this._readCsvFile(file).then((text) =>
                this._handleCsvFile(file, text, true));
        };
        try {
            wrapper.addEventListener('dragover', onOver);
            wrapper.addEventListener('drop', onDrop);
        } catch { /* ignore */ }
    }

    private _handleCsvFile(file: any, text: string,
                           fromDrop = false): boolean {
        if (!String(text || '').trim()) return false;
        const hasProfile = this._styleTargets().some((drawing) =>
            String(drawing._type || '') === 'VolumeProfile')
            || this._drawingTool.drawings.some((drawing) =>
                String(drawing._type || '') === 'VolumeProfile')
            || String((this.activeType as any)?.name || '') === 'VolumeProfile';
        if (hasProfile) {
            return this.importVolumeProfileCsvText(text,
                String(file?.name || ''), false);
        }
        if (fromDrop && this.onImportTicksCsv) {
            this.onImportTicksCsv({ csv: text,
                fileName: String(file?.name || '') });
            return true;
        }
        return false;
    }

    private _openToolSettings(): void {
        this._closeToolSettings();
        const target = this._styleTargets()[0];
        if (!target) return;
        const type = String(target._type || '');
        const fields = toolSettingFields(type, target._options as any);
        if (!fields.length) return;
        const panel = document.createElement('div');
        panel.className = 'drawing-settings-popup';
        const title = document.createElement('div');
        title.className = 'drawing-settings-title';
        title.textContent = `${DRAWING_TYPE_LABELS[type] || type} · 设置`;
        panel.appendChild(title);
        const inputs: Array<{ field: ToolSettingField; input: HTMLElement;
            read?: () => unknown }> = [];
        const collect = (): Record<string, unknown> => {
            const out: Record<string, unknown> = {};
            for (const item of inputs) {
                if (item.read) {
                    out[item.field.key] = item.read();
                    continue;
                }
                const input = item.input as HTMLInputElement
                    | HTMLSelectElement | HTMLTextAreaElement;
                out[item.field.key] = item.field.type === 'checkbox'
                    ? (input as HTMLInputElement).checked : input.value;
            }
            return out;
        };
        const commit = (): void => {
            const patch = toolSettingPatch(type, collect());
            if (!Object.keys(patch).length) return;
            this._applyStylePatch(() => patch);
            this._syncStyleBar();
        };
        for (const field of fields) {
            const row = document.createElement(
                field.type === 'visibility' ? 'div' : 'label');
            row.className = 'drawing-settings-row'
                + (field.type === 'visibility'
                    ? ' drawing-settings-row-wide' : '');
            const name = document.createElement('span');
            name.className = 'drawing-settings-label';
            name.textContent = field.label;
            row.appendChild(name);
            if (field.type === 'levelStyles') {
                // Item 10：每级别可视化编辑行（颜色 / 线型 / 线宽 / 文字 / 开关）
                const editor = document.createElement('div');
                editor.className = 'drawing-settings-levels-editor';
                const rows = parseLevelStyles(field.value);
                if (!rows.length) {
                    const rawLevels = (target._options as any)?.levels
                        || (target._options as any)?.ratios
                        || [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1];
                    for (const value of rawLevels) rows.push({ value });
                }
                const rebuild = (): void => {
                    editor.textContent = '';
                    const preset = document.createElement('select');
                    preset.className = 'drawing-level-preset';
                    for (const [value, label] of [['', '级别预设…'],
                        ['fib', 'Fib 回撤 0/0.236/0.382/0.5/0.618/0.786/1'],
                        ['fibext', 'Fib 扩展 0/0.382/0.618/1/1.272/1.618/2.618'],
                        ['gann', 'Gann 1/8..1..8'],
                        ['clear', '清空级别']]) {
                        const option = document.createElement('option');
                        option.value = value;
                        option.textContent = label;
                        preset.appendChild(option);
                    }
                    preset.addEventListener('change', () => {
                        const pick = String(preset.value || '');
                        const sets: Record<string, number[]> = {
                            fib: [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1],
                            fibext: [0, 0.382, 0.618, 1, 1.272, 1.618,
                                2, 2.618],
                            gann: [0.125, 0.25, 0.3333, 0.5, 1, 2, 3, 4, 8],
                            clear: [],
                        };
                        if (pick && sets[pick]) {
                            const old = new Map(rows.map((style) =>
                                [style.value, style]));
                            rows.length = 0;
                            for (const value of sets[pick]) {
                                rows.push(old.get(value) || { value });
                            }
                            rebuild();
                            commit();
                        }
                    });
                    editor.appendChild(preset);
                    rows.forEach((style, index) => {
                        const line = document.createElement('div');
                        line.className = 'drawing-level-row';
                        line.dataset.index = String(index);
                        const enabled = document.createElement('input');
                        enabled.type = 'checkbox';
                        enabled.className = 'drawing-level-enabled';
                        enabled.checked = style.visible !== false;
                        enabled.addEventListener('change', () => {
                            style.visible = enabled.checked;
                            commit();
                        });
                        const value = document.createElement('input');
                        value.type = 'number';
                        value.step = 'any';
                        value.className = 'drawing-level-value';
                        value.value = String(style.value);
                        value.addEventListener('change', () => {
                            const n = Number(value.value);
                            if (Number.isFinite(n)) style.value = n;
                            commit();
                        });
                        const color = document.createElement('input');
                        color.type = 'color';
                        color.className = 'drawing-level-color';
                        color.value = /^#[0-9a-f]{6}$/i.test(
                            String(style.color || '')) ? String(style.color)
                            : '#1E80F0';
                        color.addEventListener('input', () => {
                            style.color = color.value;
                            commit();
                        });
                        const lineStyle = document.createElement('select');
                        lineStyle.className = 'drawing-level-style';
                        for (const [v, text] of [['', '默认'], ['0', '实线'],
                            ['1', '点线'], ['2', '虚线'], ['3', '长虚线'],
                            ['4', '稀疏点线']]) {
                            const option = document.createElement('option');
                            option.value = v;
                            option.textContent = text;
                            lineStyle.appendChild(option);
                        }
                        lineStyle.value = style.lineStyle === undefined ? ''
                            : String(style.lineStyle);
                        lineStyle.addEventListener('change', () => {
                            if (lineStyle.value === '') delete style.lineStyle;
                            else style.lineStyle = Number(lineStyle.value);
                            commit();
                        });
                        const width = document.createElement('input');
                        width.type = 'number';
                        width.min = '0.5';
                        width.max = '12';
                        width.step = '0.5';
                        width.className = 'drawing-level-width';
                        width.placeholder = '宽';
                        width.value = style.lineWidth === undefined ? ''
                            : String(style.lineWidth);
                        width.addEventListener('change', () => {
                            const n = Number(width.value);
                            if (Number.isFinite(n) && n > 0) {
                                style.lineWidth = n;
                            } else delete style.lineWidth;
                            commit();
                        });
                        const text = document.createElement('input');
                        text.className = 'drawing-level-text';
                        text.placeholder = '标签文字';
                        text.value = String(style.text || '');
                        text.addEventListener('change', () => {
                            const tval = text.value.trim();
                            if (tval) style.text = tval; else delete style.text;
                            commit();
                        });
                        const remove = document.createElement('button');
                        remove.type = 'button';
                        remove.className = 'drawing-level-remove';
                        remove.textContent = '×';
                        remove.addEventListener('click', () => {
                            rows.splice(index, 1);
                            rebuild();
                            commit();
                        });
                        const up = document.createElement('button');
                        up.type = 'button';
                        up.className = 'drawing-level-up';
                        up.textContent = '↑';
                        up.addEventListener('click', () => {
                            if (index <= 0) return;
                            const [row] = rows.splice(index, 1);
                            rows.splice(index - 1, 0, row);
                            rebuild(); commit();
                        });
                        const down = document.createElement('button');
                        down.type = 'button';
                        down.className = 'drawing-level-down';
                        down.textContent = '↓';
                        down.addEventListener('click', () => {
                            if (index >= rows.length - 1) return;
                            const [row] = rows.splice(index, 1);
                            rows.splice(index + 1, 0, row);
                            rebuild(); commit();
                        });
                        line.append(enabled, value, color, lineStyle, width,
                            text, remove, up, down);
                        editor.appendChild(line);
                    });
                    const add = document.createElement('button');
                    add.type = 'button';
                    add.className = 'drawing-level-add';
                    add.textContent = '+ 添加级别';
                    add.addEventListener('click', () => {
                        rows.push({ value: 0.5 });
                        rebuild();
                        commit();
                    });
                    editor.appendChild(add);
                };
                const commit = (): void => {
                    const patch = toolSettingPatch(type, {
                        ...collectWithoutLevels(),
                        levelStyles: serializeLevelStyles(rows),
                    });
                    if (!Object.keys(patch).length) return;
                    this._applyStylePatch(() => patch);
                    this._syncStyleBar();
                };
                const collectWithoutLevels = (): Record<string, unknown> => {
                    const out: Record<string, unknown> = {};
                    for (const item of inputs) {
                        if (item.field.key === 'levelStyles') continue;
                        if (item.read) out[item.field.key] = item.read();
                        else {
                            const el = item.input as HTMLInputElement;
                            out[item.field.key] = item.field.type === 'checkbox'
                                ? el.checked : el.value;
                        }
                    }
                    return out;
                };
                rebuild();
                inputs.push({ field, input: editor,
                    read: () => serializeLevelStyles(rows) });
                row.appendChild(editor);
                panel.appendChild(row);
                continue;
            }
            if (field.type === 'visibility') {
                const editor = document.createElement('div');
                editor.className = 'drawing-settings-visibility';
                const parsed = parseVisibility(field.value);
                for (const meta of VISIBILITY_UNITS) {
                    const band = parsed[meta.unit]
                        || { enabled: true, from: 1, to: meta.max };
                    const line = document.createElement('div');
                    line.className = 'drawing-settings-vis-row';
                    line.dataset.unit = meta.unit;
                    const enabled = document.createElement('input');
                    enabled.type = 'checkbox';
                    enabled.className = 'drawing-settings-vis-enabled';
                    enabled.checked = band.enabled !== false;
                    const unitLabel = document.createElement('span');
                    unitLabel.className = 'drawing-settings-vis-unit';
                    unitLabel.textContent = meta.label;
                    const from = document.createElement('input');
                    from.type = 'number';
                    from.className = 'drawing-settings-input '
                        + 'drawing-settings-vis-from';
                    from.min = '0';
                    from.step = '1';
                    from.value = String(band.from ?? 1);
                    from.disabled = !enabled.checked;
                    const sep = document.createElement('span');
                    sep.className = 'drawing-settings-vis-sep';
                    sep.textContent = '–';
                    const to = document.createElement('input');
                    to.type = 'number';
                    to.className = 'drawing-settings-input '
                        + 'drawing-settings-vis-to';
                    to.min = '0';
                    to.step = '1';
                    to.value = String(band.to ?? meta.max);
                    to.disabled = !enabled.checked;
                    from.addEventListener('change', commit);
                    to.addEventListener('change', commit);
                    enabled.addEventListener('change', () => {
                        from.disabled = !enabled.checked;
                        to.disabled = !enabled.checked;
                        commit();
                    });
                    line.append(enabled, unitLabel, from, sep, to);
                    editor.appendChild(line);
                }
                inputs.push({
                    field, input: editor,
                    read: () => {
                        const out: Record<string, {
                            enabled: boolean; from: number; to: number;
                        }> = {};
                        for (const line of Array.from(
                                editor.querySelectorAll(
                                    '.drawing-settings-vis-row'))) {
                            const unit = String(
                                (line as HTMLElement).dataset?.unit || '');
                            const meta = VISIBILITY_UNITS.find((item) =>
                                item.unit === unit);
                            if (!meta) continue;
                            const en = line.querySelector(
                                '.drawing-settings-vis-enabled') as
                                HTMLInputElement | null;
                            const fromEl = line.querySelector(
                                '.drawing-settings-vis-from') as
                                HTMLInputElement | null;
                            const toEl = line.querySelector(
                                '.drawing-settings-vis-to') as
                                HTMLInputElement | null;
                            const isOn = !!en?.checked;
                            const rawFrom = Number(fromEl?.value);
                            const rawTo = Number(toEl?.value);
                            const from = Number.isFinite(rawFrom)
                                ? Math.max(0, rawFrom) : 1;
                            const to = Number.isFinite(rawTo)
                                ? Math.max(0, rawTo) : meta.max;
                            const low = Math.min(from, to);
                            const high = Math.max(from, to);
                            if (!isOn) {
                                out[unit] = {
                                    enabled: false, from: 1, to: meta.max,
                                };
                            } else if (low > 1 || high < meta.max) {
                                out[unit] = {
                                    enabled: true, from: low, to: high,
                                };
                            }
                        }
                        return serializeVisibility(out as any);
                    },
                });
                row.appendChild(editor);
                panel.appendChild(row);
                continue;
            }
            let input: HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement;
            if (field.type === 'select') {
                const select = document.createElement('select');
                select.className = 'drawing-settings-input';
                for (const opt of field.options || []) {
                    const option = document.createElement('option');
                    option.value = opt.value;
                    option.textContent = opt.label;
                    if (String(opt.value) === String(field.value)) {
                        option.selected = true;
                    }
                    select.appendChild(option);
                }
                select.value = String(field.value);
                select.addEventListener('change', commit);
                input = select;
            } else if (field.type === 'textarea') {
                const area = document.createElement('textarea');
                area.className = 'drawing-settings-input';
                area.rows = 3;
                area.value = String(field.value ?? '');
                if (field.placeholder) area.placeholder = field.placeholder;
                area.style.width = '168px';
                area.style.height = '56px';
                area.style.resize = 'vertical';
                area.addEventListener('change', commit);
                input = area;
            } else {
                const el = document.createElement('input');
                el.className = 'drawing-settings-input';
                if (field.type === 'checkbox') {
                    el.type = 'checkbox';
                    el.checked = !!field.value;
                    el.addEventListener('change', commit);
                } else if (field.type === 'number') {
                    el.type = 'number';
                    if (field.min !== undefined) el.min = String(field.min);
                    if (field.max !== undefined) el.max = String(field.max);
                    if (field.step !== undefined) el.step = String(field.step);
                    el.value = String(field.value);
                    el.addEventListener('change', commit);
                } else if (field.type === 'color') {
                    el.type = 'color';
                    const text = String(field.value || '');
                    el.value = /^#[0-9a-f]{6}$/i.test(text)
                        ? text : '#1E80F0';
                    el.addEventListener('change', commit);
                } else {
                    el.type = 'text';
                    el.value = String(field.value ?? '');
                    if (field.placeholder) el.placeholder = field.placeholder;
                    el.addEventListener('change', commit);
                }
                input = el;
            }
            inputs.push({ field, input });
            row.appendChild(input);
            panel.appendChild(row);
        }
        if (type === 'VolumeProfile') {
            const csvBox = document.createElement('div');
            csvBox.className = 'drawing-settings-csv-actions';
            const fileInput = document.createElement('input');
            fileInput.type = 'file';
            fileInput.accept = '.csv,text/csv';
            fileInput.className = 'drawing-settings-csv-file';
            fileInput.style.display = 'none';
            const pick = document.createElement('button');
            pick.type = 'button';
            pick.className = 'drawing-settings-csv-import';
            pick.textContent = '选择 CSV 文件…';
            pick.title = '选择逐笔 CSV（time,price,volume,direction）并填入上方';
            const storeBtn = document.createElement('button');
            storeBtn.type = 'button';
            storeBtn.className = 'drawing-settings-csv-store';
            storeBtn.textContent = '写入逐笔库';
            storeBtn.title = '把上方 CSV 导入 TickStore 供历史区间复用';
            const applyCsv = (text: string, fileName = ''): void => {
                if (!String(text || '').trim()) return;
                const csvItem = inputs.find((item) =>
                    item.field.key === 'intrabarCsv');
                if (csvItem) {
                    const input = csvItem.input as HTMLTextAreaElement;
                    input.value = text;
                }
                this.importVolumeProfileCsvText(text, fileName, false);
            };
            pick.addEventListener('click', () => {
                try { fileInput.click(); } catch { /* ignore */ }
            });
            fileInput.addEventListener('change', () => {
                const file = (fileInput as any).files?.[0];
                if (!file) return;
                void this._readCsvFile(file).then((text) =>
                    applyCsv(text, String(file?.name || '')));
            });
            storeBtn.addEventListener('click', () => {
                let text = '';
                const csvItem = inputs.find((item) =>
                    item.field.key === 'intrabarCsv');
                if (csvItem) {
                    text = String((csvItem.input as HTMLTextAreaElement)
                        .value || '');
                }
                if (!text.trim()) {
                    fileInput.click();
                    return;
                }
                this.importVolumeProfileCsvText(text, '', true);
            });
            csvBox.append(fileInput, pick, storeBtn);
            panel.appendChild(csvBox);
        }
        if (type === 'VolumeProfile') {
            const nakedBtn = document.createElement('button');
            nakedBtn.type = 'button';
            nakedBtn.className = 'drawing-settings-naked-poc';
            nakedBtn.textContent = 'Naked POC 列表 / 生成水平线';
            nakedBtn.addEventListener('click', () =>
                this.openNakedPocPanel(target));
            panel.appendChild(nakedBtn);
        }
        const close = document.createElement('button');
        close.type = 'button';
        close.className = 'drawing-settings-close';
        close.textContent = '关闭';
        close.addEventListener('click', () => this._closeToolSettings());
        panel.appendChild(close);
        document.body.appendChild(panel);
        const rect = this.styleBar?.getBoundingClientRect?.()
            || this.wrapper?.getBoundingClientRect?.();
        panel.style.left = `${Math.max(8, Math.min(
            Number(rect?.left || 0), window.innerWidth - 300))}px`;
        panel.style.top = `${Math.max(8, Math.min(
            Number(rect?.bottom || 0) + 6, window.innerHeight - 360))}px`;
        const outside = (event: MouseEvent) => {
            const node = event.target as Node | null;
            if (node && panel.contains(node)) return;
            this._closeToolSettings();
        };
        const onKey = (event: KeyboardEvent) => {
            if (event.key === 'Escape') this._closeToolSettings();
        };
        window.setTimeout(() => {
            document.addEventListener('mousedown', outside, true);
            document.addEventListener('keydown', onKey, true);
        }, 0);
        this.settingsCleanup = () => {
            document.removeEventListener('mousedown', outside, true);
            document.removeEventListener('keydown', onKey, true);
        };
        this.settingsPopup = panel;
    }

    private _styleTargets(): Drawing[] {
        if (this.selectedDrawings.size) return [...this.selectedDrawings];
        return this.selectedDrawing ? [this.selectedDrawing] : [];
    }

    private _applyStylePatch(patchFactory: (drawing: Drawing) => Partial<DrawingOptions>): void {
        const targets = this._styleTargets();
        if (!targets.length) return;
        for (const drawing of targets) {
            drawing.applyOptions(patchFactory(drawing));
        }
        this.saveDrawings();
    }

    private _parseColor(value: string): { r: number; g: number; b: number; a: number } | null {
        const text = String(value || '').trim();
        let m = /^#([0-9a-f]{6})$/i.exec(text);
        if (m) {
            const hex = m[1];
            return { r: parseInt(hex.slice(0, 2), 16),
                g: parseInt(hex.slice(2, 4), 16),
                b: parseInt(hex.slice(4, 6), 16), a: 1 };
        }
        m = /^rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)(?:\s*,\s*([\d.]+))?\s*\)$/i.exec(text);
        if (m) {
            return { r: Number(m[1]), g: Number(m[2]), b: Number(m[3]),
                a: m[4] === undefined ? 1 : Math.max(0, Math.min(1, Number(m[4]))) };
        }
        return null;
    }

    private _withAlpha(color: string, alpha: number): string {
        const parsed = this._parseColor(color);
        if (!parsed) return color;
        const a = Math.max(0.05, Math.min(1, Number(alpha) || 1));
        return `rgba(${parsed.r}, ${parsed.g}, ${parsed.b}, ${a})`;
    }

    private _styleBarPinned(): boolean {
        if (this.selectedDrawings.size) return true;
        if (this.styleBarHover || this.styleBarFocused || this.styleBarDropdown) {
            return true;
        }
        try {
            const active = document.activeElement as Node | null;
            if (active && this.styleBar?.contains?.(active)) return true;
        } catch { /* ignore */ }
        return false;
    }

    private _scheduleHideStyleBar(): void {
        if (this._styleBarPinned()) return;
        if (this.styleHideTimer !== undefined) window.clearTimeout(this.styleHideTimer);
        this.styleHideTimer = window.setTimeout(() => {
            this.styleHideTimer = undefined;
            if (this._styleBarPinned()) return;
            if (this.styleBar) this.styleBar.style.display = 'none';
            this.selectedDrawing = null;
        }, 320);
    }

    private _hexColor(value: string): string {
        const text = String(value || '').trim();
        if (/^#[0-9a-f]{6}$/i.test(text)) return text;
        if (/^#[0-9a-f]{3}$/i.test(text)) {
            return '#' + text.slice(1).split('').map((c) => c + c).join('');
        }
        return '#1E80F0';
    }

    /** 样式条「更多」菜单：锁定 / 预警 / 属性 / 统计 / 同步 / 设置 / 管理预设 / 默认 ✓ */
    private _stylePresetMenuItems(): any[] {
        const type = String(this.selectedDrawing?._type || '');
        const rows = listStylePresets(type || undefined);
        return rows.map((row) => ({
            label: row.toolType ? row.name : `${row.name}（全局）`,
            title: row.toolType ? `工具：${row.toolType}` : '全局样式预设',
            run: () => {
                this.applyStylePreset(row.id,
                    type ? { toolType: type } : undefined);
                this._syncStyleBar();
            },
        }));
    }

    private _styleSetDefault(): void {
        const target = this.selectedDrawing || this._styleTargets()[0];
        if (!target) return;
        const colorValue = String((target as any)._baseLineColor
            || target._options.lineColor || '#1E80F0');
        const hex = this._hexColor(colorValue);
        const nextDefaults: { lineColor: string; lineStyle: number;
            width: number; opacity?: number; fillOpacity?: number } = {
            lineColor: hex,
            lineStyle: Number(target._options.lineStyle) || 0,
            width: Number(target._options.width) || 4,
        };
        const parsedTarget = this._parseColor(
            String(target._options.lineColor || ''));
        const targetOpacity = Number((target as any)._styleOpacity
            ?? parsedTarget?.a ?? 1);
        if (Number.isFinite(targetOpacity) && targetOpacity < 1) {
            nextDefaults.opacity = Math.max(0.05, Math.min(1, targetOpacity));
        }
        const targetFillOpacity = Number(
            (target._options as any).fillOpacity);
        if (Number.isFinite(targetFillOpacity)) {
            nextDefaults.fillOpacity = Math.max(0.05,
                Math.min(1, targetFillOpacity));
        }
        saveDrawingDefaults(nextDefaults);
        this.onDrawingDefaults?.(nextDefaults);
        const snapshot: Record<string, any> = {
            ...(target._options as Record<string, any>),
        };
        delete snapshot.text;
        const map = saveToolDrawingDefaults(String(target._type || ''),
            snapshot);
        this.onDrawingToolDefaults?.(map);
        this._flashStyleBar('已设为默认');
    }

    private _styleToggleLock(): void {
        const targets = this._styleTargets();
        if (!targets.length) return;
        const lockTo = !targets.every((drawing) => drawing.locked === true);
        for (const drawing of targets) drawing.setLocked?.(lockTo);
        this._syncStyleBar();
        this.saveDrawings();
    }

    private _styleOpenAlert(anchor: HTMLElement): void {
        const target = this.selectedDrawing || this._styleTargets()[0];
        if (!target) return;
        if (String(target._type || '') === 'VolumeProfile') {
            this._openVolumeAlertMenu(target, anchor);
        } else {
            this._emitDrawingAlert(target);
        }
    }

    private _styleToggleSync(): void {
        const targets = this._styleTargets();
        if (!targets.length) return;
        const allSynced = targets.every((item) =>
            (item as any)._sync === 'layout');
        for (const target of targets) {
            if (allSynced) {
                delete (target as any)._sync;
                continue;
            }
            (target as any)._sync = 'layout';
            if (this.onDrawingSync) this.onDrawingSync(target);
            else {
                try {
                    window.dispatchEvent(new CustomEvent(
                        'minibt-drawing-sync', { detail: { drawing: target } }));
                } catch { /* ignore */ }
            }
        }
        this.saveDrawings();
        this._syncStyleBar();
    }

    private _clearStyleMenuPointer(): void {
        try { this.styleMenuPointerCleanup?.(); } catch { /* ignore */ }
        this.styleMenuPointerCleanup = null;
    }

    private _trackStyleMenuPointer(): void {
        this._clearStyleMenuPointer();
        this.styleMenuPointer = null;
        try {
            const track = (event: any) => {
                const x = Number(event?.clientX);
                const y = Number(event?.clientY);
                if (Number.isFinite(x) && Number.isFinite(y)) {
                    this.styleMenuPointer = { x, y };
                }
            };
            document.addEventListener('pointerdown', track, true);
            document.addEventListener('mousedown', track, true);
            this.styleMenuPointerCleanup = () => {
                document.removeEventListener('pointerdown', track, true);
                document.removeEventListener('mousedown', track, true);
            };
        } catch { /* ignore */ }
    }

    private _openStyleBarMoreMenu(anchor: HTMLElement): void {
        this._trackStyleMenuPointer();
        const targets = this._styleTargets();
        const target = this.selectedDrawing || targets[0];
        if (!target) return;
        const type = String(target._type || '');
        const allLocked = targets.every((drawing) => drawing.locked === true);
        const allSynced = targets.every((drawing) =>
            (drawing as any)._sync === 'layout');
        const items: any[] = [{
            label: allLocked ? '解锁' : '锁定',
            title: '锁定后禁止拖动与删除',
            run: () => this._styleToggleLock(),
        }];
        if (isDrawingAlertType(type)) {
            items.push({
                label: '预警',
                title: '创建画线联动预警',
                run: () => this._styleOpenAlert(anchor),
            });
        }
        items.push({
            label: '属性',
            title: '打开画线属性面板',
            run: () => {
                const at = this.styleMenuPointer;
                this._clearStyleMenuPointer();
                this.openPropsPanel(at);
            },
        });
        if (supportsEventStats(type)) {
            items.push({
                label: '统计',
                title: '画线事件统计',
                run: () => this._openDrawingStatsPanel(target, anchor),
            });
        }
        items.push({
            label: allSynced ? '已同步（点击取消）' : '同步',
            title: allSynced ? '停止布局同步' : '同步到同布局并开启跟随',
            run: () => this._styleToggleSync(),
        });
        if (toolSettingFields(type, target._options as any).length) {
            items.push({
                label: '设置',
                title: '工具参数设置',
                run: () => this._openToolSettings(),
            });
        }
        const submenu = this._stylePresetMenuItems();
        if (!submenu.length) {
            submenu.push({ label: '暂无预设', disabled: true });
        }
        submenu.push({ separator: true });
        submenu.push({
            label: '管理 / 导入导出…',
            run: () => this.openStylePresets(),
        });
        items.push({
            label: '管理预设',
            title: '样式预设 / 主题方案',
            submenu,
        });
        items.push({ separator: true });
        items.push({
            label: '默认',
            title: '把当前样式设为新画线默认样式',
            run: () => this._styleSetDefault(),
        });
        const rect = anchor?.getBoundingClientRect?.()
            || { left: 8, bottom: 40 };
        showMenu(Math.round(Number(rect.left || 0)),
            Math.round(Number(rect.bottom || 0) + 4), items);
    }

    private _ensureStyleBar(): HTMLDivElement {
        if (this.styleBar) return this.styleBar;
        const bar = document.createElement('div');
        bar.className = 'drawing-style-bar';
        bar.style.display = 'none';
        const color = document.createElement('input');
        color.type = 'color';
        color.className = 'drawing-style-color';
        color.title = '线条颜色';
        const width = document.createElement('select');
        width.className = 'drawing-style-width';
        width.title = '线宽';
        for (const value of [1, 2, 3, 4]) {
            const option = document.createElement('option');
            option.value = String(value);
            option.textContent = `${value}px`;
            width.appendChild(option);
        }
        const style = document.createElement('select');
        style.className = 'drawing-style-line';
        style.title = '线条样式';
        for (const [value, label] of [
            [String(LineStyle.Solid), '实线'],
            [String(LineStyle.Dotted), '点线'],
            [String(LineStyle.Dashed), '虚线'],
            [String(LineStyle.LargeDashed), '长虚线'],
        ] as Array<[string, string]>) {
            const option = document.createElement('option');
            option.value = value;
            option.textContent = label;
            style.appendChild(option);
        }
        const opacity = document.createElement('input');
        opacity.type = 'range';
        opacity.className = 'drawing-style-opacity';
        opacity.min = '0.1';
        opacity.max = '1';
        opacity.step = '0.05';
        opacity.value = '1';
        opacity.title = '线条透明度';
        const fill = document.createElement('input');
        fill.type = 'color';
        fill.className = 'drawing-style-fill';
        fill.title = '填充颜色';
        fill.style.display = 'none';
        const fillOpacity = document.createElement('input');
        fillOpacity.type = 'range';
        fillOpacity.className = 'drawing-style-fill-opacity';
        fillOpacity.min = '0.05';
        fillOpacity.max = '1';
        fillOpacity.step = '0.05';
        fillOpacity.value = '1';
        fillOpacity.title = '填充透明度';
        fillOpacity.style.display = 'none';
        const font = document.createElement('input');
        font.type = 'number';
        font.className = 'drawing-style-font';
        font.min = '8';
        font.max = '40';
        font.step = '1';
        font.title = '文字大小';
        font.style.width = '46px';
        font.style.display = 'none';
        const count = document.createElement('span');
        count.className = 'drawing-style-count';
        count.style.display = 'none';
        const textBtn = document.createElement('button');
        textBtn.type = 'button';
        textBtn.className = 'drawing-style-btn drawing-style-text';
        textBtn.textContent = '文字';
        textBtn.title = '编辑画线文字（也可双击画线）';
        const copy = document.createElement('button');
        copy.type = 'button';
        copy.className = 'drawing-style-btn drawing-style-icon-btn drawing-style-copy';
        copy.title = '复制选中的画线（Ctrl+C）';
        copy.innerHTML = '<svg width="15" height="15" viewBox="0 0 24 24" '
            + 'fill="none" stroke="currentColor" stroke-width="1.8" '
            + 'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
            + '<rect x="9" y="9" width="11" height="11" rx="2"/>'
            + '<path d="M5 15V6a2 2 0 0 1 2-2h9"/></svg>';
        const paste = document.createElement('button');
        paste.type = 'button';
        paste.className = 'drawing-style-btn drawing-style-icon-btn drawing-style-paste';
        paste.title = '粘贴画线（Ctrl+V；支持跨格 / 跨窗口）';
        paste.innerHTML = '<svg width="15" height="15" viewBox="0 0 24 24" '
            + 'fill="none" stroke="currentColor" stroke-width="1.8" '
            + 'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
            + '<rect x="5" y="5" width="14" height="16" rx="2"/>'
            + '<path d="M9 5V3h6v2"/><path d="M9 11h6M9 15h6"/></svg>';
        const del = document.createElement('button');
        del.type = 'button';
        del.className = 'drawing-style-btn drawing-style-icon-btn drawing-style-delete';
        del.title = '删除画线';
        del.innerHTML = '<svg width="15" height="15" viewBox="0 0 24 24" '
            + 'fill="none" stroke="currentColor" stroke-width="1.8" '
            + 'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
            + '<path d="M4 7h16"/><path d="M9 7V4h6v3"/>'
            + '<path d="M6 7l1 13h10l1-13"/><path d="M10 11v6M14 11v6"/></svg>';
        const moreBtn = document.createElement('button');
        moreBtn.type = 'button';
        moreBtn.className = 'drawing-style-btn drawing-style-icon-btn drawing-style-more';
        moreBtn.title = '更多操作';
        moreBtn.innerHTML = '<svg width="16" height="16" viewBox="0 0 24 24" '
            + 'fill="currentColor" aria-hidden="true">'
            + '<circle cx="5" cy="12" r="1.8"/><circle cx="12" cy="12" r="1.8"/>'
            + '<circle cx="19" cy="12" r="1.8"/></svg>';
        const alignGroup = document.createElement('span');
        alignGroup.className = 'drawing-style-align-group';
        alignGroup.style.display = 'none';
        const alignDefs: Array<[string, string, string]> = [
            ['left', '左对齐', '左'], ['centerH', '水平居中', '中'],
            ['right', '右对齐', '右'], ['top', '顶对齐', '上'],
            ['centerV', '垂直居中', '垂'], ['bottom', '底对齐', '下'],
            ['distributeH', '水平等距分布', '横'], ['distributeV', '垂直等距分布', '纵'],
            ['rotateLeft', '逆时针旋转 15°', '↺'],
            ['rotateRight', '顺时针旋转 15°', '↻'],
            ['scaleUp', '放大 110%', '+'],
            ['scaleDown', '缩小 90%', '−'],
            ['gridCopy', '复制为 2×2 网格', '⊞'],
        ];
        for (const [mode, title, label] of alignDefs) {
            const btn = document.createElement('button');
            btn.type = 'button';
            btn.className = 'drawing-style-btn drawing-style-align';
            btn.dataset.mode = mode;
            btn.textContent = label;
            btn.title = title;
            btn.addEventListener('click', () => {
                if (mode === 'distributeH') this.distributeSelected('h');
                else if (mode === 'distributeV') this.distributeSelected('v');
                else if (mode === 'rotateLeft') this.rotateSelected(-15);
                else if (mode === 'rotateRight') this.rotateSelected(15);
                else if (mode === 'scaleUp') this.scaleSelected(1.1);
                else if (mode === 'scaleDown') this.scaleSelected(0.9);
                else if (mode === 'gridCopy') this.duplicateSelectionGrid(2, 2);
                else this.alignSelected(mode);
                this._syncStyleBar();
            });
            alignGroup.appendChild(btn);
        }

        const apply = (patch: Partial<DrawingOptions>): void => {
            this._applyStylePatch(() => patch);
        };
        color.addEventListener('input', () => {
            this._applyStylePatch((drawing) => {
                const alpha = Number((drawing as any)._styleOpacity ?? 1);
                (drawing as any)._baseLineColor = color.value;
                return { lineColor: this._withAlpha(color.value, alpha) };
            });
        });
        opacity.addEventListener('input', () => {
            const value = Math.max(0.1, Math.min(1, Number(opacity.value) || 1));
            this._applyStylePatch((drawing) => {
                const base = String((drawing as any)._baseLineColor
                    || drawing._options.lineColor || color.value);
                (drawing as any)._styleOpacity = value;
                return { lineColor: this._withAlpha(base, value) };
            });
        });
        width.addEventListener('change', () =>
            apply({ width: Math.max(1, Number(width.value) || 2) }));
        style.addEventListener('change', () =>
            apply({ lineStyle: Number(style.value) as LineStyle }));
        fill.addEventListener('input', () =>
            apply({ fillColor: fill.value } as Partial<DrawingOptions>));
        fillOpacity.addEventListener('input', () =>
            apply({ fillOpacity: Math.max(0.05, Math.min(1,
                Number(fillOpacity.value) || 1)) } as Partial<DrawingOptions>));
        font.addEventListener('change', () =>
            apply({ fontSize: Math.max(8, Math.min(40,
                Number(font.value) || 12)) } as Partial<DrawingOptions>));
        textBtn.addEventListener('click', () => {
            const target = this._styleTargets()[0];
            if (target) this.editDrawingText(target);
        });
        copy.addEventListener('click', () => this.copySelection());
        paste.addEventListener('click', () => this.pasteClipboard());
        del.addEventListener('click', () => {
            const targets = this._styleTargets();
            if (!targets.length) return;
            for (const target of targets) this._drawingTool.delete(target);
            this.selectedDrawings.clear();
            this._syncSelectionFlags();
            this._hideStyleBarNow();
        });
        moreBtn.addEventListener('click', (event) => {
            event.preventDefault();
            event.stopPropagation();
            this._openStyleBarMoreMenu(moreBtn);
        });
        bar.append(count, alignGroup, color, opacity, width, style, fill,
            fillOpacity, font, textBtn, copy, paste, del, moreBtn);
        const keepOpen = () => {
            if (this.styleHideTimer !== undefined) {
                window.clearTimeout(this.styleHideTimer);
                this.styleHideTimer = undefined;
            }
        };
        bar.addEventListener('pointerenter', () => {
            this.styleBarHover = true;
            keepOpen();
        });
        bar.addEventListener('pointerdown', (event) => {
            this.styleBarHover = true;
            keepOpen();
            const target = event.target as HTMLElement | null;
            if (target?.tagName?.toLowerCase() === 'select') {
                this.styleBarDropdown = true;
            }
        }, true);
        bar.addEventListener('pointerleave', () => {
            this.styleBarHover = false;
            if (this.styleBarDropdown || this.styleBarFocused) return;
            this._scheduleHideStyleBar();
        });
        bar.addEventListener('focusin', () => {
            this.styleBarFocused = true;
            keepOpen();
        });
        bar.addEventListener('focusout', () => {
            window.setTimeout(() => {
                try {
                    if (bar.contains(document.activeElement)) return;
                } catch { /* ignore */ }
                this.styleBarFocused = false;
                this._scheduleHideStyleBar();
            }, 0);
        });
        // 两个下拉菜单（线宽 / 线型）：原生弹层期间保持设置条不收起 ✓
        const dropdownSelects: HTMLSelectElement[] = [width, style];
        for (const select of dropdownSelects) {
            const lock = () => {
                this.styleBarDropdown = true;
                this.styleBarHover = true;
                keepOpen();
            };
            const unlock = () => {
                window.setTimeout(() => {
                    this.styleBarDropdown = false;
                    this._scheduleHideStyleBar();
                }, 180);
            };
            select.addEventListener('pointerdown', lock);
            select.addEventListener('mousedown', lock);
            select.addEventListener('focus', lock);
            select.addEventListener('change', unlock);
            select.addEventListener('blur', unlock);
            select.addEventListener('keydown', (event: KeyboardEvent) => {
                if (event.key === 'Escape') unlock();
            });
        }
        document.body.appendChild(bar);
        this.styleBar = bar;
        return bar;
    }

    private _syncStyleBar(): void {
        this._refreshStylePresetSelect();
        const target = this.selectedDrawing;
        const bar = this.styleBar;
        if (!target || !bar) return;
        const primary = this._styleTargets()[0] || target;
        const color = bar.querySelector<HTMLInputElement>('.drawing-style-color');
        const opacity = bar.querySelector<HTMLInputElement>('.drawing-style-opacity');
        const width = bar.querySelector<HTMLSelectElement>('.drawing-style-width');
        const style = bar.querySelector<HTMLSelectElement>('.drawing-style-line');
        const fill = bar.querySelector<HTMLInputElement>('.drawing-style-fill');
        const font = bar.querySelector<HTMLInputElement>('.drawing-style-font');
        const count = bar.querySelector<HTMLElement>('.drawing-style-count');
        const lock = bar.querySelector<HTMLButtonElement>('.drawing-style-lock');
        const parsed = this._parseColor(String(primary._options.lineColor || ''));
        const baseColor = String((primary as any)._baseLineColor
            || (parsed
                ? `rgba(${parsed.r}, ${parsed.g}, ${parsed.b}, 1)`
                : primary._options.lineColor || ''));
        if (color) color.value = this._hexColor(baseColor);
        if (opacity) opacity.value = String((primary as any)._styleOpacity
            ?? parsed?.a ?? 1);
        if (width) width.value = String(Math.max(1, Math.min(4,
            Number(primary._options.width) || 2)));
        if (style) style.value = String(Number(primary._options.lineStyle ?? 0));
        if (fill) {
            const hasFill = Object.prototype.hasOwnProperty.call(
                primary._options, 'fillColor')
                || Object.prototype.hasOwnProperty.call(
                    primary._options, 'fillEnabled');
            fill.style.display = hasFill ? '' : 'none';
            const fillOpacityEl = bar.querySelector<HTMLInputElement>(
                '.drawing-style-fill-opacity');
            if (fillOpacityEl) {
                fillOpacityEl.style.display = hasFill ? '' : 'none';
                const parsedFill = this._parseColor(String(
                    (primary._options as any).fillColor || ''));
                fillOpacityEl.value = String(
                    (primary._options as any).fillOpacity
                    ?? parsedFill?.a ?? 1);
            }
            if (hasFill) fill.value = this._hexColor(
                String((primary._options as any).fillColor || '#1E80F0'));
        }
        if (font) {
            const hasFont = Object.prototype.hasOwnProperty.call(
                primary._options, 'fontSize');
            font.style.display = hasFont ? '' : 'none';
            if (hasFont) font.value = String(
                Number((primary._options as any).fontSize) || 12);
        }
        if (count) {
            const n = this._styleTargets().length;
            count.textContent = n > 1 ? `已选 ${n}` : '';
            count.style.display = n > 1 ? '' : 'none';
            const alignGroup = bar.querySelector<HTMLElement>(
                '.drawing-style-align-group');
            if (alignGroup) {
                alignGroup.style.display = n > 1 ? '' : 'none';
                for (const btn of Array.from(alignGroup.querySelectorAll(
                        '.drawing-style-align')) as HTMLButtonElement[]) {
                    const mode = String(btn.dataset?.mode || '');
                    if (mode === 'distributeH' || mode === 'distributeV') {
                        btn.disabled = n < 3;
                    }
                }
            }
        }
        if (lock) {
            const allLocked = this._styleTargets().every((d) => d.locked === true);
            lock.classList.toggle('on', allLocked);
            lock.textContent = allLocked ? '解锁' : '锁定';
        }
        const syncBtn = bar.querySelector<HTMLButtonElement>(
            '.drawing-style-sync');
        if (syncBtn) {
            const allSynced = this._styleTargets().every((d) =>
                (d as any)._sync === 'layout');
            syncBtn.classList.toggle('on', allSynced);
            syncBtn.textContent = allSynced ? '已同步' : '同步';
            syncBtn.title = allSynced
                ? '停止布局同步（点击）'
                : '同步到布局并开启跟随';
        }
        const alertBtn = bar.querySelector<HTMLButtonElement>(
            '.drawing-style-alert');
        if (alertBtn) {
            alertBtn.style.display = isDrawingAlertType(
                String(primary._type || '')) ? '' : 'none';
        }
        const textBtn = bar.querySelector<HTMLButtonElement>(
            '.drawing-style-text');
        if (textBtn) {
            textBtn.style.display = isEditableTextType(
                String(primary._type || '')) ? '' : 'none';
        }
        const statsBtn = bar.querySelector<HTMLButtonElement>(
            '.drawing-style-stats');
        if (statsBtn) {
            statsBtn.style.display = supportsEventStats(
                String(primary._type || '')) ? '' : 'none';
        }
        const settingsBtn = bar.querySelector<HTMLButtonElement>(
            '.drawing-style-settings');
        if (settingsBtn) {
            const fields = toolSettingFields(String(primary._type || ''),
                primary._options as any);
            settingsBtn.style.display = fields.length ? '' : 'none';
        }
        if (this.selectedDrawings.size) this._syncPropsPanel();
    }

    private _showStyleBar(drawing: Drawing): void {
        // 清理旧版「统一画线 Inspector」残留浮层，避免切页后关不掉 ✓
        try {
            document.body.querySelectorAll?.('.drawing-inspector-panel')
                .forEach((node: any) => node?.remove?.());
        } catch { /* ignore */ }
        if (this.styleHideTimer !== undefined) {
            window.clearTimeout(this.styleHideTimer);
            this.styleHideTimer = undefined;
        }
        this.selectedDrawing = drawing;
        const bar = this._ensureStyleBar();
        this._syncStyleBar();
        bar.style.display = 'flex';
        const rect = this.wrapper?.getBoundingClientRect?.();
        if (rect && rect.width > 0) {
            const width = bar.offsetWidth || 280;
            let left = rect.left + rect.width / 2 - width / 2;
            let top = rect.bottom - 54;
            try {
                // ★ P9：浮动条跟随选中画线的屏幕位置（优先画线上方）
                const ts = drawing.chart.timeScale();
                const series = drawing.series;
                let minX = Infinity, maxX = -Infinity;
                let minY = Infinity, maxY = -Infinity;
                for (const point of drawing.points || []) {
                    if (!point) continue;
                    const x = point.time
                        ? ts.timeToCoordinate(
                            chartTimeOf(drawing.chart, point.time))
                        : ts.logicalToCoordinate(point.logical);
                    const y = series.priceToCoordinate(point.price);
                    if (x === null || x === undefined
                            || y === null || y === undefined) continue;
                    minX = Math.min(minX, Number(x));
                    maxX = Math.max(maxX, Number(x));
                    minY = Math.min(minY, Number(y));
                    maxY = Math.max(maxY, Number(y));
                }
                if (Number.isFinite(minX) && Number.isFinite(minY)) {
                    left = rect.left + (minX + maxX) / 2 - width / 2;
                    top = rect.top + minY - 42;
                    if (top < 8) top = rect.top + maxY + 12;
                }
            } catch { /* not attached / test stub → 保持底部定位 */ }
            bar.style.left = `${Math.max(8, Math.min(
                left, window.innerWidth - width - 8))}px`;
            bar.style.top = `${Math.max(8, Math.min(
                top, window.innerHeight - 48))}px`;
        } else {
            bar.style.left = '60px';
            bar.style.top = '120px';
        }
    }

    private _hideStyleBarNow(): void {
        this._closeStatsPopup();
        if (this.styleHideTimer !== undefined) {
            window.clearTimeout(this.styleHideTimer);
            this.styleHideTimer = undefined;
        }
        this.styleBarHover = false;
        this._clearStyleMenuPointer();
        if (this.styleBar) this.styleBar.style.display = 'none';
        this._closeToolSettings();
        this.selectedDrawing = null;
        this.selectedDrawings.clear();
        this._syncSelectionFlags();
        this._syncPropsPanel();
    }

    drawingDataOf(drawing: Drawing): Record<string, any> {
        const clone = (value: unknown): any => {
            try { return JSON.parse(JSON.stringify(value)); }
            catch { return value; }
        };
        const id = (drawing as any)._id
            || (drawing as any)._drawingId || '';
        return {
            ...(id ? { id: String(id) } : {}),
            type: drawing._type,
            points: clone(drawing.points),
            options: clone(drawing._options),
            ...(drawing._paneKey ? { pane: drawing._paneKey } : {}),
            ...((drawing as any)._sync
                ? { sync: String((drawing as any)._sync) } : {}),
            ...((drawing as any)._hidden ? { hidden: true } : {}),
            ...((drawing._options as any)?.name
                ? { name: String((drawing._options as any).name) } : {}),
        };
    }

    drawingDataArray(): Array<Record<string, any>> {
        return this._drawingTool.drawings.map((drawing) =>
            this.drawingDataOf(drawing));
    }

    /** Item 13：导出 / 导入画线 JSON / CSV ✓ */
    exportDrawingsJson(): string {
        return exportDrawingsJson(
            this.drawingDataArray() as unknown as DrawingIoItem[]);
    }

    exportDrawingsCsv(): string {
        return exportDrawingsCsv(
            this.drawingDataArray() as unknown as DrawingIoItem[]);
    }

    importDrawingsText(
        text: string, format: 'json' | 'csv' = 'json',
        mode: 'merge' | 'replace' = 'merge',
    ): number {
        let items: DrawingIoItem[] = [];
        try {
            items = parseDrawingsImport(text, format);
        } catch { return 0; }
        if (!items.length) return 0;
        if (mode === 'replace') {
            for (const drawing of [...this._drawingTool.drawings]) {
                this._drawingTool.delete(drawing, false);
            }
            this._pendingPaneDrawings = [];
            this.selectedDrawings.clear();
        }
        const existingIds = new Set(this._drawingTool.drawings.map((drawing) =>
            String((drawing as any)._id || '')).filter(Boolean));
        const importedIds = new Set<string>();
        let count = 0;
        for (const item of items) {
            const data: Record<string, any> = {
                ...item,
                points: (item.points || []).map((point: any) =>
                    point && typeof point === 'object' ? { ...point } : point),
                options: { ...(item.options || {}) },
            };
            let id = String(item.id || '');
            if (!id || existingIds.has(id) || importedIds.has(id)) {
                id = newDrawingId();
            }
            existingIds.add(id);
            importedIds.add(id);
            data.id = id;
            if (item.name) data.options.name = item.name;
            if (item.hidden) data.hidden = true;
            if (this.addDrawingData(data, { silent: true })) count += 1;
        }
        if (count) {
            this.saveDrawings();
            this._syncStyleBar();
            this._syncPropsPanel();
        }
        return count;
    }

    /** Item 13：把当前格画线复制到另一个 ToolBox（用于另一合约/另一格）✓ */
    copyDrawingsToBox(target: ToolBox, mode: 'merge' | 'replace' = 'merge',
                      selectedOnly = false): number {
        const targets = selectedOnly ? this._styleTargets()
            : this._drawingTool.drawings;
        if (!targets.length) return 0;
        const items = targets.map((drawing) => this.drawingDataOf(drawing));
        return target.importDrawingsText(JSON.stringify({ items }), 'json',
            mode);
    }

    /** 确保画线有稳定 id（预警 / 布局同步都靠它关联）✓ */
    ensureDrawingId(drawing?: Drawing | null): string {
        const target = drawing || this._drawingTool.drawings[
            this._drawingTool.drawings.length - 1] || null;
        if (!target) return '';
        let id = String((target as any)._id || '');
        if (!id) {
            id = 'dw' + Math.random().toString(36).slice(2, 9)
                + Date.now().toString(36).slice(-4);
            (target as any)._id = id;
            this.saveDrawings();
        }
        return id;
    }

    addDrawingData(
        data: Record<string, any>,
        options?: { offsetLogical?: number; offsetPricePct?: number;
                    silent?: boolean },
    ): boolean {
        const build = DRAWING_BUILDERS[String(data?.type || '')];
        if (!build) return false;
        try {
            const offsetLogical = Number(options?.offsetLogical) || 0;
            const offsetPricePct = Number(options?.offsetPricePct) || 0;
            const interval = offsetLogical
                ? (this._drawingTool.barIntervalSeconds?.() || 60) : 60;
            const rawPoints = Array.isArray(data.points) ? data.points : [];
            const points = rawPoints.map((raw: any) => {
                if (!raw || typeof raw !== 'object') return raw;
                const point = { ...raw };
                if (offsetLogical) {
                    if (typeof point.logical === 'number') {
                        point.logical += offsetLogical;
                    }
                    if (typeof point.time === 'number') {
                        point.time += interval * offsetLogical;
                    }
                }
                if (offsetPricePct && typeof point.price === 'number') {
                    point.price *= 1 + offsetPricePct / 100;
                }
                return point;
            });
            const drawing = build(points, data.options || {});
            if (data.id) (drawing as any)._id = String(data.id);
            if (data.sync) (drawing as any)._sync = String(data.sync);
            if (data.hidden) drawing.setHidden?.(true);
            if (data.name) drawing.applyOptions?.({ name: String(data.name) } as any);
            const pane = String(data.pane || '');
            if (pane) {
                drawing._paneKey = pane;
                const target = this._paneSeriesFor(pane);
                if (target) this.addNewDrawing(drawing, target);
                else this._pendingPaneDrawings.push({
                    ...data, points, options: data.options || {},
                });
            } else {
                this.addNewDrawing(drawing);
            }
            if (!options?.silent) this.saveDrawings();
            return true;
        } catch {
            return false;
        }
    }

    /** 布局同步开关（新画线自动标记 sync:'layout' 并同步其它格）✓ */
    setLayoutSync(on: boolean): void {
        this.layoutSyncOn = !!on;
    }

    /** 合约元数据（仓位工具默认合约乘数来自 volume_multiple ✓） */
    setContractMeta(meta: { pointValue?: number; marginRate?: number;
        symbol?: string } | null): void {
        const next = meta || {};
        this.contractMeta = {
            pointValue: Number(next.pointValue) > 0
                ? Number(next.pointValue) : undefined,
            marginRate: Number(next.marginRate) > 0
                ? Number(next.marginRate) : undefined,
            ...(next.symbol
                ? { symbol: String(next.symbol) }
                : (this.contractMeta.symbol
                    ? { symbol: this.contractMeta.symbol } : {})),
        };
    }

    private _withContractDefaults(
        type: new (...args: any[]) => Drawing,
        options?: Partial<DrawingOptions>,
    ): Partial<DrawingOptions> | undefined {
        const name = String((type as any)?.name || '');
        const isPosition = name === 'LongPosition' || name === 'ShortPosition';
        if (!isPosition) return options;
        const pointValue = Number(this.contractMeta.pointValue);
        if (!(pointValue > 0)) return options;
        const marginRate = Number(this.contractMeta.marginRate);
        return {
            pointValue,
            ...(marginRate > 0 ? { marginRate } : {}),
            ...(options || {}),
        } as Partial<DrawingOptions>;
    }

    /** 批量同步已有画线（标记 sync:'layout' 并保存触发同步）✓ */
    markAllDrawingsSync(mode: 'layout' | null): number {
        let count = 0;
        for (const drawing of this._drawingTool.drawings) {
            if (mode === 'layout') {
                if ((drawing as any)._sync !== 'layout') count += 1;
                (drawing as any)._sync = 'layout';
            } else {
                if ((drawing as any)._sync) count += 1;
                delete (drawing as any)._sync;
            }
        }
        this.saveDrawings();
        return count;
    }

    /** 其它格推送来的布局同步集合：按 id 合并 / 更新 / 移除 ✓ */
    applyLayoutSyncSet(items: Array<Record<string, any>>): boolean {
        const map = new Map<string, Record<string, any>>();
        for (const item of items || []) {
            if (!item || !item.id) continue;
            map.set(String(item.id), item);
        }
        let changed = false;
        for (const drawing of [...this._drawingTool.drawings]) {
            if ((drawing as any)._sync !== 'layout') continue;
            const id = String((drawing as any)._id || '');
            if (id && map.has(id)) continue;
            this._drawingTool.delete(drawing, false);
            changed = true;
        }
        for (const item of map.values()) {
            const id = String(item.id || '');
            const existing = this._drawingTool.drawings.find((drawing) =>
                String((drawing as any)._id || '') === id);
            if (existing) {
                const current = this.drawingDataOf(existing);
                const next = this._offsetData(item, 0, 0);
                const nextOptions = next.options || {};
                const samePoints = JSON.stringify(current.points)
                    === JSON.stringify(next.points);
                const sameOptions = Object.keys(nextOptions).every((key) =>
                    JSON.stringify((current.options || {})[key])
                    === JSON.stringify(nextOptions[key]));
                if (!samePoints || !sameOptions) {
                    this._drawingTool.delete(existing, false);
                    this.addDrawingData(item, { silent: true });
                    changed = true;
                }
                continue;
            }
            this.addDrawingData(item, { silent: true });
            changed = true;
        }
        if (changed) this.saveDrawings();
        return changed;
    }

    private _offsetData(data: Record<string, any>, offsetLogical: number,
                        offsetPricePct: number): Record<string, any> {
        const interval = offsetLogical
            ? (this._drawingTool.barIntervalSeconds?.() || 60) : 60;
        const rawPoints = Array.isArray(data.points) ? data.points : [];
        const points = rawPoints.map((raw: any) => {
            if (!raw || typeof raw !== 'object') return raw;
            const point = { ...raw };
            if (offsetLogical) {
                if (typeof point.logical === 'number') {
                    point.logical += offsetLogical;
                }
                if (typeof point.time === 'number') {
                    point.time += interval * offsetLogical;
                }
            }
            if (offsetPricePct && typeof point.price === 'number') {
                point.price *= 1 + offsetPricePct / 100;
            }
            return point;
        });
        return { ...data, points,
            options: data.options ? { ...data.options } : {} };
    }

    private _cancelActiveTool(): void {
        this.pendingTextEdit = false;
        if (this.activeIcon) {
            this.activeIcon.div.classList.remove('active-toolbox-button');
        }
        this.activeIcon = null;
        this.activeType = null;
        this.activeOptions = undefined;
        this._hideStyleBarNow();
        this._drawingTool.stopDrawing();
        this.cursorGuide.setMode('default');
        window.setCursor('default');
        this.cursorButton?.classList.remove('active-toolbox-button');
    }

    private _closeGroupMenu(): void {
        try {
            this.groupMenuCleanup?.();
        } catch { /* ignore */ }
        this.groupMenuCleanup = null;
        this.groupMenu = null;
    }

    /** 分类菜单（Talyx 风格：图标 + 名称 + 快捷键，贴按钮右侧弹出 ✓） */
    private _openGroupMenu(state: ToolbarGroupState, anchor: HTMLElement): void {
        this._closeGroupMenu();
        const panel = document.createElement('div');
        panel.className = 'drawing-group-menu';
        const title = document.createElement('div');
        title.className = 'drawing-group-menu-title';
        title.textContent = state.meta.label;
        panel.appendChild(title);
        const search = document.createElement('input');
        search.type = 'text';
        search.className = 'drawing-group-search';
        search.placeholder = '搜索全部画线工具…';
        panel.appendChild(search);
        const list = document.createElement('div');
        list.className = 'drawing-group-list';
        panel.appendChild(list);
        const buildRows = (): void => {
            list.textContent = '';
            const query = String(search.value || '').trim().toLowerCase();
            let defs: DrawingToolDef[];
            if (query) {
                defs = DRAWING_TOOLS.filter((def) =>
                    `${def.label} ${def.id} ${def.category}`
                        .toLowerCase().includes(query)).slice(0, 40);
            } else {
                const recent = this.recentToolIds();
                const favs = this.favoriteToolIds();
                const ordered: DrawingToolDef[] = [];
                for (const id of [...favs, ...recent]) {
                    const def = DRAWING_TOOLS.find((item) => item.id === id);
                    if (def && !ordered.includes(def)) ordered.push(def);
                }
                for (const def of state.defs) {
                    if (!ordered.includes(def)) ordered.push(def);
                }
                defs = ordered;
            }
            for (const def of defs) {
                const row = document.createElement('button');
                row.type = 'button';
                row.className = 'drawing-group-item'
                    + (def.id === state.current.id ? ' on' : '');
                row.dataset.tool = def.id;
                row.title = def.label;
                const shortcut = DRAWING_TOOL_SHORTCUTS[def.id] || '';
                const favorite = this.favoriteToolIds().includes(def.id);
                row.innerHTML = wrapSvgGroup(def.icon)
                    + `<span class="drawing-group-item-label">${def.label}</span>`
                    + (shortcut ? `<kbd>${shortcut}</kbd>` : '')
                    + `<span class="drawing-group-fav${favorite ? ' on' : ''}">★</span>`;
                row.addEventListener('click', (event) => {
                    const target = event.target as HTMLElement | null;
                    if (target?.classList?.contains('drawing-group-fav')) {
                        event.preventDefault();
                        event.stopPropagation();
                        this.toggleFavoriteTool(def.id);
                        buildRows();
                        return;
                    }
                    this._closeGroupMenu();
                    const targetState = this.groupStates.find((item) =>
                        item.defs.includes(def)) || state;
                    targetState.current = def;
                    this._paintGroupButton(targetState.button, def);
                    this._selectGroupTool(targetState, def);
                });
                list.appendChild(row);
            }
        };
        search.addEventListener('input', buildRows);
        buildRows();
        document.body.appendChild(panel);
        const rect = anchor.getBoundingClientRect();
        const width = panel.offsetWidth || 236;
        const height = panel.offsetHeight || 280;
        panel.style.left = `${Math.max(8, Math.min(
            rect.right + 8, window.innerWidth - width - 8))}px`;
        panel.style.top = `${Math.max(8, Math.min(
            rect.top, window.innerHeight - height - 8))}px`;
        const outside = (event: MouseEvent) => {
            const target = event.target as Node | null;
            if (target && (panel.contains(target)
                    || anchor.contains(target))) return;
            this._closeGroupMenu();
        };
        const onKey = (event: KeyboardEvent) => {
            if (event.key === 'Escape') this._closeGroupMenu();
        };
        const cleanup = () => {
            panel.remove();
            document.removeEventListener('mousedown', outside, true);
            document.removeEventListener('keydown', onKey, true);
        };
        this.groupMenu = panel;
        this.groupMenuCleanup = cleanup;
        window.setTimeout(() => {
            if (this.groupMenu !== panel) return;
            document.addEventListener('mousedown', outside, true);
            document.addEventListener('keydown', onKey, true);
        }, 0);
    }

    /** 十字光标菜单：5 种鼠标十字线样式（Talyx 风格分类菜单 ✓） */
    private _openCrosshairMenu(anchor: HTMLElement): void {
        this._closeGroupMenu();
        const panel = document.createElement('div');
        panel.className = 'drawing-group-menu drawing-crosshair-menu';
        const title = document.createElement('div');
        title.className = 'drawing-group-menu-title';
        title.textContent = '鼠标十字线';
        panel.appendChild(title);
        const presets: Array<[string, string, string]> = [
            ['classic', '常规（跟随深/浅主题）', 'var(--desk-text, #d8d9db)'],
            ['tradingview', 'TradingView 紫色宽线', '#9B7DFF'],
            ['native', 'pylightcharts 原生', '#6b7280'],
            ['neon', '霓虹青色', '#00e5ff'],
            ['minimal', '细点线', 'rgba(120,130,145,.6)'],
        ];
        for (const [value, label, color] of presets) {
            const row = document.createElement('button');
            row.type = 'button';
            row.className = 'drawing-group-item drawing-crosshair-item'
                + (value === this.crosshairStyle ? ' on' : '');
            row.dataset.crosshair = value;
            row.title = label;
            row.innerHTML = `<span class="drawing-crosshair-dot"
                style="background:${color}"></span>`
                + `<span class="drawing-group-item-label">${label}</span>`
                + (value === this.crosshairStyle
                    ? '<span class="drawing-crosshair-check">✓</span>' : '');
            row.addEventListener('click', () => {
                this.crosshairStyle = value;
                this.onCrosshairChange?.(value);
                this._closeGroupMenu();
            });
            panel.appendChild(row);
        }
        document.body.appendChild(panel);
        this._positionGroupMenu(panel, anchor);
    }

    private _positionGroupMenu(panel: HTMLDivElement,
                               anchor: HTMLElement): void {
        const rect = anchor.getBoundingClientRect();
        const width = panel.offsetWidth || 236;
        const height = panel.offsetHeight || 280;
        panel.style.left = `${Math.max(8, Math.min(
            rect.right + 8, window.innerWidth - width - 8))}px`;
        panel.style.top = `${Math.max(8, Math.min(
            rect.top, window.innerHeight - height - 8))}px`;
        const outside = (event: MouseEvent) => {
            const target = event.target as Node | null;
            if (target && (panel.contains(target)
                    || anchor.contains(target))) return;
            this._closeGroupMenu();
        };
        const onKey = (event: KeyboardEvent) => {
            if (event.key === 'Escape') this._closeGroupMenu();
        };
        const cleanup = () => {
            panel.remove();
            document.removeEventListener('mousedown', outside, true);
            document.removeEventListener('keydown', onKey, true);
        };
        this.groupMenu = panel;
        this.groupMenuCleanup = cleanup;
        window.setTimeout(() => {
            if (this.groupMenu !== panel) return;
            document.addEventListener('mousedown', outside, true);
            document.addEventListener('keydown', onKey, true);
        }, 0);
    }

    /** 从菜单启动工具（不经过左侧快捷按钮 ✓） */
    private _beginTool(type: new (...args: any[]) => Drawing): void {
        if (this.activeIcon) {
            this.activeIcon.div.classList.remove('active-toolbox-button');
            this.activeIcon = null;
        }
        this._drawingTool.stopDrawing();
        this.cursorGuide.setMode('default');
        window.setCursor('crosshair');
        this._drawingTool.beginDrawing(
            type, this._withContractDefaults(type, undefined));
    }

    /** 设置面板 / 后端同步过来的十字线样式 ✓ */
    setCrosshairStyle(value: string): void {
        this.crosshairStyle = String(value || 'classic');
    }

    /** 光标模式：十字线 / 水平 / 垂直 / 默认（不保存画线 ✓） */
    setCursorMode(mode: CursorMode): void {
        this._drawingTool.stopDrawing();
        if (this.activeIcon) {
            this.activeIcon.div.classList.remove('active-toolbox-button');
            this.activeIcon = null;
        }
        this.cursorButton?.classList.remove('active-toolbox-button');
        this.cursorGuide.setMode(mode);
        window.setCursor(mode === 'default' ? 'default' : 'crosshair');
    }

    private _makeToolBoxElement(DrawingType: new (...args: any[]) => Drawing, keyCmd: string, paths: string, rotate=false, label='') {
        const elem = document.createElement('div')
        elem.classList.add("toolbox-button");
        // 鼠标悬停看到工具名称（`趋势线 · TrendLine（Alt+T）` ✓）；
        // 原生 title：浏览器 / Qt WebEngine 都自带气泡，不额外加 DOM ✓
        if (label) {
            const shortcut = keyCmd.startsWith('Key') ? `Alt+${keyCmd.slice(3)}` : '';
            elem.title = shortcut ? `${label}（${shortcut}）` : label;
        }

        const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
        svg.setAttribute("width", "29");
        svg.setAttribute("height", "29");

        const group = document.createElementNS("http://www.w3.org/2000/svg", "g");
        group.innerHTML = paths
        // 颜色交给 CSS（.toolbox-button g）：fill / color 用 var(--color)，
        // 这样深浅主题切换时图标描边/填充会跟着换，而不是永远用默认灰。

        svg.appendChild(group)
        elem.appendChild(svg);

        const icon: Icon = {div: elem, group: group, type: DrawingType}

        elem.addEventListener('click', () => this._onIconClick(icon));

        this._commandFunctions.push((event: KeyboardEvent) => {
            if (this._handlerID !== window.handlerInFocus) return false;

            if (event.altKey && event.code === keyCmd) {
                event.preventDefault()
                this._onIconClick(icon);
                return true
            }
            return false;
        })

        if (rotate == true) {
            svg.style.transform = 'rotate(90deg)';
            svg.style.transformBox = 'fill-box';
            svg.style.transformOrigin = 'center';
        }

        return elem
    }

    private _onIconClick(icon: Icon) {
        if (this.activeIcon) {

            this.activeIcon.div.classList.remove('active-toolbox-button');
            window.setCursor('crosshair');
            this._drawingTool?.stopDrawing()
            if (this.activeIcon === icon) {
                this.activeIcon = null
                return 
            }
        }
        this.activeIcon = icon
        this.activeIcon.div.classList.add('active-toolbox-button')
        window.setCursor('crosshair');
        this._drawingTool?.beginDrawing(this.activeIcon.type,
            this._withContractDefaults(this.activeIcon.type, undefined));
    }

    removeActiveAndSave = () => {
        this.cursorGuide.setMode('default');
        window.setCursor('default');
        const created = this._drawingTool.drawings[
            this._drawingTool.drawings.length - 1] as any;
        if (this.layoutSyncOn && created && created._sync === undefined) {
            created._sync = 'layout';
        }
        this.saveDrawings()
        if (this.pendingTextEdit && created
                && isEditableTextType(String(created._type || ''))) {
            this.pendingTextEdit = false;
            try { this.editDrawingText(created); } catch { /* ignore */ }
        } else {
            this.pendingTextEdit = false;
        }
        if (this.keepDrawing && this.activeIcon && this.activeType) {
            // 连续画线：保留当前工具，继续下一次绘制 ✓
            this._drawingTool.stopDrawing();
            this._drawingTool.beginDrawing(this.activeType, this.activeOptions);
            window.setCursor('crosshair');
            return;
        }
        if (this.activeIcon) this.activeIcon.div.classList.remove('active-toolbox-button')
        this.activeIcon = null
        this.activeType = null;
        this.activeOptions = undefined;
        this.cursorButton?.classList.remove('active-toolbox-button');
        this._hideStyleBarNow();
    }

    addNewDrawing(d: Drawing, series?: ISeriesApi<SeriesType>) {
        this._drawingTool.addNewDrawing(d, series);
        this.applyVisibilityForCycle();
    }

    /** 注入副图 pane → series 解析器（指标图层更新后由 Desk 调用 ✓） */
    setPaneSeriesResolver(
        resolver: ((paneKey: string) => ISeriesApi<SeriesType> | null) | null,
    ): void {
        this._paneSeriesResolver = resolver;
        this.retryPaneDrawings();
    }

    /** 注入 paneIndex → {paneKey, series}（工具箱在副图点击时定位目标 ✓） */
    setPaneTargetResolver(
        resolver: ((paneIndex: number) => {
            key: string; series: ISeriesApi<SeriesType>;
        } | null) | null,
    ): void {
        this._drawingTool.setPaneTargetResolver(resolver);
    }

    private _paneSeriesFor(paneKey: string): ISeriesApi<SeriesType> | null {
        try {
            return this._paneSeriesResolver?.(paneKey) || null;
        } catch {
            return null;
        }
    }

    /** pane 出现 / 重建后：把待恢复或已脱落的副图画线重新挂上 ✓ */
    retryPaneDrawings(): void {
        if (this._pendingPaneDrawings.length) {
            const rest: Array<Record<string, any>> = [];
            for (const item of this._pendingPaneDrawings) {
                const pane = String(item.pane || '');
                const target = pane ? this._paneSeriesFor(pane) : null;
                if (!target) { rest.push(item); continue; }
                const build = DRAWING_BUILDERS[String(item.type || '')];
                if (!build) continue;
                try {
                    const drawing = build(item.points || [], item.options || {});
                    if (item.id) (drawing as any)._id = String(item.id);
                    if (item.sync) (drawing as any)._sync = String(item.sync);
                    drawing._paneKey = pane;
                    this._drawingTool.addNewDrawing(drawing, target);
                } catch { rest.push(item); }
            }
            this._pendingPaneDrawings = rest;
        }
        for (const drawing of this._drawingTool.drawings) {
            const pane = String(drawing._paneKey || '');
            if (!pane) continue;
            const target = this._paneSeriesFor(pane);
            if (!target) continue;
            try {
                if (drawing.attachedSeries?.() !== target) {
                    this._drawingTool.reattachDrawing(drawing, target);
                }
            } catch { /* ignore */ }
        }
    }

    /**
     * 用指定价格直接画一条水平线（价格轴 `+` 菜单用 ✓）
     *
     * 走的是和工具箱「水平线」完全相同的 HorizontalLine 类，所以拖动 / 删除 /
     * 保存 / 重启恢复都一致。`paneKey` + `targetSeries` 用于副图水平线 ✓
     */
    addHorizontalLine(price: number, paneKey?: string,
                      targetSeries?: ISeriesApi<SeriesType>): boolean {
        const value = Number(price);
        if (!Number.isFinite(value)) return false;
        const pane = String(paneKey || '');
        const line = new HorizontalLine(
            { time: null, logical: 0 as never, price: value },
            {},
        );
        if (pane) {
            line._paneKey = pane;
            const target = targetSeries || this._paneSeriesFor(pane);
            if (!target) return false;
            this.addNewDrawing(line, target);
        } else {
            this.addNewDrawing(line);
        }
        this.saveDrawings();
        return true;
    }

    /** 全局隐藏 / 显示本格所有画线（不删除，重新显示可恢复 ✓） */
    setDrawingsVisible(visible: boolean) {
        this.drawingsVisibleOn = !!visible;
        this.applyVisibilityForCycle();
    }

    /** 每画线周期可见性：设置当前格周期并立即刷新显隐 ✓ */
    setTimeframeCycle(cycleSeconds: number): void {
        const value = Number(cycleSeconds);
        this.timeframeCycle = Number.isFinite(value) && value > 0 ? value : 0;
        this.applyVisibilityForCycle();
    }

    /** 按 drawingsVisibleOn + 每画线 visibility 重新应用显隐 ✓ */
    applyVisibilityForCycle(): void {
        for (const drawing of this._drawingTool.drawings) {
            const visibility = (drawing._options as any)?.visibility;
            const show = this.drawingsVisibleOn
                && isDrawingVisibleOnCycle(visibility, this.timeframeCycle);
            drawing.setVisible(show);
        }
        this._wireVolumeProfileDrawings();
    }

    /** 给本格 VolumeProfile 画线接上逐笔分布请求回调 ✓ */
    private _wireVolumeProfileDrawings(): void {
        for (const drawing of this._drawingTool.drawings) {
            if (String(drawing._type || '') !== 'VolumeProfile') continue;
            const target = drawing as any;
            if (!this.onVolumeProfileIntrabar) {
                target.requestIntrabar = null;
                continue;
            }
            target.requestIntrabar = (req: Record<string, any>) => {
                const drawingId = this.ensureDrawingId(drawing);
                const options = (drawing as any)._options || {};
                this.onVolumeProfileIntrabar?.({
                    ...req,
                    drawing_id: drawingId,
                    csv: String(options.intrabarCsv || ''),
                    use_bars_fallback: options.useBarsFallback !== false,
                    tick_days: Number(options.tickDays) || 5,
                });
            };
        }
    }

    /** 删除菜单用：当前格全部画线（index 对应当前数组顺序 ✓） */
    drawingItems(): Array<{index: number; type: string; label: string;
        id?: string; visible?: boolean; name?: string}> {
        return this._drawingTool.drawings.map((drawing, index) => ({
            index,
            type: String(drawing._type || ''),
            id: String((drawing as any)._id || ''),
            visible: drawing.visible !== false,
            name: String((drawing._options as any)?.name || ''),
            label: String((drawing._options as any)?.name || '')
                || DRAWING_TYPE_LABELS[String(drawing._type || '')]
                || String(drawing._type || '画线'),
        }));
    }

    deleteDrawing(index: number): boolean {
        const drawing = this._drawingTool.drawings[index];
        if (!drawing) return false;
        this._drawingTool.delete(drawing);
        return true;
    }

    get drawingsVisible() {
        return this.drawingsVisibleOn;
    }

    clearDrawings() {
        this._drawingTool.clearDrawings();
        this._pendingPaneDrawings = [];
    }

    saveDrawings = () => {
        try { (this._drawingTool as any).invalidateSpatialIndex?.(); }
        catch { /* ignore */ }
        try { this.updateDynamicTextFromSeries(); } catch { /* ignore */ }
        try { resetLabelFrame(); } catch { /* ignore */ }
        const drawingMeta: Array<Record<string, any>> = []
        for (const d of this._drawingTool.drawings) {
            if (!(d as any)._id) {
                (d as any)._id = 'dw' + Math.random().toString(36).slice(2, 9)
                    + Date.now().toString(36).slice(-4);
            }
            drawingMeta.push({
                id: (d as any)._id,
                type: d._type,
                points: d.points,
                options: d._options,
                ...(d._paneKey ? { pane: d._paneKey } : {}),
                ...((d as any)._sync ? { sync: (d as any)._sync } : {}),
            });
        }
        // 暂存中的副图画线（对应指标还没就绪）也必须保留，否则一次普通
        // 保存就会把副图水平线从持久化里抹掉 ✗
        for (const item of this._pendingPaneDrawings) {
            drawingMeta.push({ ...item });
        }
        const string = JSON.stringify(drawingMeta);
        this.applyVisibilityForCycle();
        window.callbackFunction(`save_drawings${this._handlerID}_~_${string}`)
    }

    /**
     * 把已加载的画线**按时间重新对齐**到当前的 bar（K 线到了 / 窗口长度变了 ✓）
     *
     * 为什么要单独暴露：加载画线时（刚打开图表）`series.data()` 常常还是空的，
     * `repositionOnTime()` 只能先保住保存的坐标；K 线到齐后必须再对齐一次，
     * 否则用旧 bar 序号画在错的位置（用户 2026-11-26：重开图表画线起点不对 ✗）。
     */
    repositionDrawings() {
        this._drawingTool.repositionOnTime();
        try { this.updateDynamicTextFromSeries(); } catch { /* ignore */ }
    }

    /** 已加载的画线个数（宿主自检：内容还在、画布空了 → 重新加载 ✓） */
    drawingCount() {
        return this._drawingTool.drawings.length
            + this._pendingPaneDrawings.length;
    }

    /** 正在画 / 正在拖 → 宿主**别**来重载（会打断用户操作 ✓） */
    drawingBusy() {
        return this._drawingTool.isBusy();
    }

    loadDrawings(drawings: any[]) { // TODO any
        // 保存格式：{type, points, options}。工具箱一共 13 种画线，之前这里
        // 只还原 5 种，斐波那契/测量/通道/仓位/叉形线/三角形/斐波那契扩展/
        // 江恩扇形会被静默丢弃。这里补齐全部类型，未知类型只告警不报错。
        const builders: Record<string, (points: any[], options: any) => Drawing> = DRAWING_BUILDERS;

        this._pendingPaneDrawings = [];
        drawings.forEach((d) => {
            const build = builders[d.type];
            if (!build) {
                console.warn('loadDrawings: unsupported drawing type', d.type);
                return;
            }
            try {
                const drawing = build(d.points || [], d.options || {});
                if (d.id) (drawing as any)._id = String(d.id);
                if (d.sync) (drawing as any)._sync = String(d.sync);
                if (d.hidden) drawing.setHidden?.(true);
                const pane = String(d.pane || '');
                if (pane) {
                    drawing._paneKey = pane;
                    const target = this._paneSeriesFor(pane);
                    if (target) {
                        this._drawingTool.addNewDrawing(drawing, target);
                    } else {
                        this._pendingPaneDrawings.push({
                            ...(d.id ? { id: String(d.id) } : {}),
                            type: d.type,
                            points: d.points || [],
                            options: d.options || {},
                            ...(d.sync ? { sync: String(d.sync) } : {}),
                            pane,
                        });
                    }
                } else {
                    this._drawingTool.addNewDrawing(drawing);
                }
            } catch (err) {
                console.warn('loadDrawings: failed to restore', d.type, err);
            }
        })
        this.retryPaneDrawings();

        // 存下来的是「时间 + bar 序号」，而 bar 序号只在保存它的那个周期里成立。
        // 切周期后（或换了一份数据后）必须按新周期的 bar 把序号重算一遍，否则画线
        // 会落在错误的位置。放在这里，恢复的入口就自带对齐。
        this._drawingTool.repositionOnTime();
        this.applyVisibilityForCycle();
    }
}
