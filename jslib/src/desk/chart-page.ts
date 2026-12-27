/**
 * ChartPage — one chart tab (mirrors miniqt 看盘窗口).
 *
 * Structure:
 *
 *   ┌ toolbar ─────────────────────────────────────────────┐
 *   │ symbol │ + │ 1分 ▾ │ 图表类型 ▾ │ 指标 ▾ │ 🔔 ▶ │ …  │
 *   ├ chart host (Lib.Handler → LWC) ───────────────────────┤
 *   │  candles + volume + position line                    │
 *   ├ ohlc line ───────────────────────────────────────────┤
 *   └ (bottom dock + right quote panel live in P3/P2) ──────┘
 *
 * P0 renders the toolbar, an empty chart and the OHLC line; data arrives in P2.
 */
import { TABLE_HOVER_IDLE_MS, layoutThemeTag, type ChartBar } from './chart-page-shared';
import { ct, ctf } from './chart-text-i18n';
import { type AccountPayload, type ExportRow, type SearchItem, type ReplayBar, type ParamMeta, type IndicatorStyleState, type IndicatorLine, type IndicatorPayload, type MenuItem, type PriceLineOrder, type ComparePayload, type AnnotationPick, type MarkerCategory, type MarkerNodeEntry, type ChartIconChoice, type ChartIconKind, type ChartViewSettings, type MarkerPick, type MarkerRecord, type GroupLine, type ChartExtraSettings, type ChartSettingsSnapshot, type IndicatorGroup, type SpriteItem, type PageHistorySnapshot, type BookData, Handler, scheduleFrame, setHtmlIfChanged, setStyle, observeResize, scheduleResize, scheduleResizeWithRetry, Drawing, normalizePaneRatio, showChartContextMenu, EYE_CLOSED, EYE_OPEN, GEAR, HorizontalLine, AccountDock, TicketBar, AlertDialog, IndicatorPicker, showExportHistory, SymbolSearch, TemplatePicker, CHART_KINDS, createChartSeries, heikinAshiBars, isMainCandleKind, volumeCandleData, LayoutManager, LayoutParamsDialog, SaveLayoutDialog, REPLAY_SEEKS, REPLAY_SPEEDS, Replay, replayCycleOptions, openParamPopover, openIndicatorSettings, chartOptions, chartPalette, themeTokens, uiPalette, crosshairOptions, VpOverlay, IndicatorLayer, showMenu, showMenuBelow, createPricePlusButton, openPriceLineMenu, addBadgeAction, openBadgeMenu, openOrderModifyDialog, openIndicatorAlertDialog, CompareSeries, clipReplayCompareBars, compareLegendHtml, compareSymbolBlockReason, filterCompareCandidates, openCompareCandleDialog, openChartIconPicker, ANNOTATION_META, IMAGE_BASE_WIDTH, annotationLabel, createAnnotationNode, openMarkerMenu, markerNodeSignature, glyphIconSvg, iconBaseSize, iconChoiceFields, iconKindOfRecord, iconValueOfRecord, stickerDataUrl, CROSSHAIR_MODES, chartBackgroundOptions, crosshairModeValue, defaultChartView, loadMarkerStore, markerSettingKey, normalizeChartView, normalizeMarkerStore, openBackgroundDialog, openMarkerDialog, isMarkerIconRecord, removeMarkerIcons, removeMarkersKeepIcons, saveMarkerStore, openIndicatorGroupSettings, formatKlineInfo, defaultChartExtra, defaultChartSettingsSnapshot, normalizeChartExtra, normalizeChartSettingsSnapshot, colorWithOpacity, gridStyleValue, openChartSettings, priceModeValue, cloneChartSettings, globalDefaultsFromSettings, updateChartWatermark, watermarkMode, closeIndicatorMenu, dedupeIndicatorItems, groupIndicatorLines, filterIndicatorGroupsForPane, renderIndicatorLegend, indicatorLineLabel, indicatorLineValue, latestValueText, KeyboardSprite, isTypingTarget, ICON_BELL, ICON_CAMERA, ICON_DEPTH, ICON_LINK, ICON_ORDER_BOOK, ICON_PANEL, ICON_PAUSE, ICON_PENCIL, ICON_STEP, ICON_PLAY, ICON_REWIND, ICON_REDO, ICON_TRASH, ICON_CODE, ICON_COMPARE, ICON_UNDO, PageHistory, UNDOABLE_CHART_COMMANDS, QuotePanel, getToolboxOn, setToolboxOn, TOOLBOX_KEY_REALTIME, layoutIconSvg, openLayoutPicker, prefetchChartExtras,
    prefetchChartLayout, prefetchChartSettings,
    prefetchChartDock, prefetchChartCompare,
    prefetchChartVp, prefetchHandlerToolBox, installChartPageSharedMethods,
    type ChartSharedMethods } from './chart-common';
import { DrawingsSync } from './drawings-sync';
import { buildReplayTicket, type ReplayTicket } from './replay-ticket';
import {
    addToGroup as watchAddToGroup, groupSymbols as watchGroupSymbols,
    isFavorite as watchIsFavorite, removeFromGroup as watchRemoveFromGroup,
    toggleFavorite as watchToggleFavorite, writableGroups as watchWritableGroups,
} from './chart-common';

// 图例图标（齿轮 / 眼睛）和 miniqt 共用同一套 SVG ✓

// 「代码」页签（个人指标 / 策略编辑器，CodeMirror 懒加载 ✓）
import { EditorPanel } from './editor-panel';
import { editorOptionsFromSettings } from './editor-options';
import { HeatOverlay } from './heat-overlay';
import { COMPRESS_GAPS_KEY, axisForBars, readCompressGapsPref,
         type ChartTimeAxis } from './chart-time-axis';
import { setChartTimeMap } from '../drawing/time-map';
import { isBrickChartKind } from './chart-projection';
import { createLazyEditorPanel } from './editor-panel-loader';
import { CodeEditor } from './code-editor';
import { bindPickerBackend, bindPickerState, restorePickerState,
         setPickerRemote } from './picker-state';

import { createSeriesMarkers } from 'lightweight-charts';
import {
    saveDrawingDefaults, replaceToolDrawingDefaults,
} from '../drawing/options';
import { isDrawingAlertType, drawingAlertLabel } from '../drawing/drawing-alert';

// 回放时的本地模拟交易控件（和本地图表同一个 ✓）

// 工具栏图标：单色 SVG（`currentColor`）→ 深浅主题都对 ✓

import type { ChartAiMode, ChartAiRequest } from './chart-ai';

export type { ChartBar } from './chart-page-shared';

export interface ChartPageOptions {
    symbol: string;
    /** LSP 服务地址（app 传进来；undefined = 还没起来 ✓）——
     *  ★ 以前**忘了传**，于是实时图表页的编辑器永远「LSP 未启用」，
     *    只有本地图表页（启动时打开的那个）能用（用户实测 2026-11-18 ✗） */
    lsp?: () => {
        url: string; root: string;
        minibtPath?: string; sysPathCount?: number;
    } | undefined;
    /** 本页页签 id（`chart:SHFE.rb2610`）：二级报价 / 买卖盘按页路由 ✓ */
    pageId?: string;
    name?: string;
    /** 按合约取行情名称（水印「名称」用；行情行到了即可显示 ✓） */
    nameOf?: (symbol: string) => string;
    cycle?: number;
    /** toolbar → backend */
    /** 换周期（`cell` = 鼠标最后点击的那一格 ✓） */
    onCycleChange?: (cycle: number, cell?: number) => void;
    onChartTypeChange?: (kind: string) => void;
    onIndicatorMenu?: () => void;
    onClose?: () => void;
    /** dock 里的动作（切账户 / 平反全 / 刷新）→ 交给 DeskApp 转发 ✓ */
    onCommand?: (cmd: string, payload?: unknown) => void;
    /** 侧栏行情源状态：5 个登录接口「重连」= 打开对应登录框 ✓ */
    onOpenLogin?: (kind: string) => void;
    /** 侧栏审计跳转：预警中心 / 热力图 / 规则来源筛选 ✓ */
    onOpenAlerts?: () => void;
    onOpenHeatmap?: () => void;
    onOpenHeatmapRule?: (rule: Record<string, unknown>) => void;
    onOpenHeatmapRuleMenu?: (rule: Record<string, unknown>) => void;
    /** 加指标（快捷收藏 / 选择器）→ 交给 DeskApp ✓ */
    onAddIndicator?: (key: string, params?: Record<string, unknown>) => void;
    /** 前端自己弹个提示（`app.toast` ✓） */
    onToast?: (level: string, text: string) => void;
    /** ★ 收藏的指标（`{key,label,provider,params}`） */
    favorites?: Array<Record<string, unknown>>;
    /** ★ 收藏的策略 */
    strategyFavorites?: Array<Record<string, unknown>>;
    /** 主题（副图背景色要用 ✓） */
    theme?: 'light' | 'dark';
    /**
     * 工具栏「买卖盘」→ 交给 DeskApp 持久化 + 通知后端订阅 / 退订盘口 ✓
     *
     * ⚠ 2026-11-04 起**只保留工具栏统一开关**（去掉逐格 👁）——
     * `cells` = 当前布局每格的 `{cell, name}`，后端按格订阅盘口 ✓
     */
    onTicketAll?: (visible: boolean,
                   cells: Array<{ cell: number; name: string }>) => void;
    /** 全局买卖盘开关（打开页面时恢复 ✓） */
    ticketVisibleOf?: () => boolean;
    /** 右键「AI 分析行情」→ 收集页面上下文后交给 App 发送给 PI ✓ */
    onAiAnalyze?: (request: ChartAiRequest) => void;
    /** 右侧栏 PI 菜单：PI 助手页 / 悬浮球（编辑器入口由本页自己处理）✓ */
    onOpenPiAssistant?: (path?: string, line?: number) => void;
    onOpenPiFloat?: () => void;
}

/** Chart kinds miniqt really supports (the other 11 are disabled placeholders). */
/** 回放按钮的图标（miniqt 的 rewind ✓） */
const REWIND_SVG = ICON_REWIND;

/** 回放工具条里「更换周期」的选项（和 miniqt 的 PERIODS 一致 ✓） */
const REPLAY_CYCLES: Array<{ cycle: number; label: string }> = [
    { cycle: 30, label: '30秒' }, { cycle: 60, label: '1分' },
    { cycle: 300, label: '5分' }, { cycle: 900, label: '15分' },
    { cycle: 1800, label: '30分' }, { cycle: 3600, label: '1时' },
    { cycle: 86400, label: '1日' },
];

/**
 * 布局预设（**支持跨格**）✓
 *
 * `cells` 里每项是 `[列, 行, 列跨, 行跨]`（都从 0 开始）——「上下左下右」
 * 这种要让上边一格横跨两列，所以不能再用「cols×rows 个等宽格子」✗
 */
// ★ 布局规格（纯数据 / 纯函数）单独放 `layout-spec.ts` → 能直接单测 ✓
//   这里 **import + re-export**：本文件内部还要用，只 `export from` 用不了 ✗
import {
    DESK_LAYOUTS, REPLAY_PADDING, REPLAY_WINDOW, TV_LAYOUTS,
    layoutSpecByKey, layoutSpecFlow, layoutSpecForCount, layoutSpecOf,
} from './layout-spec';
import type { DeskLayoutSpec } from './layout-spec';

export {
    DESK_LAYOUTS, REPLAY_PADDING, REPLAY_WINDOW, TV_LAYOUTS, layoutSpecByKey,
    layoutSpecFlow, layoutSpecForCount, layoutSpecOf,
};
export type { DeskLayoutSpec };

export { CHART_KINDS };

/**
 * 周期预设（复刻 miniqt / TradingView 的 `周期` 菜单 ✓）
 *
 * 结构照 `tradingview/周期菜单.png`：`秒 / 分 / 时 / 天` **二级菜单** +
 * 顶部「＋ 添加自定义周期…」+ 底部「范围」；`值` 单位是**秒**。
 */
import { CYCLE_GROUPS, CYCLES, cycleLabel, type PosSide } from './chart-cycle-shared';
export { CYCLE_GROUPS, CYCLES, cycleLabel };
export type { PosSide };

export class ChartPage {
    readonly __chartPage = true;
    public readonly element: HTMLDivElement;
    public cycle: number;

    private readonly legend: HTMLDivElement;
    private readonly host: HTMLDivElement;
    private readonly cycleLabel: HTMLSpanElement;
    private handler: Handler | null = null;
    private sideRail: any = null;
    private bottomBar: any = null;
    private readonly cells: Handler[] = [];
    private grid: HTMLDivElement | null = null;
    private layout: { cols: number; rows: number } = { cols: 1, rows: 1 };
    /** 当前布局规格（哪格跨几列 / 几行 ✓） */
    private spec: DeskLayoutSpec = layoutSpecByKey('single');
    /** 「设置」里的图表项（字号 / 涨跌色 / 鼠标标签色 ✓） */
    private fontSize = 14;
    private customCrosshair = '';
    private crosshairStyle = 'classic';
    private toolBoxOn = getToolboxOn(TOOLBOX_KEY_REALTIME);
    /** 最近一次全量 K 线的根数：增量合并时不要无限向左多出 1 根 ✓ */
    private barLimit = 0;
    /** 设置里的图表数据长度（首屏第一次全量按它兜底 ✓） */
    private dataLength = 0;
    private watermarkMode = 'name';
    private symbolSearchDisplay: 'code' | 'name' = 'name';
    /** 每格的 handler id（画线保存回调 `save_drawings<id>` 用它找格 ✓） */
    private readonly cellHandlerIds: string[] = [];
    /**
     * **每格**自己的周期（秒）：`cellCycles[i]`；没设过 → 跟页面周期 ✓
     *
     * 用户 2026-11-03：多布局里工具栏周期菜单只对格 1 生效、右键菜单却把
     * **所有格**都换掉 ✗ → 周期改成按格存，工具菜单 / 右键都只作用于
     * 鼠标最后点击的那一格。
     */
    private readonly cellCycles: number[] = [];
    /**
     * 换周期后「等后端确认」的兜底状态（用户 2026-11-26 ✓）
     *
     * 工具栏是**先改按钮、再等后端**（要立刻有反应）；如果这一刀切不过去
     * （周期不支持 / 有策略 / 数据一直没到），按钮就不能停在新周期上 ✗。
     * 后端会推 `cycle` 补丁纠正（`adoptCellCycle`），这里再留一个计时器，
     * 连不上后端时也能自己退回原周期 ✓
     */
    private _cyclePending: { cell: number; from: number; at: number } | null
        = null;
    private _cycleRevertTimer: number | undefined;
    /** 多布局画线：共用一个工具 + 按 `合约|周期` 持久化 ✓ */
    private drawingsSync: DrawingsSync | null = null;
    /** 左侧「画线」导航栏（整个图表区共用一条，对称于右侧二级报价 ✓） */
    private drawRail: HTMLDivElement | null = null;
    /** 当前被搬进导航栏的那个工具箱（换格 / 关闭时要能放回去 ✓） */
    private railBox: { div: HTMLElement; parent: HTMLElement | null } | null
        = null;
    /** 「预警」对话框（Lib.AlertDialog，复刻 miniqt 的创建预警 ✓） */
    private alertDialog: AlertDialog | null = null;
    /** 指标「更多 → 原始码」只读 CodeMirror 视图 ✓ */
    private sourceView: HTMLDivElement | null = null;
    /** 正在修改的预警 id（null = 新建 ✓） */
    private editingAlertId: unknown = null;
    /** 已知的预警列表（右键「清除预警」是否可用 ✓） */
    private alertItems: Array<Record<string, unknown>> = [];
    private alertLog: Array<Record<string, unknown>> = [];
    private tradeButton: HTMLButtonElement | null = null;
    /** 键盘精灵（空格键：搜指标 / 策略 / 合约 / 股票 ✓） */
    private sprite: KeyboardSprite | null = null;
    private spriteHotkey: ((event: KeyboardEvent) => void) | null = null;
    /** 底部「代码」编辑器（第一次点「编辑器」才创建 ✓） */
    private editor: EditorPanel | null = null;
    /** 编辑器相关设置（面板惰性创建时也要拿到 ✓） */
    private editorSettings: Record<string, unknown> = {};
    private editorButton: HTMLButtonElement | null = null;
    private dockSplitter: HTMLDivElement | null = null;
    /** 底部面板高度（可拖；存 settings.dock_height ✓） */
    private dockHeight = 232;
    /** 底部面板占整个图表页的比例（窗口缩放时按它一起缩放 ✓） */
    private dockRatio = 1 / 3;
    /** 第一次拿到数据 / 页面还没宽度时 → 等 resize 完成后 fit 一次 ✓ */
    private needsFit = true;
    /** 底部面板是否被「最大化」（隐藏图表区 ✓） */
    private dockMaximized = false;
    private chartStatusAutoHideSeconds = 10;
    /** 最大化前的高度 / 比例（恢复用 ✓） */
    private dockRestoreHeight = 0;
    private dockRestoreRatio = 1 / 3;
    /** 有没有按「页面 1/3」定过初始高度 ✓ */
    private _dockSized = false;
    /** 回放时的本地模拟交易控件（进回放才显示 ✓） */
    /** 统一交易面板（天勤模拟 / 实盘 / 回放的本地模拟 共用 ✓） */
    private ticket: ReplayTicket | null = null;
    /** 交易是否可用（后端 `trading_state` ✓） */
    private tradeEnabled = false;
    /** 交易面板的**标的**（默认 = 本页合约；未锁定时跟随图表点击 ✓） */
    private tradeSymbol = '';
    /** 锁定：不跟随图表点击 / 🔍 不可用 ✓ */
    private tradeLocked = false;
    /** 🔍 的用途（`trade` = 只换交易标的；`chart` = 换图表合约 ✓） */
    private searchFor: 'chart' | 'trade' = 'chart';

    get canTrade(): boolean {
        return this.tradeEnabled;
    }
    /** 进回放前记住的可视范围（退出时恢复 ✓） */
    private savedRanges: Array<{ from: number; to: number } | null> = [];
    /** 无限历史：正在加载 / 已经到头 / 上次请求时间 ✓ */
    private historyLoading = false;
    private historyExhausted = false;
    private historyAt = 0;
    /** 刚打开时别马上补历史（用户还没往左翻 ✓） */
    private historyGrace = 0;
    private symbolButton: HTMLButtonElement | null = null;
    private symbolSearch: SymbolSearch | null = null;
    /** 比较商品：每格一组 series + 当前配置 ✓ */
    private readonly compareSeries: CompareSeries[] = [];
    private readonly compareInfo: Array<ComparePayload | null> = [];
    private compareButton: HTMLButtonElement | null = null;
    private kindButton: HTMLButtonElement | null = null;
    private kindFavoritesHost: HTMLSpanElement | null = null;
    private cycleButton: HTMLButtonElement | null = null;
    private cycleIconEl: HTMLSpanElement | null = null;
    private cycleFavoritesHost: HTMLSpanElement | null = null;
    private compareAnchor: HTMLElement | null = null;
    /** 比较商品选择模式：'' 普通 / 'add' 添加 / 'switch' 切换 ✓ */
    private comparePicking: '' | 'add' | 'switch' = '';
    private comparePickCell = 0;
    private readonly chartGroup = 'realtime' as const;
    /** 全局默认图表样式（设置页维护；每格默认继承 ✓） */
    private globalDefaults: ChartSettingsSnapshot =
        defaultChartSettingsSnapshot();
    /** 每格实际设置快照 + 是否已自定义覆盖全局默认 ✓ */
    private readonly cellSettings: ChartSettingsSnapshot[] = [];
    private readonly cellCustom: boolean[] = [];
    /** 当前页面绑定/打开的已保存布局（保存布局 / 打开布局时记录）✓ */
    private boundLayoutKey = '';
    private boundLayoutName = '';
    /** 每格副图主题应用戳（theme + pane 数；避免每拍指标刷新重复 applyOptions）✓ */
    private readonly paneThemeStamps = new Map<number, string>();
    /** 每格副图比例应用戳（ratio + pane 数）✓ */
    private readonly paneRatioStamps = new Map<number, string>();
    /** 旧代码兼容镜像（当前激活格 / 全局默认）✓ */
    private chartView: ChartViewSettings = defaultChartView();
    private viewSyncHandler: ((event: Event) => void) | null = null;
    private readonly markerPlugins = new Map<number, any>();
    /** 副图指标序列上的 series markers 插件（key = `${cell}|${paneKey}`）✓ */
    private readonly paneMarkerPlugins = new Map<string, {
        series: unknown; plugin: any;
    }>();
    private markerPick: MarkerPick | null = null;
    /** 文本 / 笔记等注解的待放置类型（点击图表后落到对应坐标）✓ */
    private notePick: AnnotationPick | null = null;
    private readonly markerClickBound = new Set<number>();
    private readonly trackingEls: Array<HTMLDivElement | null> = [];
    private readonly trackingParams: Array<Record<string, any> | null> = [];
    private readonly trackingFrameKeys: symbol[] = [];
    private markerStore: Record<string, MarkerRecord[]> =
        loadMarkerStore(this.chartGroup);
    private markerSyncHandler: ((event: Event) => void) | null = null;
    private chartExtra: ChartExtraSettings = defaultChartExtra();
    private extraSyncHandler: ((event: Event) => void) | null = null;
    private _lastRealLogMode = '';
    private candleColorsByCell: Array<{
        up: string; down: string; borderUp: string; borderDown: string;
        wickUp: string; wickDown: string;
    }> = [];
    private pricePlusVisible = true;
    private railIconButton: HTMLButtonElement | null = null;
    private railMarkerButton: HTMLButtonElement | null = null;
    private railIconGroup: HTMLDivElement | null = null;
    private railMarkerGroup: HTMLDivElement | null = null;
    private railIconMore: HTMLButtonElement | null = null;
    private railMarkerMore: HTMLButtonElement | null = null;
    private railKeepButton: HTMLButtonElement | null = null;
    private railKeepGroup: HTMLDivElement | null = null;
    private railKeepMore: HTMLButtonElement | null = null;
    private railSyncButton: HTMLButtonElement | null = null;
    private railMagnetButton: HTMLButtonElement | null = null;
    private railMagnetGroup: HTMLDivElement | null = null;
    private railMagnetMore: HTMLButtonElement | null = null;
    private iconPick: ChartIconChoice | null = null;
    private selectedMarker: {cell: number; id: string} | null = null;
    private markerClipboard: MarkerRecord | null = null;
    private markerKeyHandler: ((event: KeyboardEvent) => void) | null = null;
    private readonly markerLayerEls: Array<HTMLDivElement | null> = [];
    private readonly markerNodeMaps: Array<Map<string, MarkerNodeEntry> | undefined> = [];
    private readonly markerNodeLayers: Array<HTMLDivElement | null> = [];
    private magnetApplying = false;
    private readonly magnetLast = new Map<number, {time: number; price: number}>();

    /** 最近一次鼠标位置：比较商品选完品种后，三选一菜单跟鼠标走 ✓ */
    private pointerX = 0;
    private pointerY = 0;
    private pointerTrack: ((event: MouseEvent) => void) | null = null;
    private indicatorPicker: IndicatorPicker | null = null;
    private templatePicker: TemplatePicker | null = null;
    /** K 线类型（candle / hollow / line / area / baseline / bar ✓） */
    private chartType = 'candle';
    private candleColors = {
        up: '#ef5350', down: '#26a69a',
        borderUp: '#ef5350', borderDown: '#26a69a',
        wickUp: '#ef5350', wickDown: '#26a69a',
    };
    /** 非蜡烛类型时每格挂的序列（切换时先 remove ✓） */
    private readonly typedSeries = new Map<unknown, unknown>();
    /** 每格的合约 / K 线（布局多图用 ✓） */
    private readonly cellSymbols: string[] = [];
    /** 每格合约名称（水印 / 商品搜索按钮；点击格子后仍显示名称 ✓） */
    private readonly cellNames: string[] = [];
    private readonly cellBars: ChartBar[][] = [];
    /**
     * 每格的时间轴（**去休市缺口**压缩用；`null` = 没压缩，一切照旧 ✓）
     *
     * 写进 LWC 的 K 线 / 成交量 / 热力图一律用 `virtualAt()`（画布时间），
     * 从 LWC 读回来的（十字线 / `coordinateToTime`）一律 `toReal()` 换回真实时间 ✓
     */
    private readonly cellTimeAxes: Array<ChartTimeAxis | null> = [];
    /** 设置页「去掉 K 线的休市空档」（和本地图表共用同一个键，默认开 ✓） */
    private compressGaps = readCompressGapsPref();
    /** 已渲染到 LWC 的每格数据引用（全量重推时跳过未变的其它格 ✓） */
    private readonly appliedCellArrays: Array<ChartBar[] | null> = [];
    /** Footprint：每格 time → footprint 柱（实时逐笔 / 落盘回读 ✓） */
    private readonly footprintByCell: Array<Map<number, any>> = [];
    private readonly footprintSeq: number[] = [];
    /**
     * 每格「待恢复的可视 K 线根数」（0 = 不指定 ✓）
     *
     * ★ 布局 / 工作区里存的是**根数**（不是时间戳）：按时间恢复时，如果那段
     *   时间不在当前加载的数据里就会落空 / 显示成空白（用户 2026-12-17 要求）。
     *   这里只在数据到位后应用一次，然后清 0 ✓
     */
    private readonly cellVisibleBars: number[] = [];
    /** 当前点中的格子（工具栏商品搜索跟随它 ✓） */
    private activeCell = 0;
    /** 回放 */
    private replay: Replay | null = null;
    private replayBar: HTMLDivElement | null = null;
    private replayLabel: HTMLSpanElement | null = null;
    private replaying = false;
    /** 正在恢复回放前数据：忽略 Replay.stop() 触发的空 onBars ✓ */
    private restoringReplay = false;
    /** 进入回放前保存每格实时 K 线 / 指标（退出回放时恢复 ✓） */
    private replaySavedBars: ChartBar[][] = [];
    private replaySavedItems: IndicatorLine[][] = [];
    private replaySavedStrategy: string[] = [];
    /** 回放参数（「选择时间段 / 更换周期」改完就地重放 ✓） */
    private replaySeek = 0.1;
    private replayCycle = 0;
    /** 回放总根数：0 = 交给后端（用「图表历史长度」✓） */
    private replayCount = 0;
    private replaySpeed = 5;
    /** 回放时上一次可见根数（用来区分「播放 +1 根」和「seek 跳到别处」）✓ */
    private replayViewLengths: number[] = [];
    /** 回放时是否继续跟随最新一根（用户拖走后不再抢 ✓） */
    private replayFollow: boolean[] = [];
    /** 上一拍我们自己设的区间（用来分辨"用户动的" ✓） */
    private replayApplied: Array<{ from: number; to: number } | null> = [];
    /** 回放联动时由哪一格驱动视口（用户拖哪格就换成哪格 ✓） */
    private replayDriver = 0;
    /** 联动回声抑制时间窗（LWC 的回调是异步的，布尔锁挡不住 ✓） */
    private linkEchoUntil = 0;
    /** 联动由**用户最后操作的那一格**驱动（跟随格不回推 ✓） */
    private _linkDriver = 0;
    private playButton: HTMLButtonElement | null = null;
    /** 撤销 / 重做按钮 + 当前页面独立历史栈 ✓ */
    private undoButton: HTMLButtonElement | null = null;
    private redoButton: HTMLButtonElement | null = null;
    private pageHistory: PageHistory<PageHistorySnapshot> | null = null;
    private historyReady = false;
    /** 撤销 / 重做恢复窗格比例时，若副图还在异步创建 → 等 pane 数量对上再套 ✓ */
    private readonly historyPaneRestore = new Map<number, number[]>();
    private replayPlayButton: HTMLButtonElement | null = null;
    private replayCycleLabel: HTMLSpanElement | null = null;
    /** 联动：多格时间轴同步 ✓ */
    private linked = true;
    /** 持仓线开关 */
    /** 指标隐藏集合（👁 关掉的 key） + 图例数据 */
    private readonly hiddenIndicators = new Set<string>();
    private legendItems: IndicatorLine[] = [];
    /** 指标标签样式：classic = 当前；tradingview = 名称 + 参数 + 线值 ✓ */
    private legendStyle: 'classic' | 'tradingview' = 'tradingview';
    /** TradingView 指标行折叠（K 线信息行始终保留 ✓） */
    /** 每格 TradingView 指标标签浮层（各格自己的左上角 ✓） */
    private readonly cellLegendHosts: HTMLDivElement[] = [];
    private readonly cellLegendCollapseButtons:
        Array<HTMLButtonElement | null> = [];
    private readonly cellLegendCollapsed: boolean[] = [];
    /** 多格图例：每格一节（合约 + K 线信息 + 指标行 ✓） */
    private legendOhlc!: HTMLDivElement;
    private legendRows!: HTMLDivElement;
    private readonly cellLegendOhlc: HTMLDivElement[] = [];
    /** 每格图例标题（`#1 SHFE.rb2610`；切某一格合约时要改它 ✓） */
    private readonly cellLegendTitles: HTMLDivElement[] = [];
    private readonly cellLegendRows: HTMLDivElement[] = [];
    private readonly cellItems: IndicatorLine[][] = [];
    /** 每格的研究图层描述（M4：随布局 / 工作区保存 snapshotId ✓） */
    private readonly cellResearch: Array<Record<string, unknown> | null> = [];
    /** 每格的策略名（`payload.strategy`；空 = 没挂策略 ✓） */
    private readonly cellStrategy: string[] = [];
    private readonly cellHidden: Array<Set<string>> = [];
    /**
     * 图上买卖盘 —— **每格一条**（`ticket-bar.ts`）✓
     *
     * 以前是整页一个 DOM，固定插进 `cells[0]` 的图例 → 多布局切布局后节点
     * 留在被卸载的旧图例里（**完全不出现** ✗），本地图表也只有格 1 能看到 ✗
     */
    private readonly tickets: Array<TicketBar | null> = [];
    /** 每格是否显示（👁 / 工具栏全局开关都改它 ✓） */
    private readonly ticketVisible: boolean[] = [];
    /** 页面级「买卖盘」总开关（工具栏按钮只切它 ✓） */
    private ticketsOn = false;
    /** 每格最近一次收到的盘口（新建格子 / 切布局后按格回填 ✓） */
    private readonly ticketBooks: Array<{
        bids: Array<{ price?: number | null }>;
        asks: Array<{ price?: number | null }>;
    } | null> = [];
    private orderQty = 1;
    private orderPrice: number | null = null;
    private ticketDecimals = 2;
    /** 当前合约最小变动价位（挂单改单弹窗上下键用 ✓） */
    private ticketPriceTick = 0.01;
    /** 指标选择器的二级筛选（后端偏好 `indicator_overlay_filter` ✓） */
    private indicatorFilter: 'all' | 'main' | 'sub' = 'all';

    /** 指标**上次用的参数**（`settings.indicator_params`，用户 2026-11-19）✓ */
    private savedParams: Record<string, Record<string, unknown>> = {};

    /** 后端设置里的筛选（`indicator_overlay_filter`）→ 首次打开也对齐 ✓ */
    setPickFilter(kind: string): void {
        const value = kind === 'main' || kind === 'sub' ? kind : 'all';
        if (value === this.indicatorFilter) return;
        this.indicatorFilter = value;
        this.indicatorPicker?.setOverlayFilter(value);
    }
    /** 导出历史（后端 `exports` 补丁；看盘页也能打开 ✓） */
    private exportRows: ExportRow[] = [];
    private exportButton: HTMLButtonElement | null = null;
    /** 网格轨道比例（拖动分隔条改它 ✓，参考 miniqt） */
    private colSizes: number[] = [1];
    private rowSizes: number[] = [1];
    /** 每格的外层 DOM（`.desk-chart-cell`）—— resize 要按**实际尺寸**算 ✓ */
    private cellElements: HTMLDivElement[] = [];
    /** 价格轴右侧 `+`（每格一个；切布局重建 ✓） */
    private pricePlusButtons: HTMLButtonElement[] = [];
    /** 鼠标正在 `+` 上 / 刚点开菜单 → 暂时不要让十字线把它挪走 ✓ */
    private pricePlusLocked: boolean[] = [];
    /** 当前 `+` 所在 pane / 最近一次价格（副图菜单用 ✓） */
    private pricePlusPane: number[] = [];
    private pricePlusLastPrice: number[] = [];
    private resizeRaf = 0;
    private splitterLayer: HTMLDivElement | null = null;
    private layoutButton: HTMLButtonElement | null = null;
    private layoutIcon: HTMLSpanElement | null = null;
    private deleteButton: HTMLButtonElement | null = null;
    private drawingsVisible = true;
    private markersVisible = true;
    /** 播放条：只显示有报价的合约（settings.ticker_only_quoted ✓） */
    private tickerOnlyQuoted = false;
    private tickerButton: HTMLButtonElement | null = null;
    /** 商品搜索：市场 chips + 当前选择（`''` = 全部市场 ✓） */
    private searchMarkets: Array<{ key: string; label: string }> = [];
    private searchMarket = '';
    /** 布局对话框（保存 / 管理）+ 已保存布局 */
    private saveLayoutDialog: SaveLayoutDialog | null = null;
    private layoutManager: LayoutManager | null = null;
    private layoutParams: LayoutParamsDialog | null = null;
    private layouts: Array<Record<string, unknown>> = [];
    private bookButton: HTMLButtonElement | null = null;
    private linkButton: HTMLButtonElement | null = null;
    private ticketButton: HTMLButtonElement | null = null;
    /** 画线工具箱按钮（开启时高亮 ✓） */
    private lineButton: HTMLButtonElement | null = null;
    /** 交易面板 / 二级报价**默认隐藏**，点按钮才显示 ✓ */
    private dockVisible = false;
    private bookVisible = false;
    private readonly contractMultiples = new Map<string, number>();
    private readonly contractMargins = new Map<string, number>();
    private unobserveResize: (() => void) | null = null;
    /**
     * 画线自检定时器（每 2 秒）：落盘有内容、画布上却没了 → 重新加载 ✓
     *
     * 用户 2026-11-26：重启后画线先正常、过一会又“消失”（文件一直是好的）
     * → 说明前端某条路径清了画布又没重载。定时自检把它补回来（等于兜底）✓
     */
    private drawingsTimer: number | undefined;
    private bars: ChartBar[] = [];
    private attached = false;
    private readonly book: QuotePanel;
    private readonly dock: AccountDock;
    /** 第 1 格的指标图层（兼容旧逻辑 ✓） */
    private readonly indicators: IndicatorLayer;
    private readonly subHost: HTMLDivElement;
    /** **每格**各一个指标图层（布局多图，各自副图 / 各自指标 ✓） */
    private readonly layers: IndicatorLayer[] = [];
    /** 回放时的指标（后端一次算好，按可见时间切片 ✓） */
    private replayIndicators: IndicatorLine[] = [];
    private replayMainBars: ReplayBar[] = [];
    /** 最近一份账户补丁（回放进入时从已收到的本地模拟账户同步按钮 ✓） */
    private lastAccountPayload: AccountPayload | null = null;
    private readonly replayCompareBars = new Map<number, ComparePayload['bars']>();
    private replaySymbol = '';
    /** 多图回放：每格的 K 线 / 指标 ✓ */
    private replayCells: Array<{ cell: number; bars: ReplayBar[];
                                indicators: IndicatorLine[] }> = [];
    /** 多空可以同时持仓：每条腿各一条线 / 一个左侧标签（**按格**✓） */
    private readonly positionLinesByCell =
        new Map<number, Array<{ side: string; line: HorizontalLine;
                                 price: number }>>();
    private positionBadges: HTMLDivElement[] = [];
    private positionKey = '';
    /** 挂单线（未成交委托）：价格 + 买/卖 + 手数，标签在左侧（**按格**✓） */
    private readonly orderItemsByCell =
        new Map<number, Array<Record<string, unknown>>>();
    private readonly orderLinesByCell = new Map<number,
        Array<{ line: HorizontalLine; badge: HTMLDivElement; price: number;
                 item?: Record<string, unknown> }>>();
    /** 预警线（可多条；标签同样在图内左侧 ✓） */
    private alertLines: Array<{ line: HorizontalLine; badge: HTMLDivElement;
                                price: number;
                                item?: Record<string, unknown> }> = [];

    constructor(private readonly options: ChartPageOptions) {
        // ★ 撤销 / 重做：拦截页面发出的编辑命令 / 加指标 / 图表类型，
        //   在真正发往后端前记下操作前快照 ✓
        const originalOnCommand = this.options.onCommand;
        this.options.onCommand = (cmd, payload) => {
            if (UNDOABLE_CHART_COMMANDS.has(cmd)) this._historyTouch();
            return originalOnCommand?.(cmd, payload);
        };
        const originalAddIndicator = this.options.onAddIndicator;
        this.options.onAddIndicator = (key, params) => {
            this._historyTouch();
            return originalAddIndicator?.(key, params);
        };
        const originalChartType = this.options.onChartTypeChange;
        this.options.onChartTypeChange = (kind) => {
            this._historyTouch();
            return originalChartType?.(kind);
        };
        // ★ 股票默认**日线**（1 分钟对股票没意义），期货默认 1 分钟；
        //   右键菜单显式选了周期时以后端给的为准 ✓
        this.cycle = options.cycle
            || (/^(SSE|SZSE|SH|SZ|HK|US|BSE)\./.test(options.symbol || '')
                ? 86400 : 60);
        // ★ 启动先用主题默认兜底；后端 settings 到达后以全局默认替换 ✓
        this.globalDefaults = defaultChartSettingsSnapshot({
            theme: this._themeName(),
        });

        this.element = document.createElement('div');
        this.element.className = 'desk-chart-page';
        // K 线信息行末尾「⋯」→ 图表菜单（新旧图例共用事件委托）✓
        this.element.addEventListener('pointerover', (event) => {
            const target = event?.target as HTMLElement | null;
            if (target?.closest('.desk-kline-more')) prefetchChartSettings();
            if (target?.closest('.desk-tv-compare-more')) prefetchChartCompare();
        });
        this.element.addEventListener('click', (event) => {
            const target = event.target as HTMLElement | null;
            const button = target?.closest<HTMLElement>('.desk-kline-more');
            if (button) {
                event.preventDefault();
                event.stopPropagation();
                const cell = Math.max(0, Number(button.dataset.cell) || 0);
                this._openKlineViewMenu(cell, button);
                return;
            }
            const compareMore = target?.closest<HTMLElement>(
                '.desk-tv-compare-more');
            if (!compareMore) return;
            event.preventDefault();
            event.stopPropagation();
            const cell = Math.max(0, Number(compareMore.dataset.cell) || 0);
            this._showCompareMenu(cell, compareMore);
        });
        this.viewSyncHandler = (event: Event) => {
            const detail = (event as CustomEvent).detail || {};
            if (String(detail.group || '') !== this.chartGroup) return;
            const view = normalizeChartView(detail.view);
            this.globalDefaults = normalizeChartSettingsSnapshot({
                ...this.globalDefaults,
                background: view.background,
                crosshair: view.crosshair,
                tooltip: view.tooltip,
                snapIndicator: view.snapIndicator,
                compareCandle: view.compareCandle,
            }, this.globalDefaults);
            this._applyAllCellSettings();
        };
        window.addEventListener('minibt-chart-view', this.viewSyncHandler);
        this.markerSyncHandler = (event: Event) => {
            const detail = (event as CustomEvent).detail || {};
            if (String(detail.group || '') !== this.chartGroup) return;
            this.markerStore = normalizeMarkerStore(detail.store);
            this._syncAllMarkers();
        };
        window.addEventListener('minibt-chart-markers', this.markerSyncHandler);
        this.extraSyncHandler = (event: Event) => {
            const detail = (event as CustomEvent).detail || {};
            if (String(detail.group || '') !== this.chartGroup) return;
            this.globalDefaults = normalizeChartSettingsSnapshot({
                ...this.globalDefaults,
                extra: normalizeChartExtra(detail.extra),
            }, this.globalDefaults);
            this._applyAllCellSettings();
        };
        window.addEventListener('minibt-chart-extra', this.extraSyncHandler);
        this.markerKeyHandler = (event: KeyboardEvent) => {
            if (!(event.ctrlKey || event.metaKey)) return;
            const target = event.target as HTMLElement | null;
            if (target && typeof target.closest === 'function'
                    && target.closest('input,textarea,[contenteditable="true"],.cm-editor')) {
                return;
            }
            const key = String(event.key || '').toLowerCase();
            if (key === 'z' && this.element.style.display !== 'none') {
                if (this.replaying) return;
                event.preventDefault();
                if (event.shiftKey) this.redo(); else this.undo();
            } else if (key === 'y' && this.element.style.display !== 'none') {
                if (this.replaying) return;
                event.preventDefault();
                this.redo();
            } else if (key === 'c' && this.selectedMarker) {
                event.preventDefault();
                this._copyMarker(this.selectedMarker.cell,
                    this.selectedMarker.id);
            } else if (key === 'v' && this.markerClipboard) {
                event.preventDefault();
                this._pasteMarker();
            }
        };
        document.addEventListener('keydown', this.markerKeyHandler);
        this.pointerTrack = (event: MouseEvent) => {
            this.pointerX = event.clientX;
            this.pointerY = event.clientY;
        };
        // 搜索面板挂在 body 上，必须监听 document；capture 保证选中前先记到 ✓
        document.addEventListener('mousemove', this.pointerTrack, true);
        document.addEventListener('mousedown', this.pointerTrack, true);

        // ---- toolbar -------------------------------------------------------
        const toolbar = document.createElement('div');
        toolbar.className = 'desk-chart-toolbar';

        const symbol = document.createElement('button');
        symbol.className = 'desk-symbol desk-symbol-btn';
        symbol.title = '搜索 / 切换合约（点这里）';
        symbol.textContent = `${options.symbol} 🔍`;
        if (options.name) {
            const name = document.createElement('span');
            name.className = 'desk-muted';
            name.textContent = ` ${options.name}`;
            symbol.appendChild(name);
        }
        symbol.addEventListener('click', () => this.openSymbolSearch());
        this.symbolButton = symbol;

        // ⊕ 比较商品（商品搜索 / 周期之间 ✓）
        const compareButton = this._toolButton('', () => this.openCompare(),
                                               '比较商品');
        compareButton.innerHTML = ICON_COMPARE;
        compareButton.addEventListener('pointerenter',
            () => prefetchChartCompare());
        this.compareButton = compareButton;

        const cycleButton = document.createElement('button');
        cycleButton.className = 'desk-tool desk-tool-kind desk-tool-cycle';
        cycleButton.title = 'K 线周期（秒 / 分 / 时 / 天 / 自定义…）';
        this.cycleLabel = document.createElement('span');
        this.cycleLabel.className = 'desk-tool-label desk-cycle-label';
        this.cycleLabel.textContent = this._cycleText(this.cycle);
        cycleButton.append(this.cycleLabel);
        cycleButton.addEventListener('click', () => this._openCycleMenu(cycleButton));
        this.cycleButton = cycleButton;
        const cycleFavorites = document.createElement('span');
        cycleFavorites.className = 'desk-tool-favs desk-cycle-favs';
        this.cycleFavoritesHost = cycleFavorites;
        cycleButton.classList.add('desk-strategy-hide');

        const kindButton = this._toolButton('', () => {
            showMenuBelow(kindButton, this._chartTypeMenuItems());
        });
        kindButton.classList.add('desk-tool-kind');
        this.kindButton = kindButton;
        const kindFavorites = document.createElement('span');
        kindFavorites.className = 'desk-tool-favs desk-kind-favs';
        this.kindFavoritesHost = kindFavorites;
        this._syncChartFavoritesToolbar();
        const indicatorButton = this._toolButton('指标', (button) => {
            this.openIndicatorMenu(button);
        }, '技术指标（★ 收藏 / 更多指标和策略 / 个人指标）');
        indicatorButton.classList.add('desk-strategy-hide');
        indicatorButton.addEventListener('pointerenter',
            () => prefetchChartExtras());
        // ★ v1.3.7-77：工具栏「＋」= **更多指标和策略** 快捷入口 ✓
        //   （用户要求：点一下直接开选择器，不用先进「指标」菜单再点一层）
        const addIndicatorButton = this._toolButton(
            '＋', () => this.openIndicatorPicker(),
            '更多指标和策略');
        addIndicatorButton.classList.add('desk-tool-add');
        addIndicatorButton.classList.add('desk-strategy-hide');
        addIndicatorButton.addEventListener('pointerenter',
            () => prefetchChartExtras());
        const templateButton = this._toolButton('模板', () => {
            this.openTemplatePicker();
        }, '指标模板（保存 / 应用当前图的指标组合）');
        templateButton.classList.add('desk-strategy-hide');
        const alertButton = this._toolButton('', () => this._openAlertDialog(),
                                             '价格预警（到价提醒 / 可转下单）');
        alertButton.innerHTML = ICON_BELL;
        alertButton.classList.add('desk-strategy-hide');
        // ★ 回放按钮（复刻 miniqt：rewind 图标，选中时主题色底 ✓）
        const playButton = this._toolButton(
            '', () => this.toggleReplay(),
            '回放：进入后逐根播放历史 K 线（再点一次回到实时）');
        playButton.classList.add('desk-tool-replay');
        playButton.classList.add('desk-strategy-hide');
        playButton.innerHTML = REWIND_SVG;
        this.playButton = playButton;
        // ★ 撤销 / 重做（TradingView 回放右侧的两个箭头）✓
        const undoButton = this._toolButton(
            '', () => this.undo(),
            '撤销（Ctrl+Z）：当前页面上一步编辑（指标 / 画线 / 图标 / 标记 / 比较 / 图表类型）');
        undoButton.innerHTML = ICON_UNDO;
        undoButton.disabled = true;
        undoButton.classList.add('desk-tool-history');
        const redoButton = this._toolButton(
            '', () => this.redo(),
            '重做（Ctrl+Shift+Z / Ctrl+Y）：恢复刚才撤销的编辑');
        redoButton.innerHTML = ICON_REDO;
        redoButton.disabled = true;
        redoButton.classList.add('desk-tool-history');
        this.undoButton = undoButton;
        this.redoButton = redoButton;
        // ★ 布局四合一（P27）：单图/左右/四图 + 已保存布局 + 保存 + 管理
        const layoutButton = this._toolButton('布局', (button) => {
            this.openLayoutMenu(button);
        }, '布局：单图 / 上下·左右两图 / 上1下2 / 上2下1 / 横排·竖排三图 / '
            + '四图 / 已保存布局 / 保存布局 / 布局管理');
        layoutButton.classList.add('desk-tool-arrow');
        layoutButton.addEventListener('pointerenter',
            () => prefetchChartLayout());
        layoutButton.classList.add('desk-strategy-hide');
        const layoutIcon = document.createElement('span');
        layoutIcon.className = 'desk-tool-layout-icon';
        const layoutCaret = document.createElement('span');
        layoutCaret.className = 'desk-tool-caret';
        layoutCaret.textContent = '▾';
        layoutButton.textContent = '';
        layoutButton.append(layoutIcon, layoutCaret);
        this.layoutButton = layoutButton;
        this.layoutIcon = layoutIcon;
        this._syncTickerButton();
        void this.layoutButton;            // 保留引用（以后要加状态点 ✓）
        this._syncLayoutButton();
        const lineButton = this._toolButton('', () => this.toggleToolBox(),
                                            '画线工具箱（趋势线 / 斐波那契 / 测量…）');
        lineButton.innerHTML = ICON_PENCIL;
        lineButton.addEventListener('pointerenter',
            () => prefetchHandlerToolBox());
        this.lineButton = lineButton;
        // ★ 「交易 / 编辑器」按钮已移到图表底栏（「全部」右边，见 ChartBottomBar）✓
        // ---- 右侧工具组（按 miniqt 的顺序 ✓）---
        const eyeButton = this._toolButton(
            '', (button) => this.openVisibilityMenu(button),
            '显示 / 隐藏：画线 / 指标 / 全部（作用于当前布局所有图表）');
        eyeButton.innerHTML = `<svg width="14" height="14" viewBox="0 0 24 24"
            aria-hidden="true">${EYE_OPEN}</svg>`;
        eyeButton.classList.add('desk-strategy-hide');
        const deleteIndicator = this._toolButton(
            '', (button) => this.openRemoveMenu(button),
            '删除：画线 / 指标 / 策略 / 全部（作用于当前布局所有图表）');
        deleteIndicator.innerHTML = ICON_TRASH;
        deleteIndicator.classList.add('desk-strategy-hide');
        this.deleteButton = deleteIndicator;
        const linkButton = this._toolButton('', (button) => this.openLinkMenu(button),
                                            '联动：多图时间轴 / 十字线同步');
        linkButton.innerHTML = ICON_LINK;
        const ticketButton = this._toolButton('', () => this.toggleOrderTicket(),
                                              '买卖盘：显示 / 隐藏布局里所有图表的买卖盘');
        ticketButton.innerHTML = ICON_ORDER_BOOK;
        this.ticketButton = ticketButton;
        ticketButton.classList.add('desk-strategy-hide');
        const shotButton = this._toolButton('', () => this.screenshot(),
                                            '截图（PNG）');
        shotButton.innerHTML = ICON_CAMERA;
        // ⚠ 「播放条」「导出历史」只对**行情报价页**有意义，看盘窗口不放
        //   （用户要求移除 ✓）——所以这里不再建这两个按钮。
        const spacer = document.createElement('span');
        spacer.className = 'desk-toolbar-spacer';

        this.linkButton = linkButton;
        linkButton.classList.add('desk-strategy-hide');
        this._restoreLinkPreferences?.();

        // 左侧：周期 / 图表类型 / 指标 / 模板 ；右侧（miniqt 顺序）：
        // 删除指标 / 清空画线 / 持仓线 / 联动 / 买卖盘 / **布局 / 画线** / 交易 /
        // 二级报价 / 截图（布局与画线工具放在「交易」左边 ✓，用户要求）
        toolbar.append(symbol, compareButton, this._separator(), cycleButton,
                       cycleFavorites, kindButton, kindFavorites,
                       indicatorButton, addIndicatorButton,
                       templateButton,
                       this._separator(), alertButton, playButton,
                       undoButton, redoButton,
                       spacer,
                       eyeButton, deleteIndicator, lineButton,
                       linkButton, ticketButton,
                       layoutButton,
                       /* bookButton 已移除：右侧栏已有二级报价 */
                       shotButton);
        void kindButton;

        // ---- OHLC line -----------------------------------------------------
        this.legend = document.createElement('div');
        this.legend.className = 'desk-legend';
        this.legend.addEventListener('contextmenu', (event) => {
            event.preventDefault();
            event.stopPropagation();
        });
        this.legend.style.display = 'none';   // 原生图例接管（P15 ✓）
        this.legendOhlc = document.createElement('div');
        this.legendOhlc.className = 'desk-legend-ohlc';
        this.legendOhlc.textContent = '--';
        this.legendRows = document.createElement('div');
        this.legendRows.className = 'desk-legend-rows';
        this.legend.append(this.legendOhlc, this.legendRows);

        // ---- chart host ----------------------------------------------------
        this.host = document.createElement('div');
        this.host.className = 'desk-chart-host';
        // ★ 图表右键菜单（复刻 miniqt）——只挂在图表区域上，工具栏 / 面板
        //   自身的右键不受影响；画线图形上右键让画线自己的菜单处理 ✓
        this.host.addEventListener('contextmenu', (event) => {
            const target = event.target as HTMLElement | null;
            if (target?.closest('input,textarea,select,.toolbox,.context-menu')) {
                return;
            }
            if (Drawing.hoveredObject) return;
            // ★ 右键也先切到鼠标所在格；否则指标 / 关闭图表仍作用在格 1 ✗
            const cell = target?.closest('.desk-chart-cell') as
                HTMLDivElement | null;
            const index = cell ? this.cellElements.indexOf(cell) : -1;
            if (index >= 0) this._activateCell(index);
            event.preventDefault();
            this._openChartContextMenu(event.clientX, event.clientY);
        });

        this.subHost = document.createElement('div');
        this.subHost.className = 'desk-ind-host';
        const main = document.createElement('div');
        main.className = 'desk-chart-main';
        main.append(this.host, this.subHost);

        // 二级报价只负责看盘 / 点档填价（下单按钮统一到交易面板 ✓）
        this.book = new QuotePanel();
        // 二级报价点档位 → 只把价格填进下单框（买卖盘本身是市价调仓 ✓）
        this.book.onPricePick = (price) => this.setTicketPrice(price);
        this.book.onLevelClick = (_side, price) => this.setTicketPrice(price);
        const body = document.createElement('div');
        body.className = 'desk-chart-body';
        // ★ 画线工具箱做成**左侧导航条**（工具栏下面、账户面板上面，
        //   对称于右侧二级报价，只是窄一些）；由工具栏「画线」按钮显隐 ✓
        this.drawRail = document.createElement('div');
        this.drawRail.className = 'desk-draw-rail';
        this.drawRail.style.display = 'none';
        body.append(this.drawRail, main, this.book.element);
        this._initChartChrome(body);

        this.dock = new AccountDock((cmd, payload) => this.options.onCommand?.(
            cmd, payload));
        // ★ 底部面板最右的「最大化 / 恢复」按钮（P60）—— 构造时就接上 ✓
        this.dock.pageId = this.options.pageId || '';
        this.dock.onToggleMaximize = () => this.toggleDockMaximize();
        // ★ 「代码」页签：第一次切过去时才建编辑器（P60 合并按钮后必须在这里接 ✗）
        this.dock.onEditorOpen = () => {
            this._ensureEditor().show();
            this.resize();
        };
        this.dock.onTabChange = (tab) => {
            if (tab === 'code') this._ensureEditor().show();
            else this.editor?.hide();
        };
        // 账户四张表的「导出 CSV」→ 走后端落盘（Qt 里能看见路径 ✓）
        this.dock.onExport = (filename, text) => {
            this.options.onCommand?.('export_csv', {
                name: filename, text,
            });
            return true;
        };
        // ★ 双击持仓行 → 在**鼠标最后点击的图表格**换到该标的 ✓
        this.dock.onOpenSymbol = (symbol, name) => {
            const cell = this.activeCell;
            const current = this.cellSymbols[cell] || this.options.symbol;
            if (!symbol || symbol === current) return;
            this.options.onCommand?.('switch_symbol', {
                from: this.options.symbol,
                to: symbol,
                name: name || this.options.nameOf?.(symbol) || '',
                cell,
                prev: current,
                multi: this.cells.length > 1,
                cells: this.cellSymbols.slice(),
            });
        };
        this.element.append(toolbar, this.legend, body,
            this.bottomBar.element, this.dock.element);
        this._bindSpriteHotkey();       // 空格键 → 键盘精灵 ✓
        // ★ 记住「鼠标最后点击的那张图」（市价平仓/反手/撤单作用在它上面 ✓）
        this.element.addEventListener('pointerdown', () => {
            this.options.onCommand?.('focus_chart', {
                symbol: this.tradeSymbol || this.options.symbol,
            });
        });
        // 默认隐藏（用户要求：点了按钮才出现 ✓）
        this.dock.element.style.display = 'none';
        this.book.element.style.display = 'none';
        this._syncToggles();

        this.indicators = new IndicatorLayer(
            this.subHost,
            () => (this.handler
                ? (this.handler as unknown as { chart: never }).chart
                : null),
            () => {
                // ★ 柱状指标（`kind:'hist'`，如 MACD 的 macdh）的涨/跌基础色
                //   也从这里取 —— 少了 `up` / `down` 就退回 `item.color`，
                //   整排柱子变成**指标线的颜色**（用户实测：macdh 全是橙色 ✗）
                const pal = chartPalette(
                    this._themeName());
                return {
                    background: pal.background, text: pal.text,
                    up: pal.up, down: pal.down,
                };
            },
            // 第 4 个参数是 `getLegend`（该格图例），第 5 个才是 `getHandler`
            () => ((this.handler as unknown as { legend?: unknown })
                ?.legend as never) || null,
            () => (this.handler as unknown as any) || null);
        // ★ 画线工具箱 / 右键菜单 / tooltip 的根 CSS 变量：默认是深色，
        //   浅色主题必须重设，否则工具箱一直黑底（用户实测 ✗）
        this._applyRootStyles(this._themeName());
        this.historyReady = true;
        this._history();
        this._syncHistoryButtons();
        this._installPaneDragHistory();
    }

    /** 把当前主题写进 pylightcharts 的根 CSS 变量（工具箱 / 菜单 ✓） */
    private _applyRootStyles(theme: 'light' | 'dark'): void {
        const ui = uiPalette(theme);
        try {
            Handler.setRootStyles({
                backgroundColor: ui.background,
                hoverBackgroundColor: ui.hoverBackground,
                clickBackgroundColor: ui.clickBackground,
                activeBackgroundColor: ui.activeBackground,
                mutedBackgroundColor: ui.mutedBackground,
                borderColor: ui.border,
                color: ui.color,
                activeColor: ui.activeColor,
            });
        } catch {
            /* 非浏览器环境 / 旧 bundle：忽略 ✓ */
        }
    }

    // ------------------------------------------------------------ lifecycle
    /** Create the LWC chart the first time the tab becomes visible. */
    mount(): void {
        if (this.attached) return;
        this.attached = true;
        this.book.setSymbol(this.options.symbol);
        this._buildCells();
        // ★ 工具显隐是持久化的：首次挂载也要按上次状态打开左侧导航条 ✓
        if (this.toolBoxOn) this._applyToolBoxMode();
        this._syncDeleteButton();
        // ★ 统一交易面板（持仓 / 委托右侧；实时 + 回放共用 ✓）
        this._ensureDockTicket(this.replaying);
        this.unobserveResize = observeResize(this.host, () => this.resize());
        this.resize();
        if (this.bars.length) this.setBars(this.bars, true);
        this._renderAlertLines();
        // 页面刚建好时宽度可能是 0 → 下一帧再量一次并 fit（否则「只有几根K线」✗）
        const raf = (globalThis as unknown as {
            requestAnimationFrame?: (cb: () => void) => number;
        }).requestAnimationFrame;
        if (typeof raf === 'function') {
            raf(() => { this.resize(); this._fitIfNeeded(); });
        } else {
            this._fitIfNeeded();
        }
    }

    /** 1×1 / 1×2 / 2×2：每格一个 LWC（同合约、同周期 ✓） */
    setLayout(cols: number, rows: number, key = ''): void {
        const spec = key ? layoutSpecByKey(key) : layoutSpecOf(cols, rows);
        this.setLayoutSpec(spec);
    }

    /** 直接按预设切布局（含跨格：上下左下右 / 上左上右下 ✓） */
    setLayoutSpec(spec: DeskLayoutSpec, sync = true): void {
        const target = (spec || layoutSpecByKey('single')).cells.length;
        // ★ 加载了策略：格数不能少于策略合约数（否则策略放不下 ✗）
        if (this.strategyCells && target < this.strategyCells) {
            this.toast(
                `策略需要 ${this.strategyCells} 个图表，不能切到更少的布局`);
            return;
        }
        this.spec = spec || layoutSpecByKey('single');
        this.layout = { cols: Math.max(1, this.spec.cols),
            rows: Math.max(1, this.spec.rows) };
        if (!this.attached) {
            this.mount();
            this._syncLayoutButton();
            return;
        }
        const items = this.indicators?.keys || [];
        this._buildCells();
        this.resize();
        if (this.bars.length) this.setBars(this.bars, true);
        void items;
        this._syncLayoutButton();
        // ★ 布局是**前端**切的（工具栏「布局」）→ 必须告诉后端 ✓
        //   以前后端完全不知道有第 2..N 格：那几格拿不到自己的 K 线 / 持仓线
        //   （显示的是第 1 格复制过来的数据），商品搜索切合约也会退化成
        //   「整页重开」→ 所有格一起换（用户实测 ✗）
        if (sync) this._syncLayoutToBackend();
        this._refreshWatermarks();
    }

    /** 工作区恢复等场景：设置好每格合约 / 周期后再统一同步后端 ✓ */
    syncLayoutToBackend(): void {
        this._syncLayoutToBackend();
    }

    /** 把当前布局（几行几列、每格合约）同步给后端 ✓ */
    private _syncLayoutToBackend(): void {
        this.options.onCommand?.('layout_sync', {
            symbol: this.options.symbol,
            // ★ 布局也是**页级**的：同合约多页各自一种布局 ✓
            page: this.pageId,
            cols: this.layout.cols,
            rows: this.layout.rows,
            symbols: this.cellSymbols.slice(),
            cycles: this.cellSymbols.map((_, index) => this.cycleOfCell(index)),
            locked: this.cellSymbols.map((_, index) => this.isCellLocked(index)),
        });
    }

    /** 按 key 切布局（`v2` / `t1b2` / `h3` … ✓） */
    setLayoutByKey(key: string): void {
        this.setLayoutSpec(layoutSpecByKey(key));
    }

    /** 关掉某一格的图表（布局里只剩一格时不允许 ✓） */
    closeCell(index = -1): boolean {
        if (this.cells.length <= 1) return false;
        this._historyTouch();
        const target = index < 0
            ? Math.max(0, this.cells.indexOf(this.handler as never))
            : Math.max(0, Math.min(index, this.cells.length - 1));
        const symbols = this.cellSymbols.slice();
        const bars = this.cellBars.map((list) => list.slice());
        const items = this.cellItems.map((list) => (list || []).slice());
        const symbols2 = symbols.filter((_, i) => i !== target);
        const bars2 = bars.filter((_, i) => i !== target);
        const items2 = items.filter((_, i) => i !== target);
        // ★ 关掉一格 → 保持**当前列数**重排（9 格关一格 = 8 格，仍是 3 列 ✓）
        //   以前 `layoutSpecForCount(n)` 找不到 8 格预设就回退单图 / 2×2 ✗
        const preferCols = this.spec?.flowCols || this.spec?.cols || 0;
        this.setLayoutSpec(layoutSpecForCount(symbols2.length, preferCols));
        symbols2.forEach((symbol, cell) => {
            this.cellSymbols[cell] = symbol;
            this.setCellBars(cell, bars2[cell] || []);
            this.setCellIndicators(cell, {
                type: 'indicator', symbol,
                items: items2[cell] || [],
            });
        });
        this.handler = this.cells[Math.min(target, this.cells.length - 1)]
            || this.cells[0] || null;
        this.resize();
        this._syncLayoutToBackend();
        this._refreshDrawings();
        this._historyCommitSoon();
        return true;
    }

    /** 激活鼠标最后点击的格：指标 / 交易 / 右键关闭都按它走 ✓ */
    private _activateCell(index: number): void {
        if (index < 0 || index >= this.cells.length) return;
        this.activeCell = index;
        this._touchCellRecency?.(index);
        this.handler = this.cells[index] || this.handler;
        const symbol = this.cellSymbols[index] || this.options.symbol;
        if (symbol) this._setSymbolButton(symbol, this._cellDisplayName(index));
        // ★ 工具栏「周期」显示**这一格**的周期（用户实测 2026-11-03 ✗）
        this.cycleLabel.textContent = this._cycleText(this.cycleOfCell(index));
        this._syncChartFavoritesToolbar?.();
        if (!this.tradeLocked && symbol) this.setTradeSymbol(symbol);
        // ★ 多布局：账户下拉框 / 交易账户面板跟着**这一格**（用户 2026-11-05）
        //   每格可以有自己的账户（股票格 → 富途模拟，期货格 → 快期/实盘）✓
        if (this.dock) this.dock.cell = index;
        this.sideRail?.setCurrent?.(symbol, this._cellDisplayName(index));
        this.sideRail?.refreshObjectsIfOpen?.();
        this.bottomBar?.setPriceMode?.(
            this._cellSnapshot(index).extra.axes.mode);
        this.bottomBar?.setTimezone?.(
            this._cellSnapshot(index).timezone);
        this.bottomBar?.setActiveCycle?.(this.cycleOfCell(index));
        this.options.onCommand?.('account_kind', {
            page: this.options.pageId || '', cell: index,
        });
        this._syncAdjustmentAvailability?.();
        // 画线导航条跟着活动格（多布局共用一个 ✓）
        if (this.toolBoxOn) this._applyToolBoxMode();
    }

    private _buildCells(): void {
        this.markerPlugins.clear();
        this.paneMarkerPlugins.clear();
        this.markerClickBound.clear();
        this.trackingEls.length = 0;
        // ★ 换布局会把旧 handler（连同工具箱 DOM）销毁 → 先放回去再清空 ✓
        this._detachToolBoxFromRail();
        if (this.drawRail) this.drawRail.textContent = '';
        for (const handler of this.cells) {
            try {
                (handler as unknown as { destroy?: Function }).destroy?.();
            } catch {
                /* ignore */
            }
        }
        for (const compare of this.compareSeries) compare.clear();
        this.compareSeries.length = 0;
        this.cells.length = 0;
        this.grid?.remove();
        const grid = document.createElement('div');
        grid.className = 'desk-chart-grid';
        // ★ 轨道尺寸用数组存（拖动分隔条时改它 ✓，参考 miniqt 能拖）
        this.colSizes = Array.from({ length: this.layout.cols }, () => 1);
        this.rowSizes = Array.from({ length: this.layout.rows }, () => 1);
        this.host.appendChild(grid);
        this.grid = grid;
        this._applyGridTracks();
        // `cells` 里每项 `[列, 行, 列跨, 行跨]`（上下左下右要跨格 ✓）
        const spec = this.spec || layoutSpecByKey('single');
        // ★ 换布局 **保留每格原来的合约 / K 线**（同格数的布局切换要保持策略
        //   的多合约映射：以前一律重置成主合约 → 左右换上下后两格同一个合约 ✗）
        const oldSymbols = this.cellSymbols.slice();
        const oldNames = this.cellNames.slice();
        const oldBars = this.cellBars.map((list) => (list || []).slice());
        const oldVisible = this.cellVisibleBars.slice();
        // ★ A1：新增图格默认复制**当前激活格**的品种 / 名称 / 周期 ✓
        const activeOld = Math.max(0, Math.min(Number(this.activeCell) || 0,
            Math.max(0, oldSymbols.length - 1)));
        const currentSymbol = oldSymbols[activeOld] || oldSymbols[0]
            || this.options.symbol;
        const currentName = oldNames[activeOld] || '';
        const currentCycle = this.cycleOfCell(activeOld);
        this.cellSymbols.length = 0;
        this.cellNames.length = 0;
        this.cellBars.length = 0;
        this.cellVisibleBars.length = 0;
        this.layers.length = 0;
        this.cellElements.length = 0;
        this.cellLegendHosts.length = 0;
        this.cellLegendCollapseButtons.length = 0;
        this.cellLegendCollapsed.length = 0;
        this.paneThemeStamps.clear();
        this.paneRatioStamps.clear();
        this.pricePlusButtons.length = 0;
        this.pricePlusLocked.length = 0;
        this.pricePlusPane.length = 0;
        this.pricePlusLastPrice.length = 0;
        for (let index = 0; index < spec.cells.length; index += 1) {
            const [col, row, colSpan, rowSpan] = spec.cells[index];
            const cell = document.createElement('div');
            cell.className = 'desk-chart-cell';
            if (colSpan > 1 || rowSpan > 1) cell.classList.add('span');
            cell.style.gridColumn = `${col + 1} / span ${Math.max(1, colSpan)}`;
            cell.style.gridRow = `${row + 1} / span ${Math.max(1, rowSpan)}`;
            grid.appendChild(cell);
            this.cellElements.push(cell);
            // ★ TradingView 指标标签必须挂在**各自格子**里：以前只有一个
            //   全局 legend 浮在整个布局左上角 → 多格时所有指标都堆在格 1
            //   上（9 格更严重，用户 2026-12-16 实测 ✗）。放在 `.desk-chart-cell`
            //   内绝对定位 top/left，自然对齐每格左上角 ✓
            const legendHost = document.createElement('div');
            legendHost.className =
                'desk-cell-tv-legend desk-legend-tv-mode';
            legendHost.style.display = 'none';
            legendHost.addEventListener('contextmenu', (event) => {
                event.preventDefault();
                event.stopPropagation();
            });
            cell.appendChild(legendHost);
            this.cellLegendHosts.push(legendHost);
            cell.addEventListener('pointerdown', () => {
                this._activateCell(index);
            });
            const pricePlus = createPricePlusButton();
            // ★ 鼠标在 `+` 上时锁定位置：否则十字线更新 → 按钮挪走 →
            //   指针离开 → 又落回最后价 → 按钮来回跳、图例 / 价格标签和
            //   鼠标形状一起闪（用户 2026-12-13 实测 ✗）
            pricePlus.addEventListener('pointerenter', () => {
                this.pricePlusLocked[index] = true;
            });
            pricePlus.addEventListener('pointerleave', () => {
                this.pricePlusLocked[index] = false;
                const lastPrice = Number(this.pricePlusLastPrice[index]);
                if (this.pricePlusVisible && Number.isFinite(lastPrice)
                        && lastPrice > 0) {
                    this._placePricePlus(index, lastPrice,
                        this.pricePlusPane[index] || 0);
                } else {
                    this._syncPricePlusLast(index);
                }
            });
            pricePlus.addEventListener('click', (event) => {
                event.preventDefault();
                event.stopPropagation();
                this.pricePlusLocked[index] = true;
                const price = Number(pricePlus.dataset.price);
                const pane = Number(pricePlus.dataset.pane) || 0;
                this._openPriceLineMenu(index, price, pricePlus, {
                    x: event.clientX, y: event.clientY,
                }, pane);
            });
            cell.appendChild(pricePlus);
            this.pricePlusButtons[index] = pricePlus;
            // 每格：主图（flex 1）+ 该格自己的副图容器 + 指标图层 ✓
            const main = document.createElement('div');
            main.className = 'desk-cell-main';
            const sub = document.createElement('div');
            sub.className = 'desk-cell-sub';
            cell.append(main, sub);
            const handler = new Handler(`${this._nextId()}${index}`, 1, 1,
                                        'absolute', false);
            const wrapper = (handler as unknown as {
                wrapper: HTMLElement }).wrapper;
            wrapper.style.position = 'relative';
            wrapper.style.width = '100%';
            wrapper.style.height = '100%';
            main.appendChild(wrapper);
            this.cells.push(handler);
            this.compareSeries[index] = new CompareSeries();
            this.cellHandlerIds[index] = `${(handler as unknown as {
                id?: string }).id || ''}`;
            this.cellSymbols.push(oldSymbols[index] || currentSymbol);
            // ★ 名称**不能**继承主合约名（`options.name` = 铝合金2612）：
            //   布局里第 1 格常常是别的合约（布局1 → DCE.pp2701）→ 以前 8 格
            //   全写着「铝合金2612」（用户 2026-12-17 实测 ✗）。
            //   这里只保留**这一格自己的**显式名；新格复制当前激活格 ✓
            this.cellNames.push(oldNames[index]
                || (index >= oldSymbols.length ? currentName : ''));
            this.cellBars.push(oldBars[index] || []);
            this.cellVisibleBars.push(Number(oldVisible[index]) || 0);
            // ★ 无限历史：可视范围到左边界就补一批（只对第 1 格 ✓）
            if (index === 0) this._bindHistory(handler);
            const chart = () => (handler as unknown as { chart: never }).chart;
            const legend = (handler as unknown as {
                legend?: Record<string, unknown>;
            }).legend;
            if (legend) {
                // ★ 用 pylightcharts 原生图例（眼睛图标就是 minibt 那个 ✓）
                const div = legend.div as HTMLElement;
                div.style.display = 'flex';
                div.style.fontSize = `${this.fontSize}px`;
                div.style.color = chartPalette(
                    this.options.theme || 'graphite').text;   // 之后 applyTheme 还会再刷 ✓
                legend.ohlcEnabled = true;
                legend.percentEnabled = true;
                legend.linesEnabled = true;
                legend.colorBasedOnCandle = true;
                // ★ 复刻 miniqt 看盘窗口的图例「收起 / 下拉」按钮：
                //   指标标签下方一行 `∧`，收起后变成 `∨ N`（TradingView 同款 ✓）
                (legend as unknown as {
                    enableCollapse?: () => void }).enableCollapse?.();
                const text = legend.text as HTMLElement;
                if (text) text.style.display = 'none';
                // ★ K 线信息也换成 desk 的一行格式（图标 + 名称 + 周期 + OHLC）✓
                (legend as unknown as {
                    ohlcFormatter?: (data: any, param: any) => string;
                }).ohlcFormatter = (data, param) =>
                    this._klineInfoHtml(index, data, param);
            }
            const layer = new IndicatorLayer(sub, chart, () => {
                // 主题色（柱状指标的涨/跌基础色也从这里取 ✓）
                const pal = chartPalette(this.options.theme || 'graphite');
                return {
                    background: pal.background, text: pal.text,
                    up: pal.up, down: pal.down,
                };
            }, () => (handler as unknown as {
                legend?: Record<string, unknown> } | null)?.legend || null,
            // 第 5 个参数：Handler（自定义序列画信号箭头用 ✓）
            () => (handler as unknown as {
                createCustomSeries?: Function } | null) || null);
            layer.onToggle = (item) =>
                this.toggleIndicator(item.key, undefined, index);
            layer.onSettings = (item, anchor) =>
                this._openIndicatorSettings(item, anchor, index);
            this.layers.push(layer);
        }
        // ★ 每格周期数组跟着格子数对齐（多出来的丢、新的跟页面周期 ✓）
        const count = this.cells.length;
        for (let index = this.cellCycles.length; index < count; index += 1) {
            this.cellCycles[index] = currentCycle;
        }
        this.cellCycles.length = count;
        this._syncCellLocksDom?.();
        // 买卖盘缓存按格对齐：缩布局时多出来的旧盘口丢掉（防止再展开时残留）✓
        if (this.ticketBooks.length > count) this.ticketBooks.length = count;
        this._buildSplitters();
        this._buildLegend();
        this._ensureCellSettings();
        this.handler = this.cells[0] || null;
        // ★ 切布局不重置「画线」开关：重建后 `_refreshDrawings()` 会把新
        //   工具箱重新搬进左侧导航条（以前这里置 false → 导航条空着、图标
        //   全没了，切回单图也回不来 ✗）
        this._applyChartType();
        this._bindLegendCrosshair();
        this._applyCrosshairStyle();
        // ★ 新布局 / 新格子使用当前主题；否则切浅色后再分屏，新图仍是深色 ✗
        const chartTheme = chartOptions(
            this._themeName());
        for (const handler of this.cells) {
            try {
                (handler as unknown as { chart: { applyOptions: Function } })
                    .chart.applyOptions(chartTheme);
            } catch { /* ignore */ }
        }
        this._restoreTickets();
        this._ensureTickets();
        this._restoreCellLines();
        this._refreshDrawings();
        // ★ 每格装十字线订阅（VP / 表格用），顺手把价格轴 `+` 摆到最后价 ✓
        for (let index = 0; index < this.cells.length; index += 1) {
            this._ensureCrosshair(index);
            this._syncPricePlusLast(index);
            this._installLatestButton(index, this.cellElements[index]);
            this._bindLatestButton(index, (this.cells[index] as any)?.chart);
            this._updateLatestButton(index);
            // ★ 缩放 / 拖动 → 持仓线 / 挂单线 / 预警线标签跟着重排 ✓
            try { this._bindLineBadgeEvents(index); } catch { /* ignore */ }
        }
        this.compareInfo.forEach((info, index) => {
            if (info && this.compareSeries[index] && this.cells[index]) {
                this.compareSeries[index].attach(
                    this.cells[index],
                    this._compareDisplayPayload(index, info));
            }
        });
        this._syncCompareButton();
        this._applyLegendVisibility();
        this._applyChartView();
        this._applyChartExtra();
    }

    /** 启动画线自检（幂等；页面关掉时由 `destroy()` 清掉 ✓） */
    private _armDrawingsWatch(): void {
        if (this.drawingsTimer !== undefined) return;
        this.drawingsTimer = window.setInterval(() => {
            try {
                this._drawings().ensure();
                this._syncDeleteButton();
            } catch {
                /* 自检失败不影响图表 ✓ */
            }
        }, 2000);
    }

    // ------------------------------------------------------------ 撤销 / 重做




    /** 撤销当前页面上一步编辑 ✓ */

    /** 重做当前页面刚才撤销的编辑 ✓ */


    private _historySnapshot(): PageHistorySnapshot {
        const count = Math.max(
            this.cells.length, this.cellItems.length,
            this.cellSymbols.length, 1);
        const indicators: Array<Array<Record<string, unknown>>> = [];
        for (let cell = 0; cell < count; cell += 1) {
            indicators.push(this._workspaceIndicators(cell).map((row) => ({
                key: String(row.key || ''),
                params: { ...(row.params || {}) },
            })));
        }
        const drawings = this._historySortedStore(
            this.drawingsSync ? this.drawingsSync.snapshot() : {});
        let rawMarkers: Record<string, unknown[]> = {};
        try {
            rawMarkers = JSON.parse(
                JSON.stringify(this.markerStore || {})) as Record<string, unknown[]>;
        } catch { rawMarkers = {}; }
        const markers = this._historySortedStore(rawMarkers);
        const compare: Array<{ symbol: string; mode: string } | null> = [];
        for (let cell = 0; cell < count; cell += 1) {
            const info = this.compareInfo[cell];
            compare.push(info
                ? { symbol: info.symbol, mode: String(info.mode || 'price') }
                : null);
        }
        return {
            indicators, drawings, markers, compare,
            panes: this._historyPaneStretches(count),
            layout: JSON.parse(JSON.stringify(
                this.spec || layoutSpecByKey('single'))) as DeskLayoutSpec,
            cellSymbols: this.cellSymbols.slice(0, count),
            cellNames: this.cellNames.slice(0, count),
            cellCycles: Array.from({ length: count },
                (_item, index) => this.cycleOfCell(index)),
            gridCols: this.colSizes.slice(),
            gridRows: this.rowSizes.slice(),
            chartType: String(this.chartType || 'candle'),
        };
    }

    /** 每格当前窗格 stretch 比例（拖分隔线由 LWC 改内部 stretch ✓） */

    /** 监听 LWC 窗格分隔条拖动结束 → 记入当前页面撤销栈 ✓ */
    private _installPaneDragHistory(): void {
        const isSeparator = (target: EventTarget | null): boolean => {
            const el = target as HTMLElement | null;
            if (!el || typeof el.closest !== 'function') return false;
            if (!el.closest('.desk-chart-cell')) return false;
            if (el.closest('[style*="row-resize"]')) return true;
            try {
                return window.getComputedStyle(el).cursor === 'row-resize';
            } catch { return false; }
        };
        this.element.addEventListener('pointerdown', (event: PointerEvent) => {
            if (event.button !== 0 || !isSeparator(event.target)) return;
            // capture 阶段：LWC 还没改 stretch → 先存拖动前比例 ✓
            this._historyTouch();
            const finish = (): void => {
                window.removeEventListener('pointerup', finish, true);
                window.removeEventListener('pointercancel', finish, true);
                // 等 LWC 的 pointerup / 重绘处理完再提交 ✓
                window.setTimeout(() => this._historyCommitSoon(), 0);
            };
            window.addEventListener('pointerup', finish, true);
            window.addEventListener('pointercancel', finish, true);
        }, true);
    }

    /** 撤销 / 重做恢复图表之间的网格比例（左右 / 上下 / 9 宫格间隙线）✓ */
    private _historyRestoreGrid(snap: PageHistorySnapshot): void {
        const clean = (rows: unknown, want: number): number[] | null => {
            if (!Array.isArray(rows) || rows.length !== want) return null;
            const values = rows.map((value) => Number(value));
            if (values.some((value) => !Number.isFinite(value) || value <= 0)) {
                return null;
            }
            return values;
        };
        const cols = clean((snap as unknown as {gridCols?: number[]}).gridCols,
            this.colSizes.length);
        const rows = clean((snap as unknown as {gridRows?: number[]}).gridRows,
            this.rowSizes.length);
        let changed = false;
        if (cols && JSON.stringify(cols) !== JSON.stringify(this.colSizes)) {
            this.colSizes = cols;
            changed = true;
        }
        if (rows && JSON.stringify(rows) !== JSON.stringify(this.rowSizes)) {
            this.rowSizes = rows;
            changed = true;
        }
        if (!changed) return;
        this._applyGridTracks();
        this.resize();
    }

    /** 撤销 / 重做恢复布局：若干格布局 / 关闭一格 / 每格合约与周期 ✓ */
    private _historyRestoreLayout(snap: PageHistorySnapshot): void {
        const spec = snap.layout;
        const sourceSymbols = snap.cellSymbols;
        if (!spec || !Array.isArray(sourceSymbols)) return;
        const targetCount = Math.max(1, spec.cells?.length || 1);
        const symbols: string[] = [];
        for (let index = 0; index < targetCount; index += 1) {
            symbols.push(String(sourceSymbols[index]
                || sourceSymbols[0] || this.options.symbol || ''));
        }
        const names: string[] = [];
        for (let index = 0; index < targetCount; index += 1) {
            names.push(String((snap.cellNames || [])[index]
                || this.options.nameOf?.(symbols[index]) || ''));
        }
        const cycles = Array.from({ length: targetCount }, (_item, index) => {
            const value = Number((snap.cellCycles || [])[index]);
            return Number.isFinite(value) && value > 0 ? value : this.cycle;
        });
        const currentSymbols = this.cellSymbols.slice(0, this.cells.length);
        const currentCycles = Array.from({ length: this.cells.length },
            (_item, index) => this.cycleOfCell(index));
        const sameLayout = JSON.stringify(this.spec || null)
            === JSON.stringify(spec);
        const sameCells = JSON.stringify(currentSymbols) === JSON.stringify(symbols)
            && JSON.stringify(currentCycles) === JSON.stringify(cycles)
            && JSON.stringify(this.cellNames.slice(0, this.cells.length))
                === JSON.stringify(names);
        if (sameLayout && sameCells) return;
        const barsBySymbol = new Map<string, ChartBar[]>();
        const itemsBySymbol = new Map<string, IndicatorLine[]>();
        for (let index = 0; index < this.cells.length; index += 1) {
            const symbol = String(this.cellSymbols[index] || '');
            if (!symbol) continue;
            barsBySymbol.set(symbol, (this.cellBars[index] || []).slice());
            itemsBySymbol.set(symbol, (this.cellItems[index] || []).slice());
        }
        // _buildCells 会用旧的 cellSymbols / names 作为新格默认值 → 先摆成目标顺序 ✓
        this.cellSymbols.length = 0;
        this.cellNames.length = 0;
        symbols.forEach((symbol, index) => {
            this.cellSymbols.push(symbol);
            this.cellNames.push(names[index] || '');
        });
        this.cellBars.length = 0;
        this.cellVisibleBars.length = 0;
        symbols.forEach((symbol) => {
            this.cellBars.push((barsBySymbol.get(symbol) || []).slice());
            this.cellVisibleBars.push(0);
        });
        if (!sameLayout) this.setLayoutSpec(spec, false);
        for (let index = 0; index < targetCount; index += 1) {
            if (index >= this.cells.length) break;
            this.cellSymbols[index] = symbols[index];
            this.cellNames[index] = names[index] || '';
            const cachedBars = barsBySymbol.get(symbols[index]);
            if (cachedBars && cachedBars.length) {
                this.setCellBars(index, cachedBars.slice(), true);
            }
            const cachedItems = itemsBySymbol.get(symbols[index]);
            if (cachedItems && cachedItems.length
                    && !(this.cellItems[index] || []).length) {
                this.setCellIndicators(index, {
                    type: 'indicator', symbol: symbols[index],
                    items: cachedItems,
                } as never);
            }
            this.adoptCellCycle(index, cycles[index]);
            this._refreshCellTitle(index);
        }
        this.activeCell = Math.max(0, Math.min(this.activeCell,
                                               this.cells.length - 1));
        this.handler = this.cells[this.activeCell] || this.cells[0] || null;
        this._setSymbolButton(
            this.cellSymbols[this.activeCell] || this.options.symbol,
            this.cellNames[this.activeCell] || '');
        this._buildLegend();
        this._syncLayoutButton();
        this._refreshWatermarks();
        this._refreshDrawings();
        this.resize();
        this._syncLayoutToBackend();
    }

    private _historyRestore(snap: PageHistorySnapshot): void {
        // 0) 布局 / 每格合约（关闭窗口 / 切换布局的撤销 / 重做）✓
        this._historyRestoreLayout(snap);
        this._historyRestoreGrid(snap);
        // 1) 画线
        this._drawings().restore(snap.drawings || {});
        // 2) 图标 / 标记
        this.markerStore = normalizeMarkerStore(snap.markers || {});
        this.selectedMarker = null;
        this._persistMarkers();
        this._syncAllMarkers();
        // 3) 比较商品
        const cells = this.cells.length;
        for (let cell = 0; cell < cells; cell += 1) {
            const target = (snap.compare || [])[cell] || null;
            const current = this.compareInfo[cell];
            if (!target) {
                if (current) this.removeCompare(cell);
                continue;
            }
            if (!current || current.symbol !== target.symbol
                    || String(current.mode || 'price') !== target.mode) {
                this.options.onCommand?.('compare_load', {
                    symbol: target.symbol,
                    mode: target.mode || 'price',
                    cell, page: this.pageId,
                    main_symbol: this._compareMainSymbol(cell),
                    cycle: this.cycleOfCell(cell), local: false,
                });
            }
        }
        // 4) 指标（逐格对比，只对变化的格清空后按快照顺序重建）
        for (let cell = 0; cell < cells; cell += 1) {
            const target = ((snap.indicators || [])[cell] || [])
                .map((row) => ({
                    key: String(row?.key || ''),
                    params: { ...((row?.params as Record<string, unknown>) || {}) },
                })).filter((row) => !!row.key);
            const current = this._workspaceIndicators(cell).map((row) => ({
                key: String(row.key || ''),
                params: { ...(row.params || {}) },
            }));
            if (JSON.stringify(current) === JSON.stringify(target)) continue;
            this.clearIndicators(cell);
            for (const row of target) {
                this.options.onCommand?.('add_indicator', {
                    symbol: this.symbolForCell(cell), key: row.key,
                    params: row.params, cell, page: this.pageId || '',
                });
            }
        }
        // 5) 图表类型
        if (snap.chartType && snap.chartType !== this.chartType) {
            this.setChartType(snap.chartType);
            this.options.onChartTypeChange?.(snap.chartType);
        }
        // 6) 窗格比例（主图 / 副图、副图 / 副图之间的分隔线比例）✓
        for (let cell = 0; cell < cells; cell += 1) {
            const values = ((snap as unknown as {
                panes?: number[][];
            }).panes || [])[cell] || [];
            const list = (Array.isArray(values) ? values : [])
                .map((value) => Number(value))
                .filter((value) => Number.isFinite(value) && value > 0);
            this.historyPaneRestore.delete(cell);
            if (!list.length) continue;
            this.historyPaneRestore.set(cell, list);
            this._applyPaneRatioCell(cell);
        }
    }

    /** 画线同步器（惰性建；`cells()` 每次都现算 key ✓） */
    private _drawings(): DrawingsSync {
        if (!this.drawingsSync) {
            this.drawingsSync = new DrawingsSync({
                cells: () => this.cells.map((handler, index) => ({
                    id: this.cellHandlerIds[index]
                        || (handler as unknown as { id?: string }).id || '',
                    key: this._drawingKey(index),
                    handler,
                })),
                save: (key, items) => this.options.onCommand?.(
                    'save_drawings', { key, items }),
                patch: (key: string, ops: any[], baseVersion?: number,
                        items?: unknown[], merge?: boolean) =>
                    this.options.onCommand?.(
                        'save_drawings', {
                            key, ops, base_version: baseVersion, items,
                            ...(merge ? { merge: true } : {}),
                        }),
                onConflict: (payload: any) =>
                    this._showDrawingConflict?.(payload),
                request: (key) => this.options.onCommand?.(
                    'drawings', { key }),
                // ★ 前端也能写运行日志（画线收包 / 自愈 / 排障 ✓）
                log: (text, level) => this.options.onCommand?.(
                    'client_log', { text, level: level || 'info' }),
                // ★ 兜底：回调里的 handlerId 对不上任何格时，用**当前格**的键
                //   （格 1 右键「Delete Drawing」以前删不掉 —— id 残留 ✗）
                fallback: () => ({
                    id: this._activeHandlerId(),
                    key: this._drawingKey(),
                }),
                // ★ 布局同步：本地保存带 sync:'layout' 的画线 → 同步其它格 ✓
                onSaved: (key: string, items: unknown[],
                          previous?: unknown[]) => {
                    this._syncLayoutDrawings?.(key, items, previous);
                    this._syncCompareDrawings?.(key, items, previous);
                },
                onStatus: (status: string, text?: string) =>
                    this.setDrawingSyncStatus?.(status, text || ''),
                // ★ 撤销 / 重做：画线保存前后记状态 ✓
                beforeSave: () => this._historyTouch(),
                onChange: () => this._historyCommitSoon(),
            });
        }
        return this.drawingsSync;
    }

    /** 画线存储键：`合约|周期`（同品种不同周期各画各的 ✓） */
    private _drawingKey(index = this.activeCell): string {
        const symbol = this.cellSymbols[index] || this.options.symbol || '';
        return `${symbol}|${this.cycleOfCell(index)}`;
    }

    /** 重建格子 / 换合约 / 换周期后：按新键把画线画回来 ✓ */
    private _refreshDrawings(): void {
        this._armDrawingsWatch();
        this._drawings().refresh();
        for (let index = 0; index < this.cells.length; index += 1) {
            this._bindPaneDrawingResolver(index);
        }
        this._applyToolBoxMode();        // 新工具箱 → 重新搬进 / 搬出导航条 ✓
        for (let index = 0; index < this.cells.length; index += 1) {
            const box = (this.cells[index] as any)?.toolBox;
            box?.setTimeframeCycle?.(
                this.cycleOfCell?.(index) || this.cycle);
            {
                const magnet = this._drawingMagnetConfig?.();
                if (magnet) box?.setMagnet?.(
                    magnet.mode, magnet.weak, magnet.strong,
                    magnet.target);
            }
            if (box) {
                const symbol = String(this.symbolForCell?.(index) || this.options.symbol || '');
                box.onVolumeProfileIntrabar = (req: any) => {
                    if (!symbol) return;
                    this.options.onCommand?.('footprint', {
                        action: 'volume_profile',
                        symbol, page: String(this.pageId || this.options.pageId || ''),
                        cell: index, ...req,
                    });
                };
                box.setMagnetExtraPricesSource?.((param: any) =>
                    this._magnetExtraPrices?.(index, param));
            }
        }
        this._syncDeleteButton();        // 后端画线加载后垃圾桶要可用 ✓
    }

    /**
     * K 线**全量**换了 → 让画线按时间重新对齐 ✓
     *
     * 用户 2026-11-26：重新打开同周期同合约图表，画线的**起点**跑到别的日期上。
     * 加载画线时 K 线还没到（`series.data()` 空）→ 只能用保存的旧 bar 序号；
     * 新窗口的 bar 数量不同 → 序号就偏了 ✗。数据到齐后按 `time` 再对一次就准 ✓
     *
     * 不做节流：只有全量替换（`replace=true`）才走这里，而全量替换最多一根 K 线
     * 一次（5 分图 = 5 分钟一次），代价可以忽略；节流反而可能把唯一那次对齐漏掉 ✗
     */
    private _repositionDrawings(): void {
        try {
            this._drawings().reposition();
        } catch {
            /* 对齐失败不能影响 K 线 ✓ */
        }
        try { this._syncDynamicTextIndicators?.(); } catch { /* ignore */ }
    }

    private _activeHandlerId(): string {
        return this.cellHandlerIds[this.activeCell]
            || (this.cells[this.activeCell] as unknown as { id?: string })
                ?.id || '';
    }

    /** 后端推来的画线（`{type:'drawings', key, items}` ✓） */
    applyDrawings(payload: { key?: string; items?: unknown[];
        version?: number; conflict?: boolean }): void {
        this._drawings().apply(payload);
        this._syncDeleteButton();
    }

    applyDrawingsPatch(payload: { key?: string; version?: number;
        items?: unknown[]; ops?: any[]; conflict?: boolean }): void {
        this._drawings().applyPatch(payload);
        this._syncDeleteButton();
    }

    applyDrawingsHistory(payload: { key?: string; history?: any[] }): void {
        this._renderDrawingHistoryDialog?.(payload);
    }

    applyDrawingsDiff(payload: any): void {
        this._renderDrawingDiffDialog?.(payload);
    }

    /** 当前布局有几格（单格 = 1 ✓） */
    get cellCount(): number {
        return Math.max(this.cells.length, this.cellSymbols.length, 1);
    }

    /** 合约在第几格（多布局；找不到 → -1 ✓） */
    cellIndexOf(symbol: string): number {
        return this.cellSymbols.findIndex((item) => item === symbol);
    }

    /**
     * 这一格该显示的名称（水印 / 图例合约行 / 商品按钮共用）✓
     *
     * ★ 只有「这一格就是页面主合约」时才允许用 `options.name`：
     *   布局里第 1 格常常不是页面主合约（布局1 → DCE.pp2701，而页面主合约
     *   是 SHFE.ad2612 铝合金2612）→ 以前一律回落到 `options.name`，
     *   8 格的水印和标签全写着「铝合金2612」（用户 2026-12-17 实测 ✗）。
     */
    private _cellDisplayName(cell = this.activeCell): string {
        const symbol = String(this.cellSymbols[cell] || this.options.symbol || '');
        const mainSymbol = String(this.options.symbol || '');
        const mainName = String(this.options.name || '');
        const explicit = String(this.cellNames[cell] || '').trim();
        const known = String(this.options.nameOf?.(symbol) || '').trim();
        // 显式名只在「不是主合约名的串味」时才算数
        if (explicit && (explicit !== mainName || symbol === mainSymbol)) {
            return explicit;
        }
        if (known) return known;
        if (symbol && symbol === mainSymbol && mainName) return mainName;
        return symbol.split('.').pop() || symbol;
    }

    /** 直接给每格写显式名称（工作区 / 布局恢复用；空 = 按该格合约去查 ✓） */
    setCellNames(names: Array<string | undefined>): void {
        (names || []).forEach((name, index) => {
            if (index >= this.cellSymbols.length) return;
            this.cellNames[index] = String(name || '');
        });
        this.cellSymbols.forEach((_item, index) => this._refreshCellTitle(index));
        this._refreshWatermarks();
        const last = (this.cellBars[this.activeCell] || []).slice(-1)[0];
        if (last) this._updateLegend(last, this.activeCell);
    }

    /** 刷新某一格的图例标题（`#2 SHFE.au2612` ✓） */
    private _refreshCellTitle(index = 0): void {
        const title = this.cellLegendTitles[index];
        if (!title) return;
        const symbol = this.cellSymbols[index] || this.options.symbol;
        title.textContent = this.cells.length > 1
            ? `#${index + 1} ${symbol}` : symbol;
    }

    /**
     * 只切换**某一格**的合约（多布局；商品搜索 / 键盘精灵 ✓）
     *
     * 用户实测：以前搜索一个合约会把**所有**格子都换掉（后端把整页当成
     * “切合约”重开）→ 现在只换鼠标最后点击的那一格：
     * 该格的 K 线 / 指标 / 持仓线先清空，随后由后端推这一格的数据 ✓。
     */
    setCellSymbol(cell: number, symbol: string, name = ''): void {
        const index = Math.max(0, Math.min(Number(cell) || 0,
                                         Math.max(0, this.cellSymbols.length - 1)));
        if (!symbol) return;
        if ((this.cellSymbols[index] || '') === symbol) {
            if (name && name !== this.cellNames[index]) {
                this.cellNames[index] = name;
                this._refreshCellTitle(index);
                this._refreshWatermarks();
                const last = (this.cellBars[index] || []).slice(-1)[0];
                if (last) this._updateLegend(last, index);
            } else if (!name && this.cellNames[index]) {
                // ★ 合约没变但名称为空 → 清掉可能「串味」的旧名
                //   （布局恢复时 `names[i]` 全是 ''，而 cellNames 还留着
                //   主合约名「铝合金2612」→ 8 格水印全写错 ✗ 用户 2026-12-17）
                const known = String(this.options.nameOf?.(symbol) || '');
                if (this.cellNames[index] !== known) {
                    this.cellNames[index] = '';
                    this._refreshCellTitle(index);
                    this._refreshWatermarks();
                    const last = (this.cellBars[index] || []).slice(-1)[0];
                    if (last) this._updateLegend(last, index);
                }
            }
            return;
        }
        this.cellSymbols[index] = symbol;
        this.cellNames[index] = name || this.options.nameOf?.(symbol) || '';
        // ★ 换合约前先记住这一格的可视根数（新数据到位照它还原 ✓ 用户 2026-12-24）
        this._rememberVisibleBars(index);
        // ① 该格旧数据作废（后端马上推新的 ✓）
        this.cellBars[index] = [];
        this._updateLegend(undefined, index);
        this._syncMarkers(index);
        this._applyCellBars(index);
        this.hidePositionLine(index);
        this.lastPositions.delete(index);
        // ② 该格指标线 / 图例行清空（换合约不保留旧指标的线 ✓）
        // ★ 显式 `strategy: ''`：告诉前端这一格的策略图例也一起清掉
        //   （少了它，`strategyOnly` 合并逻辑会把旧策略名 / 旧线留下来 ✗）
        this.setCellIndicators(index, {
            type: 'indicator', symbol, cell: index, items: [],
            strategy: '', strategyContracts: [],
        } as never);
        this._refreshCellTitle(index);
        // ③ 活动格：工具栏商品按钮 / 交易标的跟着换 ✓
        if (index === this.activeCell) {
            this._setSymbolButton(symbol, name);
            // 周期按钮也跟着这一格走（每格可以不同周期 ✓）
            this.cycleLabel.textContent = this._cycleText(
                this.cycleOfCell(index));
            if (!this.tradeLocked) this.setTradeSymbol(symbol);
        }
        // ④ 第 1 格 = 页面主合约：报价面板 / 预警按它走（tab 名不变 ✓）
        if (index === 0) {
            this.options.symbol = symbol;
            if (name) this.options.name = name;
            this.book.setSymbol(symbol);
            this._renderAlertLines();
        }
        if (index === this.activeCell) {
            this.sideRail?.setCurrent?.(symbol,
                name || this._cellDisplayName(index));
        }
        // ★ 换合约 → 这一格旧盘口作废（新盘口到之前显示 `--`，不能留旧合约价格）✓
        this.ticketBooks[index] = null;
        this._placePositionBadge();
        // ★ 换了合约 → 这一格的买卖盘也换成新合约（显隐按合约落盘 ✓）
        this._restoreTickets();
        this._refreshDrawings();
        // ★ 商品搜索换合约 → 这一格的水印必须跟着换（之前漏了 ✓）
        this._refreshWatermarks();
    }

    /**
     * 重建格子（换布局 / 首次挂载）后，把**持仓线 / 挂单线**画回来。
     *
     * `_buildCells()` 会把所有 LWC 序列重造，挂在序列上的 primitive（持仓线 /
     * 挂单线）也跟着没了。以前只能等后端下一次推送：第 1 格最多 1 秒就回来了，
     * 但**第 2..N 格**的补丁带的是该格自己的合约（≠ 页面 key），后端每秒推的
     * 那份又被路由丢掉 → 右图的持仓线永远不会出现（用户实测 ✗）。
     *
     * 这里直接用早就收到过的 `lastPositions` / `orderItemsByCell` 重画：
     * 布局、显隐、窗口尺寸变化后都不会丢 ✓。
     */
    private _restoreCellLines(): void {
        this.hidePositionLine();          // 旧线挂在旧序列上，先断引用 ✓
        this._clearOrderLines();
        for (const [cell, payload] of this.lastPositions) {
            this._applyPositionLine(payload, cell);
        }
        for (const cell of this.orderItemsByCell.keys()) {
            this._renderOrderLines(cell);
        }
    }

    /** 多格图例：每格一节（`#1 SHFE.rb2610` + K 线信息 + 指标行 ✓） */
    private _buildLegend(): void {
        this.cellLegendOhlc.length = 0;
        this.cellLegendTitles.length = 0;
        this.cellLegendRows.length = 0;
        this.cellItems.length = 0;
        this.cellStrategy.length = 0;
        this.cellHidden.length = 0;
        this.legend.textContent = '';
        this.klineInfoSig?.clear();
        this.legend.className = 'desk-legend';
        this.legend.style.display = 'none';
        for (const host of this.cellLegendHosts) host.textContent = '';
        this.cellLegendCollapseButtons.length = 0;
        this.cellLegendCollapsed.length = 0;
        this.cells.forEach((_handler, index) => {
            const block = document.createElement('div');
            block.className = 'desk-legend-cell';
            const title = document.createElement('div');
            title.className = 'desk-legend-title';
            const symbol = this.cellSymbols[index] || this.options.symbol;
            title.textContent = this.cells.length > 1
                ? `#${index + 1} ${symbol}` : symbol;
            const ohlc = document.createElement('div');
            ohlc.className = 'desk-legend-ohlc';
            ohlc.textContent = '--';
            const rows = document.createElement('div');
            rows.className = 'desk-legend-rows';
            block.append(title, ohlc, rows);
            const host = this.cellLegendHosts[index];
            if (host) host.appendChild(block);
            else this.legend.appendChild(block);
            this.cellLegendCollapsed[index] = false;
            this.cellLegendTitles.push(title);
            this.cellLegendOhlc.push(ohlc);
            this.cellLegendRows.push(rows);
            this.cellItems.push([]);
            this.cellStrategy.push('');
            this.cellHidden.push(new Set());
        });
        this.legendOhlc = this.cellLegendOhlc[0] as HTMLDivElement;
        this.legendRows = this.cellLegendRows[0] as HTMLDivElement;
        this.legendItems = this.cellItems[0] || [];
        this._ensureLegendCollapseButton();
        // 重建图例后，已有 K 线的格要立刻回填一次（否则切布局 / 恢复工作区后
        // 图例一直停在 `--`，直到下一次行情 tick 才刷新 ✗）
        (this.cellBars || []).forEach((list, index) => {
            const last = (list || [])[(list || []).length - 1];
            if (last) this._updateLegend(last, index);
        });
    }

    /** Tabs keep charts alive but hidden; resize only the visible one. */
    /** 把 `colSizes/rowSizes` 应用到 CSS 网格（`N fr` 之和 ✓） */
    private _applyGridTracks(): void {
        const grid = this.grid;
        if (!grid) return;
        const cols = this.colSizes.length ? this.colSizes : [1];
        const rows = this.rowSizes.length ? this.rowSizes : [1];
        grid.style.gridTemplateColumns =
            cols.map((value) => `${Math.max(0.12, value)}fr`).join(' ');
        grid.style.gridTemplateRows =
            rows.map((value) => `${Math.max(0.12, value)}fr`).join(' ');
        this._positionSplitters();
    }

    /**
     * 多图之间的**可拖动分隔条**（和 miniqt 一样能拖 ✓）
     *
     * 绝对定位在网格上方；拖动时改相邻两轨的比例，松手后 `resize()`
     * 让每格 chart 重算宽高 ✓
     */
    private _buildSplitters(): void {
        this.splitterLayer?.remove();
        const grid = this.grid;
        if (!grid) return;
        const layer = document.createElement('div');
        layer.className = 'desk-grid-splitters';
        this.splitterLayer = layer;
        grid.appendChild(layer);

        const drag = (event: MouseEvent, axis: 'col' | 'row',
                      index: number) => {
            event.preventDefault();
            // ★ 拖动图表之间的间隙线前记快照 → 松手后写入撤销栈 ✓
            this._historyTouch();
            const box = grid.getBoundingClientRect();
            const sizes = axis === 'col' ? this.colSizes : this.rowSizes;
            const total = axis === 'col' ? box.width : box.height;
            if (!total || sizes.length < 2) return;
            const start = axis === 'col' ? event.clientX : event.clientY;
            const before = sizes[index];
            const after = sizes[index + 1];
            const sum = sizes.reduce((acc, value) => acc + value, 0);
            const unit = total / sum;
            const move = (moveEvent: MouseEvent) => {
                const current = axis === 'col' ? moveEvent.clientX
                    : moveEvent.clientY;
                const pair = before + after;
                const next = Math.min(Math.max(0.15, before
                    + (current - start) / unit), pair - 0.15);
                sizes[index] = next;
                sizes[index + 1] = pair - next;
                this._applyGridTracks();
                this._positionSplitters();
                this._scheduleResize();          // 边拖边改尺寸 ✓
            };
            const up = () => {
                window.removeEventListener('mousemove', move);
                window.removeEventListener('mouseup', up);
                document.body.classList.remove('desk-resizing-grid');
                this.resize();
                this._historyCommitSoon();
            };
            document.body.classList.add('desk-resizing-grid');
            window.addEventListener('mousemove', move);
            window.addEventListener('mouseup', up);
        };

        for (let index = 0; index < this.layout.cols - 1; index += 1) {
            const bar = document.createElement('div');
            bar.className = 'desk-grid-splitter col';
            bar.title = '拖动调整左右宽度';
            // 位置由 `_positionSplitters()` 按真实比例算（不再一刀切 1/cols ✓）
            bar.addEventListener('mousedown',
                                 (event) => drag(event, 'col', index));
            layer.appendChild(bar);
        }
        for (let index = 0; index < this.layout.rows - 1; index += 1) {
            const bar = document.createElement('div');
            bar.className = 'desk-grid-splitter row';
            bar.title = '拖动调整上下高度';
            // 同上 ✓
            bar.addEventListener('mousedown',
                                 (event) => drag(event, 'row', index));
            layer.appendChild(bar);
        }
        this._positionSplitters();
    }

    /** 把分隔条摆到**真实边界**（按 colSizes/rowSizes 的比例 ✓） */
    private _positionSplitters(): void {
        const layer = this.splitterLayer;
        if (!layer) return;
        const cols = this.colSizes.length ? this.colSizes : [1];
        const rows = this.rowSizes.length ? this.rowSizes : [1];
        const colSum = cols.reduce((acc, value) => acc + value, 0) || 1;
        const rowSum = rows.reduce((acc, value) => acc + value, 0) || 1;
        let x = 0;
        const colLeft: number[] = [];
        for (let index = 0; index < cols.length - 1; index += 1) {
            x += cols[index];
            colLeft.push((x / colSum) * 100);
        }
        let y = 0;
        const rowTop: number[] = [];
        for (let index = 0; index < rows.length - 1; index += 1) {
            y += rows[index];
            rowTop.push((y / rowSum) * 100);
        }
        const bars = Array.from(layer.children) as HTMLElement[];
        let ci = 0;
        let ri = 0;
        for (const bar of bars) {
            if (bar.classList.contains('col')) {
                bar.style.left = `${colLeft[ci] ?? 50}%`;
                ci += 1;
            } else {
                bar.style.top = `${rowTop[ri] ?? 50}%`;
                ri += 1;
            }
        }
    }

    /** 窗口缩放时让底部面板保持比例（不是固定 232px）✓ */
    private _applyDockRatio(total?: number): void {
        if (!this.dockVisible || this.dockMaximized) return;
        // ★ 用布局高度（`offsetHeight` 不含 `transform: scale()` ✓）
        const height = total || this.element.offsetHeight
            || this.element.clientHeight;
        if (height <= 240) return;
        const ratio = Math.max(0.16, Math.min(0.72, this.dockRatio || 1 / 3));
        const next = Math.round(height * ratio);
        if (Math.abs(next - this.dockHeight) < 1) return;
        this.dockHeight = next;
        this.dock.element.style.height = `${next}px`;
    }

    resize(): void {
        this._applyDockRatio();
        if (!this.handler || !this.grid) return;
        // ★ 界面缩放（`ui_zoom`）是用 `transform: scale()` 实现的 →
        //   `getBoundingClientRect()` 返回的是**缩放后**的尺寸，
        //   拿它去 resize 图表会放大 / 缩小 25%（用户 2026-12-08 实测：
        //   125% 时右侧 Y 轴和底部被切掉、80% 时右下留白 ✗）。
        //   布局尺寸用 `offsetWidth / offsetHeight`（不含 transform ✓）
        const box = { width: this.grid.offsetWidth,
                      height: this.grid.offsetHeight };
        if (!box.width) return;
        this._sizeCells(box);
        this._fitIfNeeded();
        this._scheduleLineBadges();
    }

    /**
     * 第一次有宽度 + 有数据 → `fitContent()` 一次 ✓
     *
     * 以前页面刚挂载时容器宽度是 0，LWC 按 0 宽算出一屏只能放几根，
     * 之后 resize 只改画布**不改可视范围** → 第一次打开只有几根 K 线，
     * 关掉重开（容器已有宽度）就正常了（用户实测 ✗）
     */
    private _fitIfNeeded(): void {
        if (!this.needsFit || this.replaying) return;
        if (!this.bars.length) return;
        // ★ 布局 / 工作区恢复了「可视根数」→ 先用它，别 fitContent 冲掉 ✓
        if (this._applyPendingVisibleBars(0)) {
            this.needsFit = false;
            return;
        }
        // 容器还没宽度时 fitContent 会按 0 宽算 → 一屏只显示几根；
        // 这里直接等下一次 resize 再 fit ✓
        const box = this.grid?.getBoundingClientRect();
        if (!box || !box.width) return;
        const chart = this.handler?.chart as unknown as {
            timeScale?: () => { fitContent?: () => void };
        } | undefined;
        if (!chart?.timeScale) return;
        try {
            chart.timeScale()?.fitContent?.();
            this.needsFit = false;
        } catch {
            /* ignore */
        }
    }

    /** 逐格量尺寸后 resize（拆出来给 `resize()` 复用 ✓） */
    private _sizeCells(box: DOMRect | { width: number; height: number }): void {
        if (!this.handler) return;
        // ⚠ 以前一律用 `box.width / cols` —— 拖过分隔条后左右宽窄不同，
        //   图表还按平均宽算 → 右边图表“平移”、和中缝之间留空白 ✗
        //   （用户实测）。现在逐格量 `.desk-chart-cell` 的真实尺寸 ✓
        const fallback = { width: box.width / this.layout.cols,
            height: box.height / this.layout.rows };
        // 先读所有格子的布局尺寸（一次布局），再统一写 chart / wrapper / VP ✓
        const sizes = this.cells.map((_handler, index) => {
            const cell = this.cellElements[index];
            // ★ 同上：用布局尺寸（`offsetWidth` 不含 transform ✓）
            const size = cell
                ? { width: cell.offsetWidth, height: cell.offsetHeight }
                : null;
            return {
                width: Math.max(60, Math.floor(
                    size && size.width ? size.width : fallback.width)),
                height: Math.max(60, Math.floor(
                    size && size.height ? size.height : fallback.height)),
            };
        });
        const first = sizes[0] || {
            width: Math.floor(fallback.width),
            height: Math.floor(fallback.height),
        };
        this.cells.forEach((handler, index) => {
            const { width, height } = sizes[index] || first;
            const chart = (handler as unknown as {
                chart: { resize: Function } }).chart;
            chart.resize(width, height);
            const wrapper = (handler as unknown as { wrapper: HTMLElement })
                .wrapper;
            setStyle(wrapper, 'width', `${width}px`);
            setStyle(wrapper, 'height', `${height}px`);
            // ★ VP（成交量分布）是**自己画在 canvas 上**的：不跟着改尺寸，
            //   窗口最大化 / 拖动后 canvas 还是旧宽高 → 横条画到可视区外面，
            //   看起来"VP 没了"（用户实测 2026-11-16 ✗）。
            this.vpOverlays[index]?.resize();
            this.heatOverlays[index]?.resize();
        });
        this.indicators?.resize(first.width);
        for (const layer of this.layers) layer.resize(first.width);
    }

    /**
     * 界面缩放比（`transform: scale()` 的倍率；1 = 100% ✓）
     *
     * `ui_zoom` 是在 `.desk-root` 上用 `transform: scale()` 实现的：页面元素的
     * **视觉尺寸 / 布局尺寸** 就是这个倍率。鼠标位移（`clientX/Y`）是视觉像素，
     * 而面板高度 / 图表尺寸是布局像素 → 拖拽换算要用它 ✓
     * （用比值算，不用另外传值：任何时候都跟当前缩放一致 ✓）
     */
    private zoomFactor(): number {
        const rect = this.element.getBoundingClientRect();
        const width = this.element.offsetWidth;
        if (!width || !rect.width) return 1;
        const ratio = rect.width / width;
        return Number.isFinite(ratio) && ratio > 0.1 ? ratio : 1;
    }

    /** 拖动过程中也要重算（共享 rAF 节流，一帧最多一次 ✓） */
    private _scheduleResize(): void {
        if (this.resizeRaf) return;
        this.resizeRaf = 1;
        scheduleResize(() => {
            this.resizeRaf = 0;
            this.resize();
        });
    }

    destroy(): void {
        if (this.drawingsTimer !== undefined) {
            window.clearInterval(this.drawingsTimer);
            this.drawingsTimer = undefined;
        }
        if (this.pointerTrack) {
            document.removeEventListener('mousemove', this.pointerTrack, true);
            document.removeEventListener('mousedown', this.pointerTrack, true);
            this.pointerTrack = null;
        }
        if (this.viewSyncHandler) {
            window.removeEventListener('minibt-chart-view', this.viewSyncHandler);
            this.viewSyncHandler = null;
        }
        if (this.markerSyncHandler) {
            window.removeEventListener('minibt-chart-markers',
                this.markerSyncHandler);
            this.markerSyncHandler = null;
        }
        if (this.extraSyncHandler) {
            window.removeEventListener('minibt-chart-extra', this.extraSyncHandler);
            this.extraSyncHandler = null;
        }
        if (this.markerKeyHandler) {
            document.removeEventListener('keydown', this.markerKeyHandler);
            this.markerKeyHandler = null;
        }
        if (this.spriteHotkey) {
            document.removeEventListener('keydown', this.spriteHotkey);
            this.spriteHotkey = null;
        }
        this.sprite?.close();
        try {
            (this.editorPanel as unknown as { destroy?: () => void } | null)
                ?.destroy?.();
        } catch { /* ignore */ }
        this.unobserveResize?.();
        this.unobserveResize = null;
        for (const handler of this.cells) {
            try {
                (handler as unknown as { destroy?: Function }).destroy?.();
            } catch {
                /* ignore */
            }
        }
        this._clearAlertLines();
        this._chromeDestroy?.();
        this.cells.length = 0;
        this.handler = null;
        this.attached = false;
    }

    /** 画线工具箱（LWC 的 TrendLine/Fib/Measure…）开关 ✓ */
    toggleToolBox(): boolean {
        // ★ 从**全局状态**取反：另一个实时图表刚切过，也要跟同一份状态 ✓
        this.toolBoxOn = !getToolboxOn(TOOLBOX_KEY_REALTIME);
        setToolboxOn(TOOLBOX_KEY_REALTIME, this.toolBoxOn);
        this._drawings().refresh();
        this._applyToolBoxMode();
        this.resize();                   // 左侧多出一条 → 图表要重排 ✓
        return this.toolBoxOn;
    }

    /** 显式开关画线工具箱（PI 工具 `desk_drawings{{action:"toolbox"}}` ✓） */
    setToolBox(on: boolean): boolean {
        const target = !!on;
        if (this.toolBoxOn !== target) this.toggleToolBox();
        setToolboxOn(TOOLBOX_KEY_REALTIME, this.toolBoxOn);
        return this.toolBoxOn;
    }

    /**
     * 应用「画线」开关：**左侧导航条**显示 / 隐藏 + 把当前格的工具箱搬进去 ✓
     *
     * 只显示鼠标最后点击那一格的工具箱（多布局共用一个），其余隐藏；
     * 关掉时把节点放回原来的格子（不影响绘制逻辑，`DrawingTool` 仍绑在该格）。
     */
    private _applyToolBoxMode(): void {
        const sync = this._drawings();
        if (this.toolBoxOn) {
            if (this.drawRail) this.drawRail.style.display = '';
            this._attachToolBoxToRail();
            this._ensureRailIconButton();
        } else {
            this._detachToolBoxFromRail();
            if (this.drawRail) this.drawRail.style.display = 'none';
        }
        sync.showToolBox(this.toolBoxOn, this._activeHandlerId());
        this.lineButton?.classList.toggle('on', this.toolBoxOn);
        this._applyLegendVisibility();
    }

    /** 把十字线当前值同步给某个 ToolBox；选择后立即应用并落盘 ✓ */
    private _bindToolBoxCrosshair(box: {
        setCrosshairStyle?: (value: string) => void;
        onCrosshairChange?: (value: string) => void;
    }): void {
        box.setCrosshairStyle?.(this.crosshairStyle);
        box.onCrosshairChange = (style: string) => {
            this.crosshairStyle = String(style || 'classic');
            this._applyCrosshairStyle();
            this.options.onCommand?.('set_setting', {
                key: 'chart_crosshair_style', value: this.crosshairStyle,
            });
        };
    }

    /** 把**当前格**的工具箱搬进左侧导航条 ✓ */
    private _railExtraMore(title: string): HTMLButtonElement {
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

    private _ensureRailIconButton(): void {
        if (!this.drawRail) return;
        if (!this.railIconGroup?.isConnected) {
            const group = document.createElement('div');
            group.className = 'toolbox-group desk-rail-extra-group '
                + 'desk-rail-icon-group';
            const button = document.createElement('button');
            button.type = 'button';
            button.className = 'toolbox-button desk-rail-icon-btn';
            button.title = '添加图标（表情符号 / 贴纸 / 图标，点击后选择再点图表放置）';
            button.innerHTML = '<span class="desk-rail-icon-glyph">☺</span>';
            button.addEventListener('pointerenter',
                () => prefetchChartExtras());
            const more = this._railExtraMore(
                '添加图标（表情符号 / 贴纸 / 图标）');
            const pick = (anchor: HTMLElement): void => {
                openChartIconPicker(anchor, (icon) => {
                    this.iconPick = icon;
                    this.markerPick = null;
                    this.notePick = null;
                    this.toast('请点击图表添加图标');
                });
            };
            button.addEventListener('click', (event) => {
                event.preventDefault();
                event.stopPropagation();
                pick(button);
            });
            more.addEventListener('click', (event) => {
                event.preventDefault();
                event.stopPropagation();
                pick(more);
            });
            group.append(button, more);
            this.railIconGroup = group;
            this.railIconButton = button;
            this.railIconMore = more;
        }
        if (!this.railMarkerGroup?.isConnected) {
            const group = document.createElement('div');
            group.className = 'toolbox-group desk-rail-extra-group '
                + 'desk-rail-marker-group';
            const button = document.createElement('button');
            button.type = 'button';
            button.className = 'toolbox-button desk-rail-icon-btn';
            button.title = '添加标记 / 文本 / 笔记（K线图标记、文字、笔记、表格、图片等）';
            button.innerHTML = '<span class="desk-rail-icon-glyph">⚑</span>';
            button.addEventListener('pointerenter',
                () => prefetchChartSettings());
            const more = this._railExtraMore('添加标记 / 文本 / 笔记');
            const open = (anchor: HTMLElement): void => {
                this._openMarkerToolsMenu(this.activeCell, anchor);
            };
            button.addEventListener('click', (event) => {
                event.preventDefault();
                event.stopPropagation();
                open(this.railMarkerMore || more);
            });
            more.addEventListener('click', (event) => {
                event.preventDefault();
                event.stopPropagation();
                open(more);
            });
            group.append(button, more);
            this.railMarkerGroup = group;
            this.railMarkerButton = button;
            this.railMarkerMore = more;
        }
        if (!this.railKeepGroup?.isConnected) {
            const group = document.createElement('div');
            group.className = 'toolbox-group desk-rail-extra-group '
                + 'desk-rail-keep-group';
            const keep = document.createElement('button');
            keep.type = 'button';
            keep.className = 'toolbox-button desk-rail-keep-btn';
            keep.title = '连续画线：画完一个后继续保留当前工具';
            keep.innerHTML = '<svg width="17" height="17" viewBox="0 0 24 24" '
                + 'fill="none" stroke="currentColor" stroke-width="1.7" '
                + 'stroke-linecap="round" stroke-linejoin="round" '
                + 'aria-hidden="true"><path d="M4 20h4L20 8a2.8 2.8 0 0 0-4-4'
                + 'L4 16v4z"/><path d="M14 6l4 4"/><path d="M18 15v6M15 18h6"/>'
                + '</svg>';
            keep.addEventListener('click', () => this._toggleKeepDrawing?.());
            const more = this._railExtraMore('连续画线菜单');
            more.addEventListener('click', (event) => {
                event.preventDefault();
                event.stopPropagation();
                this._openKeepDrawingMenu?.(more);
            });
            group.append(keep, more);
            this.railKeepGroup = group;
            this.railKeepButton = keep;
            this.railKeepMore = more;
        }
        if (!this.railMagnetGroup?.isConnected) {
            const group = document.createElement('div');
            group.className = 'toolbox-group desk-rail-extra-group '
                + 'desk-rail-magnet-group';
            const magnet = document.createElement('button');
            magnet.type = 'button';
            magnet.className = 'toolbox-button desk-rail-keep-btn '
                + 'desk-rail-magnet-btn';
            magnet.title = '画线磁吸：关闭（点击切换）';
            magnet.innerHTML = '<svg width="17" height="17" viewBox="0 0 24 24" '
                + 'fill="none" stroke="currentColor" stroke-width="1.7" '
                + 'stroke-linecap="round" stroke-linejoin="round" '
                + 'aria-hidden="true"><path d="M6 4v8a6 6 0 0 0 12 0V4"/>'
                + '<path d="M9 4v8a3 3 0 0 0 6 0V4"/></svg>';
            const openMagnet = (anchor: HTMLElement) => {
                this._openDrawingMagnetMenu?.(anchor);
            };
            magnet.addEventListener('click', (event) => {
                event.preventDefault();
                event.stopPropagation();
                openMagnet(magnet);
            });
            const more = this._railExtraMore('画线磁吸菜单');
            more.addEventListener('click', (event) => {
                event.preventDefault();
                event.stopPropagation();
                openMagnet(more);
            });
            group.append(magnet, more);
            this.railMagnetGroup = group;
            this.railMagnetButton = magnet;
            this.railMagnetMore = more;
        }
        if (this.railIconGroup) this.drawRail.appendChild(this.railIconGroup);
        if (this.railMarkerGroup) this.drawRail.appendChild(this.railMarkerGroup);
        if (this.railKeepGroup) this.drawRail.appendChild(this.railKeepGroup);
        if (this.railMagnetGroup) this.drawRail.appendChild(this.railMagnetGroup);
        this._syncKeepDrawing?.();
        this._syncDrawingMagnet?.();
    }

    /** 「添加标记」弹出菜单：K线图标记 + 文本/笔记等 DOM 注解 ✓ */
    private _openMarkerToolsMenu(cell: number, anchor: HTMLElement): void {
        openMarkerMenu(anchor, {
            onKlineMarker: () => openMarkerDialog(anchor, (pick) => {
                this.markerPick = pick;
                this.iconPick = null;
                this.notePick = null;
                this.toast('请点击图表添加 K 线图标记');
            }, () => this._clearMarkers(cell)),
            onAnnotation: (pick) => {
                this.notePick = pick;
                this.iconPick = null;
                this.markerPick = null;
                this.toast(`请点击图表放置${ANNOTATION_META[pick.noteType].label}`);
            },
            onClear: () => this._clearMarkers(cell),
            onError: (message) => this.toast(message),
        });
    }

    private _attachToolBoxToRail(): void {
        const handler = this.cells[this.activeCell] as unknown as {
            toolBox?: { div?: HTMLElement };
            createToolBox?: () => void;
        } | null;
        if (!handler) return;
        if (!handler.toolBox) handler.createToolBox?.();
        const box = handler.toolBox as unknown as {
            div?: HTMLElement;
            setCrosshairStyle?: (value: string) => void;
            onCrosshairChange?: (value: string) => void;
        } | undefined;
        if (!box?.div || !this.drawRail) return;
        this._bindToolBoxCrosshair(box);
        (box as any).setKeepDrawing?.(this._keepDrawingOn?.() === true);
        (box as any).setLayoutSync?.(this._layoutSyncOn?.() === true);
        const activeIndex = Math.max(0, Number(this.activeCell) || 0);
        const activeSymbol = String(this.symbolForCell?.(activeIndex)
            || this.options.symbol || '');
        (box as any).setContractMeta?.({
            pointValue: Number(this.contractMultiples.get(activeSymbol)) || 1,
            marginRate: Number(this.contractMargins.get(activeSymbol)) || 0,
            symbol: activeSymbol,
        });
        (box as any).setTimeframeCycle?.(
            this.cycleOfCell?.(activeIndex) || this.cycle);
        {
            const magnet = this._drawingMagnetConfig?.();
            if (magnet) (box as any).setMagnet?.(
                magnet.mode, magnet.weak, magnet.strong, magnet.target);
        }
        (box as any).onDrawingDefaults = (value: any) => {
            this.options.onCommand?.('set_setting', {
                key: 'drawing_defaults', value,
            });
        };
        (box as any).onDrawingToolDefaults = (value: any) => {
            this.options.onCommand?.('set_setting', {
                key: 'drawing_tool_defaults', value,
            });
        };
        (box as any).onVolumeProfileIntrabar = (req: any) => {
            const symbol = String(this.symbolForCell?.(activeIndex)
                || this.options.symbol || '');
            if (!symbol) return;
            this.options.onCommand?.('footprint', {
                action: 'volume_profile', symbol,
                page: String(this.pageId || this.options.pageId || ''),
                cell: activeIndex, ...req,
            });
        };
        (box as any).onImportTicksCsv = (payload: any) => {
            const symbol = String(this.symbolForCell?.(activeIndex)
                || this.options.symbol || '');
            if (!symbol) return;
            this.options.onCommand?.('footprint', {
                action: 'import_ticks',
                symbol,
                csv: String(payload?.csv || ''),
                file_name: String(payload?.fileName || ''),
            });
        };
        (box as any).setMagnetExtraPricesSource?.((param: any) =>
            this._magnetExtraPrices?.(activeIndex, param));
        (box as any).onTradePlan = (payload: any) => {
            const cell = Math.max(0, Number(this.activeCell) || 0);
            const symbol = String(this.symbolForCell?.(this.activeCell) || this.options.symbol || '');
            const targets = Array.isArray(payload?.targets)
                ? payload.targets : [];
            const target = targets[0]?.price ?? payload?.entry;
            this.options.onCommand?.('alerts', {
                sync_position: true, symbol,
                target, stop: payload?.stop,
                targets,
                trade_plan: payload,
            });
            this.options.onToast?.('info',
                `交易计划已发送：${payload?.summary || ''}`);
        };
        (box as any).onRequestGlobalBrowser = () =>
            this._openGlobalDrawingBrowser?.();
        (box as any).onApplyStylePreset = (preset: any) => {
            try {
                const up = preset?.defaults?.bodyUp;
                const down = preset?.defaults?.bodyDown;
                if ((up || down) && this.globalDefaults) {
                    if (up) this.globalDefaults.bodyUp = String(up);
                    if (down) this.globalDefaults.bodyDown = String(down);
                    this._applyAllCellSettings?.();
                }
            } catch { /* ignore */ }
        };
        (box as any).onInspectorApply = (patch: any, scope: string) =>
            this._applyDrawingInspectorPatch?.(patch, scope, Math.max(0, Number(this.activeCell) || 0));
        (box as any).onDownloadText = (name: string, text: string,
            mime?: string) => this._downloadTextFile?.(name, text, mime);
        (box as any).onSendPiReport = (text: string) =>
            this._sendReplayReportToPi?.(text);
        (box as any).onPositionBracketChange = (drawing: any) => {
            const activeIndex = Math.max(0, Number(this.activeCell) || 0);
            const symbol = String(this.symbolForCell?.(activeIndex) || this.options.symbol || '');
            const pts = drawing?.points || [];
            const target = Number(pts[1]?.price);
            const stop = Number(pts[2]?.price);
            if (!symbol
                    || (!Number.isFinite(target) && !Number.isFinite(stop))) return;
            this.options.onCommand?.('alerts', {
                sync_position: true, symbol,
                ...(Number.isFinite(target) ? { target } : {}),
                ...(Number.isFinite(stop) ? { stop } : {}),
            });
        };
        (box as any).onDrawingAlert = (drawing: any, level?: string,
                                      mode?: string,
                                      options?: Record<string, any>) => {
            const cell = Math.max(0, Number(this.activeCell) || 0);
            const symbol = String(this.symbolForCell?.(cell)
                || this.options.symbol || '');
            const type = String(drawing?._type || '');
            const id = String((box as any).ensureDrawingId?.(drawing)
                || drawing?._id || '');
            if (!symbol || !id || !isDrawingAlertType(type)) {
                this.toast?.('该画线类型不支持联动预警');
                return;
            }
            const label = drawingAlertLabel(type);
            this.options.onCommand?.('add_alert', {
                symbol, kind: 'drawing', drawing_id: id,
                drawing_key: this._drawingKey(cell),
                drawing_type: type, drawing_label: label,
                drawing_level: level || 'poc',
                drawing_condition: mode || 'cross',
                ...(mode === 'touch' ? {
                    touch_count: Math.max(1,
                        Math.floor(Number(options?.touchCount) || 1)),
                } : {}),
                ...(mode === 'breakout_move' ? {
                    breakout_horizon: [5, 10, 20].includes(
                        Number(options?.horizon))
                        ? Number(options?.horizon) : 5,
                    breakout_min_pct: Math.max(0,
                        Number(options?.minPct ?? 0.5)),
                } : {}),
                cross: '穿过', action: 'none', qty: 1, line: false,
                message: `画线预警：${label}`,
                page: this.pageId, cell,
            });
            this.toast?.(`已创建画线联动预警：${symbol} · ${label}`);
        };
        (box as any).onDrawingConfluenceAlert = (items: any[]) => {
            if (!Array.isArray(items) || items.length < 2) return;
            const cell = Math.max(0, Number(this.activeCell) || 0);
            const symbol = String(this.symbolForCell?.(cell) || this.options.symbol || '' || '');
            if (!symbol) return;
            const key = String(this._drawingKey(cell) || '');
            const primary = items[0];
            const label = items.map((item) =>
                String(item.label || item.type || '画线')).join(' + ');
            if (this.options.onCommand) {
                this.options.onCommand('add_alert', {
                    symbol, kind: 'drawing',
                    drawing_id: primary.id, drawing_key: key,
                    drawing_type: primary.type,
                    drawing_label: label,
                    drawing_level: primary.level || 'poc',
                    drawing_condition: 'cross', cross: '穿过',
                    action: 'none', qty: 1, line: false,
                    cond_logic: 'and',
                    conditions: items.slice(1).map((item: any) => ({
                        kind: 'drawing', drawing_id: item.id,
                        drawing_key: key, drawing_type: item.type,
                        drawing_label: item.label,
                        drawing_condition: 'cross', cross: '穿过',
                        drawing_level: item.level || 'poc',
                    })),
                    message: `画线共振预警：${label}`,
                    page: String(this.options.pageId || ''), cell,
                });
                this.toast?.(`已创建画线共振预警：${symbol} · ${label}`);
            } else {
                // 本地图表页：创建主预警 + 条件（本地条件判定见下）✓
                (this as any).localAlertSeq += 1;
                (this as any).localAlerts.push({
                    id: (this as any).localAlertSeq, symbol, price: 0,
                    decimals: Number((this as any).localDecimals ?? 2),
                    cross: '穿过', action: 'none', qty: 1,
                    message: `画线共振预警：${label}`, line: false,
                    kind: 'drawing', drawing_id: primary.id,
                    drawing_key: key, drawing_type: primary.type,
                    drawing_label: label,
                    drawing_level: primary.level || 'poc',
                    drawing_condition: 'cross',
                    cond_logic: 'and',
                    conditions: items.slice(1).map((item: any) => ({
                        kind: 'drawing', drawing_id: item.id,
                        drawing_key: key, drawing_type: item.type,
                        drawing_label: item.label,
                        drawing_condition: 'cross', cross: '穿过',
                        drawing_level: item.level || 'poc',
                    })),
                    cell, fired: false, paused: false, expired: false,
                    repeat: false, repeat_interval: 0,
                });
                this.alertDialog?.setItems?.((this as any).localAlerts as never);
                (this as any)._saveLocalAlerts?.();
                this.toast?.(`已创建本地画线共振预警：${symbol} · ${label}`);
            }
        };
        (box as any).onDrawingSync = (drawing: any) => {
            const active = Math.max(0, Number(this.activeCell) || 0);
            const data = (box as any).drawingDataOf?.(drawing)
                || { type: drawing?._type, points: drawing?.points,
                    options: drawing?._options };
            const activeKey = this._drawingKey(active);
            let count = 0;
            for (let index = 0; index < this.cells.length; index += 1) {
                if (index === active) continue;
                if (this._drawingKey(index) === activeKey) continue;
                const handler = this.cells[index] as any;
                if (!handler?.toolBox) handler?.createToolBox?.();
                if (handler?.toolBox?.addDrawingData?.(data)) count += 1;
            }
            this.toast?.(count ? `已同步画线到 ${count} 个图表格`
                : '没有其它可同步的图表格');
        };
        if (this.railBox?.div === box.div) return;
        this._detachToolBoxFromRail();
        this.railBox = { div: box.div, parent: box.div.parentElement };
        box.div.classList.add('desk-draw-rail-box');
        this.drawRail.appendChild(box.div);
    }

    /** 把导航条里的工具箱放回它原来的格子（关闭 / 换格 / 重建前 ✓） */
    private _detachToolBoxFromRail(): void {
        const current = this.railBox;
        this.railBox = null;
        if (!current) return;
        current.div.classList.remove('desk-draw-rail-box');
        try {
            if (current.parent && current.parent.isConnected) {
                current.parent.appendChild(current.div);
            } else {
                current.div.remove();
            }
        } catch {
            /* 旧格子已销毁 → 直接丢掉 ✓ */
        }
    }

    /** 右键菜单的「布局」子菜单（和工具栏一样按策略禁用更小的布局 ✓） */
    private _contextLayoutItems(): MenuItem[] {
        const currentKey = this.spec?.key || '';
        return DESK_LAYOUTS.map((item) => ({
            label: `${item.label}${currentKey === item.key ? '  ✓' : ''}`,
            disabled: !!this.strategyCells
                && item.cells.length < this.strategyCells,
            run: () => {
                this._historyTouch();
                this.setLayoutSpec(item);
                this._historyCommitSoon();
            },
        }));
    }

    /** 收集当前布局全部格 / 指标，供右键 AI 分析使用 ✓ */
    private _aiRequest(mode: ChartAiMode): ChartAiRequest {
        const cells = this.cellSymbols.map((symbol, index) => ({
            symbol: String(symbol || this.options.symbol || ''),
            cycle: this.cycleOfCell(index),
            bars: (this.cellBars[index] || []).length,
            indicators: (this.cellItems[index] || []).map((item) => ({
                key: String(item.key || ''),
                name: String(item.label || item.seriesName || ''),
                params: item.params && typeof item.params === 'object'
                    ? { ...item.params } : undefined,
            })).filter((item) => !!item.key),
        })).filter((cell) => !!cell.symbol);
        return {
            mode,
            local: false,
            pageId: String(this.options.pageId || ''),
            activeCell: this.activeCell,
            cells,
        };
    }

    /** 图表右键菜单（miniqt 同款）✓ */
    private _openChartContextMenu(x: number, y: number): void {
        this.options.onCommand?.('templates', {});   // 列表刷新（下一次最准 ✓）
        const anchor = document.createElement('div');
        anchor.style.cssText = `position:fixed;left:${x}px;top:${y}px;`
            + 'width:1px;height:1px;pointer-events:none;';
        document.body.appendChild(anchor);
        const watchSymbol = this.symbolForCell(this.activeCell);
        const watchGroups = watchSymbol
            ? [{
                label: '收藏',
                active: watchIsFavorite(watchSymbol),
                toggle: () => watchToggleFavorite(watchSymbol),
            }, ...watchWritableGroups().map((group) => ({
                label: group.label,
                active: watchGroupSymbols(group.id).includes(watchSymbol),
                toggle: () => {
                    if (watchGroupSymbols(group.id).includes(watchSymbol)) {
                        watchRemoveFromGroup(group.id, watchSymbol);
                    } else {
                        watchAddToGroup(group.id, watchSymbol);
                    }
                },
            }))]
            : [];
        showChartContextMenu({
            favorites: this.options.favorites || [],
            strategies: this.options.strategyFavorites || [],
            templates: this.templateRows,
            layouts: this.layouts,
            layoutItems: this._contextLayoutItems(),
            cycle: this.cycle,
            cycleGroups: CYCLE_GROUPS,
            paneRatio: this._cellSnapshot(this.activeCell).paneRatio,
            onPaneRatio: (ratio) => this._setPaneRatio(ratio, this.activeCell),
            hasAlerts: this.alertItems.length > 0,
            onIndicatorPicker: () => this.options.onCommand?.(
                'indicator_picker', {
                    symbol: this.symbolForCell(this.activeCell),
                    cell: this.activeCell,
                }),
            // ★ 工具栏入口也进右键（用户 2026-11-08）
            onMoreIndicators: () => this.options.onCommand?.(
                'indicator_picker', {
                    symbol: this.symbolForCell(this.activeCell),
                    cell: this.activeCell,
                }),
            onTemplates: () => this.openTemplatePicker(),
            onStrategyManage: () => this.options.onCommand?.(
                'strategy_manage', {}),
            onSaveLayout: () => this.openSaveLayout(),
            onSymbolInfo: () => this.options.onCommand?.('open_symbol_info', {
                symbols: this.cellSymbols.filter(Boolean),
                active: this.symbolForCell(this.activeCell),
            }),
            onAddFavorite: (key) => this.options.onAddIndicator?.(key, {}),
            // ★ 右键「我的模板 / 保存当前指标模板」：和工具栏「模板」同一条命令 ✓
            onApplyTemplate: (key) => this.applyTemplate(key),
            onSaveTemplate: () => this.saveCurrentTemplate(),
            onAddStrategy: (path) => this.options.onCommand?.(
                'editor_add_indicator', {
                    path, symbol: this.symbolForCell(this.activeCell),
                    cell: this.activeCell, page: this.pageId,
                }),
            onRemove: () => {
                this.openRemoveMenu(anchor);
                window.setTimeout(() => anchor.remove(), 0);
            },
            // ★ 右键周期只切**鼠标最后点击/右键的那一格**（以前把所有格都换了 ✗）
            onCycle: (cycle) => this.setCellCycle(this.activeCell, cycle),
            // ★ 右键「搜索指标…」→ 工具栏那个带搜索框的指标面板 ✓
            onSearchIndicators: () => this.options.onIndicatorMenu?.(),
            onLayoutPreset: (cols, rows) => {
                this._historyTouch();
                this.setLayout(cols, rows);
                this._historyCommitSoon();
            },
            onLayoutApply: (key) => this.options.onCommand?.(
                'layout_apply', { symbol: this.options.symbol, key,
                    page: this.pageId || '' }),
            onToggleToolBox: () => this.toggleToolBox(),
            onClearDrawings: () => this.clearDrawings(),
            layoutSyncOn: this._layoutSyncOn?.() === true,
            onToggleLayoutSync: () => this._toggleLayoutSync?.(),
            onSyncExistingDrawings: () => this._syncExistingDrawings?.(),
            onUnsyncExistingDrawings: () => this._unsyncExistingDrawings?.(),
            onClearIcons: () => this._clearIcons(this.activeCell),
            onClearMarkers: () => this._clearMarkers(this.activeCell),
            onChartSettings: () => this._openChartSettingsDialog(),
            onAlert: () => this._openAlertDialog(),
            onClearAlerts: () => this.clearAlerts(),
            watchMenu: watchSymbol ? {
                symbol: watchSymbol, local: false, groups: watchGroups,
            } : undefined,
            onScreenshot: () => this.screenshot(),
            onAiAnalyze: (mode) => this.options.onAiAnalyze?.(
                this._aiRequest(mode)),
            aiContractCount: new Set(this.cellSymbols.filter(Boolean)).size,
            watermarkOn: this._cellSnapshot(this.activeCell).watermark,
            onToggleWatermark: () => {
                const cell = this.activeCell;
                const next = !this._cellSnapshot(cell).watermark;
                this._updateCellSnapshot(cell, (snap) => {
                    snap.watermark = next;
                });
            },
            // ★ A1 窗格锁定（外部打开合约 / 联动不改动锁定格）✓
            cellLocked: this.isCellLocked(this.activeCell),
            onToggleCellLock: () => this.toggleCellLock(this.activeCell),
            // ★ 全部K线 / 最新K线（作用在鼠标最后点击的那格 ✓）
            onFitAll: () => this.fitAllBars(),
            onLastBars: () => this.showLastBars(),
            // ★ A3 图表导航（跳转日期 / 区间 / 最新 / 重置 / 自动缩放）✓
            onGotoTime: () => this.promptGotoTime(this.activeCell),
            onGotoRange: () => this.promptGotoRange(this.activeCell),
            onJumpLatest: () => this.jumpLatest(this.activeCell),
            onResetView: () => this.resetView(this.activeCell),
            autoScaleOn: this._cellSnapshot(this.activeCell)
                .extra.axes.autoScale !== false,
            onToggleAutoScale: () => this.toggleAutoScale(this.activeCell),
            onExportData: (format) =>
                this.exportChartData(format, this.activeCell),
            onShareReport: () => this._exportShareReport(),
            // 「关闭图表」：多布局时关掉**鼠标最后点击的那一格** ✓
            canCloseChart: this.cells.length > 1,
            onCloseChart: () => {
                const index = Math.max(0,
                    this.cells.indexOf(this.handler as never));
                if (!this.closeCell(index)) {
                    this.toast('多布局才能关闭图表');
                }
            },
        }, x, y);
        window.setTimeout(() => anchor.remove(), 0);
    }

    /**
     * 预警（复刻 miniqt 的「创建预警」）：价格 / 方向 / 到期 / 消息 /
     * 触发动作 / 手数 + 已有预警列表 ✓
     */
    private _openAlertDialog(): void {
        this.editingAlertId = null;
        if (!this.alertDialog) {
            this.alertDialog = new AlertDialog({
                symbol: this.options.symbol,
                price: this.book.lastPrice ?? null,
                decimals: this.ticketDecimals,
                theme: this._themeName(),
            });
            // ⚠ 不要设 callbackName：0.1.5 的 emit_callback 碰到未注册的名字
            //   会 TypeError: 'NoneType' object is not callable（用户实测 ✗）
            //    这里用**直接回调**（同页应用，不需要过 bridge ✓）
            this._bindAlertCallbacks(this.alertDialog);
        }
        this.alertDialog.setSymbol(this.options.symbol);
        this.alertDialog.setDecimals(this.ticketDecimals);
        this.alertDialog.setPrice(this.book.lastPrice ?? null);
        this.alertDialog.setAction('无操作');
        this.alertDialog.setQty(1);
        this.alertDialog.setMessage('');
        this.alertDialog.setLine(true);
        this.alertDialog.setExpireSeconds(86400);
        this.alertDialog.setRepeat(false, 0);
        this.alertDialog.setNotifyChannels(null);
        this.alertDialog.setExtraConditions([], 'and');
        this.alertDialog.setEditing(false);
        this.alertDialog.open();
    }

    private _bindAlertCallbacks(dialog: AlertDialog): void {
        dialog.onCreateCallback = (payload: Record<string, unknown>) => {
            const editing = this.editingAlertId;
            this.editingAlertId = null;
            let preserveKind = '';
            if (editing !== null && editing !== undefined) {
                const old = this.alertItems.find((item) =>
                    String(item.id) === String(editing));
                preserveKind = String(old?.kind || '');
            }
            this.options.onCommand?.('add_alert', {
                symbol: this.options.symbol,
                ...(editing !== null && editing !== undefined
                    ? { id: editing, preserve_kind: preserveKind } : {}),
                ...payload,
            });
        };
        dialog.onDeleteCallback = (id: unknown) => {
            this.options.onCommand?.('drop_alert', { id });
        };
    }

    /** 预警标签右侧「⋯」菜单 ✓ */
    private _openAlertBadgeMenu(item: Record<string, unknown>,
                                event: MouseEvent): void {
        const ctx = { ...item, cell: 0, raw: item };
        openBadgeMenu(event, [{
            label: '删除预警',
            run: () => this._lineAction('alert_line', 'delete', ctx),
        }, {
            label: '修改预警…',
            run: () => this._lineAction('alert_line', 'edit', ctx),
        }]);
    }

    /** 修改预警：复用 AlertDialog，预填价格和上穿 / 下穿 / 穿过 ✓ */
    private _openAlertEditor(item: Record<string, unknown>): void {
        this._openAlertDialog();          // 确保对话框和回调已建好
        this.editingAlertId = item.id;
        this.alertDialog?.setItems(this.alertItems as never);
        this.alertDialog?.setAlert(item as never);
        this.alertDialog?.setEditing(true);
    }

    // ------------------------------------------------------------ data
    /** Full replace (`replace=true`) or append/update the last bar. */
    /**
     * 把最后几根 **update** 进各个序列（增量，不重建 ✓）
     *
     * 返回 `false` = 没法增量（格子数不对 / 序列不支持 / 需要补历史），
     * 调用方退回全量 `setData`。
     */
    private _updateTail(tail: ChartBar[], changed: number): boolean {
        if (this._brickKindActive?.()) return false;    // 砖形图必须整体重投影 ✓
        if (!tail.length || changed > 3) return false;   // 变化太多 → 全量更稳
        const toCandle = (bar: ChartBar, when: number) => ({
            time: when as never,
            open: bar.open, high: bar.high, low: bar.low, close: bar.close,
        });
        const toVolume = (bar: ChartBar, when: number) => ({
            time: when as never,
            value: bar.volume ?? 0,
            color: bar.close >= bar.open
                ? 'rgba(239,83,80,0.5)' : 'rgba(38,166,154,0.5)',
        });
        for (let index = 0; index < this.cells.length; index += 1) {
            const handler = this.cells[index] as unknown as {
                series?: { update?: Function };
                volumeSeries?: { update?: Function };
            };
            const series = handler.series;
            const volume = handler.volumeSeries;
            if (!series || typeof series.update !== 'function') return false;
            const cellData = this.cellBars[index] || [];
            // 多格：只更新「本格」那几根（`cellData` 里最后 changed 根）
            const rows = index === 0 ? tail : cellData.slice(-changed);
            if (!rows.length) continue;
            // ★ 时间轴压缩：增量 `update` 的时间也要用**画布时间** ✓
            this._refreshTimeAxis(index);
            const axis = this._gapAxis(index);
            const first = Math.max(0, cellData.length - rows.length);
            try {
                rows.forEach((bar, k) => {
                    const when = axis ? axis.virtualAt(first + k)
                        : Number(bar.time);
                    series.update?.(toCandle(bar, when) as never);
                    volume?.update?.(toVolume(bar, when) as never);
                });
            } catch {
                return false;      // LWC 报错（时间倒序等）→ 全量兜底 ✓
            }
        }
        return true;
    }

    // ----------------------------------------------- 时间轴压缩（去休市缺口）
    /** 这一格的时间轴（没压缩 → null ✓） */
    private _gapAxis(cell: number): ChartTimeAxis | null {
        const axis = this.cellTimeAxes[cell] || null;
        return axis && axis.compressed ? axis : null;
    }

    /** 真实时间 → 画布时间（没压缩 → 原样 ✓） */
    _toChartTime(cell: number, time: number): number {
        const axis = this._gapAxis(cell);
        const value = Number(time);
        if (!axis || !Number.isFinite(value)) return value;
        return axis.toVirtual(value);
    }

    /** 画布时间 → **真实**时间（落盘 / 查表 / 显示一律用真实的 ✓） */
    _toRealTime(cell: number, time: number): number {
        const axis = this._gapAxis(cell);
        const value = Number(time);
        if (!axis || !Number.isFinite(value)) return value;
        return axis.toReal(value);
    }

    /**
     * 允许压缩吗：设置开着 **且** 走的是主蜡烛 / 折线序列
     *
     * 美国线 / 柱状 / 砖形图 / renko / kagi / pnf 由 `_setSeriesData` 另画
     * （`typedSeries`），那边的时间还没接映射 → 先不压，免得 K 线和指标线错位 ✗
     */
    private _gapAllowed(): boolean {
        if (!this.compressGaps) return false;
        try {
            // 砖形图 / renko / kagi / pnf / line-break / range：主序列走**投影**
            // 时间（和原始 K 线不是同一套）→ 先不压；其余图型（美国线 / 柱状 /
            // 平均 K 线 / 成交量蜡烛 / HL / footprint / 折线）都跟着压 ✓
            return !isBrickChartKind(String(this.chartType || ''));
        } catch {
            return true;
        }
    }

    /** 按当前 K 线重建某一格的时间轴 ✓ */
    private _refreshTimeAxis(cell: number): void {
        const axis = axisForBars(
            this.cellBars[cell] || this.bars, this._gapAllowed());
        this.cellTimeAxes[cell] = axis;
        // ★ 指标图层必须和 K 线用**同一个**开关（不然一边压一边不压 → 错位 ✗）
        try {
            (this.layers[cell] || this.indicators)?.setCompressGaps?.(
                this._gapAllowed());
        } catch { /* ignore */ }
        // ★ 画线 / 标记：真实 ↔ 画布 时间（按 chart 注册，多格各自一套 ✓）
        try {
            setChartTimeMap(
                (this.cells[cell] as unknown as { chart?: unknown })?.chart,
                axis ? {
                    toChart: (time: number) => axis.toVirtual(time),
                    toReal: (time: number) => axis.toReal(time),
                } : null);
        } catch { /* ignore */ }
        // ★ 时间轴 / K 线变了 → 比较商品也要按新画布时间重写 ✓
        try { this._syncCompareChartTimes(cell); } catch { /* ignore */ }
    }

    /** 自绘层（热力图）也要用**同一套**时间映射 ✓ */
    private _syncOverlayTimeMaps(cell: number): void {
        const axis = this._gapAxis(cell);
        const mapper = axis ? (time: number) => axis.toVirtual(Number(time))
            : null;
        try {
            this.heatOverlays[cell]?.setTimeMap(mapper);
        } catch { /* ignore */ }
        try {
            this.vpOverlays[cell]?.setTimeMap(mapper);
        } catch { /* ignore */ }
    }

    /** 这一格的蜡烛（按画布时间 ✓） */
    private _candlesFor(cell: number, rows: ChartBar[]):
        Array<Record<string, unknown>> {
        const axis = this._gapAxis(cell);
        return rows.map((bar, i) => ({
            time: (axis ? axis.virtualAt(i) : Number(bar.time)) as never,
            open: bar.open, high: bar.high, low: bar.low, close: bar.close,
        }));
    }

    /** 这一格的成交量（按画布时间 ✓） */
    private _volumesFor(cell: number, rows: ChartBar[]):
        Array<Record<string, unknown>> {
        const axis = this._gapAxis(cell);
        return rows.map((bar, i) => ({
            time: (axis ? axis.virtualAt(i) : Number(bar.time)) as never,
            value: bar.volume ?? 0,
            color: bar.close >= bar.open
                ? 'rgba(239,83,80,0.5)' : 'rgba(38,166,154,0.5)',
        }));
    }

    /** 设置页开关：值**真的变了**才重算时间轴并重画 ✓ */
    setCompressGaps(on: boolean): void {
        const next = !!on;
        if (next === this.compressGaps) return;      // 幂等：没变不重画 ✓
        this.compressGaps = next;
        try {
            window.localStorage?.setItem(COMPRESS_GAPS_KEY, next ? '1' : '0');
        } catch { /* ignore */ }
        const cells = Math.max(1, this.cells.length);
        for (let i = 0; i < cells; i += 1) {
            this._refreshTimeAxis(i);
            this._syncOverlayTimeMaps(i);
        }
        if (!this.handler) return;
        // ★ `appliedCellArrays` 不清掉的话「引用没变 → 跳过」会把其它格留在旧时间 ✗
        for (let i = 0; i < cells; i += 1) this.appliedCellArrays[i] = null;
        try { this.setBars(this.bars, true); } catch { /* ignore */ }
        for (let i = 1; i < cells; i += 1) {
            try { this._applyCellBars(i, null); } catch { /* ignore */ }
        }
    }

    /** 现在压不压（设置页 / 测试用 ✓） */
    compressGapsOn(): boolean {
        return this.compressGaps;
    }

    setBars(bars: ChartBar[], replace = false): void {
        if (this.replaying) return;       // 回放中：忽略实时推送 ✓
        if (bars && bars.length) this._chartDataArrived?.(bars.length);
        if (replace) {
            this.historyGrace = Date.now() + 900;
            // A3：换合约 / 换周期 / 全量重推后历史上限重新判定 ✓
            this.historyExhausted = false;
            this.historyLoading = false;
            this._navHistoryExhausted = false;
        }
        // ★ 实时推送按**时间合并**（同一根替换、新的追加）——
        //   以前直接 `concat` 会出现重复时间戳，LWC 的 `setData` 要求时间严格递增，
        //   一重复就抛错 → 图表从此不再更新（用户实测 ✗）
        const before = this.bars.length;
        if (replace && this.dataLength && !this.barLimit
                && bars.length > this.dataLength) {
            // 首屏全量：严格按设置的数据长度（富途日线偶尔多回一根 ✓）
            bars = bars.slice(-this.dataLength);
        }
        if (replace && this.barLimit && bars.length === this.barLimit + 1) {
            // 后端偶尔多回一根（日线换日 / 柜台重复）→ 全量也裁掉最左一根
            bars = bars.slice(-this.barLimit);
        }
        this.bars = replace ? bars.slice() : mergeBars(this.bars, bars);
        if (replace) this.barLimit = this.bars.length;
        else if (this.barLimit && this.bars.length > this.barLimit) {
            // 实时增量偶尔会多带一根（新交易日 / 柜台重复）→ 砍掉最左一根，
            // 否则可视范围会从 300 变 301，下一拍全量又退回 300 ✗
            this.bars = this.bars.slice(-this.barLimit);
        }
        this.cellBars[0] = this.bars;
        // ★ 时间轴压缩：轴要跟着 bars 走（增量 update / 整表 setData 都用它 ✓）
        this._refreshTimeAxis(0);
        this._syncOverlayTimeMaps(0);
        this.vpOverlays[0]?.setBars(this.bars as never);
        this.heatOverlays[0]?.setBars(this.bars as never);
        // ★ 第 1 格的 K 线也交给图层（VP 横条要按"可视最后一根"定位 ✓；
        //   以前只在 `_applyCellBars()` 里同步，而 cell 0 走的是这里 ✗）
        // ★ 实时页第 1 格实际指标图层是 `layers[0]`（`this.indicators` 只是
        //   建格前的兜底壳）：以前只同步壳导致 `layers[0].bars / gapAxis` 陈旧 →
        //   指标不连续、信号/线条跑到最后一根 K 线右侧（本地页同步的是 layers[0]
        //   所以正常）✗
        try {
            const layer0 = this.layers[0] || this.indicators;
            (layer0 as unknown as {
                setBars?: (rows: Array<{ time: number }>) => void;
            })?.setBars?.(this.bars);
        } catch { /* ignore */ }
        if (!this.handler) return;

        // ★ 增量：`replace=false` 时只 `series.update()` 变化的那几根
        //   （同 miniqt 的 `series.update(row)` —— 不再整表 setData，省一次全量 ✓）
        if (!replace) {
            const tail = this.bars.slice(-Math.max(1, bars.length));
            if (this._updateTail(tail, bars.length)) {
                this._setSeriesData();
                // ★ 增量更新**不要**动可视范围：用户拖动 / 缩放后必须保持，
                //   否则每秒都被拉回最右端（用户实测 2026-12-10 ✗）
                this._updateLegend(this.bars[this.bars.length - 1]);
                this._refreshLiveTables();
                return;
            }
        }
        void before;
        const series = this.handler.series as unknown as { setData: Function; update: Function };
        const volume = (this.handler as unknown as { volumeSeries: unknown }).volumeSeries as
            unknown as { setData: Function; update: Function } | undefined;
        // ★ 时间轴压缩（去休市缺口）：每格各自映射成**画布时间** ✓
        const candles = this._candlesFor(0, this.cellBars[0] || this.bars);
        const volumes = this._volumesFor(0, this.cellBars[0] || this.bars);
        for (let index = 0; index < this.cells.length; index += 1) {
            const handler = this.cells[index];
            const cellData = this.cellBars[index] || [];
            // ★ 时间轴（压缩）先重建：其它格就算跳过 setData，轴也得是最新的 ✓
            this._refreshTimeAxis(index);
            // ★ 隐藏页 / 其它格数据引用没变 → 不重复 setData（多布局 9 格省大量工作）✓
            if (index > 0 && cellData.length
                    && this.appliedCellArrays[index] === cellData) {
                continue;
            }
            const cellCandles = this._candlesFor(index, cellData);
            const cellVolumes = this._volumesFor(index, cellData);
            const eachSeries = handler.series as unknown as {
                setData: Function };
            const eachVolume = (handler as unknown as {
                volumeSeries?: { setData: Function } }).volumeSeries;
            eachSeries.setData((cellData.length ? cellCandles : candles) as never);
            eachVolume?.setData((cellData.length ? cellVolumes : volumes) as never);
            if (cellData.length) this.appliedCellArrays[index] = cellData;
        }
        void series; void volume;
        this._setSeriesData();
        // ★ 全表重建（增量走不通时也走这里）→ 画线必须按时间重新对齐，
        //   否则窗口 bar 数量一变，旧序号就落到别的日期上 ✗
        this._repositionDrawings();
        this._updateLegend(this.bars[this.bars.length - 1]);
        // ★ v1.3.7-111：新数据到了 → 复查一遍所有线（价格不属于本标的就撤）
        this.pruneForeignLines();
        this._placePositionBadge();
        // ★ 初始 TqSdk 可能先给 2 根占位 K 线，随后 full replace 才补齐；
        //   这时必须重新 fit，否则可视范围还停在之前那 2 根（用户实测 ✗）
        if (replace && this.bars.length > before + 1) {
            this.needsFit = true;
            this._fitIfNeeded();
        }
        // ★ 布局 / 工作区恢复了「可视根数」→ 第 1 格数据到位就应用一次 ✓
        if (replace) this._applyPendingVisibleBars(0);
        this._refreshLiveTables();
        // ★ 新 K 线到位 → 顺手要一次技术分析信号（10s 节流 ✓）
        this.requestTaSignal();

    }

    /** 实时 K 线更新时，没有鼠标时让 `tablestyle` 跟随最后一根 ✓ */
    private _refreshLiveTables(): void {
        if (this.replaying) return;
        const items = (this.cellItems[0] || []).filter(
            (item) => item.kind === 'table');
        if (!items.length) return;
        // 鼠标在历史某根上时，表格以鼠标为准；离开后由这里恢复实时 ✓
        if ([...this.tableMouseAt.values()].some((value) => value !== null)) {
            return;
        }
        const tail = this.bars[this.bars.length - 1];
        const barTime = Number(tail?.time) || 0;
        if (this.tableNewBarOnly) {
            if (barTime === this.tableBarTime) return;
            this.tableBarTime = barTime;
        } else {
            const now = Date.now();
            if (now - this.tableLiveAt < this.tableIntervalMs) return;
            this.tableLiveAt = now;
        }
        this._syncTableIndex(null, true);
    }

    /** 收藏列表（后端 `favorites` 补丁 → 工具栏下拉 ✓） */
    setFavorites(favorites: Array<Record<string, unknown>>,
                 strategies: Array<Record<string, unknown>> = []): void {
        this.options.favorites = favorites;
        this.options.strategyFavorites = strategies;
    }

    /** 「指标」下拉：★ 收藏指标 / 收藏策略 / ＋更多… / 添加个人…（同 miniqt ✓） */
    /** 「＋」快捷入口：直接打开 pylightcharts 指标 / 策略选择器 ✓ */
    /** 「更多指标和策略」选择器是否开着（开着就别再弹下拉 ✗） */
    pickerVisible(): boolean {
        return !!(this.indicatorPicker as unknown as {
            visible?: boolean })?.visible;
    }

    openIndicatorPicker(): void {
        // ★ 先把「指标」下拉收起来：以前两个浮层叠着显示（用户 2026-12-09
        //   「点『更多指标和策略』有时会两个都开着」✗）
        prefetchChartVp();
        closeIndicatorMenu();
        this.options.onCommand?.('indicator_picker', {
            symbol: this.symbolForCell(this.activeCell),
            cell: this.activeCell,
        });
    }

    openIndicatorMenu(anchor: HTMLElement): void {
        prefetchChartVp();
        const favorites = this.options.favorites || [];
        const strategies = this.options.strategyFavorites || [];
        const items = [
            { label: '收藏指标', disabled: true },
            ...favorites.map((row: Record<string, unknown>) => ({
                label: String(row.label || row.key),
                // ⚠ 收藏项的 `params` 是**参数表**（[{name, default}…]），
                //   不能当 dict 发（否则后端 `dict(list)` 会报
                //   `dictionary update sequence element #0 has length 4`）✓
                run: () => this.options.onAddIndicator?.(String(row.key), {}),
            })),
            { label: '收藏策略', disabled: true },
            ...(strategies.length ? strategies.map((row: Record<string, unknown>) => ({
                label: String(row.label || row.key),
                disabled: !row.path,
                run: () => this.options.onCommand?.('editor_add_indicator', {
                    path: String(row.path || ''),
                    symbol: this.symbolForCell(this.activeCell),
                    cell: this.activeCell, page: this.pageId,
                }),
            })) : [{ label: '（暂无）', disabled: true }]),
            { label: '＋ 更多指标和策略…', separator: true,
              run: () => {
                  closeIndicatorMenu();          // 先收起下拉，别两个浮层叠着 ✗
                  this.options.onCommand?.('indicator_picker', {
                      symbol: this.symbolForCell(this.activeCell),
                      cell: this.activeCell });
              } },
            { label: '添加个人指标…',
              run: () => this.options.onCommand?.('pick_personal', {
                  kind: 'indicator' }) },
            { label: '添加个人策略…',
              run: () => this.options.onCommand?.('pick_personal', {
                  kind: 'strategy' }) },
            // 用户要求：在「添加个人策略」下面加「个人指标策略管理」✓
            { label: '个人指标策略管理…',
              run: () => this.options.onCommand?.('personal_menu', {}) },
            // ★ 策略管理：列出**所有图表（含多布局每格）**加载的策略 ✓
            { label: '策略管理…',
              run: () => this.options.onCommand?.('strategy_manage', {}) },
        ];
        showMenuBelow(anchor, items as never);
    }

    /** 「更多指标和策略…」选择器（pylightcharts `IndicatorPicker` ✓） */
    setPicker(payload: Record<string, unknown>): void {
        if (!this.indicatorPicker) {
            bindPickerBackend((cmd, payload) =>
            this.options.onCommand?.(cmd, payload));
        this.indicatorPicker = new IndicatorPicker({
                theme: this._themeName(),
            });
            this.indicatorPicker.onPickCallback = (item) => {
                this.options.onAddIndicator?.(item.key, {});
            };
            this.indicatorPicker.onFavoriteCallback = (item, on) => {
                this.options.onCommand?.('toggle_favorite', {
                    key: item.key, on, strategy: !!item.strategy,
                });
            };
            // ★ 二级筛选记住（下次打开还是「主图叠加」✓）
            this.indicatorPicker.onReloadCallback = () => {
                this.options.onCommand?.('indicator_picker', {
                    symbol: this.options.symbol, reload: true,
                });
            };
            this.indicatorPicker.onFilterCallback = (kind) => {
                this.indicatorFilter = kind;
                this.options.onCommand?.('set_setting', {
                    key: 'indicator_overlay_filter', value: kind,
                });
            };
            // ★ 上次打开的**指标位置**（section + 收起状态 + 筛选 + 指标 + 滚动）
            //   —— 实时图表 / 本地图表共用 `picker-state.ts` ✓
            //   ⚠ 必须在 `onFilterCallback` **之后** 绑：`bindPickerState` 会
            //     包一层它的 onFilterCallback，先绑后置会被覆盖（筛选就记不住 ✗）
            bindPickerState(this.indicatorPicker);
        }
        this.indicatorPicker.setGroups((payload.groups || []) as never);
        this.indicatorPicker.setItems((payload.items || []) as never);
        this.indicatorPicker.setInfo(Number(payload.total || 0),
                                     String(payload.error || ''));
        this.indicatorPicker.setFavorites((payload.favorites || []) as never);
        // ★ 顶部筛选 / section / 指标 / 滚动：交给共享的 restore（顺序正确 ✓）
        // 有收藏看收藏；没有收藏停在「全部指标」（「常用」组已删除 ✓）
        const favorites = (payload.favorites || []) as unknown[];
        const known = new Set<string>();
        for (const group of (payload.groups || []) as Array<{
            sections?: Array<{ key?: string }> }>) {
            for (const section of group.sections || []) {
                if (section?.key) known.add(String(section.key));
            }
        }
        // ★ 顺序：section → 顶部筛选 →（定位指标 / 滚动位置）✓
        restorePickerState(this.indicatorPicker,
                           favorites.length ? 'favorites' : 'all', known);
    }

    /** 「模板」对话框（pylightcharts `TemplatePicker` ✓） */
    openTemplatePicker(): void {
        if (!this.templatePicker) {
            this.templatePicker = new TemplatePicker({
                theme: this._themeName(),
            });
            this.templatePicker.onApplyCallback = (item) => {
                // ★ 以前只刷新模板列表，根本没有 apply（用户点了没反应 ✗）
                this.applyTemplate(String((item as { key?: string }).key
                    || (item as { name?: string }).name || ''));
            };
            this.templatePicker.onDeleteCallback = (key) => {
                this.options.onCommand?.('delete_template', { key });
            };
            this.templatePicker.onEditCallback = (row) => {
                this.editTemplateParams(row as unknown as
                    Record<string, unknown>);
            };
            this.templatePicker.onSaveCallback = (name) => {
                this.options.onCommand?.('save_template', {
                    symbol: this.options.symbol, name,
                    cell: this.activeCell,
                });
            };
        }
        this.templatePicker.open();
        this.options.onCommand?.('templates', {});
    }

    /** 模板列表 / 应用（后端 `templates` 补丁 ✓） */
    setTemplates(items: Array<Record<string, unknown>>): void {
        this.templateRows = Array.isArray(items) ? items.slice() : [];
        this.templatePicker?.setTemplates(items as never);
    }

    /** 应用模板（可带参数覆盖；作用在**当前格** ✓） */
    applyTemplate(key: string, params?: Record<string, Record<string, unknown>>): void {
        this.options.onCommand?.('apply_template', {
            symbol: this.options.symbol, key, params: params || {},
            cell: this.activeCell,
        });
    }

    /** 右键「保存当前指标模板」= 工具栏「保存当前指标为模板」✓ */
    saveCurrentTemplate(): void {
        const cell = this.activeCell;
        const symbol = this.symbolForCell(cell) || this.options.symbol;
        const fallback = `${symbol || ct('图表')} `
            + new Date().toLocaleString('zh-CN', { hour12: false })
                .slice(0, 16);
        const name = window.prompt(ct('模板名称'), fallback);
        if (name === null) return;              // 取消 ✓
        this.options.onCommand?.('save_template', {
            symbol, cell, name: String(name || '').trim(),
        });
    }

    /** 模板行上的「参数」按钮：把每个指标的参数摊平后编辑 ✓ */
    editTemplateParams(row: Record<string, unknown>): void {
        const items = (row.items || []) as IndicatorLine[];
        const flat: Record<string, unknown> = {};
        for (const item of items) {
            for (const [name, value] of Object.entries(item.params || {})) {
                flat[`${item.key}.${name}`] = value;
            }
        }
        if (!Object.keys(flat).length) {
            this.toast('这个模板没有可调参数');
            return;
        }
        openParamPopover(null, String(row.name || row.key), flat, (values) => {
            const overrides: Record<string, Record<string, unknown>> = {};
            for (const [compound, value] of Object.entries(values)) {
                const index = compound.lastIndexOf('.');
                if (index <= 0) continue;
                const key = compound.slice(0, index);
                const name = compound.slice(index + 1);
                overrides[key] = { ...(overrides[key] || {}), [name]: value };
            }
            this.applyTemplate(String(row.key || row.name), overrides);
        }, this._themeName());
    }

    /** 按 `chartType` 重建每格的序列（原生 + 自定义图表类型 ✓） */
    private _applyChartType(): void {
        const kind = this.chartType;
        const t = themeTokens(this.options.theme || 'graphite');
        const pal = { up: t.up, down: t.down, line: t.accent };
        const candle = isMainCandleKind(kind);
        this._ensureCellSettings();
        this.candleColorsByCell = [];
        let cellIndex = 0;
        for (const handler of this.cells) {
            const snap = this._cellSnapshot(cellIndex);
            const colors = snap.extra.colors;
            let up = pal.up;
            let down = pal.down;
            let borderUp = up;
            let borderDown = down;
            let wickUp = up;
            let wickDown = down;
            if (colors.useDefault === false) {
                const rawOpacity = Number(colors.opacity);
                const alpha = Number.isFinite(rawOpacity)
                    ? Math.max(0, Math.min(1, rawOpacity)) : 1;
                const rawUp = snap.bodyUp || pal.up;
                const rawDown = snap.bodyDown || pal.down;
                up = colorWithOpacity(rawUp, alpha);
                down = colorWithOpacity(rawDown, alpha);
                borderUp = colorWithOpacity(
                    colors.borderUp || rawUp, alpha);
                borderDown = colorWithOpacity(
                    colors.borderDown || rawDown, alpha);
                wickUp = colorWithOpacity(colors.wickUp || rawUp, alpha);
                wickDown = colorWithOpacity(colors.wickDown || rawDown, alpha);
            }
            this.candleColorsByCell[cellIndex] = {
                up, down, borderUp, borderDown, wickUp, wickDown,
            };
            if (cellIndex === 0) {
                this.candleColors = {
                    up, down, borderUp, borderDown, wickUp, wickDown,
                };
            }
            const h = handler as unknown as {
                chart: {
                    addSeries: Function; removeSeries: Function;
                    addCustomSeries?: Function;
                };
                series: { applyOptions: Function; setData: Function };
            };
            const previous = this.typedSeries.get(handler);
            if (previous) {
                try {
                    h.chart.removeSeries(previous);
                } catch {
                    /* ignore */
                }
                this.typedSeries.delete(handler);
            }
            try {
                h.series.applyOptions({
                    visible: candle,
                    upColor: kind === 'hollow' ? 'rgba(0,0,0,0)' : up,
                    borderUpColor: borderUp,
                    wickUpColor: wickUp,
                    downColor: down,
                    borderDownColor: borderDown,
                    wickDownColor: wickDown,
                });
            } catch {
                /* ignore */
            }
            if (!candle) {
                let series: unknown = null;
                try {
                    const data = this.cellBars[cellIndex] || this.bars || [];
                    series = createChartSeries(h.chart, kind, pal, {
                        up, down, borderUp, borderDown, wickUp, wickDown,
                    }, data.length ? Number(data[0].close) : 0);
                } catch {
                    series = null;
                }
                if (series) {
                    this.typedSeries.set(handler, series);
                }
            }
            cellIndex += 1;
        }
        if (!this._brickKindActive?.()) this._restoreRawMainSeries?.();
        this._setSeriesData();
    }

    /** 把当前 `this.bars` 写到蜡烛 / 非蜡烛 / 自定义序列（类型切换后复用 ✓） */

    /** K 线类型：candle / hollow / line / area / baseline / bar ✓ */
    setChartType(kind: string): void {
        const next = String(kind || 'candle');
        const previous = this.chartType;
        this.chartType = CHART_KINDS.some((item) => item.key === next)
            ? next : 'candle';
        this._syncChartFavoritesToolbar?.();
        this._applyChartType();
        if (this._brickKindActive?.() || ['renko', 'kagi', 'pnf', 'line-break', 'range'].includes(String(previous))) {
            // 投影后逻辑 K 线数量变化 → 回到最新砖形图 / 恢复普通 K 线最新处 ✓
            try { this._returnToLatest?.(this.activeCell ?? 0); } catch { /* ignore */ }
        }
        this._historyCommitSoon();
    }

    /** Footprint 补丁：按格存 time → 柱；没有逐笔时图表自动回退蜡烛 ✓ */
    applyFootprint(patch: Record<string, any>): void {
        const cell = Number(patch.cell ?? 0) || 0;
        const bars = Array.isArray(patch.bars) ? patch.bars : [];
        const map = new Map<number, any>();
        for (const bar of bars) {
            const time = Number(bar?.time);
            if (Number.isFinite(time)) map.set(time, bar);
        }
        this.footprintByCell[cell] = map;
        this.footprintSeq[cell] = Number(this.footprintSeq[cell] || 0) + 1;
        if (this.chartType === 'footprint') {
            this._setSeriesData();
        }
    }

    /** 外部信号 → 图表 marker（买/卖箭头 + 简短文字；已存在同 id 忽略 ✓） */
    addExternalSignalMarker(signal: Record<string, any>): void {
        const symbol = String(signal?.symbol || '');
        if (!symbol) return;
        const time = Number(signal?.time || 0)
            || Math.floor(Date.now() / 1000);
        const side = String(signal?.side || '').toLowerCase();
        const sell = side === 'sell' || side === 'short' || side === '空';
        const price = Number(signal?.price);
        const id = `sig_${String(signal?.id || time)}`;
        const list = this.markerStore[symbol] || [];
        if (list.some((item) => item.id === id)) return;
        list.push({
            id,
            time,
            position: sell ? 'aboveBar' : 'belowBar',
            shape: sell ? 'arrowDown' : 'arrowUp',
            color: sell ? '#ef5350' : '#26a69a',
            iconSize: 1,
            text: String(signal?.label || (sell ? '空' : '多')),
            fontSize: 12,
            fontWeight: 'bold',
            iconScale: 1,
            ...(Number.isFinite(price) ? {price} : {}),
        });
        this.markerStore[symbol] = list;
        this._persistMarkers();
        let synced = false;
        for (let index = 0; index < this.cellSymbols.length; index += 1) {
            if (this._markerSymbol(index) === symbol) {
                this._syncMarkers(index);
                synced = true;
            }
        }
        if (!synced) this._syncAllMarkers?.();
    }

    get type(): string {
        return this.chartType;
    }

    /** 当前合约（切合约后也会变 ✓） */
    get symbol(): string {
        return this.options.symbol;
    }

    /** 工具栏「模板 → 我的模板」的列表（右键「我的模板」直接用 ✓） */
    private templateRows: Array<Record<string, unknown>> = [];

    /** 策略需要的最少格数（布局菜单：比它小的布局禁用 ✓） */
    private strategyCells = 0;

    /** 当前页面的策略名（`删除` 菜单里只显示一条 ✓） */
    private strategyName = '';
    private strategyPath = '';

    /** 鼠标最后点击的格子（指标 / 策略命令按它走 ✓） */
    get activeCellIndex(): number {
        return this.activeCell;
    }

    /** 第 N 格当前合约（多布局各自不同 ✓） */
    symbolForCell(index = this.activeCell): string {
        return String(this.cellSymbols[index] || this.options.symbol || '');
    }

    // ------------------------------------------------------------- 键盘精灵
    /** 空格键 → 键盘精灵（搜指标 / 策略 / 合约 / 股票 ✓） */
    private _bindSpriteHotkey(): void {
        const handler = (event: KeyboardEvent) => {
            if (event.key !== ' ' && event.code !== 'Space') return;
            if (event.ctrlKey || event.altKey || event.metaKey) return;
            // 只有**当前可见页**响应空格：隐藏页面的全局监听器不能一起打开
            // 键盘精灵（以前每个图表页都开一个 → 出现 2 个重叠窗口 ✗）
            if (!this.attached || this.element.style.display === 'none') return;
            // 正在输入框里打字 → 空格就是空格 ✓
            if (isTypingTarget(event.target)) return;
            event.preventDefault();
            this.openSprite();
        };
        document.addEventListener('keydown', handler);
        this.spriteHotkey = handler;
    }

    /** 关闭键盘精灵，并清掉可能残留的遮罩 / 面板（切合约后尤其重要）✓ */
    closeSprite(): void {
        this.sprite?.close();
        document.querySelectorAll<HTMLElement>(
            '.desk-sprite-mask, .desk-sprite').forEach((node) => node.remove());
    }

    /** 打开键盘精灵（默认把当前输入/选中状态清空 ✓） */
    openSprite(text = ''): void {
        if (!this.sprite) {
            this.sprite = new KeyboardSprite({
                theme: this._themeName(),
                onQuery: (value: string) => {
                    this.options.onCommand?.('sprite_search', {
                        text: value, limit: 24,
                    });
                },
                onPick: (item: SpriteItem) => this.pickSprite(item),
            });
        }
        this.sprite.open(text);
    }

    /** 键盘精灵的搜索结果（后端 `{type:'sprite'}` 补丁 ✓） */
    setSpriteResults(items: Array<Record<string, unknown>>, hint = '',
                     text?: string): void {
        this.sprite?.setResults(items as unknown as SpriteItem[], hint, text);
    }

    /** 选择一行：指标/策略 → 加到**鼠标最后点击的图**；合约 → 切到它 ✓ */
    pickSprite(item: SpriteItem): void {
        if (!item) return;
        // ★ 选中后立刻关掉精灵（合约 / 指标 / 策略都关；再做异步加载）✓
        this.closeSprite();
        if (item.kind === 'symbol') {
            const target = String(item.symbol || item.key || '');
            if (!target) return;
            // ★ A1：当前格锁定 → 路由到最近活跃未锁格；全锁 → 提示 ✓
            const cell = this.routeOpenCell(this.activeCell);
            if (cell < 0) {
                this.toast('当前布局所有格都已锁定，请先解锁');
                return;
            }
            const current = this.cellSymbols[cell] || this.options.symbol;
            if (target === current) return;
            this.focusCell(cell);
            this._switchSymbolCell(cell, target, item.name || '');
            return;
        }
        if (item.kind === 'strategy') {
            // 策略没法画在图上（和 miniqt 一样，只有指标能加 ✓）
            this.options.onToast?.(
                'warning', '个人策略不能画在图上（请用 Bt 运行）');
            return;
        }
        // 指标 → 加到鼠标最后点击的那张图（`focus_chart` 已记在后端 ✓）
        this.options.onAddIndicator?.(item.key, {});
    }

    /** 打开「商品搜索」（pylightcharts `SymbolSearch` ✓） */
    /** 空白图表提示（`openBlankChart()` 用 ✓） */
    setBlankHint(text: string): void {
        const hint = document.querySelector(
            `[data-blank="${this.options.symbol}"]`) as HTMLElement | null;
        if (hint) hint.textContent = text;
    }

    /** ⊕ 比较商品：无比较时先搜索，有比较时可直接切换 / 移除 ✓ */
    openCompare(): void {
        const cell = this.activeCell;
        const info = this.compareInfo[cell];
        const anchor = this.compareButton;
        if (!anchor) return;
        this.compareAnchor = anchor;
        if (info) {
            this._showCompareMenu(cell, anchor);
            return;
        }
        this.comparePickCell = cell;
        this.comparePicking = 'add';
        this.openSymbolSearch('chart');
    }


    private _chooseCompareMode(item: SearchItem | string,
                              switching = false): void {
        const symbol = String(typeof item === 'string'
            ? item : item.symbol || '');
        const cell = Math.max(0, Math.min(this.comparePickCell,
                                         Math.max(0, this.cells.length - 1)));
        const info = this.compareInfo[cell];
        const currentCompare = switching ? String(info?.symbol || '') : '';
        const reason = compareSymbolBlockReason(
            symbol, this._compareMainSymbol(cell), currentCompare, switching);
        if (reason) {
            this.toast(reason);
            return;
        }
        // ★ 选完商品默认直接叠加「新价格坐标」；切换时保留当前比较模式 ✓
        const mode = switching && info
            ? String(info.mode || 'price') : 'price';
        this._requestCompare(symbol, mode, cell);
    }

    private _beginCompareSwitch(cell: number): void {
        this.comparePickCell = cell;
        this.comparePicking = 'switch';
        this.openSymbolSearch('chart');
    }



    private _requestCompare(symbol: string, mode: string,
                            cell = this.activeCell): void {
        this.options.onCommand?.('compare_load', {
            symbol, mode, cell, page: this.pageId,
            main_symbol: this._compareMainSymbol(cell),
            cycle: this.cycleOfCell(cell), local: false,
        });
    }

    /** 后端 `compare_kline` → 挂第二组 series ✓ */
    setCompare(payload: Record<string, unknown>): void {
        const cell = Math.max(0, Math.min(
            Number(payload.cell) || 0, Math.max(0, this.cells.length - 1)));
        const info: ComparePayload = {
            symbol: String(payload.symbol || ''),
            name: String(payload.name || ''),
            cycle: Number(payload.cycle) || 60,
            mode: String(payload.mode || 'price'),
            bars: (payload.bars || []) as ComparePayload['bars'],
            borderColor: (chartOptions(
                this._themeName()
            ).rightPriceScale as {borderColor?: string})?.borderColor,
            candleStyle: this._cellSnapshot(cell).compareCandle,
        };
        if (!info.symbol) return;
        const previous = this.compareInfo[cell];
        const holder = this.compareSeries[cell]
            || (this.compareSeries[cell] = new CompareSeries());
        const same = !!previous
            && previous.symbol === info.symbol
            && previous.mode === info.mode;
        this.compareInfo[cell] = info;
        this._historyCommitSoon();
        // ★ 回放中（含暂停）添加 / 后台刷新比较商品：只把截取到当前回放
        //   时间段的 bars 交给 series；不能把完整历史塞进去——否则比较
        //   蜡烛的末尾时间超出主图回放段，LWC 时间轴会被拉过去，原合约
        //   K 线 / 指标全部挤出可视区（只剩比较蜡烛）✗
        if (this.replaying) {
            const clipped = this._clipReplayCompare(info);
            this.replayCompareBars.set(cell, clipped);
            const display = this._compareDisplayPayload(cell, info, clipped);
            if (same && holder.update(display)) {
                this._renderLegendRows(cell);
                return;
            }
            holder.attach(this.cells[cell], display);
            this._syncCompareButton();
            this._renderLegendRows(cell);
            holder.refreshLeftScale?.();
            this._scheduleLegendOffset();
            this.toast(`比较商品：${info.symbol}`);
            return;
        }
        const display = this._compareDisplayPayload(cell, info);
        if (same && holder.update(display)) {
            // 实时 compare_kline：只刷新数据 / 标签，不重建左轴 / 不 toast ✓
            this._renderLegendRows(cell);
            return;
        }
        holder.attach(this.cells[cell], display);
        this._syncCompareButton();
        this._renderLegendRows(cell);       // 指标标签最后一行显示比较商品 ✓
        holder.refreshLeftScale?.();
        this._scheduleLegendOffset();
        this.toast(`比较商品：${info.symbol}`);
    }



    openSymbolSearch(target: 'chart' | 'trade' = 'chart'): void {
        this.searchFor = target;
        if (!this.symbolSearch) {
            // ★ 和 miniqt「商品代码搜索」一样：**全市场**（期货 / 股票 / 期权…）
            //   不再受报价页当前类型 / 交易所限制 ✓
            this.symbolSearch = new SymbolSearch({
                placeholder: '商品代码、名称（全市场：rb / 600000 / 00700 / AAPL）',
                markets: this.searchMarkets,
                market: this.searchMarket,
                remote: true,          // 合约太多 → 由后端搜 ✓
                display: this.symbolSearchDisplay,
                theme: this._themeName(),
            });
            this.symbolSearch.onQueryCallback = (text: string) => {
                this.options.onCommand?.('symbol_search', {
                    text, market: this.searchMarket,
                });
            };
            this.symbolSearch.onMarketCallback = (market: string) => {
                this.searchMarket = market || '';
                this.options.onCommand?.('symbol_search', {
                    text: this.symbolSearch?.element
                        ? (this.symbolSearch as unknown as {
                            input?: HTMLInputElement }).input?.value || ''
                        : '',
                    market: this.searchMarket,
                });
            };
            this.symbolSearch.onCloseCallback = () => {
                if (this.comparePicking) this.comparePicking = '';
            };
            this.symbolSearch.onPickCallback = (item: SearchItem) => {
                if (!item.symbol) return;
                if (this.comparePicking) {
                    const switching = this.comparePicking === 'switch';
                    this.comparePicking = '';
                    this._chooseCompareMode(item, switching);
                    return;
                }
                if (this.searchFor === 'trade') {
                    // ★ 只换**交易标的**（图上合约不变 ✓）
                    this.setTradeSymbol(item.symbol);
                    return;
                }
                // ★ A1：锁定格不接收外部打开 → 路由到最近活跃未锁格 ✓
                const cell = this.routeOpenCell(this.activeCell);
                if (cell < 0) {
                    this.toast('当前布局所有格都已锁定，请先解锁');
                    return;
                }
                const current = this.cellSymbols[cell] || this.options.symbol;
                if (item.symbol === current) return;
                this.focusCell(cell);
                this._switchSymbolCell(cell, item.symbol, item.name || '');
            };
        }
        this.symbolSearch.setTheme(
            this._themeName());
        this.symbolSearch.setMarkets(this.searchMarkets, this.searchMarket);
        this.symbolSearch.setPlaceholder(
            this.comparePicking === 'switch'
                ? '切换比较商品（不能选择当前图表合约或当前比较合约）'
                : this.comparePicking === 'add'
                    ? '添加比较商品（不能选择当前图表合约自身）'
                    : '商品代码、名称（全市场：rb / 600000 / 00700 / AAPL）');
        // ★ 打开搜索框不预填当前合约；空白 = 无搜索条件，显示当前类型合约 ✓
        this.symbolSearch.open('');
    }

    /** 交易面板切换标的（锁定 → 忽略；也会同步到后端 `focus_chart` ✓） */
    setTradeSymbol(symbol: string): void {
        if (!symbol || this.tradeLocked) return;
        if (symbol === this.tradeSymbol) return;
        this.tradeSymbol = symbol;
        this.ticket?.setSymbol(symbol);
        this.ticket?.setInfo(`交易标的 → ${symbol}`);
        // ★ 多布局点第 2/3 格时，价格框必须换成**那个合约**的最新价
        //   （以前只换标题、价格还是上一个合约的 → 用户实测 ✗）
        const price = this._priceOfSymbol(symbol);
        if (price !== null) {
            (this.ticket as unknown as {
                resetPrice?: (value: number | null) => void;
            })?.resetPrice?.(price);
        }
        // ★ 点第 2 格时立刻套用**那一格**已知持仓（不用等下一拍，
        //   否则会短暂显示上一个合约的「空仓 3 手」✗ 用户 2026-11-08）
        const cell = this.cellSymbols.indexOf(symbol);
        const known = cell >= 0 ? this.lastPositions.get(cell) : undefined;
        if (known) {
            this.ticket?.setPosition(
                Number((known as { long?: { volume?: number } }).long
                    ?.volume || 0),
                Number((known as { short?: { volume?: number } }).short
                    ?.volume || 0));
        }
        this.book.setSymbol(symbol);
        // ★ 二级报价面板也要跟着**鼠标最后点击的那一格**走（用户实测 2026-11-03 ✗）
        //   以前只换标题 / `_book_focus` 也没记 → 数据一直是格 1 合约的
        this.options.onCommand?.('focus_chart', {
            symbol, page: this.options.pageId || '',
        });
    }

    /** 某个合约的最新价（多格布局：取那一格的最后一根 K 线收盘 ✓） */
    private _priceOfSymbol(symbol: string): number | null {
        const index = this.cellSymbols.indexOf(symbol);
        if (index >= 0) {
            const bars = this.cellBars[index] || [];
            const tail = bars[bars.length - 1];
            const value = tail ? Number(tail.close) : NaN;
            if (Number.isFinite(value) && value > 0) return value;
        }
        if (!this.tradeSymbol || symbol === this.options.symbol) {
            return this._lastPriceValue();
        }
        return null;
    }

    /** 后端返回的搜索结果（全市场索引 ✓） */
    setSearchResults(items: Array<Record<string, unknown>>,
                     markets?: Array<{ key: string; label: string }>,
                     market = '', total = 0,
                     loading = false): void {
        if (markets && markets.length) {
            this.searchMarkets = markets;
            this.symbolSearch?.setMarkets(markets, market || this.searchMarket);
        }
        let rows = items;
        if (this.comparePicking) {
            const cell = Math.max(0, Math.min(
                this.comparePickCell, Math.max(0, this.cells.length - 1)));
            const currentCompare = this.comparePicking === 'switch'
                ? String(this.compareInfo[cell]?.symbol || '') : '';
            rows = filterCompareCandidates(
                rows, this._compareMainSymbol(cell), currentCompare,
                this.comparePicking === 'switch');
        }
        this.symbolSearch?.setResults(rows as never);
        this.symbolSearch?.setHint(
            loading
                ? '正在建立全市场索引…（先搜缓存里的合约）'
                : (total ? `全市场 ${total} 个合约 · ↑↓ 选择 · Enter 打开`
                    : '↑↓ 选择 · Enter 打开 · Esc 关闭'));
    }

    /** 索引建好（后端 `symbol_index` 补丁）→ 只更新 chips / 提示 ✓ */
    setSearchMarkets(markets?: Array<{ key: string; label: string }>,
                     total = 0): void {
        if (markets && markets.length) this.searchMarkets = markets;
        this.symbolSearch?.setMarkets(this.searchMarkets, this.searchMarket);
        if (total) {
            this.symbolSearch?.setHint(
                `全市场 ${total} 个合约 · ↑↓ 选择 · Enter 打开`);
        }
        // 索引刚建好：搜索框还开着（含空输入）→ 用当前关键字重查，显示合约列表 ✓
        if (this.symbolSearch?.visible) this.symbolSearch.refresh();
    }

    /** 切换合约前：把上一个合约的**所有图元 / 缓存**清干净 ✓
     *
     * 只 resetIndicators 不够：持仓线 / 预警线 / 挂单线 / 旧 K 线 / 旧价格线
     * 都会留到新合约上（用户实测：ag 切换后旧价位还有一条虚线 ✗）。
     */
    resetForSymbol(): void {
        // ★ 用户 2026-12-24：切合约**保持可视范围** —— 先把当前每格的可视根数
        //   记进 `cellVisibleBars`（下面马上把 bars 清空），新合约数据到位时
        //   `_applyPendingVisibleBars()` 会按同样的根数还原 ✓
        //   （以前新数据 replace 全量 → needsFit → fitContent = 初始范围 ✗）
        this._rememberVisibleBars();
        // 切合约时键盘精灵可能还开着 → 旧输入框 / 遮罩必须一起清掉 ✓
        this.closeSprite();
        // 旧回放时钟 / 旧回放数据必须停掉，否则它会继续把旧 K 线写回来 ✗
        if (this.replaying || this.replay?.active) {
            this.exitReplay();
        }
        // 旧 K 线的蜡烛 / 成交量 / 最后价格线全部清空；等后端新补丁
        this.bars = [];
        for (let index = 0; index < this.cellBars.length; index += 1) {
            this.cellBars[index] = [];
            this.cellItems[index] = [];
            this.cellStrategy[index] = '';
        }
        for (let index = 0; index < this.cells.length; index += 1) {
            const handler = this.cells[index] as unknown as {
                series?: { setData?: Function };
                volumeSeries?: { setData?: Function };
                chart?: { panes?: () => Array<{ getHTMLElement?: Function }> };
            };
            try { handler.series?.setData?.([]); } catch { /* ignore */ }
            try { handler.volumeSeries?.setData?.([]); } catch { /* ignore */ }
        }
        this._clearAlertLines();
        this.alertItems = [];
        this.alertDialog?.setItems([]);
        this._clearOrderLines();
        this.orderItemsByCell.clear();
        this.hidePositionLine();
        this.lastPositions.clear();
        // ★ v1.3.7-111：显式把「挂单 / 预警」在**每一格**上都清一遍 ——
        //   以前只按 `cell=-1`（= 已记录过的格）清，没记过线的格会漏 ✗
        this.clearAllLines();
        this.ticketVisible.forEach((_, index) => this.tickets[index]?.setNet(0));
        this.ticket?.setNet(0);
        this.setPosition({});
        this.legendItems = [];
        this._renderLegendRows(0);
        // 线 / 面积 / 基准 / 柱这些“非蜡烛”序列也要清空（typedSeries）
        try { this._setSeriesData(); } catch { /* ignore */ }
        try {
            const box = (this.handler as unknown as {
                toolBox?: { clearDrawings?: Function } } | null)?.toolBox;
            box?.clearDrawings?.();
        } catch { /* ignore */ }
    }

    /** 切换合约（后端 `switch_symbol` 补丁 → 这里只改标题 ✓） */
    /** 只刷新工具栏商品搜索按钮（不改变 tab 的主合约 ✓） */
    private _setSymbolButton(symbol: string, name = ''): void {
        if (!this.symbolButton) return;
        const resolved = name || this.options.nameOf?.(symbol)
            || (symbol === this.options.symbol ? this.options.name : '')
            || (symbol.split('.').pop() || symbol);
        const text = this.symbolSearchDisplay === 'name'
            ? (resolved || symbol) : symbol;
        this.symbolButton.textContent = `${text} 🔍`;
    }

    /** 页签 id（`chart:SHFE.ad2612` / `…~2`）—— 后端按页存策略 / 布局 ✓ */
    get pageId(): string {
        return String((this.options as { pageId?: string }).pageId || '');
    }

    /**
     * 设置页签 id（**以页签表里的 id 为准**）
     *
     * ⚠ 空白页（`chart:blank:…`）选了合约之后，页签 id 由 `_uniqueChartId()`
     * 算成 `chart:SHFE.ad2612~2`；但 `setSymbol()` 自己拼的是
     * `chart:SHFE.ad2612`（没有 `~2`）→ **和第一页撞号** → 后端按页存的策略 /
     * 布局全落到第一页，新页看起来"继承了策略 + 布局"（用户 2026-11-20 实测 ✗）。
     * 所以换合约 / 重命名之后，由调用方用**真正的页签 id** 覆盖一次 ✓
     */
    setPageId(id: string): void {
        const text = String(id || '');
        if (!text) return;
        this.options.pageId = text;
        if (this.dock) this.dock.pageId = text;
    }

    setSymbol(symbol: string, name = ''): void {
        // ★ v1.3.7-111：换合约的**兜底清理**（`resetForSymbol` 之外还有
        //   `desk_switch_symbol` / 外部脚本等路径）→ 旧价位的线一律撤掉 ✓
        if (symbol && this.options.symbol && symbol !== this.options.symbol) {
            this.clearAllLines();
        }
        const previousPageId = String(this.options.pageId || '');
        this.options.symbol = symbol;
        this.options.name = name;
        // ★ 换合约 = 换页签 id（`chart:旧` → `chart:新`）：不跟着改的话
        //   账户 / 买卖盘等**按页路由**的命令还发给旧页 → 切账户写进一个
        //   已不存在的页，下一秒就被旧值顶回（用户实测 2026-11-18：
        //   「初始化时能自由切换，换合约后就不行」✗）
        if (symbol && /^chart:/.test(previousPageId)) {
            // ★ 保留 `~N` 后缀：同合约多页换合约后仍要**唯一**，
            //   否则两页的 pageId 撞在一起 → 账户 / 策略补丁又串页 ✗
            const seq = /~\d+$/.exec(previousPageId);
            this.options.pageId = `chart:${symbol}${seq ? seq[0] : ''}`;
            if (this.dock) this.dock.pageId = this.options.pageId;
        }
        this.activeCell = 0;
        // ★ 单图换标的：第 1 格的合约也要跟着改（否则 `cellSymbols[0]` 还是
        //   旧合约 → 账户补丁的品种校验会把新标的的账户数据挡掉 ✗）
        if (this.cells.length <= 1) {
            this.cellSymbols[0] = symbol;
            this.cellNames[0] = name || this.options.nameOf?.(symbol) || '';
        }
        this._setSymbolButton(symbol, name);
        this.book.setSymbol(symbol);
        this.sideRail?.setCurrent?.(symbol, name);
        this._syncAdjustmentAvailability?.();
        this._refreshWatermarks();
    }

    /** 布局多图：后端 `{type:'layout'}` 补丁 → 网格 + 每格合约 ✓ */
    applyLayout(payload: {
        cols?: number; rows?: number; symbols?: string[];
        names?: string[];
        count?: number; key?: string; cycle?: number; cycles?: number[];
        /** 自定义布局：每格 `[col, row, colSpan, rowSpan]`（策略里 `desk_layout` 给的 ✓） */
        cells?: Array<[number, number, number, number]>;
        /** 流式布局的**逻辑列数**（`cols` 是物理轨道数时用它 ✓） */
        flowCols?: number;
        /** 布局里每格保存的图表设置（per-cell settings）✓ */
        cellSettings?: unknown[];
        /** 布局里每格保存的**可视 K 线根数**（0 = 不指定 ✓） */
        visibleBars?: number[];
        /** A1：每格锁定状态 ✓ */
        cellLocked?: boolean[];
    }): void {
        const symbols = (payload.symbols || []).map(String);
        // ★ `count` = 策略需要的合约数（2 → 左右两图 / 3 → 横排三图）。
        //   以前只改 `this.layout` 但没改 `this.spec` → `_buildCells()`
        //   仍按旧布局（单图）建格，导致第二格根本不存在 ✗
        const count = Math.max(1, Number(payload.count)
            || symbols.length || (Number(payload.cols) || 1)
                * (Number(payload.rows) || 1));
        // ★ `payload.key` 可能是**用户保存的布局 key**（如「布局1」），
        //   不是 `single/h2/h3/grid4` 预设 → 不能直接 `layoutSpecByKey`
        //   （它找不到会回退 single，导致 2 格布局只显示 1 张图 ✗）。
        // ★ 策略自定义布局：直接给每格位置（key 不在预设里也不会回退 ✗）
        const custom = Array.isArray(payload.cells) && payload.cells.length
            ? {
                key: String(payload.key || 'custom'),
                label: '自定义',
                cols: Math.max(1, Number(payload.cols) || 1),
                rows: Math.max(1, Number(payload.rows) || 1),
                cells: payload.cells,
                flowCols: Number(payload.flowCols) || undefined,
            } as DeskLayoutSpec
            : undefined;
        const preset = custom || (payload.key
            ? DESK_LAYOUTS.find((item) => item.key === String(payload.key))
            : undefined);
        const spec = preset || (payload.count !== undefined
            ? layoutSpecForCount(count)
            : layoutSpecOf(Number(payload.cols) || 1,
                           Number(payload.rows) || 1));
        this.spec = spec;
        const cols = Math.max(1, spec.cols);
        const rows = Math.max(1, spec.rows);
        // ★ 旧 K 线只在**合约没变**时保留；换了合约必须丢掉，否则新图上会
        //   残留旧合约的蜡烛，直到后端下一次推送才消失（用户实测 2026-11-16
        //   「加载布局时加载前的合约还在图上」✗）。
        const beforeSymbols = this.cellSymbols.slice();
        const keepBars = this.cellBars.map((bars) => bars.slice());
        this.layout = { cols, rows };
        this._buildCells();
        symbols.forEach((symbol, index) => {
            if (index < this.cellSymbols.length) {
                this.cellSymbols[index] = symbol;
                this.cellNames[index] = (payload.names || [])[index] || '';
            }
        });
        if (Array.isArray(payload.cellLocked)) {
            payload.cellLocked.forEach((value, index) => {
                this.setCellLock?.(value === true, index, { silent: true });
            });
        } else {
            this._syncCellLocksDom?.();
        }
        this.activeCell = 0;
        this._setSymbolButton(this.cellSymbols[0] || this.options.symbol,
            this.cellNames[0] || '');
        this._buildLegend();          // 标题用新的合约 ✓
        // ★ 每格图例标题按新合约重画（`#1 DCE.pp2701`）✓
        this.cellSymbols.forEach((_symbol, index) => {
            this._refreshCellTitle(index);
        });
        keepBars.forEach((bars, index) => {
            if (index >= this.cellBars.length || !bars.length) return;
            // 合约变了 → 旧合约的 K 线直接丢（等后端推新的 ✓）
            if ((beforeSymbols[index] || '') !== (this.cellSymbols[index] || '')) {
                return;
            }
            this.cellBars[index] = bars;
        });
        // 换了合约的格：**立刻**把图表清空（不等后端下一拍）
        this.cellSymbols.forEach((symbol, index) => {
            if ((beforeSymbols[index] || '') === (symbol || '')) return;
            this.cellBars[index] = [];
            this._applyCellBars(index);
            this.hidePositionLine(index);
            this.lastPositions.delete(index);
        });
        // ★ 页面级 `bars` 跟着第 1 格（以前留的是上一个合约的 K 线 →
        //   `_fitIfNeeded` / 重绘会拿旧合约的数据 ✗）
        this.bars = (this.cellBars[0] || []).slice();
        if (Array.isArray(payload.cellSettings)) {
            this.restoreCellSettings(payload.cellSettings,
                payload.cellSettings.map(() => true));
        }
        this._applyChartType();
        this.resize();
        // ★ 布局补丁可能带每格周期（`layout{cycles}`）→ 采纳 ✓
        if (payload.cycle && Number(payload.cycle) > 0) {
            this.adoptCellCycle(0, Number(payload.cycle));
        }
        (payload.cycles || []).forEach((value, index) => {
            const parsed = Number(value);
            if (Number.isFinite(parsed) && parsed > 0) {
                this.cellCycles[index] = parsed;
                this.adoptCellCycle(index, parsed);
            }
        });
        this._refreshDrawings();
        // ★ 水印必须重画：单图的「铝合金」大字水印是挂在整页 host 上的，
        //   换成 8 格网格时它不会被删 → 整个布局上还写着上一个合约
        //   （用户 2026-12-17：加载布局后格 1 还是铝合金 ✗）。
        //   `_refreshWatermarks()` 会清掉 host 水印、再给每格画自己的 ✓
        this._refreshWatermarks();
        // ★ 布局里保存的「可视 K 线根数」→ 数据到位就恢复（按根数，不按时间 ✓）
        if (Array.isArray(payload.visibleBars)) {
            this.restoreVisibleBars(payload.visibleBars);
        }
        this._historyCommitSoon();
    }

    /** 第 N 格的 K 线（后端 `{type:'kline', cell:n}` ✓） */
    setCellBars(index: number, bars: ChartBar[], replace = true,
                 cycle?: number): void {
        if (bars && bars.length) this._chartDataArrived?.(bars.length);
        const cell = Math.max(0, Math.min(Number(index) || 0,
                                         this.cells.length - 1));
        // ★ 后端连每格周期一起发下来 → 记住它（切格时按钮跟着变 ✓）
        if (cycle !== undefined) this.adoptCellCycle(cell, Number(cycle));
        if (cell === 0) {
            this.setBars(bars, replace);
            return;
        }
        // ★ v1.3.7-114：增量**必须按时间去重** —— 以前是直接 `concat`，
        //   后端每秒推「上一根 + 最后一根」→ 每条时间戳都重复一遍，
        //   `cellBars` 每秒多 2 项、`setData` 又要求时间升序 →
        //   第 2..N 格越跑越慢 / 蜡烛画错（用户实测：右格 K 线明显跟不上 ✗）。
        //   和第 1 格用同一套 `mergeBars`（同时间覆盖、新时间追加 ✓）
        if (replace && this.barLimit && bars.length === this.barLimit + 1) {
            bars = bars.slice(-this.barLimit);
        }
        this.cellBars[cell] = replace ? bars.slice()
            : mergeBars(this.cellBars[cell] || [], bars);
        if (replace) this.barLimit = Math.max(this.barLimit,
            this.cellBars[cell].length);
        else if (cell === 0 && this.barLimit
                 && this.cellBars[cell].length > this.barLimit) {
            this.cellBars[cell] = this.cellBars[cell].slice(-this.barLimit);
        }
        this._applyCellBars(cell, replace ? null : bars);
        // ★ 这一格全量换了 → 画线按时间重新对齐（重开图表时起点才准 ✓）
        if (replace) this._repositionDrawings();
        // ★ 布局 / 工作区恢复了「可视根数」→ 这一格数据到了就应用一次 ✓
        if (replace) this._applyPendingVisibleBars(cell);
        const list = this.cellBars[cell] || [];
        const tail = list[list.length - 1];
        this._updateLegend(tail, cell);
        // ★ 这一格的 K 线变了 → 持仓色块 / 挂单色块重新贴高度（每格各自量 ✓）
        this._placePositionBadge();
        this._stackLineBadges();
        // ★ 这一格正是**交易标的** → 价格框跟着它的最新价（用户手填过不动 ✓）
        if (tail && this.cellSymbols[cell] === this.tradeSymbol) {
            const close = Number(tail.close);
            if (Number.isFinite(close) && close > 0) {
                this.ticket?.setPrice(close);
            }
        }
    }

    /**
     * 把第 N 格的 K 线写进它自己的序列。
     *
     * `tail` = 本次增量收到的几根（null / 全量时走 `setData`）。
     * ★ v1.3.7-114：以前**每次都整表 setData**（O(n)），多布局 + 多格同时跑时
     *   右格明显卡顿；现在增量只 `update()` 尾部几根（和格 1 的快路径一致 ✓）。
     */
    private _applyCellBars(index: number, tail: ChartBar[] | null = null): void {
        const handler = this.cells[index];
        if (!handler) return;
        const data = this.cellBars[index] || [];
        // ★ 时间轴压缩：这一格的轴先跟着 K 线重建（增量 / 整表两条路都要 ✓）
        this._refreshTimeAxis(index);
        this._syncOverlayTimeMaps(index);
        if (!this._brickKindActive?.()
                && tail && tail.length && tail.length <= 3) {
            const series = handler.series as unknown as {
                update?: (bar: unknown) => void };
            const volume = (handler as unknown as {
                volumeSeries?: { update?: (row: unknown) => void } })
                .volumeSeries;
            if (typeof series.update === 'function') {
                try {
                    // ★ 时间轴压缩：增量时间也要用**画布时间** ✓
                    const axis = this._gapAxis(index);
                    const first = Math.max(0, data.length - tail.length);
                    for (let k = 0; k < tail.length; k += 1) {
                        const bar = tail[k];
                        const when = axis ? axis.virtualAt(first + k)
                            : Number(bar.time);
                        series.update({
                            time: when as never,
                            open: bar.open, high: bar.high,
                            low: bar.low, close: bar.close,
                        });
                        volume?.update?.({
                            time: when as never,
                            value: bar.volume ?? 0,
                            color: bar.close >= bar.open
                                ? 'rgba(239,83,80,0.5)'
                                : 'rgba(38,166,154,0.5)',
                        });
                    }
                    this._setSeriesData();
                    this.appliedCellArrays[index] = data;
                    return;
                } catch {
                    /* 时间倒序等异常 → 落到下面的整表重建 ✓ */
                }
            }
        }
        // ★ 时间轴压缩：整表也用**画布时间** ✓
        const candles = this._candlesFor(index, data);
        const volumes = this._volumesFor(index, data);
        // ★ 把 K 线交给该格图层（VP 横条要贴"可视最后一根"✓）
        try {
            (this.layers[index] as unknown as {
                setBars?: (rows: Array<{ time: number }>) => void;
            })?.setBars?.(data);
        } catch { /* ignore */ }
        const series = handler.series as unknown as { setData: Function };
        const volume = (handler as unknown as {
            volumeSeries?: { setData: Function } }).volumeSeries;
        series.setData(candles as never);
        volume?.setData(volumes as never);
        this.appliedCellArrays[index] = data;
        this._setSeriesData();
        // ★ 这一格**整表重建**（增量走不通 / 换合约 / 换窗口）→
        //   画线要按时间重新对齐，否则 bar 序号一变就画到别的日期上 ✗
        this._repositionDrawings();
    }

    // ------------------------------------------------------------- 回放
    // ------------------------------------------------------------- 回放
    /** 「回放」按钮：没在回放 → 进入；在回放 → 回到实时 ✓ */
    toggleReplay(): void {
        if (this.replaying) {
            this.exitReplay();
            return;
        }
        this.startReplay();
    }

    /**
     * 请求一段回放（后端算好整段数据交给前端逐根播 ✓）
     *
     * `seek` = 从哪开始（0.3 = 30%，miniqt 同款）；`cycle` / `symbol` 用来
     * 「选择K线时段 / 更换周期」后重新回放 ✓
     */
    startReplay(options: {
        seek?: number; cycle?: number; symbol?: string; count?: number;
    } = {}): void {
        this.replayViewLengths = [];
        this.replayFollow = [];
        this.replayApplied = [];
        this.replayDriver = 0;      // 新一段回放 → 重新摆窗口 ✓
        this.replaySeek = options.seek !== undefined
            ? options.seek : this.replaySeek;
        if (options.cycle) this.replayCycle = options.cycle;
        this.options.onCommand?.('replay', {
            symbol: options.symbol || this.options.symbol,
            cycle: this.replayCycle || this.cycle,
            count: options.count || this.replayCount,
            seek: this.replaySeek,
            speed: this.replaySpeed,
            page: this.pageId,
        });
    }

    /** 进入回放（后端 `{type:'replay'}`；带 `indicators` 就一起回放 ✓） */
    setReplay(payload: {
        bars?: ReplayBar[]; speed?: number; seek?: number;
        indicators?: IndicatorLine[]; symbol?: string;
        cells?: Array<{ cell?: number; bars?: ReplayBar[];
                        indicators?: IndicatorLine[]; symbol?: string }>;
    }): void {
        const bars = payload.bars || [];
        if (!bars.length) return;
        // 新一轮回放（非 seek / 改周期重放）→ 先存每格实时 K 线 / 指标 ✓
        if (!this.replaying && !this.replay?.active) {
            this.replaySavedBars = this.cellBars.map((list) => (list || []).slice());
            this.replaySavedItems = this.cellItems.map((list) => (list || []).slice());
            this.replaySavedStrategy = this.cellStrategy.slice();
        }
        this.restoringReplay = false;
        this.replayIndicators = payload.indicators || [];
        this.replayMainBars = bars.slice();
        this.replaySymbol = String(payload.symbol || this.options.symbol);
        // ★ 多图回放：每格自己的 bars / 指标（后端已对齐长度 ✓）
        this.replayCells = (payload.cells || []).map((item, index) => ({
            cell: Number(item.cell ?? index),
            bars: item.bars || [],
            indicators: item.indicators || [],
        }));
        if (!this.replay) {
            this.replay = new Replay({
                onBars: (visible, finished) => {
                    if (this.restoringReplay) return;
                    // 只有引擎真的装着数据才算「回放中」——否则 `stop()`
                    // 的那次空回调会把「已退出」又翻回「回放中」✗
                    this.replaying = !!this.replay?.active;
                    // ★ `stop()` / `load()` 里的空回调：不碰图表，也不消耗 reset ✓
                    if (!visible.length) return;
                    const step = visible.length;
                    this.cellBars[0] = visible.slice();
                    this.bars = visible.slice();
                    // 其它格跟着同一个「步数」走（各播各的合约 ✓）
                    for (let index = 1; index < this.cells.length; index += 1) {
                        const cell = this.replayCells[index];
                        this.cellBars[index] = cell
                            ? cell.bars.slice(0, step) : [];
                    }
                    // ★ 回放是直接改 `cellBars`（不走 `setBars`，否则被
                    //   `replaying` 拦掉）—— 以前只 `_setSeriesData()` 刷
                    //   指标型序列，**蜡烛图从来不动**，所以“回放不会按
                    //   初始比例截取 K 线”（用户实测 ✗）。
                    for (let index = 0; index < this.cells.length; index += 1) {
                        this._applyCellBars(index);
                    }
                    this._applyChartType();
                    this._applyReplayIndicators();
                    this._applyReplayCompares(visible.length);
                    // ★ 表格（`tablestyle`）也要跟着回放走：
                    //   按**当前回放最后一根**的行号重算（不能用鼠标那个 ✓）
                    this._syncTableIndex(Math.max(0, visible.length - 1));
                    this._syncReplayViewport(visible.length, false);
                    // ★ 回放价 → 后端本地模拟账户（成交 / 盈亏按回放价 ✓）
                    const tailBar = visible[visible.length - 1];
                    this.ticket?.setPrice(
                        tailBar ? Number(tailBar.close) : null);
                    if (tailBar && Number(tailBar.close) > 0) {
                        this.options.onCommand?.('replay_price', {
                            symbol: this.options.symbol,
                            price: Number(tailBar.close),
                            time: tailBar.time,
                        });
                    }
                    if (finished) {
                        if (this.replayLabel) {
                            this.replayLabel.textContent =
                                `回放结束（${visible.length} 根）`;
                        }
                        this.toast('回放结束，已切回实时');
                        this.options.onCommand?.('replay_exit', {
                            symbol: this.options.symbol,
                            page: this.pageId,
                        });
                    }
                },
                onState: (state) => this._syncReplayBar(state),
            });
            this._ensureReplayBar();
        }
        this.replaying = true;
        this.replayViewLengths = [];
        this.replayFollow = [];
        this.replayApplied = [];
        this.replayDriver = 0;
        this.needsFit = false;            // 回放自己摆窗口，别再 fit ✗
        this._saveViewRanges();           // ★ 记住进回放前的可视范围 ✓
        this._ensureDockTicket(true);         // ★ 交易账户换成「本地模拟交易」✓
        this.ticket?.setPosition(0, 0);
        if (this.lastAccountPayload
                && (String(this.lastAccountPayload.kind || '') === 'replay'
                    || (this.lastAccountPayload as unknown as {
                        replay?: boolean }).replay === true)) {
            this._syncReplayTicketPosition(this.lastAccountPayload);
        }
        this.replaySpeed = Number(payload.speed) || this.replaySpeed || 5;
        // ★ 后端回传的 seek 优先（`选择时间段` / 「从 60% 开始」要生效 ✓）
        if (Number.isFinite(Number(payload.seek))) {
            this.replaySeek = Number(payload.seek);
        }
        this.replay.load(bars, this.replaySpeed, this.replaySeek);
        this.replay.start();
        this._syncReplayButton();
    }

    /**
     * 回放工具条（底部，**复刻 miniqt** ✓）
     *
     * 从左到右：``[选择K线时段 ▾] [▶ 播放] [↦ 前进] [1x ▾] [1分 ▾] … [rewind 实时]``
     *
     * * 选择K线时段 → 二级菜单「选择时间段（10%–90%）」；
     * * 播放 / 暂停、前进一根、速度（0.5x/1x/2x/4x）、更换周期；
     * * 最后的 rewind 图标 = 跳转到实时图表（退出回放）✓
     */
    private _ensureReplayBar(): void {
        if (this.replayBar) return;
        const bar = document.createElement('div');
        bar.className = 'desk-replay-bar';

        // ① 选择K线时段 ▾（**只管时段** ✓）
        //
        // ★ 以前是「选择K线 → 选择合约 / 选择时间段」，但回放本来就是针对
        //   **当前布局**（每格合约固定），选合约那一项点了也没用（用户实测
        //   2026-11-17 ✗）→ 删掉合约，按钮改名「选择K线时段」，
        //   「选择时间段」子菜单原样保留 ✓
        const select = document.createElement('button');
        select.className = 'desk-tool desk-tool-arrow';
        select.title = '选择K线时段（回放从哪一段开始）';
        const selectLabel = document.createElement('span');
        selectLabel.className = 'desk-tool-label';
        selectLabel.textContent = '选择K线时段';
        const selectCaret = document.createElement('span');
        selectCaret.className = 'desk-tool-caret';
        selectCaret.textContent = '▾';
        select.append(selectLabel, selectCaret);
        select.addEventListener('click', () => {
            showMenuBelow(select, [
                {
                    label: '选择时间段',
                    submenu: REPLAY_SEEKS.map((fraction) => ({
                        label: `从 ${Math.round(fraction * 100)}% 处开始`,
                        run: () => this.startReplay({ seek: fraction }),
                    })),
                },
            ]);
        });

        // ② 播放 / 暂停
        const play = document.createElement('button');
        // 和右上「退出回放（rewind）」按钮同款：`desk-tool-replay` 负责描边/高亮 ✓
        play.className = 'desk-tool desk-tool-replay desk-replay-play';
        play.innerHTML = ICON_PLAY;
        play.title = '播放 / 暂停';
        play.addEventListener('click', () => {
            if (this.replay?.isPlaying) this.replay.pause();
            else this.replay?.start();
        });
        this.replayPlayButton = play;

        // ③ 前进一根
        const step = document.createElement('button');
        step.className = 'desk-tool';
        step.innerHTML = ICON_STEP;
        step.title = '前进一根';
        step.addEventListener('click', () => this.replay?.step());

        // ④ 速度 ▾
        const speed = document.createElement('button');
        speed.className = 'desk-tool desk-tool-arrow';
        speed.title = '回放速度';
        const speedLabel = document.createElement('span');
        speedLabel.className = 'desk-tool-label';
        speedLabel.textContent = this._speedText(this.replaySpeed);
        const speedCaret = document.createElement('span');
        speedCaret.className = 'desk-tool-caret';
        speedCaret.textContent = '▾';
        speed.append(speedLabel, speedCaret);
        speed.addEventListener('click', () => {
            showMenuBelow(speed, REPLAY_SPEEDS.map(([label, perSecond]) => ({
                label,
                run: () => {
                    this.replaySpeed = perSecond;
                    speedLabel.textContent = label;
                    this.replay?.setSpeed(perSecond);
                },
            })));
        });

        // ⑤ 更换周期 ▾（换完重新从 30% 开始 ✓）
        const cycle = document.createElement('button');
        cycle.className = 'desk-tool desk-tool-arrow';
        cycle.title = '更换周期';
        const cycleLabel = document.createElement('span');
        cycleLabel.className = 'desk-tool-label';
        cycleLabel.textContent = this._cycleText(this.replayCycle || this.cycle);
        const cycleCaret = document.createElement('span');
        cycleCaret.className = 'desk-tool-caret';
        cycleCaret.textContent = '▾';
        cycle.append(cycleLabel, cycleCaret);
        cycle.addEventListener('click', () => {
            const current = this.replayCycle || this.cycle;
            const apply = (value: number) => {
                this.replayCycle = value;
                cycleLabel.textContent = this._cycleText(value);
                this.startReplay({ cycle: value, seek: 0.3 });
            };
            const options = replayCycleOptions(
                this.cycle, current, REPLAY_CYCLES);
            const items: MenuItem[] = [
                {
                    label: '＋ 自定义周期…',
                    run: () => this._promptReplayCycle(apply),
                },
            ];
            // ★ 天勤支持日线以内任意秒（例如 120 秒 / 17 秒）：当前图表 /
            //   当前回放自定义周期不在固定档位里时也放进菜单 ✓
            for (const item of options) {
                items.push({
                    label: `${item.label}${item.checked ? '  ✓' : ''}`,
                    run: () => apply(item.cycle),
                });
            }
            showMenuBelow(cycle, items);
        });
        this.replayCycleLabel = cycleLabel;

        // ⑥ 进度文字
        this.replayLabel = document.createElement('span');
        this.replayLabel.className = 'desk-muted';
        this.replayLabel.textContent = '回放中…';

        // ⑦ 跳转到实时图表（rewind 图标 ✓）
        const exit = document.createElement('button');
        exit.className = 'desk-tool desk-tool-replay on';
        exit.title = '跳转到实时图表（退出回放）';
        exit.innerHTML = REWIND_SVG;
        exit.addEventListener('click', () => this.exitReplay());

        bar.append(select, play, step, speed, cycle, this.replayLabel, exit);
        this.element.insertBefore(bar, this.dock.element);
        this.replayBar = bar;
    }

    /** 速度数值 → 显示文字（`5` → `1x` ✓） */
    private _speedText(perSecond: number): string {
        const found = REPLAY_SPEEDS.find(([, value]) => value === perSecond);
        return found ? found[0] : '1x';
    }

    /** 回放按钮的选中态（回放中高亮 ✓） */
    private _syncReplayButton(): void {
        this.playButton?.classList.toggle('on', this.replaying);
        if (this.playButton) {
            this.playButton.title = this.replaying
                ? '回到实时（再点一次）' : '回放：逐根播放历史 K 线';
        }
    }

    private _syncReplayBar(state: { playing: boolean; index: number; total: number }): void {
        if (!this.replayBar) return;
        this.replayBar.classList.toggle('on', this.replaying);
        if (this.replayPlayButton) {
            this.replayPlayButton.innerHTML = state.playing
                ? ICON_PAUSE : ICON_PLAY;
            this.replayPlayButton.classList.toggle('on', state.playing);
        }
        if (this.replayLabel) {
            const percent = state.total
                ? Math.round((state.index / state.total) * 100) : 0;
            this.replayLabel.textContent = `${state.playing ? '回放中' : '已暂停'}`
                + ` · ${state.index}/${state.total}（${percent}%）`;
        }
        this._syncReplayButton();
    }

    get isReplaying(): boolean {
        return this.replaying;
    }

    /** 回放指标：只画到「当前可见最后一根」为止（和 K 线同步 ✓） */
    /**
     * 回放视窗：首次 / seek 时把可见范围**收到当前切片长度**，之后播放
     * 每加一根只滚动到最新（不重新缩放，否则会越播越小 ✗）。
     */
    /**
     * 回放时的视窗：**可视根数不变、最新 K 线到右边的距离也不变** ✓
     *
     * 以前简单地 `range.from+1 / range.to+1`：LWC 在 `setData` 之后本来就会
     * 把视窗**锚在右边**（多一根就自动右移一格），再手动 +1 就变成「整体向左
     * 滑、右边越来越空、可视根数越来越少」（用户实测 ✗）。
     *
     * 现在显式计算：`可视根数` 和 `右端空隙` 都沿用上一帧的值，只是整体跟着
     * 最新一根移动 —— 等价于「更新一根，左边少一根」✓
     */
    /**
     * 回放视窗（P60 重写，和 miniqt / 本地图表一致 ✓）
     *
     * **播放中不再改视窗** —— LWC 自己会在新 K 线到达时按 `rightOffset`
     * 自动右移（`shiftVisibleRangeOnNewBar` 默认 true）：
     * 最新一根到右边的距离、可视根数都不变 ✓；
     * 用户拖动 / 缩放后也不会被强行拉回来（以前每拍
     * `setVisibleLogicalRange` → 永远贴右边，用户实测 ✗）。
     *
     * 只在**首次 / seek** 时给一个初始窗口：最近 `REPLAY_WINDOW` 根 + 右侧留白。
     */
    /**
     * 回放：**像 TradingView 一样跟随**（右端还在最后一根附近才平移）✓
     *
     * 以前只在"第一次 / seek / 一次跳 >1 根"才摆窗口 → 每放一根（±1）视口
     * 定住不动 ✗；现在每放一根就**平移**（跨度 / 右侧留白不变），
     * 用户一旦拖走（右端离开最后一根）就不再干预 ✓。
     * 联动时只由主图那格推进，其它格靠"按时间联动"跟随 ✓。
     */
    private _syncReplayViewport(_length: number, reset = false): void {
        const previous = this.replayViewLengths;
        const next: number[] = [];
        const linked = this.linked && this.cells.length > 1;
        this.cells.forEach((handler, index) => {
            const bars = this.cellBars[index] || [];
            const current = bars.length;
            const prev = previous[index] || 0;
            if (linked && index !== this.replayDriver) {
                next[index] = current;      // 由时间联动带着走 ✓
                return;
            }
            const scale = (handler as unknown as {
                chart?: { timeScale?: () => {
                    getVisibleLogicalRange?: () => { from: number; to: number }
                        | null;
                    setVisibleLogicalRange?: (range: {
                        from: number; to: number }) => void;
                } };
            }).chart?.timeScale?.();
            const setRange = scale?.setVisibleLogicalRange;
            if (!setRange) {
                next[index] = current;
                return;
            }
            const apply = (range: { from: number; to: number }) => {
                try {
                    setRange.call(scale, range);
                } catch {
                    /* ignore */
                }
            };
            if (reset || prev === 0) {
                const to = current - 1 + REPLAY_PADDING;
                const from = Math.max(-0.5, to - REPLAY_WINDOW);
                apply({ from, to });
                this.replayApplied[index] = { from, to };
                this.replayFollow[index] = true;
                const raf = (globalThis as unknown as {
                    requestAnimationFrame?: (cb: () => void) => number;
                }).requestAnimationFrame;
                if (typeof raf === 'function') raf(() => apply({ from, to }));
                next[index] = current;
                return;
            }
            const delta = current - prev;
            let visible: { from: number; to: number } | null = null;
            try {
                visible = scale?.getVisibleLogicalRange?.() || null;
            } catch {
                visible = null;
            }
            const from = Number(visible?.from);
            const to = Number(visible?.to);
            const expected = this.replayApplied[index] || null;
            const flushing = Date.now() < this.linkEchoUntil;
            const userMoved = !flushing && !!expected && Number.isFinite(to)
                && (Math.abs(from - expected.from) > 0.51
                    || Math.abs(to - expected.to) > 0.51);
            if (userMoved) {
                this.replayFollow[index] = Math.abs((current - 1) - to) <= 3;
                if (linked) this.replayDriver = index;   // 拖哪格哪格当司机 ✓
            }
            if (this.replayFollow[index] === undefined) {
                this.replayFollow[index] = true;
            }
            if (delta <= 0 || !this.replayFollow[index]
                || !Number.isFinite(from) || !Number.isFinite(to)) {
                next[index] = current;      // 暂停 / 用户拖走 → 不干预 ✓
                return;
            }
            const shifted = { from: from + delta, to: to + delta };
            apply(shifted);                 // 跨度 / 留白都不变 ✓
            this.replayApplied[index] = shifted;
            next[index] = current;
        });
        this.replayViewLengths = next;
    }

    /** 把比较商品 bars 截取到当前回放主图的时间段（左右都对齐）✓ */

    /** 回放时比较商品按主图当前进度同比例截取（线 / 蜡烛都更新）✓ */



    private _applyReplayIndicators(): void {
        for (let index = 0; index < this.cells.length; index += 1) {
            const source = this.replayCells[index];
            const items = dedupeIndicatorItems(index === 0
                ? this.replayIndicators : (source?.indicators || []));
            const bars = this.cellBars[index] || [];
            const head = bars[0];
            const tail = bars[bars.length - 1];
            const first = head ? Number(head.time) : Infinity;
            const last = tail ? Number(tail.time) : -Infinity;
            // ★ 每格用自己的合约！以前所有格都塞 `replaySymbol`（= 页签合约）
            //   → 第 2 格的图层发现"合约变了"就 `_dropEverything()`，
            //   每拍都把它的信号序列 / 叠加线全拆一遍再重建
            //   （用户实测 2026-11-17：信号残留 + 图例反复重建 ✗）
            const cellSymbol = index === 0
                ? this.replaySymbol
                : String((source as unknown as { symbol?: string })?.symbol
                    || this.replaySymbol);
            this.setCellIndicators(index, {
                type: 'indicator',
                symbol: cellSymbol,
                items: items.map((item) => {
                    const rows = (item as unknown as { shapeRows?: Array<{
                        time?: number }> }).shapeRows;
                    const markers = (item as unknown as {
                        markers?: NonNullable<IndicatorLine['markers']>;
                    }).markers;
                    const inside = (time?: number) => {
                        const value = Number(time);
                        return value >= first && value <= last;
                    };
                    return {
                        ...item,
                        // ★ 必须**同时**裁掉左右两边：指标是在更长的一段 K 线上
                        //   算出来的，只裁 `<= last` 会让指标比 K 线左右都长 ✗
                        data: (item.data || []).filter(([time]) =>
                            Number(time) >= first && Number(time) <= last),
                        // 未来信号不能留给 LWC 自动钉在最新一根 ✓
                        ...(rows ? {
                            shapeRows: rows.filter((row) => inside(row.time)),
                        } : {}),
                        ...(markers ? {
                            markers: markers.filter((row) => inside(row.time)),
                        } : {}),
                    };
                }),
            });
        }
        // ★ 表格（`tablestyle`）跟着回放走：按回放最后一根重算 ✓
        if (this.replaying) {
            const shown = (this.cellBars[0] || this.bars || []).length;
            this._syncTableIndex(Math.max(0, shown - 1));
        }
    }

    /** 退出回放：清掉回放指标、恢复实时 K 线 / 指标 ✓ */
    exitReplay(): void {
        this.restoringReplay = true;
        this.replaying = false;
        this.replayViewLengths = [];
        this.replayFollow = [];
        this.replayApplied = [];
        this.replayDriver = 0;
        this.replayIndicators = [];
        this.replayCells = [];
        // stop() 会触发一次空 onBars；用 restoringReplay 忽略，避免把下面
        // 恢复好的实时 K 线 / 指标又清空（多格回放退出后第 2..N 格变空 ✗）
        this.replay?.stop();
        this._restoreReplayCompares();
        // ① 恢复每格实时 K 线（回放期间 cellBars 被回放切片覆盖了）
        const savedBars = this.replaySavedBars;
        for (let index = 0; index < this.cells.length; index += 1) {
            const list = savedBars[index];
            if (!list || !list.length) continue;
            this.cellBars[index] = list.slice();
            if (this.attached) this._applyCellBars(index);
        }
        this.bars = (this.cellBars[0] || []).slice();
        // ② 恢复每格实时指标（回放期间 cellItems 被回放指标覆盖了）
        const savedItems = this.replaySavedItems;
        const savedStrategy = this.replaySavedStrategy;
        for (let index = 0; index < this.cells.length; index += 1) {
            const items = savedItems[index];
            if (!items) continue;
            const strategy = String(savedStrategy[index] || '');
            if (!items.length && !strategy) continue;
            this.setCellIndicators(index, {
                type: 'indicator',
                symbol: this.cellSymbols[index] || this.options.symbol || '',
                items: items.slice(),
                strategy,
            } as never);
        }
        // ③ 图例 OHLC 回填（鼠标移动时十字线才有对应 K 线，不会变成 `--` ✓）
        for (let index = 0; index < this.cells.length; index += 1) {
            const list = this.cellBars[index] || [];
            const tail = list[list.length - 1];
            if (tail) this._updateLegend(tail, index);
        }
        if (this.attached) this._applyChartType();
        this.replaySavedBars = [];
        this.replaySavedItems = [];
        this.replaySavedStrategy = [];
        this.replayBar?.classList.remove('on');
        this.restoringReplay = false;
        this._syncReplayButton();
        this.tableMouseAt.clear();             // ★ 表格回到实时（最后一根 ✓）
        this._syncTableIndex(null);
        this._ensureDockTicket(false);         // 交易账户回到天勤 ✓
        this._restoreViewRangesSoon();    // ★ 恢复进回放前的可视范围 ✓
        this.options.onCommand?.('replay_exit', {
            symbol: this.options.symbol, page: this.pageId,
        });
    }

    // ------------------------------------------------------------- 删除 / 联动 / 持仓线
    /** 「🗑」删除菜单 —— 复刻 miniqt「删除指标策略」菜单 ✓
     *
     * 菜单按**格（多布局）**分组列出每个指标（一个指标可能有多条线，按
     * `source` 归组 ✓），点一下删这一个；最后一行「删除全部指标」清空整页。
     */
    openRemoveMenu(anchor: HTMLElement): void {
        const drawItems: MenuItem[] = [];
        this.cells.forEach((handler, cell) => {
            const box = (handler as unknown as {
                toolBox?: { drawingItems?: () => Array<{
                    index: number; label: string }>;
                           deleteDrawing?: (index: number) => boolean };
            }).toolBox;
            const rows = box?.drawingItems?.() || [];
            if (!rows.length) return;
            drawItems.push({
                label: this._cellTitle(cell), disabled: true, separator: true,
            });
            rows.forEach((row) => {
                drawItems.push({
                    label: `${row.index + 1}  ${row.label}`,
                    run: () => {
                        box?.deleteDrawing?.(row.index);
                        this._syncDeleteButton();
                    },
                });
            });
        });
        if (!drawItems.length) {
            drawItems.push({ label: '（当前布局没有画线）', disabled: true });
        }

        const indicatorItems: MenuItem[] = [];
        this.cellItems.forEach((list, cell) => {
            const seen = new Map<string, {
                label: string; source: string; identity: string;
            }>();
            for (const item of list || []) {
                const key = String(item.key || '');
                if (key.startsWith('st:') || key.startsWith('editor:')) {
                    continue;
                }
                const source = this._lineSource(item);
                const identity = this._instanceSource(item);
                if (seen.has(identity)) continue;
                const params = item.params && Object.keys(item.params).length
                    ? `（${Object.entries(item.params)
                        .map(([key, value]) => `${key}=${value}`).join(', ')}）`
                    : '';
                seen.set(identity, {
                    label: this._sourceLabel(source, item.label) + params,
                    source, identity,
                });
            }
            if (!seen.size) return;
            indicatorItems.push({
                label: this._cellTitle(cell), disabled: true, separator: true,
            });
            let index = 0;
            for (const row of seen.values()) {
                index += 1;
                indicatorItems.push({
                    label: `${index}  ${row.label}`,
                    run: () => this.removeIndicator(
                        row.source, cell, row.identity),
                });
            }
        });
        if (!indicatorItems.length) {
            indicatorItems.push({ label: '（当前布局没有指标）', disabled: true });
        }

        const strategyItems: MenuItem[] = [];
        const seenStrategy = new Set<string>();
        this.cellStrategy.forEach((name, cell) => {
            if (!name || seenStrategy.has(name)) return;
            seenStrategy.add(name);
            strategyItems.push({
                label: `${this._cellTitle(cell)} · ${name}`,
                run: () => this.removeStrategy(cell),
            });
        });
        const pageStrategy = String(this.strategyName || '');
        if (pageStrategy && !seenStrategy.has(pageStrategy)) {
            strategyItems.push({
                label: `策略 · ${pageStrategy}`,
                run: () => this.removeAllStrategies(),
            });
        }
        if (!strategyItems.length) {
            strategyItems.push({ label: '（当前布局没有策略）', disabled: true });
        }

        // ★ 图标 / 标记按布局格子分组列出，可移除指定格里的单个图标或标记 ✓
        const iconItems: MenuItem[] = [];
        const markerItems: MenuItem[] = [];
        const markerShapeLabel = (shape: string): string => ({
            arrowUp: '向上箭头', arrowDown: '向下箭头',
            circle: '圆点', square: '方块', none: '标记',
        } as Record<string, string>)[shape] || shape || '标记';
        const markerLabel = (record: MarkerRecord, icon: boolean): string => {
            if (icon) {
                if (record.emoji) return `图标 ${record.emoji}`;
                if (record.sticker) return '贴纸图标';
                return '单色图标';
            }
            if (record.noteType) {
                return annotationLabel(record) || '标记';
            }
            const text = String(record.text || '').trim();
            return text || markerShapeLabel(String(record.shape || ''));
        };
        for (let cell = 0; cell < this.cells.length; cell += 1) {
            const records = this._markerRecords(cell);
            const icons = records.filter((record) => isMarkerIconRecord(record));
            const marks = records.filter((record) => !isMarkerIconRecord(record));
            if (icons.length) {
                iconItems.push({
                    label: this._cellTitle(cell), disabled: true,
                    separator: true,
                });
                icons.forEach((record, index) => {
                    iconItems.push({
                        label: `${index + 1}  ${markerLabel(record, true)}`,
                        run: () => {
                            this._deleteMarker(cell, String(record.id || ''));
                            this._syncAllMarkers();
                            this._syncDeleteButton();
                        },
                    });
                });
            }
            if (marks.length) {
                markerItems.push({
                    label: this._cellTitle(cell), disabled: true,
                    separator: true,
                });
                marks.forEach((record, index) => {
                    markerItems.push({
                        label: `${index + 1}  ${markerLabel(record, false)}`,
                        run: () => {
                            this._deleteMarker(cell, String(record.id || ''));
                            this._syncAllMarkers();
                            this._syncDeleteButton();
                        },
                    });
                });
            }
        }
        if (!iconItems.length) {
            iconItems.push({ label: '（当前布局没有图标）', disabled: true });
        }
        if (!markerItems.length) {
            markerItems.push({ label: '（当前布局没有标记）', disabled: true });
        }

        const drawCount = drawItems.filter((item) => !item.disabled).length;
        const indicatorCount = indicatorItems.filter(
            (item) => !item.disabled).length;
        const strategyCount = strategyItems.filter(
            (item) => !item.disabled).length;
        const iconCount = iconItems.filter((item) => !item.disabled).length;
        const markerCount = markerItems.filter((item) => !item.disabled).length;
        // 对象多于 2 个时，分类子菜单底部再给一个「移除所有 X」✓
        if (drawCount > 2) {
            drawItems.push({label: '移除所有画线', separator: true,
                            run: () => this.removeAllDrawings()});
        }
        if (indicatorCount > 2) {
            indicatorItems.push({label: '移除所有指标', separator: true,
                                 run: () => this.removeAllIndicators()});
        }
        if (strategyCount > 2) {
            strategyItems.push({label: '移除所有策略', separator: true,
                                run: () => this.removeAllStrategies()});
        }
        if (iconCount > 2) {
            iconItems.push({label: '移除所有图标', separator: true,
                            run: () => this._clearIcons()});
        }
        if (markerCount > 2) {
            markerItems.push({label: '移除所有标记', separator: true,
                              run: () => this._clearMarkers()});
        }
        const hasDrawings = drawItems.some((item) => !item.disabled);
        const hasIndicators = indicatorItems.some((item) => !item.disabled);
        const hasStrategy = strategyItems.some((item) => !item.disabled);
        const hasIcons = iconItems.some((item) => !item.disabled);
        const hasMarkerItems = markerItems.some((item) => !item.disabled);
        const hasMarkers = Object.values(this.markerStore || {}).some(
            (list) => Array.isArray(list) && list.length > 0);
        showMenuBelow(anchor, [
            { label: '移除画线', submenu: drawItems, disabled: !hasDrawings },
            { label: '移除指标', submenu: indicatorItems,
              disabled: !hasIndicators },
            { label: '移除图标', submenu: iconItems, disabled: !hasIcons },
            { label: '移除标记', submenu: markerItems,
              disabled: !hasMarkerItems },
            { label: '移除策略', submenu: strategyItems,
              disabled: !hasStrategy },
            { label: '移除所有', separator: true,
              disabled: !hasDrawings && !hasIndicators && !hasStrategy
                  && !hasMarkers,
              run: () => {
                  this.removeAllDrawings();
                  this.removeAllIndicators();
                  this.removeAllStrategies();
                  // ★ 「移除所有」也要清掉图表里的用户图标 / 文字标记，
                  //   否则部分格子还留着图标（用户 2026-12-17 实测）✗
                  if (hasMarkers) {
                      this._clearIcons();
                      this._clearMarkers();
                  }
              } },
        ]);
    }

    /** 删除当前布局所有格的画线（同键的格一起删，提交到后端 ✓） */
    removeAllDrawings(): void {
        const keys = new Set<string>();
        for (let cell = 0; cell < this.cells.length; cell += 1) {
            keys.add(this._drawingKey(cell));
        }
        for (const key of keys) this._drawings().clear(key);
        this._syncDeleteButton();
    }

    /** 删除当前布局所有格的指标（保留策略 ✓） */
    removeAllIndicators(): void {
        for (let cell = 0; cell < this.cells.length; cell += 1) {
            this.clearIndicators(cell);
        }
        this._syncDeleteButton();
    }

    /** 删除当前布局所有格的策略（指标保留 ✓） */
    removeAllStrategies(): void {
        for (let cell = 0; cell < this.cells.length; cell += 1) {
            if (cell === this.activeCell || this.cellStrategy[cell]) {
                this.removeStrategy(cell);
            }
        }
        this.strategyName = '';
        this._syncDeleteButton();
    }

    /** 删掉某格上的策略（指标保留 ✓） */
    removeStrategy(cell = 0): void {
        // `symbol` 必须是 tab key；格子的合约只用来定位 cell ✓
        const symbol = this.options.symbol;
        this.options.onCommand?.('remove_strategy',
                                { symbol, cell, page: this.pageId });
        // 本地先撤掉（后端补丁回来后再对齐 ✓）
        const keep = (this.cellItems[cell] || []).filter((item) => {
            const key = String(item.key);
            return !(key.startsWith('st:') || key.startsWith('editor:'));
        });
        this.cellItems[cell] = keep;
        this.cellStrategy[cell] = '';
        if (cell === 0) this.legendItems = keep;
        const layer = this.layers[cell];
        try {
            layer?.removeSource?.('st');
            layer?.removeSource?.('editor');
            layer?.apply({
                type: 'indicator', symbol: this.options.symbol,
                items: this._drawItems(cell, keep),
            } as never);
        } catch { /* ignore */ }
        this._renderLegendRows(cell);
    }

    /** 标的专属事件（`info_symbol_events` 补丁）→ 成交量底部徽标 ✓ */
    private symbolEvents: Array<Record<string, unknown>> = [];
    /** 上次画上去的徽标数量（0 = 没有 / 画失败；自查用 ✓） */
    calendarMarkerCount = 0;
    /** 徽标 DOM（贴成交量底部；点击 / 悬停显示 Talyx 风格事件卡片 ✓） */
    private readonly calBadges: HTMLDivElement[] = [];
    /** 可视区变化 → 重新摆放（rAF 节流） */
    private calFrame = 0;
    private calBound = false;
    private _navHistoryExhausted = false;

    /**
     * 标的专属事件 → 成交量底部圆形徽标（Talyx 风格：M / N / E / C + 数量角标）✓
     *
     * 不用 LWC markers（缩放后会跑到图中间）；用 DOM 徽标：
     * `timeToCoordinate` 算 x，纵向固定贴主图 pane 底部（成交量区域底部）。
     */
    setSymbolEvents(items: Array<Record<string, unknown>>): void {
        this.symbolEvents = (items || []).slice(0, 40);
        this._renderSymbolBadges();
    }

    /** 兼容旧调用：宏观日历**不上图**（只有标的专属事件才打点 ✓） */

    private _renderSymbolBadges(): void {
        for (const badge of this.calBadges) badge.remove();
        this.calBadges.length = 0;
        try {
            this.element.querySelectorAll?.('.desk-cal-pop:not(.desk-ta-pop)')
                .forEach?.((node: any) => node?.remove?.());
        } catch { /* ignore */ }
        if (!this._cellSnapshot(0).events) {
            this.calendarMarkerCount = 0;
            return;
        }
        const handler = this.cells[0] as unknown as {
            chart?: {
                timeScale?: () => { timeToCoordinate?: (time: number) =>
                    number | null };
                panes?: () => Array<{ getHTMLElement?: Function }>;
            };
        } | undefined;
        const chart = handler?.chart;
        const scale = chart?.timeScale?.();
        const bars = (this.cellBars[0] && this.cellBars[0].length
            ? this.cellBars[0] : this.bars) as Array<{ time: number }>;
        const events = this.symbolEvents || [];
        if (!scale || !bars.length || !events.length) {
            this.calendarMarkerCount = 0;
            return;
        }
        this._bindCalendar();
        const pane = chart?.panes?.()?.[0]?.getHTMLElement?.();
        const paneRect = pane?.getBoundingClientRect?.();
        const hostRect = this.element.getBoundingClientRect();
        const dayStart = new Map<string, number>();
        const dayBars = new Map<string, number[]>();
        for (const bar of bars) {
            const stamp = new Date(bar.time * 1000);
            const day = `${stamp.getFullYear()}-`
                + `${String(stamp.getMonth() + 1).padStart(2, '0')}-`
                + `${String(stamp.getDate()).padStart(2, '0')}`;
            if (!dayStart.has(day)) dayStart.set(day, bar.time);
            const list = dayBars.get(day);
            if (list) list.push(bar.time);
            else dayBars.set(day, [bar.time]);
        }
        // ★ 贴主图 pane 底部（成交量底部），留 6px 内边距避免压住时间轴 ✓
        const bottom = paneRect
            ? paneRect.bottom - hostRect.top
            : Math.max(60, hostRect.height - 28);
        const top = Math.max(4, bottom - 26);
        const leftBase = paneRect ? paneRect.left - hostRect.left : 0;
        // ★ 按天分组：一个徽标 = 那一天**所有**事件（点击 / 悬停看卡片 ✓）
        const groups = new Map<string, Array<Record<string, unknown>>>();
        for (const item of events) {
            const day = String(item.day || '');
            if (!day) continue;
            if (!groups.has(day)) groups.set(day, []);
            groups.get(day)!.push(item);
        }
        for (const [day, rows] of groups) {
            const clock = rows.map((row) => String(row.time || ''))
                .filter(Boolean).sort()[0] || '';
            const time = this._symbolEventBarTime(dayBars, day, clock)
                ?? dayStart.get(day);
            if (time === undefined) continue;
            // ★ 时间轴压缩：bar 时间是**真实**时间 → 换画布时间再定位 ✓
            const x = scale.timeToCoordinate?.(
                this._toChartTime(0, Number(time)));
            if (x === null || x === undefined) continue;
            const badge = document.createElement('div');
            badge.className = 'desk-cal-badge';
            const first = rows[0] || {};
            const maxImp = Math.max(...rows.map(
                (row) => Number(row.importance || 0)));
            const level = rows.some((row) => String(
                row.importance_level || '').toLowerCase() === 'high')
                || maxImp >= 3 ? 'high'
                : (maxImp >= 2 ? 'medium' : 'low');
            badge.classList.add(`imp-${level}`);
            badge.dataset.importance = level;
            badge.removeAttribute('title');
            badge.dataset.day = day;
            badge.style.left = `${leftBase + x}px`;
            badge.style.top = `${top}px`;
            const firstKind = String(first.kind || '').toLowerCase();
            if (firstKind === 'notice' || firstKind === 'announcement') {
                badge.classList.add('notice');
            }
            const glyph = document.createElement('span');
            glyph.className = 'desk-cal-icon';
            glyph.textContent = firstKind === 'notice'
                    || firstKind === 'announcement' ? 'N'
                : firstKind === 'earnings' ? 'E'
                    : firstKind === 'corporate_action' ? 'C' : 'M';
            badge.appendChild(glyph);
            if (rows.length > 1) {
                const count = document.createElement('span');
                count.className = 'desk-cal-count';
                count.textContent = rows.length > 99
                    ? '99+' : String(rows.length);
                badge.appendChild(count);
            }
            this._bindCalPopover(badge, day, rows);
            this.element.appendChild(badge);
            this.calBadges.push(badge);
        }
        this.calendarMarkerCount = this.calBadges.length;
    }

    /** 重新请求标的专属事件（改「全部事件」开关后调用 ✓） */

    /** 点击 / 悬停徽标 → Talyx 风格事件卡片（标题 / 来源时间 / 预测·前值 ✓） */
    private _bindCalPopover(badge: HTMLDivElement, day: string,
                            rows: Array<Record<string, unknown>>): void {
        let pop: HTMLDivElement | null = null;
        let hideTimer = 0;
        let pinned = false;
        const closeNow = (): void => {
            if (hideTimer) {
                window.clearTimeout(hideTimer);
                hideTimer = 0;
            }
            try {
                document.removeEventListener('pointerdown', outside, true);
            } catch { /* ignore */ }
            pop?.remove();
            pop = null;
            pinned = false;
        };
        const outside = (event: MouseEvent): void => {
            if (!pop) return;
            const target = event.target as Node | null;
            if (target && (pop.contains(target) || badge.contains(target))) {
                return;
            }
            closeNow();
        };
        const hide = (): void => {
            if (pinned || hideTimer) return;
            hideTimer = window.setTimeout(() => {
                hideTimer = 0;
                if (!pinned) closeNow();
            }, 180);
        };
        const cancelHide = (): void => {
            if (!hideTimer) return;
            window.clearTimeout(hideTimer);
            hideTimer = 0;
        };
        const show = (): void => {
            cancelHide();
            if (pop) return;
            pop = document.createElement('div');
            pop.className = 'desk-cal-pop';
            const first = rows[0] || {};
            const firstKind = String(first.kind || '').toLowerCase();
            const label = firstKind === 'notice'
                    || firstKind === 'announcement' ? '公司公告'
                : firstKind === 'earnings' ? '财报披露'
                    : firstKind === 'corporate_action' ? '公司行动'
                        : '宏观发布';
            const glyph = firstKind === 'notice'
                    || firstKind === 'announcement' ? 'N'
                : firstKind === 'earnings' ? 'E'
                    : firstKind === 'corporate_action' ? 'C' : 'M';
            const head = document.createElement('div');
            head.className = 'pop-head';
            const headIcon = document.createElement('span');
            headIcon.className = 'pop-head-icon';
            headIcon.textContent = glyph;
            const headText = document.createElement('span');
            headText.textContent = rows.length > 1
                ? `${label} · ${rows.length} 条` : label;
            head.append(headIcon, headText);
            pop.appendChild(head);
            for (const row of rows.slice(0, 12)) {
                const item = document.createElement('div');
                item.className = 'cal-event';
                const title = document.createElement('div');
                title.className = 'cal-event-title';
                const legacyTitle = String(row.text || row.title || '');
                title.textContent = String(row.title || legacyTitle);
                item.appendChild(title);
                const time = String(row.time || '');
                const region = String(row.region || row.country || '');
                const source = String(row.source || '');
                const stamp = [day, time].filter(Boolean).join(' ');
                const meta = document.createElement('div');
                meta.className = 'cal-event-meta';
                meta.textContent = [region, source, stamp]
                    .filter(Boolean).join(' · ');
                item.appendChild(meta);
                const actual = String(row.actual ?? '').trim();
                const forecast = String(row.forecast ?? '').trim();
                const previous = String(row.previous ?? '').trim();
                if (actual || forecast || previous) {
                    const values = document.createElement('div');
                    values.className = 'cal-event-values';
                    for (const [name, value, cls] of [
                        ['实际', actual, 'actual'],
                        ['预测', forecast, ''],
                        ['前值', previous, ''],
                    ] as Array<[string, string, string]>) {
                        if (!value) continue;
                        const line = document.createElement('div');
                        line.className = 'cal-event-value-row'
                            + (cls ? ` ${cls}` : '');
                        const key = document.createElement('span');
                        key.textContent = name;
                        const val = document.createElement('span');
                        val.textContent = value;
                        line.append(key, val);
                        values.appendChild(line);
                    }
                    item.appendChild(values);
                }
                const url = String(row.url || '');
                if (url) {
                    item.classList.add('link');
                    item.title = `打开来源：${source || url}`;
                    item.addEventListener('click', (event) => {
                        event.stopPropagation();
                        this.options.onCommand?.('open_url', { url });
                    });
                }
                pop.appendChild(item);
            }
            this.element.appendChild(pop);
            const rect = badge.getBoundingClientRect();
            const hostRect = this.element.getBoundingClientRect();
            const width = Number(pop.offsetWidth) || 336;
            let left = rect.left - hostRect.left + rect.width / 2 - width / 2;
            left = Math.max(8, Math.min(left,
                Math.max(8, Number(hostRect.width) - width - 8)));
            pop.style.left = `${left}px`;
            pop.style.bottom = `${Math.max(8,
                Number(hostRect.bottom) - Number(rect.top) + 10)}px`;
            pop.addEventListener('mouseenter', cancelHide);
            pop.addEventListener('mouseleave', hide);
            try {
                document.addEventListener('pointerdown', outside, true);
            } catch { /* ignore */ }
        };
        badge.addEventListener('mouseenter', show);
        badge.addEventListener('mouseleave', hide);
        badge.addEventListener('click', (event) => {
            event.preventDefault();
            event.stopPropagation();
            if (pinned && pop) {
                pinned = false;
                closeNow();
                return;
            }
            pinned = true;
            show();
        });
    }

    /**
     * 资讯 ↔ 图表联动：跳到某条新闻的时间，并**高亮**那一根 K 线 ✓
     *
     * `seconds` = 新闻时间（unix 秒）；找不到就取最近的一根。
     */
    focusTime(seconds: number, label = ''): void {
        const value = Number(seconds);
        if (!Number.isFinite(value) || value <= 0) return;
        const bars = (this.cellBars[0] && this.cellBars[0].length
            ? this.cellBars[0] : this.bars) as Array<{ time: number }>;
        if (!bars.length) return;
        let index = 0;
        let delta = Infinity;
        bars.forEach((bar, position) => {
            const diff = Math.abs(Number(bar.time) - value);
            if (diff < delta) {
                delta = diff;
                index = position;
            }
        });
        const scale = (this.cells[0] as unknown as {
            chart?: { timeScale?: () => {
                setVisibleLogicalRange?: (range: { from: number; to: number })
                    => void;
                timeToCoordinate?: (time: number) => number | null;
            } };
        } | undefined)?.chart?.timeScale?.();
        // 让目标落在可视区中间偏右（前后各留一点上下文 ✓）
        try {
            scale?.setVisibleLogicalRange?.({
                from: Math.max(0, index - 40), to: index + 12,
            });
        } catch { /* ignore */ }
        // 高亮：在那一根上面放一个徽标（4 秒后自动消失 ✓）
        const badge = document.createElement('div');
        badge.className = 'desk-news-pin';
        badge.textContent = label ? `${label}` : '资讯';
        this.element.appendChild(badge);
        const place = () => {
            const rect = badge.getBoundingClientRect();
            const host = this.element.getBoundingClientRect();
            // ★ 时间轴压缩：换画布时间再定位 ✓
            const x = scale?.timeToCoordinate?.(
                this._toChartTime(0, Number(bars[index].time)));
            if (x === null || x === undefined) return;
            badge.style.left = `${Math.max(8, x - rect.width / 2)}px`;
            badge.style.top = `${host.height * 0.18}px`;
        };
        place();
        window.setTimeout(place, 60);
        window.setTimeout(() => badge.remove(), 4200);
    }

    /** 技术分析信号徽标（`ta_signals` 补丁 → **图表右上角**固定位置 ✓） */
    private taBadge: HTMLDivElement | null = null;
    private taAskedAt = 0;

    /**
     * 显示技术分析信号（1 多 / 0 中立 / -1 空）
     *
     * `data` = `{score, counts, groups}`（来自 `ta_signals`）✓
     * ★ v1.3.7-99：不再贴「最后一根 K 线」（那会落在工具栏与图表之间 ✗），
     *   改成挂在**图表格子**里、`right/top` 固定 → 永远在图表右上角。
     *   开关：标的资讯 → 技术分析 ⚙ →「图表上显示技术分析标签」
     *   （`ta_badge`；关掉后这里直接不画）。
     */
    setTaSignal(data: Record<string, unknown>): void {
        this.taBadge?.remove();
        this.taBadge = null;
        if (this._taBadgeOff()) return;
        const rows: Array<Record<string, unknown>> = [];
        for (const group of (data.groups || []) as Array<
            Record<string, unknown>>) {
            for (const row of (group.rows || []) as Array<
                Record<string, unknown>>) {
                rows.push({ ...row, group: group.label });
            }
        }
        if (!rows.length) return;
        const counts = (data.counts || {}) as Record<string, number>;
        const score = Number(data.score || 0);
        const tone = score > 0.15 ? 'buy' : (score < -0.15 ? 'sell'
            : 'neutral');
        const badge = document.createElement('div');
        badge.className = `desk-ta-badge ${tone}`;
        badge.textContent = tone === 'buy' ? `TA 多 ${counts.buy || 0}`
            : (tone === 'sell' ? `TA 空 ${counts.sell || 0}`
                : `TA 中立 ${counts.neutral || 0}`);
        // ★ v1.3.7-100：悬停用**卡片**（和 K 线事件圆点同一种 `.desk-cal-pop`），
        //   原生 title 关掉（多行文字提示又慢又丑 ✗）
        badge.removeAttribute('title');
        const host = this.cellElements[0] || this.element;
        host.appendChild(badge);
        this.taBadge = badge;
        this._bindTaPopover(badge, rows, counts, score);
        // ★ v1.3.7-104：有指标"数据不足"（K 线还不够）→ 8 秒后**自动再算一次**
        //   （第一次打开图表常遇到；补上数据后卡片就正常了 ✓）
        if (data.retry) {
            window.setTimeout(() => this.requestTaSignal(true), 8000);
        }
    }

    /** 悬停技术分析徽标 → 指标明细卡片（复用 `.desk-cal-pop` 样式 ✓） */
    private _bindTaPopover(badge: HTMLDivElement,
                           rows: Array<Record<string, unknown>>,
                           counts: Record<string, number>,
                           score: number): void {
        let pop: HTMLDivElement | null = null;
        let hideTimer = 0;
        const hide = () => {
            hideTimer = window.setTimeout(() => {
                pop?.remove();
                pop = null;
            }, 160);
        };
        const show = () => {
            if (pop) {
                window.clearTimeout(hideTimer);
                return;
            }
            pop = document.createElement('div');
            pop.className = 'desk-cal-pop desk-ta-pop';
            const head = document.createElement('div');
            head.className = 'pop-head';
            head.textContent = `技术分析 · ${rows.length} 项`
                + `（多 ${counts.buy || 0} / 空 ${counts.sell || 0}`
                + ` / 中立 ${counts.neutral || 0}）`
                + `　评分 ${score.toFixed(2)}`;
            pop.appendChild(head);
            for (const row of rows.slice(0, 14)) {
                const value = Number(row.signal || 0);
                const line = document.createElement('div');
                line.className = 'pop-row'
                    + (value > 0 ? ' buy' : (value < 0 ? ' sell' : ''));
                const name = document.createElement('i');
                name.textContent = String(row.name || row.key || '');
                const text = document.createElement('span');
                text.textContent = (value > 0 ? '看多'
                    : (value < 0 ? '看空' : '中立'))
                    + `　${row.value ?? '-'}`
                    + (row.note ? `　${row.note}` : '');
                line.append(name, text);
                pop.appendChild(line);
            }
            const rect = badge.getBoundingClientRect();
            const hostRect = this.element.getBoundingClientRect();
            // 卡片对齐到**图表格子**的右边界（右边还有账户面板时不会被遮住 ✓）
            const cellRect = (badge.parentElement || this.element)
                .getBoundingClientRect();
            pop.style.top = `${rect.bottom - hostRect.top + 6}px`;
            this.element.appendChild(pop);
            const width = pop.offsetWidth || 240;
            const minLeft = cellRect.left - hostRect.left + 6;
            const maxLeft = cellRect.right - hostRect.left - width - 6;
            pop.style.left = `${Math.max(8, Math.max(minLeft,
                Math.min(rect.right - hostRect.left - width, maxLeft)))}px`;
            pop.addEventListener('mouseenter',
                                  () => window.clearTimeout(hideTimer));
            pop.addEventListener('mouseleave', hide);
        };
        badge.addEventListener('mouseenter', show);
        badge.addEventListener('mouseleave', hide);
    }

    /** 徽标开关（单图设置；默认来自全局默认，没设过 = **关** ✓） */
    private _taBadgeOff(): boolean {
        return this._cellSnapshot(0).taBadge !== true;
    }

    /** 请求一次技术分析信号（10 秒节流，别每次补丁都算 ✓） */
    requestTaSignal(force = false): void {
        // ★ `ta_badge` 关闭时**不要**后台算技术分析：
        //   以前只在画徽标时判断，`setBars` 仍每 10 秒请求 ta_signals，
        //   默认模板里的 pta_adx 会在没有加任何指标时也打印“数据不足”✗
        if (this._taBadgeOff()) return;
        const now = Date.now();
        if (!force && now - this.taAskedAt < 10000) return;
        this.taAskedAt = now;
        const symbol = this.options.symbol || '';
        if (!symbol) return;
        this.options.onCommand?.('ta_signals', {
            symbol, page: String((this.options as { pageId?: string }).pageId
                || ''),
        });
    }

    /** 缩放 / 拖动 / 改窗口 → 圆点跟着重排（每帧最多一次 ✓） */

    /** 这一格一共加载了多少根 K 线（PI 工具 `desk_bars` 回执用 ✓） */
    barsCount(cell = -1): number {
        const index = cell >= 0 ? cell
            : Math.max(0, this.cells.indexOf(this.handler as never));
        return (this.cellBars[index] || []).length;
    }

    /** 这一格当前**可视**的 K 线根数（按根数，不按时间 ✓）；0 = 未知 */
    visibleBarsOf(cell = -1): number {
        const index = cell >= 0 ? cell
            : Math.max(0, this.cells.indexOf(this.handler as never));
        const total = (this.cellBars[index] || []).length;
        if (!total) return 0;
        const scale = (this.cells[index] as unknown as {
            chart?: { timeScale?: () => {
                getVisibleLogicalRange?: () => { from: number; to: number } | null;
            } };
        })?.chart?.timeScale?.();
        try {
            const range = scale?.getVisibleLogicalRange?.();
            if (!range) return 0;
            const from = Number(range.from);
            const to = Number(range.to);
            if (!Number.isFinite(from) || !Number.isFinite(to)) return 0;
            // 视窗里的**真实 K 线**根数（右边留白不算 ✓）
            const first = Math.max(0, Math.floor(from));
            const last = Math.min(total - 1, Math.floor(to));
            const count = last - first + 1;
            return count > 0 ? Math.min(count, total) : 0;
        } catch {
            return 0;
        }
    }

    /**
     * 记住某一格（或全部格）**当前可视根数** ✓（用户 2026-12-24）
     *
     * 切合约时先记下来 → 新合约数据到位后 `_applyPendingVisibleBars()` 自动
     * 套用同样的可视范围（不再 fitContent 变成「初始加载的范围」✗）
     * `cell = -1` → 所有格。
     */
    private _rememberVisibleBars(cell = -1): void {
        const targets = cell >= 0 ? [cell]
            : this.cells.map((_rows, index) => index);
        for (const index of targets) {
            const shown = this.visibleBarsOf(index);
            if (shown > 0 && index < this.cellVisibleBars.length) {
                this.cellVisibleBars[index] = shown;
            }
        }
    }

    /** 把这一格的视窗设成「最近 N 根」（按根数 ✓） */
    private _setCellVisibleBars(index: number, count: number): boolean {
        const total = (this.cellBars[index] || []).length;
        if (!total) return false;
        const shown = Math.max(1, Math.min(Math.round(count), total));
        const scale = (this.cells[index] as unknown as {
            chart?: { timeScale?: () => {
                setVisibleLogicalRange?: (range: { from: number; to: number }) => void;
                fitContent?: () => void;
            } };
        })?.chart?.timeScale?.();
        if (!scale) return false;
        try {
            if (shown >= total) {
                // 全部显示 → 交给 fitContent（和右键「全部 K 线」一致 ✓）
                scale.fitContent?.();
                return true;
            }
            if (typeof scale.setVisibleLogicalRange !== 'function') return false;
            scale.setVisibleLogicalRange({ from: total - shown, to: total + 2 });
            return true;
        } catch {
            return false;
        }
    }

    /**
     * 布局 / 工作区恢复：写入每格「可视根数」并尽量立即应用 ✓
     *
     * 数据还没到的格先记着，等 `setBars` / `setCellBars` 到位再应用一次。
     */
    restoreVisibleBars(values?: Array<number | undefined> | null): void {
        if (!Array.isArray(values)) return;
        values.forEach((value, index) => {
            const count = Math.max(0, Math.round(Number(value) || 0));
            if (index >= this.cellVisibleBars.length) return;
            this.cellVisibleBars[index] = count;
        });
        this._applyPendingVisibleBars();
    }

    /**
     * 有待恢复的「可视根数」→ 数据到位就应用（应用完清 0，不干扰手动缩放 ✓）
     *
     * 返回：这一拍是否应用了至少一格（`_fitIfNeeded` 据此不要 fitContent ✓）
     */
    private _applyPendingVisibleBars(cell = -1): boolean {
        const targets = cell >= 0 ? [cell]
            : this.cellBars.map((_rows, index) => index);
        let applied = false;
        for (const index of targets) {
            const wanted = Number(this.cellVisibleBars[index] || 0);
            if (!(wanted > 0)) continue;
            if ((this.cellBars[index] || []).length < 2) continue;
            if (this._setCellVisibleBars(index, wanted)) {
                this.cellVisibleBars[index] = 0;
                applied = true;
            }
        }
        return applied;
    }

    fitAllBars(cell = -1): void {
        const index = cell >= 0 ? cell
            : Math.max(0, this.cells.indexOf(this.handler as never));
        const scale = (this.cells[index] as unknown as {
            chart?: { timeScale?: () => { fitContent?: () => void } };
        })?.chart?.timeScale?.();
        try {
            scale?.fitContent?.();
        } catch { /* ignore */ }
    }

    /** 右键「只显示最近 N 根」✓ */
    showLastBars(count = 300, cell = -1): void {
        const index = cell >= 0 ? cell
            : Math.max(0, this.cells.indexOf(this.handler as never));
        const bars = this.cellBars[index] || [];
        const total = bars.length;
        if (!total) return;
        const scale = (this.cells[index] as unknown as {
            chart?: { timeScale?: () => { setVisibleLogicalRange?: Function } };
        })?.chart?.timeScale?.();
        try {
            scale?.setVisibleLogicalRange?.({
                from: Math.max(0, total - count), to: total + 2 });
        } catch { /* ignore */ }
    }

    /** 指标 key → 菜单上的一行文字（`pta_macd` → `pta.macd` ✓） */
    /** 删除菜单里的指标短名（`tv:MACD` → `MACD`）✓ */
    private _sourceLabel(source: string, fallback?: string): string {
        const text = String(source || '');
        if (text.startsWith('tv:')) return text.slice(3);
        if (text.startsWith('pi:')) return text.slice(3);
        const cut = text.indexOf('_');
        if (cut > 0 && cut < text.length - 1) {
            return `${text.slice(0, cut)}.${text.slice(cut + 1)}`;
        }
        return text || String(fallback || '');
    }

    /** 删除菜单里的格标题：`格 1 · SHFE.ag2612` ✓ */
    private _cellTitle(cell: number): string {
        const name = String(this.cellSymbols[cell] || this.options.symbol || '');
        return `格 ${cell + 1} · ${name}`;
    }

    // ------------------------------------------------- 价格轴 `+` 菜单
    /** 当前格的 series（坐标换算用；测试 / 旧 handler 可能没有 ✓） */
    private _pricePlusSeries(cell: number): {
        priceToCoordinate?: (price: number) => number | null;
        coordinateToPrice?: (y: number) => number | null;
    } | null {
        return (this.cells[cell] as unknown as {
            series?: {
                priceToCoordinate?: (price: number) => number | null;
                coordinateToPrice?: (y: number) => number | null;
            };
        } | null)?.series || null;
    }

    /** 当前 pane 的价格换算 series（0 = 主图；>0 = 副图第一条线 ✓） */

    /** 把 `+` 放到这一格 / 当前 pane 价格轴的 `price` 位置 ✓ */
    private _placePricePlus(cell: number, price: number,
                            paneIndex = 0): void {
        // 鼠标在 `+` 上时保持原位（收起菜单后由 pointerleave 恢复跟随 ✓）
        if (this.pricePlusLocked[cell]) return;
        const button = this.pricePlusButtons[cell];
        if (!this.pricePlusVisible) {
            if (button) button.style.display = 'none';
            return;
        }
        const pane = Math.max(0, Math.round(Number(paneIndex) || 0));
        const series = this._pricePlusPaneSeries(cell, pane);
        if (!button || !series?.priceToCoordinate
                || !Number.isFinite(price)) return;
        const y = series.priceToCoordinate(price);
        if (y === null || y === undefined) {
            button.style.display = 'none';
            return;
        }
        const cellElement = this.cellElements[cell];
        const cellRect = cellElement?.getBoundingClientRect();
        const chart = (this.cells[cell] as unknown as {
            chart?: {
                panes?: () => Array<{
                    getHTMLElement?: () => HTMLElement | null;
                }>;
                priceScale?: (id: string) => { width?: () => number };
            };
        } | null)?.chart;
        let paneRect: DOMRect | null = null;
        try {
            paneRect = chart?.panes?.()?.[pane]?.getHTMLElement?.()
                ?.getBoundingClientRect?.() || null;
        } catch { paneRect = null; }
        let mainRect: DOMRect | null = null;
        if (!paneRect) {
            const main = (cellElement?.querySelector('.desk-cell-main')
                || null) as HTMLElement | null;
            mainRect = main?.getBoundingClientRect() || null;
        }
        const top = (paneRect && cellRect)
            ? paneRect.top - cellRect.top + Number(y)
            : ((mainRect && cellRect)
                ? mainRect.top - cellRect.top + Number(y) : Number(y));
        button.style.top = `${Math.max(2, top - 9)}px`;
        // ★ 放到价格轴标签**左边**（用户截图位置），不是盖在标签上 ✓
        let scaleWidth = 56;
        try {
            const width = Number(series.priceScale?.()?.width?.() || 0);
            if (Number.isFinite(width) && width > 0) scaleWidth = width;
            else scaleWidth = Number(
                chart?.priceScale?.('right')?.width?.() || 56);
        } catch {
            scaleWidth = Number(chart?.priceScale?.('right')?.width?.() || 56);
        }
        button.style.right = `${Math.max(2, scaleWidth + 4)}px`;
        // ★ 不能设空：CSS 默认是 display:none（空串会落回 none → 永远不出现 ✗）
        button.style.display = 'flex';
        button.dataset.price = String(price);
        button.dataset.pane = String(pane);
        this.pricePlusPane[cell] = pane;
        this.pricePlusLastPrice[cell] = Number(price);
    }

    /** 鼠标离开图表 / 刚建好时：`+` 停在最后一根 K 线的收盘价 ✓ */
    private _syncPricePlusLast(cell = 0): void {
        const bars = this.cellBars[cell] || [];
        const last = bars[bars.length - 1];
        const fallback = Number(last?.close ?? 0);
        const price = Number.isFinite(fallback) && fallback > 0
            ? fallback : 0;
        if (Number.isFinite(price) && price > 0) {
            this._placePricePlus(cell, Number(price), 0);
        } else {
            const button = this.pricePlusButtons[cell];
            if (button) button.style.display = 'none';
        }
        try { this._updateLatestButton?.(cell); } catch { /* ignore */ }
    }

    /** 十字线移动 → `+` 跟随当前格 / 当前 pane 的价格 ✓ */

    private _openPriceLineMenu(
            cell: number, price: number, anchor: HTMLElement,
            point?: {x: number; y: number}, paneIndex = 0): void {
        const value = Number(price);
        const paneHint = Math.max(0, Math.round(Number(paneIndex) || 0));
        // 主图价格必须为正；副图指标值可以是负数 / 0（MACD、RSI 等）✓
        if (!Number.isFinite(value) || (paneHint <= 0 && value <= 0)) {
            this.toast('没有可用的价格');
            return;
        }
        const index = Math.max(0, Math.min(Number(cell) || 0,
                                             Math.max(0, this.cells.length - 1)));
        const symbol = this.cellSymbols[index] || this.options.symbol;
        const known = this.lastPositions.get(index);
        const long = Number(known?.long?.volume || 0);
        const short = Number(known?.short?.volume || 0);
        const qty = Math.max(1, Math.round(this.ticket?.qtyValue?.() || 1));
        const hasOrders = (this.orderItemsByCell.get(index) || []).length > 0;
        const pane = Math.max(0, Math.round(Number(paneIndex) || 0));
        const indicatorAlerts = this._indicatorAlertsForPane(index, pane);
        openPriceLineMenu(anchor, {
            symbol, price: value, decimals: this.ticketDecimals,
            long, short, qty, canTrade: !!this.tradeEnabled, hasOrders,
            indicatorAlerts, subpane: pane > 0,
            onAlert: (cross) => this.options.onCommand?.('add_alert', {
                symbol, price: value, cross, action: 'none', qty: 1,
                line: true, page: this.pageId, cell: index,
            }),
            onOrder: (order) => this._sendPriceLineOrder(
                order, symbol, value, index),
            onCancel: () => this.options.onCommand?.('account_action', {
                action: 'cancel', symbol, page: this.pageId, cell: index,
            }),
            onHorizontal: (linePrice) => this._addHorizontalAt(
                linePrice, index, pane),
        }, point);
    }

    private _sendPriceLineOrder(order: PriceLineOrder, symbol: string,
                                price: number, cell: number): void {
        const payload = {
            symbol, side: order.side, offset: order.offset,
            volume: order.volume, qty: order.volume, price,
            page: this.pageId, cell,
        };
        if (this.accountReal && !window.confirm(ctf(
            '【实盘】{v1} {v2} {v3} 手 @ {v4}\n\n确认下单？',
            { v1: order.label, v2: symbol, v3: order.volume, v4: price }))) {
            return;
        }
        this.options.onCommand?.('place_order', payload);
    }

    /** 用 `+` 的价格画水平线：复用画线工具箱的 HorizontalLine（支持副图 ✓） */

    /** 当前 pane 的指标预警入口（和指标「更多」菜单第一个选项同款 ✓） */

    /** 给该格画线工具箱注入副图 pane → series 解析器 ✓ */

    /** 指标标签「更多 → 原始码」：和「指标和策略」页同一个只读 CodeMirror ✓ */
    openReadonlySource(name = '', text = ''): void {
        this.closeReadonlySource();
        const box = document.createElement('div');
        box.className = 'desk-tv-source desk-chart-source';
        const head = document.createElement('div');
        head.className = 'desk-tv-source-head';
        const title = document.createElement('span');
        title.className = 'desk-tv-source-title';
        title.textContent = `${name || '指标'} · 原始码（只读）`;
        const copy = document.createElement('button');
        copy.className = 'desk-tv-source-copy';
        copy.textContent = '⧉ 复制';
        copy.title = '复制当前代码';
        copy.addEventListener('click', () => {
            void navigator.clipboard?.writeText(text || '').catch(() => {
                this.toast('复制失败，请手动选中代码复制');
            });
        });
        const close = document.createElement('button');
        close.className = 'desk-tv-source-close';
        close.textContent = '✕';
        close.title = '关闭（Esc）';
        close.addEventListener('click', () => this.closeReadonlySource());
        head.append(title, copy, close);
        const body = document.createElement('div');
        body.className = 'desk-tv-source-body';
        box.append(head, body);
        box.addEventListener('keydown', (event) => {
            if (event.key === 'Escape') this.closeReadonlySource();
        });
        this.element.appendChild(box);
        this.sourceView = box;
        const editor = new CodeEditor({
            parent: body,
            value: text || '（没有源码）',
            theme: this._themeName(),
            readOnly: true,
        });
        void editor.mount();
        (this.element as unknown as { _sourceEditor?: CodeEditor })
            ._sourceEditor = editor;
    }


    /** 线条 key → 指标 source（`tv:MACD:trend` → `tv:MACD`）✓
     *
     * 后端 `/api` 的指标 key 有几类：`pta_sma:sma`（目录 + 线名）、
     * `tv:MACD:trend`、`pi:分类/文件#名字:line`。以前兜底用
     * `key.split(':')[0]` → 所有 `tv:` / `pi:` 指标都被归成同一个 source，
     * 删除菜单点一个就把整族全删了（用户 2026-11-24 实测 ✗）。
     */
    private _lineSource(item: IndicatorLine): string {
        const source = String(
            (item as unknown as { source?: string }).source || '');
        if (source) return source;
        const key = String(item.key || '');
        const lower = key.toLowerCase();
        if (lower.startsWith('tv:')) {
            return key.split(':').slice(0, 2).join(':');
        }
        if (lower.startsWith('pi:')) {
            return key.split(':').length >= 3
                ? key.slice(0, key.lastIndexOf(':')) : key;
        }
        return key.split(':')[0];
    }

    /** 指标实例：同 key 不同参数用 `#n` 区分 ✓ */
    private _instanceSource(item: IndicatorLine): string {
        // ★ 一个「指标对象」可能有多条线（MACD 的 macd / signal / hist）。
        //   删除菜单必须按**实例**分组，不能按 item.key 每条线一组 ✗
        const source = this._lineSource(item);
        const uid = String((item as unknown as { uid?: string }).uid || '');
        if (uid) return `${source}#${uid}`;
        // 兼容旧 payload：key 末尾的 `#2` 是实例后缀 ✓
        const match = /#([A-Za-z0-9]+)$/.exec(String(item.key || ''));
        return match ? `${source}#${match[1]}` : source;
    }

    /** 删某格的某个指标（`source` = 目录 key，不是线 key ✓） */
    removeIndicator(source: string, cell = 0, identity = ''): void {
        // ★ 后端按 tab key 找图表；格子合约（如 au）不是 tab key ✗
        this.options.onCommand?.('remove_indicator', {
            symbol: this.options.symbol, key: identity || source, cell,
        });
        // 本格立即先撤掉（后端补丁回来后再对齐 ✓）
        const layer = this.layers[cell] || this.indicators;
        try {
            layer.removeSource?.(source);
        } catch { /* ignore */ }
        // 图例 / 隐藏状态用的 `cellItems` 也要同步，否则菜单还列着它 ✗
        const keep = (this.cellItems[cell] || []).filter((item) =>
            identity
                ? this._instanceSource(item) !== identity
                : this._lineSource(item) !== source);
        this.cellItems[cell] = keep;
        if (cell === 0) this.legendItems = keep;
        this._renderLegendRows(cell);
        this._historyCommitSoon();
    }

    /** 「🗑」删除本图全部指标（可指定格；默认当前格）✓ */
    clearIndicators(cell = this.activeCell): void {
        this.options.onCommand?.('remove_indicator', {
            symbol: this.options.symbol, key: '*', cell,
        });
        this.cellItems[cell] = [];
        this.cellStrategy[cell] = '';
        const layer = this.layers[cell] || this.indicators;
        try {
            layer.clear();
        } catch {
            /* ignore */
        }
        if (cell === 0) this.legendItems = [];
        this._renderLegendRows(cell);
        this._syncDeleteButton();
        this._historyCommitSoon();
    }


    /** 隐藏 / 显示当前布局所有格的画线（不删除 ✓） */
    setDrawingsVisible(visible: boolean): void {
        this.drawingsVisible = !!visible;
        this._drawings().setDrawingsVisible(this.drawingsVisible);
        this._syncDeleteButton();
    }

    /** 隐藏 / 显示当前布局所有格的标记 / 图标（含副图 ✓） */

    /** 隐藏 / 显示当前布局所有格的指标线（图例眼睛同步 ✓） */
    setIndicatorsVisible(visible: boolean): void {
        for (let cell = 0; cell < this.cells.length; cell += 1) {
            const hidden = this.cellHidden[cell] || this.hiddenIndicators;
            const layer = this.layers[cell] || this.indicators;
            if (visible) hidden.clear();
            else {
                for (const item of this.cellItems[cell] || []) {
                    hidden.add(String(item.key || ''));
                }
            }
            for (const item of this.cellItems[cell] || []) {
                layer.setVisible(item.key, !!visible);
            }
            this._syncVpOverlay(cell, (this.cellItems[cell] || [])
                .filter((item) => !!visible || !hidden.has(item.key)));
            this._renderLegendRows(cell);
        }
    }

    /** 显示 / 隐藏菜单（对应 TradingView 7.png）✓ */
    openVisibilityMenu(anchor: HTMLElement): void {
        const hasDrawings = this.cells.some((cell) => {
            const box = (cell as unknown as {
                toolBox?: { drawingCount?: () => number } }).toolBox;
            return !!box?.drawingCount?.();
        });
        const hasIndicators = this.cellItems.some((list) => (list || []).length);
        const hasMarkers = this.cells.some((_cell, index) =>
            (this.markerStore[this._markerSymbol(index)] || []).length > 0);
        const items: MenuItem[] = [
            { label: this.drawingsVisible ? '隐藏绘图' : '显示绘图',
              disabled: !hasDrawings,
              run: () => this.setDrawingsVisible(!this.drawingsVisible) },
            { label: this.markersVisible ? '隐藏标记' : '显示标记',
              disabled: !hasMarkers,
              run: () => this.setMarkersVisible(!this.markersVisible) },
            { label: (this.indicatorsHiddenAll() ? '显示指标' : '隐藏指标'),
              disabled: !hasIndicators,
              run: () => this.setIndicatorsVisible(this.indicatorsHiddenAll()) },
            { label: '显示 / 隐藏所有', separator: true,
              disabled: !hasDrawings && !hasIndicators && !hasMarkers,
              run: () => {
                  const allHidden = !this.drawingsVisible
                      && this.indicatorsHiddenAll()
                      && (!hasMarkers || !this.markersVisible);
                  const hide = !allHidden;
                  this.setDrawingsVisible(!hide);
                  this.setIndicatorsVisible(!hide);
                  if (hasMarkers) this.setMarkersVisible(!hide);
              } },
        ];
        showMenuBelow(anchor, items);
    }

    private indicatorsHiddenAll(): boolean {
        let has = false;
        const all = this.cellItems.every((list, cell) => {
            if (!(list || []).length) return true;
            has = true;
            const hidden = this.cellHidden[cell] || this.hiddenIndicators;
            return (list || []).every((item) => hidden.has(item.key));
        });
        return has && all;
    }

    /** 「🧹」清除全部画线（含副图）✓ */
    clearDrawings(): void {
        // ★ 只清**当前格**这个键（合约|周期）：同键的格一起清，
        //   别的合约 / 别的周期的画线不动 ✓
        this._drawings().clear(this._drawingKey());
    }

    /**
     * 工具栏「买卖盘」→ **全局开关**（所有格一起开 / 关）✓
     *
     * 以前它是"整页一个布尔 + 格 1 的节点"，多格时语义错位 ✗。
     * 现在每格一条（图例里带 👁），这个按钮只当"一键全开 / 全关"，
     * 单格显隐走各格的眼睛 ✓（用户 2026-11-03 确认的设计）。
     */
    toggleOrderTicket(visible?: boolean): boolean {
        const next = visible === undefined ? !this.ticketsOn : !!visible;
        this.setTicketVisibleAll(next, true);
        return next;
    }

    /**
     * 一键全开 / 全关（**工具栏「买卖盘」是唯一开关** ✓）
     *
     * 用户 2026-11-04：去掉每格行尾的 👁，布局里所有格统一由工具栏控制
     * （"不用搞那么复杂"）。`notify` 时顺便让后端按格订阅 / 退订盘口 ✓
     */
    setTicketVisibleAll(visible: boolean, notify = false): void {
        this.ticketsOn = !!visible;
        this._ensureCellSettings();
        for (let index = 0; index < this.cells.length; index += 1) {
            const snap = cloneChartSettings(this._cellSnapshot(index));
            snap.tickets = this.ticketsOn;
            this.cellSettings[index] = snap;
        }
        this._ensureTickets();
        for (let index = 0; index < this.cells.length; index += 1) {
            this.ticketVisible[index] = this.ticketsOn;
            this.tickets[index]?.setVisible(this.ticketsOn);
            if (this.ticketsOn) this._applyTicketBook(index);
        }
        this.ticketButton?.classList.toggle('on', this.ticketsOn);
        if (notify) {
            this.options.onTicketAll?.(
                this.ticketsOn,
                this.cellSymbols.map((_symbol, index) => ({
                    cell: index, name: this._ticketName(index),
                })),
            );
        }
    }

    /**
     * 初始状态：买卖盘**一律关闭** ✓
     *
     * 用户 2026-11-05：多布局出图时买卖盘是打开的（上次的开关被恢复了 ✗）
     * → 现在每打开一页图表（含多布局的每一格）都从「关」开始，
     *   要看得显式点工具栏「买卖盘」。
     */
    private _restoreTickets(): void {
        this.ticketsOn = false;
        this._ensureTickets();
        for (let index = 0; index < this.cells.length; index += 1) {
            this.ticketVisible[index] = this.ticketsOn;
            this.tickets[index]?.setVisible(this.ticketsOn);
        }
        this.ticketButton?.classList.toggle('on', false);
    }

    /**
     * 这个盘口补丁是不是**别的格**的（不是当前焦点合约）✓
     *
     * 多布局点格 2 后，若还有格 1 的 `book` 补丁进来，会把右侧面板的
     * 合约 / 五档又改回格 1（用户实测 2026-11-04 ✗）→ 直接丢掉。
     */
    private _isStaleBook(data: { symbol?: string }): boolean {
        const symbol = String((data as { symbol?: string })?.symbol || '');
        if (!symbol) return false;                 // 没写合约 = 本地 / 回放 ✓
        const focus = String(this.tradeSymbol || this.options.symbol || '');
        return !!focus && symbol !== focus;
    }

    /** 买卖盘落盘的键：该格合约（`book_watch` 按格订阅用 ✓） */
    private _ticketName(cell = 0): string {
        return String(this.cellSymbols[cell]
            || this.options.symbol || '');
    }


    /**
     * 买卖盘数据（二级报价 5 档 → 取买一 / 卖一 ✓）
     *
     * 形态和 **minibt 实时图**一致：`买入 | 点差 | 卖出`；
     * 有仓位时变成 `买入 | 点差 | 平仓`（多仓）或 `平仓 | 点差 | 卖出`（空仓）。
     * `cell` 指定时只刷那一格（多布局每格自己的合约 ✓）。
     */
    setTicketBook(data: {
        bids?: Array<{ price?: number | null }>;
        asks?: Array<{ price?: number | null }>;
        symbol?: string;
    }, cell?: number): void {
        const book = {
            bids: (data?.bids || []).slice(0, 5),
            asks: (data?.asks || []).slice(0, 5),
        };
        if (typeof cell === 'number' && Number.isFinite(cell)) {
            const index = this._cellIndex(cell);
            this.ticketBooks[index] = book;
            this._applyTicketBook(index);
            return;
        }
        this._ensureTickets();
        const symbol = String(data?.symbol || '');
        let matched = 0;
        for (let index = 0; index < this.cells.length; index += 1) {
            const name = this._ticketName(index);
            if (symbol && name && name !== symbol) continue;
            // 没写合约（焦点合约）→ 只刷当前焦点格，不能把同一份盘口刷到所有格 ✓
            if (!symbol && index !== this._cellIndex(this.activeCell)) continue;
            this.ticketBooks[index] = book;
            matched += 1;
        }
        if (!matched) return;
        for (let index = 0; index < this.cells.length; index += 1) {
            const name = this._ticketName(index);
            if (symbol && name && name !== symbol) continue;
            if (!symbol && index !== this._cellIndex(this.activeCell)) continue;
            this._applyTicketBook(index);
        }
    }

    private _applyTicketBook(cell: number): void {
        const bar = this.tickets[cell];
        if (!bar) return;
        bar.setDecimals(this.ticketDecimals);
        bar.setBook(this.ticketBooks[cell] || { bids: [], asks: [] });
    }

    /** 外部（二级报价 / 5 档点击）同步价格 → 填进「价格」输入框 ✓ */
    setTicketPrice(price: number | null, force = false): void {
        if (price === null || !Number.isFinite(Number(price))) return;
        this.orderPrice = Number(price);
        // ★ 点二级报价 10 档 → 强制填进**统一交易面板**的价格框（用户要求 ✓）
        this.ticket?.setPriceForce(this.orderPrice);
        void force;
    }

    /**
     * **每格**一条买卖盘：建在图例里（OHLC 行下面、指标行上面）✓
     *
     * 切布局 / 新加格子后调用（`cells` 重建 → 旧的图例节点被卸载，
     * 必须重新挂 ✓，这就是以前"多布局里买卖盘不见了"的根因）。
     */
    /** 买卖盘属于当前显示的图例：经典 → 原生图例；TradingView → 自定义图例 ✓ */
    private _placeTicket(index: number, bar: TicketBar): void {
        if (this.legendStyle === 'tradingview') {
            const block = this.cellLegendTitles[index]?.parentElement;
            const rows = this.cellLegendRows[index];
            if (block && rows) block.insertBefore(bar.element, rows);
            return;
        }
        const cell = this.cells[index] as unknown as {
            legend?: { div?: HTMLElement; seriesContainer?: HTMLElement };
        } | undefined;
        const legendDiv = cell?.legend?.div;
        if (!(legendDiv instanceof HTMLElement)) return;
        const wrapper = cell?.legend?.seriesContainer?.parentNode;
        if (wrapper && wrapper.parentNode === legendDiv) {
            legendDiv.insertBefore(bar.element, wrapper);
        } else {
            legendDiv.appendChild(bar.element);
        }
    }

    private _ensureTickets(): void {
        for (let index = 0; index < this.cells.length; index += 1) {
            const existing = this.tickets[index];
            // `isConnected === false` 才是真的脱落（切布局后旧图例被卸载 ✗）
            const visible = this._cellSnapshot(index).tickets;
            if (existing && existing.element.isConnected !== false) {
                existing.setVisible(visible);
                this._placeTicket(index, existing);
                this._applyTicketBook(index);
                continue;
            }
            const bar = new TicketBar({
                decimals: this.ticketDecimals,
                visible,
                onOrder: (side) => this._ticketClick(side, index),
                title: '买卖盘（工具栏「买卖盘」统一显示 / 隐藏）',
            });
            this.tickets[index] = bar;
            this._placeTicket(index, bar);
            this._applyTicketBook(index);
        }
    }

    /**
     * 买卖盘一点下单（市价 / 目标仓位 ✓）
     *
     * 多头：`买入` 继续加多、`平仓` 全平；空头：`平仓` 全平、`卖出` 继续加空。
     * 手数取**二级报价里的手数**；期货走天勤 `TargetPosTask.set_target_volume` ✓
     */
    private _ticketClick(side: 'buy' | 'sell', cell = 0): void {
        const index = this._cellIndex(cell);
        const qty = this.ticket?.qtyValue() || this.orderQty;
        const symbol = String(this.symbolForCell?.(index)
            || this._ticketName(index) || this.options.symbol || '');
        if (!symbol) return;
        this.options.onCommand?.('ticket_order', {
            symbol, side, qty,
            page: this.options.pageId || '',
            cell: index,
            cell_symbol: symbol,
        });
    }

    /** 轻提示（回放结束等 ✓） */
    toast(text: string): void {
        const tip = document.createElement('div');
        tip.className = 'desk-toast on';
        tip.textContent = text;
        this.element.appendChild(tip);
        window.setTimeout(() => {
            tip.classList.remove('on');
            window.setTimeout(() => tip.remove(), 250);
        }, 2600);
    }

    /** 跨 tab（不同周期）联动：可视**时间区间**变化回调 ✓ */
    onRangeChange: ((from: number, to: number) => void) | null = null;

    /** 外部把时间区间套过来（不同周期也能对齐 ✓） */
    applyTimeRange(from: number, to: number): void {
        const chart = (this.handler as unknown as {
            chart: { timeScale: () => {
                setVisibleRange: Function } } } | null)?.chart;
        if (!chart || !(from < to)) return;
        try {
            this._rangeGuard = true;
            chart.timeScale().setVisibleRange({
                from: from as never, to: to as never,
            });
        } catch {
            /* 数据还没到，忽略 ✓ */
        } finally {
            this._rangeGuard = false;
        }
    }

    private _rangeGuard = false;

    /** 「联动」：多格时间轴 / 十字线同步 ✓ */
    toggleLink(linked?: boolean): boolean {
        this.linked = linked === undefined ? !this.linked : !!linked;
        this._persistLinkEnabled?.();
        this._syncLinkUi?.();
        if (this.linked) this._bindLink();
        return this.linked;
    }

    private _linkBound = false;

    private _linkGuard = false;

    private _linkCycleGuard = false;

    /**
     * 联动**回声保护**（2026-11-03 用户实测 ✗）
     *
     * 以前 `subscribeVisibleLogicalRangeChange` 里直接
     * `setVisibleLogicalRange(range)` 推给别的格 —— A 推 B、B 又推回 A，
     * 无限互推；实时行情每笔都触发**自动滚动**（也走同一个回调），
     * 用户的手动平移立刻被覆盖，两图各自 clamp 到数据右端
     * → 「最新 K 线永远贴右边 + 越拖越放大」✗
     *
     * `_linkApplying`：程序化设置期间不广播；
     * `_linkApplied`：记住每格**被别人推过来**的区间，收到等值回调不再回推 ✓
     */
    private _linkApplying = false;

    private readonly _linkApplied: Array<{ from: number; to: number } | null>
        = [];

    private static _sameRange(a: { from: number; to: number } | null | undefined,
                              b: { from: number; to: number } | null | undefined,
                              epsilon = 1e-3): boolean {
        if (!a || !b) return false;
        return Math.abs(a.from - b.from) <= epsilon
            && Math.abs(a.to - b.to) <= epsilon;
    }

    /**
     * 联动：**时间轴 + 十字线**都同步（多格 / 回放都生效 ✓）
     *
     * LWC 没有「把十字线设到某个时间」的公开 API 之外的办法，
     * 这里用 `setCrosshairPosition(price, time, series)`：
     * 价格取对方格同一时间最近的收盘价（回放时每格数据进度一致 ✓）。
     */
    /** 用户在哪一格操作过 → 那格就是联动的**驱动格** ✓ */
    private _bindLinkDriver(): void {
        this.cells.forEach((handler, index) => {
            const wrapper = (handler as unknown as {
                wrapper?: HTMLElement }).wrapper;
            if (!wrapper || (wrapper as unknown as {
                __pl_link_driver__?: boolean }).__pl_link_driver__) {
                return;
            }
            (wrapper as unknown as { __pl_link_driver__?: boolean })
                .__pl_link_driver__ = true;
            const touch = () => { this._linkDriver = index; };
            ['mouseover', 'wheel', 'pointerdown', 'touchstart'].forEach(
                (type) => wrapper.addEventListener(type, touch, true));
        });
    }

    private _bindLink(): void {
        if (this._linkBound || this.cells.length < 2) return;
        this._linkBound = true;
        if (this._linkDriver >= this.cells.length) this._linkDriver = 0;
        this._bindLinkDriver();
        type Api = {
            timeScale: () => {
                subscribeVisibleTimeRangeChange: Function;
                setVisibleRange: Function;
            };
            subscribeCrosshairMove: Function;
            setCrosshairPosition: Function;
            clearCrosshairPosition?: Function;
        };
        const charts = this.cells.map((handler) => (handler as unknown as {
            chart: Api;
        }).chart);
        const series = this.cells.map((handler) => (handler as unknown as {
            series: unknown;
        }).series);

        charts.forEach((chart, index) => {
            // ① 可视区间：**按时间**同步 ✓
            //   以前同步的是逻辑区间（第几根）：多周期两格根数不同（1 分钟
            //   10000 根 / 5 分钟 2000 根）→ 同一逻辑区间对应**不同时间** ✗
            //   （用户 2026-11-26：联动后两格的时间标签指向不同时刻）
            chart.timeScale().subscribeVisibleTimeRangeChange(
                (range: unknown) => {
                    if (!this.linked || !this._linkDims().range
                            || !range || this._linkApplying) return;
                    // ★ 只有**驱动格**才推送（被裁剪的跟随格不回推 ✗）
                    if (this.cells.length > 1 && index !== this._linkDriver) {
                        return;
                    }
                    // ⚠ 不能按"时间窗"一刀切：拖动时驱动格每帧都发事件，
                    //   320ms 的窗会把**驱动格自己**的后续事件也挡掉 → 跟随格
                    //   停在拖动**中途**的位置（用户 2026-11-27：松手就"弹回"）
                    //   → 只用下面**按格**的 `_linkApplied` 判回声 ✓
                    const value = range as { from?: unknown; to?: unknown };
                    // ★ 优先用**逻辑坐标**换算（时间区间会被 LWC 夹到数据范围内 ✗）
                    const own = (chart.timeScale() as unknown as {
                        getVisibleLogicalRange?: () => {
                            from: number; to: number } | null;
                    }).getVisibleLogicalRange?.();
                    const ownTimes = this._timesOf(index,
                                                   this.cellBars[index] || []);
                    let from = own
                        ? ChartPage._logicalToTime(ownTimes, own.from) : NaN;
                    let to = own
                        ? ChartPage._logicalToTime(ownTimes, own.to) : NaN;
                    if (!Number.isFinite(from) || !Number.isFinite(to)) {
                        // ★ 时间轴压缩：range 是画布时间 → 换回真实时间 ✓
                        from = this._toRealTime(index,
                            ChartPage._timeValue(value.from));
                        to = this._toRealTime(index,
                            ChartPage._timeValue(value.to));
                    }
                    if (!Number.isFinite(from) || !Number.isFinite(to)) return;
                    // ★ 这是我们刚推给这一格的区间（回声）→ 不再回推 ✗
                    const applied = this._linkApplied[index];
                    if (ChartPage._sameRange({ from, to }, applied)) {
                        return;
                    }
                    if (applied) {
                        const span = Math.max(1, to - from);
                        const bars = this.cellBars[index] || [];
                        const step = bars.length > 1
                            ? Math.abs(ChartPage._timeValue(
                                bars[bars.length - 1].time)
                                - ChartPage._timeValue(bars[0].time))
                                / Math.max(1, bars.length - 1)
                            : 0;
                        const tolerance = Math.max(span * 0.02, step * 1.5, 1);
                        if (Math.abs(from - applied.from) <= tolerance
                            && Math.abs(to - applied.to) <= tolerance) {
                            return;
                        }
                    }
                    this._linkApplying = true;
                    this.linkEchoUntil = Date.now() + 320;
                    try {
                        charts.forEach((other, otherIndex) => {
                            if (otherIndex === index) return;
                            this._linkApplied[otherIndex] = { from, to };
                            // ★ 用**逻辑坐标**推：`setVisibleRange` 会被夹到数据
                            //   范围内（右端贴最后一根 ✗），逻辑坐标可以超出 → 留白一致 ✓
                            try {
                                const barsNow = this.cellBars[otherIndex] || [];
                                const timesNow = this._timesOf(otherIndex,
                                                               barsNow);
                                const lf = ChartPage._timeToLogical(timesNow, from);
                                const lt = ChartPage._timeToLogical(timesNow, to);
                                const scale = other.timeScale() as unknown as {
                                    setVisibleLogicalRange?: (range: {
                                        from: number; to: number }) => void;
                                };
                                if (lf !== null && lt !== null && lt > lf
                                    && scale.setVisibleLogicalRange) {
                                    scale.setVisibleLogicalRange(
                                        { from: lf, to: lt });
                                } else {
                                    other.timeScale().setVisibleRange(
                                        { from: value.from, to: value.to });
                                }
                            } catch {
                                /* ignore */
                            }
                            // ★ 读回实际生效的区间（目标数据不够会被裁剪）✓
                            try {
                                const applied = (other.timeScale() as unknown as {
                                    getVisibleRange?: () => {
                                        from?: unknown; to?: unknown;
                                    } | null;
                                }).getVisibleRange?.();
                                if (applied) {
                                    // ★ 回读的是画布时间 → 换回真实时间 ✓
                                    const aFrom = this._toRealTime(
                                        otherIndex,
                                        ChartPage._timeValue(applied.from));
                                    const aTo = this._toRealTime(
                                        otherIndex,
                                        ChartPage._timeValue(applied.to));
                                    if (Number.isFinite(aFrom)
                                        && Number.isFinite(aTo)) {
                                        this._linkApplied[otherIndex] = {
                                            from: aFrom, to: aTo };
                                    }
                                }
                            } catch {
                                /* ignore */
                            }
                        });
                    } finally {
                        this._linkApplying = false;
                    }
                });
            // ★ 跨周期联动：把**时间区间**广播给别的 tab ✓
            (chart.timeScale() as unknown as {
                subscribeVisibleTimeRangeChange?: Function;
            }).subscribeVisibleTimeRangeChange?.((range: {
                from?: unknown; to?: unknown;
            } | null) => {
                if (!this.linked || !this._linkDims().range
                        || this._rangeGuard || !range) return;
                const from = Number(range.from);
                const to = Number(range.to);
                if (!Number.isFinite(from) || !Number.isFinite(to)) return;
                this.onRangeChange?.(from, to);
            });
            // ② 十字线同步（回放时也会走这里 ✓）
            chart.subscribeCrosshairMove((param: Record<string, unknown>) => {
                if (!this.linked || !this._linkDims().crosshair
                        || this._linkGuard || !param) return;
                // ★ 时间轴压缩：画布时间 → 真实时间（兄弟格按真实时间查表 ✓）
                const linkRaw = param.time;
                const time = (linkRaw !== null && linkRaw !== undefined
                    && Number.isFinite(Number(linkRaw))
                    ? this._toRealTime(index, Number(linkRaw))
                    : linkRaw) as never;
                const sourceSeries = param.seriesData;
                let sourcePrice: number | null = null;
                try {
                    const point = (sourceSeries as Map<unknown, unknown> | undefined)
                        ?.get?.(series[index]) as { close?: unknown; value?: unknown }
                        | undefined;
                    const raw = Number(point?.close ?? point?.value);
                    if (Number.isFinite(raw)) sourcePrice = raw;
                } catch { sourcePrice = null; }
                if (sourcePrice === null) {
                    sourcePrice = this._priceAt(index, time);
                }
                this._linkGuard = true;
                try {
                    charts.forEach((other, otherIndex) => {
                        if (otherIndex === index) return;
                        if (time === undefined || time === null) {
                            other.clearCrosshairPosition?.();
                            return;
                        }
                        // ★ 同品种 → 用源格精确价格；不同品种 → 只按时间对齐
                        //   （价格取对方该时间的自身价格）✓
                        const same = this._crosshairLinkMode(
                            String(this.cellSymbols?.[index] || ''),
                            String(this.cellSymbols?.[otherIndex] || ''))
                            === 'price';
                        const price = this._priceAt(otherIndex, time);
                        const shown = same && sourcePrice !== null
                            ? sourcePrice : price;
                        if (shown === null) {
                            other.clearCrosshairPosition?.();
                            return;
                        }
                        // ★ 时间轴压缩：`time` 是真实时间 → 换**对方格**的画布时间 ✓
                        other.setCrosshairPosition(
                            shown, this._toChartTime(
                                otherIndex, Number(time)) as never,
                            series[otherIndex]);
                    });
                } catch {
                    /* ignore */
                } finally {
                    this._linkGuard = false;
                }
            });
            // ③ 点击 K 线 / 时间轴 → 兄弟格跳到并居中同一时间 ✓
            try {
                (chart as unknown as {
                    subscribeClick?: (cb: (param: Record<string, unknown>)
                        => void) => void;
                }).subscribeClick?.((param) => {
                    if (!this.linked || !this._linkDims().time || !param) return;
                    const rawClick = ChartPage._timeValue(param.time);
                    // ★ 时间轴压缩：画布时间 → 真实时间 ✓
                    const time = Number.isFinite(rawClick)
                        ? this._toRealTime(index, rawClick) : rawClick;
                    if (Number.isFinite(time)) {
                        this._syncTimeClick?.(index, time);
                    }
                });
            } catch { /* ignore */ }
        });
    }

    /** **逻辑坐标 → 时间**（可超出两端 → 按**最近一段**步长外推 ✓） */
    private static _logicalToTime(times: number[], logical: number): number {
        if (!times.length || !Number.isFinite(logical)) return NaN;
        const count = times.length;
        const first = times[0];
        const last = times[count - 1];
        // ★ 夜盘跳空时全局平均步长 ≠ 真实步长 → 外推用最近那一段 ✓
        const lastStep = (count > 1 ? last - times[count - 2] : 60) || 60;
        const firstStep = (count > 1 ? times[1] - first : 60) || 60;
        if (logical <= 0) return first + logical * firstStep;
        if (logical >= count - 1) {
            return last + (logical - (count - 1)) * lastStep;
        }
        const base = Math.floor(logical);
        const frac = logical - base;
        const t0 = times[base];
        const t1 = times[Math.min(count - 1, base + 1)];
        return t0 + (t1 - t0) * frac;
    }

    /** 这一格的时间轴缓存（联动每帧都要用 ✓） */
    private readonly _timeAxis: Array<{ bars?: ChartBar[]; times: number[] }> = [];

    private _timesOf(cell: number, bars: ChartBar[]): number[] {
        const slot = this._timeAxis[cell];
        if (slot && slot.bars === bars && slot.times.length === bars.length) {
            return slot.times;
        }
        const times = bars.map((bar) => ChartPage._timeValue(bar.time));
        this._timeAxis[cell] = { bars, times };
        return times;
    }

    /** `time` → **逻辑坐标**（第几根，可带小数；允许超出两端 → 保留留白 ✓） */
    private static _timeToLogical(times: number[], time: number): number | null {
        if (!times.length || !Number.isFinite(time)) return null;
        const first = times[0];
        const last = times[times.length - 1];
        if (!Number.isFinite(first) || !Number.isFinite(last)) return null;
        // ★ 外推用**最近一段**的步长（夜盘跳空时全局平均会算偏 ✗）
        const firstStep = (times.length > 1 ? times[1] - first : 60) || 60;
        const lastStep = (times.length > 1 ? last - times[times.length - 2] : 60)
            || 60;
        if (time <= first) return -(first - time) / (firstStep || 1);
        if (time >= last) {
            return (times.length - 1) + (time - last) / (lastStep || 1);
        }
        let lo = 0;
        let hi = times.length - 1;
        while (lo < hi) {
            const mid = (lo + hi) >> 1;
            if (times[mid] < time) lo = mid + 1; else hi = mid;
        }
        const i = Math.max(1, Math.min(lo, times.length - 1));
        const span = (times[i] - times[i - 1]) || 1;
        return (i - 1) + (time - times[i - 1]) / span;
    }

    /** LWC 的 `time` → epoch 秒（数字 / 业务日对象都认 ✓） */
    private static _timeValue(raw: unknown): number {
        if (typeof raw === 'number') return raw;
        if (typeof raw === 'string') {
            const parsed = Date.parse(raw);
            return Number.isFinite(parsed) ? Math.floor(parsed / 1000) : NaN;
        }
        if (raw && typeof raw === 'object') {
            const day = raw as { year?: number; month?: number; day?: number };
            if (day.year && day.month && day.day) {
                return Date.UTC(day.year, day.month - 1, day.day) / 1000;
            }
        }
        return NaN;
    }

    /** 第 N 格在某个时间点的收盘价（没有就取最近一根 ✓） */
    private _priceAt(index: number, time: unknown): number | null {
        const bars = this.cellBars[index] || [];
        if (!bars.length) return null;
        let best: ChartBar | null = null;
        let bestDelta = Infinity;
        for (const bar of bars) {
            const delta = Math.abs(Number(bar.time) - Number(time));
            if (delta < bestDelta) {
                bestDelta = delta;
                best = bar;
            }
        }
        return best ? Number(best.close) : null;
    }

    /** 「持仓线」开关（工具栏 / 旧全局入口 → 应用到所有格）✓ */
    togglePositionLine(visible?: boolean): boolean {
        const next = visible === undefined
            ? !this._cellSnapshot(this.activeCell).positionLine : !!visible;
        this.globalDefaults = normalizeChartSettingsSnapshot({
            ...this.globalDefaults, positionLine: next,
        }, this.globalDefaults);
        this._ensureCellSettings();
        for (let cell = 0; cell < this.cells.length; cell += 1) {
            const snap = cloneChartSettings(this._cellSnapshot(cell));
            snap.positionLine = next;
            this.cellSettings[cell] = snap;
        }
        this._applyAllCellSettings();
        return next;
    }

    // ------------------------------------------------------------- 布局对话框
    /** 当前布局保存载荷（保存布局 / 关闭时覆盖原布局 / 工作区恢复）✓ */
    private _layoutCellsPayload(): Array<Record<string, unknown>> {
        return this.cellSymbols.map((symbol, index) => {
            const layer = this.layers[index] || this.indicators;
            const hidden = this.cellHidden[index] || this.hiddenIndicators;
            const rows = (this.cellItems[index] || []) as
                unknown as Array<Record<string, unknown>>;
            // ★ 布局里必须存**指标级** key（`tqta_BOLL` / `KDJ` / `tv:X`），
            //   不能存逐线条的 key（`tqta_BOLL:mid` / `KDJ_K`）——
            //   后端应用布局时按目录 key 算指标，线条 key 算不出来 →
            //   加载布局后整页只有 K 线、没有指标（用户 2026-12-17 实测 ✗）。
            //   样式取该指标**第一条线**的（颜色 / 显隐）✓
            const indicators = this._workspaceIndicators(index).map((entry) => {
                const first = rows.find((item) =>
                    this._lineSource(item as never) === entry.key) || {};
                const lineKey = String(first.key || '');
                const style = (layer?.styleOf?.(lineKey) || {}) as
                    Record<string, unknown>;
                return {
                    ...first,
                    ...style,
                    key: entry.key,
                    params: { ...(entry.params || {}) },
                    visible: style.visible !== undefined
                        ? style.visible
                        : (hidden.has(lineKey) ? false
                            : first.visible !== false),
                };
            });
            return {
                symbol,
                settings: cloneChartSettings(this._cellSnapshot(index)),
                indicators,
                // ★ 这一格**当前可视的 K 线根数**（按根数存，不按时间 ✓）
                visibleBars: this.visibleBarsOf(index),
                // ★ A1 窗格锁定（随布局持久化 ✓）
                locked: this.isCellLocked(index),
            };
        });
    }



    /** 关闭程序时用：把当前状态写回已打开的布局（覆盖原布局）✓ */
    layoutSavePayload(local = false): Record<string, unknown> | null {
        const bound = this.boundLayout();
        if (!bound) return null;
        return {
            symbol: this.options.symbol, page: this.pageId || '',
            name: bound.name, key: bound.key, local: !!local,
            cols: this.layout.cols, rows: this.layout.rows,
            cycle: this.cycle, cells: this._layoutCellsPayload(),
        };
    }

    /** 「保存布局」对话框 ✓ */
    openSaveLayout(): void {
        if (!this.saveLayoutDialog) {
            this.saveLayoutDialog = new SaveLayoutDialog();
            this.saveLayoutDialog.setTheme(
                this._themeName());
            this.saveLayoutDialog.onSaveCallback = (name, opts) => {
                const cells = this._layoutCellsPayload();
                // ★ 保存布局（另存为）时也把右侧栏状态存下来 ✓
                this.saveSidePanel?.();
                this.options.onCommand?.('layout_save', {
                    symbol: this.options.symbol, name, cells,
                    page: this.pageId || '',
                    // ★ 布局 = 工作区：默认连当前主题一起存
                    //   （对话框里勾掉「记住当前主题」→ withTheme:false ✓）
                    withTheme: opts?.withTheme !== false,
                });
            };
        }
        const cols = this.layout.cols;
        const rows = this.layout.rows;
        const names: Record<string, string> = {
            '1x1': '单图', '2x1': '左右两图', '1x2': '上下两图',
            '2x2': '四图',
        };
        this.saveLayoutDialog.open({
            shape: names[`${cols}x${rows}`] || `${cols}×${rows}`,
            cycle: this.cycleLabel?.textContent || String(this.cycle),
            symbols: this.cellSymbols.slice(),
            existing: this.layouts.map((row) => String(row.name || '')),
            theme: String(this._themeName() || ''),
        });
    }

    /** 关闭程序 / 页签右键「保存当前布局」：覆盖当前绑定的布局 ✓ */
    saveBoundLayout(): boolean {
        const payload = this.layoutSavePayload(false);
        if (!payload) {
            this.openSaveLayout();
            return false;
        }
        // ★ 保存布局时顺手把「右侧栏开着哪一页」也存下来 ✓（用户 2026-12-26）
        this.saveSidePanel?.();
        this.options.onCommand?.('layout_save', payload);
        return true;
    }

    /** 「布局管理」对话框 ✓ */
    openLayoutManager(): void {
        if (!this.layoutManager) {
            this.layoutManager = new LayoutManager();
            this.layoutManager.setTheme(
                this._themeName());
            this.layoutManager.onApplyCallback = (key) => {
                this.options.onCommand?.('layout_apply', {
                    symbol: this.options.symbol, key,
                    page: this.pageId || '',
                });
            };
            this.layoutManager.onDeleteCallback = (key) => {
                this.options.onCommand?.('layout_delete', { key, local: false });
            };
            this.layoutManager.onFavoriteCallback = (key, on) => {
                this.options.onCommand?.('layout_favorite', {
                    key, on, local: false,
                });
            };
            this.layoutManager.onEditCallback = (row) => {
                this.openLayoutParams(row as unknown as
                    Record<string, unknown>);
            };
            this.layoutManager.onExportCallback = () => {
                this.options.onCommand?.('layouts_export', { local: false });
            };
            this.layoutManager.onImportCallback = (text) => {
                this.options.onCommand?.('layouts_import', { text,
                                                              local: false });
            };
        }
        // ★ 先把手上那份列表喂进去（后端回包晚到 / 丢了也不会是空的 ✓
        //   用户 2026-12-24：保存了布局，可布局管理里看不到）
        this.layoutManager.setRows(this.layouts as never);
        this.layoutManager.open();
        this.options.onCommand?.('layouts', { local: false });
    }

    /** 编辑某个布局的指标参数（✎）✓ */
    openLayoutParams(row: Record<string, unknown>): void {
        if (!this.layoutParams) {
            this.layoutParams = new LayoutParamsDialog();
            this.layoutParams.setTheme(
                this._themeName());
            this.layoutParams.onSaveCallback = (cells) => {
                this.options.onCommand?.('layout_update', {
                    key: row.key, cells, local: false,
                });
            };
        }
        this.layoutParams.open(String(row.name || row.key),
                               (row.cells || []) as never);
    }

    /** 后端 `{type:'layouts'}` ✓ */
    setLayouts(items: Array<Record<string, unknown>>,
               exportText = ''): void {
        this.layouts = items || [];
        this.layoutManager?.setExportText(exportText);
        this.layoutManager?.setRows(this.layouts as never);
    }

    /** 「布局 ▾」：已保存布局快速切换 ✓ */
    /**
     * 布局菜单（P27 四合一 ✓）
     *
     * ```
     * 单图 / 左右两图 / 四图          ← 预设（当前那个打 ✓）
     * ── 已保存的布局 ›  收藏的 / 全部  ← 二级菜单
     * ── 保存当前布局…
     * 布局管理…
     * 导出 / 导入布局…
     * ```
     */
    /** 布局按钮：显示当前布局的小图标（不再显示文字 ✓） */
    private _syncLayoutButton(): void {
        if (this.layoutIcon) {
            this.layoutIcon.innerHTML = layoutIconSvg(
                this.spec || TV_LAYOUTS[0]);
        }
        this.layoutButton?.classList.toggle('on', this.cells.length > 1);
    }

    openLayoutMenu(anchor: HTMLElement): void {
        const saved = this.layouts.map((row) => {
            const count = Number(row.count || (Number(row.cols || 1)
                * Number(row.rows || 1)));
            const cycle = Number(row.cycle || 60);
            const desc = String(row.desc || '').trim();
            return {
                label: `${row.name || row.key}`
                    + (row.favorite ? '  ★' : '')
                    + layoutThemeTag(row.theme)
                    + (desc ? `   ${desc.slice(0, 80)}`
                        : `   ${count}格 · ${cycleLabel(cycle)}`),
                disabled: !!this.strategyCells
                    && count < this.strategyCells,
                run: () => this.options.onCommand?.('layout_apply', {
                    symbol: this.options.symbol, key: row.key,
                    page: this.pageId || '',
                }),
            };
        });
        openLayoutPicker(anchor, {
            layouts: TV_LAYOUTS,
            currentKey: this.spec?.key || '',
            strategyCells: this.strategyCells || 0,
            saved,
            actions: [
                { label: '保存当前布局…', run: () => this.openSaveLayout() },
                { label: '布局管理…', run: () => this.openLayoutManager() },
                { label: '导出布局到文件…',
                  run: () => this.options.onCommand?.('layouts_export', {}) },
                { label: '从文件导入布局…',
                  run: () => this.options.onCommand?.('layouts_import', {}) },
            ],
            onPick: (spec) => {
                this._historyTouch();
                this.setLayoutSpec(spec);
                this._historyCommitSoon();
            },
        });
    }

    // ------------------------------------------------------------- 无限历史
    /** 订阅可视范围：贴到左边就请求更早的 K 线（`history_load` ✓） */
    private _bindHistory(handler: unknown): void {
        const chart = (handler as unknown as {
            chart?: { timeScale?: () => {
                subscribeVisibleLogicalRangeChange?: (fn: () => void) => void;
            } };
        }).chart;
        const scale = chart?.timeScale?.();
        scale?.subscribeVisibleLogicalRangeChange?.(() => {
            this._maybeHistory();
            // ★ 所有线标签（持仓 / 挂单 / 预警）一起跟着缩放平移 ✓
            this._scheduleLineBadges();
        });
    }

    /** 视窗接近最左边（<= 3 根）→ 要一批历史（500ms 节流 ✓） */
    private _maybeHistory(): void {
        if (this.historyLoading || this.historyExhausted || this.replaying) return;
        if (Date.now() < this.historyGrace) return;      // 打开后的宽限期 ✓
        if (Date.now() - this.historyAt < 500) return;
        const chart = (this.handler as unknown as {
            chart?: { timeScale?: () => {
                getVisibleLogicalRange?: () => { from: number; to: number } | null;
            } };
        } | null)?.chart;
        const range = chart?.timeScale?.()?.getVisibleLogicalRange?.();
        if (!range || range.from > 3) return;
        const bars = this.cellBars[0] || [];
        const first = bars.length ? Number(bars[0].time) : 0;
        if (!first) return;
        this.historyAt = Date.now();
        this.historyLoading = true;
        this.options.onCommand?.('history_load', {
            symbol: this.options.symbol, cell: 0, before: first, page: 500,
        });
    }

    /** 后端补来一批更早的 K 线 → 前插并保持当前视窗 ✓ */
    prependHistory(bars: ChartBar[], exhausted = false, cell = 0): void {
        const targetCell = Math.max(0, Math.min(Number(cell) || 0,
            Math.max(0, this.cells.length - 1)));
        this._navHistoryExhausted = !!exhausted;
        if (targetCell === 0) {
            this.historyLoading = false;
            this.historyExhausted = !!exhausted;
        }
        const list = (bars || []).slice();
        if (!list.length) {
            if (targetCell === 0) this.historyExhausted = true;
            this._navHistoryExhausted = true;
            this._resumePendingNavigation?.();
            return;
        }
        const current = this.cellBars[targetCell] || [];
        const firstTime = current.length ? Number(current[0].time) : Infinity;
        const older = list.filter((bar) => Number(bar.time) < firstTime);
        if (!older.length) {
            if (targetCell === 0) this.historyExhausted = true;
            this._navHistoryExhausted = true;
            this._resumePendingNavigation?.();
            return;
        }
        const handler = (this.cells[targetCell] || this.handler) as unknown as {
            chart?: { timeScale?: () => {
                getVisibleLogicalRange?: () => { from: number; to: number } | null;
                setVisibleLogicalRange?: (range: { from: number; to: number }) => void;
            } };
        } | null;
        const scale = handler?.chart?.timeScale?.();
        const range = scale?.getVisibleLogicalRange?.();
        this.cellBars[targetCell] = older.concat(current);
        if (targetCell === 0 && !this.replaying) {
            this.bars = this.cellBars[targetCell];
        }
        this._applyCellBars(targetCell);
        // 视窗整体右移「新增根数」，用户看到的位置不变 ✓
        if (range && scale?.setVisibleLogicalRange) {
            const added = this.cellBars[targetCell].length - current.length;
            try {
                scale.setVisibleLogicalRange({
                    from: range.from + added, to: range.to + added,
                });
            } catch {
                /* ignore */
            }
        }
        // A3：如果之前有「跳转到指定日期」等待历史 → 数据到位后继续定位 ✓
        this._resumePendingNavigation?.();
    }

    // ------------------------------------------------------------- 回放交易 / 视窗
    /** 记住每格当前的可视范围（进回放前调 ✓） */
    private _saveViewRanges(): void {
        this.savedRanges = this.cells.map((handler) => {
            const scale = (handler as unknown as {
                chart?: { timeScale?: () => {
                    getVisibleLogicalRange?: () =>
                        { from: number; to: number } | null;
                } };
            }).chart?.timeScale?.();
            try {
                const range = scale?.getVisibleLogicalRange?.();
                return range ? { from: range.from, to: range.to } : null;
            } catch {
                return null;
            }
        });
    }

    /** 退出回放后恢复可视范围（等后端把实时 K 线推下来再套 ✓） */
    private _restoreViewRangesSoon(): void {
        const apply = () => this._restoreViewRanges();
        const raf = (globalThis as unknown as {
            requestAnimationFrame?: (cb: () => void) => number;
        }).requestAnimationFrame;
        if (typeof raf === 'function') raf(() => raf(apply));
        else window.setTimeout(apply, 120);
        window.setTimeout(apply, 800);     // 后端补丁晚到也兜一次 ✓
    }

    private _restoreViewRanges(): void {
        const saved = this.savedRanges;
        if (!saved.length) return;
        this.cells.forEach((handler, index) => {
            const range = saved[index];
            if (!range) return;
            const scale = (handler as unknown as {
                chart?: { timeScale?: () => {
                    setVisibleLogicalRange?: (
                        r: { from: number; to: number }) => void;
                } };
            }).chart?.timeScale?.();
            try {
                scale?.setVisibleLogicalRange?.(range);
            } catch {
                /* ignore */
            }
        });
    }

    /**
     * 统一交易面板：持仓 / 委托右侧（本地模拟 + 天勤模拟 + 实盘共用 ✓）
     *
     * * 回放（`replaying=true`）→ `replay_order` / `replay_action`
     *   （本地模拟账户，价格跟随回放 K 线收盘价 ✓）；
     * * 实时 → `place_order`（限价买入 / 卖出 / 平仓）+ `account_action`
     *   （主价平仓 / 反手 / 撤单）；
     * * 实盘账户 → 下单前**二次确认**（`trading_state.real` ✓）。
     */
    private _ensureDockTicket(replaying = false): void {
        if (!this.ticket) {
            this.tradeSymbol = this.options.symbol;
            const stock = /^(SH|SZ|HK|US|JP)\./i.test(this.tradeSymbol);
            this.ticket = buildReplayTicket({
                title: '交易',
                symbol: this.tradeSymbol,
                qtyLabel: stock ? '股数' : '手数',
                qtyDefault: stock ? 100 : 1,
                searchable: true,
                onSearch: () => this.openSymbolSearch('trade'),
                onLockChange: (locked) => {
                    this.tradeLocked = locked;
                    this.ticket?.setInfo(locked
                        ? '已锁定：不会跟随图表点击切换标的'
                        : '未锁定：跟随最后点击的图表切换标的');
                },
                onOrder: (order) => {
                    // ★ 快期四按钮：方向 + 开平 + 实际手数都由按钮决定 ✓
                    const payload = {
                        symbol: this.tradeSymbol || this.options.symbol,
                        side: order.side,
                        offset: order.offset,
                        volume: order.volume,
                        qty: order.volume,
                        price: this.ticket?.priceValue() || 0,
                        // ★ 下单要带**页 + 格**：账户是「按页 / 按格」切的，
                        //   同合约多页 / 多格时后端靠它找对账户
                        //   （只给 symbol 会落到规范页的账户 ✗ 用户 2026-11-22）
                        page: this.pageId,
                        cell: this.activeCellIndex,
                    };
                    if (this.replaying) {
                        this.options.onCommand?.('replay_order', payload);
                        return;
                    }
                    const label = ct(order.label);
                    const priceText = payload.price
                        ? `@ ${payload.price}` : ct('@ 对手价');
                    if (this.accountReal && !window.confirm(ctf(
                        '【实盘】{v1} {v2} {v3} 手 {v4}\n\n确认下单？',
                        { v1: label, v2: payload.symbol,
                          v3: payload.qty, v4: priceText }))) {
                        return;
                    }
                    this.options.onCommand?.('place_order', payload);
                },
                onAction: (action) => {
                    const payload = { symbol: this.tradeSymbol
                        || this.options.symbol, action,
                        // ★ 同上：账户按页/格切 → 带上是哪一页哪一格
                        page: this.pageId, cell: this.activeCellIndex };
                    if (this.replaying) {
                        this.options.onCommand?.('replay_action', payload);
                        return;
                    }
                    const names: Record<string, string> = {
                        close_main: '按对手价平掉全部持仓',
                        reverse: '反手（多空反转）',
                        cancel: '撤掉未成交的挂单',
                    };
                    const tip = ct(names[action] || action);
                    if (this.accountReal && !window.confirm(ctf(
                        '【实盘】{v1}：{v2} 确认执行？',
                        { v1: this.options.symbol, v2: tip }))) {
                        return;
                    }
                    this.options.onCommand?.('account_action', payload);
                },
                info: '价格留空=市价；填了价格=限价挂单（等价格触发，图上有线）',
            });
        }
        const ticket = this.ticket;
        ticket.setTitle(replaying ? '本地模拟交易（回放）' : '交易');
        ticket.setSymbol(this.tradeSymbol || this.options.symbol);
        ticket.setInfo(replaying
            ? '回放中按当前 K 线价成交 · 退出回放自动切回天勤账户'
            : '价格留空=市价；填了价格=限价挂单（等价格触发）');
        ticket.setPrice(this._lastPriceValue());
        this.dock.setTicket(ticket.element);
        if (replaying) {
            if (!this.dockVisible) this.toggleDock();
            this.dock.setTab('account');
            this.dock.setTable('positions');
        }
        this._bindTicketPositionQuantity();
    }

    /** 实盘账户（下单前二次确认 ✓） */
    private accountReal = false;

    /** 交易状态（后端 `trading_state` 补丁：是否可交易 / 实盘 ✓） */
    setTradingState(enabled: boolean, real: boolean): void {
        this.accountReal = !!real;
        this.tradeEnabled = !!enabled;
        this._ensureDockTicket(this.replaying);
    }

    /** 已有持仓时把手数默认成持仓量（平仓一键成交 ✓） */
    private _bindTicketPositionQuantity(): void {
        const net = Math.abs(this._ticketNet(0));
        if (net > 0) this.ticket?.setNet(this._ticketNet(0));
    }

    /** 某一格的净仓（买卖盘「平仓」标签用它 ✓） */
    private _ticketNet(cell = 0): number {
        return this.tickets[this._cellIndex(cell)]?.netPosition || 0;
    }

    /** 最后一根收盘价（控件价格输入框的默认值 ✓） */
    private _lastPriceValue(): number | null {
        const bars = this.cellBars[0] || [];
        const tail = bars[bars.length - 1];
        const value = tail ? Number(tail.close) : NaN;
        return Number.isFinite(value) && value > 0 ? value : null;
    }

    /** 第 N 格重新套主题（新建 pane 后必须调用） */
    /** 右键「比例」→ 只改当前格（默认继承全局默认 ✓） */

    /** 主图 stretch = ratio，每个副图 stretch = 1 → 主:副 = ratio:1 ✓ */


    /** 跟随主题：图表 canvas / 副图 / 预警对话框一起换色 ✓ */
    applyTheme(theme: 'light' | 'dark'): void {
        this.options.theme = theme;
        this._syncChartFavoritesToolbar?.();
        this._applyRootStyles(theme);
        const options = chartOptions(theme);
        this._applyLegendColors();          // 图例文字 / 眼睛齿轮描边 ✓
        for (const handler of this.cells) {
            try {
                (handler as unknown as { chart: { applyOptions: Function } })
                    .chart.applyOptions(options);
            } catch {
                /* ignore */
            }
        }
        this.indicators?.applyTheme(theme);
        for (const layer of this.layers) layer.applyTheme(theme);
        this.alertDialog?.setTheme(theme);
        this.symbolSearch?.setTheme(theme);
        this.indicatorPicker?.setTheme(theme);
        this.templatePicker?.setTheme(theme);
        // ★ 布局相关的三个窗口也要跟着换（配色本身已改成 CSS 变量，这里
        //   再调一次是为了让 `data-desk-theme` 与外部注入的 --lg-* 一起刷新 ✓）
        this.saveLayoutDialog?.setTheme(theme);
        this.layoutManager?.setTheme(theme);
        this.layoutParams?.setTheme(theme);
        this.editor?.setTheme(theme);
        this._applyChartType();          // 换主题后重建非蜡烛序列（颜色）✓
        this._applyCrosshairColor();      // 鼠标标签色也跟主题走 ✓
        this._applyChartView();
        this._applyChartExtra();
        const border = (chartOptions(theme).rightPriceScale as {
            borderColor?: string;
        })?.borderColor;
        this.compareSeries.forEach((holder) => holder.setBorderColor?.(border));
    }

    /**
     * 图例（左上角 K 线信息 + 指标标签）的颜色跟着主题走 ✓
     *
     * 以前只在建格时设一次 `style.color` → 切到浅色主题后文字和图标描边
     * 还是 `#d8d9db`（白底上几乎看不见 ✗，用户反馈）。眼睛 / 齿轮 / 收起按钮
     * 都用 `stroke: currentColor`，所以**只改这一处**整套图标就跟着亮 ✓
     */
    private _applyLegendColors(): void {
        const color = chartPalette(this.options.theme || 'graphite').text;
        for (const handler of this.cells) {
            const legend = (handler as unknown as {
                legend?: { div?: HTMLElement; color?: string };
            }).legend;
            const div = legend?.div;
            if (div) {
                div.style.color = color;
                div.style.fontSize = div.style.fontSize || '11.5px';
            }
            if (legend) legend.color = color;
        }
    }

    // ------------------------------------------------------------- 编辑器
    /**
     * 打开底部「代码」编辑器（个人指标 / 策略）✓
     *
     * 底部的「交易账户 / 运行日志」一直是固定的 232px；现在有了编辑器，
     * 面板高度可以**拖着改**（`_ensureDockSplitter`），并记住上次高度 ✓
     */
    /**
     * 「交易/编辑器」按钮：显示 / 隐藏底部面板 ✓
     *
     * 首次显示时高度取**页面高度的 1/3**（以前固定 232px，太矮 ✗）；
     * 用户拖过就记住（`settings.dock_height`）。
     */
    toggleDock(visible?: boolean): boolean {
        const show = visible === undefined ? !this.dockVisible : !!visible;
        this.dockVisible = show;
        this.dock.element.style.display = show ? '' : 'none';
        if (show) {
            (this.dock as unknown as { ensureLoaded?: () => void })
                .ensureLoaded?.();
            this._ensureDockSplitter();
            // ★ 布局高度（`transform: scale()` 下 rect 会跟着放大 ✗）
            const total = this.element.offsetHeight
                || this.element.clientHeight;
            if (!this._dockSized && total > 240) {
                this.dockRatio = 1 / 3;
                this.dockHeight = Math.round(total * this.dockRatio);
                this._dockSized = true;
            }
            this._applyDockRatio(total);
            this.dock.element.style.height = `${this.dockHeight}px`;
            this.dock.setTab(this.dock.currentTab || 'account');
        }
        this._syncToggles();
        this.resize();
        return this.dockVisible;
    }

    /**
     * 惰性创建「代码」编辑器（**第一次切到该页签时才建** ✓）
     *
     * P60 把「编辑器 / 交易」按钮合并后，点合并按钮只是 `toggleDock()`，
     * 不会走 `openEditor()` —— 如果 `dock.onEditorOpen` 在 `openEditor()`
     * 里才接，点「代码」页签就是**空白**（用户实测 ✗）。
     * 所以这里统一成 `_ensureEditor()`，构造时就把回调接好 ✓
     */
    private _ensureEditor(): EditorPanel {
        if (!this.editor) {
            this.editor = createLazyEditorPanel({
                theme: this._themeName(),
                // ★ 图表底部编辑器只做文件编辑：隐藏 PI 交互入口 ✓
                piEnabled: false,
                // ★ 补全 / 悬停要的 LSP 地址（和本地图表页同一套 ✓）
                lsp: () => this.options.lsp?.(),
                // ★ 编辑器「加到图表」必须用**当前**合约（切合约后自动更新）✓
                symbol: () => this.options.symbol,
                formatOnSave: this.editorSettings.editor_format_on_save === true,
                keymap: String(this.editorSettings.editor_keymap || 'default'),
                editorOptions: editorOptionsFromSettings(this.editorSettings),
                onCommand: (cmd: string, payload?: unknown) =>
                    this.options.onCommand?.(cmd, payload),
                onToast: (level: string, text: string) =>
                    this.toastLevel(level, text),
            });
            // ★ 拿不到真实 DOM 也别抛（以前 `dock.editorPane` 是懒加载代理的
            //   「排队函数」→ `.appendChild` 不是函数 → 整个 openEditor 被打断 ✗）
            const pane = this.dock?.editorPane as unknown as HTMLElement | null;
            if (pane && typeof pane.appendChild === 'function') {
                pane.appendChild(this.editor.element);
            } else {
                const host = this.dock?.element as unknown as HTMLElement | null;
                host?.appendChild?.(this.editor.element);
            }
        }
        return this.editor;
    }

    openEditor(): void {
        this._ensureEditor();
        if (!this.dockVisible) this.toggleDock(true);
        this._ensureDockSplitter();
        this.dock.setTab('code');          // → onEditorOpen → editor.show() ✓
        this.resize();
    }

    /** 编辑器相关补丁（`editor_files` / `editor_file` / … ✓） */
    get editorPanel(): EditorPanel | null {
        return this.editor;
    }

    /** 策略实盘状态（运行中 / 停止按钮）→ 转给编辑器面板 ✓
     *
     *  ★ 以前 app.ts 只遍历 LocalChartPage → 看盘窗口的策略实盘按钮永远
     *    不更新、「停止实盘」一直是禁用状态（用户实测 ✗）
     */
    setStrategyLive(patch: Record<string, any>): void {
        this.editorPanel?.setStrategyLive?.(patch);
    }

    /** 收起编辑器（点「编辑器」再点一次 / 关面板 ✓） */
    closeEditor(): void {
        this.editor?.hide();
        this.editorButton?.classList.remove('on');
        if (this.dock.currentTab === 'code') this.dock.setTab('account');
    }

    /** 底部面板「最大化 / 恢复」（隐藏图表区 ✓） */
    toggleDockMaximize(force?: boolean): boolean {
        const next = force === undefined ? !this.dockMaximized : !!force;
        if (next === this.dockMaximized) return this.dockMaximized;
        this.dockMaximized = next;
        const body = this.element.querySelector('.desk-chart-body') as HTMLElement | null;
        // ★ 用户 2026-12-27：最大化底部面板时，工具栏 / 图表 / 底栏一起隐藏；
        //   恢复时三块一起重新显示 ✓
        const toolbar = this.element.querySelector(
            '.desk-chart-toolbar') as HTMLElement | null;
        const bottomBar = (this.bottomBar?.element as HTMLElement | undefined) || null;
        const setChromeVisible = (visible: boolean): void => {
            const display = visible ? '' : 'none';
            for (const node of [toolbar, body, bottomBar]) {
                if (node) node.style.display = display;
            }
        };
        if (next) {
            this.dockRestoreHeight = this.dockHeight;
            this.dockRestoreRatio = this.dockRatio;
            setChromeVisible(false);
            if (this.dockSplitter) this.dockSplitter.style.display = 'none';
            this.dock.element.style.height = 'auto';
            this.dock.element.style.flex = '1 1 auto';
            // ★ 必须能「收缩到父容器高度」：否则代码区把面板顶高、页面被裁剪 ✗
            this.dock.element.style.minHeight = '0';
            this.dock.element.style.overflow = 'hidden';
        } else {
            setChromeVisible(true);
            if (this.dockSplitter) this.dockSplitter.style.display = '';
            this.dock.element.style.flex = '0 0 auto';
            this.dock.element.style.minHeight = '';
            this.dock.element.style.overflow = '';
            this.dockHeight = this.dockRestoreHeight || this.dockHeight;
            this.dockRatio = this.dockRestoreRatio || this.dockRatio;
            this._applyDockRatio();
            this.dock.element.style.height = `${this.dockHeight}px`;
        }
        this.dock.setMaximized(next);
        this.resize();
        return next;
    }

    /** 底部面板与图表之间的**可拖动分隔条** ✓ */
    private _ensureDockSplitter(): void {
        if (this.dockSplitter) return;
        const bar = document.createElement('div');
        bar.className = 'desk-dock-splitter';
        bar.title = '拖动调整下方面板高度（双击恢复默认）';
        this.element.insertBefore(bar, this.dock.element);
        this.dock.element.style.height = `${this.dockHeight}px`;
        this.dock.element.style.flex = '0 0 auto';
        const drag = (event: MouseEvent) => {
            event.preventDefault();
            if (this.dockMaximized) this.toggleDockMaximize(false);
            const startY = event.clientY;
            // ★ 布局尺寸 + 鼠标位移要按**缩放比**换算（transform 下
            //   `clientY` 是视觉像素，而高度是布局像素 ✗）
            const startHeight = this.dock.element.offsetHeight;
            const total = this.element.offsetHeight;
            const move = (moveEvent: MouseEvent) => {
                const delta = (startY - moveEvent.clientY) / this.zoomFactor();
                const next = Math.max(140,
                    Math.min(total * 0.72, startHeight + delta));
                this.dockHeight = Math.round(next);
                this.dockRatio = this.dockHeight / total;
                this.dock.element.style.height = `${this.dockHeight}px`;
                this.resize();
            };
            const up = () => {
                window.removeEventListener('mousemove', move);
                window.removeEventListener('mouseup', up);
                document.body.classList.remove('desk-resizing-dock');
                this.options.onCommand?.('set_setting', {
                    key: 'dock_height', value: this.dockHeight,
                });
                this.resize();
            };
            document.body.classList.add('desk-resizing-dock');
            window.addEventListener('mousemove', move);
            window.addEventListener('mouseup', up);
        };
        bar.addEventListener('mousedown', drag);
        bar.addEventListener('dblclick', () => {
            const total = this.element.offsetHeight
                || this.element.clientHeight || 696;
            this.dockRatio = 1 / 3;
            this.dockHeight = Math.round(total * this.dockRatio);
            this.dock.element.style.height = `${this.dockHeight}px`;
            this.options.onCommand?.('set_setting', {
                key: 'dock_height', value: this.dockHeight,
            });
            this.resize();
        });
        this.dockSplitter = bar;
    }

    /** 带级别的轻提示（编辑器用 ✓） */
    toastLevel(level: string, text: string): void {
        this.toast(text);
        void level;
    }

    /** 二级报价面板：显示 / 隐藏右侧面板（工具栏按钮已移除，右侧 rail 已有） */
    toggleBook(visible?: boolean): boolean {
        this.bookVisible = visible === undefined ? !this.bookVisible : !!visible;
        if (this.bookVisible) {
            (this.book as unknown as { ensureLoaded?: () => void })
                .ensureLoaded?.();
        }
        this.book.element.style.display = this.bookVisible ? '' : 'none';
        this._syncToggles();
        this.sideRail?.syncBookButton?.(this.bookVisible);
        this.resize();
        return this.bookVisible;
    }

    /** 两个开关按钮的选中态（与报价页 chip 同色 ✓） */
    private _syncToggles(): void {
        this.tradeButton?.classList.toggle('on', this.dockVisible);
        this.bookButton?.classList.toggle('on', this.bookVisible);
    }

    /** 预警列表（后端 `{type:'alerts'}` 补丁 → 对话框列表 + 右侧面板 ✓） */
    setAlerts(items: Array<Record<string, unknown>>,
              log: Array<Record<string, unknown>> = []): void {
        this.alertItems = items || [];
        if (Array.isArray(log)) this.alertLog = log;
        this.alertDialog?.setItems(items as never);
        this.sideRail?.setAlerts?.(this.alertItems as never,
            this.alertLog as never);
        this._renderAlertLines();
    }

    /** 仅同步审计 / 触发日志（热力图规则命中数回写，不重建预警列表 ✓） */
    setAlertLog(log: Array<Record<string, unknown>>): void {
        if (!Array.isArray(log)) return;
        this.alertLog = log;
        this.sideRail?.setAlertLogOnly?.(this.alertLog as never);
    }

    /** 右键「清除预警」✓ */
    clearAlerts(): void {
        this.alertItems = [];
        this.alertDialog?.setItems([]);
        this._renderAlertLines();
        this.options.onCommand?.('clear_alerts', {});
    }

    /** 当前图的 LWC canvas（`takeScreenshot()`）—— 失败回 null ✓ */
    private _canvasShot(): HTMLCanvasElement | null {
        try {
            const chart = (this.handler as unknown as {
                chart?: { takeScreenshot?: () => HTMLCanvasElement };
            } | null)?.chart;
            return chart?.takeScreenshot?.() || null;
        } catch {
            return null;
        }
    }

    /** 截图（工具栏按钮）：LWC 自带 `takeScreenshot()` → 直接下 PNG ✓ */
    screenshot(): void {
        const canvas = this._canvasShot();
        if (!canvas) {
            this.toast('当前图表暂不支持截图');
            return;
        }
        const link = document.createElement('a');
        link.download = `${this.options.symbol.replace(/[.\/]/g, '_')}.png`;
        link.href = canvas.toDataURL('image/png');
        link.click();
    }

    /**
     * 截图（PI 工具 `desk_screenshot`）：把 dataURL **发回后端**落盘 ✓
     *
     * 以前只有 `screenshot()`（下载 PNG，QtWebEngine 里点了没反应），
     * 后端工具永远等不到回执 → 「截图超时（前端没响应）」✗
     */
    captureScreenshot(name?: string): void {
        try {
            const canvas = this._canvasShot();
            if (!canvas) {
                this.options.onCommand?.('screenshot', {
                    dataUrl: '', page: this.options.pageId || '',
                    error: '当前图表不支持截图（takeScreenshot 不可用）',
                });
                return;
            }
            this.options.onCommand?.('screenshot', {
                dataUrl: canvas.toDataURL('image/png'),
                page: this.options.pageId || '',
                name: (name && String(name))
                    || `${(this.options.symbol || 'chart')
                        .replace(/[.\/]/g, '_')}.png`,
            });
        } catch (error) {
            this.options.onCommand?.('screenshot', {
                dataUrl: '', page: this.options.pageId || '',
                error: `前端截图出错：${String(error)}`,
            });
        }
    }

    /** 增量合并：把后端 last 点写回本地完整 items（回放 / 下次全量都用 ✓） */
    private _mergeLastItems(target: IndicatorLine[], incoming: IndicatorLine[]): void {
        const byKey = new Map(target.map((item) => [item.key, item]));
        for (const item of incoming) {
            const old = byKey.get(item.key);
            const rows = item.data || [];
            if (!old || !rows.length) continue;
            const data = old.data || (old.data = []);
            // 新 K 线 / 重连缺口可能是 2+ 根，全部合并；不能只吃最后 1 根 ✓
            for (const row of rows) {
                if (!row || row[0] === undefined) continue;
                if (data.length && data[data.length - 1]?.[0] === row[0]) {
                    data[data.length - 1] = row;
                } else if (!data.length
                    || row[0] > (data[data.length - 1]?.[0] ?? 0)) {
                    data.push(row);
                } else {
                    const index = data.findIndex((entry) =>
                        entry?.[0] === row[0]);
                    if (index >= 0) data[index] = row;
                }
            }
        }
    }

    /** 指标线（MA/BOLL 叠主图；MACD/KDJ/RSI 各开一个副图 ✓） */
    setIndicators(payload: IndicatorPayload): void {
        if (this.replaying) {
            // ★ 按 `cell` 找对应格：以前**所有格**都写进第 1 格的回放指标，
            //   第 2 格来回切换回放时图例里的指标就越叠越多（用户实测
            //   2026-11-17 ✗）
            const cell = Math.max(0, Number(payload.cell ?? 0) || 0);
            const target = cell === 0 ? null : this.replayCells[cell];
            if (payload.mode === 'last') {
                if (target) {
                    this._mergeLastItems(target.indicators,
                                         payload.items || []);
                } else {
                    this._mergeLastItems(this.replayIndicators,
                                         payload.items || []);
                    if (this.replayCells[0]) {
                        this.replayCells[0].indicators = this.replayIndicators;
                    }
                }
                this._applyReplayIndicators();
                return;
            }
            // 回放期间后端推来的实时指标是**完整历史**，不能直接铺上去；
            // 只更新回放数据，再按当前可见最后一根切片 ✓
            if (target) {
                target.indicators = payload.items || [];
            } else {
                this.replayIndicators = payload.items || [];
                if (this.replayCells[0]) {
                    this.replayCells[0].indicators = this.replayIndicators;
                }
            }
            this._applyReplayIndicators();
            return;
        }
        // ★ 实时多布局：第 2..N 格的策略线（后端 `cell`）→ 写到对应格 ✓
        if (payload.cell !== undefined && payload.cell !== null) {
            this.setCellIndicators(Number(payload.cell) || 0, payload);
            return;
        }
        this.setCellIndicators(0, payload);
    }

    /** 记录策略需要的最少格数（后端 payload 里的 `strategyContracts` ✓） */
    private _noteStrategyCells(payload: Record<string, unknown>): void {
        if (!('strategy' in payload)) return;
        const name = String(payload.strategy || '');
        const contracts = payload.strategyContracts;
        this.strategyName = name;
        this.strategyPath = String(payload.strategyPath || '');
        if (!name) {
            this.strategyCells = 0;
            return;
        }
        if (Array.isArray(contracts)) {
            this.strategyCells = contracts.length;
        }
    }

    /** 工作区快照（重启恢复：布局 / 合约 / 指标 / 策略 ✓） */
    /**
     * 工作区里的指标：按**实例**去重，并恢复成目录 key（不是线 key）✓
     *
     * `cellItems` 一行是一条线：MACD 有 macd/signal/hist 三行、ADX 有多条线。
     * 直接按行保存会在重启时加同一个指标 N 次（用户 2026-12-12 实测本地
     * 图表 1 个指标变 6 个 ✗）；实时图表用线 key 调 `add_indicator` 还会
     * 被后端判成未知指标 → 一个都不显示 ✗。
     */
    private _workspaceIndicators(cell: number): Array<{
        key: string; params: Record<string, unknown>;
    }> {
        const seen = new Map<string, {
            key: string; params: Record<string, unknown>;
        }>();
        for (const item of this.cellItems[cell] || []) {
            const raw = String(item.key || '');
            if (raw.startsWith('st:') || raw.startsWith('editor:')
                || raw.startsWith('rl:')) continue;
            const source = this._lineSource(item);
            if (!source || source.startsWith('research:')) continue;
            const identity = this._instanceSource(item);
            if (seen.has(identity)) continue;
            seen.set(identity, {
                key: source,
                params: (item.params || {}) as Record<string, unknown>,
            });
        }
        return [...seen.values()];
    }

    workspaceSnapshot(): Record<string, unknown> {
        const linkState = (this.linkStateSnapshot?.() || {}) as {
            linked?: boolean; linkDims?: unknown;
        };
        // ★ 绑定布局的「写回原布局」载荷：算不出来也不能让整页快照失败
        //   （以前这里一抛异常 → 这一页被从工作区里丢掉 → 重启后实时图表
        //   不见了，只剩单图默认页 ✗ 用户 2026-12-17）
        let layoutSave: Record<string, unknown> | null = null;
        if (this.boundLayoutKey) {
            try {
                layoutSave = this.layoutSavePayload();
            } catch { layoutSave = null; }
        }
        return {
            kind: 'chart',
            id: this.pageId || `chart:${this.options.symbol}`,
            symbol: this.options.symbol,
            name: this.options.name || '',
            cycle: this.cycle,
            chartType: String(this.chartType || 'candle'),
            layout: this.spec,
            cells: this.cellSymbols.slice(),
            names: this.cellNames.slice(),
            cycles: this.cellSymbols.map((_item, index) => this.cycleOfCell(index)),
            indicators: this.cellItems.map((_list, cell) =>
                this._workspaceIndicators(cell)),
            researchLayers: this.cellResearch.map((entry, cell) =>
                entry ? { ...entry, cell } : null).filter(Boolean),
            // 比较商品也要跟着工作区走；只存配置，重启后重新向后端要 K 线 ✓
            // 左上角「⋯」菜单状态也跟着工作区保存（含背景色调）✓
            view: this.chartView,
            extra: this.chartExtra,
            cellSettings: this.cellSettings.map((snap) =>
                cloneChartSettings(snap)),
            cellCustom: this.cellCustom.slice(),
            // ★ 每格可视 K 线根数（重启后还原同一个视窗 ✓）
            visibleBars: this.cellSymbols.map(
                (_symbol, index) => this.visibleBarsOf(index)),
            // ★ A1/A2：每格锁定状态 + 联动维度（随工作区持久化 ✓）
            cellLocked: this.cellSymbols.map(
                (_symbol, index) => this.isCellLocked(index)),
            linked: linkState.linked !== false,
            linkDims: linkState.linkDims,
            layoutKey: this.boundLayoutKey || undefined,
            layoutName: this.boundLayoutName || undefined,
            layoutSave,
            markers: this.markerStore,
            compare: this.compareInfo.map((info) => info ? {
                symbol: info.symbol,
                name: info.name || '',
                cycle: info.cycle || 0,
                mode: info.mode || 'price',
            } : null),
            strategy: {name: this.strategyName, path: this.strategyPath},
        };
    }

    /** 第 N 格的指标（后端 `{type:'indicator', cell:n}` ✓） */
    setCellIndicators(index: number, payload: IndicatorPayload): void {
        // ★ 「加载了策略」时的最少格数（布局菜单据此禁用更小的布局 ✓）
        this._noteStrategyCells(payload as unknown as Record<string, unknown>);
        const cell = Math.max(0, Math.min(Number(index) || 0,
                                         Math.max(0, this.layers.length - 1)));
        if (payload.mode !== 'last') this._setIndicatorErrors?.(cell, payload);
        const researchLayers = (payload as unknown as {
            researchLayers?: Array<Record<string, unknown>>;
        }).researchLayers;
        if (Array.isArray(researchLayers)) {
            this.cellResearch[cell] = researchLayers.length
                ? { ...researchLayers[0] } : null;
        }
        const layer = this.layers[cell] || this.indicators;
        let items = (payload.items || []) as IndicatorLine[];
        if (payload.mode === 'last') {
            const current = this.cellItems[cell] || [];
            this._mergeLastItems(current, items);
            this.cellItems[cell] = current;
            if (cell === 0) this.legendItems = current;
            layer.applyLast({ ...payload, items });
            this._renderLegendRows(cell);
            return;
        }
        if (payload.strategyOnly) {
            // ★ 只换策略线：保留这一格原有的内置 / 个人指标 ✓
            const kept = (this.cellItems[cell] || []).filter((item) => {
                const text = String(
                    (item as unknown as { source?: string }).source
                    || item.key || '');
                return !text.startsWith('editor:');
            });
            items = items.concat(kept);      // 策略线在前、指标在后 ✓
        }
        // ★ 完整库指标（VP / 动态表格）是后台线程算的：同步这一拍
        //   payload.pending=true 时暂时没有它们，不能把上一份 VP/表格删掉
        //   （否则每次新 K 线 VP 都会闪一下 / 看起来“不支持 VP” ✗）。
        // ★ v1.3.7-109：**只保留后端说"还在算"的那些**（`pendingKeys`）——
        //   以前是无条件保留上一份，导致已经删掉的指标（如大写 `tqta_MACD`）
        //   一直挂在图上、而删除菜单里又看不到它 ✗
        const pendingKeys = new Set(
            ((payload as unknown as { pending_keys?: string[] }).pending_keys
                || []).filter(Boolean));
        if (payload.pending) {
            const incoming = new Set(items.map((item) => item.key));
            // ★ 后端 pending_keys 是目录 key（`pta_macd` / `tv:MACD`），
            //   前端线 key 往往带后缀（`pta_macd:macd` / `tv:MACD:macd`）→
            //   要按 key / source / family 一起匹配，否则 pending 期间旧线
            //   被删掉、后台算完又出现 → 副图闪烁 ✗
            const pendingSet = new Set([...pendingKeys].map((key) =>
                String(key || '').toUpperCase()));
            const isPendingItem = (item: {
                key: string; source?: string;
            }): boolean => {
                const key = String(item.key || '');
                const source = String(item.source || '');
                const family = (source || key).split(':')[0];
                return pendingKeys.has(item.key)
                    || pendingSet.has(key.toUpperCase())
                    || (!!source && pendingSet.has(source.toUpperCase()))
                    || (!!family && pendingSet.has(family.toUpperCase()));
            };
            const keep = (this.cellItems[cell] || []).filter((item) =>
                !incoming.has(item.key)
                && (isPendingItem(item)
                    || item.kind === 'vp' || item.kind === 'heatmap'
                    || item.kind === 'table'));
            if (keep.length) items = items.concat(keep);
        }
        // ★ 回放里反复切换时，同一指标会同时以 `tv:X:line` 与 `X.line`
        //   两种 key 口径进来 → 图例出现两行同名指标、图上两套线
        //   （用户实测 2026-11-17 ✗）。同家族只留最后一份 ✓
        items = dedupeIndicatorItems(items);
        this.cellItems[cell] = items;
        if ('strategy' in (payload as unknown as Record<string, unknown>)) {
            this.cellStrategy[cell] = String(
                (payload as unknown as { strategy?: string }).strategy || '');
        }
        if (cell === 0) this.legendItems = items;
        // ★ 隐藏的指标**不再从 items 里删掉**（删了指标标签也会消失 ✗）：
        //   给它们打上 `visible=false`，由图层只隐藏指标线 ✓
        const hidden = this.cellHidden[cell] || this.hiddenIndicators;
        this._ensureCrosshair(cell);      // ★ 表格跟随鼠标依赖它（每格各自 ✓）
        let paneBefore = 0;
        try {
            paneBefore = Number((this.cells[cell] as unknown as {
                chart?: { panes?: () => unknown[] };
            }).chart?.panes?.()?.length || 0);
        } catch { paneBefore = 0; }
        layer.apply({ ...payload, items: this._drawItems(cell, items) });
        let paneAfter = 0;
        try {
            paneAfter = Number((this.cells[cell] as unknown as {
                chart?: { panes?: () => unknown[] };
            }).chart?.panes?.()?.length || 0);
        } catch { paneAfter = 0; }
        // 新建 pane 会使用 LWC 默认分隔线颜色（常为浅灰/白）→ 重套主题
        this._applyPaneTheme(cell);
        this._applyPaneRatioCell(cell);
        this._bindPaneDrawingResolver(cell);
        // 副图出现 / 重排 / 消失时重挂并重画标记（持久化记录按 pane key 找序列 ✓）
        this._syncMarkers(cell);
        this._syncVpOverlay(cell, items.filter((item) => !hidden.has(item.key)));
        this._renderLegendRows(cell);
        // ★ 副图数量没变（只是每秒数据更新）→ 不要重排所有格 chart；
        //   9 格图每秒 resize 全页会像「全局刷新一次」✗ 只在增删副图时 resize ✓
        // ★ pending（完整库指标后台算）期间先不提交：等最终补丁到达再记
        //   一步历史，否则后台算完时操作快照已完成、撤销按钮不亮 ✗
        if (!payload.pending) this._historyCommitSoon();
        if (paneAfter !== paneBefore) this.resize();
    }

    // ------------------------------------------------------------- VP 自绘层
    private readonly vpOverlays: Array<VpOverlay | null> = [];
    private readonly heatOverlays: Array<HeatOverlay | null> = [];

    /** 确保第 N 格有 Liquidity Heatmap 覆盖层（canvas）✓ */
    private _ensureHeatOverlay(cell: number): HeatOverlay | null {
        const existing = this.heatOverlays[cell];
        if (existing) return existing;
        const chart = (this.handler as unknown as {
            chart?: unknown } | null)?.chart;
        if (!chart) return null;
        const host = cell === 0 ? this.host : this.subHost;
        const overlay = new HeatOverlay(host, chart as never,
            () => this.options.theme || 'graphite');
        this.heatOverlays[cell] = overlay;
        this._syncOverlayTimeMaps(cell);
        overlay.resize();
        return overlay;
    }

    /** Liquidity Heatmap 补丁 → 自绘层（无数据清空 ✓） */
    private _syncHeatOverlay(cell: number, items: IndicatorLine[]): void {
        const item = items.find((entry) => entry.kind === 'heatmap');
        if (!item) {
            this.heatOverlays[cell]?.setData(null);
            return;
        }
        const overlay = this._ensureHeatOverlay(cell);
        if (!overlay) return;
        const raw = item as unknown as {
            heatMatrix?: number[][]; heatTimes?: number[];
            heatBidMatrix?: number[][]; heatAskMatrix?: number[][];
            heatLo?: number; heatHi?: number; heatBins?: number;
            heatStyle?: Record<string, unknown>;
        };
        this._refreshTimeAxis(cell);
        this._syncOverlayTimeMaps(cell);
        overlay.setBars((this.cellBars[cell] || []) as never);
        overlay.setData({
            matrix: raw.heatMatrix || [],
            bidMatrix: raw.heatBidMatrix || [],
            askMatrix: raw.heatAskMatrix || [],
            times: raw.heatTimes || [],
            lo: Number(raw.heatLo) || 0,
            hi: Number(raw.heatHi) || 0,
            bins: Number(raw.heatBins) || 48,
            style: raw.heatStyle || {},
        });
    }

    /** 确保第 N 格有 VP 覆盖层（canvas，贴右边缘 + 鼠标跟随 ✓） */
    private _ensureVpOverlay(cell: number): VpOverlay | null {
        const existing = this.vpOverlays[cell];
        if (existing) return existing;
        const chart = (this.handler as unknown as {
            chart?: unknown } | null)?.chart;
        if (!chart) return null;
        const host = cell === 0 ? this.host : this.subHost;
        const overlay = new VpOverlay(host, chart as never,
            () => this.options.theme || 'graphite');
        this.vpOverlays[cell] = overlay;
        this._syncOverlayTimeMaps(cell);      // ★ 时间轴压缩：新层也要映射 ✓
        this._ensureCrosshair(cell);
        overlay.resize();
        return overlay;
    }

    /** 十字线订阅（**始终**装上：VP 和表格都靠它 ✓；每格各自订阅） */
    /** 每格是否已订阅十字线（多布局各自订阅 ✓） */
    private readonly crosshairBoundCells: unknown[] = [];
    private readonly crosshairLegendCache: any[] = [];

    private _ensureCrosshair(cell = 0): void {
        // ★ **每格**各自订阅：以前只订阅 `this.handler`（格 1）→ 多布局时
        //   表格 / VP 在其它格收不到 `crosshairMove`，看起来是静态图 ✗
        // ★ 记的是**订阅的那个 chart 实例**（不是布尔）：切布局 / 换合约会
        //   重建格子（chart 对象换了），如果只记「已订阅」就会一直订阅着
        //   已经销毁的旧图表 → 十字线再也不触发 → 表格 / VP 不跟随鼠标 ✗
        //   （用户实测 2026-11-03：实时图表策略的表格 / VP 只有实时更新）
        const chart = (this.cells[cell] as unknown as {
            chart?: unknown } | null)?.chart as unknown as {
                subscribeCrosshairMove?: (cb: (param: {
                    time?: unknown;
                    point?: { x: number; y: number };
                }) => void) => void;
            } | undefined;
        if (!chart?.subscribeCrosshairMove) return;
        if (this.crosshairBoundCells[cell] === chart) return;
        this.crosshairBoundCells[cell] = chart;
        this.crosshairLegendCache[cell] = undefined;
        this._bindChromeRange?.(cell, chart,
            (this.cells[cell] as unknown as { wrapper?: HTMLElement })?.wrapper);
        try {
            chart.subscribeCrosshairMove((param) => {
                // ★ 只更新**本格**的 K 线信息 / 指标值（鼠标在哪格动就只动哪格）✓
                const rawTime = param?.time as unknown;
                const rawStampTime = typeof rawTime === 'number'
                    ? rawTime : Number(rawTime);
                // ★ 时间轴压缩：十字线给的是**画布**时间 → 换回真实时间 ✓
                const stampTime = Number.isFinite(rawStampTime)
                    ? this._toRealTime(cell, rawStampTime) : rawStampTime;
                const hoverTime = Number.isFinite(stampTime) && stampTime > 0
                    ? stampTime : null;
                this._syncCrosshairLegend(cell, hoverTime);
                // ★ 价格轴 `+` 跟随当前格的十字线价格 ✓
                this._syncPricePlusFromPoint(cell, param);
                this._applyMagnetCrosshair(cell, param as Record<string, any>);
                this._updateTrackingTooltip(cell, param as Record<string, any>);
                // ★ 只有**鼠标离开绘图区**（没有 `point`）才回落到"最新"；
                //   停在两根 K 线之间时 `param.time` 可能是 undefined ——
                //   以前一律当成 null → 表格 / VP 一直回到最新一根，
                //   看起来就是"不跟随鼠标" ✗（用户实测 2026-11-03）
                if (!param || !param.point) {
                    for (const overlay of this.vpOverlays) {
                        overlay?.onCrosshair(null);
                    }
                    this._syncTableMouse(null, cell);
                    return;
                }
                const raw = param.time as unknown;
                const rawStamp = typeof raw === 'number' ? raw : Number(raw);
                // ★ 换回真实时间再查表（VP / 表格 / 图例都按真实时间比 ✓）
                const stamp = Number.isFinite(rawStamp)
                    ? this._toRealTime(cell, rawStamp) : rawStamp;
                if (!Number.isFinite(stamp)) {
                    // 右侧空白（最新 K 线之后）→ 表格 / VP 都用**最新**数据 ✓
                    for (const overlay of this.vpOverlays) {
                        overlay?.onCrosshair(null);
                    }
                    this._syncTableIndex(null, true, cell);
                    return;
                }
                for (const overlay of this.vpOverlays) {
                    overlay?.onCrosshair(stamp);
                }
                this._syncTableMouse(stamp, cell);
                // ★ 只有 VP（没有表格）的策略也要起"停住回实时"计时 ✓
                //   以前计时器只在 `_syncTableMouse()` 里、没有表格项就直接
                //   返回 → VP 永远停在历史那根（用户实测 2026-11-03 ✗）
                this._markTableHover(cell);
            });
        } catch { /* ignore */ }
    }

    /**
     * 表格跟随鼠标（与 VP 同一个 `crosshairMove`；**鼠标优先** ✓）
     *
     * `param.time` → 二分查 `bars` 下标 → 命令 `table_row_at`；
     * 鼠标离开 / 新数据 → `index = null`（回到最后一根，实时优先）✓
     */
    private _syncTableMouse(time: number | null, cell = 0): void {
        const items = (this.cellItems[cell] || []).filter(
            (item) => item.kind === 'table');
        if (!items.length) return;
        const bars = this.cellBars[cell] || this.bars;
        let index: number | null = null;
        if (time && bars.length) {
            let low = 0;
            let high = bars.length - 1;
            while (low <= high) {
                const mid = (low + high) >> 1;
                const value = Number((bars[mid] as { time: number }).time);
                if (value === time) { index = mid; break; }
                if (value < time) low = mid + 1; else high = mid - 1;
            }
        }
        // ★ 鼠标在「最后一根 K 线 ~ 可视区右边缘」之间（空白区）时
        //   `param.time` 不是任何真实 bar → `index === null`；
        //   **回放中**必须回落到「回放最后一根」，不能回落成 `null`
        //   （`null` = 后端数据的最后一根 → 会和回放刷新来回切、闪烁 ✗）
        // ★ 鼠标在**最新那根**上（或右侧空白）→ 一律用**实时**数据 ✓
        //   （用户要求 2026-11-03：只在历史 K 线上才显示历史值）
        const total = bars.length;
        if (index !== null && total > 0 && index >= total - 1) {
            this.vpOverlays[cell]?.onCrosshair(null);
            this._syncTableIndex(null, false, cell);
            return;
        }
        let target = index;
        if (target === null && this.replaying) {
            const shown = (this.cellBars[cell] || this.bars || []).length;
            target = Math.max(0, shown - 1);
        }
        this._syncTableIndex(target, true, cell);
        // ★ 鼠标**停住不动** → 2000ms 后自动回实时（无论十字线在哪 ✓）
        this._markTableHover(cell);
    }

    /** 鼠标在历史 K 线上"暂时跟随"：停住 2 秒就回实时 ✓ */
    private _markTableHover(cell: number): void {
        const timers = this.tableHoverTimers;
        if (timers[cell] !== undefined) {
            window.clearTimeout(timers[cell]);
        }
        timers[cell] = window.setTimeout(() => {
            timers[cell] = undefined;
            // 鼠标停住不动 → 表格 / VP 都回**实时**（最新数据优先 ✓）
            this._syncTableIndex(null, true, cell);
            this.vpOverlays[cell]?.onCrosshair(null);
        }, TABLE_HOVER_IDLE_MS);
    }

    /** 按**行号**刷新表格（回放 / 鼠标共用 ✓；`null` = 最后一根） */
    private _syncTableIndex(index: number | null, force = false,
                            cell = 0): void {
        const items = (this.cellItems[cell] || []).filter(
            (item) => item.kind === 'table');
        for (const item of items) {
            const key = String(item.key).replace(/:table$/, '');
            if (!force && this.tableMouseAt.get(key) === index) continue;
            this.tableMouseAt.set(key, index);
            this.options.onCommand?.('table_row_at', { key, index });
        }
    }

    private readonly tableMouseAt = new Map<string, number | null>();
    /** 表格「暂时跟随」计时器（鼠标停住不动 → 回最新数据 ✓） */
    private readonly tableHoverTimers: Array<number | undefined> = [];
    /** 每格最后一根 K 线的时间（新 K 线 → VP / 表格先回"最新" ✓） */
    private readonly vpBarTime: number[] = [];
    private tableLiveAt = 0;
    /** 设置 → 图表设置：VP / 表格刷新间隔 + 是否仅新 K 线 ✓ */
    private tableIntervalMs = 1000;
    private tableNewBarOnly = false;
    private tableBarTime = 0;

    /** 后端按行重算的表格 → 只刷 tbody ✓ */

    /** 指标补丁里带 `vpMatrix` → 交给自绘层（不再走 custom series ✗） */
    private _syncVpOverlay(cell: number, items: IndicatorLine[]): void {
        this._syncHeatOverlay(cell, items);
        const item = items.find((entry) => entry.kind === 'vp');
        if (!item) {
            // ★ 删掉指标 / 👁 隐藏 → 覆盖层必须清空（否则残留一屏 ✗）
            this.vpOverlays[cell]?.setData(null);
            return;
        }
        const overlay = this._ensureVpOverlay(cell);
        if (!overlay) return;
        const raw = item as unknown as {
            vpMatrix?: number[][]; vpLo?: number[]; vpHi?: number[];
            vpStyle?: Record<string, unknown>; vpTimes?: number[];
        };
        overlay.setBars((this.cellBars[cell] || []) as never);
        // ★ 优先级：**新 K 线（实时更新）> 鼠标跟随**
        //   来了一根新 K 线 → 先把跟随清掉（这一帧画最新那根），
        //   鼠标再动一下才重新跟随历史 ✓（用户要求 2026-11-03）
        const cells = this.cellBars[cell] || [];
        const tail = cells[cells.length - 1] as unknown as {
            time?: number } | undefined;
        const stamp = Number(tail?.time) || 0;
        const previous = this.vpBarTime[cell] || 0;
        if (stamp && stamp !== previous) {
            this.vpBarTime[cell] = stamp;
            overlay.onCrosshair(null);
            this._syncTableIndex(null, true, cell);
        }
        overlay.setData({
            matrix: raw.vpMatrix || [],
            lo: raw.vpLo || [],
            hi: raw.vpHi || [],
            style: raw.vpStyle || {},
            times: raw.vpTimes || [],
        });
    }

    /** 切换合约时先清空指标图层，等后端按新合约重算后再重建 ✓ */
    resetIndicators(): void {
        // ★ 页面级策略名 / 格数也要复位：否则换合约后「删除指标」菜单里
        //   还挂着「策略 · XXX（删除）」——图上的策略线早没了 ✗
        //   （后端重算后会带着 `strategy` 名字再推一次 ✓）
        this.strategyName = '';
        this.strategyCells = 0;
        for (let index = 0; index < this.cells.length; index += 1) {
            this.cellItems[index] = [];
            this.cellStrategy[index] = '';
            this.cellHidden[index]?.clear();
            const layer = this.layers[index] || this.indicators;
            try {
                layer.clear();
            } catch {
                /* ignore */
            }
            this._renderLegendRows(index);
        }
        this.legendItems = [];
    }

    /** 图例 DOM 的「行顺序签名」：没变就**原地改数字**，不重建 ✓ */
    private readonly legendSig = new Map<number, string>();
    /** P0-4：K 线信息 HTML 签名缓存（同 bar 十字线移动不重写 innerHTML）✓ */
    private readonly klineInfoSig = new Map<number, string>();

    /** 比较商品行：图标 + 名称 + 周期 + 市场 + 最新价 + 涨跌幅 ✓ */

    /** K 线信息末尾「⋯」菜单：准星 / 跟踪提示 / 标记 / 背景 ✓ */
    private _openKlineViewMenu(cell: number, anchor: HTMLElement): void {
        const index = this._cellIndex(cell);
        const view = this._cellSnapshot(index);
        const patchView = (patch: Partial<{
            crosshair: ChartSettingsSnapshot['crosshair'];
            tooltip: boolean;
            snapIndicator: boolean;
            background: ChartSettingsSnapshot['background'];
        }>) => this._updateCellSnapshot(index, (snap) => {
            Object.assign(snap, patch);
        });
        const modes: MenuItem[] = CROSSHAIR_MODES.map((item) => ({
            label: `${item.value === view.crosshair ? '✓ ' : ''}${item.label}`,
            run: () => patchView({ crosshair: item.value }),
        }));
        modes.push({
            label: `${view.snapIndicator ? '✓ ' : ''}${ct('吸附到指标')}`,
            separator: true,
            run: () => patchView({ snapIndicator: !view.snapIndicator }),
        });
        const items: MenuItem[] = [
            {label: '准星模式', submenu: modes},
            {
                label: `${view.tooltip ? '✓ ' : ''}${ct('跟踪提示工具')}`,
                run: () => patchView({ tooltip: !view.tooltip }),
            },
            {
                label: '添加标记',
                separator: true,
                run: () => this._openMarkerToolsMenu(index, anchor),
            },
            {
                label: '背景色调',
                run: () => openBackgroundDialog(
                    normalizeChartView({ background: view.background }),
                    anchor,
                    (background) => patchView({ background })),
            },
            {
                label: '设置',
                icon: `<svg width="13" height="13" viewBox="0 0 24 24" `
                    + `aria-hidden="true">${GEAR}</svg>`,
                separator: true,
                run: () => this._openChartSettingsDialog(index),
            },
        ];
        showMenuBelow(anchor, items);
    }

    /** 工作区恢复用：只应用，不再触发 set_setting ✓ */

    /** 工作区恢复：每格独立设置（新格式）✓ */

    /** 每格设置数组与格数对齐（新格默认继承全局默认，不算自定义）✓ */
    private _ensureCellSettings(): void {
        while (this.cellSettings.length < this.cells.length) {
            this.cellSettings.push(cloneChartSettings(this.globalDefaults));
            this.cellCustom.push(false);
        }
        this.cellSettings.length = this.cells.length;
        this.cellCustom.length = this.cells.length;
        while (this.cellCustom.length < this.cells.length) {
            this.cellCustom.push(false);
        }
    }

    /** 某一格的实际设置（越界 → 全局默认）✓ */
    private _cellSnapshot(cell = this.activeCell): ChartSettingsSnapshot {
        this._ensureCellSettings();
        const max = Math.max(0, this.cells.length - 1);
        const index = Math.max(0, Math.min(Number(cell) || 0, max));
        if (!this.cellSettings[index]) {
            this.cellSettings[index] = cloneChartSettings(this.globalDefaults);
            this.cellCustom[index] = false;
        }
        return this.cellSettings[index];
    }


    /** 修改一格设置并立即应用（默认标记为该格已覆盖全局默认）✓ */
    private _updateCellSnapshot(
            cell: number,
            mutate: (snap: ChartSettingsSnapshot) => void,
            custom = true): void {
        this._ensureCellSettings();
        const max = Math.max(0, this.cells.length - 1);
        const index = Math.max(0, Math.min(Number(cell) || 0, max));
        const next = cloneChartSettings(this._cellSnapshot(index));
        mutate(next);
        this.cellSettings[index] = normalizeChartSettingsSnapshot(
            next, this.globalDefaults);
        if (custom) this.cellCustom[index] = true;
        this._applyAllCellSettings();
        this._syncRealLogBackend();
    }


    private _applyCellOverlays(cell: number,
                               snap: ChartSettingsSnapshot): void {
        const ticket = this.tickets[cell];
        if (ticket) {
            this.ticketVisible[cell] = snap.tickets;
            ticket.setVisible(snap.tickets);
            if (snap.tickets) this._applyTicketBook(cell);
        }
        if (!snap.positionLine) {
            this.hidePositionLine(cell);
        } else {
            const payload = this.lastPositions.get(cell);
            if (payload) this._applyPositionLine(payload, cell);
        }
        this._renderOrderLines(cell);
    }

    /** 把所有格按各自快照重新应用（切布局 / 改任一格设置 / 主题切换 ✓） */
    private _applyAllCellSettings(): void {
        this._ensureCellSettings();
        for (let cell = 0; cell < this.cells.length; cell += 1) {
            this._applyCellChartOptions(cell, this._cellSnapshot(cell));
        }
        this.bottomBar?.setTimezone?.(
            this._cellSnapshot(this.activeCell).timezone);
        this._applyChartType();
        this._refreshWatermarks();
        this._renderAlertLines();
        this._renderSymbolBadges();
        for (let cell = 0; cell < this.cells.length; cell += 1) {
            this._applyCellOverlays(cell, this._cellSnapshot(cell));
        }
        this._syncMirrors();
    }


    /** K 线信息菜单「设置」：打开当前格图表设置（每格独立覆盖 ✓） */
    private _openChartSettingsDialog(cell = this.activeCell): void {
        const index = this._cellIndex(cell);
        this._ensureCellSettings();
        const defaults = cloneChartSettings(this.globalDefaults);
        const snapshot = cloneChartSettings(this._cellSnapshot(index));
        const symbol = this.cellSymbols[index] || this.options.symbol;
        const customLabel = this.cellCustom[index]
            ? '已自定义（覆盖全局默认）' : '跟随全局默认';
        const cellLabel = `格 ${index + 1} / ${symbol} / `
            + `${this._cycleText(this.cycleOfCell(index))} · ${customLabel}`;
        const saveField = (
                mutate: (target: ChartSettingsSnapshot) => void): void => {
            const target = cloneChartSettings(this._cellSnapshot(index));
            mutate(target);
            this.cellSettings[index] = normalizeChartSettingsSnapshot(
                target, this.globalDefaults);
            this.cellCustom[index] = true;
            this._applyAllCellSettings();
            this._syncRealLogBackend();
        };
        openChartSettings({
            title: '当前图表设置',
            subtitle: cellLabel,
            values: snapshot,
            defaults,
            onExtra: (extra) => {
                snapshot.extra = extra;
                saveField((snap) => { snap.extra = extra; });
            },
            onBodyColors: (up, down) => {
                snapshot.bodyUp = up;
                snapshot.bodyDown = down;
                saveField((snap) => { snap.bodyUp = up; snap.bodyDown = down; });
            },
            onSetting: (key, value) => {
                if (key === 'watermark') {
                    snapshot.watermark = !!value;
                    saveField((snap) => { snap.watermark = !!value; });
                } else if (key === 'ta_badge') {
                    snapshot.taBadge = !!value;
                    saveField((snap) => { snap.taBadge = !!value; });
                    if (this._cellSnapshot(0).taBadge) {
                        this.requestTaSignal(true);
                    } else {
                        this.taBadge?.remove();
                    }
                } else if (key === 'crosshair') {
                    snapshot.crosshair =
                        value as ChartSettingsSnapshot['crosshair'];
                    saveField((snap) => {
                        snap.crosshair = value as
                            ChartSettingsSnapshot['crosshair'];
                    });
                } else if (key === 'tooltip') {
                    snapshot.tooltip = !!value;
                    saveField((snap) => { snap.tooltip = !!value; });
                } else if (key === 'snapIndicator') {
                    snapshot.snapIndicator = !!value;
                    saveField((snap) => { snap.snapIndicator = !!value; });
                } else if (key === 'paneRatio') {
                    this._historyTouch();
                    this.historyPaneRestore.delete(index);
                    snapshot.paneRatio = Number(value) || 3;
                    saveField((snap) => { snap.paneRatio = Number(value) || 3; });
                    this._historyCommitSoon();
                } else if (key === 'compareCandle' && value
                        && typeof value === 'object') {
                    snapshot.compareCandle = value as
                        ChartSettingsSnapshot['compareCandle'];
                    saveField((snap) => {
                        snap.compareCandle = value as
                            ChartSettingsSnapshot['compareCandle'];
                    });
                } else if (key === 'timezone') {
                    const tz = String(value || '');
                    snapshot.timezone = tz;
                    saveField((snap) => { snap.timezone = tz; });
                    this.klineInfoSig?.clear?.();
                    const last = (this.cellBars[index] || []).slice(-1)[0];
                    if (last) this._updateLegend(last, index);
                }
            },
            onBackground: (background) => {
                snapshot.background = background;
                saveField((snap) => { snap.background = background; });
            },
            onTickets: (on) => {
                snapshot.tickets = on;
                saveField((snap) => { snap.tickets = on; });
            },
            onPositionLine: (on) => {
                snapshot.positionLine = on;
                saveField((snap) => { snap.positionLine = on; });
            },
            onOrderLine: (on) => {
                snapshot.orderLine = on;
                saveField((snap) => { snap.orderLine = on; });
            },
            onAlertLines: (on) => {
                snapshot.alertLines = on;
                saveField((snap) => { snap.alertLines = on; });
            },
            onEvents: (on) => {
                snapshot.events = on;
                saveField((snap) => { snap.events = on; });
            },
            onApplyAll: () => {
                const current = cloneChartSettings(this._cellSnapshot(index));
                for (let i = 0; i < this.cells.length; i += 1) {
                    this.cellSettings[i] = cloneChartSettings(current);
                    this.cellCustom[i] = true;
                }
                this._applyAllCellSettings();
                this._syncRealLogBackend();
                this.toast('已应用到所有图表');
            },
            onSetDefault: () => {
                this.globalDefaults =
                    cloneChartSettings(this._cellSnapshot(index));
                this.options.onCommand?.('set_setting', {
                    key: 'chart_defaults', value: this.globalDefaults,
                });
                for (let i = 0; i < this.cells.length; i += 1) {
                    if (!this.cellCustom[i]) {
                        this.cellSettings[i] =
                            cloneChartSettings(this.globalDefaults);
                    }
                }
                this._applyAllCellSettings();
                this.toast('已设为全局默认');
            },
        });
    }




    /** 把准星 / 背景 / 标记 / 跟踪提示应用到每格自己的快照 ✓ */
    private _applyChartView(): void {
        this._applyAllCellSettings();
    }

    /**
     * 自定义磁吸：只以主 K 线为准，忽略指标线 ✓
     *
     * LWC 5.2 的 magnet 会遍历 pane 内所有可见 series（指标线也参与），
     * 所以指标在最低价时鼠标会被吸到指标最低值。这里改成 Normal + 手动
     * setCrosshairPosition 到主 K 的收盘 / 最近 OHLC ✓
     */





    private _pasteMarker(): void {
        const source = this.markerClipboard;
        if (!source) return;
        this._historyTouch();
        const cell = this.activeCell;
        const handler = this.cells[cell] as unknown as {
            chart?: {
                chartElement?: () => HTMLElement;
                timeScale?: () => {coordinateToTime?: (x: number) => unknown};
                panes?: () => Array<{
                    getHTMLElement?: () => HTMLElement | null;
                }>;
            };
            series?: {coordinateToPrice?: (y: number) => number | null};
        } | undefined;
        const chartEl = handler?.chart?.chartElement?.();
        const rect = chartEl?.getBoundingClientRect();
        let time = Number(source.time);
        let price = Number(source.price);
        const sourcePane = String(source.pane || '');
        const paneInfo = sourcePane
            ? this._markerPaneInfo(cell, sourcePane) : null;
        if (rect) {
            const px = Number(this.pointerX);
            const py = Number(this.pointerY);
            if (px >= rect.left && px <= rect.right && py >= rect.top
                    && py <= rect.bottom) {
                const found = handler?.chart?.timeScale?.()?.coordinateToTime?.(
                    px - rect.left);
                if (found !== null && found !== undefined) {
                    // ★ 落盘必须存**真实时间** ✓
                    time = this._toRealTime(cell, Number(found));
                }
                if (paneInfo) {
                    try {
                        const paneRect = handler?.chart?.panes?.()?.[paneInfo.index]
                            ?.getHTMLElement?.()?.getBoundingClientRect?.();
                        if (paneRect) {
                            const raw = paneInfo.series.coordinateToPrice?.(
                                py - paneRect.top);
                            if (raw !== null && raw !== undefined
                                    && Number.isFinite(Number(raw))) {
                                price = Number(raw);
                            }
                        }
                    } catch { /* ignore */ }
                } else if (!sourcePane) {
                    const raw = handler?.series?.coordinateToPrice?.(
                        py - rect.top);
                    if (raw !== null && raw !== undefined
                            && Number.isFinite(Number(raw))) {
                        price = Number(raw);
                    }
                }
            }
        }
        const symbol = this._markerSymbol(cell);
        const list = this.markerStore[symbol] || [];
        const pasted: MarkerRecord = {
            ...source,
            id: this._newMarkerId(),
            time: Number.isFinite(time) ? time : Number(source.time),
            ...(Number.isFinite(price) ? {price} : {}),
        };
        if (sourcePane && !paneInfo) delete pasted.pane;
        list.push(pasted);
        this.markerStore[symbol] = list;
        this.selectedMarker = {cell, id: String(pasted.id)};
        this._persistMarkers();
        this._syncMarkers(cell);
    }





    /** 副图指标序列的箭头 / 圆点标记：按 pane key 分组挂到对应序列 ✓ */



    /** 点击位置属于第几个 pane（主图 0；副图按 pane DOM 矩形判断 ✓） */

    /** 副图下标 → pane key + 该 pane 的可用 series（主图返回 null）✓ */

    /** 记录里的 pane key → 当前 pane 下标 / series / 相对 cell 顶部的偏移 ✓ */

    /** 鼠标 clientY → 某个 pane 内部坐标（副图价格轴换算用 ✓） */

    /** 取 pane 指标序列在 time 附近的值（没存点击价时的兜底 ✓） */


    /** 每格标注节点池（id → DOM），层重建 / 换合约时自动清空 ✓ */
    private _markerNodeStates(cell: number, layer: HTMLDivElement): Map<string, MarkerNodeEntry> {
        let states = this.markerNodeMaps[cell];
        if (!states || this.markerNodeLayers[cell] !== layer) {
            states = new Map<string, MarkerNodeEntry>();
            this.markerNodeMaps[cell] = states;
            this.markerNodeLayers[cell] = layer;
            layer.textContent = '';
        }
        return states;
    }

    /** 文本 / 贴纸 / 图标单独用 DOM 绘制：支持换行 / 字号 / 粗细 / 缩放框 ✓ */
    /** 选中图标的缩放手柄框（_renderMarkerTexts 与按下即选中共用）✓ */

    /** 不重建 DOM 直接同步选中框 / selected 类（修复按下时 click 丢失导致选不中 ✓） */

    private _renderMarkerTexts(cell: number, records = this._markerRecords(cell)): void {
        if (!records.length) {
            const existing = this.markerLayerEls[cell];
            if (existing) {
                existing.textContent = '';
                existing.style.display = this.markersVisible ? '' : 'none';
            }
            this.markerNodeMaps[cell]?.clear();
            return;
        }
        const layer = this._markerLayer(cell);
        if (!layer) return;
        layer.style.display = this.markersVisible ? '' : 'none';
        const states = this._markerNodeStates(cell, layer);
        if (!this.markersVisible) {
            layer.textContent = '';
            states.clear();
            return;
        }
        const handler = this.cells[cell] as unknown as {
            chart?: {timeScale?: () => {
                timeToCoordinate?: (time: number) => number | null;
            }};
            series?: {priceToCoordinate?: (price: number) => number | null};
        } | undefined;
        const scale = handler?.chart?.timeScale?.();
        const series = handler?.series;
        if (!scale?.timeToCoordinate || !series?.priceToCoordinate) {
            layer.textContent = '';
            states.clear();
            return;
        }
        const bars = this.cellBars[cell] || [];
        const seen = new Set<string>();
        for (const record of records) {
            const kind = iconKindOfRecord(record);
            if (!record.noteType && !record.text && !kind) continue;
            // ★ 记录里是**真实时间** → 用画布时间找坐标 ✓
            const x = scale.timeToCoordinate(
                this._toChartTime(cell, Number(record.time)));
            if (x === null || !Number.isFinite(Number(x))) continue;
            let bar = bars.find((item) => Number(item.time) === Number(record.time));
            if (!bar) {
                let best = Infinity;
                bars.forEach((item) => {
                    const diff = Math.abs(Number(item.time) - Number(record.time));
                    if (diff < best) { best = diff; bar = item; }
                });
            }
            const paneKey = String(record.pane || '');
            const pane = paneKey ? this._markerPaneInfo(cell, paneKey) : null;
            if (paneKey && !pane) continue;
            const target = pane ? pane.series : series;
            if (!target?.priceToCoordinate) continue;
            const toY = target.priceToCoordinate.bind(target);
            const category: MarkerCategory = record.noteType
                ? 'note' : (kind ? 'icon' : 'text');
            record.id = record.id || this._newMarkerId();
            const nodeKey = String(record.id);
            const nodeSig = markerNodeSignature(record, category, kind,
                this.ticketDecimals);
            let entry = states.get(nodeKey);
            if (entry && (entry.sig !== nodeSig
                    || entry.record !== record
                    || entry.category !== category
                    || !entry.el.isConnected)) {
                entry.el.remove();
                states.delete(nodeKey);
                entry = undefined;
            }
            if (record.noteType) {
                let yPrice = Number(record.price);
                if (!Number.isFinite(yPrice) && pane) {
                    const fromSeries = this._markerPaneValue(target,
                        Number(record.time));
                    if (fromSeries !== null) yPrice = fromSeries;
                }
                if (!Number.isFinite(yPrice) && !pane && bar) {
                    yPrice = Number(bar.high);
                }
                const rawY = Number.isFinite(yPrice) ? toY(yPrice) : null;
                if (rawY === null || !Number.isFinite(Number(rawY))) continue;
                const y = Number(rawY) + (pane ? pane.top : 0);
                if (entry && entry.el.isConnected) {
                    const el = entry.el;
                    setStyle(el, 'left', `${Number(x)}px`);
                    setStyle(el, 'top', `${y}px`);
                    if (record.noteType === 'image') {
                        const iconScale = Math.max(0.25, Math.min(8,
                            Number(record.iconScale) || 1));
                        setStyle(el, 'width',
                            `${Math.round(IMAGE_BASE_WIDTH * iconScale)}px`);
                    }
                    seen.add(nodeKey);
                    continue;
                }
                record.id = record.id || this._newMarkerId();
                const el = createAnnotationNode(record, {
                    formatPrice: (value: number) =>
                        Number(value).toFixed(this.ticketDecimals),
                    onChange: () => {
                        // 文字/表格内容已在 DOM 中更新，只落盘即可；不重建节点，
                        // 否则表格切格编辑时 blur 会把下一次点击目标移除 ✓
                        this._persistMarkers();
                    },
                });
                el.dataset.markerId = String(record.id);
                el.style.left = `${Number(x)}px`;
                el.style.top = `${y}px`;
                const selected = this.selectedMarker?.cell === cell
                    && this.selectedMarker?.id === record.id;
                if (selected) el.classList.add('selected');
                this._bindAnnotationNode(cell, record, el);
                if (selected && record.noteType === 'image') {
                    el.appendChild(this._annotationResizeBox(cell, record, el));
                }
                states.set(nodeKey, {el, record, sig: nodeSig,
                    category});
                seen.add(nodeKey);
                layer.appendChild(el);
                continue;
            }
            if (kind) {
                let yPrice = Number(record.price);
                if (!Number.isFinite(yPrice) && pane) {
                    const fromSeries = this._markerPaneValue(target,
                        Number(record.time));
                    if (fromSeries !== null) yPrice = fromSeries;
                }
                if (!Number.isFinite(yPrice) && !pane && bar) {
                    yPrice = Number(bar.high);
                }
                const rawY = Number.isFinite(yPrice) ? toY(yPrice) : null;
                if (rawY === null || !Number.isFinite(Number(rawY))) continue;
                const y = Number(rawY) + (pane ? pane.top : 0);
                if (entry && entry.el.isConnected) {
                    const el = entry.el;
                    const iconScale = Math.max(0.25, Math.min(8,
                        Number(record.iconScale) || 1));
                    const size = Math.max(8,
                        Math.round(iconBaseSize(kind) * iconScale));
                    setStyle(el, 'width', `${size}px`);
                    setStyle(el, 'height', `${size}px`);
                    setStyle(el, 'font-size', `${size}px`);
                    setStyle(el, 'left', `${Number(x)}px`);
                    setStyle(el, 'top', `${y}px`);
                    setStyle(el, 'transform', 'translate(-50%, -50%)');
                    seen.add(nodeKey);
                    continue;
                }
                record.id = record.id || this._newMarkerId();
                const el = document.createElement('div');
                el.className = `desk-user-marker-text desk-user-marker-icon`
                    + ` desk-user-marker-${kind === 'icon' ? 'glyph' : kind}`;
                el.dataset.markerId = String(record.id);
                const selected = this.selectedMarker?.cell === cell
                    && this.selectedMarker?.id === record.id;
                if (selected) el.classList.add('selected');
                const iconScale = Math.max(0.25, Math.min(8,
                    Number(record.iconScale) || 1));
                const size = Math.max(8, Math.round(iconBaseSize(kind) * iconScale));
                el.style.width = `${size}px`;
                el.style.height = `${size}px`;
                el.style.fontSize = `${size}px`;
                el.style.left = `${Number(x)}px`;
                el.style.top = `${Number(y)}px`;
                el.style.transform = 'translate(-50%, -50%)';
                const value = iconValueOfRecord(record);
                if (kind === 'emoji') {
                    const span = document.createElement('span');
                    span.className = 'desk-user-marker-emoji-glyph';
                    span.textContent = value;
                    el.appendChild(span);
                } else if (kind === 'sticker') {
                    const img = document.createElement('img');
                    img.className = 'desk-user-marker-sticker-img';
                    img.src = stickerDataUrl(value);
                    img.alt = '';
                    img.draggable = false;
                    el.appendChild(img);
                } else {
                    const span = document.createElement('span');
                    span.className = 'desk-user-marker-symbol';
                    span.innerHTML = glyphIconSvg(value) || '';
                    el.appendChild(span);
                }
                if (selected) {
                    el.appendChild(this._markerResizeBox(cell, record, el, kind));
                }
                el.addEventListener('pointerdown', (event: PointerEvent) => {
                    if (event.button !== 0) return;
                    if ((event.target as HTMLElement | null)?.closest?.(
                            '.desk-marker-resize-handle')) return;
                    event.stopPropagation();
                    this._historyTouch();
                    const prevSelected = this.selectedMarker;
                    this.selectedMarker = {cell, id: String(record.id)};
                    if (prevSelected && prevSelected.cell !== cell) {
                        this._renderMarkerTexts(prevSelected.cell);
                    }
                    // ★ 按下即显示选中框：不再只依赖 click（click 有时会丢）✓
                    this._applyMarkerSelectionDom(cell, String(record.id));
                    const cellEl = this.cellElements[cell];
                    const cellRect = cellEl?.getBoundingClientRect();
                    const startX = event.clientX;
                    const startY = event.clientY;
                    let moved = false;
                    const move = (ev: PointerEvent) => {
                        if (!moved && Math.hypot(ev.clientX - startX,
                                ev.clientY - startY) < 3) return;
                        moved = true;
                        if (cellRect) {
                            el.style.left = `${ev.clientX - cellRect.left}px`;
                            el.style.top = `${ev.clientY - cellRect.top}px`;
                        }
                    };
                    const cancel = () => {
                        window.removeEventListener('pointermove', move);
                        window.removeEventListener('pointerup', up);
                        window.removeEventListener('pointercancel', cancel);
                        this._applyMarkerSelectionDom(cell, String(record.id));
                    };
                    const up = (ev: PointerEvent) => {
                        window.removeEventListener('pointermove', move);
                        window.removeEventListener('pointerup', up);
                        window.removeEventListener('pointercancel', cancel);
                        if (!moved) {
                            this._applyMarkerSelectionDom(cell, String(record.id));
                            return;
                        }
                        (el as unknown as {__dragged?: boolean}).__dragged = true;
                        const chartEl = (this.cells[cell] as unknown as {
                            chart?: {chartElement?: () => HTMLElement};
                        })?.chart?.chartElement?.();
                        const rect = chartEl?.getBoundingClientRect();
                        if (rect) {
                            const scale2 = (this.cells[cell] as unknown as {
                                chart?: {timeScale?: () => {
                                    coordinateToTime?: (x: number) => unknown;
                                }};
                            })?.chart?.timeScale?.();
                            const t = scale2?.coordinateToTime?.(
                                ev.clientX - rect.left);
                            if (t !== null && t !== undefined) {
                                record.time = this._toRealTime(
                                    cell, Number(t));
                            }
                            const dragKey = String(record.pane || '');
                            if (dragKey) {
                                const info = this._markerPaneInfo(cell, dragKey);
                                if (info) {
                                    try {
                                        const panes = (this.cells[cell] as unknown as {
                                            chart?: {panes?: () => Array<{
                                                getHTMLElement?: () => HTMLElement | null;
                                            }>};
                                        })?.chart?.panes?.() || [];
                                        const paneRect = panes[info.index]
                                            ?.getHTMLElement?.()
                                            ?.getBoundingClientRect?.();
                                        if (paneRect) {
                                            const p = info.series.coordinateToPrice?.(
                                                ev.clientY - paneRect.top);
                                            if (p !== null && p !== undefined
                                                    && Number.isFinite(Number(p))) {
                                                record.price = Number(p);
                                            }
                                        }
                                    } catch { /* ignore */ }
                                }
                            } else {
                                const p = (this.cells[cell] as unknown as {
                                    series?: {coordinateToPrice?: (y: number) => number | null};
                                })?.series?.coordinateToPrice?.(ev.clientY - rect.top);
                                if (p !== null && p !== undefined
                                        && Number.isFinite(Number(p))) {
                                    record.price = Number(p);
                                }
                            }
                        }
                        this._persistMarkers();
                        this._syncMarkers(cell);
                    };
                    window.addEventListener('pointermove', move);
                    window.addEventListener('pointerup', up);
                    window.addEventListener('pointercancel', cancel);
                });
                el.addEventListener('click', (event: MouseEvent) => {
                    if ((event.target as HTMLElement | null)?.closest?.(
                            '.desk-marker-resize-handle')) return;
                    event.stopPropagation();
                    if ((el as unknown as {__dragged?: boolean}).__dragged) {
                        (el as unknown as {__dragged?: boolean}).__dragged = false;
                        return;
                    }
                    const prev = this.selectedMarker;
                    this.selectedMarker = {cell, id: String(record.id)};
                    if (prev && prev.cell !== cell) {
                        this._renderMarkerTexts(prev.cell);
                    }
                    this._applyMarkerSelectionDom(cell, String(record.id));
                });
                el.addEventListener('contextmenu', (event: MouseEvent) => {
                    event.preventDefault();
                    event.stopPropagation();
                    this.selectedMarker = {cell, id: String(record.id)};
                    showMenu(event.clientX, event.clientY, [
                        {label: '复制', run: () =>
                            this._copyMarker(cell, String(record.id))},
                        {label: '重置大小', run: () => {
                            this._historyTouch();
                            record.iconScale = 1;
                            this._persistMarkers();
                            this._renderMarkerTexts(cell);
                        }},
                        {label: '删除', separator: true, run: () =>
                            this._deleteMarker(cell, String(record.id))},
                    ]);
                });
                states.set(nodeKey, {el, record, sig: nodeSig,
                    category});
                seen.add(nodeKey);
                layer.appendChild(el);
                continue;
            }
            if (!record.text) continue;
            let price: number;
            if (pane) {
                const clicked = Number(record.price);
                if (Number.isFinite(clicked)) {
                    price = clicked;
                } else {
                    const fromSeries = this._markerPaneValue(target,
                        Number(record.time));
                    if (fromSeries === null) continue;
                    price = fromSeries;
                }
            } else {
                if (!bar) continue;
                price = record.position === 'aboveBar'
                    ? Number(bar.high)
                    : record.position === 'belowBar'
                        ? Number(bar.low) : Number(bar.close);
            }
            const rawY = toY(price);
            if (rawY === null || !Number.isFinite(Number(rawY))) continue;
            const y = Number(rawY) + (pane ? pane.top : 0);
            if (entry && entry.el.isConnected) {
                const el = entry.el;
                setStyle(el, 'left', `${Number(x)}px`);
                setStyle(el, 'top', `${y}px`);
                setStyle(el, 'transform', record.position === 'aboveBar'
                    ? 'translate(-50%, -100%)'
                    : record.position === 'belowBar'
                        ? 'translate(-50%, 0)' : 'translate(-50%, -50%)');
                seen.add(nodeKey);
                continue;
            }
            const el = document.createElement('div');
            el.className = 'desk-user-marker-text';
            el.textContent = record.text;
            el.style.color = record.color || '#2962ff';
            el.style.fontSize = `${Math.max(8, Number(record.fontSize) || 13)}px`;
            el.style.fontWeight = record.fontWeight === 'bold' ? '700' : '400';
            el.style.left = `${Number(x)}px`;
            el.style.top = `${Number(y)}px`;
            el.style.transform = record.position === 'aboveBar'
                ? 'translate(-50%, -100%)'
                : record.position === 'belowBar'
                    ? 'translate(-50%, 0)' : 'translate(-50%, -50%)';
            el.dataset.markerId = String(record.id);
            states.set(nodeKey, {el, record, sig: nodeSig, category});
            seen.add(nodeKey);
            layer.appendChild(el);
        }
        for (const [key, item] of [...states]) {
            if (!seen.has(key)) {
                item.el.remove();
                states.delete(key);
            }
        }
        this._applyMarkerSelectionDom(cell,
            this.selectedMarker?.cell === cell
                ? String(this.selectedMarker.id) : null);
    }

    /** 图片注解缩放手柄框（与图标缩放框复用样式）✓ */
    private _annotationResizeBox(cell: number, record: MarkerRecord,
                                 el: HTMLElement): HTMLElement {
        const box = document.createElement('div');
        box.className = 'desk-marker-resize-box';
        for (const corner of ['nw', 'ne', 'sw', 'se']) {
            const handle = document.createElement('div');
            handle.className = `desk-marker-resize-handle ${corner}`;
            handle.dataset.corner = corner;
            handle.addEventListener('pointerdown', (event: PointerEvent) => {
                this._startAnnotationResize(cell, record, el, event);
            });
            box.appendChild(handle);
        }
        return box;
    }

    /** 拖动图片四角手柄：按到中心距离等比缩放 `iconScale` ✓ */
    private _startAnnotationResize(cell: number, record: MarkerRecord,
                                   el: HTMLElement,
                                   event: PointerEvent): void {
        if (event.button !== 0) return;
        event.preventDefault();
        event.stopPropagation();
        this._historyTouch();
        const rect = el.getBoundingClientRect();
        const cx = rect.left + rect.width / 2;
        const cy = rect.top + rect.height / 2;
        const startDist = Math.max(8,
            Math.hypot(event.clientX - cx, event.clientY - cy));
        const startScale = Math.max(0.25, Math.min(8,
            Number(record.iconScale) || 1));
        const move = (ev: PointerEvent) => {
            const dist = Math.hypot(ev.clientX - cx, ev.clientY - cy);
            const scale = Math.max(0.25, Math.min(8,
                startScale * dist / startDist));
            record.iconScale = scale;
            el.style.width = `${Math.round(IMAGE_BASE_WIDTH * scale)}px`;
        };
        const up = () => {
            window.removeEventListener('pointermove', move);
            window.removeEventListener('pointerup', up);
            window.removeEventListener('pointercancel', up);
            this._persistMarkers();
            this._renderMarkerTexts(cell);
        };
        window.addEventListener('pointermove', move);
        window.addEventListener('pointerup', up);
        window.addEventListener('pointercancel', up);
    }

    /** 注解节点：选中 / 拖动 / 右键（复制、表格增行增列、删除）✓ */
    private _bindAnnotationNode(cell: number, record: MarkerRecord,
                                el: HTMLElement): void {
        const id = String(record.id || '');
        el.addEventListener('pointerdown', (event: PointerEvent) => {
            if (event.button !== 0) return;
            const target = event.target as HTMLElement | null;
            if (target?.closest?.(
                    '[contenteditable="true"], td, input, textarea, button')) {
                // 编辑文字 / 表格单元格时不要让事件穿到图表（会打断选字）✓
                event.stopPropagation();
                this.selectedMarker = {cell, id};
                this._applyMarkerSelectionDom(cell, id);
                return;
            }
            event.stopPropagation();
            this._historyTouch();
            const prev = this.selectedMarker;
            this.selectedMarker = {cell, id};
            if (prev && prev.cell !== cell) this._renderMarkerTexts(prev.cell);
            this._applyMarkerSelectionDom(cell, id);
            const cellEl = this.cellElements[cell];
            const cellRect = cellEl?.getBoundingClientRect();
            const startX = event.clientX;
            const startY = event.clientY;
            let moved = false;
            const move = (ev: PointerEvent) => {
                if (!moved && Math.hypot(ev.clientX - startX,
                        ev.clientY - startY) < 3) return;
                moved = true;
                if (cellRect) {
                    el.style.left = `${ev.clientX - cellRect.left}px`;
                    el.style.top = `${ev.clientY - cellRect.top}px`;
                }
            };
            const remove = () => {
                window.removeEventListener('pointermove', move);
                window.removeEventListener('pointerup', up);
                window.removeEventListener('pointercancel', cancel);
            };
            const cancel = () => {
                remove();
                this._renderMarkerTexts(cell);
            };
            const up = (ev: PointerEvent) => {
                remove();
                if (!moved) {
                    this._applyMarkerSelectionDom(cell, id);
                    return;
                }
                const chartEl = (this.cells[cell] as unknown as {
                    chart?: {chartElement?: () => HTMLElement};
                })?.chart?.chartElement?.();
                const rect = chartEl?.getBoundingClientRect();
                if (rect) {
                    const scale2 = (this.cells[cell] as unknown as {
                        chart?: {timeScale?: () => {
                            coordinateToTime?: (x: number) => unknown;
                        }};
                    })?.chart?.timeScale?.();
                    const t = scale2?.coordinateToTime?.(
                        ev.clientX - rect.left);
                    if (t !== null && t !== undefined) {
                        record.time = this._toRealTime(cell, Number(t));
                    }
                    const dragKey = String(record.pane || '');
                    if (dragKey) {
                        const info = this._markerPaneInfo(cell, dragKey);
                        if (info) {
                            try {
                                const panes = (this.cells[cell] as unknown as {
                                    chart?: {panes?: () => Array<{
                                        getHTMLElement?: () => HTMLElement | null;
                                    }>};
                                })?.chart?.panes?.() || [];
                                const paneRect = panes[info.index]
                                    ?.getHTMLElement?.()
                                    ?.getBoundingClientRect?.();
                                if (paneRect) {
                                    const p = info.series.coordinateToPrice?.(
                                        ev.clientY - paneRect.top);
                                    if (p !== null && p !== undefined
                                            && Number.isFinite(Number(p))) {
                                        record.price = Number(p);
                                    }
                                }
                            } catch { /* ignore */ }
                        }
                    } else {
                        const p = (this.cells[cell] as unknown as {
                            series?: {coordinateToPrice?: (y: number) => number | null};
                        })?.series?.coordinateToPrice?.(ev.clientY - rect.top);
                        if (p !== null && p !== undefined
                                && Number.isFinite(Number(p))) {
                            record.price = Number(p);
                        }
                    }
                }
                this._persistMarkers();
                this._syncMarkers(cell);
            };
            window.addEventListener('pointermove', move);
            window.addEventListener('pointerup', up);
            window.addEventListener('pointercancel', cancel);
        });
        el.addEventListener('click', (event: MouseEvent) => {
            event.stopPropagation();
            const prev = this.selectedMarker;
            this.selectedMarker = {cell, id};
            if (prev && prev.cell !== cell) {
                this._renderMarkerTexts(prev.cell);
            }
            this._applyMarkerSelectionDom(cell, id);
        });
        el.addEventListener('contextmenu', (event: MouseEvent) => {
            const hit = event.target as HTMLElement | null;
            if (record.noteType !== 'table'
                    && hit?.closest?.('[contenteditable="true"]')) {
                // 文本编辑中允许系统右键复制 / 粘贴 ✓
                return;
            }
            event.preventDefault();
            event.stopPropagation();
            this.selectedMarker = {cell, id};
            this._applyMarkerSelectionDom(cell, id);
            const items: MenuItem[] = [];
            if (record.noteType === 'table') {
                items.push({label: '添加行', run: () => {
                    this._historyTouch();
                    const table = (record.table || [['', '']]).map(
                        (row) => [...row]);
                    const cols = Math.max(1, ...table.map((row) => row.length));
                    table.push(Array.from({length: cols}, () => ''));
                    record.table = table;
                    this._persistMarkers();
                    this._syncMarkers(cell);
                }});
                items.push({label: '添加列', run: () => {
                    this._historyTouch();
                    const table = (record.table || [['', ''], ['', '']]).map(
                        (row) => [...row, '']);
                    record.table = table;
                    this._persistMarkers();
                    this._syncMarkers(cell);
                }});
                items.push({label: '复制', separator: true, run: () =>
                    this._copyMarker(cell, id)});
            } else if (record.noteType === 'image') {
                items.push({label: '重置大小', run: () => {
                    this._historyTouch();
                    record.iconScale = 1;
                    this._persistMarkers();
                    this._syncMarkers(cell);
                }});
                items.push({label: '复制', run: () =>
                    this._copyMarker(cell, id)});
            } else {
                items.push({label: '复制', run: () =>
                    this._copyMarker(cell, id)});
            }
            items.push({label: '删除', separator: true, run: () =>
                this._deleteMarker(cell, id)});
            showMenu(event.clientX, event.clientY, items);
        });
    }

    private _startMarkerIconResize(cell: number, record: MarkerRecord,
                                   el: HTMLElement, kind: ChartIconKind,
                                   event: PointerEvent): void {
        if (event.button !== 0) return;
        event.preventDefault();
        event.stopPropagation();
        this._historyTouch();
        const rect = el.getBoundingClientRect();
        const cx = rect.left + rect.width / 2;
        const cy = rect.top + rect.height / 2;
        const startDist = Math.max(8,
            Math.hypot(event.clientX - cx, event.clientY - cy));
        const startScale = Math.max(0.25, Math.min(8,
            Number(record.iconScale) || 1));
        const move = (ev: PointerEvent) => {
            const dist = Math.hypot(ev.clientX - cx, ev.clientY - cy);
            const scale = Math.max(0.25, Math.min(8,
                startScale * dist / startDist));
            record.iconScale = scale;
            const size = Math.max(8,
                Math.round(iconBaseSize(kind) * scale));
            el.style.width = `${size}px`;
            el.style.height = `${size}px`;
            el.style.fontSize = `${size}px`;
        };
        const up = () => {
            window.removeEventListener('pointermove', move);
            window.removeEventListener('pointerup', up);
            this._persistMarkers();
            this._renderMarkerTexts(cell);
        };
        window.addEventListener('pointermove', move);
        window.addEventListener('pointerup', up);
    }

    /** 工作区恢复扩展图表设置（坐标 / 网格 / 边框影线）✓ */

    /** 工作区 / 设置恢复标记（按品种）✓ */


    private _updateTrackingTooltip(cell: number,
                                   param: Record<string, any>): void {
        this.trackingParams[cell] = param || {};
        let key = this.trackingFrameKeys[cell];
        if (!key) {
            key = Symbol(`chart-tracking-${cell}`);
            this.trackingFrameKeys[cell] = key;
        }
        scheduleFrame(key, () => {
            const latest = this.trackingParams[cell];
            this.trackingParams[cell] = null;
            if (latest) this._renderTrackingTooltip(cell, latest);
        });
    }

    private _renderTrackingTooltip(cell: number,
                                   param: Record<string, any>): void {
        const el = this._trackingElement(cell);
        if (!el) return;
        if (!this._cellSnapshot(cell).tooltip || !param?.point
                || (Number.isFinite(Number(param?.paneIndex))
                    && Number(param.paneIndex) > 0)) {
            setStyle(el, 'display', 'none');
            return;
        }
        const handler = this.cells[cell] as unknown as {
            series?: unknown; volumeSeries?: unknown;
        };
        const data = param.seriesData?.get?.(handler.series);
        if (!data || data.close === undefined) {
            setStyle(el, 'display', 'none');
            return;
        }
        const bars = this.cellBars[cell] || [];
        // ★ 时间轴压缩：`seriesData` 的 time 是**画布时间** → 换回真实时间 ✓
        //   （不然提示框的日期是假的、`findIndex` 也永远落空 ✗）
        const stamp = this._toRealTime(cell, Number(data.time));
        let index = bars.findIndex((bar) => Number(bar.time) === stamp);
        if (index < 0) index = bars.length - 1;
        const previous = index > 0 ? Number(bars[index - 1]?.close) : NaN;
        const close = Number(data.close);
        const change = Number.isFinite(previous) ? close - previous : NaN;
        const pct = Number.isFinite(change) && previous
            ? (change / previous) * 100 : NaN;
        const volume = Number(param.seriesData?.get?.(
            handler.volumeSeries)?.value);
        const decimals = this.ticketDecimals;
        const fmt = (value: unknown) => Number.isFinite(Number(value))
            ? Number(value).toFixed(decimals) : '--';
        const up = Number.isFinite(change) ? change >= 0 : true;
        setHtmlIfChanged(el, `<div class="desk-tracking-date">${this._legendEscape(
            this._trackingStamp(stamp))}</div>`
            + `<div>开 <b>${fmt(data.open)}</b>　高 <b>${fmt(data.high)}</b>`
            + `　低 <b>${fmt(data.low)}</b>　收 <b>${fmt(close)}</b></div>`
            + `<div>量 <b>${Number.isFinite(volume)
                ? Math.round(volume) : '--'}</b>`
            + `<span class="${up ? 'up' : 'down'}">　涨跌 <b>`
            + `${Number.isFinite(change)
                ? (change >= 0 ? '+' : '') + change.toFixed(decimals)
                : '--'}`
            + `（${Number.isFinite(pct)
                ? (pct >= 0 ? '+' : '') + pct.toFixed(2)
                : '--'}%）</b></span></div>`);
        const cellEl = this.cellElements[cell];
        const main = cellEl?.querySelector(
            '.desk-cell-main') as HTMLElement | null;
        const dx = main?.offsetLeft || 0;
        const dy = main?.offsetTop || 0;
        const x = Math.max(4, Math.min(Number(param.point.x) + 14,
            (cellEl?.clientWidth || 600) - 190));
        const y = Math.max(4, Number(param.point.y) + dy + 14);
        setStyle(el, 'left', `${x + dx}px`);
        setStyle(el, 'top', `${y}px`);
        setStyle(el, 'display', 'block');
    }










    /** TradingView 风格指标标签（名称 / 参数 / 线值 + 悬停操作 ✓） */
    private _renderTradingViewLegend(cell = 0): void {
        const host = this.cellLegendRows[cell] || this.legendRows;
        if (!host) return;
        const items = this.cellItems[cell] || this.legendItems;
        const groups = groupIndicatorLines(items, {
            lineSource: (item) => this._lineSource(item),
            instanceSource: (item) => this._instanceSource(item),
            sourceLabel: (source, fallback) =>
                this._sourceLabel(source, fallback),
        });
        renderIndicatorLegend(host, groups, {
            hidden: this.cellHidden[cell] || this.hiddenIndicators,
            onToggleGroup: (group, show) => this._setIndicatorVisible(
                group.lines.map((line) => line.key), show, cell),
            onToggleLine: (line, show) => this._setIndicatorVisible(
                [line.key], show, cell),
            onSettings: (group, anchor) =>
                this._openIndicatorGroupSettings(group, anchor, cell),
            onDelete: (group) => this.removeIndicator(
                group.source, cell, group.identity),
            onMore: (group, anchor) =>
                this._openIndicatorMoreMenu(group, anchor, cell),
        });
        this._syncIndicatorErrorRows?.(host, cell);
        this._syncMarketDisconnectRow?.(host, cell);
        this._renderCompareLegendRow(cell, host);
        this._syncMarketDisconnectRow?.(host, cell);
        this._syncLegendCollapse();
    }

    private _setIndicatorVisible(keys: string[], show: boolean,
                                 cell = 0): void {
        const hidden = this.cellHidden[cell] || this.hiddenIndicators;
        const layer = this.layers[cell] || this.indicators;
        for (const key of keys) {
            if (show) hidden.delete(key);
            else hidden.add(key);
            layer.setVisible(key, show);
        }
        this._syncVpOverlay(cell, (this.cellItems[cell] || [])
            .filter((item) => !hidden.has(item.key)));
        this._renderLegendRows(cell);
        // ★ 隐藏副图 / 重建 pane 后 LWC 要重新量高度，否则成交量被裁、
        //   X 轴时间标签消失（用户 2026-12-13 实测 ✗）
        window.requestAnimationFrame(() => {
            this.resize();
            window.setTimeout(() => this.resize(), 80);
        });
    }

    private _openIndicatorMoreMenu(group: IndicatorGroup,
                                   anchor: HTMLElement, cell = 0): void {
        const hidden = this.cellHidden[cell] || this.hiddenIndicators;
        const allHidden = group.lines.length > 0
            && group.lines.every((line) => hidden.has(line.key));
        const favorites = (this.options.favorites || []).map(
            (row) => String(row.key || ''));
        const favorite = favorites.includes(group.source);
        const items: MenuItem[] = [{
            label: `为 ${group.label} ${group.paramsText} 添加预警…`,
            icon: ICON_BELL,
            run: () => this._openIndicatorAlert(group, cell),
        }, {
            label: favorite ? '从收藏夹移除' : '添加此指标到收藏夹',
            run: () => this.options.onCommand?.('toggle_favorite', {
                key: group.source, on: !favorite,
            }),
        }, {
            label: '原始码…',
            icon: ICON_CODE,
            run: () => this.options.onCommand?.('indicator_source', {
                key: group.source, source: group.source,
                page: this.pageId, cell,
            }),
        }, {
            label: allHidden ? '显示整个指标' : '隐藏整个指标',
            icon: allHidden ? EYE_CLOSED : EYE_OPEN,
            separator: true,
            run: () => this._setIndicatorVisible(
                group.lines.map((line) => line.key), allHidden, cell),
        }];
        for (const line of group.lines) {
            const isHidden = hidden.has(line.key);
            items.push({
                // ★ 文本描述**动作**：当前显示 → 隐藏；当前隐藏 → 显示 ✓
                label: `${ct(isHidden ? '显示' : '隐藏')} ${indicatorLineLabel(line)}`,
                icon: isHidden ? EYE_CLOSED : EYE_OPEN,
                run: () => this._setIndicatorVisible(
                    [line.key], isHidden, cell),
            });
        }
        items.push({
            label: '移除',
            icon: ICON_TRASH,
            separator: true,
            run: () => this.removeIndicator(
                group.source, cell, group.identity),
        }, {
            label: '设置…',
            icon: GEAR,
            run: () => this._openIndicatorGroupSettings(group, anchor, cell),
        });
        showMenuBelow(anchor, items);
    }

    /** 指标线预警（先接入口，具体弹窗见 `_openIndicatorAlertDialog`） */
    private _openIndicatorAlert(group: IndicatorGroup, cell = 0): void {
        this._openIndicatorAlertDialog(group, cell);
    }

    private _openIndicatorAlertDialog(group: IndicatorGroup, cell = 0): void {
        const symbol = this.symbolForCell(cell);
        openIndicatorAlertDialog({
            symbol,
            indicator: group.label,
            params: group.paramsText,
            lines: group.lines.map((line) => ({
                key: line.key,
                label: indicatorLineLabel(line),
                value: indicatorLineValue(line),
            })),
            onSave: (payload) => this.options.onCommand?.('add_alert', {
                symbol, price: payload.price, cross: payload.cross,
                action: payload.action, qty: payload.qty,
                expire: payload.expire, message: payload.message,
                line: true, page: this.pageId, cell,
                kind: 'indicator_line',
                indicator: group.source, instance: group.identity,
                indicator_label: group.label,
                params: group.paramsText,
                line_key: payload.line, line_label: payload.lineLabel,
            }),
        });
    }

    /**
     * 图例里的指标行（色点 / 名称 / 值 / 👁 / ⚙；按格 ✓）
     *
     * ★ 以前**每次都 `host.textContent = ''` 全重建**：指标补丁每秒来一次，
     *   左上角的指标标签就跟着一闪一闪（用户 2026-11-22 实测 ✗）。
     *   现在行集合没变 → 只更新数值 / 颜色 / 隐藏状态，DOM 不动 ✓
     */
    private _ensureLegendCollapseButton(): void {
        this.cellLegendCollapseButtons.length = this.cells.length;
        for (let index = 0; index < this.cells.length; index += 1) {
            const button = document.createElement('button');
            button.className = 'desk-legend-collapse';
            button.type = 'button';
            button.title = '展开 / 收起指标';
            button.addEventListener('click', (event) => {
                event.stopPropagation();
                this.cellLegendCollapsed[index] =
                    !this.cellLegendCollapsed[index];
                this._syncLegendCollapse(index);
            });
            const host = this.cellLegendHosts[index] || this.legend;
            host.appendChild(button);
            this.cellLegendCollapseButtons[index] = button;
            this._syncLegendCollapse(index);
        }
    }



    /** 新价格轴出现后，量一次左轴宽度再挪指标标签（建轴要等一帧 ✓） */

    /** 无比较商品 + 有副图：隐藏 LWC 预留的空白左轴，回收那 56px ✓ */

    /** 指定格左侧价格轴宽度（没有新坐标时返回 0 ✓） */

    /** 经典 / TradingView 两套图例互斥：新样式显示每格自己的 TV 标签 ✓ */
    private _applyLegendVisibility(): void {
        const trading = this.legendStyle === 'tradingview';
        // 旧的全页 legend 容器不再承载 TV 标签（每格各一份，避免全堆在格 1 ✓）
        this.legend.style.display = 'none';
        this.legend.style.flexDirection = '';
        this.legend.style.left = '';
        this.legend.classList.toggle('desk-legend-tv-mode', trading);
        for (let index = 0; index < this.cellLegendHosts.length; index += 1) {
            const host = this.cellLegendHosts[index];
            if (!host) continue;
            host.style.display = trading ? 'flex' : 'none';
            host.style.flexDirection = trading ? 'column' : '';
            // 每格自己的左侧价格轴（比较商品等）→ 标签按该格左轴宽度让位 ✓
            host.style.left = trading
                ? `${this._leftPriceScaleWidth(index)}px` : '';
        }
        if (!this.cellLegendHosts.length) {
            // 兜底（未 mount / 旧路径）：退回原来的全局容器
            this.legend.style.display = trading ? 'flex' : 'none';
            this.legend.style.flexDirection = trading ? 'column' : '';
        }
        this.tickets.forEach((bar, index) => {
            if (bar) this._placeTicket(index, bar);
        });
        this.cellLegendCollapseButtons.forEach((button) => {
            if (button) button.style.display = trading ? '' : 'none';
        });
        // K 线信息已经包含合约名，TV 模式不再单独显示 cell title ✓
        this.cellLegendTitles.forEach((title) => {
            if (title) title.style.display = trading ? 'none' : '';
        });
        for (const handler of this.cells) {
            const div = (handler as unknown as {
                legend?: { div?: HTMLElement } | null;
            })?.legend?.div;
            if (div) {
                div.style.display = trading ? 'none' : 'flex';
                if (!div.dataset.noContextMenu) {
                    div.dataset.noContextMenu = '1';
                    div.addEventListener('contextmenu', (event) => {
                        event.preventDefault();
                        event.stopPropagation();
                    });
                }
            }
        }
    }

    private _renderLegendRows(cell = 0): void {
        this._syncDeleteButton();
        this._applyLegendVisibility();
        if (this.legendStyle === 'tradingview') {
            this._renderTradingViewLegend(cell);
            return;
        }
        const host = this.cellLegendRows[cell] || this.legendRows;
        // 从 TradingView 风格切回经典 → 清掉 TV 行签名，避免下次误判为「已渲染」✓
        host.dataset.tvSignature = '';
        const items = this.cellItems[cell] || this.legendItems;
        const hidden = this.cellHidden[cell] || this.hiddenIndicators;
        const layer = this.layers[cell] || this.indicators;
        const errorSig = this._indicatorErrorSignature?.(cell) || '';
        const errorCount = Object.keys(this._indicatorErrors?.(cell) || {}).length;
        const signature = items.map((item) => String(item.key || '')).join('|')
            + (errorSig ? `||errors:${errorSig}` : '');
        if (this.legendSig.get(cell) === signature
            && host.children.length === items.length + errorCount) {
            // ---- 原地更新（不闪 ✓）
            items.forEach((item, index) => {
                const row = host.children[index] as HTMLElement | undefined;
                if (!row) return;
                const dot = row.querySelector('i') as HTMLElement | null;
                const nameEl = row.querySelector('.k') as HTMLElement | null;
                const valueEl = row.querySelector('b') as HTMLElement | null;
                const eye = row.querySelector(
                    'button.desk-legend-icon') as HTMLButtonElement | null;
                const color = layer.styleOf(item.key).color
                    || item.color || '#90a4ae';
                if (dot && dot.style.background !== color) {
                    dot.style.background = color;
                }
                const label = item.label || item.key;
                if (nameEl && nameEl.textContent !== label) {
                    nameEl.textContent = label;
                }
                // ★ `null` 空白点 → `--`（以前 `Number(null)` = 0 → 0.000 ✗）
                const value = latestValueText(item.data);
                if (valueEl && valueEl.textContent !== value) {
                    valueEl.textContent = value;
                }
                const isHidden = hidden.has(item.key);
                if (eye && eye.classList.contains('off') !== isHidden) {
                    eye.classList.toggle('off', isHidden);
                    eye.innerHTML = `<svg width="13" height="13"
                        viewBox="0 0 24 24" aria-hidden="true">${
                        isHidden ? EYE_CLOSED : EYE_OPEN}</svg>`;
                    eye.title = isHidden ? '显示这个指标' : '隐藏这个指标';
                }
            });
            this._syncIndicatorErrorRows?.(host, cell);
        this._syncMarketDisconnectRow?.(host, cell);
            return;
        }
        this.legendSig.set(cell, signature);
        host.textContent = '';
        for (const item of items) {
            const row = document.createElement('div');
            row.className = 'desk-legend-row';
            const dot = document.createElement('i');
            // ★ 设置卡里改过颜色 → 图例的点也要跟着（后端推送的 item.color
            //   还是老颜色，`styleOf()` 里才是用户选的新颜色 ✓）
            dot.style.background = layer.styleOf(item.key).color
                || item.color || '#90a4ae';
            const name = document.createElement('span');
            name.className = 'k';
            name.textContent = item.label || item.key;
            const value = document.createElement('b');
            value.textContent = latestValueText(item.data);
            const eye = document.createElement('button');
            const isHidden = hidden.has(item.key);
            eye.className = 'desk-legend-icon' + (isHidden ? ' off' : '');
            // 真·眼睛 SVG（和 miniqt 看盘窗口同一个 ✓，以前是 emoji ✗）
            eye.innerHTML = `<svg width="13" height="13" viewBox="0 0 24 24"
                aria-hidden="true">${isHidden ? EYE_CLOSED : EYE_OPEN}</svg>`;
            eye.title = isHidden ? '显示这个指标' : '隐藏这个指标';
            eye.addEventListener('click', () =>
                this.toggleIndicator(item.key, undefined, cell));
            const gear = document.createElement('button');
            gear.className = 'desk-legend-icon desk-legend-gear';
            // 齿轮也用 miniqt 那张（以前是 ⚙ 文本，用户嫌丑 ✗）
            gear.innerHTML = `<svg width="13" height="13" viewBox="0 0 24 24"
                aria-hidden="true">${GEAR}</svg>`;
            gear.title = '修改指标参数';
            gear.addEventListener('click', () => this.editIndicator(item, gear, cell));
            row.append(dot, name, value, eye, gear);
            host.appendChild(row);
        }
        this._syncIndicatorErrorRows?.(host, cell);
        this._syncMarketDisconnectRow?.(host, cell);
    }

    /** 这一格要画的 items：被 👁 / 「显示该指标」隐藏的只打标记，
     *  **不删**（指标标签/图例行必须一直在 ✓）
     */
    private _drawItems(cell = 0, items?: IndicatorLine[]): IndicatorLine[] {
        const hidden = this.cellHidden[cell] || this.hiddenIndicators;
        const source = items || this.cellItems[cell] || this.legendItems || [];
        return source.map((item) => (hidden.has(item.key)
            ? { ...item, visible: false } : item));
    }

    /** 👁 显示 / 隐藏某个指标（按格 ✓）
     *
     * ⚠ **只隐藏指标线**：图例行 / 指标标签 / 齿轮永远都在（用户要求 ✓）。
     * 以前这里会把指标从 items 里过滤掉再 `layer.apply()` →
     * 序列和指标标签一起消失，还无法再点眼睛恢复 ✗。
     */
    toggleIndicator(key: string, visible?: boolean, cell = 0): void {
        const hidden = this.cellHidden[cell] || this.hiddenIndicators;
        const show = visible === undefined ? hidden.has(key) : !!visible;
        if (show) hidden.delete(key);
        else hidden.add(key);
        const layer = this.layers[cell] || this.indicators;
        // 眼睛与设置菜单的「显示该指标」共用同一份样式状态 ✓
        layer.setVisible(key, show);
        // ★ VP 是 canvas 覆盖层，不在 `IndicatorLayer.apply()` 里：
        //   👁 隐藏 / 显示时必须同步清理 / 重画，否则 VP 始终留在图上 ✗
        //   （这里只算“该画哪些”，**不**去删 items ✓）
        this._syncVpOverlay(cell, (this.cellItems[cell] || [])
            .filter((item) => !hidden.has(item.key)));
        this._renderLegendRows(cell);
        scheduleResizeWithRetry(() => this.resize());
    }

    /** 指标（一个 source 的所有线）是否**主图 + 副图混在一起** ✓
     *
     * `overlap` 在 Python 侧可以是字典（每条线一个布尔）→ 前端拿到的是
     * 每条线各自的 `overlay`。只要出现 True/False 混合，「位置」就不能
     * 单独设成“主图叠加 / 独立副图”（用户要求 ✓）。
     */
    private _overlayLocked(item: IndicatorLine, cell = 0): boolean {
        const sourceOf = (row: IndicatorLine) => String(
            (row as unknown as { source?: string }).source
            || String(row.key).split(':')[0]);
        const source = sourceOf(item);
        const lines = (this.cellItems[cell] || [])
            .filter((row) => sourceOf(row) === source);
        if (lines.length < 2) return false;
        const first = !!lines[0].overlay;
        return lines.some((row) => !!row.overlay !== first);
    }

    private _indicatorStyleState(item: IndicatorLine, cell = 0): IndicatorStyleState {
        const layer = this.layers[cell] || this.indicators;
        const hidden = this.cellHidden[cell] || this.hiddenIndicators;
        const saved = layer.styleOf(item.key);
        const baseKey = (item as unknown as { source?: string }).source
            || String(item.key).split(':')[0];
        const remembered = this.savedParams[baseKey] || {};
        return {
            params: { ...(item.params || {}), ...remembered },
            lineStyle: saved.lineStyle ?? (Number(item.lineStyle) || 0),
            lineWidth: saved.lineWidth ?? (Number(item.lineWidth) || 2),
            color: saved.color || item.color || '#f6c343',
            priceLine: saved.priceLine ?? (item.priceLine !== false),
            priceLabel: saved.priceLabel ?? (item.priceLabel !== false),
            visible: saved.visible ?? !hidden.has(item.key),
            crosshairMarker: saved.crosshairMarker
                ?? (item.crosshairMarker !== false),
            overlay: !!item.overlay,
            overlayLocked: this._overlayLocked(item, cell),
        };
    }

    private _openIndicatorGroupSettings(group: IndicatorGroup,
                                        anchor: HTMLElement, cell = 0): void {
        const lines: GroupLine[] = group.lines.map((line) => ({
            key: line.key,
            label: indicatorLineLabel(line),
            state: this._indicatorStyleState(line, cell),
        }));
        const first = group.lines[0];
        if (!first) return;
        const layer = this.layers[cell] || this.indicators;
        const hidden = this.cellHidden[cell] || this.hiddenIndicators;
        openIndicatorGroupSettings(
            anchor, group.label, lines[0].state.params, lines,
            {
                onApply: (params, states, overlay) => {
                    for (const entry of states) {
                        const item = group.lines.find(
                            (line) => line.key === entry.key);
                        if (!item) continue;
                        const state = { ...entry.state, params, overlay };
                        layer.applyStyle(entry.key, state);
                        const row = (this.cellItems[cell] || [])
                            .find((line) => line.key === entry.key);
                        if (row) row.color = state.color;
                        if (state.visible) hidden.delete(entry.key);
                        else hidden.add(entry.key);
                        layer.setVisible(entry.key, state.visible);
                    }
                    this._syncVpOverlay(cell, (this.cellItems[cell] || [])
                        .filter((item) => !hidden.has(item.key)));
                    const baseKey = (first as unknown as { source?: string }).source
                        || String(first.key).split(':')[0];
                    this._rememberParams(baseKey, params);
                    this.options.onCommand?.('add_indicator', {
                        symbol: this.symbolForCell(cell), key: baseKey,
                        params, overlay, update: true,
                        instance: group.identity, cell,
                    });
                    this._renderLegendRows(cell);
                    scheduleResize(() => this.resize());
                },
                onDelete: () => this.removeIndicator(
                    group.source, cell, group.identity),
                onColorPreview: (key, color) => {
                    const line = group.lines.find((item) => item.key === key);
                    if (!line) return;
                    const state = this._indicatorStyleState(line, cell);
                    layer.applyStyle(key, {...state, color});
                    const row = (this.cellItems[cell] || [])
                        .find((item) => item.key === key);
                    if (row) row.color = color;
                    this._renderLegendRows(cell);
                },
            },
            this._themeName(),
            (first as unknown as {
                paramMeta?: Record<string, ParamMeta> }).paramMeta || {},
        );
    }

    /** ⚙ 指标设置菜单（参数 / 线型 / 线宽 / 颜色 / 价格线 / 删除 ✓） */
    private _openIndicatorSettings(item: IndicatorLine, anchor: HTMLElement,
                                   cell = 0): void {
        const layer = this.layers[cell] || this.indicators;
        const hidden = this.cellHidden[cell] || this.hiddenIndicators;
        const saved = layer.styleOf(item.key);
        const overlayLocked = this._overlayLocked(item, cell);
        // ★ 当前样式（选颜色时“立即预览”用同一套默认值 ✓）
        const baseKey = (item as unknown as { source?: string }).source
            || String(item.key).split(':')[0];
        const remembered = this.savedParams[baseKey] || {};
        const currentState = (color?: string): IndicatorStyleState => ({
            // ★ 上次保存的参数优先（卡片打开就是上次用的值 ✓）
            params: { ...(item.params || {}), ...remembered },
            lineStyle: saved.lineStyle ?? (Number(item.lineStyle) || 0),
            lineWidth: saved.lineWidth ?? (Number(item.lineWidth) || 2),
            color: color || saved.color || item.color || '#f6c343',
            priceLine: saved.priceLine ?? (item.priceLine !== false),
            priceLabel: saved.priceLabel ?? (item.priceLabel !== false),
            visible: saved.visible ?? !hidden.has(item.key),
            crosshairMarker: saved.crosshairMarker
                ?? (item.crosshairMarker !== false),
            overlay: !!item.overlay,
            overlayLocked,
        });
        /** 把新颜色同时写回前端缓存的指标行（自定义图例的点也要变 ✓） */
        const rememberColor = (color?: string) => {
            if (!color) return;
            const row = (this.cellItems[cell] || [])
                .find((entry) => entry.key === item.key);
            if (row) row.color = color;
        };
        openIndicatorSettings(
            anchor,
            item.label || item.key,
            currentState(),
            {
                onApply: (state) => {
                    const wasHidden = hidden.has(item.key);
                    // 样式立刻生效 + 记住（后端全量推送时会重新套上 ✓）
                    layer.applyStyle(item.key, state);
                    rememberColor(state.color);
                    if (wasHidden === state.visible) {
                        // ★ 显示 / 隐藏 走**和图例眼睛完全同一条路径**：
                        //   以前这里把指标从 items 里删掉 → 指标线**和标签**
                        //   一起消失，和眼睛的行为不一致（用户实测 ✗）
                        this.toggleIndicator(item.key, !!state.visible, cell);
                    } else {
                        this._renderLegendRows(cell);
                    }
                    // 显示区域变了 → 重新加一次（主图 ↔ 副图）
                    if (!overlayLocked && !!state.overlay !== !!item.overlay) {
                        this.options.onCommand?.('add_indicator', {
                            symbol: this.symbolForCell(cell),
                            key: (item as unknown as { source?: string }).source
                                || String(item.key).split(':')[0],
                            params: state.params,
                            overlay: state.overlay,
                            update: true, instance: item.key,
                            cell,
                        });
                        return;
                    }
                    // ★ 记住这次参数（持久化：下次加载 / 卡片打开都用它 ✓）
                    this._rememberParams(baseKey, state.params);
                    // 参数变了 → 让后端重算
                    const before = JSON.stringify(item.params || {});
                    if (JSON.stringify(state.params) !== before) {
                        this.options.onCommand?.('add_indicator', {
                            symbol: this.symbolForCell(cell),
                            key: (item as unknown as { source?: string }).source
                                || String(item.key).split(':')[0],
                            params: state.params,
                            update: true, instance: item.key, cell,
                        });
                    }
                },
                onDelete: () => {
                    this.options.onCommand?.('remove_indicator', {
                        symbol: this.symbolForCell(cell),
                        key: (item as unknown as { source?: string }).source
                            || String(item.key).split(':')[0],
                        cell,
                    });
                },
                // ★ 选颜色 → 立即预览（不用等「应用」，用户要求 ✓）
                onColorPreview: (color) => {
                    layer.applyStyle(item.key, currentState(color));
                    rememberColor(color);
                    this._renderLegendRows(cell);
                },
            },
            this._themeName(),
            (item as unknown as {
                paramMeta?: Record<string, Record<string, number>> }).paramMeta
                || {},
        );
    }

    /** ⚙ 改参数：**就地输入**（保留旧 API ✓） */
    editIndicator(item: IndicatorLine, anchor?: HTMLElement | null,
                  cell = 0): void {
        const params = { ...(item.params || {}) } as Record<string, unknown>;
        if (!Object.keys(params).length) {
            this.toast(`${item.label || item.key} 没有可调参数`);
            return;
        }
        openParamPopover(
            anchor || null,
            item.label || item.key,
            params,
            (values) => {
                const baseKey = (item as unknown as { source?: string }).source
                    || String(item.key).split(':')[0];
                this._rememberParams(baseKey, values);
                this.options.onCommand?.('add_indicator', {
                    symbol: this.symbolForCell(cell),
                    key: baseKey, params: values,
                    update: true, instance: item.key, cell,
                });
            },
            this._themeName(),
        );
    }

    /**
     * 记住某个指标的参数（用户 2026-11-19 要求**持久化**）✓
     *
     * * 内存里立刻更新 → 卡片 / 弹窗下次打开就是新值；
     * * 同时 `set_setting indicator_params` 落盘 → 重启 desk 后仍在 ✓。
     */
    private _rememberParams(key: string,
                            params: Record<string, unknown>): void {
        if (!key || !params) return;
        const merged = { ...(this.savedParams[key] || {}), ...params };
        this.savedParams = { ...this.savedParams, [key]: merged };
        try {
            this.options.onCommand?.('set_setting', {
                key: 'indicator_params',
                value: JSON.stringify(this.savedParams),
            });
        } catch { /* ignore */ }
    }

    /** 每格指标一起换（布局应用时用 ✓） */
    setCellIndicatorMap(map: Record<string, IndicatorPayload>): void {
        Object.entries(map || {}).forEach(([key, payload]) => {
            this.setCellIndicators(Number(key) || 0, payload);
        });
    }

    /** 交易开关（实盘 → 前端二次确认 ✓） */
    setTrading(enabled: boolean, real = false): void {
        this.book.setTrading(enabled, real);
        this.setTradingState(enabled, real);
    }

    /** 底部「交易账户」面板（11 卡 + 4 表 + 多账户）✓ */
    setAccount(payload: AccountPayload): void {
        this.lastAccountPayload = payload;
        this.dock.setAccount(payload);
        const cell = Math.max(0, Number(this.activeCell) || 0);
        this.sideRail?.setAccount?.(payload as never,
            String(this.cellSymbols?.[cell]
                || this.options.symbol || ''));
        if (this.replaying) this._syncReplayTicketPosition(payload);
    }

    /** 回放账户补丁 → 同步右侧四按钮的多 / 空持仓（不再被快期 0 仓顶掉 ✓） */
    private _syncReplayTicketPosition(payload: AccountPayload): void {
        const position = (payload as unknown as {
            position?: {long?: number; short?: number};
        }).position;
        if (position && (position.long !== undefined
                || position.short !== undefined)) {
            this.ticket?.setPosition(Number(position.long) || 0,
                                     Number(position.short) || 0);
            return;
        }
        // 兜底：从持仓表统计（后端老版本 / 缺少 position 字段时）
        const tables = payload.tables || {};
        const rows = (tables.positions?.rows || []) as unknown[][];
        const focus = String(this.tradeSymbol || this.options.symbol || '');
        const hit = (code: string): boolean => {
            if (!focus || !code) return true;
            if (code === focus) return true;
            const bare = code.split('.').pop() || code;
            const want = focus.split('.').pop() || focus;
            return bare === want || code.endsWith(focus)
                || focus.endsWith(code);
        };
        let long = 0;
        let short = 0;
        let matched = false;
        const take = (row: unknown[]): void => {
            const side = String(row?.[1] ?? '');
            const qty = Math.max(0, Number(row?.[2]) || 0);
            if (side.includes('空')) short += qty;
            else if (side.includes('多')) long += qty;
            matched = true;
        };
        for (const row of rows) {
            if (!hit(String(row?.[0] ?? ''))) continue;
            take(row);
        }
        if (!matched && rows.length === 1) take(rows[0]);
        if (matched) this.ticket?.setPosition(long, short);
    }

    /** 运行日志（成交/委托/切换账户…）✓ */
    appendLog(text: string, level = 'info', ts = ''): void {
        this.dock.appendLog(text, level, ts);
    }

    /**
     * 净仓 → **该格**买卖盘标签（多仓右侧平仓 / 空仓左侧平仓 ✓）
     *
     * 多布局每格一个合约 → 净仓必须按格来（以前一个 `ticketNet` 混在一起 ✗）
     */
    private _setTicketPosition(
            payload: { long?: PosSide | null; short?: PosSide | null },
            cell = 0): void {
        const index = this._cellIndex(cell);
        const long = Number(payload?.long?.volume || 0);
        const short = Number(payload?.short?.volume || 0);
        this._ensureTickets();
        this.tickets[index]?.setNet(Math.round(long - short));
        // ★ 交易面板的四按钮只看**当前交易标的**那一格（多 / 空各多少手 ✓）
        //   以前固定吃「第 1 格」→ 点第 2 格（黄金空仓）时，格 1（白银空 3 手）
        //   每拍把按钮组顶回「空仓」→ 两组之间来回跳 ✗（用户 2026-11-08）
        if (this._isTradeCell(index)) {
            this.ticket?.setPosition(long, short);
        }
    }

    /** 这一格是不是**当前交易标的**所在的格（没有标的时第 1 格算 ✓） */
    private _isTradeCell(index: number): boolean {
        const focus = this.tradeSymbol || this.options.symbol;
        const symbol = this.cellSymbols[index]
            || (index === 0 ? this.options.symbol : '');
        if (!focus) return index === 0;
        return !!symbol && symbol === focus;
    }

    /** 导出历史（`app.ts` 收到 `exports` 补丁时分发过来 ✓） */
    setExports(items: ExportRow[]): void {
        this.exportRows = Array.isArray(items) ? items : [];
    }

    /** 导出历史菜单（**看盘页不再有入口**，留给报价页共用实现 ✓） */
    openExportHistory(anchor?: HTMLElement): void {
        const button = anchor || this.exportButton;
        if (!button) return;
        this.options.onCommand?.('exports', {});
        showExportHistory(button, this.exportRows, {
            onOpen: (path, folder) => this.options.onCommand?.(
                'open_export', { path, folder: !!folder }),
            onDelete: (path) => this.options.onCommand?.(
                'export_remove', { path }),
            onClear: () => this.options.onCommand?.('exports_clear', {}),
        });
    }

    /** 播放条开关只看「行情报价页」了 —— 这里保留状态同步（无按钮 ✓） */

    private _refreshSymbolButton(): void {
        const symbol = this.cellSymbols[this.activeCell]
            || this.options.symbol;
        const name = this.options.nameOf?.(symbol) || this.options.name || '';
        this._setSymbolButton(symbol, name);
    }

    /** 名称补丁/重复打开 → 更新名称，不重载 K 线 ✓ */
    setName(name: string): void {
        if (!name) return;
        this.options.name = name;
        this._refreshSymbolButton();
        this._refreshWatermarks();
    }

    /** 行情名称补丁到达 → 只刷新水印，不重建图表 ✓ */
    refreshWatermark(): void {
        this._refreshWatermarks();
    }

    /** 每格水印（代码 / 名称；设置或右键切换后立即刷新 ✓） */
    private _refreshWatermarks(): void {
        // ★ 清掉挂在整页 host 上的旧水印：单图 → 多布局时 host 里换成了
        //   grid，但 host 直接子节点水印不会随旧 grid 删除 → 会显示在整个
        //   布局正中间（用户 2026-12-16 实测切换 9 格图时出现 ✓）
        if (this.cellElements.length) {
            try {
                updateChartWatermark(this.host, {
                    on: false, mode: 'code', code: '',
                });
            } catch { /* ignore */ }
        }
        const hosts = this.cellElements.length
            ? this.cellElements : [this.host];
        hosts.forEach((host, index) => {
            const symbol = this.symbolForCell(index) || this.options.symbol;
            const name = this._cellDisplayName(index);
            updateChartWatermark(host, {
                on: this._cellSnapshot(index).watermark,
                mode: this.watermarkMode,
                code: symbol, name,
            });
        });
    }

    /** 设置页切换指标标签样式：不等后端 settings 回推，立即重画 ✓ */

    /** 偏好设置 + 全局默认图表样式（后端落盘）✓ */
    /** 只更新编辑器设置（不触碰图表设置默认值 ✓ 2026-12-24） */
    setEditorSettings(values: Record<string, unknown> | null | undefined): void {
        if (!values) return;
        this.editorSettings = { ...this.editorSettings, ...values };
        this.editor?.applyEditorSettings?.(values);
        this.sideRail?.setPiSettings?.(values);
    }

    setSettings(settings: Record<string, unknown>): void {
        this.setEditorSettings(settings);
        if (settings?.drawing_defaults
                && typeof settings.drawing_defaults === 'object') {
            saveDrawingDefaults(settings.drawing_defaults as never);
        }
        if (settings?.drawing_tool_defaults
                && typeof settings.drawing_tool_defaults === 'object') {
            replaceToolDrawingDefaults(settings.drawing_tool_defaults);
        }
        this.setChartAdjustFromSettings?.(settings);
        if (settings?.chart_status_auto_hide_seconds !== undefined) {
            const rawSeconds = Number(settings.chart_status_auto_hide_seconds);
            this.chartStatusAutoHideSeconds = [10, 20, 30, 40, 50, 60]
                .includes(rawSeconds) ? rawSeconds : 10;
        }
        const theme = this._themeName();
        const nextDefaults = globalDefaultsFromSettings(
            settings, this.chartGroup, theme);
        const wasRealLog = this.cellSettings.some((snap) =>
            !!snap && snap.extra.axes.mode === 'real-log');
        this.globalDefaults = nextDefaults;
        this.watermarkMode = watermarkMode(settings?.watermark_mode);
        const legendStyle = String(
            settings?.indicator_legend_style || 'tradingview');
        const nextLegendStyle = legendStyle === 'classic'
            ? 'classic' : 'tradingview';
        const hasLegendStyle = Object.prototype.hasOwnProperty.call(
            settings || {}, 'indicator_legend_style');
        if (nextLegendStyle !== this.legendStyle || hasLegendStyle) {
            this.legendStyle = nextLegendStyle;
            if (this.attached) {
                for (let cell = 0; cell < this.cells.length; cell += 1) {
                    this._renderLegendRows(cell);
                }
            }
        }
        this.dataLength = Math.max(0, Number(settings?.chart_data_length) || 0);
        this.symbolSearchDisplay = String(
            settings?.symbol_search_display || 'name').toLowerCase()
            === 'code' ? 'code' : 'name';
        this.symbolSearch?.setDisplay(this.symbolSearchDisplay);
        this._refreshSymbolButton();
        const ticker = settings?.ticker_only_quoted;
        this.tickerOnlyQuoted = ticker === true || ticker === 1
            || ticker === 'true';
        this._syncTickerButton();
        const dockHeight = Number(settings?.dock_height);
        if (Number.isFinite(dockHeight) && dockHeight >= 140) {
            this.dockHeight = Math.round(dockHeight);
            const total = this.element.offsetHeight
                || this.element.clientHeight;
            if (total > 240) this.dockRatio = this.dockHeight / total;
            if (this.dockSplitter) {
                this._applyDockRatio(total);
                this.dock.element.style.height = `${this.dockHeight}px`;
            }
        }
        setPickerRemote(settings?.indicator_picker_state);
        try {
            const table = settings?.indicator_params;
            if (table && typeof table === 'object') {
                this.savedParams = table as Record<string,
                    Record<string, unknown>>;
            }
        } catch { /* 坏数据 → 忽略 ✓ */ }
        const filter = String(settings?.indicator_overlay_filter || 'all');
        this.indicatorFilter = filter === 'main' || filter === 'sub'
            ? filter : 'all';
        this.indicatorPicker?.setOverlayFilter(this.indicatorFilter);
        const refreshMs = Number(settings?.indicator_refresh_interval_ms);
        this.tableIntervalMs = Number.isFinite(refreshMs)
            ? Math.max(10, Math.min(3000, refreshMs)) : 1000;
        this.tableNewBarOnly = settings?.indicator_custom_new_bar === true;
        const markerRaw = (settings || {})[markerSettingKey(this.chartGroup)];
        if (markerRaw !== undefined && markerRaw !== null) {
            this.markerStore = normalizeMarkerStore(markerRaw);
            this._syncAllMarkers();
        }
        // ★ 全局默认变化 → 只有“跟随全局默认”的格子同步更新；
        //   已自定义覆盖的格子保持自己的设置 ✓
        this._ensureCellSettings();
        for (let cell = 0; cell < this.cells.length; cell += 1) {
            if (!this.cellCustom[cell]) {
                const prevTickets = !!this.cellSettings[cell]?.tickets;
                const next = cloneChartSettings(nextDefaults);
                next.tickets = prevTickets;
                this.cellSettings[cell] = next;
            }
        }
        this._lastRealLogMode = this.cellSettings.some((snap) =>
            !!snap && snap.extra.axes.mode === 'real-log') ? 'log' : 'none';
        this._applyAllCellSettings();
        if (this._cellSnapshot(0).taBadge) this.requestTaSignal(true);
        else this.taBadge?.remove();
        void wasRealLog;
    }

    /**
     * 「设置 → 图表设置」：涨跌色 / 鼠标标签色（立即生效 ✓）
     *
     * ⚠ 「图表字体大小」设置已**删除**（用户 2026-12-08：界面缩放已经能整体
     * 放大缩小，单独调图表字号没必要）→ 字号固定 `DEFAULT_CHART_FONT`（13px，
     * 是布局像素，会跟着「界面缩放」一起缩放 ✓）。
     * 键名和后端 `user_prefs.SETTING_KEYS` 一致。
     */
    setChartConfig(values: Record<string, unknown>): void {
        if (!values) return;
        // ★ 时间轴压缩（去休市缺口）：设置页开关 → 立刻重画 ✓
        if ('chart_compress_gaps' in values) {
            const raw = values.chart_compress_gaps;
            if (raw !== null && raw !== undefined && raw !== '') {
                const on = raw !== false && Number(raw) !== 0
                    && String(raw) !== 'false';
                if (on !== this.compressGaps) this.setCompressGaps(on);
            }
        }
        if ('drawing_defaults' in values && values.drawing_defaults
                && typeof values.drawing_defaults === 'object') {
            saveDrawingDefaults(values.drawing_defaults as never);
        }
        if ('drawing_tool_defaults' in values
                && values.drawing_tool_defaults
                && typeof values.drawing_tool_defaults === 'object') {
            replaceToolDrawingDefaults(values.drawing_tool_defaults);
        }
        const theme = this._themeName();
        if ('chart_status_auto_hide_seconds' in values) {
            const rawSeconds = Number(values.chart_status_auto_hide_seconds);
            this.chartStatusAutoHideSeconds = [10, 20, 30, 40, 50, 60]
                .includes(rawSeconds) ? rawSeconds : 10;
        }
        const base = defaultChartSettingsSnapshot({ theme });
        let changedDefaults = false;
        if ('chart_defaults' in values && values.chart_defaults
                && typeof values.chart_defaults === 'object') {
            this.globalDefaults = normalizeChartSettingsSnapshot(
                values.chart_defaults, this.globalDefaults);
            changedDefaults = true;
        }
        if ('chart_color_up' in values || 'chart_color_down' in values) {
            this.globalDefaults = normalizeChartSettingsSnapshot({
                ...this.globalDefaults,
                bodyUp: String(values.chart_color_up || '')
                    || this.globalDefaults.bodyUp || base.bodyUp,
                bodyDown: String(values.chart_color_down || '')
                    || this.globalDefaults.bodyDown || base.bodyDown,
            }, this.globalDefaults);
            changedDefaults = true;
        }
        if ('position_line' in values) {
            this.globalDefaults = normalizeChartSettingsSnapshot({
                ...this.globalDefaults,
                positionLine: values.position_line !== false,
            }, this.globalDefaults);
            changedDefaults = true;
        }
        if ('order_line' in values) {
            this.globalDefaults = normalizeChartSettingsSnapshot({
                ...this.globalDefaults,
                orderLine: values.order_line !== false,
            }, this.globalDefaults);
            changedDefaults = true;
        }
        if ('chart_pane_ratio' in values) {
            this.globalDefaults = normalizeChartSettingsSnapshot({
                ...this.globalDefaults,
                paneRatio: values.chart_pane_ratio,
            }, this.globalDefaults);
            changedDefaults = true;
        }
        if ('chart_alert_lines' in values) {
            this.globalDefaults = normalizeChartSettingsSnapshot({
                ...this.globalDefaults,
                alertLines: values.chart_alert_lines !== false,
            }, this.globalDefaults);
            changedDefaults = true;
        }
        if ('chart_events_visible' in values) {
            this.globalDefaults = normalizeChartSettingsSnapshot({
                ...this.globalDefaults,
                events: values.chart_events_visible !== false,
            }, this.globalDefaults);
            changedDefaults = true;
        }
        if ('ta_badge' in values) {
            this.globalDefaults = normalizeChartSettingsSnapshot({
                ...this.globalDefaults,
                taBadge: values.ta_badge === true,
            }, this.globalDefaults);
            changedDefaults = true;
        }
        if ('watermark' in values) {
            this.globalDefaults = normalizeChartSettingsSnapshot({
                ...this.globalDefaults,
                watermark: values.watermark !== false,
            }, this.globalDefaults);
            changedDefaults = true;
        }
        if (changedDefaults) {
            this._ensureCellSettings();
            for (let cell = 0; cell < this.cells.length; cell += 1) {
                if (!this.cellCustom[cell]) {
                    const prevTickets = !!this.cellSettings[cell]?.tickets;
                    const next = cloneChartSettings(this.globalDefaults);
                    next.tickets = prevTickets;
                    this.cellSettings[cell] = next;
                }
            }
            this._applyAllCellSettings();
            this._syncRealLogBackend();
        }
        if ('chart_crosshair_style' in values) {
            this.crosshairStyle = String(
                values.chart_crosshair_style || 'classic');
            this._applyCrosshairStyle();
            for (const cell of this.cells) {
                const box = (cell as unknown as {
                    toolBox?: { setCrosshairStyle?: (value: string) => void };
                }).toolBox;
                box?.setCrosshairStyle?.(this.crosshairStyle);
            }
        }
        if ('chart_color_crosshair' in values) {
            this.customCrosshair = String(values.chart_color_crosshair || '');
            this._applyCrosshairStyle();
        }
    }

    /** 十字线样式（默认跟随主题；设置里可选预设）✓ */

    /** 主题色（theme_accent）变化时刷新十字线标签 ✓ */

    /** 兼容旧调用名（主题切换时使用 ✓） */
    private _applyCrosshairColor(): void {
        this._applyCrosshairStyle();
    }

    /** 小数位（合约最小变动价位 → 2 位 / 3 位 ✓） */
    setDecimals(decimals: number): void {
        if (!Number.isFinite(decimals)) return;
        const value = Math.max(0, Math.min(6, Math.round(decimals)));
        if (value === this.ticketDecimals) return;
        this.ticketDecimals = value;
        for (let index = 0; index < this.tickets.length; index += 1) {
            this.tickets[index]?.setDecimals(value);
        }
        this.alertDialog?.setDecimals(value);
    }

    /**
     * 二级报价（5 档 + 信息 + 分笔）—— 只读，P4 才有下单按钮 ✓
     *
     * `cell` 指定时只刷那一格的买卖盘（多布局每格自己的合约 ✓）
     */
    setBook(data: BookData, cell?: number): void {
        const decimals = Number((data as unknown as { decimals?: number })
            .decimals);
        if (Number.isFinite(decimals)) this.setDecimals(decimals);
        const multiple = Number((data as unknown as {
            volume_multiple?: number }).volume_multiple);
        const marginRate = Number((data as unknown as {
            margin_rate?: number }).margin_rate);
        if (Number.isFinite(multiple) && multiple > 0) {
            const symbol = String(data.symbol
                || this.cellSymbols[Number(cell) || 0]
                || this.options.symbol || '');
            if (symbol) {
                this.contractMultiples.set(symbol, multiple);
                if (Number.isFinite(marginRate) && marginRate > 0) {
                    this.contractMargins.set(symbol, marginRate);
                }
                for (let index = 0; index < this.cells.length; index += 1) {
                    const cellSymbol = String(this.symbolForCell?.(index)
                        || this.options.symbol || '');
                    const value = this.contractMultiples.get(cellSymbol);
                    const margin = this.contractMargins.get(cellSymbol);
                    (this.cells[index] as any)?.toolBox?.setContractMeta?.({
                        pointValue: value || 1,
                        marginRate: margin || 0,
                        symbol: cellSymbol,
                    });
                }
            }
        }
        const book = { bids: data.bids || [], asks: data.asks || [] };
        const bookSymbol = String(data.symbol || '');
        // ★ 带 `cell`：**只**刷那一格的买卖盘（`book_watch` 按格推的 ✓）
        //   不能顺手改右侧「二级报价」面板，否则两格同时开着眼睛时会来回跳 ✗
        if (typeof cell === 'number' && Number.isFinite(cell)) {
            this.setTicketBook(book, cell);
            return;
        }
        // ★ 多布局：不是**当前焦点合约**（鼠标最后点的那一格）的盘口就丢掉 ——
        //   否则格 1 的盘口补丁会把面板标题从格 2 又改回格 1 ✗（用户实测 2026-11-04）
        if (this._isStaleBook(data)) {
            this.setTicketBook({ ...book, symbol: bookSymbol });
            return;
        }
        // ★ 价格步进 = 合约最小变动价位（上下键 / 箭头按它调 ✓）
        const tick = Number((data as unknown as { price_tick?: number })
            .price_tick);
        if (Number.isFinite(tick) && tick > 0) {
            this.ticketPriceTick = tick;
            this.ticket?.setStep(tick);
        }
        // ★ 价格框为空时 ↑↓ 用买一 / 卖一（用户 2026-11-05 ✓）
        const bidOne = Number((data.bids || [])[0]?.price);
        const askOne = Number((data.asks || [])[0]?.price);
        this.ticket?.setBookPrices(
            Number.isFinite(bidOne) ? bidOne : null,
            Number.isFinite(askOne) ? askOne : null);
        this.book.setBook(data);
        // 没有 `cell` = **当前焦点合约**的盘口：面板 + 同名格的买卖盘都刷新 ✓
        const infoSymbol = String(data.symbol || this.options.symbol || '');
        this.sideRail?.setCurrent?.(infoSymbol,
            this.options.nameOf?.(infoSymbol) || String(this.options.name || ''),
            (data.info || {}) as Record<string, unknown>);
        this.setTicketBook({ ...book, symbol: bookSymbol });
        // ★ 价格框跟随**当前交易标的**的最新价（用户手填过就不动 ✓）
        const target = this.tradeSymbol || this.options.symbol;
        if (!data.symbol || data.symbol === target) {
            const last = Number((data.info as unknown as { last?: number })?.last);
            if (Number.isFinite(last) && last > 0) this.ticket?.setPrice(last);
        }
        // 买卖盘价格跟买一/卖一走，不填最新价 ✓
    }

    /**
     * 持仓线：多/空取**手数多的那一侧**的均价画虚线（同 miniqt ✓）。
     * 没有持仓 → 移除。
     */
    /**
     * **价格闸门**（v1.3.7-111）：线（持仓 / 挂单 / 预警）的价格必须落在
     * 当前格 K 线的价格带里，否则一律不画 / 立刻撤掉。
     *
     * 用户实测：清仓后旧合约（约 800）的持仓线还在，切到新合约（约 9000）时
     * 价格轴被拉到 0~12000 → 新 K 线被压成一条线 ✗。
     * 根因是"删线"依赖「补丁能对上页面」这一前提（切合约 / 清仓 / 迟到补丁
     * 任一环节对不上就会漏），所以这里加一道**与补丁无关**的兜底：
     * 价格明显不属于当前标的的线，无论谁画的都不显示。
     */
    private _priceBand(cell = 0): [number, number] | null {
        const bars = (this.cellBars[cell] && this.cellBars[cell].length
            ? this.cellBars[cell] : (cell === 0 ? this.bars : [])) || [];
        let low = Number.POSITIVE_INFINITY;
        let high = Number.NEGATIVE_INFINITY;
        // 只看最后 300 根（可视区附近；老数据不复权时价格可能差很远 ✓）
        for (const bar of bars.slice(-300)) {
            for (const value of [bar.low, bar.high, bar.close]) {
                const price = Number(value);
                if (Number.isFinite(price) && price > 0) {
                    low = Math.min(low, price);
                    high = Math.max(high, price);
                }
            }
        }
        if (!Number.isFinite(low) || !Number.isFinite(high) || high <= 0) {
            return null;
        }
        if (high === low) {
            const pad = Math.max(high * 0.02, 1e-6);
            return [low - pad, high + pad];
        }
        return [low, high];
    }

    /** 这条线的价格属于当前标的吗？（没有 K 线时一律放行 ✓） */
    private _priceFits(price: number, cell = 0, margin = 0.5): boolean {
        const band = this._priceBand(cell);
        if (!band) return true;
        const value = Number(price);
        if (!Number.isFinite(value) || value <= 0) return false;
        const [low, high] = band;
        // 上下各留 50%（涨跌停 / 挂单挂远一点都还算合理）
        return value >= low * (1 - margin) && value <= high * (1 + margin);
    }

    /** 撤掉所有「价格不属于当前标的」的线（换合约 / 新 K 线到达时调用 ✓） */
    pruneForeignLines(): void {
        let dropped = 0;
        for (const [cell, bucket] of [...this.positionLinesByCell]) {
            const keep: typeof bucket = [];
            for (const item of bucket) {
                if (this._priceFits(item.price, cell)) {
                    keep.push(item);
                    continue;
                }
                try { item.line.detach(); } catch { /* ignore */ }
                dropped += 1;
            }
            if (keep.length) this.positionLinesByCell.set(cell, keep);
            else this.positionLinesByCell.delete(cell);
        }
        this.positionBadges = this.positionBadges.filter((badge) => {
            const cell = Math.max(0, Number(badge.dataset.cell) || 0);
            if (this._priceFits(Number(badge.dataset.price), cell)) return true;
            badge.remove();
            dropped += 1;
            return false;
        });
        for (const [cell, lines] of [...this.orderLinesByCell]) {
            const keep: typeof lines = [];
            for (const item of lines) {
                if (this._priceFits(item.price, cell)) {
                    keep.push(item);
                    continue;
                }
                try { item.line.detach(); } catch { /* ignore */ }
                item.badge.remove();
                dropped += 1;
            }
            if (keep.length) this.orderLinesByCell.set(cell, keep);
            else this.orderLinesByCell.delete(cell);
        }
        const alerts: typeof this.alertLines = [];
        for (const item of this.alertLines) {
            if (this._priceFits(item.price, 0)) {
                alerts.push(item);
                continue;
            }
            try { item.line.detach(); } catch { /* ignore */ }
            item.badge.remove();
            dropped += 1;
        }
        this.alertLines.length = 0;
        this.alertLines.push(...alerts);
        if (dropped) {
            this.positionKey = '';
            this._placePositionBadge();
            this._stackLineBadges();
            this.sideRail?.refreshObjectsIfOpen?.();
            console.info(`[chart] 撤掉 ${dropped} 条不属于当前标的的线`);
        }
    }

    /** 每格最近一次的持仓（`setPositionLines(true)` 重画时用 ✓） */
    private readonly lastPositions = new Map<number, {
        long?: PosSide | null; short?: PosSide | null; tradeable?: boolean;
    }>();

    setPosition(payload: {
        long?: PosSide | null; short?: PosSide | null; tradeable?: boolean;
    }, cell = 0, symbol = ''): void {
        const index = Math.max(0, Math.min(Number(cell) || 0,
                                         Math.max(0, this.cells.length - 1)));
        // ★ v1.3.7-111：补丁带了**别的合约**（清仓 / 迟到推送）→ 一律不画，
        //   顺便把这一格上不属于当前合约的线撤掉（价格轴就不会被拉爆 ✓）
        const own = String(this.cellSymbols[index] || this.options.symbol || '');
        if (symbol && own && symbol !== own) {
            // 别的合约的持仓补丁：**什么都不动**（本格自己的线要留着 ✓）
            return;
        }
        this.lastPositions.set(index, payload);
        // 交易面板的净仓只跟**当前交易标的**走（多格时不能混在一起 ✓）
        // ★ 每格自己的买卖盘都要更新（以前只喂格 1 ✗）
        this._setTicketPosition(payload, index);
        // ⚠ 这里**不能**再加 `index === 0`：格 1 的持仓每拍都会把交易面板
        //   顶回去 → 点第 2 格时空仓/持仓两组按钮来回跳（用户实测 2026-11-08 ✗）
        this._applyPositionLine(payload, index);
        this.sideRail?.refreshObjectsIfOpen?.();
    }

    /** 真正画某一格的持仓线（`setPosition` 内部用 ✓） */
    private _applyPositionLine(payload: {
        long?: PosSide | null; short?: PosSide | null;
        tradeable?: boolean }, cell = 0): void {
        this.hidePositionLine(cell);
        if (!this._cellSnapshot(cell).positionLine) return;
        const handler = this.cells[cell];
        if (!handler) return;
        const tail = (this.cellBars[cell] || []).slice(-1)[0] as
            { close?: number } | undefined;
        const fallback = Number(tail?.close) || 0;
        const sides = [payload.long, payload.short].filter(
            (side): side is PosSide => !!side && !!side.volume
                && (Number(side.avg) > 0 || fallback > 0))
            // ★ v1.3.7-111：价格不在当前标的区间（迟到补丁 / 旧合约）→ 不画
            .filter((side) => this._priceFits(
                Number(side.avg) > 0 ? Number(side.avg) : fallback, cell));
        if (!sides.length) return;
        const keys: string[] = [];
        for (const side of sides) {
            const short = side.side === '空';
            const avg = Number(side.avg) > 0 ? Number(side.avg) : fallback;
            const profit = Number(side.profit ?? 0);
            const dirText = ct(short ? '空仓' : '多仓');
            const pnlText = ct(profit >= 0 ? '盈利' : '亏损');
            const text = `${dirText} ${Math.round(side.volume || 0)}${ct('手')} `
                + `${pnlText}${Math.abs(profit).toFixed(2)}`;
            const color = short ? '#ef5350' : '#26a69a';
            const line = new HorizontalLine(
                { time: null, logical: 0 as never, price: avg },
                {
                    lineColor: color,
                    lineStyle: 2 as never,
                    width: 1,
                    text,
                    axisLabelVisible: false,
                    labelVisible: false,
                },
                null,
            );
            try {
                const series = handler.series as unknown as
                    { attachPrimitive: Function };
                series.attachPrimitive(line);
                const bucket = this.positionLinesByCell.get(cell) || [];
                bucket.push({ side: short ? 'short' : 'long', line,
                              price: avg });
                this.positionLinesByCell.set(cell, bucket);
                keys.push(`${side.side}${side.volume}${avg}`);
                // ★ 标签绑在**持仓所在那一格**（多布局每格各一根 ✓）
                this._addPositionBadge(
                    avg, text, color, cell,
                    short ? 'short' : 'long', Math.round(side.volume || 0));
            } catch {
                try { line.detach(); } catch { /* ignore */ }
            }
        }
        this.positionKey = keys.join('|');
        this._placePositionBadge();
    }

    get positionLineKey(): string {
        return this.positionKey;
    }

    private _addPositionBadge(price: number, text: string,
                              color: string, cell = 0,
                              side = 'long', volume = 0): void {
        const badge = document.createElement('div');
        badge.className = 'desk-pos-badge';
        const label = document.createElement('span');
        label.className = 'desk-badge-label';
        label.textContent = text;
        badge.appendChild(label);
        badge.style.borderColor = color;
        badge.style.color = color;
        badge.dataset.price = String(price);
        badge.dataset.text = text;
        badge.dataset.cell = String(cell);
        badge.dataset.side = side;
        badge.dataset.volume = String(volume);
        badge.style.display = '';
        addBadgeAction(badge, (event) => {
            this._openPositionBadgeMenu(badge, event);
        });
        this.element.appendChild(badge);
        this.positionBadges.push(badge);
    }

    private _openPositionBadgeMenu(badge: HTMLElement,
                                   event: MouseEvent): void {
        const cell = Math.max(0, Number(badge.dataset.cell) || 0);
        const symbol = this.cellSymbols[cell] || this.options.symbol;
        const side = badge.dataset.side === 'short' ? '空' : '多';
        const volume = Math.max(0, Math.round(Number(badge.dataset.volume)));
        const ctx = { cell, symbol, side, volume };
        openBadgeMenu(event, [{
            label: `市价平仓（${side} ${volume || ''} 手）`,
            run: () => this._lineAction('position_line', 'close', ctx),
        }, {
            label: '平掉该合约全部持仓',
            separator: true,
            run: () => this._lineAction('position_line', 'close_all', ctx),
        }]);
    }

    /** 持仓线 / 挂单线 / 预警线的统一操作（图内标签「⋯」与对象表共用 ✓） */
    private _lineAction(kind: string, action: string,
                        item: Record<string, any>): void {
        const cell = Math.max(0, Number(item?.cell) || 0);
        if (kind === 'alert_line') {
            const raw = (item?.raw && typeof item.raw === 'object')
                ? item.raw : item;
            const id = raw?.id ?? item?.id;
            if (action === 'delete') {
                this.options.onCommand?.('drop_alert', { id });
            } else if (action === 'edit') {
                this._openAlertEditor(raw);
            }
            return;
        }
        if (kind === 'order_line') {
            const raw = (item?.raw && typeof item.raw === 'object')
                ? item.raw : item;
            const symbol = String(item?.symbol || raw?.symbol
                || this.cellSymbols[cell] || this.options.symbol || '');
            const orderId = String(item?.id ?? raw?.id ?? '');
            if (action === 'cancel') {
                this.options.onCommand?.('order_action', {
                    action: 'cancel', symbol, order_id: orderId,
                    page: this.pageId, cell,
                });
            } else if (action === 'modify') {
                this._openOrderEditor({ ...raw, id: orderId }, cell);
            }
            return;
        }
        if (kind === 'position_line') {
            const symbol = String(item?.symbol || this.cellSymbols[cell]
                || this.options.symbol || '');
            if (action === 'close') {
                const side = String(item?.side || '多');
                const volume = Math.max(0,
                    Math.round(Number(item?.volume) || 0));
                this._marketClosePosition(symbol, volume, side, cell);
            } else if (action === 'close_all') {
                this._marketClosePosition(symbol, 0, '', cell);
            }
        }
    }

    private _marketClosePosition(symbol: string, volume: number,
                                 side: string, cell: number): void {
        const label = side
            ? ctf('{v1} {v2} 手', { v1: ct(side), v2: volume || '' })
            : ct('全部持仓');
        if (this.accountReal && !window.confirm(ctf(
            '【实盘】市价平仓 {v1} {v2} 确认执行？',
            { v1: symbol, v2: label }))) {
            return;
        }
        this.options.onCommand?.('position_action', {
            action: 'close', symbol, volume, side,
            page: this.pageId, cell,
        });
    }

    /**
     * 把持仓色块放到**对应格子**的左侧（跟着均价高度 ✓）
     *
     * 多布局：每格用自己的 `pane` / `priceToCoordinate`（以前全用 `cells[0]`，
     * 第二格的持仓线标签会跑到整页左下角 ✗）；均价在可视区间外时贴上下沿 ✓
     */
    private _placePositionBadge(): void {
        const hostRect = this.element.getBoundingClientRect();
        const groups = new Map<number, HTMLDivElement[]>();
        for (const badge of this.positionBadges) {
            const cell = Math.max(0, Number(badge.dataset.cell) || 0);
            const list = groups.get(cell) || [];
            list.push(badge);
            groups.set(cell, list);
        }
        for (const [cellIndex, badges] of groups) {
            const cell = this.cells[cellIndex] as unknown as {
                series?: { priceToCoordinate?: (p: number) => number | null };
                chart?: { panes?: () => Array<{ getHTMLElement?: Function }> };
            } | undefined;
            const pane = cell?.chart?.panes?.()?.[0]?.getHTMLElement?.();
            if (!pane) {
                for (const badge of badges) badge.style.display = 'none';
                continue;
            }
            const paneRect = pane.getBoundingClientRect();
            const left = paneRect.left - hostRect.left + 8;
            let topOffset = 0;
            let bottomOffset = 0;
            for (const badge of badges) {
                const price = Number(badge.dataset.price);
                const y = Number.isFinite(price)
                    ? cell?.series?.priceToCoordinate?.(price) : null;
                if (y === null || y === undefined || !Number.isFinite(y)) {
                    badge.style.display = 'none';
                    continue;
                }
                const text = String(badge.dataset.text || '');
                badge.style.left = `${left}px`;
                badge.style.display = '';
                if (y < 0) {
                    const label = badge.querySelector('.desk-badge-label') as HTMLElement | null;
                    (label || badge).textContent = `↑ ${text}`;
                    badge.style.top = `${paneRect.top - hostRect.top
                        + 4 + topOffset}px`;
                    topOffset += 20;
                } else if (y > paneRect.height) {
                    const label = badge.querySelector('.desk-badge-label') as HTMLElement | null;
                    (label || badge).textContent = `↓ ${text}`;
                    badge.style.top = `${paneRect.top - hostRect.top
                        + paneRect.height - 20 - bottomOffset}px`;
                    bottomOffset += 20;
                } else {
                    const label = badge.querySelector('.desk-badge-label') as HTMLElement | null;
                    (label || badge).textContent = text;
                    badge.style.top = `${paneRect.top - hostRect.top
                        + y - 9}px`;
                }
            }
        }
        this._placeAlertBadges();
        this._placeOrderBadges();
        this._stackLineBadges();
    }

    /**
     * 一次性清掉**所有**线（持仓 / 挂单 / 预警）+ 相关缓存（v1.3.7-111）
     *
     * 切合约时必须走这里：以前按 `cell = -1`（= 只清"记录过的格"）清，
     * 只要某条线不在记录里（迟到补丁 / 上一页遗留）就会漏 → 旧价位留在
     * 新合约的图上，价格轴被拉到 0~12000，K 线压成一条线 ✗。
     */
    clearAllLines(): void {
        this.hidePositionLine();
        this._clearOrderLines();
        this._clearAlertLines();
        this.positionLinesByCell.clear();
        this.orderLinesByCell.clear();
        this.orderItemsByCell.clear();
        this.alertLines.length = 0;
        this.alertItems = [];
        this.lastPositions.clear();
        this.positionKey = '';
        this.positionBadges.forEach((badge) => badge.remove());
        this.positionBadges = [];
        this.element.querySelectorAll(
            '.desk-pos-badge, .desk-order-badge, .desk-alert-badge')
            .forEach((node) => node.remove());
        this.sideRail?.refreshObjectsIfOpen?.();
    }

    /** 只清**这一格**（另一格的持仓线 / 标签不能被顺带删掉 ✗） */
    private hidePositionLine(cell = -1): void {
        const target = cell < 0 ? null : cell;
        this.positionBadges = this.positionBadges.filter((badge) => {
            if (target !== null && Number(badge.dataset.cell) !== target) {
                return true;
            }
            badge.remove();
            return false;
        });
        const cells = target === null
            ? [...this.positionLinesByCell.keys()] : [target];
        for (const index of cells) {
            for (const item of (this.positionLinesByCell.get(index) || [])) {
                try { item.line.detach(); } catch { /* ignore */ }
            }
            this.positionLinesByCell.delete(index);
        }
        this.positionKey = '';
    }

    // ------------------------------------------------------------ 挂单线
    /** 设置 → 图表配置「挂单线」开关 / 后端推来的未成交委托 ✓ */
    setOrderLines(visible?: boolean): void {
        if (visible !== undefined) {
            this.globalDefaults = normalizeChartSettingsSnapshot({
                ...this.globalDefaults, orderLine: !!visible,
            }, this.globalDefaults);
            this._ensureCellSettings();
            for (let cell = 0; cell < this.cells.length; cell += 1) {
                const snap = cloneChartSettings(this._cellSnapshot(cell));
                snap.orderLine = !!visible;
                this.cellSettings[cell] = snap;
            }
            this._applyAllCellSettings();
            this.sideRail?.refreshObjectsIfOpen?.();
            return;
        }
        for (let cell = 0; cell < this.cells.length; cell += 1) {
            this._renderOrderLines(cell);
        }
        this.sideRail?.refreshObjectsIfOpen?.();
    }

    /** 未成交委托（挂单）→ 每条一条虚线 + 左侧色块（参考持仓线 ✓）
     *
     * ``cell`` = 多布局的格号（每格只画自己那个合约的挂单 ✓）
     */
    setOrders(items: Array<Record<string, unknown>>, cell = 0,
              symbol = ''): void {
        const index = Math.max(0, Number(cell) || 0);
        const own = String(this.cellSymbols[index] || this.options.symbol || '');
        if (symbol && own && symbol !== own) {
            // 别的合约的挂单补丁：忽略（本格自己的线不动 ✓）
            return;
        }
        this.orderItemsByCell.set(index,
                                 Array.isArray(items) ? items : []);
        this._renderOrderLines(Math.max(0, Number(cell) || 0));
        this.sideRail?.refreshObjectsIfOpen?.();
    }

    private _renderOrderLines(cell = 0): void {
        this._clearOrderLines(cell);
        if (!this._cellSnapshot(cell).orderLine) return;
        const handler = this.cells[cell];
        if (!handler) return;
        const items = this.orderItemsByCell.get(cell) || [];
        for (const item of items) {
            const price = Number(item.price);
            if (!Number.isFinite(price) || price <= 0) continue;
            // ★ v1.3.7-111：不属于当前标的的挂单线不画（否则价格轴被拉爆 ✗）
            if (!this._priceFits(price, cell)) continue;
            const side = String(item.side || '买');
            // ★ 平仓委托（`offset` = 平 / 平今）画成**平仓线**：橙色 + 「平仓」字样，
            //   和挂单线一样贴在图表左边缘；成交 / 撤单后后端会推空列表 → 线消失 ✓
            const offset = String(item.offset || '开');
            const isClose = offset.startsWith('平');
            const color = isClose ? '#ffb74d'
                : (side === '卖' ? '#ef5350' : '#26a69a');
            const line = new HorizontalLine(
                { time: null, logical: 0 as never, price },
                {
                    lineColor: color,
                    lineStyle: 2 as never,          // dashed（同持仓线 ✓）
                    width: 1,
                    text: '',
                    axisLabelVisible: false,
                    labelVisible: false,
                },
                null,
            );
            try {
                const series = handler.series as unknown as
                    { attachPrimitive: Function };
                series.attachPrimitive(line);
            } catch {
                continue;
            }
            const badge = document.createElement('div');
            badge.className = 'desk-order-badge';
            const qty = Number(item.qty) || 0;
            const kindText = ct(isClose ? '平仓' : '挂单');
            const sideText = ct(side);
            const qtyText = qty ? `${Math.round(qty)}${ct('手')} ` : '';
            const text = `${kindText}${sideText}${qtyText}`
                + price.toFixed(this.ticketDecimals);
            badge.textContent = text;
            badge.title = `${side}${offset} ${qty} 手 @ ${price}`
                + `（未成交：价格到 ${price} 才触发）`;
            badge.classList.toggle('close', isClose);
            badge.style.borderColor = color;
            badge.style.color = color;
            badge.dataset.price = String(price);
            badge.dataset.cell = String(cell);
            badge.dataset.orderId = String(item.id || '');
            badge.dataset.side = side;
            badge.dataset.offset = offset;
            badge.dataset.qty = String(qty);
            badge.dataset.symbol = String(
                this.cellSymbols[cell] || this.options.symbol);
            addBadgeAction(badge, (event) => {
                this._openOrderBadgeMenu(item, cell, event);
            });
            this.element.appendChild(badge);
            const bucket = this.orderLinesByCell.get(cell) || [];
            bucket.push({ line, badge, price, item });
            this.orderLinesByCell.set(cell, bucket);
        }
        this._placeOrderBadges();
    }

    private _openOrderBadgeMenu(item: Record<string, unknown>, cell: number,
                                event: MouseEvent): void {
        const symbol = this.cellSymbols[cell] || this.options.symbol;
        const orderId = String(item.id || '');
        const ctx = { ...item, id: orderId, cell, symbol, raw: item };
        openBadgeMenu(event, [{
            label: '删除挂单',
            run: () => this._lineAction('order_line', 'cancel', ctx),
        }, {
            label: '修改挂单…',
            run: () => this._lineAction('order_line', 'modify', ctx),
        }]);
    }

    private _openOrderEditor(item: Record<string, unknown>, cell: number): void {
        // ★ 对象面板的挂单线带了它自己的 symbol（可能和当前格不同）→ 优先用
        //   委托自己的合约，避免改单被路由到别的合约 / 账户 ✓
        const symbol = String(item.symbol || this.cellSymbols[cell]
            || this.options.symbol || '');
        const orderId = String(item.id || '');
        const side = String(item.side || '买');
        const offset = String(item.offset || '开');
        const direction = side === '卖' ? 'sell' : 'buy';
        const offsetKey = offset.startsWith('平') ? 'CLOSE' : 'OPEN';
        openOrderModifyDialog({
            symbol,
            sideLabel: `${side}${offset}`,
            volume: Number(item.qty) || 1,
            price: Number(item.price) || null,
            decimals: this.ticketDecimals,
            // ★ 上下键按合约最小变动价位调整（不是固定 0.01 ✓）
            step: this.ticketPriceTick,
            direction,
            showDirection: true,
            onSave: (volume, price, newDirection) => {
                this.options.onCommand?.('order_modify', {
                    symbol, order_id: orderId, volume, price,
                    direction: String(newDirection || direction).toUpperCase(),
                    offset: offsetKey,
                    page: this.pageId, cell,
                });
            },
        });
    }

    private _placeOrderBadges(): void {
        const hostRect = this.element.getBoundingClientRect();
        for (const [cellIndex, lines] of this.orderLinesByCell) {
            if (!lines.length) continue;
            const cell = this.cells[cellIndex] as unknown as {
                series?: { priceToCoordinate?: (p: number) => number | null };
                chart?: { panes?: () => Array<{ getHTMLElement?: Function }> };
            } | undefined;
            const pane = cell?.chart?.panes?.()?.[0]?.getHTMLElement?.();
            const paneRect = pane?.getBoundingClientRect();
            for (const item of lines) {
                const y = cell?.series?.priceToCoordinate?.(item.price);
                if (y === null || y === undefined || !paneRect) {
                    item.badge.style.display = 'none';
                    continue;
                }
                item.badge.style.left =
                    `${paneRect.left - hostRect.left + 8}px`;
                item.badge.style.top =
                    `${paneRect.top - hostRect.top + y - 9}px`;
                item.badge.style.display = '';
            }
        }
        this._stackLineBadges();
    }

    private _clearOrderLines(cell = -1): void {
        const cells = cell < 0
            ? [...this.orderLinesByCell.keys()] : [cell];
        for (const index of cells) {
            for (const item of (this.orderLinesByCell.get(index) || [])) {
                try {
                    item.line.detach();
                } catch {
                    /* ignore */
                }
                item.badge.remove();
            }
            this.orderLinesByCell.delete(index);
        }
    }

    /**
     * 左侧色块防重叠：持仓线 / 预警线 / 挂单线价格接近时依次往下让 ✓
     */

    // ------------------------------------------------------------ 预警线
    /** 画/重画预警线：`line !== false` 的预警都画一条，标签在左侧 ✓ */
    private _renderAlertLines(): void {
        if (!this._cellSnapshot(0).alertLines) {
            for (const item of this.alertLines) {
                try { item.line.detach(); } catch { /* ignore */ }
                item.badge.remove();
            }
            this.alertLines.length = 0;
            this.sideRail?.refreshObjectsIfOpen?.();
            return;
        }
        this._clearAlertLines();
        if (!this.handler) return;
        for (const item of this.alertItems) {
            const symbol = String(item.symbol || '');
            if (symbol && symbol !== this.options.symbol) continue;
            if (item.line === false) continue;
            const price = Number(item.price);
            if (!Number.isFinite(price) || price <= 0) continue;
            // ★ v1.3.7-111：不属于当前标的的预警线不画
            if (!this._priceFits(price, 0)) continue;
            const fired = !!item.fired;
            const color = fired ? '#8b93a1' : '#f59e0b';
            const line = new HorizontalLine(
                { time: null, logical: 0 as never, price },
                {
                    lineColor: color,
                    lineStyle: 2 as never,
                    width: 1,
                    text: '',
                    axisLabelVisible: false,
                    labelVisible: false,
                },
                null,
            );
            try {
                const series = this.handler.series as unknown as
                    { attachPrimitive: Function };
                series.attachPrimitive(line);
            } catch {
                continue;
            }
            const badge = document.createElement('div');
            badge.className = 'desk-alert-badge';
            // ★ 2026-11-08：标签要带**触发条件**（穿过 / 上穿 / 下穿）——
            //   以前只有「预警 12680」，看不出是上穿还是下穿 ✗
            const cross = String(
                (item as { cross?: string }).cross || '穿过');
            const stateText = ct(fired ? '已触发' : '预警');
            const crossText = ct(cross);
            const text = `${stateText} ${crossText} ${price.toFixed(
                this.ticketDecimals)}`;
            badge.textContent = text;
            badge.dataset.cross = cross;
            badge.title = item.message ? String(item.message) : text;
            badge.style.borderColor = color;
            badge.style.color = color;
            badge.dataset.price = String(price);
            badge.dataset.id = String(item.id ?? '');
            badge.dataset.symbol = String(item.symbol || this.options.symbol);
            addBadgeAction(badge, (event) => {
                this._openAlertBadgeMenu(item, event);
            });
            this.element.appendChild(badge);
            this.alertLines.push({ line, badge, price, item });
        }
        this._placeAlertBadges();
        this.sideRail?.refreshObjectsIfOpen?.();
    }

    /** 预警线标签：贴左侧（和持仓线同一套坐标换算 ✓） */
    private _placeAlertBadges(): void {
        if (!this.alertLines.length) return;
        const cell = this.cells[0] as unknown as {
            series?: { priceToCoordinate?: (p: number) => number | null };
            chart?: { panes?: () => Array<{ getHTMLElement?: Function }> };
        } | undefined;
        const pane = cell?.chart?.panes?.()?.[0]?.getHTMLElement?.();
        const paneRect = pane?.getBoundingClientRect();
        const hostRect = this.element.getBoundingClientRect();
        // ★ 左边要按 **pane** 算，不能写死 `8px`：桌面端图表左边还有工具栏 /
        //   工具架，host 的 8px 会跑到可视范围外面（用户截图
        //   `预警线没有对齐可视范围的左边.png` ✗）；持仓线 / 挂单线一直是
        //   `paneRect.left - hostRect.left + 8`，预警线要跟它们对齐 ✓
        const left = paneRect ? paneRect.left - hostRect.left + 8 : 8;
        for (const item of this.alertLines) {
            const y = cell?.series?.priceToCoordinate?.(item.price);
            if (y === null || y === undefined || !paneRect) {
                item.badge.style.display = 'none';
                continue;
            }
            item.badge.style.left = `${left}px`;
            item.badge.style.top =
                `${paneRect.top - hostRect.top + y - 9}px`;
            item.badge.style.display = '';
        }
    }

    private _clearAlertLines(): void {
        for (const item of this.alertLines) {
            try {
                item.line.detach();
            } catch {
                /* ignore */
            }
            item.badge.remove();
        }
        this.alertLines = [];
    }

    /** 某一格的周期（没单独设过 → 页面周期 ✓） */
    cycleOfCell(cell = 0): number {
        const value = Number(this.cellCycles[cell]);
        if (Number.isFinite(value) && value > 0) return value;
        return Number(this.cycle) || 60;
    }

    /**
     * 采纳后端带回来的某格周期（`kline{cycle}` / `layout{cycles}` ✓）
     *
     * 只是**记住**，不触发 `onCycleChange`（避免和前端主动切周期打回声）；
     * 若这一格正是活动格 → 工具栏周期按钮立即跟着变 ✓
     */
    adoptCellCycle(cell: number, cycle: number): void {
        const index = Math.max(0, Math.min(Number(cell) || 0,
                                         Math.max(0, this.cells.length - 1)));
        const value = Number(cycle);
        if (!Number.isFinite(value) || value <= 0) return;
        // ★ 后端确认了这一格的周期 → 取消「切失败就退回」的兜底计时器 ✓
        //   （必须放在“值相同就 return”**之前**：成功切换时后端回的周期
        //    正是前端乐观改过的值，提前 return 会让兜底计时器误退回 ✗）
        this._settleCycleWait(index);
        if (this.cellCycles[index] === value) return;
        this.cellCycles[index] = value;
        if (index === 0) this.cycle = value;
        if (index === this.activeCell) {
            this.cycleLabel.textContent = this._cycleText(value);
            this._syncChartFavoritesToolbar?.();
            this.bottomBar?.setActiveCycle?.(value);
            if (this.replayCycleLabel && !this.replayCycle) {
                this.replayCycleLabel.textContent = this._cycleText(value);
            }
        }
        const lastBar = (this.cellBars[index] || []).slice(-1)[0];
        if (lastBar) this._updateLegend(lastBar, index);
        // ★ 后端已确认新周期 → 这时才换画线键 / 比较商品周期 ✓
        this._refreshDrawings();
        const compare = this.compareInfo[index];
        if (compare) {
            this.options.onCommand?.('compare_load', {
                symbol: compare.symbol,
                mode: compare.mode || 'price',
                cell: index,
                page: this.pageId,
                cycle: value,
                local: false,
            });
        }
    }

    /**
     * **只给某一格**换周期（工具栏 / 右键 / 自定义周期都走这里 ✓）
     *
     * 第 1 格同时更新页面周期（`this.cycle`）：tab 名 / 画线键 / 回放参数
     * 都以它为准，保持旧行为；其它格各存各的 ✓。
     */
    setCellCycle(cell: number, cycle: number): void {
        const index = Math.max(0, Math.min(Number(cell) || 0,
                                         Math.max(0, this.cells.length - 1)));
        const value = Number(cycle);
        if (!Number.isFinite(value) || value <= 0) return;
        const before = this.cycleOfCell(index);
        if (value === before) return;
        // ★ 用户要求：**只有切换成功后**才更新周期按钮 / K 线信息标签 /
        //   画线键 / 比较商品周期；这里只登记请求，不改任何显示状态 ✓
        this._cyclePending = { cell: index, from: before, at: Date.now() };
        this._armCycleRevertTimer();
        this.options.onCycleChange?.(value, index);
        // ★ A2：同步周期维度 → 其它格一起发切换周期（锁定格不改 ✓）
        if (this.linked && this._linkDims().cycle && !this._linkCycleGuard) {
            this._linkCycleGuard = true;
            try {
                for (let other = 0; other < this.cells.length; other += 1) {
                    if (other === index || this.isCellLocked(other)) continue;
                    if (this.cycleOfCell(other) === value) continue;
                    this.setCellCycle(other, value);
                }
            } finally {
                this._linkCycleGuard = false;
            }
        }
    }

    /** 等后端确认的超时兜底：只清等待标记（前端没有提前改显示，无需回退）✓ */
    private _armCycleRevertTimer(): void {
        if (this._cycleRevertTimer) window.clearTimeout(this._cycleRevertTimer);
        const pending = this._cyclePending;
        if (!pending) return;
        this._cycleRevertTimer = window.setTimeout(() => {
            this._cycleRevertTimer = undefined;
            const wait = this._cyclePending;
            if (!wait || wait !== pending) return;
            this._cyclePending = null;
            this.bottomBar?.setActiveCycle?.(
                this.cycleOfCell(wait.cell));
        }, 30000);
    }

    /** 后端确认了这一格的周期（`kline{cycle}` / `cycle` 补丁）→ 清掉兜底 ✓ */
    private _settleCycleWait(cell: number): void {
        const pending = this._cyclePending;
        if (!pending || pending.cell !== cell) return;
        this._cyclePending = null;
        if (this._cycleRevertTimer) {
            window.clearTimeout(this._cycleRevertTimer);
            this._cycleRevertTimer = undefined;
        }
    }

    setCycle(cycle: number): void {
        this.cycle = cycle;
        this.cycleLabel.textContent = this._cycleText(cycle);
        this._syncChartFavoritesToolbar?.();
        // ★ 画线按「合约|周期」存 → 换周期要换一套 ✓
        this._refreshDrawings();
        // 回放工具条上的「周期」按钮也跟着走（用户没手动换过才跟 ✓）
        if (this.replayCycleLabel && !this.replayCycle) {
            this.replayCycleLabel.textContent = this._cycleText(cycle);
        }
    }

    // ------------------------------------------------------------ helpers
    private _cycleText(cycle: number): string {
        return cycleLabel(cycle);
    }

    /** 周期菜单：`＋ 添加自定义周期…` + `秒/分/时/天` 二级 + `范围` ✓ */
    private _openCycleMenu(anchor: HTMLElement): void {
        // ★ 工具栏周期只切**当前格**（多布局里以前只生效于格 1 ✗）
        const pick = (value: number) => this.setCellCycle(this.activeCell, value);
        // ★ ✓ 要标在**这一格**的周期上（以前用页面周期 → 第 2 格标错 ✗）
        const current = this.cycleOfCell(this.activeCell);
        const items: MenuItem[] = [
            { label: '＋ 添加自定义周期…', run: () => this._promptCycle() },
        ];
        for (const group of CYCLE_GROUPS) {
            items.push({
                label: group.label,
                separator: group.label === '秒',
                submenu: group.items.map((item) => {
                    const selected = item.value === current;
                    return {
                        label: item.label,
                        selected,
                        trailingAction: this._favoriteTrailingAction(
                            'cycles', item.value, item.label),
                        run: () => pick(item.value),
                    };
                }),
            });
        }
        items.push({
            label: '范围', separator: true,
            submenu: [
                { label: '最近 100 根', run: () => this.setRange(100) },
                { label: '最近 200 根', run: () => this.setRange(200) },
                { label: '最近 500 根', run: () => this.setRange(500) },
                { label: '全部显示', run: () => this.setRange(0) },
            ],
        });
        showMenuBelow(anchor, items);
    }

    /** 回放自定义周期：支持天勤日线以内任意秒（17 / 120 / 3400 …）✓ */
    private _promptReplayCycle(apply: (cycle: number) => void): void {
        const current = this.replayCycle || this.cycle;
        const text = window.prompt(
            ct('回放周期（数字=秒；天勤日线以内支持任意秒，如 17 / 120 / 3400；也可写 5分 / 2时 / 3天 / 1周）'),
            String(current));
        if (!text) return;
        const value = parseCycle(text);
        if (!value) {
            this.toast('周期要大于 0（例：90 / 120 / 5分 / 2时 / 3天）');
            return;
        }
        apply(value);
    }

    /** 自定义周期（秒；也认 `5分` / `2时` / `3天` 这种写法 ✓） */
    private _promptCycle(): void {
        const text = window.prompt(
            ct('自定义周期（数字=秒；天勤日线以内支持任意秒，如 17 / 120 / 3400；也可写 5分 / 2时 / 3天 / 1周）'),
            String(this.cycleOfCell(this.activeCell)));
        if (!text) return;
        const value = parseCycle(text);
        if (!value) {
            this.toast('周期要大于 0（例：90 / 5分 / 2时 / 3天）');
            return;
        }
        this.setCellCycle(this.activeCell, value);
    }

    /** 显示范围（`0` = 全部 ✓） */
    setRange(bars: number): void {
        const chart = this.handler?.chart;
        if (!chart) return;
        const scale = chart.timeScale();
        if (bars > 0) scale.setVisibleLogicalRange(
            { from: this.bars.length - bars, to: this.bars.length });
        else scale.fitContent();
    }

    private _toolButton(text: string,
                        onClick: (button: HTMLButtonElement) => void,
                        tip = ''): HTMLButtonElement {
        const button = document.createElement('button');
        button.className = 'desk-tool';
        button.textContent = text;
        if (tip) button.title = tip;
        button.addEventListener('click', () => onClick(button));
        return button;
    }


    /** 十字线 / 最新 → 每格自己的左上角 K 线信息（只更新鼠标所在格）✓ */
    private _bindLegendCrosshair(): void {
        // ★ 以前这里只订阅 `this.handler`（格 1），鼠标在格 1 动一下就把
        //   全部格的图例 / K 线信息刷成格 1 的合约信息，其它格的 `+` 按钮
        //   也跟着乱动；鼠标在其它格则完全没反应 ✗（用户 2026-12-16 实测）
        //   现在统一由每格 `_ensureCrosshair()` 订阅，各自只更新本格 ✓
        for (let index = 0; index < this.cells.length; index += 1) {
            this._ensureCrosshair(index);
        }
    }

    /** 十字线移动 → TradingView 指标线数值跟随该根 K 线 ✓ */

    /** K 线信息一行：图标 + 合约 + 周期 + 市场 + 日期 / OHLC / 量 / 涨跌 ✓ */
    private _klineInfoHtml(cell: number, data: any,
                           param?: any): string {
        const symbol = this.cellSymbols[cell] || this.options.symbol || '';
        // ★ 名称走 `_cellDisplayName()`：绝不让主合约名（铝合金2612）
        //   串到别的格里（用户 2026-12-17 ✗）
        const name = this._cellDisplayName(cell);
        const cycle = this._cycleText(this.cycleOfCell(cell));
        const bars = this.cellBars[cell] || [];
        const stamp = Number(data?.time);
        let index = bars.findIndex((bar) => Number(bar.time) === stamp);
        if (index < 0) index = bars.length - 1;
        const previous = index > 0 ? Number(bars[index - 1]?.close) : null;
        let volume = Number(data?.volume);
        if (!Number.isFinite(volume) && param?.seriesData) {
            try {
                const volumeSeries = (this.cells[cell] as unknown as {
                    volumeSeries?: unknown;
                })?.volumeSeries;
                const row = volumeSeries
                    ? param.seriesData.get(volumeSeries) : null;
                volume = Number(row?.value);
            } catch { /* ignore */ }
        }
        const snap = this._cellSnapshot(cell);
        const html = formatKlineInfo({
            symbol, name, cycle,
            timezone: snap.timezone,
            baseTimezone: this._chartCellBaseTimezone?.(cell),
            market: symbol.includes('.')
                ? symbol.split('.')[0].toUpperCase() : '本地',
            bar: {
                time: Number(data?.time) || undefined,
                open: Number(data?.open), high: Number(data?.high),
                low: Number(data?.low), close: Number(data?.close),
                volume: Number.isFinite(volume) ? volume : undefined,
            },
            previousClose: Number.isFinite(previous) ? previous : undefined,
            decimals: this.ticketDecimals,
        });
        return `${html}<button class="desk-kline-more" type="button" data-cell="${cell}" title="图表设置">⋯</button>`;
    }



    show(): void {
        this.element.style.display = '';
        this.mount();
        this.resize();
    }

    hide(): void {
        this.element.style.display = 'none';
        this.sprite?.close();
    }
}

/** 公共方法来自 chart-page-shared.ts（原型注入；两页特有逻辑仍各自独立 ✓） */
export interface ChartPage extends ChartSharedMethods {}
installChartPageSharedMethods(ChartPage.prototype);


/** `90` / `5分` / `2时` / `3天` / `1周` → 秒 ✓ */
export function parseCycle(text: string): number {
    const value = String(text || '').trim().toLowerCase();
    if (!value) return 0;
    const match = value.match(/^([0-9.]+)\s*(s|秒|m|分|min|h|时|小时|d|天|w|周|mo|月)?$/);
    if (!match) return 0;
    const amount = Number(match[1]);
    if (!Number.isFinite(amount) || amount <= 0) return 0;
    const unit = match[2] || 's';
    const scale: Record<string, number> = {
        s: 1, 秒: 1, m: 60, 分: 60, min: 60,
        h: 3600, 时: 3600, 小时: 3600,
        d: 86400, 天: 86400, w: 604800, 周: 604800,
        mo: 2592000, 月: 2592000,
    };
    return Math.max(1, Math.round(amount * (scale[unit] || 1)));
}

/**
 * 合并 K 线（按 `time` 去重、保持升序 ✓）
 *
 * - 同一 `time` → 用**新的**那根覆盖（正在走的那根 K 线会变）
 * - 更晚的 `time` → 追加（新一根）
 * - 更早的 `time` → 忽略（历史不回改）
 *
 * 这一步是「实时更新」的关键：后端每秒只推最后 1~2 根，
 * 前端必须合并进现有数组，而不是无脑拼接 ✗
 */
export function mergeBars(previous: ChartBar[], incoming: ChartBar[]): ChartBar[] {
    if (!incoming.length) return previous;
    const merged = previous.slice();
    for (const bar of incoming) {
        const last = merged[merged.length - 1];
        if (!last || bar.time > last.time) {
            merged.push(bar);
            continue;
        }
        if (bar.time === last.time) {
            merged[merged.length - 1] = bar;      // 正在走的那根 → 覆盖 ✓
            continue;
        }
        // 历史更早的：找一下有没有同一时间（回补）→ 覆盖，否则忽略
        const index = merged.findIndex((item) => item.time === bar.time);
        if (index >= 0) merged[index] = bar;
    }
    return merged;
}
