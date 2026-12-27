/**
 * LocalChartPage — 本地图表页（静态 CSV / 回放 / 本地模拟交易）。
 *
 * ⚠ 本文件是 `chart-page.ts` 的**副本**（用户要求：本地图表与实时看盘
 * 隔离，不共用同一份实现），只保留静态图表需要的功能：
 *   - 无二级报价、无实时推送、周期固定（由 CSV 的 duration 决定）；
 *   - 保留回放 / 指标 / 画线 / 预警 / 交易（本地模拟账户）。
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
import { TABLE_HOVER_IDLE_MS, LOCAL_PREVIEW_BARS, layoutThemeTag, shouldPreviewLocalBars, type ChartBar } from './chart-page-shared';
import { buildTimeAxis, type ChartTimeAxis } from './chart-time-axis';
import { setChartTimeMap } from '../drawing/time-map';
import { isBrickChartKind } from './chart-projection';
import { ct } from './chart-text-i18n';
import { type AccountPayload, type ExportRow, type SearchItem, type ReplayBar, type ParamMeta, type IndicatorStyleState, type IndicatorLine, type IndicatorPayload, type MenuItem, type PriceLineOrder, type ComparePayload, type AnnotationPick, type MarkerCategory, type MarkerNodeEntry, type ChartIconChoice, type ChartIconKind, type ChartViewSettings, type MarkerPick, type MarkerRecord, type GroupLine, type ChartExtraSettings, type ChartSettingsSnapshot, type SpriteItem, type IndicatorGroup, type PageHistorySnapshot, type BookData, Handler, scheduleFrame, setHtmlIfChanged, setStyle, observeResize, scheduleResize, scheduleResizeWithRetry, Drawing, normalizePaneRatio, showChartContextMenu, layoutIconSvg, openLayoutPicker, EYE_CLOSED, EYE_OPEN, GEAR, HorizontalLine, AccountDock, AlertDialog, IndicatorPicker, showExportHistory, SymbolSearch, TemplatePicker, CHART_KINDS, createChartSeries, heikinAshiBars, isMainCandleKind, volumeCandleData, LayoutManager, LayoutParamsDialog, SaveLayoutDialog, TicketBar, REPLAY_SEEKS, REPLAY_SPEEDS, Replay, openParamPopover, openIndicatorSettings, chartOptions, chartPalette, themeTokens, uiPalette, crosshairOptions, VpOverlay, IndicatorLayer, showMenu, showMenuBelow, createPricePlusButton, openPriceLineMenu, addBadgeAction, openBadgeMenu, openOrderModifyDialog, openIndicatorAlertDialog, CompareSeries, clipReplayCompareBars, compareLegendHtml, compareSymbolBlockReason, filterCompareCandidates, openCompareCandleDialog, openChartIconPicker, ANNOTATION_META, IMAGE_BASE_WIDTH, annotationLabel, createAnnotationNode, openMarkerMenu, markerNodeSignature, glyphIconSvg, iconBaseSize, iconChoiceFields, iconKindOfRecord, iconValueOfRecord, stickerDataUrl, CROSSHAIR_MODES, chartBackgroundOptions, crosshairModeValue, defaultChartView, loadMarkerStore, markerSettingKey, normalizeChartView, normalizeMarkerStore, openBackgroundDialog, openMarkerDialog, isMarkerIconRecord, removeMarkerIcons, removeMarkersKeepIcons, saveMarkerStore, openIndicatorGroupSettings, formatKlineInfo, defaultChartExtra, defaultChartSettingsSnapshot, normalizeChartExtra, normalizeChartSettingsSnapshot, colorWithOpacity, gridStyleValue, openChartSettings, priceModeValue, cloneChartSettings, globalDefaultsFromSettings, getToolboxOn, setToolboxOn, TOOLBOX_KEY_LOCAL, updateChartWatermark, watermarkMode, closeIndicatorMenu, KeyboardSprite, isTypingTarget, groupIndicatorLines, filterIndicatorGroupsForPane, renderIndicatorLegend, indicatorLineLabel, indicatorLineValue, latestValueText, ICON_BELL, ICON_CAMERA, ICON_CODE, ICON_DEPTH, ICON_LINK, ICON_ORDER_BOOK, ICON_PANEL, ICON_PAUSE, ICON_PENCIL, ICON_PLAY, ICON_REWIND, ICON_REDO, ICON_TRASH, ICON_COMPARE, ICON_UNDO, PageHistory, UNDOABLE_CHART_COMMANDS, QuotePanel, prefetchChartExtras,
    prefetchChartLayout, prefetchChartSettings,
    prefetchChartDock, prefetchChartCompare,
    prefetchChartVp, prefetchHandlerToolBox, installChartPageSharedMethods,
    type ChartSharedMethods } from './chart-common';
import { DrawingsSync } from './drawings-sync';
import { buildReplayTicket, type ReplayTicket, type TicketOrder } from './replay-ticket';
import {
    isLocalFavorite, localFavoriteSettings, toggleLocalFavorite,
} from './chart-common';

import {
    DESK_LAYOUTS, TV_LAYOUTS, layoutSpecByKey, layoutSpecForCount,
    layoutSpecOf, type DeskLayoutSpec,
} from './layout-spec';

interface BuildCellsState {
    grid: HTMLDivElement;
    spec: DeskLayoutSpec;
    total: number;
    initialBox: { width: number; height: number };
}

// 图例图标（齿轮 / 眼睛）和 miniqt 共用同一套 SVG ✓

// 「编辑器」页签（本地图表也能写个人指标 / 策略 ✓）
import { CodeEditor } from './code-editor';
import { bindPickerBackend, bindPickerState, restorePickerState,
         setPickerRemote } from './picker-state';
import { EditorPanel } from './editor-panel';
import { editorOptionsFromSettings } from './editor-options';
import { createLazyEditorPanel } from './editor-panel-loader';

import type { ChartAiMode, ChartAiRequest } from './chart-ai';

import { createSeriesMarkers } from 'lightweight-charts';
import {
    saveDrawingDefaults, replaceToolDrawingDefaults,
} from '../drawing/options';
import { drawingEventStats } from '../drawing/event-stats';
import {
    isDrawingAlertType, drawingAlertLabel, drawingLinePriceAt,
    dynamicCrossed, updateDrawingAlertsAfterSave,
    volumeProfileAlertPrice,
} from '../drawing/drawing-alert';
import { playAlertBeep } from './alert-feedback';

// 工具栏图标：单色 SVG（`currentColor`）→ 深浅主题都对 ✓

export type { ChartBar } from './chart-page-shared';
export { shouldPreviewLocalBars } from './chart-page-shared';

interface LocalStrategySignal {
    id: string;
    time: number;
    side: 'buy' | 'sell';
    close?: boolean;
    price?: number;
}

export interface ChartPageOptions {
    onOpenLogin?: (kind: string) => void;
    onOpenHeatmapRuleMenu?: (rule: Record<string, unknown>) => void;
    symbol: string;
    /** 本页的页签 id（`local:1`…）：补丁按页路由用 ✓ */
    pageId?: string;
    name?: string;
    cycle?: number;
    /** toolbar → backend */
    onCycleChange?: (cycle: number) => void;
    onChartTypeChange?: (kind: string) => void;
    onIndicatorMenu?: () => void;
    onClose?: () => void;
    /** dock 里的动作（切账户 / 平反全 / 刷新）→ 交给 DeskApp 转发 ✓ */
    onCommand?: (cmd: string, payload?: unknown) => void;
    /** 加指标（快捷收藏 / 选择器）→ 交给 DeskApp ✓ */
    onAddIndicator?: (key: string, params?: Record<string, unknown>) => void;
    /** 前端自己弹个提示（`app.toast` ✓） */
    onToast?: (level: string, text: string) => void;
    /** 本地 LSP（jedi）地址；`undefined` = 不可用 → 编辑器静默降级 ✓ */
    lsp?: () => { url: string; root: string } | undefined;
    /** ★ 收藏的指标（`{key,label,provider,params}`） */
    favorites?: Array<Record<string, unknown>>;
    /** ★ 收藏的策略 */
    strategyFavorites?: Array<Record<string, unknown>>;
    /** 主题（副图背景色要用 ✓） */
    theme?: 'light' | 'dark';
    /**
     * 工具栏「买卖盘」→ DeskApp 持久化 + 后端按格订阅 / 退订盘口 ✓
     *
     * ⚠ 2026-11-04 起**只有工具栏统一开关**（去掉每格行尾 👁）；
     * `cells` 里每项 `{cell, name}`（本地页 `name` = CSV 名 ✓）
     */
    onTicketAll?: (visible: boolean,
                   cells: Array<{ cell: number; name: string }>) => void;
    /** 全局买卖盘开关（打开页面时恢复 ✓） */
    ticketVisibleOf?: () => boolean;
    /** 编辑器「策略回测 / 参数优化」→ App 打开独立策略 Tab ✓ */
    onStrategy?: (path: string, mode: 'backtest' | 'optimize') => void;
    /**
     * 「指标和策略」点卡片打开的图表页标记（**仍然是完整的本地图表** ✓）
     *
     * 只影响「商品搜索框」：连了行情时点它走**在线**商品搜索（选中后换数据），
     * 否则走本地数据搜索；右键永远是本地数据菜单 ✓
     * 工具栏 / 画线导航栏 / 交易面板都和普通本地图表完全一样（用户 2026-11-02
     * 第二次要求：不要裁剪功能 ✓）
     */
    preset?: 'tv';
    /** 是否已连行情（tv 页：在线搜索 / 本地搜索二选一 ✓） */
    online?: () => boolean;
    /** 右键「AI 分析行情」→ 收集页面上下文后交给 App 发送给 PI ✓ */
    onAiAnalyze?: (request: ChartAiRequest) => void;
    /** 右侧栏 PI 菜单：PI 助手页 / 悬浮球（编辑器入口由本页自己处理）✓ */
    onOpenPiAssistant?: (path?: string, line?: number) => void;
    onOpenPiFloat?: () => void;
    /**
     * 「指标和策略」卡片 key（`tv:类名` / `file:路径`）——
     * 有这个值时工具栏「截图」会把图**写回卡片**（覆盖封面 ✓）
     */
    tvKey?: string;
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

/**
 * 时间轴压缩（去休市缺口）开关：默认**开**（`'0'` = 看图上的真实时间空档 ✓）
 * 5 分钟期货数据日内只有 69 根 K 线却占 288 个时间槽 → 不压的话画布 3/4 是空白。
 */
function readCompressGaps(): boolean {
    try {
        const raw = window.localStorage?.getItem('minibt.desk.chart.compressGaps');
        return raw === null || raw === undefined || raw === '' ? true : raw !== '0';
    } catch {
        return true;
    }
}

export class LocalChartPage {
    readonly __localChartPage = true;
    public readonly element: HTMLDivElement;
    public cycle: number;

    private readonly legend: HTMLDivElement;
    private readonly host: HTMLDivElement;
    private readonly cycleLabel: HTMLSpanElement;
    private handler: Handler | null = null;
    private sideRail: any = null;
    private bottomBar: any = null;
    /** 只读源码视图（「指标和策略」页用 ✓） */
    private sourceView: HTMLDivElement | null = null;
    /** 「收藏」按钮（只有指标 / 策略图表页有 ✓） */
    private starButton: HTMLButtonElement | null = null;
    /** 「查看原始码」按钮（只在指标 / 策略页有 ✓） */
    private sourceButton: HTMLButtonElement | null = null;
    private _starred = false;
    private readonly cells: Handler[] = [];
    private grid: HTMLDivElement | null = null;
    private layout: { cols: number; rows: number } = { cols: 1, rows: 1 };
    /** 布局规格（含**跨格**：上下左下右 / 上左上右下 ✓） */
    private spec: DeskLayoutSpec = layoutSpecByKey('single');
    private toolBoxOn = getToolboxOn(TOOLBOX_KEY_LOCAL);
    private watermarkMode = 'name';
    /** 每格的 handler id（画线保存回调 `save_drawings<id>` 用它找格 ✓） */
    private readonly cellHandlerIds: string[] = [];
    /** 多布局画线：共用一个工具 + 按 `数据名|周期` 持久化 ✓ */
    private drawingsSync: DrawingsSync | null = null;
    /** 左侧「画线」导航栏（整个图表区共用一条，对称于右侧二级报价 ✓） */
    private drawRail: HTMLDivElement | null = null;
    private railBox: { div: HTMLElement; parent: HTMLElement | null } | null
        = null;
    /** 「预警」对话框（Lib.AlertDialog，复刻 miniqt 的创建预警 ✓） */
    private alertDialog: AlertDialog | null = null;
    /** 正在修改的本地预警 id（null = 新建 ✓） */
    private editingAlertId: unknown = null;
    private tradeButton: HTMLButtonElement | null = null;
    /** 键盘精灵（空格键：搜指标 / 策略 / 合约 / 股票 ✓） */
    private sprite: KeyboardSprite | null = null;
    private spriteHotkey: ((event: KeyboardEvent) => void) | null = null;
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
    private readonly chartGroup = 'local' as const;
    /** 全局默认图表样式（设置页维护；每格默认继承 ✓） */
    private localCellOnline: boolean[] = [];
    private localCellBase: string[] = [];
    private globalDefaults: ChartSettingsSnapshot =
        defaultChartSettingsSnapshot();
    private readonly cellSettings: ChartSettingsSnapshot[] = [];
    private readonly cellCustom: boolean[] = [];
    /** 当前页面绑定/打开的已保存布局（关闭时覆盖回原布局）✓ */
    private boundLayoutKey = '';
    private boundLayoutName = '';
    /** 每格副图主题应用戳（theme + pane 数；避免每拍指标刷新重复 applyOptions）✓ */
    private readonly paneThemeStamps = new Map<number, string>();
    /** 每格副图比例应用戳（ratio + pane 数）✓ */
    private readonly paneRatioStamps = new Map<number, string>();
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
    /** 本页策略**写死**的合约；非空 → 商品搜索框禁止切换 ✓ */
    private tvPinned: string[] = [];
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
    /** 每格周期（多布局时每格可以不同 ✓） */
    private readonly cellCycles: number[] = [];
    /** 每格本地数据原始周期（可切换的最小周期 ✓） */
    private readonly localBaseCycles: number[] = [];
    private readonly cellBars: ChartBar[][] = [];
    /** 每格「待恢复的可视 K 线根数」（0 = 不指定；布局 / 工作区恢复用 ✓） */
    private readonly cellVisibleBars: number[] = [];
    /** 回放 */
    private replay: Replay | null = null;
    private replayBar: HTMLDivElement | null = null;
    private replayLabel: HTMLSpanElement | null = null;
    private replaying = false;
    /** 已放到最后一根：暂停但**不退出**（等待用户平仓后手动退出 ✓） */
    private replayEnded = false;
    /** 正在恢复回放前数据：忽略 Replay.stop() 触发的空 onBars ✓ */
    private restoringReplay = false;
    /** 回放参数（「选择时间段 / 更换周期」改完就地重放 ✓） */
    private replaySeek = 0.3;
    private replayCycle = 0;
    private replaySpeed = 5;
    /** 回放时上一次可见根数（用来区分「播放 +1 根」和「seek 跳到别处」）✓ */
    private replayViewLengths: number[] = [];
    /**
     * 回放时每格是否**继续跟随**最新一根（用户拖走后不再抢 ✓）
     *
     * 用户 2026-11-26：回放时把最新 K 线拖离右端后，行情一更新又被拉回去
     * （因为每拍都强推区间）。现在只在"跟随"状态才平移；用户拖走 → 停止跟随，
     * 只有把右端**拖回最后一根附近**才恢复跟随 ✓。
     */
    private replayFollow: boolean[] = [];
    /** 上一拍我们**自己**设的区间（用来分辨"用户动的" ✓） */
    private replayApplied: Array<{ from: number; to: number } | null> = [];
    /**
     * 回放联动时由哪一格**驱动**视口（默认主图那格）
     *
     * 用户 2026-11-26：拖动**大周期**那格时，主图每拍都把它的时间区间推回来
     * → 大周期又被固定住 ✗。现在"用户拖哪格，哪格当司机"：
     * 拖动某格 → `replayDriver = 该格`，只有它跟着最新一根平移，其它格靠
     * 时间联动跟随 ✓（拖回右端 / 重新点主图也能切回来）。
     */
    private replayDriver = 0;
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
    private readonly cellLegendRows: HTMLDivElement[] = [];
    /** 每格图例标题（合约名变化时不能只更新 OHLC ✓） */
    private readonly cellLegendTitles: HTMLDivElement[] = [];
    private readonly cellItems: IndicatorLine[][] = [];
    /** 每格的研究图层描述（M4：随布局 / 工作区保存 snapshotId ✓） */
    private readonly cellResearch: Array<Record<string, unknown> | null> = [];
    private readonly cellHidden: Array<Set<string>> = [];
    /**
     * 图上买卖盘 —— **每格一条**（以前整页一个节点只挂格 1 ✗，用户实测 2026-11-03）
     */
    private readonly tickets: Array<TicketBar | null> = [];
    private readonly ticketVisible: boolean[] = [];
    /** 页面级「买卖盘」总开关（工具栏按钮只切它 ✓） */
    private ticketsOn = false;
    /** 每格最近一次盘口（多布局不同 CSV 不能共用）✓ */
    private readonly ticketBooks: Array<{
        bids: Array<{ price?: number | null }>;
        asks: Array<{ price?: number | null }>;
    } | null> = [];
    /** 每格最近收盘价 / 本地净仓（买卖盘显示 + 平仓判断）✓ */
    private readonly cellLocalPrices: number[] = [];
    private readonly cellLocalNets: number[] = [];
    private orderQty = 1;
    private ticketDecimals = 2;
    /** 指标选择器的二级筛选（后端偏好 `indicator_overlay_filter` ✓） */
    private indicatorFilter: 'all' | 'main' | 'sub' = 'all';

    /** 指标**上次用的参数**（`settings.indicator_params` ✓ 用户 2026-11-19） */
    private savedParams: Record<string, Record<string, unknown>> = {};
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
    /** 本地模拟交易控件（共用组件 ✓） */
    private localTicket: ReplayTicket | null = null;
    /** 进回放前记住的可视范围（退出时恢复 ✓） */
    private savedRanges: Array<{ from: number; to: number } | null> = [];
    /** 「编辑器」面板（第一次切到该页签才建 ✓） */
    private editor: EditorPanel | null = null;
    private dockSplitter: HTMLDivElement | null = null;
    private dockHeight = 232;
    /** 底部面板占整个图表页的比例（窗口缩放时按它一起缩放 ✓） */
    private dockRatio = 1 / 4;
    private dockMaximized = false;
    private chartStatusAutoHideSeconds = 10;
    /** 设置 → 编辑器（面板惰性创建时也要拿到 ✓） */
    private editorSettings: Record<string, unknown> = {};
    private dockRestoreHeight = 0;
    private dockRestoreRatio = 1 / 4;
    private _dockSized = false;
    /** 高度来自设置（`dock_height`）→ 首次不再按 1/3 盖掉 ✓ */
    /** 兼容老逻辑的标记（现在初始化固定 3:1，不再读设置 ✓） */
    private _dockFromSettings = false;

    /** 只在调试面板用到：是否来自设置（保留 getter 避免未使用告警 ✓） */
    get dockFromSettings(): boolean {
        return this._dockFromSettings;
    }
    private bookVisible = false;
    private unobserveResize: (() => void) | null = null;
    /** 画线自检定时器（落盘有内容、画布上没了 → 重新加载 ✓） */
    private drawingsTimer: number | undefined;
    private bars: ChartBar[] = [];
    private attached = false;
    private mountScheduled = false;
    private mountFrame: number | undefined;
    /** 最近一次请求的本地数据名（防止同一份数据重复 local_load ✓） */
    private pendingLocalLoad = '';
    private pendingLocalLoadAt = 0;
    /** 底部交易面板（交易控件 + 分隔条）延迟创建 ✓ */
    private _dockPanelReady = false;
    private _dockPanelTimer: number | undefined;
    private readonly book: QuotePanel;
    private readonly dock: AccountDock;
    /** ---- 本地图表状态（静态 CSV / 回放 / 本地模拟账户）---- */
    private localBars: ChartBar[] = [];
    /** 每格完整 CSV（回放切片后用它还原 ✓） */
    private localBarsByCell: ChartBar[][] = [];
    private localDecimals = 2;
    /** 本地数据的最小变动价位（CSV 的 `price_tick`；默认 0.01 ✓） */
    private localPriceTick = 0.01;
    private localVolumeMultiple = 1;
    private localPrice = 0;
    private localName = '';
    /** 鼠标最后点击的格子（0-based）✓ */
    private activeCell = 0;
    private localDataItems: Array<Record<string, unknown>> = [];
    /** 已添加的数据文件夹（数据菜单里列出来 ✓） */
    private localFolders: string[] = [];
    /** 通达信信息（roots / periods / counts）与分页状态 ✓ */
    private localTdx: Record<string, unknown> = {};
    private localTdxLoaded = 0;
    private localTdxHasMore = false;
    private localTdxPeriod = 'day';
    /** 每格完整指标数据（回放按时间切片 ✓） */
    private localIndicators: Array<IndicatorPayload | null> = [];
    private localAlerts: Array<Record<string, unknown>> = [];
    private localAlertLog: Array<Record<string, unknown>> = [];
    /** 本地数据是否有除权因子（按格，底部复权按钮是否可用）✓ */
    private localAdjustAvailableByCell: boolean[] = [];
    private chartAdjust = 'none';
    /** 本地指标线最新值：`line_key -> value`（指标线预警检查用 ✓） */
    private readonly localIndicatorValues = new Map<string, number>();
    private localAlertSeq = 0;
    private localPrevPrice = 0;
    private localPriceInput: HTMLInputElement | null = null;
    private localQtyInput: HTMLInputElement | null = null;
    private localInfo: HTMLDivElement | null = null;
    /** 第 1 格的指标图层（兼容旧逻辑 ✓） */
    private readonly indicators: IndicatorLayer;
    private readonly subHost: HTMLDivElement;
    /** **每格**各一个指标图层（布局多图，各自副图 / 各自指标 ✓） */
    private readonly layers: IndicatorLayer[] = [];
    private crosshairStyle = 'classic';
    private customCrosshair = '';
    /** 回放时的指标（后端一次算好，按可见时间切片 ✓） */
    private replayIndicators: IndicatorLine[] = [];
    private replayMainBars: ReplayBar[] = [];
    private readonly replayCompareBars = new Map<number, ComparePayload['bars']>();
    private replaySymbol = '';
    /** 进入回放 / seek 后的**第一次有效刷新** → 通知后端重置策略回放 ✓ */
    private replayResetPending = false;
    /**
     * 旧版按指标 B/S 信号成交（默认关闭 ✗）。
     *
     * 现在统一由后端 `StrategyRunner` 执行 —— 多合约 `set_target_size()` 也
     * 走同一条路；如果这里再按 marker 成交一次，同一根会**成交两遍** ✗
     */
    private legacySignalTrades = false;
    /** 策略信号自动交易：本轮回放是否要清空已执行信号 / 每格已同步到哪根 */
    private strategyTradeReset = true;
    private readonly strategyTradeSentUntil = new Map<number, number>();
    /** 多图回放：每格的 K 线 / 指标 ✓ */
    private replayCells: Array<{ cell: number; bars: ReplayBar[];
                                indicators: IndicatorLine[] }> = [];
    /**
     * 已经收到的 `local_kline` 补丁（**按数据名** ✓）：布局补丁**晚于** K 线
     * 到达时，`setLayoutSpec()` 会按"新格子 = 第一格数据"初始化 → 把这一格
     * 真正的 K 线覆盖掉（多周期 5 分钟那条就是这样"闪一下又没了" ✗）。
     * 这里留一份，布局重建后**按名字重放**一次 ✓
     *
     * ⚠ 以前按**格号**存/重放：右键关掉第 5 格（9 格 → 8 格）后，重放会把
     * 旧的"第 1 格 = 主数据"写回去 → **第 1 格的合约被重置**，看起来像
     * "关掉的是第 1 格"✗（用户 2026-11-27）
     */
    private localKlinePatches = new Map<string, Record<string, unknown>>();
    /** 正在重放 `local_kline`（不要重复弹 toast / 清线 / 退出回放 ✓） */
    private _reapplyingKline = false;
    /** 多格大 K 线：每帧只渲染一格，后续同格补丁覆盖旧队列 ✓ */
    private readonly _deferredCellRenders = new Map<number, () => void>();
    private _deferredCellFrame: number | undefined;
    private _deferredCellTimer: number | undefined;
    /** 首屏预览：volume / VP / 指标层再拆一帧（每帧处理一格）✓ */
    private readonly _deferredCellExtras = new Map<number, () => void>();
    private _deferredCellExtrasFrame: number | undefined;
    /** 后端 layout 补丁后紧跟 local_kline → 先不发旧数据渲染（否则阻塞收包 ✓） */
    private _deferLayoutData = false;
    /** 布局重建后还没收到新数据（或没兜底渲染）的格 ✓ */
    private _layoutAwaitCells: boolean[] = [];
    private _layoutFallbackTimer: number | undefined;
    private _postLayoutWiringTimer: number | undefined;
    private _buildToken = 0;
    private _buildCellsFrame: number | undefined;
    private _buildCellsTimer: number | undefined;
    private _buildCellsDone: (() => void) | undefined;
    /** 每格已写入 LWC series 的起始下标（ >0 = 当前只显示了尾部预览） */
    private readonly cellSeriesStart: number[] = [];
    /** ★ 时间轴压缩（去休市缺口）：每格一份「虚拟 ↔ 真实」映射表 ✓ */
    private readonly cellTimeAxes: Array<ChartTimeAxis | null> = [];
    /**
     * 最近一份 `local_indicator` payload（按格）——整表换 K 线后**补回指标线**用 ✓
     * 用户 2026-12-26：切页 / 重画后"指标全没了、副图格子和左上角标签还在"✗
     */
    private _lastIndicatorPayloads: Array<IndicatorPayload | null> = [];
    /** 开关（`minibt.desk.chart.compressGaps`，默认开 ✓） */
    private compressGaps = readCompressGaps();
    /** 每格图表现已应用的像素尺寸（相同就跳过 chart.resize ✓） */
    private readonly cellSizes: Array<{ width: number; height: number }> = [];
    /** 每格首屏预览渲染完成后才允许触发“拖到左端补全历史” ✓ */
    private readonly cellPreviewReady: boolean[] = [];
    /** 每格“补全历史”的 timeScale 绑定记录（切布局会换 chart 对象） */
    private readonly fullHistoryBound: unknown[] = [];
    /**
     * 多周期回放：大周期格"正在合成那根"的**指标值**覆盖
     * （后端 `local_replay_last` 补丁；key = 线名 ✓）
     */
    private replayLastOverrides =
        new Map<number, Map<string, { time: number; value: number }>>();
    /** 多空可以同时持仓：每条腿各一条线 / 一个左侧标签 ✓ */
    /** 每格的持仓线（多布局各自独立，互不清除 ✓） */
    private positionLinesByCell = new Map<number,
        Array<{ side: string; line: HorizontalLine; price: number }>>();
    private positionBadges: HTMLDivElement[] = [];
    private positionKey = '';
    /** 挂单线（未成交委托）：价格 + 买/卖 + 手数，标签在左侧 ✓ */
    /** 挂单（按格：多布局每格只画自己那个 CSV 的挂单 ✓） */
    private readonly orderItemsByCell =
        new Map<number, Array<Record<string, unknown>>>();
    private orderLines: Array<{ cell: number; line: HorizontalLine;
                                badge: HTMLDivElement;
                                price: number;
                                item?: Record<string, unknown> }> = [];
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
        this.cycle = options.cycle || 60;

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
        symbol.title = ct('选择本地数据（CSV；可添加文件夹）');
        symbol.textContent = `${options.symbol || ct('选择本地数据')} 🔍`;
        if (options.name) {
            const name = document.createElement('span');
            name.className = 'desk-muted';
            name.textContent = ` ${options.name}`;
            symbol.appendChild(name);
        }
        symbol.addEventListener('click', () => {
            // ★ 「指标和策略」页的指标 / 策略都是**按本地数据**计算的
            //   （`self.kline` / `self.klines1` 没有指定合约）→ 商品搜索框
            //   和本地图表一样搜本地 CSV；以前连了行情就只给在线合约 ✗
            if (options.preset === 'tv' && this.tvPinned.length) {
                this.options.onToast?.(
                    'warning',
                    `该策略已固定合约（${this.tvPinned.join('、')}），`
                    + '不能切换其它数据');
                return;
            }
            this.openLocalDataSearch();
        });
        symbol.addEventListener('contextmenu', (event) => {
            event.preventDefault();
            this.openLocalDataMenu();
        });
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
        // ★ 本地数据加载前禁用；加载后可按原始周期开放 >= 它的周期 ✓
        cycleButton.disabled = true;
        cycleButton.classList.add('desk-tool-disabled');
        cycleButton.title = '本地图表：等待数据加载后可切换周期';
        this.cycleLabel = document.createElement('span');
        this.cycleLabel.className = 'desk-tool-label desk-cycle-label';
        this.cycleLabel.textContent = this._cycleText(this.cycle);
        cycleButton.append(this.cycleLabel);
        cycleButton.addEventListener('click', () => this._openCycleMenu(cycleButton));
        this.cycleButton = cycleButton;
        const cycleFavorites = document.createElement('span');
        cycleFavorites.className = 'desk-tool-favs desk-cycle-favs';
        this.cycleFavoritesHost = cycleFavorites;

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
        indicatorButton.addEventListener('pointerenter',
            () => prefetchChartExtras());
        // ★ v1.3.7-77：工具栏「＋」= **更多指标和策略** 快捷入口 ✓
        //   （用户要求：点一下直接开选择器，不用先进「指标」菜单再点一层）
        const addIndicatorButton = this._toolButton(
            '＋', () => this.openIndicatorPicker(),
            '更多指标和策略');
        addIndicatorButton.classList.add('desk-tool-add');
        addIndicatorButton.addEventListener('pointerenter',
            () => prefetchChartExtras());
        const templateButton = this._toolButton('模板', () => {
            this.openTemplatePicker();
        }, '指标模板（保存 / 应用当前 CSV 的指标组合）');
        const alertButton = this._toolButton('', () => this._openAlertDialog(),
                                             '价格预警（到价提醒 / 可转下单）');
        alertButton.innerHTML = ICON_BELL;
        alertButton.title = '价格预警（本地数据 / 回放中也可用）';
        // ★ 回放按钮（复刻 miniqt：rewind 图标，选中时主题色底 ✓）
        const playButton = this._toolButton(
            '', () => this.toggleReplay(),
            '回放：进入后逐根播放历史 K 线（再点一次回到实时）');
        playButton.classList.add('desk-tool-replay');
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
        }, '布局：预设 / 已保存布局 / 保存 / 管理 / 导入导出');
        layoutButton.classList.add('desk-tool-arrow');
        layoutButton.addEventListener('pointerenter',
            () => prefetchChartLayout());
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
        // ★ 「原始码」：**只有**「指标和策略」打开的图表页才有 → 效果等于
        //   顶栏页签右键菜单的「查看原始码（只读）」（用户 2026-11-22 ✓）
        const sourceButton = this._toolButton(
            '', () => this._openSourceCode(),
            '查看原始码（只读）—— 和页签右键菜单一致');
        sourceButton.innerHTML = ICON_CODE;
        sourceButton.classList.add('desk-tool-source');
        this.sourceButton = sourceButton;
        // ★ 「收藏」：**只有**「指标和策略」打开的图表页才有（需求 4 ✓）
        const starButton = this._toolButton('', () => this._toggleStar(),
                                            '收藏这个指标 / 策略');
        starButton.classList.add('desk-tool-star');
        starButton.textContent = '☆';
        starButton.style.display = options.tvKey ? '' : 'none';
        this.starButton = starButton;
        this._syncSourceButton();
        const eyeButton = this._toolButton(
            '', (button) => this.openVisibilityMenu(button),
            '显示 / 隐藏：画线 / 指标 / 全部（作用于当前布局所有图表）');
        eyeButton.innerHTML = `<svg width="14" height="14" viewBox="0 0 24 24"
            aria-hidden="true">${EYE_OPEN}</svg>`;
        const deleteIndicator = this._toolButton(
            '', (button) => this.openRemoveMenu(button),
            '删除：画线 / 指标 / 策略 / 全部（作用于当前布局所有图表）');
        deleteIndicator.innerHTML = ICON_TRASH;
        this.deleteButton = deleteIndicator;
        const linkButton = this._toolButton('', (button) => this.openLinkMenu(button),
                                            '联动：多图时间轴 / 十字线同步');
        linkButton.innerHTML = ICON_LINK;
        const ticketButton = this._toolButton('', () => this.toggleOrderTicket(),
                                              '买卖盘：显示 / 隐藏布局里所有图表的买卖盘');
        ticketButton.innerHTML = ICON_ORDER_BOOK;
        this.ticketButton = ticketButton;
        const shotButton = this._toolButton('', () => this.screenshot(),
                                            '截图（PNG）');
        shotButton.innerHTML = ICON_CAMERA;
        // ⚠ 「播放条」「导出历史」只对**行情报价页**有意义，看盘窗口不放
        //   （用户要求移除 ✓）——所以这里不再建这两个按钮。
        const spacer = document.createElement('span');
        spacer.className = 'desk-toolbar-spacer';

        this.linkButton = linkButton;
        this._restoreLinkPreferences?.();

        // 左侧：周期 / 图表类型 / 指标 / 模板 ；右侧（miniqt 顺序）：
        // 删除指标 / 清空画线 / 持仓线 / 联动 / 买卖盘 / **布局 / 画线** / 交易 /
        // 二级报价 / 截图（布局与画线工具放在「交易」左边 ✓，用户要求）
        // 本地图表：无模板 / 布局 / 联动 / 二级报价 / 浮动买卖盘
        //（交易控件移到底部「交易账户」页，见 _buildLocalTicket ✓）
        toolbar.append(symbol, compareButton, this._separator(), cycleButton,
                       cycleFavorites, kindButton, kindFavorites,
                       indicatorButton, addIndicatorButton,
                       templateButton,
                       this._separator(), alertButton, playButton,
                       undoButton, redoButton,
                       spacer,
                       // ★ 指标 / 策略页：源码 + 收藏（本地 / 实时图表都不显示 ✓）
                       ...(options.tvKey ? [sourceButton, starButton] : []),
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
        // 图表右键菜单（本地图表也保留：指标 / 周期固定 / 画线 / 预警 / 截图）
        this.host.addEventListener('contextmenu', (event) => {
            const target = event.target as HTMLElement | null;
            if (target?.closest('input,textarea,select,.toolbox,.context-menu')) {
                return;
            }
            if (Drawing.hoveredObject) return;
            // ★ 右键也要先激活鼠标所在格：否则右键“关闭图表” / 加指标
            //   仍然作用在之前点击的格子（用户实测：格2 右键关了格1 ✗）
            const cell = target?.closest('.desk-chart-cell') as
                HTMLDivElement | null;
            const index = cell ? this.cellElements.indexOf(cell) : -1;
            if (index >= 0) this._activateCell(index);
            event.preventDefault();
            this._openChartContextMenu(event.clientX, event.clientY);
        });
        this.host.addEventListener('pointerdown', (event) => {
            const target = event.target as HTMLElement | null;
            const cell = target?.closest('.desk-chart-cell') as
                HTMLDivElement | null;
            const index = cell ? this.cellElements.indexOf(cell) : -1;
            if (index < 0) return;
            this._activateCell(index);
        });

        this.subHost = document.createElement('div');
        this.subHost.className = 'desk-ind-host';
        const main = document.createElement('div');
        main.className = 'desk-chart-main';
        main.append(this.host, this.subHost);

        // 二级报价只负责看盘 / 点档填价（下单按钮统一到交易面板 ✓）
        this.book = new QuotePanel();
        // 二级报价点档位 → 只把价格填进下单框（买卖盘本身是市价调仓 ✓）
        this.book.onPricePick = (price) => this.setTicketPrice(price, true);
        this.book.onLevelClick = (_side, price) => this.setTicketPrice(price);
        const body = document.createElement('div');
        body.className = 'desk-chart-body';
        // ★ 画线工具箱 = 左侧导航条（工具栏下面 / 账户面板上面 ✓）
        this.drawRail = document.createElement('div');
        this.drawRail.className = 'desk-draw-rail';
        this.drawRail.style.display = 'none';
        body.append(this.drawRail, main, this.book.element);
        this._initChartChrome(body);

        this.dock = new AccountDock((cmd, payload) => this.options.onCommand?.(
            cmd, payload));
        // ★ 本地图表**只接本地模拟账户**（用户 2026-11-05 ✓）：
        //   真实 / 实盘账户与它无关 → 交易账户页的「切账户」下拉框直接隐藏
        this.dock.element.classList.add('local-only');
        // ★ 编辑器页签 + 最大化（和看盘窗口同一套 ✓）
        this.dock.onEditorOpen = () => {
            this._ensureEditor().show();
            this.resize();
        };
        this.dock.onTabChange = (tab) => {
            if (tab === 'code') this._ensureEditor().show();
            else this.editor?.hide();
        };
        this.dock.pageId = this.options.pageId || '';
        this.dock.onToggleMaximize = () => this.toggleDockMaximize();
        // 账户四张表的「导出 CSV」→ 走后端落盘（Qt 里能看见路径 ✓）
        this.dock.onExport = (filename, text) => {
            this.options.onCommand?.('export_csv', {
                name: filename, text,
            });
            return true;
        };
        // ★ 底部状态条由 `_scheduleChartPanels()` 首帧后插入（见 chart-page-shared）
        this.element.append(toolbar, this.legend, body, this.dock.element);
        this._bindSpriteHotkey();       // 空格键 → 键盘精灵 ✓
        // ★ 记住「鼠标最后点击的那张图」（市价平仓/反手/撤单作用在它上面 ✓）
        this.element.addEventListener('pointerdown', () => {
            this.options.onCommand?.('focus_chart', {
                symbol: this.tradeSymbol || this.options.symbol,
            });
        });
        // ★ 本地图表：交易 / 编辑器面板**默认关闭**（用户要求 ✓）
        //   需要时点右上角「交易 / 编辑器」按钮打开（或 `toggleDock(true)`）✓
        this.dockVisible = false;
        this.bookVisible = false;
        this.dock.element.style.display = 'none';
        this.book.element.style.display = 'none';
        // ★ 底部交易面板默认关闭 → 不在这里建交易控件 / 分隔条，
        //   等首帧挂载后的空闲任务或用户点开面板时再建 ✓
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
        // ★ 首帧不要在 mount 里同步读 offsetWidth / resize：
        //   首次显示时页面刚 append，量尺寸会强制同步布局（实测 ~30ms），
        //   和建格（LWC）挤在同一帧 → 启动 longtask。拆到下一帧统一 fit ✓
        this._buildCells();
        // ★ 画线工具箱 DOM 较大 → 不在建格同一帧创建（`_schedulePostLayoutWiring`
        //   里的 `_refreshDrawings()` 会在首帧画完后补上，见下方注释 ✓）
        this._syncDeleteButton();
        this.unobserveResize = observeResize(this.host, () => this.resize());
        // ★ 首次显示：底部（模拟交易）面板占**页面高度的 1/3**（用户要求 ✓）
        const raf = (globalThis as unknown as {
            requestAnimationFrame?: (cb: () => void) => number;
        }).requestAnimationFrame;
        const fit = () => { this._sizeDockToPage(); this.resize(); };
        if (typeof raf === 'function') raf(fit); else fit();
        if (!this.bars.length && this.localBars.length) {
            this.bars = this.localBars.slice();
        }
        if (this.bars.length) {
            this.setBars(this.bars, true);
            this._fitLocalRange();
        }
        this._renderAlertLines();
        this._requestLocalAlerts();
        // ★ 首屏页面壳拆帧：图表首帧画完再建右侧栏 / 底部状态条 ✓
        this._scheduleChartPanels?.();
        this._scheduleDockPanel();
    }

    /** 关掉某一格的图表（只剩一格时不允许；布局回到等分 ✓） */
    closeCell(index = -1): boolean {
        const count = this.cells.length;
        if (count <= 1) return false;
        this._historyTouch();
        const target = index < 0
            ? Math.max(0, this.cells.indexOf(this.handler as never))
            : Math.max(0, Math.min(index, count - 1));
        // 先把「剩下的格」数据搬到前面，再按新格数切布局
        const keepBars = this.localBarsByCell.filter((_, i) => i !== target);
        const keepIndicators = this.localIndicators.filter((_, i) => i !== target);
        const keepSymbols = this.cellSymbols.filter((_, i) => i !== target);
        this.localBarsByCell.length = 0;
        this.localBarsByCell.push(...(keepBars.length ? keepBars
                                                   : [this.localBars.slice()]));
        this.localIndicators.length = 0;
        this.localIndicators.push(...(keepIndicators.length ? keepIndicators
                                                          : [null]));
        this.cellSymbols.length = 0;
        this.cellSymbols.push(...(keepSymbols.length ? keepSymbols
                                                  : [this.localName]));
        // ★ 关掉一格 → **保持当前列数**重排（3×3 关一格 = 8 格，仍是 3 列 ✓）
        //   以前这里 `n<=3?n:2` → 9 格关一格直接变 2×2（只剩 4 格）✗
        //   （用户 2026-11-27：9 图右键关闭变成 4 图，另外 4 张没了）
        const n = count - 1;
        const preferCols = this.spec?.flowCols || this.spec?.cols || 0;
        this.setLayoutSpec(layoutSpecForCount(n, preferCols));
        this.activeCell = Math.min(target, this.cells.length - 1);
        this.handler = this.cells[this.activeCell] || this.cells[0] || null;
        this.resize();
        this._historyCommitSoon();
        return true;
    }

    /**
     * 1×1 / 1×2 / 2×2 …：每格一个 LWC（同合约、同周期 ✓）
     *
     * `key` → 直接按预设（`v2` 上下 / `t1b2` 上1下2 / `h3` 横排三图 … ✓）
     */
    setLayout(cols: number, rows: number, key = ''): void {
        this.setLayoutSpec(key ? layoutSpecByKey(key) : layoutSpecOf(cols, rows));
    }

    /** 按预设切布局（跨格也能摆 ✓） */
    setLayoutSpec(spec: DeskLayoutSpec, sync = true,
                  done?: () => void): void {
        const target = (spec || layoutSpecByKey('single')).cells.length;
        this._clearDeferredCellRenders();
        this._clearLayoutFallback();
        this._clearPostLayoutWiring();
        // ★ 加载了策略：格数不能少于策略合约数（否则策略放不下 ✗）
        if (this.strategyCells && target < this.strategyCells) {
            this.toast(
                `策略需要 ${this.strategyCells} 个图表，不能切到更少的布局`);
            done?.();
            return;
        }
        if (this.replaying) this.exitReplay();
        this.spec = spec || layoutSpecByKey('single');
        const total = Math.max(1, this.spec.cells.length);
        const oldBars = this.localBarsByCell.slice();
        const oldIndicators = this.localIndicators.slice();
        const oldSymbols = this.cellSymbols.slice();
        // ★ A1：新格默认复制**当前激活格**的数据 / 品种 ✓
        const activeOld = Math.max(0, Math.min(Number(this.activeCell) || 0,
            Math.max(0, oldSymbols.length - 1)));
        const currentSymbol = oldSymbols[activeOld] || oldSymbols[0]
            || this.localName;
        const currentBars = oldBars[activeOld]?.length ? oldBars[activeOld]
            : (oldBars[0]?.length ? oldBars[0]
                : (this.localBars.length ? this.localBars : []));
        const deferData = this._deferLayoutData && total > 1;
        this.layout = { cols: Math.max(1, this.spec.cols),
            rows: Math.max(1, this.spec.rows) };
        const post = (): void => {
            this.activeCell = Math.min(this.activeCell, total - 1);
            for (let index = 0; index < total; index += 1) {
                const bars = oldBars[index]?.length ? oldBars[index] : currentBars;
                const symbol = oldSymbols[index] || currentSymbol;
                this.cellBars[index] = bars.slice();
                this.localBarsByCell[index] = bars.slice();
                try {
                    (this.layers[index] as unknown as {
                        setBars?: (rows: Array<{ time: number }>) => void;
                    })?.setBars?.(bars);
                } catch { /* ignore */ }
                this.cellSymbols[index] = symbol;
                // 新格子只继承 K 线，不继承指标：避免多布局指标串格
                this.localIndicators[index] = oldIndicators[index] || null;
                if (total > 1) {
                    // 9 格各 10k 根：每帧一格，且首屏只应用尾部预览（不然 3s+）
                    // 后端布局：数据马上到 → 等 local_kline 到了再渲染，别白画旧数据
                    if (!deferData) {
                        this._queueCellRender(index, () =>
                            this._applyCellBars(index, LOCAL_PREVIEW_BARS));
                    }
                } else {
                    // 单格同样先只渲染尾部预览（首次打开 10k 根会卡首帧 ✓）
                    const preview = bars.length > LOCAL_PREVIEW_BARS;
                    this._applyCellBars(index,
                        preview ? LOCAL_PREVIEW_BARS : 0);
                }
            }
            if (deferData) {
                this._layoutAwaitCells = Array.from(
                    { length: total }, () => true);
                this._scheduleLayoutFallback();
            }
            this.bars = (this.cellBars[0] || []).slice();
            this._buildLegend();
            // ★ 重放已经收到的 `local_kline`：布局补丁晚到时，"新格子 = 第一格数据"
            //   会把多周期那一格真正的 K 线覆盖掉 ✗（用户：5 分钟图闪一下就没了）
            if (!deferData && this.localKlinePatches.size) {
                this._reapplyingKline = true;
                try {
                    for (const [name, payload] of [...this.localKlinePatches]) {
                        // ★ 按**名字**找它现在在哪一格（关掉一格后格号全变了 ✓）
                        const at = this.cellSymbols.findIndex(
                            (symbol) => symbol === name);
                        if (at < 0 || at >= total) continue;   // 这格已经不在这页
                        this.setLocalBars({ ...payload, cell: at } as never);
                    }
                } catch { /* 单格失败不影响其它格 */ }
                this._reapplyingKline = false;
            }
            for (let index = 0; index < total; index += 1) {
                const payload = this.localIndicators[index];
                if (payload) this.setCellIndicators(index, payload);
            }
            if (!deferData) this.resize();
            this._syncLayoutButton();
            this._syncSymbolButton();
            this._linkBound = false;
            this._linkDriver = 0;          // 重排格子 → 驱动格回到第 1 格 ✓
            this._linkEchoUntil = 0;
            this._linkApplied.length = 0;
            this.cellFitted.length = 0;      // 新布局 → 每格重新允许摆一次 ✓
            this._bindLink();
            this._fitLocalRange(0);
            // `_buildCells` 末尾已刷新过画线；这里不再重复拉一遍 ✓
            // ★ 用户手动切布局 → 告诉后端每格是哪个 CSV（它按这个重推指标 /
            //   策略线 ✓）。但**后端推来的布局**（策略自动布局 / 应用布局）不报：
            //   那一刻新格子还是复制的主合约（[l, l]），会把后端刚加载好的
            //   「第 2 格 = pp2609_60」覆盖掉 → 策略线画到错的格 ✗
            if (sync) {
                this.options.onCommand?.('local_cells', {
                    page: this.options.pageId || '',
                    cells: this.cellSymbols.slice(),
                });
            }
            this._refreshWatermarks();
            try { done?.(); } catch { /* ignore */ }
        };
        if (deferData && this.attached) {
            // 后端 9 格布局：分帧建格（每帧 2 格）+ 等 local_kline 到再渲染 ✓
            this._buildCellsAsync(post);
            return;
        }
        if (!this.attached) this.mount();
        else this._buildCells();
        post();
    }

    private _beginCellsBuild(): BuildCellsState {
        this._cancelCellsAsyncBuild();
        this.markerPlugins.clear();
        this.paneMarkerPlugins.clear();
        this.markerClickBound.clear();
        this.trackingEls.length = 0;
        this._detachToolBoxFromRail();
        if (this.drawRail) this.drawRail.textContent = '';
        for (const handler of this.cells) {
            try {
                (handler as unknown as { destroy?: Function }).destroy?.();
            } catch {
                /* ignore */
            }
        }
        // 旧格子的 VP canvas/隐藏序列一起销毁；否则新格子会挂到旧 DOM 上 ✗
        for (const overlay of this.vpOverlays) overlay?.destroy();
        this.vpOverlays.length = 0;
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
        const spec = this.spec || layoutSpecByKey('single');
        const total = spec.cells.length;
        this.cellSymbols.length = 0;
        this.cellBars.length = 0;
        // ★ 重建格子后按新布局重新收集：旧格的盘口 / 价格 / 净仓不能残留 ✓
        this.ticketBooks.length = 0;
        this.cellLocalPrices.length = 0;
        this.cellLocalNets.length = 0;
        this.cellSeriesStart.length = 0;
        this.cellSizes.length = 0;
        this.cellTimeAxes.length = 0;
        this.cellPreviewReady.length = 0;
        this.cellVisibleBars.length = 0;
        this.fullHistoryBound.length = 0;
        this.layers.length = 0;
        this.cellElements.length = 0;
        this._layoutAwaitCells.length = 0;
        const initialCols = Math.max(1, this.layout.cols);
        const initialRows = Math.max(1, this.layout.rows);
        // ★ 不读 offsetWidth / offsetHeight：首次显示会触发整页强制同步布局；
        //   先用窗口尺寸估初始画布，下一帧 fit / ResizeObserver 再校准 ✓
        const gridWidth = Math.max(320, Number(window.innerWidth) || 800);
        const gridHeight = Math.max(120, Math.max(240,
            Number(window.innerHeight) || 600) - Handler.pageHeight());
        const initialBox = {
            width: Math.max(60, Math.floor(
                (gridWidth - (initialCols - 1)) / initialCols)),
            height: Math.max(60, Math.floor(
                (gridHeight - (initialRows - 1)) / initialRows)),
        };
        this.cellLegendHosts.length = 0;
        this.cellLegendCollapseButtons.length = 0;
        this.cellLegendCollapsed.length = 0;
        this.paneThemeStamps.clear();
        this.paneRatioStamps.clear();
        this.pricePlusButtons.length = 0;
        this.pricePlusLocked.length = 0;
        this.pricePlusPane.length = 0;
        this.pricePlusLastPrice.length = 0;
        this.lineBadgeBoundCells.length = 0;
        return { grid, spec, total, initialBox };
    }

    private _createCellFromBuild(state: BuildCellsState, index: number): void {
        const { grid, spec, initialBox } = state;
        const [col, row, colSpan, rowSpan] = spec.cells[index]
            || [index % this.layout.cols,
                Math.floor(index / this.layout.cols), 1, 1];
            const cell = document.createElement('div');
            cell.className = 'desk-chart-cell';
            if (colSpan > 1 || rowSpan > 1) cell.classList.add('span');
            cell.style.gridColumn = `${col + 1} / span ${Math.max(1, colSpan)}`;
            cell.style.gridRow = `${row + 1} / span ${Math.max(1, rowSpan)}`;
            grid.appendChild(cell);
            this.cellElements.push(cell);
            // ★ TradingView 指标标签挂在各自格子里（不再全堆布局左上角 ✓）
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
            // 多格先用小画布建 chart（空图不画 9 张大画布）→ 首次拿到数据渲染时
            // 再 resize 到格子真实尺寸，错开首帧渲染任务 ✓
            const createBox = spec.cells.length > 1
                ? { width: 32, height: 32 } : initialBox;
            const handler = new Handler(`${this._nextId()}${index}`, 1, 1,
                                        'absolute', false, 'time', false,
                                        createBox, true);
            const wrapper = (handler as unknown as {
                wrapper: HTMLElement }).wrapper;
            wrapper.style.position = 'relative';
            wrapper.style.width = '100%';
            wrapper.style.height = '100%';
            main.appendChild(wrapper);
            this.cells.push(handler);
            this.cellSizes.push({
                width: createBox.width, height: createBox.height,
            });
            this.compareSeries[index] = new CompareSeries();
            this.cellHandlerIds[index] = `${(handler as unknown as {
                id?: string }).id || ''}`;
            this.cellSymbols.push(this.options.symbol);
            this.cellBars.push([]);
            this.cellSeriesStart.push(0);
            this.cellVisibleBars.push(0);
            const chart = () => (handler as unknown as { chart: never }).chart;
            const legend = (handler as unknown as {
                legend?: Record<string, unknown>;
            }).legend;
            if (legend) {
                // ★ 用 pylightcharts 原生图例（眼睛图标就是 minibt 那个 ✓）
                const div = legend.div as HTMLElement;
                div.style.display = 'flex';
                div.style.fontSize = '11.5px';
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

    private _finishCellsBuild(): void {
        this._buildSplitters();
        this._buildLegend();
        this._ensureCellSettings();
        this._syncCellLocksDom?.();
        this.handler = this.cells[0] || null;
        // ★ 切布局不重置「画线」开关：重建后 `_refreshDrawings()` 会把新
        //   工具箱重新搬进左侧导航条（以前置 false → 导航条空着、图标全没 ✗）
        this._applyChartType();
        this._bindLegendCrosshair();
        this._applyCrosshairStyle();
        // ★ 重建格子（切布局 / 切主题后）必须给**每一格**套当前主题；
        //   否则新 LWC 使用默认深色 → 浅色工具栏 + 四张黑图 ✗
        const chartTheme = chartOptions(
            this._themeName());
        for (const handler of this.cells) {
            try {
                (handler as unknown as { chart: { applyOptions: Function } })
                    .chart.applyOptions(chartTheme);
            } catch { /* ignore */ }
        }
        // ★ 持仓 / 委托 / 画线 / 十字线等收尾工作 → 拆到下一拍（不卡首屏任务）
        this._schedulePostLayoutWiring();
    }

    private _buildCells(): void {
        const state = this._beginCellsBuild();
        for (let index = 0; index < state.total; index += 1) {
            this._createCellFromBuild(state, index);
        }
        this._finishCellsBuild();
    }

    /** 分帧建格（每帧 2 格）：避免 9 个 LWC 图表 + 网格渲染挤在同一个长任务里 ✓ */
    private _buildCellsAsync(done?: () => void): void {
        this._cancelCellsAsyncBuild();
        const state = this._beginCellsBuild();
        const token = ++this._buildToken;
        this._buildCellsDone = done;
        const finish = (): void => {
            const callback = this._buildCellsDone;
            this._buildCellsDone = undefined;
            try { this._finishCellsBuild(); }
            catch (error) { console.warn('[desk] 布局收尾失败', error); }
            try { callback?.(); }
            catch (error) { console.warn('[desk] 布局回调失败', error); }
        };
        const step = (start: number): void => {
            if (token !== this._buildToken || !this.attached) return;
            const end = Math.min(state.total, start + 2);
            for (let index = start; index < end; index += 1) {
                try { this._createCellFromBuild(state, index); }
                catch (error) { console.warn('[desk] 创建格子失败', error); }
            }
            if (end < state.total) {
                const raf = (globalThis as unknown as {
                    requestAnimationFrame?: (cb: () => void) => number;
                }).requestAnimationFrame;
                if (typeof raf === 'function') {
                    this._buildCellsFrame = raf(() => {
                        this._buildCellsFrame = undefined;
                        step(end);
                    });
                } else {
                    this._buildCellsTimer = window.setTimeout(() => {
                        this._buildCellsTimer = undefined;
                        step(end);
                    }, 0);
                }
                return;
            }
            // 最后一格完成后把收尾 + 补丁重放放到下一拍（不和建格挤同一个任务）✓
            if (typeof window !== 'undefined' && window.setTimeout) {
                this._buildCellsTimer = window.setTimeout(() => {
                    this._buildCellsTimer = undefined;
                    finish();
                }, 0);
            } else {
                finish();
            }
        };
        step(0);
    }

    private _cancelCellsAsyncBuild(): void {
        this._buildToken += 1;
        if (this._buildCellsFrame !== undefined) {
            try { cancelAnimationFrame(this._buildCellsFrame); } catch { /* ignore */ }
            this._buildCellsFrame = undefined;
        }
        if (this._buildCellsTimer !== undefined) {
            try { window.clearTimeout(this._buildCellsTimer); } catch { /* ignore */ }
            this._buildCellsTimer = undefined;
        }
        const done = this._buildCellsDone;
        this._buildCellsDone = undefined;
        if (done) {
            try { done(); } catch { /* ignore */ }
        }
    }

    private _clearPostLayoutWiring(): void {
        if (this._postLayoutWiringTimer !== undefined) {
            try { window.clearTimeout(this._postLayoutWiringTimer); } catch { /* ignore */ }
            this._postLayoutWiringTimer = undefined;
        }
    }

    private _schedulePostLayoutWiring(): void {
        this._clearPostLayoutWiring();
        if (typeof window === 'undefined' || !window.setTimeout) return;
        this._postLayoutWiringTimer = window.setTimeout(() => {
            this._postLayoutWiringTimer = undefined;
            if (!this.attached) return;
            try { this._restoreTickets(); } catch { /* ignore */ }
            try { this._ensureTickets(); } catch { /* ignore */ }
            try { this._refreshDrawings(); } catch { /* ignore */ }
            this.compareInfo.forEach((info, index) => {
                if (info && this.compareSeries[index] && this.cells[index]) {
                    try {
                        this.compareSeries[index].attach(
                            this.cells[index],
                            this._compareDisplayPayload(index, info));
                    } catch { /* ignore */ }
                }
            });
            for (let index = 0; index < this.cells.length; index += 1) {
                try { this._bindLineBadges(index); } catch { /* ignore */ }
            }
            for (let index = 0; index < this.cells.length; index += 1) {
                try {
                    this._ensureCrosshair(index);
                    this._syncPricePlusLast(index);
                    this._installLatestButton(index, this.cellElements[index]);
                    this._bindLatestButton(index, (this.cells[index] as any)?.chart);
                    this._updateLatestButton(index);
                } catch { /* ignore */ }
            }
            try { this._syncCompareButton(); } catch { /* ignore */ }
            try { this._applyLegendVisibility(); } catch { /* ignore */ }
            try { this._applyChartView(); } catch { /* ignore */ }
            try { this._applyChartExtra(); } catch { /* ignore */ }
        }, 0);
    }

    private _clearLayoutFallback(): void {
        if (this._layoutFallbackTimer !== undefined) {
            try { window.clearTimeout(this._layoutFallbackTimer); } catch { /* ignore */ }
            this._layoutFallbackTimer = undefined;
        }
    }

    /** 布局后 600ms 还没收到 local_kline → 用已收到/继承的数据兜底渲染 ✓ */
    private _scheduleLayoutFallback(): void {
        this._clearLayoutFallback();
        if (typeof window === 'undefined' || !window.setTimeout) return;
        this._layoutFallbackTimer = window.setTimeout(() => {
            this._layoutFallbackTimer = undefined;
            if (!this.attached) return;
            const total = this.cells.length;
            for (let index = 0; index < total; index += 1) {
                if (!this._layoutAwaitCells[index]) continue;
                this._layoutAwaitCells[index] = false;
                const symbol = String(this.cellSymbols[index] || '');
                const cached = symbol
                    ? this.localKlinePatches.get(symbol) : undefined;
                if (cached) {
                    this._reapplyingKline = true;
                    try {
                        this.setLocalBars({ ...cached, cell: index } as never);
                    } catch { /* ignore */ }
                    finally { this._reapplyingKline = false; }
                } else {
                    this._queueCellRender(index, () =>
                        this._applyCellBars(index, LOCAL_PREVIEW_BARS));
                }
            }
        }, 600);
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
            cellNames: this.cellSymbols.slice(0, count),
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

    /** 撤销 / 重做恢复布局：若干格布局 / 关闭一格 / 每格数据名与周期 ✓ */
    private _historyRestoreLayout(snap: PageHistorySnapshot): void {
        const spec = snap.layout;
        const sourceSymbols = snap.cellSymbols;
        if (!spec || !Array.isArray(sourceSymbols)) return;
        const targetCount = Math.max(1, spec.cells?.length || 1);
        const symbols: string[] = [];
        for (let index = 0; index < targetCount; index += 1) {
            symbols.push(String(sourceSymbols[index]
                || sourceSymbols[0] || this.localName || ''));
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
            && JSON.stringify(currentCycles) === JSON.stringify(cycles);
        if (sameLayout && sameCells) return;
        const barsBySymbol = new Map<string, ChartBar[]>();
        const indicatorsBySymbol = new Map<string, unknown>();
        for (let index = 0; index < this.cells.length; index += 1) {
            const symbol = String(this.cellSymbols[index] || '');
            if (!symbol) continue;
            barsBySymbol.set(symbol, (this.cellBars[index] || []).slice());
            if (this.localIndicators[index]) {
                indicatorsBySymbol.set(symbol, this.localIndicators[index]);
            }
        }
        // setLayoutSpec 会用 oldSymbols / oldIndicators → 先摆成目标顺序 ✓
        this.cellSymbols.length = 0;
        symbols.forEach((symbol) => this.cellSymbols.push(symbol));
        this.localIndicators.length = 0;
        symbols.forEach((symbol) => this.localIndicators.push(
            (indicatorsBySymbol.get(symbol) || null) as never));
        this.localBarsByCell.length = 0;
        this.cellVisibleBars.length = 0;
        symbols.forEach((symbol) => {
            this.localBarsByCell.push((barsBySymbol.get(symbol) || []).slice());
            this.cellVisibleBars.push(0);
        });
        if (!sameLayout) {
            this.setLayoutSpec(spec, false);
        } else {
            this._buildLegend();
            this._syncSymbolButton();
            this.resize();
        }
        const pageId = this.options.pageId || '';
        for (let index = 0; index < targetCount; index += 1) {
            if (index >= this.cells.length) break;
            this.cellSymbols[index] = symbols[index];
            const cached = barsBySymbol.get(symbols[index]);
            if (cached && cached.length) {
                this.setCellBars(index, cached.slice(), true);
            } else if (symbols[index]) {
                this.options.onCommand?.('local_load', {
                    name: symbols[index], cell: index, page: pageId,
                    keep_indicators: true, active: false,
                });
            }
            this.adoptCellCycle(index, cycles[index]);
        }
        this.activeCell = Math.max(0, Math.min(this.activeCell,
                                               this.cells.length - 1));
        this.handler = this.cells[this.activeCell] || this.cells[0] || null;
        this._syncSymbolButton();
        this._syncLayoutButton();
        this._refreshWatermarks();
        this._refreshDrawings();
        this.resize();
        this.options.onCommand?.('local_cells', {
            page: pageId, cells: this.cellSymbols.slice(),
        });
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
                    cycle: this.cycleOfCell(cell), local: true,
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
                // ★ 布局同步：本地保存带 sync:'layout' 的画线 → 同步其它格 ✓
                onSaved: (key: string, items: unknown[],
                          previous?: unknown[]) => {
                    this._syncLayoutDrawings?.(key, items, previous);
                    this._syncLocalDrawingAlerts?.(key, items);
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

    /** 画线存储键：`数据名|周期`（同一个 CSV 不同周期各画各的 ✓） */
    private _drawingKey(index = this.activeCell): string {
        const symbol = this.cellSymbols[index] || this.options.symbol || '';
        // ★ 周期**按格**取：多布局里两格可能是 1 分钟 / 5 分钟（同一份 CSV 的
        //   不同周期），用页面周期会让两格的画线存到同一个键上 ✗
        return `${symbol}|${this.cycleOfCell(index)}`;
    }

    /** 重建格子 / 换数据 / 换周期后：按新键把画线画回来 ✓ */
    private _refreshDrawings(): void {
        this._armDrawingsWatch();
        this._drawings().refresh();
        for (let index = 0; index < this.cells.length; index += 1) {
            this._bindPaneDrawingResolver(index);
        }
        if (this.toolBoxOn) this._applyToolBoxMode();
        else if (this.drawRail) this.drawRail.style.display = 'none';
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
                const symbol = String(this.symbolForCell?.(index) || this.localName || this.options.symbol || '');
                box.onVolumeProfileIntrabar = (req: any) => {
                    if (!symbol) return;
                    this.options.onCommand?.('footprint', {
                        action: 'volume_profile',
                        symbol, page: String(this.options.pageId || ''),
                        cell: index, ...req,
                    });
                };
                box.setMagnetExtraPricesSource?.((param: any) =>
                    this._magnetExtraPrices?.(index, param));
                box.onImportTicksCsv = (payload: any) => {
                    if (!symbol) return;
                    this.options.onCommand?.('footprint', {
                        action: 'import_ticks',
                        symbol,
                        csv: String(payload?.csv || ''),
                        file_name: String(payload?.fileName || ''),
                    });
                };
            }
        }
        this._syncDeleteButton();        // 后端画线加载后垃圾桶要可用 ✓
    }

    /**
     * 本地图表：K 线全量到位 → 画线按时间重新对齐 ✓
     *
     * 和实时图表同一个问题（用户 2026-11-26）：加载画线时 `series.data()` 还空着，
     * 只能用旧 CSV 窗口里的 bar 序号；重开同一份数据后序号就偏了 ✗
     */
    private _repositionDrawings(): void {
        try {
            this._drawings().reposition();
        } catch {
            /* 对齐失败不影响图表 ✓ */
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

    /** 多格图例：每格一节（`#1 SHFE.rb2610` + K 线信息 + 指标行 ✓） */
    private _buildLegend(): void {
        this.klineInfoSig?.clear();
        this.cellLegendOhlc.length = 0;
        this.cellLegendRows.length = 0;
        this.cellLegendTitles.length = 0;
        this.cellItems.length = 0;
        this.cellHidden.length = 0;
        this.legend.textContent = '';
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
            this.cellLegendOhlc.push(ohlc);
            this.cellLegendRows.push(rows);
            this.cellLegendTitles.push(title);
            this.cellItems.push([]);
            this.cellHidden.push(new Set());
        });
        this.legendOhlc = this.cellLegendOhlc[0] as HTMLDivElement;
        this.legendRows = this.cellLegendRows[0] as HTMLDivElement;
        this.legendItems = this.cellItems[0] || [];
        this._ensureLegendCollapseButton();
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

    /** 窗口缩放时让底部面板保持比例（不是固定高度）✓ */
    private _applyDockRatio(total?: number): void {
        if (!this.dockVisible || this.dockMaximized) return;
        // ★ 用布局高度（`offsetHeight` 不含 `transform: scale()` ✓）
        const height = total || this.element.offsetHeight
            || this.element.clientHeight;
        if (height <= 240) return;
        const ratio = Math.max(0.16, Math.min(0.72, this.dockRatio || 1 / 4));
        const next = Math.round(height * ratio);
        if (Math.abs(next - this.dockHeight) < 1) return;
        this.dockHeight = next;
        this.dock.element.style.height = `${next}px`;
    }

    resize(): void {
        if (!this.attached) return;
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
        let anyChanged = false;
        this.cells.forEach((handler, index) => {
            const { width, height } = sizes[index] || first;
            const previous = this.cellSizes[index];
            if (previous
                    && Math.abs(previous.width - width) <= 1
                    && Math.abs(previous.height - height) <= 1) {
                return;                 // 尺寸没变 → 不触 LWC 全量重排/重配画布 ✓
            }
            anyChanged = true;
            this.cellSizes[index] = { width, height };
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
        });
        if (!anyChanged) return;
        this.indicators?.resize(first.width);
        for (const layer of this.layers) layer.resize(first.width);
        this._scheduleLineBadges();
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
        // ★ 关闭页面 = 退出回放：有持仓先按当前收盘价平仓（用户要求 ✓）
        if (this.replaying || this.replay?.active) this.exitReplay();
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
        this._cancelCellsAsyncBuild();
        this._clearDeferredCellRenders();
        this._clearDeferredCellExtras();
        this._clearLayoutFallback();
        this._clearPostLayoutWiring();
        this._clearDockPanelTimer();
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

    /**
     * 「查看原始码（只读）」——和顶栏页签右键菜单**同一个命令** ✓
     *
     * 后端 `tv_source` 会把源码推到「代码」面板的只读视图里（不写盘 ✓）
     */
    private _openSourceCode(): void {
        const key = String(this.options.tvKey || '');
        if (!key) return;
        this.options.onCommand?.('tv_source', {
            page: this.options.pageId || '', key,
        });
    }

    /** 收藏 / 取消收藏（只有指标 / 策略图表页有 ✓ 需求 1-4） */
    private _toggleStar(): void {
        const key = this.options.tvKey;
        if (!key) return;
        const on = !this._starred;
        this.setStarred(on);                     // 先本地翻转（后端会纠正 ✓）
        this.options.onCommand?.('tv_star', { key, on });
    }

    /** 同步 ⭐ 状态（后端 `tv_star` 补丁 / 打开页面时查询 ✓） */
    setStarred(on: boolean): void {
        this._starred = !!on;
        const button = this.starButton;
        if (!button) return;
        if (!this.options.tvKey) {
            button.style.display = 'none';
            return;
        }
        button.style.display = '';
        button.textContent = this._starred ? '★' : '☆';
        button.classList.toggle('on', this._starred);
        button.title = this._starred ? '取消收藏' : '收藏这个指标 / 策略';
    }

    /** 当前是否已收藏 ✓ */
    get starred(): boolean { return this._starred; }

    /** 「查看原始码」按钮（只在指标 / 策略页显示；其它页隐藏 ✓） */
    private _syncSourceButton(): void {
        const button = this.sourceButton;
        if (!button) return;
        const enabled = !!this.options.tvKey;
        button.style.display = enabled ? '' : 'none';
        button.disabled = !enabled;
    }

    /**
     * 只读源码视图（「指标和策略」→ 页签右键「查看原始码」✓）
     *
     * 用 desk 的 **CodeMirror**（只读），铺满整个页面；再点一次关闭 ✓
     */
    openReadonlySource(name = '', text = ''): void {
        this.closeReadonlySource();
        const box = document.createElement('div');
        box.className = 'desk-tv-source';
        const head = document.createElement('div');
        head.className = 'desk-tv-source-head';
        const title = document.createElement('span');
        title.className = 'desk-tv-source-title';
        title.textContent = `${name || '指标'} · 原始码（只读）`;
        // ★ 关闭按钮**左边**加一个「复制」：把当前指标 / 策略代码整段复制 ✓
        const copy = document.createElement('button');
        copy.className = 'desk-tv-source-copy';
        copy.textContent = '⧉ 复制';
        copy.title = '复制当前代码';
        copy.addEventListener('click', () => {
            void this._copySourceCode(text || '');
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

    /** 复制只读源码（`navigator.clipboard` 优先；Qt / 非 https 退回 execCommand）✓ */
    private async _copySourceCode(text: string): Promise<void> {
        const value = String(text || '');
        if (!value.trim()) {
            this.options.onToast?.('warning', '没有可复制的代码');
            return;
        }
        const done = () => this.options.onToast?.('success', '已复制代码');
        try {
            const clipboard = (globalThis as unknown as {
                navigator?: { clipboard?: { writeText?: Function } };
            }).navigator?.clipboard;
            if (clipboard?.writeText) {
                await clipboard.writeText(value);
                done();
                return;
            }
        } catch {
            /* 没有权限 / 不是安全上下文 → 走下面的兜底 ✓ */
        }
        try {
            const area = document.createElement('textarea');
            area.value = value;
            area.setAttribute('readonly', '');
            area.style.position = 'fixed';
            area.style.top = '-1000px';
            area.style.opacity = '0';
            document.body.appendChild(area);
            area.select();
            document.execCommand('copy');
            area.remove();
            done();
        } catch {
            this.options.onToast?.('warning', '复制失败，请手动选中代码复制');
        }
    }


    /** 画线工具箱（LWC 的 TrendLine/Fib/Measure…）开关 ✓ */
    toggleToolBox(): boolean {
        // ★ 从**全局状态**取反：另一个本地图表刚切过，也要跟同一份状态 ✓
        this.toolBoxOn = !getToolboxOn(TOOLBOX_KEY_LOCAL);
        setToolboxOn(TOOLBOX_KEY_LOCAL, this.toolBoxOn);
        this._drawings().refresh();
        this._applyToolBoxMode();
        this.resize();                   // 左侧多出一条 → 图表要重排 ✓
        return this.toolBoxOn;
    }

    /** 显式开关画线工具箱（PI 工具 `desk_drawings{{action:"toolbox"}}` ✓） */
    setToolBox(on: boolean): boolean {
        const target = !!on;
        if (this.toolBoxOn !== target) this.toggleToolBox();
        setToolboxOn(TOOLBOX_KEY_LOCAL, this.toolBoxOn);
        return this.toolBoxOn;
    }

    /** 应用「画线」开关：左侧导航条显隐 + 当前格工具箱搬进/搬出 ✓ */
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
        (box as any).setContractMeta?.({
            pointValue: Number(this.localVolumeMultiple) || 1,
            symbol: String(this.localName || this.options.symbol || ''),
        });
        (box as any).setTimeframeCycle?.(
            this.cycleOfCell?.(Math.max(0, Number(this.activeCell) || 0))
            || this.cycle);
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
            const cell = Math.max(0, Number(this.activeCell) || 0);
            const symbol = String(this.symbolForCell?.(cell)
                || this.localName || this.options.symbol || '');
            if (!symbol) return;
            this.options.onCommand?.('footprint', {
                action: 'volume_profile', symbol,
                page: String(this.options.pageId || ''),
                cell, ...req,
            });
        };
        (box as any).onImportTicksCsv = (payload: any) => {
            const cell = Math.max(0, Number(this.activeCell) || 0);
            const symbol = String(this.symbolForCell?.(cell)
                || this.localName || this.options.symbol || '');
            if (!symbol) return;
            this.options.onCommand?.('footprint', {
                action: 'import_ticks',
                symbol,
                csv: String(payload?.csv || ''),
                file_name: String(payload?.fileName || ''),
            });
        };
        (box as any).setMagnetExtraPricesSource?.((param: any) =>
            this._magnetExtraPrices?.(Math.max(0, Number(this.activeCell) || 0), param));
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
            const cell = Math.max(0, Number(this.activeCell) || 0);
            const symbol = String(this.symbolForCell?.(cell) || this.localName || this.options.symbol || '');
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
                                      mode?: string) => {
            const cell = Math.max(0, Number(this.activeCell) || 0);
            const symbol = String(this.symbolForCell?.(cell)
                || this.localName || this.options.symbol || '');
            const type = String(drawing?._type || '');
            const id = String((box as any).ensureDrawingId?.(drawing)
                || drawing?._id || '');
            if (!symbol || !id || !isDrawingAlertType(type)) {
                this.toast?.('该画线类型不支持联动预警');
                return;
            }
            const label = drawingAlertLabel(type);
            this.localAlertSeq += 1;
            this.localAlerts.push({
                id: this.localAlertSeq,
                symbol, price: 0,
                decimals: Number(this.localDecimals ?? 2),
                cross: '穿过', action: 'none', qty: 1,
                message: `画线预警：${label}`, line: false,
                kind: 'drawing', drawing_id: id,
                drawing_key: this._drawingKey(cell),
                drawing_type: type, drawing_label: label,
                drawing_level: level || 'poc',
                drawing_condition: mode || 'cross',
                touch_count: 1,
                cell,
                fired: false, paused: false, expired: false,
                repeat: false, repeat_interval: 0,
            });
            this.alertDialog?.setItems?.(this.localAlerts as never);
            this._renderAlertLines?.();
            this._saveLocalAlerts?.();
            this.sideRail?.setAlerts?.(this.localAlerts as never,
                (this.localAlertLog || []) as never);
            this.toast?.(`已创建本地画线联动预警：${symbol} · ${label}`);
        };
        (box as any).onDrawingConfluenceAlert = (items: any[]) => {
            if (!Array.isArray(items) || items.length < 2) return;
            const cell = Math.max(0, Number(this.activeCell) || 0);
            const symbol = String(this.symbolForCell?.(cell) || this.localName || this.options.symbol || '' || '');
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
                this.localAlertSeq += 1;
                this.localAlerts.push({
                    id: this.localAlertSeq, symbol, price: 0,
                    decimals: Number(this.localDecimals ?? 2),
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
                this.alertDialog?.setItems?.(this.localAlerts as never);
                this._saveLocalAlerts?.();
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

    /** 十字线样式同步到当前工具格；选择后全局落盘 ✓ */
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
            /* 旧格子已销毁 ✓ */
        }
    }

    /** 收集本地布局全部 CSV / 周期 / 指标，供右键 AI 分析使用 ✓ */
    private _aiRequest(mode: ChartAiMode): ChartAiRequest {
        const cells = this.cellSymbols.map((symbol, index) => ({
            symbol: String(symbol || (index === 0 ? this.localName : '')
                || this.options.symbol || ''),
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
            local: true,
            pageId: String(this.options.pageId || ''),
            activeCell: this.activeCellIndex,
            cells,
        };
    }

    /** 图表右键菜单（本地图表版：周期固定 / 无布局）✓ */
    private _openChartContextMenu(x: number, y: number): void {
        this.options.onCommand?.('templates', {});   // 列表刷新（下一次最准 ✓）
        const anchor = document.createElement('div');
        anchor.style.cssText = `position:fixed;left:${x}px;top:${y}px;`
            + 'width:1px;height:1px;pointer-events:none;';
        document.body.appendChild(anchor);
        const watchSymbol = String(this.symbolForCell(this.activeCell)
            || this.localName || '');
        showChartContextMenu({
            favorites: this.options.favorites || [],
            strategies: this.options.strategyFavorites || [],
            templates: this.templateRows,
            layouts: [],
            cycle: this.cycleOfCell(this.activeCell),
            cycleGroups: CYCLE_GROUPS.map((group) => ({
                label: group.label,
                items: group.items.map((item) => ({
                    value: item.value, label: item.label,
                    disabled: this._localBaseCycle(this.activeCell) <= 0
                        || item.value < this._localBaseCycle(this.activeCell),
                })),
            })),
            paneRatio: this._cellSnapshot(this.activeCell).paneRatio,
            onPaneRatio: (ratio) => this._setPaneRatio(ratio, this.activeCell),
            local: true,
            layoutItems: this._layoutPresetItems(),
            hasAlerts: this.localAlerts.length > 0,
            onIndicatorPicker: () => this.options.onCommand?.(
                'indicator_picker', {
                    symbol: this.symbolForCell(this.activeCell), local: true,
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
            // ★ 用户 2026-11-25：本地图表**用不到**「资讯 / 财务…」→ 不传
            //   `onSymbolInfo`，右键菜单里该项置灰（快捷键 F10 同样禁用，
            //   见 app.ts `_installShortcuts`）✓ 实时图表保持正常 ✓
            onAddFavorite: (key) => this.options.onAddIndicator?.(key, {}),
            // ★ 右键「我的模板 / 保存当前指标模板」：和工具栏「模板」同一条命令 ✓
            onApplyTemplate: (key) => this.applyTemplate(key),
            onSaveTemplate: () => this.saveCurrentTemplate(),
            onAddStrategy: (path) => this.options.onCommand?.(
                'editor_add_indicator', {
                    path, local: true,
                    symbol: this.symbolForCell(this.activeCell),
                    cell: this.activeCell,
                }),
            // 右键「删除指标策略」= 删除全部指标 + 策略（工具栏 🗑 里那条只删指标）
            onRemove: () => {
                this.clearIndicatorsAndStrategy();
                this.cellItems.forEach((_list, index) => {
                    this.cellItems[index] = [];
                });
                this.legendItems = [];
                this._renderLegendRows(0);
                window.setTimeout(() => anchor.remove(), 0);
            },
            // ★ 右键「搜索指标…」→ 工具栏那个带搜索框的指标面板 ✓
            onSearchIndicators: () => this.options.onIndicatorMenu?.(),
            onCycle: (cycle: number) => this.setCellCycle(this.activeCell, cycle),
            onLayoutPreset: () => undefined,
            onLayoutApply: () => undefined,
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
            onClearAlerts: () => {
                this.localAlerts = [];
                this.alertDialog?.setItems([]);
                this._renderAlertLines();
                this._saveLocalAlerts();
            },
            // ★ 本地图表：单级「收藏 / 取消收藏」（收藏到本地收藏分组）✓
            watchMenu: watchSymbol ? {
                symbol: watchSymbol,
                local: true,
                localActive: isLocalFavorite(watchSymbol),
                onToggleLocal: () => {
                    const current = String(this.symbolForCell(this.activeCell)
                        || this.localName || '');
                    if (!current) return;
                    const on = toggleLocalFavorite(current);
                    this.toast(on
                        ? `已收藏到本地收藏：${current}`
                        : `已取消本地收藏：${current}`);
                },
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
            onFitAll: () => this.fitAllBars(
                Math.max(0, this.cells.indexOf(this.handler as never))),
            onLastBars: () => this.showLastBars(
                300, Math.max(0, this.cells.indexOf(this.handler as never))),
            // ★ A3 图表导航（跳转日期 / 区间 / 最新 / 重置 / 自动缩放）✓
            onGotoTime: () => this.promptGotoTime(this.activeCell),
            onGotoRange: () => this.promptGotoRange(this.activeCell),
            onJumpLatest: () => this.jumpLatest(this.activeCell),
            onResetView: () => this.resetView(this.activeCell),
            autoScaleOn: this._cellSnapshot(this.activeCell)
                .extra.axes.autoScale !== false,
            onToggleAutoScale: () => this.toggleAutoScale(this.activeCell),
            cellLocked: this.isCellLocked(this.activeCell),
            onToggleCellLock: () => this.toggleCellLock(this.activeCell),
            onExportData: (format) =>
                this.exportChartData(format, this.activeCell),
            onShareReport: () => this._exportShareReport(),
            canCloseChart: this.cells.length > 1,
            onCloseChart: () => {
                this.closeCell(this.activeCell);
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
                price: this.localPrice || null,
                decimals: this.localDecimals,
                theme: this._themeName(),
            });
            // ⚠ 不要设 callbackName：0.1.5 的 emit_callback 碰到未注册的名字
            //   会 TypeError: 'NoneType' object is not callable（用户实测 ✗）
            //    这里用**直接回调**（同页应用，不需要过 bridge ✓）
            this._bindAlertCallbacks(this.alertDialog);
        }
        this.alertDialog.setSymbol(this.options.symbol);
        this.alertDialog.setDecimals(this.localDecimals);
        this.alertDialog.setPrice(this.localPrice || null);
        this.alertDialog.setAction('无操作');
        this.alertDialog.setQty(1);
        this.alertDialog.setMessage('');
        this.alertDialog.setLine(true);
        this.alertDialog.setExpireSeconds(86400);
        this.alertDialog.setRepeat(false, 0);
        this.alertDialog.setNotifyChannels(null);
        this.alertDialog.setExtraConditions([], 'and');
        this.alertDialog.setItems(this.localAlerts as never);
        this.alertDialog.setEditing(false);
        this.alertDialog.open();
    }

    private _bindAlertCallbacks(dialog: AlertDialog): void {
        dialog.onCreateCallback = (payload: Record<string, unknown>) => {
            const editing = this.editingAlertId;
            this.editingAlertId = null;
            const expire = Number(payload.expire) || 0;
            const rawAction = String(payload.action || 'none').trim();
            const actionCode = rawAction === '买' || rawAction === 'buy'
                ? 'buy' : (rawAction === '卖' || rawAction === 'sell'
                    ? 'sell' : (rawAction === '平' || rawAction === 'close'
                        ? 'close' : 'none'));
            const fields: Record<string, unknown> = {
                price: payload.price,
                cross: payload.cross,
                action: actionCode,
                qty: payload.qty,
                message: payload.message,
                line: payload.line !== false,
                repeat: payload.repeat === true,
                repeat_interval: Number(payload.repeat_interval || 0),
                notify_channels: Array.isArray(payload.notify_channels)
                    ? payload.notify_channels : [],
                conditions: Array.isArray(payload.conditions)
                    ? payload.conditions : [],
                cond_logic: String(payload.cond_logic || 'and') === 'or'
                    ? 'or' : 'and',
                expires_at: expire > 0 ? Date.now() / 1000 + expire : null,
                fired: false,
                paused: false,
                expired: false,
                prev: undefined,
                _prev_target: undefined,
                triggered_at: null,
                last_fired_at: null,
            };
            if (editing !== null && editing !== undefined) {
                const target = this.localAlerts.find(
                    (item) => String(item.id) === String(editing));
                if (target) Object.assign(target, fields);
            } else {
                this.localAlertSeq = Math.max(
                    Number(this.localAlertSeq) || 0,
                    ...this.localAlerts.map((item) => Number(item.id) || 0),
                ) + 1;
                this.localAlerts.push({
                    id: this.localAlertSeq,
                    symbol: this.options.symbol,
                    ...fields,
                });
            }
            dialog.setItems(this.localAlerts as never);
            this._renderAlertLines();
            this._saveLocalAlerts();
            this.sideRail?.setAlerts?.(this.localAlerts as never,
                this.localAlertLog as never);
            this.toast(editing !== null && editing !== undefined
                ? '预警已修改' : '预警已创建');
        };
        dialog.onDeleteCallback = (id: unknown) => {
            this.localAlerts = this.localAlerts.filter(
                (item) => item.id !== id);
            dialog.setItems(this.localAlerts as never);
            this._renderAlertLines();
            this._saveLocalAlerts();
        };
    }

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

    /** 持仓线 / 挂单线 / 预警线的统一操作（图内标签「⋯」与对象表共用 ✓） */
    private _lineAction(kind: string, action: string,
                        item: Record<string, any>): void {
        const cell = Math.max(0, Number(item?.cell) || 0);
        if (kind === 'alert_line') {
            const raw = (item?.raw && typeof item.raw === 'object')
                ? item.raw : item;
            const id = raw?.id ?? item?.id;
            if (action === 'delete') {
                this.localAlerts = this.localAlerts.filter(
                    (alert) => alert.id !== id);
                this.alertDialog?.setItems?.(this.localAlerts as never);
                this._renderAlertLines();
                this._saveLocalAlerts();
            } else if (action === 'edit') {
                this._openAlertDialog();
                this.editingAlertId = id;
                this.alertDialog?.setItems?.(this.localAlerts as never);
                this.alertDialog?.setAlert?.(raw as never);
                this.alertDialog?.setEditing?.(true);
            }
            return;
        }
        if (kind === 'order_line') {
            const raw = (item?.raw && typeof item.raw === 'object')
                ? item.raw : item;
            const symbol = String(item?.symbol || raw?.symbol
                || this.cellSymbols[cell] || this.tradeSymbol
                || this.localName || this.options.symbol || '');
            const orderId = String(item?.id ?? raw?.id ?? '');
            if (action === 'cancel') {
                this.options.onCommand?.('local_account_action', {
                    action: 'cancel', symbol, order_id: orderId,
                });
            } else if (action === 'modify') {
                const side = String(raw?.side || '买');
                const offset = String(raw?.offset || '开');
                openOrderModifyDialog({
                    symbol,
                    sideLabel: `${side}${offset}`,
                    volume: Number(raw?.qty) || 1,
                    price: Number(raw?.price) || null,
                    decimals: this.localDecimals,
                    step: this.localPriceTick
                        || Math.pow(10, -this.localDecimals),
                    direction: side === '卖' ? 'sell' : 'buy',
                    showDirection: true,
                    onSave: (volume, price, direction) => {
                        this.options.onCommand?.('local_order_modify', {
                            symbol, order_id: orderId, volume, price,
                            side: String(direction || (side === '卖'
                                ? 'sell' : 'buy')),
                            close: offset.startsWith('平'),
                            label: '改单',
                        });
                    },
                });
            }
            return;
        }
        if (kind === 'position_line' && action === 'close') {
            const symbol = String(item?.symbol || this.cellSymbols[cell]
                || this.tradeSymbol || this.localName
                || this.options.symbol || '');
            const side = String(item?.side || '多');
            const volume = Math.max(0,
                Math.round(Number(item?.volume) || 0));
            this.options.onCommand?.('local_account_action', {
                action: 'close', symbol, volume, side, table: 'positions',
            });
        }
    }

    /** 请求当前 CSV 已保存的本地预警（后端推 `local_alerts` ✓） */
    private _requestLocalAlerts(name = this.localName): void {
        const symbol = String(name || this.options.symbol || '');
        if (!symbol) return;
        this.options.onCommand?.('local_alerts', {symbol});
    }

    /** 保存当前 CSV 的本地预警（和实时预警分开 ✓） */
    private _saveLocalAlerts(): void {
        const symbol = String(this.localName || this.options.symbol || '');
        if (!symbol) return;
        this.options.onCommand?.('local_alerts_save', {
            symbol, items: this.localAlerts,
        });
    }

    /** 后端按 CSV 推来的本地预警 ✓ */
    setLocalAlerts(symbol: string,
                   items: Array<Record<string, unknown>>): void {
        const name = String(symbol || '');
        if (!name) return;
        if (name !== this.localName && !this.cellSymbols.includes(name)) return;
        this.localAlerts = Array.isArray(items) ? items : [];
        this.alertDialog?.setItems(this.localAlerts as never);
        this.sideRail?.setAlerts?.(this.localAlerts as never,
            this.localAlertLog as never);
        this._renderAlertLines();
    }

    // ------------------------------------------------------------ data
    /** Full replace (`replace=true`) or append/update the last bar. */
    /**
     * 把最后几根 **update** 进各个序列（增量，不重建 ✓）
     *
     * 返回 `false` = 没法增量（格子数不对 / 序列不支持 / 需要补历史），
     * 调用方退回全量 `setData`。
     */
    /**
     * 允许压缩吗：设置开着 **且** 图形类型走主序列（蜡烛 / 空心 / 折线 / 面积…）
     *
     * 美国线 / 柱状 / 砖形图 / renko / kagi / pnf 由 `_setSeriesData` 另画（`typedSeries`），
     * 那边的时间还没接映射 → 这些类型先不压，免得 K 线和指标线错位 ✗
     */
    /** 整表换数据后补回各格指标线（用最近一份 `local_indicator` payload ✓） */
    private _reapplyIndicatorPayloads(): void {
        const cached = this._lastIndicatorPayloads || [];
        for (let cell = 0; cell < cached.length; cell += 1) {
            const payload = cached[cell];
            if (!payload) continue;
            try {
                this.setCellLocalIndicators(cell, payload);
            } catch { /* ignore */ }
        }
    }

    private _gapAllowed(): boolean {
        if (!this.compressGaps) return false;
        try {
            // 砖形图系（投影时间）先不压；美国线 / 柱状 / 平均 K / 成交量蜡烛等
            // 和蜡烛走同一套时间 → 一起压 ✓
            return !isBrickChartKind(String(this.chartType || ''));
        } catch {
            return true;
        }
    }

    /** 这一格的时间轴（没压缩 → null，一切照旧 ✓） */
    private _gapAxis(cell: number): ChartTimeAxis | null {
        const axis = this.cellTimeAxes[cell] || null;
        return axis && axis.compressed ? axis : null;
    }

    /** 真实时间 → 画布时间（没压缩 → 原样）✓ */
    _toChartTime(cell: number, time: number): number {
        const axis = this._gapAxis(cell);
        return axis ? axis.toVirtual(Number(time)) : Number(time);
    }

    /** 画布时间 → **真实**时间（落盘 / 显示一律用真实的 ✓） */
    _toRealTime(cell: number, time: number): number {
        const axis = this._gapAxis(cell);
        return axis ? axis.toReal(Number(time)) : Number(time);
    }

    /** 按当前 K 线重建某一格的时间轴 ✓ */
    private _refreshTimeAxis(cell: number): void {
        // ★ 指标图层和 K 线用**同一个**开关（关掉压缩 / 砖形图 → 两边都不压 ✓）
        try {
            (this.layers[cell] as unknown as {
                setCompressGaps?: (on: boolean) => void;
            })?.setCompressGaps?.(this._gapAllowed());
        } catch { /* ignore */ }
        if (!this._gapAllowed()) {
            this.cellTimeAxes[cell] = null;
            this._syncChartTimeMap(cell);
            try { this._syncCompareChartTimes(cell); } catch { /* ignore */ }
            return;
        }
        const bars = this.cellBars[cell] || [];
        const axis = buildTimeAxis(bars.map((bar) => Number(bar.time)));
        // 条数不一致（有重复 / 非递增）→ 不压，宁可画出空档也别错位 ✓
        this.cellTimeAxes[cell] = (axis.compressed
            && axis.count === bars.length) ? axis : null;
        this._syncChartTimeMap(cell);
        // ★ 时间轴 / K 线变了 → 比较商品也要按新画布时间重写 ✓
        try { this._syncCompareChartTimes(cell); } catch { /* ignore */ }
    }

    /**
     * ★ 画线 / 标记：真实 ↔ 画布 **时间映射**（按 chart 注册 ✓）
     *
     * 落盘一律真实时间；压缩后 time scale 用的是画布时间 → 画线定位 / 拖动
     * 都要先换一次，否则 `timeToCoordinate(真实时间)` 找不到 → 画线挤到一起 ✗
     */
    private _syncChartTimeMap(cell: number): void {
        const axis = this._gapAxis(cell);
        // ★ 自绘层（VP 成交量分布）也要同一套映射 ✓
        try {
            this.vpOverlays[cell]?.setTimeMap(axis
                ? (time: number) => axis.toVirtual(Number(time))
                : null);
        } catch { /* ignore */ }
        try {
            setChartTimeMap(
                (this.cells[cell] as unknown as { chart?: unknown })?.chart,
                axis ? {
                    toChart: (time: number) => axis.toVirtual(time),
                    toReal: (time: number) => axis.toReal(time),
                } : null);
        } catch { /* ignore */ }
    }

    /**
     * 开关：值**真的变了**才重建时间轴并重画 ✓
     *
     * ★ 只重画 K 线 / 成交量（`_applyCellBars`），**不走** `setBars(..., true)`：
     *   整表 replace 会跑 `pruneForeignLines()` → 指标线被清掉（用户 2026-12-26：
     *   切页后"指标全没了、副图和标签还在"✗）
     */
    setCompressGaps(on: boolean): void {
        const next = !!on;
        if (next === this.compressGaps) return;      // 幂等：没变不重画 ✓
        this.compressGaps = next;
        try {
            window.localStorage?.setItem(
                'minibt.desk.chart.compressGaps', next ? '1' : '0');
        } catch { /* ignore */ }
        const cells = this.cells ? this.cells.length : 1;
        for (let index = 0; index < Math.max(1, cells); index += 1) {
            this._refreshTimeAxis(index);
            try {
                this._applyCellBars(index);
            } catch { /* ignore */ }
        }
    }

    /** 现在压不压（设置页 / 测试用 ✓） */
    compressGapsOn(): boolean {
        return this.compressGaps;
    }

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
            // ★ 时间轴压缩：增量 update 的时间也要用**画布时间**（否则对不上 ✓）
            this._refreshTimeAxis(index);
            const axis = this._gapAxis(index);
            const first = Math.max(0, cellData.length - rows.length);
            try {
                rows.forEach((bar, k) => {
                    const when = axis ? axis.virtualAt(first + k)
                        : Number(bar.time);
                    series.update(toCandle(bar, when) as never);
                    volume?.update?.(toVolume(bar, when) as never);
                });
            } catch {
                return false;      // LWC 报错（时间倒序等）→ 全量兜底 ✓
            }
        }
        return true;
    }

    setBars(bars: ChartBar[], replace = false): void {
        if (this.replaying) return;       // 回放中：忽略实时推送 ✓
        if (bars && bars.length) this._chartDataArrived?.(bars.length);
        // ★ 实时推送按**时间合并**（同一根替换、新的追加）——
        //   以前直接 `concat` 会出现重复时间戳，LWC 的 `setData` 要求时间严格递增，
        //   一重复就抛错 → 图表从此不再更新（用户实测 ✗）
        const before = this.bars.length;
        this.bars = replace ? bars.slice() : mergeBars(this.bars, bars);
        this.cellBars[0] = this.bars;
        this._refreshTimeAxis(0);       // 轴要跟着 bars 走（增量 update 用它 ✓）
        const lastClose = Number(
            (this.bars[this.bars.length - 1] || {}).close) || 0;
        if (lastClose > 0) this._setLocalTicketPrice(0, lastClose);
        this.vpOverlays[0]?.setBars(this.bars as never);
        try {
            (this.layers[0] as unknown as {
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
                this._updateLegend(this.bars[this.bars.length - 1]);
                return;
            }
        }
        void before;
        for (let index = 0; index < this.cells.length; index += 1) {
            const handler = this.cells[index];
            const cellData = this.cellBars[index] || [];
            const source = cellData.length ? cellData : this.bars;
            // 单格 / 多格统一：超长历史只先渲染尾部预览，拖到左端再补全 ✓
            const start = source.length > LOCAL_PREVIEW_BARS
                ? source.length - LOCAL_PREVIEW_BARS : 0;
            if (cellData.length) {
                this.cellSeriesStart[index] = start;
                this._markPreviewReady(index, start);
            }
            const shown = start > 0 ? source.slice(start) : source;
            // ★ 时间轴压缩（去休市缺口）：轴按**整段** source 建 → shown 的第 i 根
            //   取 `virtualAt(start + i)`，这样整段 / 预览 / 增量 update 都是同一套 ✓
            const gapAxis = this._gapAllowed()
                ? buildTimeAxis(source.map((bar) => Number(bar.time)))
                : null;
            const useAxis = !!(gapAxis && gapAxis.compressed
                && gapAxis.count === source.length);
            this.cellTimeAxes[index] = useAxis ? gapAxis : null;
            const whenAt = (i: number, bar: ChartBar): number => (
                useAxis ? (gapAxis as ChartTimeAxis).virtualAt(start + i)
                    : Number(bar.time));
            const cellCandles = shown.map((bar, i) => ({
                time: whenAt(i, bar) as never,
                open: bar.open, high: bar.high, low: bar.low, close: bar.close,
            }));
            const cellVolumes = shown.map((bar, i) => ({
                time: whenAt(i, bar) as never, value: bar.volume ?? 0,
                color: bar.close >= bar.open
                    ? 'rgba(239,83,80,0.5)' : 'rgba(38,166,154,0.5)',
            }));
            const eachSeries = handler.series as unknown as {
                setData: Function };
            const eachExtra = handler as unknown as {
                volumeSeries?: { setData: Function };
                ensureVolumeSeries?: () => { setData: Function } | undefined;
            };
            const eachVolume = eachExtra.ensureVolumeSeries?.()
                || eachExtra.volumeSeries;
            eachSeries.setData(cellCandles as never);
            eachVolume?.setData(cellVolumes as never);
        }
        this._setSeriesData();
        this._updateLegend(this.bars[this.bars.length - 1]);
        // ★ v1.3.7-111：新数据到了 → 复查所有线（换 CSV 的残留在这里兜住 ✓）
        this.pruneForeignLines();
        // ★ 整表 replace 之后指标线可能被 prune 掉 / 没重画 → 用最近一份 payload 复原 ✓
        if (replace) this._reapplyIndicatorPayloads();
        this._placePositionBadge();
        // ★ 新 K 线到位 → 顺手要一次技术分析信号（10s 节流 ✓）
        this.requestTaSignal();
        // ★ 全量窗口到了 → 画线按时间重新对齐（重开同一份数据时起点才准 ✓）
        if (replace) this._repositionDrawings();
        // ★ 布局 / 工作区恢复了「可视根数」→ 第 1 格数据到了就应用一次 ✓
        if (replace) this._applyPendingVisibleBars(0);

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
                    local: true,
                    symbol: this.symbolForCell(this.activeCell),
                    cell: this.activeCell,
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
            // ★ 位置记忆（section / 筛选 / 指标 / 滚动）—— 与实时图表共用 ✓
            bindPickerState(this.indicatorPicker);
        }
        this.indicatorPicker.setGroups((payload.groups || []) as never);
        this.indicatorPicker.setItems((payload.items || []) as never);
        this.indicatorPicker.setInfo(Number(payload.total || 0),
                                     String(payload.error || ''));
        this.indicatorPicker.setFavorites((payload.favorites || []) as never);
        // 有收藏看收藏；没有收藏停在「全部指标」（「常用」组已删除 ✓）
        const favorites = (payload.favorites || []) as unknown[];
        const known = new Set<string>();
        for (const group of (payload.groups || []) as Array<{
            sections?: Array<{ key?: string }> }>) {
            for (const section of group.sections || []) {
                if (section?.key) known.add(String(section.key));
            }
        }
        // ★ 顺序：section → 顶部筛选 →（上次停留的指标 / 滚动位置）✓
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
                    symbol: this.symbolForCell(this.activeCell), name,
                    local: true, cell: this.activeCell,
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

    /** 应用模板（可带参数覆盖 ✓） */
    applyTemplate(key: string, params?: Record<string, Record<string, unknown>>): void {
        this.options.onCommand?.('apply_template', {
            symbol: this.symbolForCell(this.activeCell), key,
            params: params || {}, local: true, cell: this.activeCell,
        });
    }

    /** 右键「保存当前指标模板」= 工具栏「保存当前指标为模板」✓ */
    saveCurrentTemplate(): void {
        const cell = this.activeCell;
        const symbol = this.symbolForCell(cell) || this.options.symbol;
        if (!symbol) {
            this.toast('先选择本地数据，再保存指标模板');
            return;
        }
        const fallback = `${symbol} `
            + new Date().toLocaleString('zh-CN', { hour12: false })
                .slice(0, 16);
        const name = window.prompt(ct('模板名称'), fallback);
        if (name === null) return;              // 取消 ✓
        this.options.onCommand?.('save_template', {
            symbol, cell, name: String(name || '').trim(),
            local: true, page: this.options.pageId || '',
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

    get type(): string {
        return this.chartType;
    }

    /** 当前合约（切合约后也会变 ✓） */
    get symbol(): string {
        return this.options.symbol;
    }

    /** 当前加载的本地数据名（App 用来把补丁路由到对应 tab ✓） */
    get localDataName(): string {
        return this._activeLocalName();
    }

    /** 本页的页签 id（补丁路由 / 页签标签 / 复制页面 ✓） */
    get pageId(): string {
        return this.options.pageId || '';
    }

    /** 当前布局规格（复制页面时照搬 ✓） */
    get layoutSpec(): DeskLayoutSpec {
        return this.spec;
    }

    /** 所有格当前的数据名（多开本地图表时按 CSV 名路由补丁 / 同步给后端 ✓） */
    get cellNames(): string[] {
        return this.cellSymbols.slice();
    }

    /** 工具栏「模板 → 我的模板」的列表（右键「我的模板」直接用 ✓） */
    private templateRows: Array<Record<string, unknown>> = [];

    /** 策略需要的最少格数（布局菜单：比它小的布局禁用 ✓） */
    private strategyCells = 0;

    /** 当前页面的策略名（`删除` 菜单里只显示一条 ✓） */
    private strategyName = '';
    private strategyPath = '';

    /** 当前页面的**只读叠加**（可多个；`key` = 绝对路径|类名，删除用 ✓） */
    private overlayItems: Array<{ name: string; key: string }> = [];

    /** 当前格子（键盘精灵 / 商品搜索加载到它 ✓） */
    get activeCellIndex(): number {
        return this.activeCell;
    }

    /** 第 N 格当前数据名（多布局指标 / 下单必须用它） */
    symbolForCell(index = this.activeCell): string {
        return String(this.cellSymbols[index] || this.options.symbol
            || this.localName || '');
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

    /** 关闭键盘精灵，并清掉可能残留的遮罩 / 面板 ✓ */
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
                        text: value, limit: 24, local: true,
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

    /** 选中一行：本地数据 → 加载到当前格；指标 → 加到当前格 ✓ */
    pickSprite(item: SpriteItem): void {
        if (!item) return;
        // ★ 选中后立刻关掉精灵（合约 / 指标 / 策略都关；再做异步加载）✓
        this.closeSprite();
        if (item.kind === 'symbol') {
            // ★ A1：锁定格不接收 → 路由到最近活跃未锁格 ✓
            const cell = this.routeOpenCell(this.activeCell);
            if (cell < 0) {
                this.toast('当前布局所有格都已锁定，请先解锁');
                return;
            }
            this.focusCell(cell);
            this.loadLocal(String(item.symbol || item.key || ''), cell);
            return;
        }
        if (item.kind === 'strategy') {
            this.options.onToast?.(
                'warning', '策略不能画在图上（请用 Bt 运行）');
            return;
        }
        this.options.onAddIndicator?.(item.key, {});
    }

    /** 打开「商品搜索」（pylightcharts `SymbolSearch` ✓） */
    openSymbolSearch(): void {
        if (!this.symbolSearch) {
            // ★ 和 miniqt「商品代码搜索」一样：**全市场**（期货 / 股票 / 期权…）
            //   不再受报价页当前类型 / 交易所限制 ✓
            this.symbolSearch = new SymbolSearch({
                placeholder: '商品代码、名称（全市场：rb / 600000 / 00700 / AAPL）',
                markets: this.searchMarkets,
                market: this.searchMarket,
                remote: true,          // 合约太多 → 由后端搜 ✓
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
            this.symbolSearch.onPickCallback = (item: SearchItem) => {
                if (!item.symbol || item.symbol === this.options.symbol) return;
                // ★ 「指标和策略」页：在线取这个合约的 K 线替换当前页数据，
                //   指标随后自动重算（用户需求 6 ✓）
                if (this.options.preset === 'tv') {
                    this.options.onCommand?.('tv_live', {
                        page: this.options.pageId || '',
                        symbol: item.symbol, name: item.name || '',
                        cycle: this.cycle,
                    });
                    return;
                }
                // ★ 本地图表选中在线合约：静态取数（按本地收藏设置），不切实时图 ✓
                this._loadOnlineSymbol(item.symbol, item.name || '');
            };
        }
        this.symbolSearch.isFavoriteCallback = (item) =>
            isLocalFavorite(String(item.symbol || ''));
        this.symbolSearch.onFavoriteCallback = (item) => {
            const symbol = String(item.symbol || '');
            if (!symbol) return;
            const on = toggleLocalFavorite(symbol);
            this.toast(on
                ? `已收藏到本地收藏：${symbol}`
                : `已取消本地收藏：${symbol}`);
        };
        this.symbolSearch.setTheme(
            this._themeName());
        this.symbolSearch.setMarkets(this.searchMarkets, this.searchMarket);
        // ★ 打开搜索框不预填当前合约；空白 = 无搜索条件，显示当前类型合约 ✓
        this.symbolSearch.open('');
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
        this.symbolSearch?.setResults(items as never);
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

    /** 切换合约（后端 `switch_symbol` 补丁 → 这里只改标题 ✓） */
    setSymbol(symbol: string, name = ''): void {
        this.options.symbol = symbol;
        this.options.name = name;
        if (this.symbolButton) {
            this.symbolButton.textContent = `${symbol} 🔍`;
            if (name) {
                const span = document.createElement('span');
                span.className = 'desk-muted';
                span.textContent = ` ${name}`;
                this.symbolButton.appendChild(span);
            }
        }
        this.book.setSymbol(symbol);
        this.sideRail?.setCurrent?.(symbol, name);
        this._syncAdjustmentAvailability?.();
        this._refreshWatermarks();
    }

    // ------------------------------------------------------------ 本地数据
    /** 后端 `{type:'local_data'}`：可选数据列表 + 已添加文件夹 ✓ */
    setLocalData(items: Array<Record<string, unknown>>,
                 folders: string[] = [],
                 tdx: Record<string, unknown> = {}): void {
        this.localDataItems = items || [];
        this.localFolders = folders || [];
        this.localTdx = (tdx || {}) as Record<string, unknown>;
        this.localTdxLoaded = 0;
    }

    /** 通达信（后端只给数量，代码在搜索时**分页**取 ✓） */
    get tdxInfo(): Record<string, unknown> {
        return this.localTdx || {};
    }

    /** 后端 `{type:'local_tdx'}`：分页结果（第一页 / 追加）✓ */
    setTdxList(payload: Record<string, unknown>): void {
        // ★ 不在通达信分页（或面板已关）→ **丢掉**这批结果：
        //   以前无条件 `setItems()` → 本地 CSV 分页被通达信代码覆盖 ✗
        //   （用户 2026-11-22：刚打开搜索框就显示通达信代码）
        if (!this._tdxMode() || !this.symbolSearch) return;
        const items = (payload.items || []) as Array<Record<string, unknown>>;
        const offset = Number(payload.offset || 0);
        const rows = items.map((row) => ({
            symbol: String(row.key || row.symbol || ''),
            name: String(row.label || row.code || ''),
            exchange: String(row.market || ''),
            type: 'TDX',
            type_label: '通达信',
            market: String(row.period || ''),
        }));
        if (offset <= 0) this.symbolSearch?.setItems(rows as never);
        else this.symbolSearch?.appendItems(rows as never);
        this.localTdxLoaded = offset + rows.length;
        this.localTdxHasMore = !!payload.has_more;
        const total = Number(payload.total || 0);
        this.symbolSearch?.setHint(
            `通达信：已加载 ${this.localTdxLoaded} / ${total} 个`
            + (this.localTdxHasMore ? '（往下滑动加载更多）' : '')
            + ' · Enter 加载 · Esc 关闭');
    }

    /** 已添加的数据文件夹（数据菜单 / 调试用 ✓） */
    get dataFolders(): string[] {
        return this.localFolders.slice();
    }

    /** 通达信数据根（设置里的 `tdx_root` / 文件夹里识别出来的 ✓） */
    get tdxRoots(): string[] {
        return ((this.localTdx?.roots || []) as string[]).slice();
    }

    /** 当前是否在"通达信"分页模式（市场 chip 以 `tdx-` 开头） */
    private _tdxMode(): boolean {
        return String(this.localTdxPeriod || '').length > 0;
    }

    /** CSV 列表前端过滤（通达信模式不动它 ✓） */
    private _filterLocalCsv(text: string): void {
        const needle = String(text || '').trim().toLowerCase();
        const excluded = this._compareExcludedSymbols();
        const rows = this.localDataItems
            .filter((row) => !excluded.has(String(row.name || '')))
            .filter((row) => !needle
                || String(row.name || '').toLowerCase().includes(needle)
                || String(row.source || '').toLowerCase().includes(needle))
            .map((row) => ({
                symbol: String(row.name || ''),
                name: [String(row.source || ''),
                       Number(row.rows) ? `${Number(row.rows)} 根`
                           : String(row.size_text || '')]
                    .filter(Boolean).join(' · '),
                exchange: String(row.source || ''),
                type: 'CSV',
                type_label: 'CSV',
                market: String(row.source || ''),
            }));
        this.symbolSearch?.setItems(rows as never);
        this.symbolSearch?.setHint(
            `共 ${rows.length} 个本地 CSV · ↑↓ 选择 · Enter 加载 · Esc 关闭`);
    }

    /** 后端 `tv_pinned`：策略写死的合约 → 禁止换数据 ✓ */
    setTvPinned(pinned: string[] = []): void {
        this.tvPinned = (pinned || []).map((item) => String(item))
            .filter(Boolean);
        if (this.symbolButton) {
            this.symbolButton.title = this.tvPinned.length
                ? `该策略已固定合约（${this.tvPinned.join('、')}），不能切换数据`
                : '选择本地数据（CSV；可添加文件夹）';
        }
    }

    /** ⊕ 比较商品（本地 CSV）✓ */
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
        this.openLocalDataSearch();
    }


    private _compareExcludedSymbols(): Set<string> {
        const out = new Set<string>();
        if (!this.comparePicking) return out;
        const cell = Math.max(0, Math.min(
            this.comparePickCell, Math.max(0, this.cells.length - 1)));
        const main = this._compareMainSymbol(cell);
        if (main) out.add(main);
        if (this.comparePicking === 'switch') {
            const current = String(this.compareInfo[cell]?.symbol || '');
            if (current) out.add(current);
        }
        return out;
    }

    private _chooseCompareMode(name: string, switching = false): void {
        const cell = Math.max(0, Math.min(this.comparePickCell,
                                         Math.max(0, this.cells.length - 1)));
        const info = this.compareInfo[cell];
        const currentCompare = switching ? String(info?.symbol || '') : '';
        const reason = compareSymbolBlockReason(
            name, this._compareMainSymbol(cell), currentCompare, switching);
        if (reason) {
            this.toast(reason);
            return;
        }
        // ★ 选完本地商品默认直接叠加「新价格坐标」；切换时保留当前模式 ✓
        const mode = switching && info
            ? String(info.mode || 'price') : 'price';
        this._requestCompare(name, mode, cell);
    }

    private _beginCompareSwitch(cell: number): void {
        this.comparePickCell = cell;
        this.comparePicking = 'switch';
        this.openLocalDataSearch();
    }



    private _requestCompare(symbol: string, mode: string,
                            cell = this.activeCell): void {
        this.options.onCommand?.('compare_load', {
            symbol, mode, cell, page: this.options.pageId || '',
            main_symbol: this._compareMainSymbol(cell),
            cycle: this.cycleOfCell(cell), local: true,
        });
    }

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



    /** 左键「数据名 🔍」→ 本地数据搜索（可搜索 / 添加文件夹 ✓） */
    openLocalDataSearch(): void {
        if (!this.symbolSearch) {
            this.symbolSearch = new SymbolSearch({
                placeholder: '搜索本地数据（CSV 名称 / 通达信代码）…',
                remote: true,
                addLabel: '＋ 数据文件夹',
                theme: this._themeName(),
            });
            // 远程模式：CSV 前端自己过滤；通达信走后端分页 ✓
            this.symbolSearch.onQueryCallback = (text: string) => {
                if (!this._tdxMode()) {
                    this._filterLocalCsv(text);
                    return;
                }
                this.localTdxLoaded = 0;
                this.options.onCommand?.('local_tdx_list', {
                    text, period: this.localTdxPeriod, offset: 0, limit: 50,
                });
            };
            this.symbolSearch.onMoreCallback = () => {
                if (!this._tdxMode() || !this.localTdxHasMore) return;
                this.options.onCommand?.('local_tdx_list', {
                    text: (this.symbolSearch as unknown as {
                        input?: HTMLInputElement }).input?.value || '',
                    period: this.localTdxPeriod,
                    offset: this.localTdxLoaded,
                    limit: 50,
                });
            };
            this.symbolSearch.onMarketCallback = (market: string) => {
                if (!market.startsWith('tdx-')) {
                    this.localTdxPeriod = '';
                    this._filterLocalCsv(
                        (this.symbolSearch as unknown as {
                            input?: HTMLInputElement }).input?.value || '');
                    return;
                }
                this.localTdxPeriod = market.slice(4) || 'day';
                this.localTdxLoaded = 0;
                this.options.onCommand?.('local_tdx_list', {
                    text: (this.symbolSearch as unknown as {
                        input?: HTMLInputElement }).input?.value || '',
                    period: this.localTdxPeriod, offset: 0, limit: 50,
                });
            };
            this.symbolSearch.onCloseCallback = () => {
                if (this.comparePicking) this.comparePicking = '';
                this._pickingTrade = false;
            };
            this.symbolSearch.onPickCallback = (item) => {
                const name = String(item.symbol || '');
                if (!name) return;
                if (this.comparePicking) {
                    const switching = this.comparePicking === 'switch';
                    this.comparePicking = '';
                    this._chooseCompareMode(name, switching);
                    return;
                }
                // ★ 交易面板的 🔍 → 只换**交易标的**（图表不动 ✓）
                if (this._pickingTrade) {
                    this._pickingTrade = false;
                    if (this.tradeLocked) return;
                    this.tradeSymbol = name;
                    this.localTicket?.setSymbol(name);
                    this.localTicket?.setInfo(`交易标的 → ${name}`);
                    return;
                }
                this.loadLocal(name);
            };
            this.symbolSearch.onAddCallback = () => this._addLocalFolder();
        }
        // ★ 本地图表商品搜索（本地数据 / 在线合约）：悬停行出现收藏按钮 ✓
        this.symbolSearch.isFavoriteCallback = (item) =>
            isLocalFavorite(String(item.symbol || ''));
        this.symbolSearch.onFavoriteCallback = (item) => {
            const symbol = String(item.symbol || '');
            if (!symbol) return;
            const on = toggleLocalFavorite(symbol);
            this.toast(on
                ? `已收藏到本地收藏：${symbol}`
                : `已取消本地收藏：${symbol}`);
        };
        this.symbolSearch.setTheme(
            this._themeName());
        this.symbolSearch.setPlaceholder(
            this.comparePicking === 'switch'
                ? '切换比较商品（不能选择当前数据或当前比较商品）'
                : this.comparePicking === 'add'
                    ? '添加比较商品（不能选择当前数据自身）'
                    : '搜索本地数据（CSV 名称 / 通达信代码）…');
        // ★ 用户 2026-11-22：**打开时默认「本地 CSV」**（只显示 CSV 数据）
        //   以前沿用上一次的通达信分页 + 后端推的 tdx 列表 → 一打开就是
        //   `tdx:bj...` 的通达信代码，来回切一次才恢复 ✗
        this.localTdxPeriod = '';
        this.localTdxLoaded = 0;
        const candidates = this.localDataItems.map((row) => ({
            symbol: String(row.name || ''),
            name: [String(row.source || ''),
                   Number(row.rows) ? `${Number(row.rows)} 根`
                       : String(row.size_text || '')]
                .filter(Boolean).join(' · '),
            exchange: String(row.source || ''),
            type: 'CSV',
            type_label: 'CSV',
            market: String(row.source || ''),
        }));
        const excluded = this._compareExcludedSymbols();
        this.symbolSearch.setItems((excluded.size
            ? filterCompareCandidates(candidates,
                this._compareMainSymbol(this.comparePickCell),
                String(this.compareInfo[this.comparePickCell]?.symbol || ''),
                this.comparePicking === 'switch')
            : candidates) as never);
        const periods = ((this.localTdx?.periods || []) as
            Array<Record<string, unknown>>);
        const markets = [{ key: '', label: '本地 CSV' }];
        for (const item of periods) {
            const key = String(item.key || '');
            const count = Number(item.count || 0);
            markets.push({ key: `tdx-${key}`,
                label: `通达信${String(item.label || key)}${count
                    ? `（${count}）` : ''}` });
        }
        this.symbolSearch.setMarkets(markets as never, '');
        this.symbolSearch.setMarket('');        // 显式选中「本地 CSV」✓
        this.symbolSearch.setHint(
            `共 ${this.localDataItems.length} 个本地 CSV`
            + (this.tdxRoots.length ? ' · 切换到通达信分页浏览' : '')
            + ' · ↑↓ 选择 · Enter 加载 · Esc 关闭');
        this.symbolSearch.open();
    }

    /**
     * 添加数据文件夹（左键搜索面板 / 右键菜单共用 ✓）
     *
     * ★ 直接弹**系统**文件夹选择框（后端 `choose_directory`：Qt 原生 /
     *   tkinter 兜底），用户不用手输路径（用户要求 ✓）
     */
    private _addLocalFolder(): void {
        this.options.onCommand?.('local_add_folder', {});
    }

    /** 顶栏「数据名 🔍」→ 内置 / 用户 / 文件夹 + 添加文件夹 ✓ */
    openLocalDataMenu(): void {
        const button = this.symbolButton;
        if (!button) return;
        const items: MenuItem[] = [];
        let source = '';
        for (const row of this.localDataItems) {
            const name = String(row.name || '');
            const kind = String(row.source || '');
            if (kind !== source) {
                source = kind;
                items.push({ label: kind || '数据', disabled: true,
                             separator: items.length > 0 });
            }
            const rows = Number(row.rows) || 0;
            const size = String(row.size_text || '');
            const detail = [rows ? `${rows} 根` : size, kind]
                .filter(Boolean).join(' · ');
            items.push({
                label: `${name}${detail ? `  （${detail}）` : ''}`,
                run: () => this.loadLocal(name),
            });
        }
        if (!this.localDataItems.length) {
            items.push({ label: '（还没有数据）', disabled: true });
        }
        items.push({
            label: '＋ 添加数据文件夹…', separator: true,
            run: () => this._addLocalFolder(),
        });
        items.push({
            label: '搜索在线合约…',
            run: () => this.openSymbolSearch(),
        });
        items.push({
            label: '刷新数据列表',
            run: () => this.options.onCommand?.('local_list', {}),
        });
        items.push({
            label: '重置本地模拟账户', separator: true,
            run: () => {
                if (window.confirm(ct('清空本地模拟账户的持仓 / 委托 / 成交？'))) {
                    this.options.onCommand?.('local_reset', {});
                }
            },
        });
        showMenuBelow(button, items);
    }

    /** 激活鼠标所在格：图例标题 / 右键菜单 / 指标命令都跟着它 ✓ */
    private _activateCell(index: number): void {
        if (index < 0 || index >= this.cells.length) return;
        this.activeCell = index;
        this._touchCellRecency?.(index);
        // 右键菜单里的“关闭图表 / 指标 / 截图”使用 handler，必须同步切格
        this.handler = this.cells[index] || this.handler;
        this.options.symbol = this.symbolForCell(index);
        this._syncSymbolButton();
        this._syncActiveLocalPrice();
        this.sideRail?.setCurrent?.(
            this.symbolForCell(index), this.symbolForCell(index));
        this.sideRail?.refreshObjectsIfOpen?.();
        this._syncAdjustmentAvailability?.();
        this.bottomBar?.setPriceMode?.(
            this._cellSnapshot(index).extra.axes.mode);
        this.bottomBar?.setTimezone?.(
            this._cellSnapshot(index).timezone);
        this.bottomBar?.setActiveCycle?.(this.cycleOfCell(index));
        this._syncLocalCycleAvailability?.();
        this._syncChartFavoritesToolbar?.();
        this.options.onCommand?.('local_active', {
            cell: index,
            symbol: this.symbolForCell(index),
            name: this.symbolForCell(index),
        });
        if (this.toolBoxOn) this._applyToolBoxMode();
    }

    /** 当前鼠标最后点击的格子里的数据名 ✓ */
    private _activeLocalName(): string {
        return this.cellSymbols[this.activeCell] || this.localName;
    }

    private _syncSymbolButton(): void {
        if (!this.symbolButton) return;
        const name = this._activeLocalName() || '选择本地数据';
        this.symbolButton.textContent = `${name} 🔍`;
    }

    /** 切到别的格子后，交易价格跟着那一格的最新收盘价 ✓ */
    private _syncActiveLocalPrice(): void {
        const bars = this.cellBars[this.activeCell] || [];
        const last = bars[bars.length - 1];
        if (last) this._syncLocalPrice(Number(last.close) || 0);
    }

    /** 本地收藏 / 自选里的在线合约 → 按设置静态取 K 线（不实时更新）✓ */
    _loadOnlineSymbol(symbol: string, name = '', cell = this.activeCell): void {
        const target = String(symbol || '').trim();
        if (!target) return;
        // ★ A1：目标格锁定 / 全锁 → 路由到最近活跃未锁格 ✓
        const index = this.routeOpenCell(Number(cell) || 0);
        if (index < 0) {
            this.toast('当前布局所有格都已锁定，请先解锁');
            return;
        }
        if (index !== this.activeCell) this.focusCell(index);
        const prefs = localFavoriteSettings();
        this.pendingLocalLoad = target;
        this.pendingLocalLoadAt = Date.now();
        this.options.onCommand?.('local_load_symbol', {
            symbol: target,
            name: name || '',
            cell: index,
            page: this.options.pageId || '',
            cycle: prefs.cycle,
            length: prefs.length,
        });
        this.toast(`正在加载静态数据：${target}`
            + `（${prefs.cycle}秒 × ${prefs.length} 根）`);
    }

    /** 选中一条本地数据 → 后端读 CSV 后回 `{type:'local_kline'}` ✓ */
    loadLocal(name: string, cell?: number): void {
        if (!name) return;
        // ★ A1：锁定格不接收加载 → 路由到最近活跃未锁格 ✓
        const index = this.routeOpenCell(
            cell === undefined ? this.activeCell : cell);
        if (index < 0) {
            this.toast('当前布局所有格都已锁定，请先解锁');
            return;
        }
        if (index !== this.activeCell) this.focusCell(index);
        const now = Date.now();
        if (this.pendingLocalLoad === name
                && now - this.pendingLocalLoadAt < 10000) return;
        this.pendingLocalLoad = name;
        this.pendingLocalLoadAt = now;
        // ★ 带上 `page`：后端回补丁时带上它，App 才能把 K 线 / 指标发到
        //   **这一页**（多开本地图表时按 CSV 名找不到——这页还没加载过它 ✗）
        // ★ 同一页换数据集（CSV → CSV）：走 `local_switch`（保留布局 / 指标，
        //   以前发 `switch_symbol` 会被当成实时行情 → 报「切换合约失败」✗）
        const current = String(this.cellSymbols[index] || '')
            || this._activeLocalName() || this.localName;
        if (current && current !== name) {
            this.options.onCommand?.('local_switch', {
                page: this.options.pageId || '',
                from: current,
                to: name,
                cell: index,
            });
            return;
        }
        this.options.onCommand?.('local_load', {
            name, cell: index,
            page: this.options.pageId || '',
        });
    }

    /** 后端 `{type:'local_kline'}`：静态 K 线（不参与实时更新 ✓） */
    setLocalBars(payload: {
        name?: string; symbol?: string; duration?: number;
        base_duration?: number; cycle_changed?: boolean;
        decimals?: number; price_tick?: number; bars?: ChartBar[];
        cell?: number; adjust?: string; adjust_available?: boolean;
        data_quality?: Record<string, unknown>;
        online?: boolean; static?: boolean;
        data_timezone?: string;
    }): void {
        const bars = payload.bars || [];
        if (!bars.length) return;
        // ★ 时间戳是 1970 年（占位行 / 行情源预热）→ 整份不可信，直接丢掉 ✓
        //   用户 2026-12-26：天勤占位表被当成 10000 根 K 线推来 → LWC 看它们
        //   时间全一样 → 图上只剩一根 K 线 + 一根成交量，时间轴 1970 ✗
        const lastStamp = Number(bars[bars.length - 1]?.time) || 0;
        if (lastStamp > 0 && lastStamp < 315532800) {
            this.toast('行情数据时间异常（1970 年 · 占位数据）→ 已忽略，请稍后重试');
            return;
        }
        if (payload.data_quality && typeof payload.data_quality === 'object') {
            try {
                this.setDataQuality?.(payload.data_quality,
                    String(payload.name || payload.symbol || ''));
            } catch { /* ignore */ }
        }
        const cycleChanged = payload.cycle_changed === true;
        this._chartDataArrived?.(bars.length);
        const rawCell = Math.max(0, Number(payload.cell) || 0);
        // ★ 布局补丁可能还没到（后端先推 K 线 / 事件顺序不同）→ 先把格子补出来，
        //   否则 `cell` 会被夹回 0、数据写进第一格 ✗（多周期 5 分钟那条）
        if (this.attached && !this._reapplyingKline
                && rawCell >= this.cells.length) {
            try {
                this.setLayoutSpec(layoutSpecForCount(rawCell + 1), false);
            } catch { /* 布局切换失败就按当前格数夹取 */ }
        }
        if (!this._reapplyingKline) {
            const key = String(payload.name || payload.symbol
                || `#${rawCell}`);
            this.localKlinePatches.set(
                key, payload as unknown as Record<string, unknown>);
        }
        if (this.replaying && !this._reapplyingKline) this.exitReplay();
        const cell = Math.max(0, Math.min(rawCell, this.cells.length - 1));
        if (this._layoutAwaitCells[cell]) {
            this._layoutAwaitCells[cell] = false;
            if (!this._layoutAwaitCells.some(Boolean)) {
                this._clearLayoutFallback();
            }
        }
        const name = String(payload.name || payload.symbol || '');
        if (this.pendingLocalLoad && this.pendingLocalLoad === name) {
            this.pendingLocalLoad = '';
        }
        const digits = Number(payload.decimals);
        // ⚠ `0` 是合法小数位（rb / PVC 都是 0 位）→ 不能用 `|| 2` ✗
        this.localDecimals = Number.isFinite(digits) ? Math.max(0, digits) : 2;
        // ★ 价格步进：CSV 自带 `price_tick` 就用它（股票默认 0.01 ✓），
        //   没有才按小数位推（1 位 → 0.1）✓
        const multiple = Number((payload as unknown as {
            volume_multiple?: number }).volume_multiple);
        if (Number.isFinite(multiple) && multiple > 0) {
            this.localVolumeMultiple = multiple;
            for (const cell of this.cells) {
                (cell as any)?.toolBox?.setContractMeta?.({
                    pointValue: multiple,
                    symbol: String(this.localName || this.options.symbol || ''),
                });
            }
        }
        const tick = Number(payload.price_tick);
        this.localPriceTick = (Number.isFinite(tick) && tick > 0)
            ? tick : Math.pow(10, -this.localDecimals);
        this.localTicket?.setStep(this.localPriceTick);
        // ★ 原始周期用于禁用低于它的周期按钮（后端重采样成功也会带回来 ✓）
        const rawBase = Number(payload.base_duration);
        const baseDuration = Number.isFinite(rawBase) && rawBase > 0
            ? rawBase : (Number(payload.duration) || 0);
        if (baseDuration > 0) this.localBaseCycles[cell] = baseDuration;
        const targetCycle = Number(payload.duration) || this.cycle || 60;
        // ★ 每格自己的周期（多布局：1 分钟 + 5 分钟）→ 回放"按时间切大周期"、
        //   画线键（`合约|周期`）都按格取 ✓（以前只改页面周期 → 两格混用 ✗）
        this.cellCycles[cell] = targetCycle;
        if (cell === this.activeCell || cell === 0) {
            this.cycle = targetCycle;
            this.cycleLabel.textContent = this._cycleText(targetCycle);
        }
        if (cell === this.activeCell) {
            this.bottomBar?.setActiveCycle?.(targetCycle);
        }
        this._syncLocalCycleAvailability?.();
        const previousName = String(this.cellSymbols[cell] || '');
        this.cellSymbols[cell] = name;
        // ★ 只保留**当前格子上还在用**的 local_kline 载荷（各带 10000 根 bars）✓
        //   以前每换一个合约就多留一份（~1MB JS 对象）常驻内存（用户 2026-12-26）
        if (!this._reapplyingKline && this.localKlinePatches.size > 1) {
            for (const key of [...this.localKlinePatches.keys()]) {
                if (key !== name && !this.cellSymbols.includes(key)) {
                    this.localKlinePatches.delete(key);
                }
            }
        }
        if (previousName && name && previousName !== name) {
            // ★ v1.3.7-111：换 CSV = 换标的 → 旧数据集的持仓 / 挂单 / 预警线
            //   必须全撤，否则价格轴被拉到旧价位（用户实测：图被压扁 ✗）
            this.clearAllLines();
        }
        this._updateLegendTitle(cell);
        // ★ 这一格换成别的 CSV / 周期 → 画线换一套 ✓
        this._refreshDrawings();
        this.cellBars[cell] = bars.slice();
        this.localBarsByCell[cell] = bars.slice();
        this.localCellOnline[cell] = payload.online === true;
        const baseTz = String(payload.data_timezone || '');
        this.localCellBase[cell] = baseTz
            || (payload.online === true ? '' : 'UTC');
        // ★ 先同步指标层的价格带：多格大历史会把渲染拆到下一帧，
        //   而 local_indicator 补丁可能先到 → 旧价格带会把新指标当作
        //   “不属于当前标的”过滤掉（切换合约后指标消失 ✗）✓
        try {
            (this.layers[cell] as unknown as {
                setBars?: (rows: ChartBar[]) => void;
            })?.setBars?.(bars);
        } catch { /* ignore */ }
        this.localAdjustAvailableByCell[cell] = payload.adjust_available === true;
        if (typeof payload.adjust === 'string'
                && ['none', 'qfq', 'hfq'].includes(payload.adjust)) {
            this.chartAdjust = payload.adjust;
        }
        this._syncAdjustmentAvailability?.();
        if (cell === 0) this.localBars = bars.slice();
        if (this.attached) this._syncMarkers(cell);
        if (cell === this.activeCell) {
            const changedName = this.localName !== name;
            this.localName = name;
            this.options.symbol = name;
            this.options.name = String(payload.symbol || '');
            // ★ 本地预警按 CSV 分开存：换数据后加载该 CSV 自己的预警 ✓
            if (changedName || !this.localAlerts.length) {
                this.localAlerts = [];
                this._requestLocalAlerts(name);
            }
        }
        this._syncSymbolButton();
        if (this.attached) {
            // ★ 若指标补丁比 K 线先到（多格/合帧时序）→ 刚才被合约校验拦下了；
            //   现在 cellSymbols 已切成新合约，把缓存的新指标补上 ✓
            const pendingInd = this.localIndicators[cell] as IndicatorPayload | null;
            if (previousName && previousName !== name && pendingInd
                    && String((pendingInd as unknown as { symbol?: string })
                        .symbol || '') === name
                    && (pendingInd.items || []).length) {
                try { this.setCellIndicators(cell, pendingInd); }
                catch { /* ignore */ }
            }
            // ★ 这一格**换数据集**了（CSV→CSV / 在线合约）→ 和换周期一样重来 ✓
            //   以前只有 cycleChanged 才重摆视口 → 新数据沿用旧数据集的可视范围
            //   （逻辑索引）→ 图只剩一根 / 被挤到一角（用户 2026-12-25 ✗）
            const nameChanged = !!previousName && !!name
                && previousName !== name;
            const refit = cycleChanged || nameChanged;
            const renderCell = (): void => {
                if (!this.attached || !this.cells[cell]) return;
                // ★ 周期切换 = 全量重采样结果直接加载（不截成 400 根预览）✓
                if (refit) {
                    this.cellSeriesStart[cell] = 0;
                    this.cellPreviewReady[cell] = true;
                    this._applyCellBars(cell, 0);
                } else {
                    // 单格 / 多格统一：首屏大历史先只渲染尾部预览，拖到左端再补全 ✓
                    const preview = shouldPreviewLocalBars(
                        bars.length, false);
                    this._applyCellBars(cell,
                        preview ? LOCAL_PREVIEW_BARS : 0);
                }
                // 图表类型 / 配色在布局建格与 setChartType 时已应用；这里每格再
                // 全页 _applyChartType 会把 9 个序列反复标脏 → 每帧重绘 9 张图 ✗
                this._updateLegend(bars[bars.length - 1], cell);
                try { this._syncPricePlusLast(cell); } catch { /* ignore */ }
                // ★ **只在第一次**给这一格摆视口：以前每收到一条 `local_kline`
                //   都 `_fitLocalRange(cell)` → 联动/手动拖开的窗口被拉回"贴右端"
                //   ✗（用户 2026-11-27：拖动上面的格，下面那格瞬间弹回右侧）
                // ★ 布局 / 工作区恢复了「可视根数」→ 用它；没有才用默认的 300 根 ✓
                if (refit) {
                    // ★ 换数据集 / 换周期：上一份数据的「待恢复可视根数」作废，
                    //   这一格重新摆一次视口（否则沿用旧范围 → 只看见一根 ✗）
                    if (nameChanged) this.cellVisibleBars[cell] = 0;
                    this.cellFitted[cell] = false;
                    if (!this._applyPendingVisibleBars(cell)) {
                        this.cellFitted[cell] = true;
                        this._fitLocalRange(cell);
                    } else {
                        this.cellFitted[cell] = true;
                    }
                    // ★ 周期转换 / 换数据后：按新 K 线重新自动缩放价格轴 ✓
                    this._refreshCellPriceScaleAfterCycle(cell);
                } else if (!this._applyPendingVisibleBars(cell)) {
                    if (!this.cellFitted[cell] || bars.length === 0) {
                        this.cellFitted[cell] = true;
                        this._fitLocalRange(cell);
                    }
                } else {
                    this.cellFitted[cell] = true;
                }
            };
            // ★ 单格首屏大 K 线也拆到下一帧渲染（先完成补丁 / 状态更新，
            //   再把 setData + 绘制放到下一帧，压启动 raf p99 ✓）
            // ★ 周期切换后全量数据同步写入（等待下一帧会被旧预览盖回）✓
            if (!refit && ((this.cells.length > 1 && bars.length > 1500)
                    || (bars.length > LOCAL_PREVIEW_BARS
                        && !this.cellPreviewReady[cell]))) {
                this._queueCellRender(cell, renderCell);
            } else {
                renderCell();
            }
        }
        // ★ 每格都写**自己**的收盘价（包含激活格；锁定交易标的时激活格也不能丢）✓
        const lastClose = Number(bars[bars.length - 1].close) || 0;
        if (lastClose > 0) this._setLocalTicketPrice(cell, lastClose);
        this.tickets[cell]?.setNet(this._cellLocalNet(cell));
        // ★ 未锁定 → 交易标的跟着**当前格**的数据走（不是加载哪个就切哪个）✓
        if (cell === this.activeCell && !this.tradeLocked) {
            this.tradeSymbol = name;
            this.localTicket?.setSymbol(name);
        }
        // 底部交易面板现价只跟**交易标的**那一格（锁定时别的 CSV 不能改它）✓
        const tradeName = String(this.tradeSymbol || this.localName
            || this._activeLocalName() || '');
        const cellName = this._cellLocalName(cell) || name;
        if (lastClose > 0 && (cellName === tradeName
                || (!tradeName && cell === this.activeCell))) {
            this._syncLocalPrice(lastClose);
            if (cell === this.activeCell) {
                this._checkLocalAlerts(this.localPrice);
            }
        }
        if (!this._reapplyingKline) this.toast(`已加载本地数据：${name}`);
    }

    /** 本地账户补丁 → 底部「交易账户」页（持仓/委托 + 右侧交易控件 ✓） */
    setLocalAccount(payload: Record<string, unknown>): void {
        // ★ 只有显式的 `active`（鼠标点格子）才切交易标的；
        //   回放 / 成交推来的普通账户补丁**不能**轮流改搜索框和价格框 ✗
        const named = String(payload.symbol || '');
        const active = payload.active === true;
        if (active && named && !this.tradeLocked) {
            this.tradeSymbol = named;
            this.localTicket?.setSymbol(named);
        }
        this.dock.setAccount(payload as never);
        const tables = (payload.tables || {}) as Record<string, {
            rows?: string[][] }>;
        // ★ 净仓 / 价格只算**交易面板当前标的**（多合约时不能把两个合约
        //   的手数加在一起，否则「平仓」会平错 ✗）
        const focus = this.tradeSymbol || named || this._activeLocalName();
        let net = 0;
        let long = 0;
        let short = 0;
        const netByName = new Map<string, number>();
        for (const row of tables.positions?.rows || []) {
            const code = String(row[0] || '');
            const qty = Math.max(0, Number(row[2]) || 0);
            const isShort = String(row[1]) === '空';
            const delta = isShort ? -qty : qty;
            if (code) netByName.set(code, (netByName.get(code) || 0) + delta);
            if (focus && code !== focus) continue;
            if (isShort) short += qty;
            else long += qty;
            net += delta;
        }
        this.localNet = net;
        this.localLong = long;
        this.localShort = short;
        // ★ 每格买卖盘用该格 CSV 自己的净仓（多布局不能都显示当前交易标的）✓
        for (let index = 0; index < this.cells.length; index += 1) {
            const name = this._cellLocalName(index);
            const value = netByName.get(name) || 0;
            this.cellLocalNets[index] = value;
            this.tickets[index]?.setNet(value);
        }
        // ★ 价格框只跟**当前交易标的**走（`named` 是这份账户补丁的合约）
        const owned = !!focus && (!named || named === focus);
        const last = Number(payload.last_price);
        if (owned && Number.isFinite(last) && last > 0) {
            this._syncLocalPrice(last);
            this.localTicket?.setPrice(last);
        }
        this.localTicket?.setNet(net);
        // ★ 价格步进 = 最小变动价位（按小数位推：1 位 → 0.1 ✓）
        this.localTicket?.setStep(this.localPriceTick
            || Math.pow(10, -this.localDecimals));
        // 本地模拟没有真实盘口 → 清掉买一 / 卖一（空值时按现价 ±1 跳 ✓）
        this.localTicket?.setBookPrices(null, null);
        this._syncLocalTicketInfo();
    }

    private localNet = 0;
    /** 当前交易标的的多 / 空持仓（锁仓时两边都 > 0 ✓） */
    private localLong = 0;
    private localShort = 0;
    /** 交易面板标的（本地模拟：默认当前 CSV；🔍 可换其它本地数据 ✓） */
    private tradeSymbol = '';
    private tradeLocked = false;
    /** 🔍 是「换交易标的」还是「换图表数据」✓ */
    private _pickingTrade = false;

    /** 交易控件：价格 / 手数 / 买 / 卖 / 平（放在交易页右侧 ✓） */
    private _buildLocalTicket(): void {
        this.tradeSymbol = this.tradeSymbol || this.localName || this.options.symbol;
        const ticket = buildReplayTicket({
            title: '本地模拟交易',
            symbol: this.tradeSymbol,
            searchable: true,
            onSearch: () => {
                this._pickingTrade = true;
                this.openLocalDataSearch();
            },
            onLockChange: (locked) => {
                this.tradeLocked = locked;
                this.localTicket?.setInfo(locked
                    ? '已锁定：只在当前标的交易'
                    : '未锁定：可在本地数据里切换标的');
            },
            onOrder: (order) => this._localOrder(order),
            onAction: (action) => this.options.onCommand?.(
                'local_account_action', {
                    action, symbol: this.tradeSymbol || this.localName,
                }),
            info: '价格留空=市价；填了价格=限价挂单（等价格触发）',
        });
        this.localTicket = ticket;
        const inputs = ticket.element.querySelectorAll('input[type=number]');
        this.localPriceInput = (inputs[0] || null) as HTMLInputElement | null;
        this.localQtyInput = (inputs[1] || null) as HTMLInputElement | null;
        void this.localQtyInput;      // 目前只在调试时用（保留引用 ✓）
        this.localInfo = ticket.element.querySelector(
            '.desk-local-ticket-info') as HTMLDivElement | null;
        this.dock.setTicket(ticket.element);
    }

    /** 底部交易面板：首帧后空闲时建；用户点开时同步补齐 ✓ */
    private _scheduleDockPanel(): void {
        if (this._dockPanelReady || this.localTicket) return;
        if (this._dockPanelTimer !== undefined) return;
        const run = (): void => {
            this._dockPanelTimer = undefined;
            this._ensureDockPanel();
        };
        try {
            const idle = (window as unknown as {
                requestIdleCallback?: (
                    cb: () => void, opts?: { timeout?: number }) => number;
            }).requestIdleCallback;
            if (typeof idle === 'function') {
                this._dockPanelTimer = idle(run, { timeout: 1200 }) as unknown as number;
                return;
            }
        } catch { /* 测试环境忽略 */ }
        if (typeof window !== 'undefined' && window.setTimeout) {
            this._dockPanelTimer = window.setTimeout(run, 320);
        } else {
            run();
        }
    }

    private _clearDockPanelTimer(): void {
        if (this._dockPanelTimer === undefined) return;
        try {
            const cancelIdle = (window as unknown as {
                cancelIdleCallback?: (id: number) => void;
            }).cancelIdleCallback;
            if (typeof cancelIdle === 'function') {
                cancelIdle(this._dockPanelTimer);
            }
            window.clearTimeout(this._dockPanelTimer);
        } catch { /* ignore */ }
        this._dockPanelTimer = undefined;
    }

    private _ensureDockPanel(): void {
        if (this._dockPanelReady) return;
        this._dockPanelReady = true;
        this._clearDockPanelTimer();
        this._buildLocalTicket();
        // ★ 图表 / 底部面板之间放一条**可拖动**的分隔条（用户要求 ✓）
        this._ensureDockSplitter();
        // dock 默认关闭 → 分隔条也先藏起来（不然底下留一条空条 ✗）
        if (this.dockSplitter) this.dockSplitter.style.display = 'none';
        this._syncLocalTicketState();
    }

    /** 延迟建控件后把已收到的价格 / 持仓 / 步进补给交易面板 ✓ */
    private _syncLocalTicketState(): void {
        const ticket = this.localTicket;
        if (!ticket) return;
        const symbol = this.tradeSymbol || this.localName || this.options.symbol;
        if (symbol) ticket.setSymbol(symbol);
        ticket.setStep(this.localPriceTick || Math.pow(10, -this.localDecimals));
        ticket.setBookPrices(null, null);
        ticket.setNet(this.localNet);
        if (this.localPrice > 0) ticket.setPrice(this.localPrice);
        if (this.localPriceInput && this.localPrice > 0
                && document.activeElement !== this.localPriceInput) {
            this.localPriceInput.placeholder =
                this.localPrice.toFixed(this.localDecimals);
        }
        if (this.tradeLocked) {
            ticket.setInfo('已锁定：只在当前标的交易');
        }
        this._syncLocalTicketInfo();
    }

    /**
     * 本地图表的价格同步（最新价 → 价格框 placeholder / 买卖盘 / 净仓 ✓）
     *
     * 2026-11-05：价格框不再被自动填满（空 = 对手价，填了 = 限价挂单）✓
     */
    private _syncLocalPrice(value: number): void {
        const price = Number(value);
        if (Number.isFinite(price) && price > 0) this.localPrice = price;
        if (this.localPriceInput
            && document.activeElement !== this.localPriceInput) {
            this.localPriceInput.placeholder = this.localPrice
                ? this.localPrice.toFixed(this.localDecimals) : '';
        }
        this.ticketDecimals = this.localDecimals;
        // ★ 图上买卖盘：回放时买一/卖一指向**该格**最新 K 线收盘价 ✓
        if (this.localPrice) {
            const cell = this._cellIndexForName(
                this.tradeSymbol || this.localName || this._activeLocalName());
            this._setLocalTicketPrice(cell, this.localPrice);
        }
        this._ensureTickets();
        for (let index = 0; index < this.tickets.length; index += 1) {
            this.tickets[index]?.setNet(this._cellLocalNet(index));
        }
        this.localTicket?.setNet(this.localNet);
        this._syncLocalTicketInfo();
    }

    private _localOrder(order: TicketOrder): void {
        const symbol = this.tradeSymbol || this.localName;
        if (!symbol) {
            this.toast('请先选择本地数据');
            return;
        }
        this.options.onCommand?.('local_order', {
            symbol,
            side: order.side,
            offset: order.offset,
            volume: order.volume,
            qty: order.volume,
            // 价格留空 = 对手价（后端解析）✓
            price: this.localTicket?.priceValue() || 0,
            label: order.label,
        });
    }

    private _syncLocalTicketInfo(): void {
        if (!this.localInfo) return;
        const net = this.localNet > 0 ? `多 ${this.localNet} 手`
            : (this.localNet < 0 ? `空 ${-this.localNet} 手` : '无持仓');
        const symbol = this.tradeSymbol || this._activeLocalName() || '--';
        this.localInfo.textContent =
            `数据：${symbol}\n`
            + `现价：${this.localPrice
                ? this.localPrice.toFixed(this.localDecimals) : '--'}\n`
            + `持仓：${net}`;
    }

    /** 记住每格当前可视范围 ✓ */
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

    /** 恢复可视范围（等数据重画完再套 ✓） */
    private _restoreViewRangesSoon(): void {
        const apply = () => this._restoreViewRanges();
        const raf = (globalThis as unknown as {
            requestAnimationFrame?: (cb: () => void) => number;
        }).requestAnimationFrame;
        if (typeof raf === 'function') raf(() => raf(apply));
        else window.setTimeout(apply, 120);
        window.setTimeout(apply, 400);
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

    /** 标的专属事件（`info_symbol_events` 补丁）→ 成交量底部徽标 ✓ */
    private symbolEvents: Array<Record<string, unknown>> = [];
    /** 上次画上去的徽标数量（0 = 没有 / 画失败；自查用 ✓） */
    calendarMarkerCount = 0;
    /** 徽标 DOM（贴成交量底部；点击 / 悬停显示 Talyx 风格事件卡片 ✓） */
    private readonly calBadges: HTMLDivElement[] = [];
    /** 可视区变化 → 重新摆放（rAF 节流） */
    private calFrame = 0;
    private calBound = false;
    /** 缩放 / 拖动后重排持仓线 / 挂单线 / 预警线标签（rAF 节流 ✓） */
    private lineBadgeFrame = 0;
    private readonly lineBadgeBoundCells: unknown[] = [];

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
            const x = scale?.timeToCoordinate?.(
                this._toChartTime(0, bars[index].time));
            if (x === null || x === undefined) return;
            badge.style.left = `${Math.max(8, x - rect.width / 2)}px`;
            badge.style.top = `${host.height * 0.18}px`;
        };
        place();
        window.setTimeout(place, 60);
        window.setTimeout(() => badge.remove(), 4200);
    }

    /** 技术分析信号徽标（`ta_signals` 补丁 → 最后一根 K 线旁 ✓） */
    private taBadge: HTMLDivElement | null = null;
    private taAskedAt = 0;

    /**
     * 显示技术分析信号（1 多 / 0 中立 / -1 空）：贴在**最后一根** K 线附近
     *
     * `data` = `{score, counts, groups}`（来自 `ta_signals`）✓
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
        // ★ v1.3.7-99/100：固定图表右上角 + 悬停卡片（不用原生 title ✓）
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

    /** 徽标开关（单图设置；默认来自全局默认，没设过 = **关** ✓） */
    private _taBadgeOff(): boolean {
        return this._cellSnapshot(0).taBadge !== true;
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

    /** 请求一次技术分析信号（10 秒节流，别每次补丁都算 ✓） */
    requestTaSignal(force = false): void {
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
    barsCount(cell = 0): number {
        return (this.cellBars[Math.max(0, Number(cell) || 0)] || []).length;
    }

    /** 这一格当前**可视**的 K 线根数（按根数，不按时间 ✓）；0 = 未知 */
    visibleBarsOf(cell = 0): number {
        const total = this._cellAppliedCount(cell);
        if (!total) return 0;
        const scale = (this.cells[cell] as unknown as {
            chart?: { timeScale?: () => {
                getVisibleLogicalRange?: () => { from: number; to: number } | null;
            } };
        } | undefined)?.chart?.timeScale?.();
        try {
            const range = scale?.getVisibleLogicalRange?.();
            if (!range) return 0;
            const from = Number(range.from);
            const to = Number(range.to);
            if (!Number.isFinite(from) || !Number.isFinite(to)) return 0;
            const first = Math.max(0, Math.floor(from));
            const last = Math.min(total - 1, Math.floor(to));
            const count = last - first + 1;
            return count > 0 ? Math.min(count, total) : 0;
        } catch {
            return 0;
        }
    }

    /** 把这一格视窗设成「最近 N 根」（按根数 ✓） */
    private _setCellVisibleBars(cell: number, count: number): boolean {
        const total = this._cellAppliedCount(cell);
        if (!total) return false;
        const shown = Math.max(1, Math.min(Math.round(count), total));
        const scale = (this.cells[cell] as unknown as {
            chart?: { timeScale?: () => {
                setVisibleLogicalRange?: (r: { from: number; to: number }) => void;
                fitContent?: () => void;
            } };
        } | undefined)?.chart?.timeScale?.();
        if (!scale) return false;
        try {
            if (shown >= total) {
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

    /** 布局 / 工作区恢复：写入每格「可视根数」并尽量立即应用 ✓ */
    restoreVisibleBars(values?: Array<number | undefined> | null): void {
        if (!Array.isArray(values)) return;
        values.forEach((value, index) => {
            if (index >= this.cellVisibleBars.length) return;
            this.cellVisibleBars[index] = Math.max(0,
                Math.round(Number(value) || 0));
        });
        this._applyPendingVisibleBars();
    }

    /** 待恢复的「可视根数」→ 数据到位就应用一次（应用完清 0 ✓） */
    private _applyPendingVisibleBars(cell = -1): boolean {
        const targets = cell >= 0 ? [cell]
            : this.cellBars.map((_rows, index) => index);
        let applied = false;
        for (const index of targets) {
            const wanted = Number(this.cellVisibleBars[index] || 0);
            if (!(wanted > 0)) continue;
            const total = (this.cellBars[index] || []).length;
            if (total < 2) continue;
            // 恢复的可视根数超过预览根数 → 先补全完整历史再应用 ✓
            const count = this._cellAppliedCount(index);
            if (wanted > count && count > 0 && total > count) {
                this._loadFullHistory(index);
            }
            if (this._setCellVisibleBars(index, wanted)) {
                this.cellVisibleBars[index] = 0;
                applied = true;
            }
        }
        return applied;
    }

    fitAllBars(cell = 0): void {
        const total = (this.cellBars[cell] || []).length;
        if (this._cellAppliedCount(cell) < total) this._loadFullHistory(cell);
        const scale = (this.cells[cell] as unknown as {
            chart?: { timeScale?: () => { fitContent?: () => void } };
        } | undefined)?.chart?.timeScale?.();
        try {
            scale?.fitContent?.();
        } catch {
            /* ignore */
        }
    }

    /** 右键「最新K线」：最近 300 根 ✓ */
    showLastBars(count = 300, cell = 0): void {
        const total = this._cellAppliedCount(cell);
        if (!total) return;
        const visible = Math.max(2, Math.min(Number(count) || 300, total));
        const scale = (this.cells[cell] as unknown as {
            chart?: { timeScale?: () => {
                setVisibleLogicalRange?: (
                    r: { from: number; to: number }) => void;
            } };
        } | undefined)?.chart?.timeScale?.();
        try {
            scale?.setVisibleLogicalRange?.({ from: total - visible,
                                             to: total + 2 });
        } catch {
            /* ignore */
        }
    }

    private _fitLocalRange(cell = 0): void {
        const handler = this.cells[cell] || this.handler;
        const chart = (handler as unknown as {
            chart?: { timeScale?: () => {
                setVisibleLogicalRange?: (range: { from: number; to: number })
                    => void } } })?.chart;
        const scale = chart?.timeScale?.();
        if (!scale?.setVisibleLogicalRange) return;
        const total = this._cellAppliedCount(cell);
        if (!total) return;
        // 按格子宽度给一个舒服的默认根数（多格小图不再硬塞 300 根）✓
        const cellWidth = Number(this.cellElements[cell]?.offsetWidth) || 0;
        const fitBars = cellWidth > 0
            ? Math.max(80, Math.min(300, Math.floor(cellWidth / 6)))
            : 300;
        const from = Math.max(0, total - fitBars);
        try {
            scale.setVisibleLogicalRange({ from: from - 0.5, to: total - 0.5 });
        } catch {
            /* ignore */
        }
    }

    /** 布局多图：后端 `{type:'layout'}` 补丁 → 网格 + 每格合约 ✓ */
    applyLayout(payload: {
        cols?: number; rows?: number; symbols?: string[];
        count?: number; key?: string; local?: boolean;
        /** 策略自定义布局：每格 `[col, row, colSpan, rowSpan]`（`desk_layout` ✓） */
        cells?: Array<[number, number, number, number]>;
        /** 流式布局的**逻辑列数**（`cols` 是物理轨道数时用它 ✓） */
        flowCols?: number;
        /** 布局里每格保存的图表设置（per-cell settings）✓ */
        cellSettings?: unknown[];
        /** 布局里每格保存的**可视 K 线根数**（0 = 不指定 ✓） */
        visibleBars?: number[];
        /** A1：每格锁定状态 ✓ */
        cellLocked?: boolean[];
    }, done?: () => void): void {
        const symbols = (payload.symbols || []).map(String);
        // ★ 自动加载策略合约：2 个合约 → 左右两图（和实时图表同一套
        //   `layoutSpecForCount`）；关键是 `setLayoutSpec` 会真的重建格子 ✗
        const count = Math.max(1, Number(payload.count)
            || symbols.length || (Number(payload.cols) || 1)
                * (Number(payload.rows) || 1));
        // ★ `payload.key` 可能是**用户保存的布局 key**（如「布局1」），
        //   不是 `single/h2/h3/grid4` 预设 → 不能直接 `layoutSpecByKey`
        //   （它找不到会回退 single，导致 2 格布局只显示 1 张图 ✗）。
        // ★ 策略自定义布局（`desk_layout` 里给的是 cells）→ 直接用 ✓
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
        // ★ 布局和合约都已经一样 → 不重建（保留现有指标 / 视窗）✓
        const same = String(this.spec?.key || '') === String(spec.key || '')
            && this.cells.length === count
            && symbols.every((symbol, index) =>
                this.cellSymbols[index] === symbol);
        const finish = (): void => {
            symbols.forEach((symbol, index) => {
                if (index < this.cellSymbols.length) this.cellSymbols[index] = symbol;
            });
            if (Array.isArray(payload.cellLocked)) {
                payload.cellLocked.forEach((value, index) => {
                    this.setCellLock?.(value === true, index, { silent: true });
                });
            } else {
                this._syncCellLocksDom?.();
            }
            // ★ 兜底：某格有数据名但**没有 K 线**（补丁比页面创建早、被丢了）→
            //   主动向后端要一次。`keep_indicators=True`：不要清掉这一格的指标 ✓
            //   （多周期 5 分钟那格"没有 K 线"就是这种情况 ✗ 用户 2026-11-26）
            const pageId = this.options.pageId || '';
            symbols.forEach((symbol, index) => {
                if (!symbol || index >= this.cells.length) return;
                if ((this.cellBars[index] || []).length) return;   // 已经有数据
                this.options.onCommand?.('local_load', {
                    name: symbol, cell: index, page: pageId,
                    keep_indicators: true, active: false,
                });
            });
            if (Array.isArray(payload.cellSettings)) {
                this.restoreCellSettings(payload.cellSettings,
                    payload.cellSettings.map(() => true));
            }
            if (same) {
                // 布局没变：只需同步合约名 / 标题 / 画线键 ✓
                this._buildLegend();
                this._syncSymbolButton();
                this.resize();
                this._refreshDrawings();
                this._refreshWatermarks();
            }
            // ★ 布局里保存的「可视 K 线根数」→ 数据到位就恢复（按根数，不按时间 ✓）
            if (Array.isArray(payload.visibleBars)) {
                this.restoreVisibleBars(payload.visibleBars);
            }
            this._historyCommitSoon();
            try { done?.(); } catch { /* ignore */ }
        };
        if (!same) {
            // 先把合约名摆好 → `setLayoutSpec` 建格 / 图例 / 画线一次到位，
            // 不用建完再推翻重刷（省掉重复 legend / resize / drawings ✓）
            this.cellSymbols.length = 0;
            this.cellSymbols.push(...symbols.slice(0, Math.max(1, count)));
            const previousDefer = this._deferLayoutData;
            this._deferLayoutData = true;
            let restored = false;
            const restore = (): void => {
                if (restored) return;
                restored = true;
                this._deferLayoutData = previousDefer;
                finish();
            };
            try {
                this.setLayoutSpec(spec, false, restore);
            } catch (error) {
                if (!restored) {
                    restored = true;
                    this._deferLayoutData = previousDefer;
                }
                throw error;
            }
            return;
        }
        finish();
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
        this.cellBars[cell] = replace ? bars.slice()
            : (this.cellBars[cell] || []).concat(bars);
        const lastClose = Number(
            (this.cellBars[cell][this.cellBars[cell].length - 1] || {})
                .close) || 0;
        if (lastClose > 0) this._setLocalTicketPrice(cell, lastClose);
        this._applyCellBars(cell);
        if (replace) this._applyPendingVisibleBars(cell);
        this._updateLegend(this.cellBars[cell][this.cellBars[cell].length - 1],
                           cell);
    }

    /**
     * 采纳后端带回来的某格周期（`kline{cycle}` / `layout{cycles}` ✓）
     *
     * 只**记住**，不触发切换（避免和用户主动切周期打回声）；
     * 本地图表的周期由数据决定 → 这里只记录（UI 不显示每格周期 ✓）
     */
    adoptCellCycle(cell: number, cycle: number): void {
        const index = Math.max(0, Math.min(Number(cell) || 0,
                                         Math.max(0, this.cells.length - 1)));
        const value = Number(cycle);
        if (!Number.isFinite(value) || value <= 0) return;
        this.cellCycles[index] = value;
        if (index === 0) this.cycle = value;
        if (index === this.activeCell) {
            this.bottomBar?.setActiveCycle?.(value);
        }
        const box = (this.cells[index] as any)?.toolBox;
        box?.setTimeframeCycle?.(value);
    }

    /** 某一格的周期（没单独设过 → 页面周期 ✓） */
    cycleOfCell(cell = 0): number {
        const value = Number(this.cellCycles[cell]);
        if (Number.isFinite(value) && value > 0) return value;
        return Number(this.cycle) || 60;
    }

    /** 本地数据原始周期（可切换的最小周期；未加载 = 0 ✓） */
    private _localBaseCycle(cell = 0): number {
        const index = Math.max(0, Math.min(Number(cell) || 0,
            Math.max(0, this.cells.length - 1)));
        return Number(this.localBaseCycles[index]) || 0;
    }

    /** 本地图表周期控件启用态：低于数据周期的菜单 / 底栏 / 收藏禁用 ✓ */
    private _syncLocalCycleAvailability(): void {
        const active = Math.max(0, Math.min(Number(this.activeCell) || 0,
            Math.max(0, this.cells.length - 1)));
        const base = this._localBaseCycle(active);
        const button = this.cycleButton;
        if (button) {
            const ready = base > 0;
            button.disabled = !ready;
            button.classList.toggle('desk-tool-disabled', !ready);
            if (!ready) button.title = '本地图表：等待数据加载';
        }
        this.bottomBar?.setCycleMin?.(base, base > 0);
        if (this.cycleLabel) {
            this.cycleLabel.textContent = this._cycleText(
                this.cycleOfCell(active));
        }
        this._syncChartFavoritesToolbar?.();
    }

    /** 排队渲染某格（同一格只保留最后一次；每帧处理一格，避免长任务） ✓ */
    private _queueCellRender(cell: number, run: () => void): void {
        if (!this.attached || !this.cells[cell]) {
            run();
            return;
        }
        this._deferredCellRenders.set(cell, run);
        this._scheduleDeferredCellRender();
    }

    private _scheduleDeferredCellRender(): void {
        if (this._deferredCellFrame !== undefined
                || this._deferredCellTimer !== undefined) return;
        const step = (): void => {
            this._deferredCellFrame = undefined;
            this._deferredCellTimer = undefined;
            const first = this._deferredCellRenders.entries().next();
            if (first.done) return;
            const [cell, run] = first.value;
            this._deferredCellRenders.delete(cell);
            if (this.attached && this.cells[cell]) {
                try { run(); } catch { /* 单格失败不阻断后续格 */ }
            }
            if (this._deferredCellRenders.size) {
                this._scheduleDeferredCellRender();
            }
        };
        try {
            const raf = (globalThis as unknown as {
                requestAnimationFrame?: (cb: () => void) => number;
            }).requestAnimationFrame;
            if (typeof raf === 'function') {
                this._deferredCellFrame = raf(step);
                return;
            }
        } catch { /* ignore */ }
        this._deferredCellTimer = window.setTimeout(step, 0);
    }

    private _clearDeferredCellRenders(): void {
        if (this._deferredCellFrame !== undefined) {
            try { cancelAnimationFrame(this._deferredCellFrame); } catch { /* ignore */ }
            this._deferredCellFrame = undefined;
        }
        if (this._deferredCellTimer !== undefined) {
            try { window.clearTimeout(this._deferredCellTimer); } catch { /* ignore */ }
            this._deferredCellTimer = undefined;
        }
        this._deferredCellRenders.clear();
    }

    /** 预览模式的附加序列（成交量 / VP / 指标图层）再拆到下一帧 ✓ */
    private _queueCellExtras(cell: number, run: () => void): void {
        if (!this.attached || !this.cells[cell]) {
            run();
            return;
        }
        this._deferredCellExtras.set(cell, run);
        if (this._deferredCellExtrasFrame !== undefined) return;
        const step = (): void => {
            this._deferredCellExtrasFrame = undefined;
            const first = this._deferredCellExtras.entries().next();
            if (first.done) return;
            const [index, task] = first.value;
            this._deferredCellExtras.delete(index);
            if (this.attached && this.cells[index]) {
                try { task(); } catch { /* 单格失败不阻断后续格 */ }
            }
            if (this._deferredCellExtras.size && this.attached) {
                try { this._deferredCellExtrasFrame = requestAnimationFrame(step); }
                catch { /* ignore */ }
            }
        };
        try {
            this._deferredCellExtrasFrame = requestAnimationFrame(step);
        } catch {
            try { window.setTimeout(step, 0); } catch { step(); }
        }
    }

    private _clearDeferredCellExtras(): void {
        if (this._deferredCellExtrasFrame !== undefined) {
            try { cancelAnimationFrame(this._deferredCellExtrasFrame); }
            catch { /* ignore */ }
            this._deferredCellExtrasFrame = undefined;
        }
        this._deferredCellExtras.clear();
    }

    /** 周期切换后强制价格轴按「当前可见 K 线」重新自动缩放 ✓
     *
     * LWC 在整表 `setData` 后有时保留旧价格区间（尤其用户拖过价格轴 /
     * 在预览窗口里切换周期时）→ 重新打开 autoScale 并按可见范围重算；
     * 不改保存的设置快照，只让当前图重新贴合可见 K 线高低点 ✓
     */
    private _refreshCellPriceScaleAfterCycle(cell: number): void {
        const handler = this.cells[cell] as unknown as {
            chart?: {
                applyOptions?: (options: Record<string, unknown>) => void;
                priceScale?: (id: string) => {
                    applyOptions?: (options: Record<string, unknown>) => void;
                } | null;
            };
            series?: {
                priceScale?: () => {
                    applyOptions?: (options: Record<string, unknown>) => void;
                } | null;
            };
        } | null;
        const chart = handler?.chart;
        if (!chart) return;
        const scales: Array<{
            applyOptions?: (options: Record<string, unknown>) => void;
        }> = [];
        try {
            const scale = handler?.series?.priceScale?.();
            if (scale) scales.push(scale);
        } catch { /* ignore */ }
        try {
            const scale = chart.priceScale?.('right');
            if (scale && !scales.includes(scale)) scales.push(scale);
        } catch { /* ignore */ }
        try {
            chart.applyOptions?.({ rightPriceScale: { autoScale: true } });
        } catch { /* ignore */ }
        for (const scale of scales) {
            try {
                // 先关再开：触发 LWC 重新计算价格轴，而不是只改配置不重排 ✓
                scale.applyOptions?.({ autoScale: false });
                scale.applyOptions?.({ autoScale: true });
            } catch { /* ignore */ }
        }
    }

    /** 当前已写入图表 series 的 K 线根数（预览模式下小于 cellBars） ✓ */
    private _cellAppliedCount(cell: number): number {
        const total = (this.cellBars[cell] || []).length;
        const start = Math.max(0, Number(this.cellSeriesStart[cell]) || 0);
        return Math.max(0, total - start);
    }

    /** 预览模式：等首次 setData / 摆视口完成后再允许拖左补全历史 ✓ */
    private _markPreviewReady(cell: number, start: number): void {
        if (start <= 0) {
            this.cellPreviewReady[cell] = true;
            return;
        }
        this.cellPreviewReady[cell] = false;
        const mark = (): void => {
            const nowStart = Math.max(0,
                Number(this.cellSeriesStart[cell]) || 0);
            if (nowStart === start) this.cellPreviewReady[cell] = true;
        };
        try {
            const raf = (globalThis as unknown as {
                requestAnimationFrame?: (cb: () => void) => number;
            }).requestAnimationFrame;
            if (typeof raf === 'function') {
                raf(() => raf(mark));
                return;
            }
        } catch { /* ignore */ }
        try { window.setTimeout(mark, 0); } catch { mark(); }
    }

    /** 补全某格完整历史（用户拖到预览窗口左端时触发） ✓ */
    private _loadFullHistory(cell: number): void {
        const total = (this.cellBars[cell] || []).length;
        const start = Math.max(0, Number(this.cellSeriesStart[cell]) || 0);
        if (!start || !total || start >= total) return;
        const chart = this.cells[cell] as unknown as {
            chart?: { timeScale?: () => {
                getVisibleLogicalRange?: () => { from: number; to: number } | null;
                setVisibleLogicalRange?: (r: { from: number; to: number }) => void;
                getVisibleRange?: () => { from: number; to: number } | null;
                setVisibleRange?: (r: { from: number; to: number }) => void;
            } };
        } | undefined;
        const scale = chart?.chart?.timeScale?.();
        const before = scale?.getVisibleLogicalRange?.() || null;
        // ★ 指标可能已按完整历史入列，逻辑索引未必随 K 线平移 → 优先按**时间**保留视窗 ✓
        let beforeTime: { from: number; to: number } | null = null;
        try {
            const range = scale?.getVisibleRange?.() || null;
            const from = Number(range?.from);
            const to = Number(range?.to);
            if (Number.isFinite(from) && Number.isFinite(to)) {
                beforeTime = { from, to };
            }
        } catch { beforeTime = null; }
        this.cellSeriesStart[cell] = 0;
        this._applyCellBars(cell);
        try {
            if (beforeTime && scale?.setVisibleRange) {
                scale.setVisibleRange({ from: beforeTime.from, to: beforeTime.to });
            } else if (before && scale?.setVisibleLogicalRange) {
                scale.setVisibleLogicalRange({
                    from: Number(before.from) + start,
                    to: Number(before.to) + start,
                });
            }
        } catch { /* ignore */ }
        this._updateLegend(
            (this.cellBars[cell] || [])[this.cellBars[cell].length - 1], cell);
    }

    /** 每格订阅可视范围：拖到最左端 → 按需补全历史（平时保持首屏轻量） ✓ */
    private _bindFullHistoryLoader(cell: number, chart: unknown): void {
        if (!chart || this.fullHistoryBound[cell] === chart) return;
        const scale = (chart as { timeScale?: () => {
            subscribeVisibleLogicalRangeChange?: (
                cb: (range: { from: number; to: number } | null) => void) => void;
        } }).timeScale?.();
        const subscribe = scale?.subscribeVisibleLogicalRangeChange;
        if (typeof subscribe !== 'function') return;
        this.fullHistoryBound[cell] = chart;
        try {
            subscribe.call(scale, (range) => {
                if (!range) return;
                if (!this.cellPreviewReady[cell]) return;
                const bars = this.cellBars[cell] || [];
                const total = bars.length;
                const applied = this._cellAppliedCount(cell);
                if (!applied || applied >= total) return;
                const start = Math.max(0,
                    Number(this.cellSeriesStart[cell]) || 0);
                const firstTime = Number(bars[start]?.time) || 0;
                const lastTime = Number(bars[total - 1]?.time) || 0;
                const prevTime = total > 1
                    ? Number(bars[total - 2]?.time) || 0 : 0;
                const step = lastTime > prevTime ? lastTime - prevTime : 0;
                let visibleFrom = Infinity;
                try {
                    const visible = (scale as unknown as {
                        getVisibleRange?: () => {
                            from?: number; to?: number } | null;
                    }).getVisibleRange?.() || null;
                    const from = Number(visible?.from);
                    if (Number.isFinite(from)) visibleFrom = from;
                } catch { /* ignore */ }
                // ★ 拖到预览窗口左端（含缩放到最左 / 指标把时间轴撑到更早）
                //   → 预取完整历史；用**时间**比较，避免指标全量数据把逻辑索引带偏 ✓
                const nearLeft = Number(range.from) <= 1
                    || (firstTime > 0
                        && visibleFrom <= firstTime + step * 2);
                if (nearLeft) this._loadFullHistory(cell);
            });
        } catch { /* ignore */ }
    }

    private _applyCellBars(index: number, limit = 0): void {
        const handler = this.cells[index];
        if (!handler) return;
        // ★ 有指标时指标已按完整历史画出来 → K 线不能只留预览尾段（否则拖左
        //   只有指标没有 K 线 ✗）；直接渲染完整 K 线 ✓
        if (limit > 0 && (this.cellItems[index] || []).length) limit = 0;
        // 多格延迟建 chart 时先用 32×32 小画布，首帧数据到了再对齐真实格子尺寸 ✓
        const cellEl = this.cellElements[index];
        const targetW = Math.max(60, Math.floor(cellEl?.offsetWidth || 0));
        const targetH = Math.max(60, Math.floor(cellEl?.offsetHeight || 0));
        const prevSize = this.cellSizes[index];
        if (targetW && targetH && prevSize
                && (Math.abs(prevSize.width - targetW) > 1
                    || Math.abs(prevSize.height - targetH) > 1)) {
            this.cellSizes[index] = { width: targetW, height: targetH };
            try {
                (handler as unknown as { chart: { resize: Function } })
                    .chart.resize(targetW, targetH);
            } catch { /* ignore */ }
            const wrapper = (handler as unknown as { wrapper?: HTMLElement })
                .wrapper;
            if (wrapper) {
                wrapper.style.width = `${targetW}px`;
                wrapper.style.height = `${targetH}px`;
            }
            try {
                (handler as unknown as {
                    legend?: { updatePosition?: () => void } }).legend
                    ?.updatePosition?.();
            } catch { /* ignore */ }
            this.vpOverlays[index]?.resize();
        }
        const all = this.cellBars[index] || [];
        const start = limit > 0 && all.length > limit
            ? all.length - limit : 0;
        this.cellSeriesStart[index] = start;
        this._markPreviewReady(index, start);
        const data = start > 0 ? all.slice(start) : all;
        // ★ 时间轴压缩（去休市缺口）：**第 2 格起也走同一套**（以前只有第 1 格
        //   的 `setBars` 换了时间 → 多布局里后面的格子 K 线还是真实时间、指标线
        //   却是压缩后的 → 看起来 K 线"被平移到右边"✗ 用户 2026-12-26）
        const gapAxis = this._gapAllowed()
            ? buildTimeAxis(all.map((bar) => Number(bar.time)))
            : null;
        const useAxis = !!(gapAxis && gapAxis.compressed
            && gapAxis.count === all.length);
        this.cellTimeAxes[index] = useAxis ? gapAxis : null;
        try { this._syncCompareChartTimes(index); } catch { /* ignore */ }
        const whenAt = (i: number, bar: ChartBar): number => (
            useAxis ? (gapAxis as ChartTimeAxis).virtualAt(start + i)
                : Number(bar.time));
        const candles = data.map((bar, i) => ({
            time: whenAt(i, bar) as never,
            open: bar.open, high: bar.high, low: bar.low, close: bar.close,
        }));
        const volumes = data.map((bar, i) => ({
            time: whenAt(i, bar) as never, value: bar.volume ?? 0,
            color: bar.close >= bar.open
                ? 'rgba(239,83,80,0.5)' : 'rgba(38,166,154,0.5)',
        }));
        const series = handler.series as unknown as { setData: Function };
        const extra = handler as unknown as {
            volumeSeries?: { setData: Function };
            ensureVolumeSeries?: () => { setData: Function } | undefined;
        };
        series.setData(candles as never);
        const applyExtras = (): void => {
            const volume = extra.ensureVolumeSeries?.() || extra.volumeSeries;
            try { volume?.setData(volumes as never); } catch { /* ignore */ }
            // 每格自己的 VP 必须跟着该格 K 线更新（否则多布局后变静态 ✗）
            this.vpOverlays[index]?.setBars(data as never);
            if (this._brickKindActive?.()) this._setSeriesData();
        };
        // ★ 把该格 K 线交给指标图层：价格带 / 信号锚点 / 主图价差过滤按新数据 ✓
        //   （价格带要立刻就绪，后续指标补丁过滤才不误判；本身很轻）
        try {
            (this.layers[index] as unknown as {
                setBars?: (rows: Array<{ time: number }>) => void;
            })?.setBars?.(useAxis ? all : data);
        } catch { /* ignore */ }
        // 首屏预览把成交量 / VP 拆到下一帧（完整数据仍同步）✓
        if (limit > 0) {
            this._queueCellExtras(index, applyExtras);
        } else {
            this._deferredCellExtras.delete(index);
            applyExtras();
        }
        this._setSeriesData();
        // ★ 安全网：整表 setData 之后，若当前可视范围整体落在**新数据之外**
        //   （上一份数据的可视范围被留下来 ✗）→ 重新摆到最新，别留一根/空白
        try {
            const scale = (handler as unknown as {
                chart?: { timeScale?: () => {
                    getVisibleLogicalRange?: () => {
                        from: number; to: number } | null;
                } };
            })?.chart?.timeScale?.();
            const range = scale?.getVisibleLogicalRange?.();
            const count = data.length;
            const from = Number(range?.from);
            const to = Number(range?.to);
            if (count > 0 && range && Number.isFinite(from)
                    && Number.isFinite(to)
                    && (to < 0 || from > count - 1)) {
                this._fitLocalRange(index);
            }
        } catch { /* ignore */ }
        // ★ 整表重建 → 画线按时间重新对齐（本地 CSV 重开后 bar 序号会变 ✗）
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
        this.replaySeek = options.seek !== undefined
            ? options.seek : this.replaySeek;
        if (options.cycle) this.replayCycle = options.cycle;
        // ★ **每一格都要带上**：某格暂时没有 K 线（例如布局刚建好、补丁还在路上）
        //   也要留一个空位，否则 `replayCells[1]` 不存在 → 那一格的指标在回放里
        //   直接消失 ✗（用户 2026-11-26：5 分钟那格回放时没有指标）
        const total = Math.max(this.cells.length, this.cellBars.length);
        const cells = Array.from({ length: total }, (_v, index) => {
            const bars = (this.cellBars[index]
                || this.localBarsByCell[index] || []).slice();
            return {
                cell: index,
                bars,
                indicators: ((this.localIndicators[index]?.items || []) as
                    IndicatorLine[]),
            };
        });
        const first = cells.find((cell) => cell.bars.length) || cells[0];
        if (!first || !first.bars.length) {
            this.toast('请先选择本地数据');
            return;
        }
        this._saveViewRanges();       // ★ 记住进回放前的可视范围 ✓
        // 本地回放：不请求后端，直接用已加载的 CSV 数据逐根播放 ✓
        this.setReplay({
            bars: first.bars,
            speed: this.replaySpeed,
            symbol: this.localName,
            indicators: first.indicators,
            cells,
        });
    }

    /** 进入回放（后端 `{type:'replay'}`；带 `indicators` 就一起回放 ✓） */
    setReplay(payload: {
        bars?: ReplayBar[]; speed?: number;
        indicators?: IndicatorLine[]; symbol?: string;
        cells?: Array<{ cell?: number; bars?: ReplayBar[];
                        indicators?: IndicatorLine[]; symbol?: string }>;
    }): void {
        const bars = payload.bars || [];
        if (!bars.length) return;
        this.replayIndicators = payload.indicators || [];
        this.replayMainBars = bars.slice();
        this.replaySymbol = String(payload.symbol || this.options.symbol);
        this.replayEnded = false;
        this.restoringReplay = false;
        // 新一轮回放：策略信号按时间重新执行（后端按 id 去重）
        this.strategyTradeReset = true;
        this.strategyTradeSentUntil.clear();
        // ★ 多图回放：每格自己的 bars / 指标（后端已对齐长度 ✓）
        this.replayCells = (payload.cells || []).map((item, index) => ({
            cell: Number(item.cell ?? index),
            bars: item.bars || [],
            indicators: item.indicators || [],
        }));
        if (!this.replay) {
            this.replay = new Replay({
                onBars: (visible, finished, advance = false) => {
                    if (this.restoringReplay) return;
                    // 只有引擎真的装着数据才算「回放中」——否则 `stop()`
                    // 的那次空回调会把「已退出」又翻回「回放中」✗
                    this.replaying = !!this.replay?.active;
                    // ★ `stop()` / `load()` 里的空回调：不碰图表，也不消耗 reset ✓
                    if (!visible.length) return;
                    const step = visible.length;
                    this.cellBars[0] = visible.slice();
                    this.bars = visible.slice();
                    // 其它格跟着主图的**时间**走（各播各的合约 ✓）
                    const mainTail = visible[visible.length - 1];
                    const mainTime = mainTail ? Number(mainTail.time) || 0 : 0;
                    const mainCycle = this.cycleOfCell(0);
                    for (let index = 1; index < this.cells.length; index += 1) {
                        const cell = this.replayCells[index];
                        if (!cell) { this.cellBars[index] = []; continue; }
                        const bars = cell.bars;
                        // ★ 多周期（这一格是大周期，如 1 分钟主图 + 5 分钟格）：
                        //   按**时间**切到主图当前那根，并把"正在合成"的那根用
                        //   主图已放出的 K 线累加 —— 和实时图表一样逐根更新 ✓
                        //   （以前按步数 `slice(0, step)`：5 分钟格会被一次性
                        //    放出一大段，且最后一根一直是收线值 ✗ 用户 2026-11-26）
                        const coarse = this.cycleOfCell(index) > mainCycle;
                        if (coarse && mainTime > 0) {
                            const shown: ReplayBar[] = [];
                            for (const bar of bars) {
                                if (Number(bar.time) > mainTime) break;
                                shown.push(bar);
                            }
                            const last = shown[shown.length - 1];
                            if (last) {
                                let o = 0; let h = -Infinity; let l = Infinity;
                                let c = 0; let v = 0; let hit = false;
                                for (const fine of visible) {
                                    const t = Number(fine.time) || 0;
                                    if (t < Number(last.time) || t > mainTime) {
                                        continue;
                                    }
                                    if (!hit) { o = Number(fine.open) || 0; hit = true; }
                                    h = Math.max(h, Number(fine.high) || 0);
                                    l = Math.min(l, Number(fine.low) || 0);
                                    c = Number(fine.close) || 0;
                                    v += Number(fine.volume) || 0;
                                }
                                if (hit) {
                                    shown[shown.length - 1] = {
                                        ...last, open: o, high: h,
                                        low: l, close: c, volume: v,
                                    };
                                }
                            }
                            this.cellBars[index] = shown;
                            continue;
                        }
                        this.cellBars[index] = bars.slice(0, step);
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
                    // ★ 表格（`tablestyle`）跟着回放走：按回放最后一根重算 ✓
                    this._syncTableIndex(Math.max(0, visible.length - 1));
                    this._syncReplayViewport(visible.length);
                    // ★ **每一格**都报自己的当前收盘价：后端据此把两个合约的
                    //   现价 / 浮盈都对齐到回放进度（以前只报当前格 → 另一
                    //   个合约的现价永远停在旧值 ✗）
                    const tails = this.cells.map((_item, index) => {
                        const data = this.cellBars[index] || [];
                        const tail = data[data.length - 1];
                        const symbol = this.symbolForCell(index);
                        if (!tail || !symbol) return null;
                        return {
                            symbol,
                            price: Number(tail.close) || 0,
                            time: tail.time,
                            index: data.length - 1,
                        };
                    }).filter((item): item is {
                        symbol: string; price: number; time: number;
                        index: number } => item !== null);
                    // ★ 交易面板只跟**鼠标最后点的格子**（不是轮流跟两个合约）✓
                    const activeName = this._activeLocalName()
                        || this.localName || this.options.symbol;
                    const active = tails.find((item) =>
                        item.symbol === activeName) || tails[0];
                    const last = active;
                    if (last) {
                        this._syncLocalPrice(last.price);
                        this._checkLocalAlerts(this.localPrice);
                    }
                    if (last) {
                        const reset = this.replayResetPending;
                        this.replayResetPending = false;
                        // ★ 现价 / 浮盈 / 策略成交都跟着回放走。
                        //   `advance=false`（进入 / 暂停 / seek）→ 后端只对齐
                        //   价格，**不跑 next、不成交**（用户要求 ✓）
                        this.options.onCommand?.('replay_price', {
                            symbol: last.symbol,
                            price: last.price,
                            time: last.time,
                            // ★ `index` 永远是**主图那格**的下标（后端的策略
                            //   步进 / 大周期指标重算都按主周期行号算）。
                            //   以前传"鼠标那格"的下标：点在 5 分钟格上时
                            //   传的是 600（5 分钟第 600 根）→ 后端当成主图
                            //   第 600 根 → 重算出来的指标是**回放开头**的值
                            //   → 时间对不上被前端丢掉 → 5 分钟指标看起来
                            //   "只有收线才更新"（用户 2026-11-26 ✗）
                            index: Math.max(0,
                                (this.cellBars[0] || []).length - 1),
                            main_time: mainTime,
                            cells: tails,
                            playing: advance
                                && !!(this.replay && this.replay.isPlaying),
                            advance,
                            reset,
                        });
                        // ★ 策略成交由后端 runner 统一执行（多合约 / 目标手数）；
                        //   旧的 marker 信号路径默认关闭，避免重复成交 ✓
                        if (advance && this.legacySignalTrades) {
                            this._syncStrategyTrades();
                        }
                    }
                    if (finished) {
                        // ★ 放到最后一根：只暂停，**不自动退出**。
                        //   回放中本地模拟账户可能还有仓位，用户需要先平仓；
                        //   退出由用户再点工具栏回放按钮完成（恢复原数据）。
                        this.replayEnded = true;
                        if (this.replayLabel) {
                            this.replayLabel.textContent =
                                `回放结束（${visible.length} 根）`;
                        }
                        this.replayBar?.classList.remove('on');
                        this.toast('回放结束：可先平仓，再点工具栏回放按钮退出');
                        this._syncReplayButton();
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
        this.replaySpeed = Number(payload.speed) || this.replaySpeed || 5;
        this.replayResetPending = true;
        this.replay.load(bars, this.replaySpeed, this.replaySeek);
        // ★ 进入回放 = **暂停在 seek 位置**：点回放不交易；按 ▶ / 前进一根
        //   才开始跑策略（用户要求：「开始回放时本地模拟账户才开始交易」✓）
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
        play.className = 'desk-tool desk-replay-play';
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
        step.textContent = '↦';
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
        // 本地图表周期固定（CSV 的 duration）✓
        cycle.disabled = true;
        cycle.title = '本地图表：周期由数据决定（不可切换）';
        cycle.classList.add('desk-tool-disabled');
        cycle.addEventListener('click', () => {
            showMenuBelow(cycle, REPLAY_CYCLES.map((item) => ({
                label: item.label,
                run: () => {
                    this.replayCycle = item.cycle;
                    cycleLabel.textContent = item.label;
                    this.startReplay({ cycle: item.cycle, seek: 0.3 });
                },
            })));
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
        if (this.replayEnded) {
            this.replayBar.classList.remove('on');
            this._syncReplayButton();
            return;
        }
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
     * 回放视窗：**可视根数不变、最新一根到右边的空隙不变** ✓
     *
     * 和 `chart-page.ts` 同一套算法（P59 统一）：LWC 在 `setData` 之后会
     * 自己把视窗锚在右边，再手动 +1 会「整体左滑 + 右边越来越空」✗
     */
    /**
     * 回放视窗：和**实时图表**同一套（P68）✓
     *
     * 播放阶段**完全不碰视窗** —— LWC 自己按 `rightOffset` 跟随：最新一根到
     * 右边的距离、可视根数都不变；用户拖动 / 缩放也不会被拉回 ✓
     * 只在「首次 / seek」摆一次：整段 + 右侧留白。
     */
    /**
     * 回放：**像 TradingView 一样跟随**（右端还在最后一根附近才平移）✓
     *
     * 用户 2026-11-26：
     * * 联动回放时最新 K 线被"钉"在右边缘、拖不开（每拍都强推区间 ✗）；
     * * 而且可视根数越放越少（每拍用 `to - from` 当跨度，读到的是刚被
     *   改小过的范围 → 逐步缩水 ✗）。
     *
     * 现在改成"**平移**"而不是"重设窗口"：
     * * 每放出一根，`delta = 新增根数`；若右端还在最后一根附近（说明用户没
     *   拖走）→ `{from+delta, to+delta}`（跨度、右侧留白**完全不变** ✓）；
     * * 用户一旦拖走/缩放（右端离开最后一根）→ **不再干预**，随便拖看 ✓；
     * * 联动时只由主图那格推进，其它格靠"按时间联动"跟随 ✓。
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
                // 联动：非"司机"格由时间联动带着走，这里不抢 ✗
                next[index] = current;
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
                // 进入回放 / seek：摆一个窗口（默认跨度，右侧留白 ✓）
                const to = current - 1 + 3;
                const from = Math.max(-0.5, to - 200);
                apply({ from, to });
                this.replayApplied[index] = { from, to };
                this.replayFollow[index] = true;
                const raf = (globalThis as unknown as {
                    requestAnimationFrame?: (cb: () => void) => number;
                }).requestAnimationFrame;
                if (typeof raf === 'function') {
                    raf(() => apply({ from, to }));
                }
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
            // ★ 用户动过视口吗？（和我们上一拍设的不同 → 是用户拖/缩的 ✓）
            const expected = this.replayApplied[index] || null;
            const flushing = Date.now() < this._linkEchoUntil;
            const userMoved = !flushing && !!expected && Number.isFinite(to)
                && (Math.abs(from - expected.from) > 0.51
                    || Math.abs(to - expected.to) > 0.51);
            if (userMoved) {
                // 右端拖回最后一根附近 → 恢复跟随；否则**保持不跟随** ✓
                this.replayFollow[index] = Math.abs((current - 1) - to) <= 3;
                // ★ 用户拖哪一格，哪一格当司机（否则主图每拍会把它推回去 ✗）
                if (linked) this.replayDriver = index;
            }
            if (this.replayFollow[index] === undefined) {
                this.replayFollow[index] = true;
            }
            if (delta <= 0 || !this.replayFollow[index]) {
                next[index] = current;             // 暂停 / 回退 / 用户拖走 ✓
                return;
            }
            if (!Number.isFinite(from) || !Number.isFinite(to)) {
                next[index] = current;
                return;
            }
            const shifted = { from: from + delta, to: to + delta };
            apply(shifted);                        // 跨度 / 留白都不变 ✓
            this.replayApplied[index] = shifted;
            next[index] = current;
        });
        this.replayViewLengths = next;
    }

    /** 从某格的**策略 marker** 生成自动交易信号（普通指标不参与 ✓） */
    private _strategySignals(cell: number, floor: number,
                             until: number): LocalStrategySignal[] {
        const payload = this.localIndicators[cell] as
            (IndicatorPayload & { strategy?: unknown }) | null;
        if (!payload || !payload.strategy) return [];
        const source = (this.localBarsByCell[cell]?.length
            ? this.localBarsByCell[cell] : this.cellBars[cell]) || [];
        const prices = new Map<number, number>();
        for (const bar of source) {
            prices.set(Number(bar.time), Number(bar.close));
        }
        const out: LocalStrategySignal[] = [];
        for (const item of payload.items || []) {
            if (item.kind !== 'marker') continue;
            const markers = (item as unknown as {
                markers?: Array<{ time?: number; up?: boolean;
                                  shape?: string; text?: string }>;
            }).markers || [];
            const label = String(item.label || item.key || '').toLowerCase();
            markers.forEach((marker, index) => {
                const time = Number(marker.time);
                if (!Number.isFinite(time) || time > until || time <= floor) {
                    return;
                }
                const text = String(marker.text || '').toUpperCase();
                const shape = String(marker.shape || '');
                const buy = marker.up === true
                    || (marker.up === undefined
                        && (shape === 'arrowUp' || text === 'B'));
                out.push({
                    id: `${item.key}:${time}:${index}`,
                    time,
                    side: buy ? 'buy' : 'sell',
                    close: label.includes('exit') || text === 'X',
                    price: prices.get(time),
                });
            });
        }
        return out.sort((a, b) => a.time - b.time);
    }

    /**
     * 回放每拍：把**策略信号**按当前已放出的时间发送给后端，落到本地模拟账户。
     *
     * 只发送新增的信号；`reset` 时发送当前时间之前的全部信号，这样从 30%
     * 开始回放也能先建立策略已有持仓。后端按信号 id 去重，重复发送安全 ✓。
     */
    private _syncStrategyTrades(): void {
        const reset = this.strategyTradeReset;
        const resetSymbols = new Set<string>();
        for (let index = 0; index < this.cells.length; index += 1) {
            const payload = this.localIndicators[index] as
                (IndicatorPayload & { strategy?: unknown }) | null;
            if (!payload || !payload.strategy) continue;
            const bars = this.cellBars[index] || [];
            const last = bars[bars.length - 1];
            if (!last) continue;
            const until = Number(last.time);
            const symbol = this.symbolForCell(index);
            if (!symbol || !Number.isFinite(until)) continue;
            const previous = this.strategyTradeSentUntil.get(index)
                ?? -Infinity;
            const floor = reset ? -Infinity : previous;
            // 倒退回放（seek 到更早）时重新完整同步一次
            if (!reset && until < previous) {
                this.strategyTradeSentUntil.set(index, -Infinity);
                continue;
            }
            const signals = this._strategySignals(index, floor, until);
            const resetCell = reset && !resetSymbols.has(symbol);
            if (resetCell) resetSymbols.add(symbol);
            if (signals.length || resetCell) {
                this.options.onCommand?.('local_strategy_trade', {
                    symbol, reset: resetCell, until, signals,
                });
            }
            this.strategyTradeSentUntil.set(index, until);
        }
        this.strategyTradeReset = false;
    }

    /** 后端 `local_replay_last`：大周期格"正在合成那根"的指标值 ✓ */
    applyReplayLast(patch: { page?: string; cells?: Array<{
        cell: number;
        items: Array<{ label: string; time: number; value: number }>;
    }> }): void {
        const overrides = new Map<number,
            Map<string, { time: number; value: number }>>();
        const mainCycle = this.cycleOfCell(0);
        for (const cell of patch.cells || []) {
            const index = Number(cell.cell ?? 0);
            // ★ 只对**大周期格**生效：主周期那格的指标不能被覆盖
            //   （后端算错格时以前会把 5 分钟的 MA 写到 1 分钟主图最后一点上 ✗）
            if (this.cycleOfCell(index) <= mainCycle) continue;
            const map = new Map<string, { time: number; value: number }>();
            for (const item of cell.items || []) {
                const label = String(item.label || '');
                if (!label) continue;
                map.set(label, {
                    time: Number(item.time) || 0,
                    value: Number(item.value),
                });
            }
            if (map.size) overrides.set(index, map);
        }
        this.replayLastOverrides = overrides;
        if (this.replaying) this._applyReplayIndicators();
    }

    /** 把比较商品 bars 截取到当前回放主图的时间段（左右都对齐）✓ */

    /** 回放时比较商品按主图当前进度同比例截取（线 / 蜡烛都更新）✓ */



    private _applyReplayIndicators(): void {
        for (let index = 0; index < this.cells.length; index += 1) {
            const source = this.replayCells[index];
            // ★ 兜底：这一格不在 `replayCells` 里（布局 / 补丁时序）→ 用
            //   `localIndicators`（正常显示时的那份）✓ 否则指标会整块消失
            const items = index === 0
                ? this.replayIndicators
                : (source?.indicators
                    || (this.localIndicators[index]?.items as
                        IndicatorLine[] | undefined) || []);
            const bars = this.cellBars[index] || [];
            const head = bars[0];
            const tail = bars[bars.length - 1];
            // ★ 这一格还没放出 K 线（区间为空）→ **不要**把所有指标都过滤掉：
            //   用 ±Infinity 会让 items 的数据全被删掉、图例行也没了 ✗
            const first = head ? Number(head.time) : -Infinity;
            const last = tail ? Number(tail.time) : Infinity;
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
                    const overrides = this.replayLastOverrides.get(index);
                    const override = overrides?.get(String(item.label || ''));
                    const sliced = (item.data || []).filter(([time]) =>
                        Number(time) >= first && Number(time) <= last);
                    if (override && override.time >= first
                        && override.time <= last) {
                        // ★ 多周期：正在合成那根用后端重算的值替换
                        //   （同一时间点上覆盖；没有就追加一点 ✓）
                        const at = sliced.findIndex(([time]) =>
                            Number(time) === override.time);
                        if (at >= 0) {
                            sliced[at] = [override.time, override.value];
                        } else if (sliced.length) {
                            // ★ 时间对不上（后端给的是**大周期那根**的时间，
                            //   理论上必中）→ 就地改最后一点的**值**，绝不追加
                            //   一个"半路"的时间点（那会让线多抖一下 ✗）
                            const lastRow = sliced[sliced.length - 1];
                            sliced[sliced.length - 1] =
                                [lastRow[0], override.value];
                        }
                    }
                    return {
                        ...item,
                        data: sliced,
                        // ★ 自定义序列 / 原生 marker 都要按当前切片过滤。
                        //   只切 data 不够：未来信号会被 LWC 钉在当前最新一根，
                        //   看起来像“后面的 B/S 全挤在最后一根”（用户实测 ✗）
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

    /** 退出回放：清掉回放指标、恢复实时指标 ✓ */
    exitReplay(): void {
        const wasReplaying = this.replaying || !!this.replay?.active;
        const fullCells = this.replayCells.slice();
        this.replayLastOverrides.clear();       // 多周期指标覆盖：退出即失效 ✓
        // ★ 用户要求（2026-11-21）：退出回放时**如果还有持仓**，先按当前
        //   那根 K 线的收盘价平仓（本地模拟账户 ✓）；回放跑完不算退出，
        //   持仓保留 —— 只有"退出回放 / 关闭页面 / 关闭 desk"才平 ✓
        if (wasReplaying) {
            const cells = this.cellBars.map((bars, index) => {
                const tail = bars[bars.length - 1];
                const symbol = this.symbolForCell(index)
                    || (index === 0 ? this.localName : '');
                if (!tail || !symbol) return null;
                return { symbol, price: Number(tail.close) || 0 };
            }).filter((item): item is { symbol: string; price: number } =>
                item !== null);
            if (cells.length) {
                this.options.onCommand?.('replay_exit', {
                    local: true,
                    page: this.options.pageId || '',
                    symbol: this._activeLocalName() || this.localName,
                    cells,
                });
            }
        }
        this.restoringReplay = true;
        this.replaying = false;
        // ★ 表格回到实时（最后一根 ✓）
        this.tableMouseAt.clear();
        this._syncTableIndex(null);
        this.replayEnded = false;
        this.replayViewLengths = [];
        this.replayFollow = [];
        this.replayApplied = [];
        this.replayDriver = 0;
        // stop() 会触发一次空 onBars；用 restoringReplay 忽略，避免把
        // 下面恢复好的 K 线又清空（用户实测：退出后只剩指标 ✗）
        this.replay?.stop();
        this.replayCells = [];
        this.replayResetPending = false;
        this.strategyTradeReset = true;
        this.strategyTradeSentUntil.clear();
        // 回到每格完整的静态 CSV（回放只切了可见切片 ✓）
        for (const cell of fullCells) {
            const index = Math.max(0, Number(cell.cell) || 0);
            const bars = this.localBarsByCell[index] || cell.bars;
            this.cellBars[index] = bars.slice();
            if (this.attached) this._applyCellBars(index);
            const payload = this.localIndicators[index];
            if (payload) this.setCellIndicators(index, payload);
        }
        this.bars = (this.cellBars[0] || []).slice();
        if (this.attached) {
            this._applyChartType();
            // ★ 恢复进回放前的可视范围（以前 `_fitLocalRange` 会缩到
            //   最近 300 根 → 看起来「只剩最后几根」✗）
            this._restoreViewRangesSoon();
        }
        this._restoreReplayCompares();
        this.replayBar?.classList.remove('on');
        this.restoringReplay = false;
        this._syncReplayButton();
        this._syncActiveLocalPrice();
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
                if (key.startsWith('st:') || key.startsWith('editor:')) continue;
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
        if (this.strategyName) {
            strategyItems.push({
                label: `策略 · ${this.strategyName}`,
                run: () => this.removeStrategy(),
            });
        }
        for (const item of this.overlayItems) {
            strategyItems.push({
                label: `只读叠加 · ${item.name}`,
                run: () => this.removeOverlay(item.key),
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

    removeAllDrawings(): void {
        const keys = new Set<string>();
        for (let cell = 0; cell < this.cells.length; cell += 1) {
            keys.add(this._drawingKey(cell));
        }
        for (const key of keys) this._drawings().clear(key);
        this._syncDeleteButton();
    }

    removeAllIndicators(): void {
        for (let cell = 0; cell < this.cells.length; cell += 1) {
            this.clearIndicators(cell);
        }
        this._syncDeleteButton();
    }

    removeAllStrategies(): void {
        if (this.strategyName) this.removeStrategy();
        this.strategyName = '';
        this._syncDeleteButton();
    }

    /** 删除某个只读叠加（`key` = 绝对路径|类名；指标 / 策略不动 ✓） */
    removeOverlay(key: string): void {
        if (!key) return;
        this.options.onCommand?.('remove_indicator', {
            symbol: this.symbolForCell(0), key, kind: 'overlay',
            cell: this.activeCell, local: true,
        });
    }

    /** 删除本页的策略（= 策略管理里的删除；指标保留 ✓） */
    removeStrategy(): void {
        this.options.onCommand?.('remove_indicator', {
            symbol: this.symbolForCell(0), key: 'editor', kind: 'strategy',
            cell: this.activeCell, local: true, strategy: true,
        });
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
            this._placePricePlus(cell, price, 0);
        } else if (this.localPrice > 0) {
            this._placePricePlus(cell, this.localPrice, 0);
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
        const symbol = this.cellSymbols[index] || this.tradeSymbol
            || this.localName || this.options.symbol;
        const qty = Math.max(1, Math.round(this.localTicket?.qtyValue?.() || 1));
        const pane = Math.max(0, Math.round(Number(paneIndex) || 0));
        const indicatorAlerts = this._indicatorAlertsForPane(index, pane);
        openPriceLineMenu(anchor, {
            symbol, price: value, decimals: this.localDecimals,
            long: this.localLong, short: this.localShort, qty,
            canTrade: !!symbol,
            hasOrders: (this.orderItemsByCell.get(index) || []).length > 0,
            indicatorAlerts, subpane: pane > 0,
            onAlert: (cross) => this._addLocalPriceAlert(
                symbol, value, cross),
            onOrder: (order) => this._sendPriceLineOrder(
                order, symbol, value),
            onCancel: () => this.options.onCommand?.(
                'local_account_action', {action: 'cancel', symbol}),
            onHorizontal: (linePrice) => this._addHorizontalAt(
                linePrice, index, pane),
        }, point);
    }

    private _sendPriceLineOrder(order: PriceLineOrder, symbol: string,
                                price: number): void {
        this.options.onCommand?.('local_order', {
            symbol, side: order.side, offset: order.offset,
            volume: order.volume, qty: order.volume, price,
            label: order.label, account: 'local',
        });
    }

    private _addLocalPriceAlert(symbol: string, price: number,
                                cross: '上穿' | '下穿' | '穿过'): void {
        this.localAlertSeq += 1;
        this.localAlerts.push({
            id: this.localAlertSeq,
            symbol,
            price,
            cross,
            action: 'none',
            qty: 1,
            message: '',
            line: true,
            fired: false,
        });
        this.alertDialog?.setItems(this.localAlerts as never);
        this._renderAlertLines();
        this.toast(`已加预警：${symbol} ${cross} ${price}`);
    }

    /** 用 `+` 的价格画水平线：复用画线工具箱的 HorizontalLine（支持副图 ✓） */

    /** 当前 pane 的指标预警入口（和指标「更多」菜单第一个选项同款 ✓） */

    /** 给该格画线工具箱注入副图 pane → series 解析器 ✓ */

    /** 线条 key → 指标 source（`tv:MACD:trend` → `tv:MACD`）✓
     *
     * 同 `chart-page.ts`：不能简单用 `key.split(':')[0]`，否则所有 `tv:` /
     * `pi:` 指标会被归成同一个 source，点一个删一片 ✗（用户 2026-11-24）。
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
        this.options.onCommand?.('remove_indicator', {
            symbol: this.symbolForCell(cell),
            key: identity || source, cell,
        });
        // 本格立即先撤掉（后端补丁回来后再对齐 ✓）
        const layer = this.layers[cell] || this.indicators;
        try {
            layer.removeSource?.(source);
        } catch { /* ignore */ }
        // 图例 / 隐藏状态用的 `cellItems` 也要同步，否则菜单还列着它 ✗
        const keep = (this.cellItems[cell] || []).filter(
            (item) => identity
                ? this._instanceSource(item) !== identity
                : this._lineSource(item) !== source);
        this.cellItems[cell] = keep;
        if (cell === 0) this.legendItems = keep;
        this._renderLegendRows(cell);
        this._historyCommitSoon();
    }

    /** 「🗑」删除本图**全部指标**（可指定格；默认当前格 ✓） */
    clearIndicators(cell = this.activeCell): void {
        this.options.onCommand?.('remove_indicator', {
            symbol: this.symbolForCell(cell), key: '*', strategy: false,
            cell, local: true,
        });
        this.cellItems[cell] = [];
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


    setDrawingsVisible(visible: boolean): void {
        this.drawingsVisible = !!visible;
        this._drawings().setDrawingsVisible(this.drawingsVisible);
        this._syncDeleteButton();
    }

    /** 隐藏 / 显示当前布局所有格的标记 / 图标（含副图 ✓） */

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

    openVisibilityMenu(anchor: HTMLElement): void {
        const hasDrawings = this.cells.some((cell) => {
            const box = (cell as unknown as {
                toolBox?: { drawingCount?: () => number } }).toolBox;
            return !!box?.drawingCount?.();
        });
        const hasIndicators = this.cellItems.some((list) => (list || []).length);
        let hasIndicatorsForState = false;
        const hiddenAll = this.cellItems.every((list, cell) => {
            if (!(list || []).length) return true;
            hasIndicatorsForState = true;
            const hidden = this.cellHidden[cell] || this.hiddenIndicators;
            return (list || []).every((item) => hidden.has(item.key));
        }) && hasIndicatorsForState;
        const hasMarkers = this.cells.some((_cell, index) =>
            (this.markerStore[this._markerSymbol(index)] || []).length > 0);
        const items: MenuItem[] = [
            { label: this.drawingsVisible ? '隐藏绘图' : '显示绘图',
              disabled: !hasDrawings,
              run: () => this.setDrawingsVisible(!this.drawingsVisible) },
            { label: this.markersVisible ? '隐藏标记' : '显示标记',
              disabled: !hasMarkers,
              run: () => this.setMarkersVisible(!this.markersVisible) },
            { label: hiddenAll ? '显示指标' : '隐藏指标',
              disabled: !hasIndicators,
              run: () => this.setIndicatorsVisible(hiddenAll) },
            { label: '显示 / 隐藏所有', separator: true,
              disabled: !hasDrawings && !hasIndicators && !hasMarkers,
              run: () => {
                  const allHidden = !this.drawingsVisible && hiddenAll
                      && (!hasMarkers || !this.markersVisible);
                  const hide = !allHidden;
                  this.setDrawingsVisible(!hide);
                  this.setIndicatorsVisible(!hide);
                  if (hasMarkers) this.setMarkersVisible(!hide);
              } },
        ];
        showMenuBelow(anchor, items);
    }

    /** 右键「删除指标策略」= 删除全部指标 **+** 策略（和工具栏那条不同 ✓） */
    clearIndicatorsAndStrategy(): void {
        const cell = this.activeCell;
        this.options.onCommand?.('remove_indicator', {
            symbol: this.symbolForCell(cell), key: '*', strategy: true,
            cell,
        });
    }

    /** 「🧹」清除画线：只清**当前格**这个键（数据名|周期）✓ */
    clearDrawings(): void {
        this._drawings().clear(this._drawingKey());
    }

    /**
     * 工具栏「买卖盘」→ **全局开关**（所有格一起开 / 关）✓
     *
     * 每格自己的显隐在该格图例的 👁 上（用户 2026-11-03 确认的设计）。
     * 以前是整页一个布尔 + 只挂格 1 的节点 → 「其它格调不出买卖盘」✗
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
        // ★ 本地图表只认**本地 CSV 名**。后端 `_book_watch_symbol` 对非
        //   `chart:` 页会映射成当前看盘合约，于是实时图的盘口会把本地图上
        //   买卖盘刷成实时合约（用户 2026-12-14 实测 ✗）。这里直接丢掉 ✓
        const names = this.cellNames.map((name) => String(name || ''))
            .filter(Boolean);
        const focus = names.length ? names
            : [this.localName, this.options.symbol].filter(Boolean);
        return focus.length > 0 && !focus.includes(symbol);
    }

    /** 买卖盘落盘的键：本地 CSV 名（`book_watch` 按格订阅用 ✓） */
    private _ticketName(cell = 0): string {
        return String(this.cellNames[cell]
            || this.options.symbol || '');
    }

    /** 第 N 格当前本地数据名（带 cellSymbols 回退，换数据后同步更新）✓ */
    private _cellLocalName(cell = 0): string {
        const index = Math.max(0, Number(cell) || 0);
        return String(this.cellSymbols[index] || this.cellNames[index]
            || (index === 0 ? this.options.symbol : '') || '');
    }

    /** 按本地数据名找格子；找不到时退回当前格 ✓ */
    private _cellIndexForName(name: string): number {
        const target = String(name || '');
        if (target) {
            const bySymbol = this.cellSymbols.findIndex((item) =>
                String(item || '') === target);
            if (bySymbol >= 0) return bySymbol;
            const byName = this.cellNames.findIndex((item) =>
                String(item || '') === target);
            if (byName >= 0) return byName;
        }
        return Math.max(0, Math.min(Math.max(0, this.cells.length - 1),
            Number(this.activeCell) || 0));
    }

    private _cellLocalNet(cell = 0): number {
        const index = Math.max(0, Number(cell) || 0);
        return Number(this.cellLocalNets[index] || 0);
    }

    /** 写入某格本地最新价 → 只更新该格买卖盘（bid=ask=最新收盘价）✓ */
    private _setLocalTicketPrice(cell: number, price: number): void {
        const value = Number(price);
        if (!(Number.isFinite(value) && value > 0)) return;
        const index = this._cellIndex(cell);
        this.cellLocalPrices[index] = value;
        this.setTicketBook({
            bids: [{ price: value }], asks: [{ price: value }],
        }, index);
    }


    /**
     * 买卖盘数据（二级报价 5 档 → 取买一 / 卖一 ✓）
     *
     * 形态和 **minibt 实时图**一致：`买入 | 点差 | 卖出`；
     * 有仓位时变成 `买入 | 点差 | 平仓`（多仓）或 `平仓 | 点差 | 卖出`（空仓）。
     * `cell` 指定时只刷那一格 ✓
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
        const symbol = String(data?.symbol || '');
        let matched = 0;
        for (let index = 0; index < this.cells.length; index += 1) {
            const name = this._ticketName(index);
            if (symbol && name && name !== symbol) continue;
            // 没写数据名 → 只刷当前焦点格，不能把同一份盘口刷到所有格 ✓
            if (!symbol && index !== this._cellIndex(this.activeCell)) continue;
            this.ticketBooks[index] = book;
            matched += 1;
        }
        if (!matched) return;
        this._ensureTickets();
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

    /** 外部（回放 / 二级报价）同步价格 → 填进「价格」输入框 ✓ */
    setTicketPrice(price: number | null, force = false): void {
        if (price === null || !Number.isFinite(Number(price))) return;
        void price;
        void force;
    }

    /**
     * **每格**一条买卖盘：建在图例里（OHLC 行下面、指标行上面）✓
     *
     * 切布局 / 新加格子后必须重新挂（旧图例被卸载 → 节点丢了 ✗）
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
                existing.setNet(this._cellLocalNet(index));
                continue;
            }
            // ★ 默认隐藏时不建买卖盘 DOM（首屏少一批节点；打开开关时再建 ✓）
            if (!visible) continue;
            const bar = new TicketBar({
                decimals: this.ticketDecimals,
                visible,
                onOrder: (side) => this._ticketClick(side, index),
                title: '买卖盘（工具栏「买卖盘」统一显示 / 隐藏）',
            });
            this.tickets[index] = bar;
            this._placeTicket(index, bar);
            this._applyTicketBook(index);
            bar.setNet(this._cellLocalNet(index));
        }
    }

    /**
     * 买卖盘一点下单（本地模拟账户 ✓）
     *
     * 按**被点中的那一格** CSV 下单；多/空仓时按钮自动作为平仓处理 ✓
     */
    private _ticketClick(side: 'buy' | 'sell', cell = 0): void {
        const index = this._cellIndex(cell);
        const symbol = this.symbolForCell(index);
        if (!symbol) return;
        const net = Number(this.tickets[index]?.netPosition
            ?? this._cellLocalNet(index));
        const close = side === 'buy' ? net < 0 : net > 0;
        const qty = Number(this.localQtyInput?.value) || this.orderQty;
        this.options.onCommand?.('local_order', {
            symbol,
            side,
            qty,
            close,
            price: this.cellLocalPrices[index] || 0,
            cell: index,
            local: true,
            page: this.pageId || '',
        });
    }

    /** 轻提示（回放结束等 ✓） */
    toast(text: string, placement: 'bottom' | 'top' = 'bottom'): void {
        const tip = document.createElement('div');
        // `top` = 顶部中间（编辑器体检提示 ✓）
        tip.className = `desk-toast on${placement === 'top' ? ' top' : ''}`;
        tip.textContent = text;
        this.element.appendChild(tip);
        window.setTimeout(() => {
            tip.classList.remove('on');
            window.setTimeout(() => tip.remove(), 250);
        }, 2600);
    }

    /** 跨 tab（不同周期）联动：可视**时间区间**变化回调 ✓ */
    onRangeChange: ((from: number, to: number) => void) | null = null;

    private _rangeGuard = false;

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

    /**
     * 联动**回声保护**（2026-11-03，和看盘页同一处 bug ✗）
     *
     * A 推 B → B 又推回 A 无限互推；实时/回放数据更新触发的自动滚动也走
     * 这个回调 → 手动平移立刻被覆盖（「最新 K 线钉在右边 + 越拖越放大」✗）
     */
    private _linkApplying = false;

    /**
     * 联动回声抑制的**时间窗**（毫秒时间戳）
     *
     * ⚠ LWC 的 `subscribeVisibleTimeRangeChange` 是**异步**回调（下一帧才来），
     * 同步的 `_linkApplying` 布尔锁根本挡不住 → 被推的那格会"回推"一个
     * **被数据裁剪过**的区间 → 两格互相夹，最后停在某个固定窗口，回放时
     * 完全看不到行情更新 ✗（用户 2026-11-26）。
     */
    private _linkEchoUntil = 0;
    /**
     * 联动时由哪一格**驱动**视口（用户最后操作的那一格）
     *
     * 用户 2026-11-27：上下两个**不同合约**（数据区间不一样）联动时，下方那格
     * 被 `setVisibleRange` **裁剪**到自己的数据末端 → 它"以为"用户动了视口 →
     * 回推一个"贴着右端"的区间 → 两格互相夹，下方永远紧贴右端 ✗。
     * 现在：只有**用户真正操作过**的那一格才推送；被裁剪的跟随者**只跟随、不回推**
     * （窗口被裁剪是它自己数据不够，不该反过来改别人 ✓）。
     */
    private _linkDriver = 0;

    private readonly _linkApplied: Array<{ from: number; to: number } | null>
        = [];
    /** 每格是否已经摆过视口（只在第一次有数据时 `_fitLocalRange` ✓） */
    private cellFitted: boolean[] = [];
    /** 每格 K 线的时间轴缓存（联动每帧都要用，10000 根 map 太浪费 ✗） */
    private readonly _timeAxis: Array<{ bars?: ChartBar[]; times: number[] }> = [];

    /** 取这一格的时间轴（带缓存 ✓） */
    private _timesOf(cell: number, bars: ChartBar[]): number[] {
        const slot = this._timeAxis[cell];
        if (slot && slot.bars === bars && slot.times.length === bars.length) {
            return slot.times;
        }
        const times = bars.map((bar) => LocalChartPage._barTime(bar));
        this._timeAxis[cell] = { bars, times };
        return times;
    }

    private static _sameRange(a: { from: number; to: number } | null | undefined,
                              b: { from: number; to: number } | null | undefined,
                              epsilon = 1e-3): boolean {
        if (!a || !b) return false;
        return Math.abs(a.from - b.from) <= epsilon
            && Math.abs(a.to - b.to) <= epsilon;
    }

    /** K 线时间 → epoch 秒（LWC 的 `time` 可能是数字，也可能是业务日对象 ✓） */
    private static _barTime(bar?: { time?: unknown }): number {
        const raw = bar?.time as unknown;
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

    /**
     * `time` → **逻辑坐标**（第几根，可带小数；允许超出两端 → 保留留白 ✓）
     *
     * `setVisibleRange({from,to})` 会被 LWC **夹到数据范围**内（右端贴最后一根 ✗），
     * 而 `setVisibleLogicalRange` 可以超出（右侧留白照样显示）✓
     * → 联动时把"时间窗口"换算成逻辑坐标推给别的格，窗口/留白才完全一致。
     */
    private static _timeToLogical(times: number[], time: number): number | null {
        if (!times.length || !Number.isFinite(time)) return null;
        const first = times[0];
        const last = times[times.length - 1];
        if (!Number.isFinite(first) || !Number.isFinite(last)) return null;
        // ★ 外推用**最近一段**的步长（夜盘跳空时全局平均会算偏 ✗）
        const firstStep = (times.length > 1 ? times[1] - first : 60) || 60;
        const lastStep = (times.length > 1 ? last - times[times.length - 2] : 60)
            || 60;
        if (time <= first) {
            return -(first - time) / (firstStep || 1);
        }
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

    /**
     * **逻辑坐标 → 时间**（第几根 → epoch 秒；可超出两端 → 按平均步长外推 ✓）
     *
     * ⚠ `subscribeVisibleTimeRangeChange` 报的区间会被**夹到数据范围**内：
     * 窗口拖到最后一根右边（有留白）时它只报到最后那根 → 推给别的格就变成
     * "一格宽" / 贴右端 ✗（用户 2026-11-27）。
     * → 用 `getVisibleLogicalRange()` + 这个函数换算，留白也能算准 ✓
     */
    private static _logicalToTime(times: number[], logical: number): number {
        if (!times.length || !Number.isFinite(logical)) return NaN;
        const count = times.length;
        const first = times[0];
        const last = times[count - 1];
        // ★ 两端外推用**最近那一段**的步长（不是全局平均）：
        //   期货数据有夜盘跳空，全局平均比真实步长小 → 留白算错 ✗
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

    /** 在 `bars` 里找**时间最接近** `time` 的那根（二分 ✓） */
    private static _nearestBar(bars: ReplayBar[], time: number): number {
        if (!bars.length) return -1;
        let lo = 0;
        let hi = bars.length - 1;
        while (lo < hi) {
            const mid = (lo + hi) >> 1;
            if (LocalChartPage._barTime(bars[mid]) < time) lo = mid + 1;
            else hi = mid;
        }
        if (lo > 0) {
            const prev = LocalChartPage._barTime(bars[lo - 1]);
            const cur = LocalChartPage._barTime(bars[lo]);
            if (Math.abs(prev - time) <= Math.abs(cur - time)) return lo - 1;
        }
        return lo;
    }

    /**
     * 联动：**按时间**同步可视区间 + 十字线（多格 / 多周期 / 回放都生效 ✓）
     *
     * ⚠ 以前同步的是 `subscribeVisibleLogicalRangeChange`（**逻辑区间** = 第几根）
     * 和 `param.logical`（也是第几根）：多周期两格根数不同（1 分钟 10000 根 /
     * 5 分钟 2000 根）→ 同一个逻辑区间在两张图上对应**不同时间** ✗
     * （用户 2026-11-26：联动后两张图的时间标签指向不同时刻）。
     * 现在：
     * * 可视区间 → `subscribeVisibleTimeRangeChange` + `setVisibleRange({from,to})`；
     * * 十字线 → 用 `param.time`，在对方数据里找**最近的**一根再 `setCrosshairPosition`。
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
            // ① 可视区间：**按时间**同步（根数不同也能对齐 ✓）
            chart.timeScale().subscribeVisibleTimeRangeChange(
                (range: unknown) => {
                    if (!this.linked || !this._linkDims().range
                            || this._rangeGuard || !range
                            || this._linkApplying) return;
                    // ★ 只有**驱动格**才推送；跟随格（被裁剪的那格）不回推 ✓
                    if (this.cells.length > 1 && index !== this._linkDriver) {
                        return;
                    }
                    // ⚠ 不能按"时间窗"一刀切：拖动时驱动格每帧都发事件，
                    //   320ms 的窗会把**驱动格自己**的后续事件也挡掉 → 跟随格
                    //   停在拖动**中途**的位置（用户 2026-11-27：一松手就"弹回"）
                    //   → 只用下面**按格**的 `_linkApplied` 判回声 ✓
                    const value = range as { from?: unknown; to?: unknown };
                    // ★ 优先用**逻辑坐标**换算（时间区间会被 LWC 夹到数据范围内 ✗）
                    const ownScale = chart.timeScale() as unknown as {
                        getVisibleLogicalRange?: () => {
                            from: number; to: number } | null;
                    };
                    const own = ownScale.getVisibleLogicalRange?.();
                    const ownBars = this.cellBars[index] || [];
                    const ownTimes = this._timesOf(index, ownBars);
                    let from = own
                        ? LocalChartPage._logicalToTime(ownTimes, own.from) : NaN;
                    let to = own
                        ? LocalChartPage._logicalToTime(ownTimes, own.to) : NaN;
                    if (!Number.isFinite(from) || !Number.isFinite(to)) {
                        // ★ 时间轴压缩：range 是画布时间 → 换回真实时间 ✓
                        from = this._toRealTime(index,
                            Number(LocalChartPage._barTime(
                                { time: value.from })));
                        to = this._toRealTime(index,
                            Number(LocalChartPage._barTime(
                                { time: value.to })));
                    }
                    if (!Number.isFinite(from) || !Number.isFinite(to)) return;
                    if (this._linkDims().range) {
                        this.onRangeChange?.(from, to);
                    }
                    const applied = this._linkApplied[index];
                    if (LocalChartPage._sameRange({ from, to }, applied)) {
                        return;      // 刚推过来的回声 → 不再回推 ✗
                    }
                    // ★ 逻辑坐标推过去再报回来，时间会差**不到一根** → 也算回声 ✓
                    if (applied) {
                        const span = Math.max(1, to - from);
                        const bars = this.cellBars[index] || [];
                        const step = bars.length > 1
                            ? Math.abs(LocalChartPage._barTime(
                                bars[bars.length - 1])
                                - LocalChartPage._barTime(bars[0]))
                                / Math.max(1, bars.length - 1)
                            : 0;
                        const tolerance = Math.max(span * 0.02, step * 1.5, 1);
                        if (Math.abs(from - applied.from) <= tolerance
                            && Math.abs(to - applied.to) <= tolerance) {
                            return;
                        }
                    }
                    this._linkApplying = true;
                    this._linkEchoUntil = Date.now() + 320;
                    try {
                        charts.forEach((other, otherIndex) => {
                            if (otherIndex === index) return;
                            this._linkApplied[otherIndex] = { from, to };
                            // ★ 用**逻辑坐标**推（不是 `setVisibleRange`）：
                            //   `setVisibleRange` 会被 LWC 夹到数据范围内 → 右端
                            //   贴最后一根；而逻辑坐标可以超出 → **右侧留白一致** ✓
                            //   （用户 2026-11-27：拖动上面那格，下面那格总弹回右端）
                            try {
                                const barsNow = this.cellBars[otherIndex] || [];
                                const timesNow = this._timesOf(otherIndex,
                                                               barsNow);
                                const lf = LocalChartPage._timeToLogical(
                                    timesNow, from);
                                const lt = LocalChartPage._timeToLogical(
                                    timesNow, to);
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
                            // ★ 读回**实际生效**的区间（目标数据不够时会被裁剪）→
                            //   记成"我们设的"，它的回调就不会被当成用户操作 ✗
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
                                        Number(LocalChartPage._barTime(
                                            { time: applied.from })));
                                    const aTo = this._toRealTime(
                                        otherIndex,
                                        Number(LocalChartPage._barTime(
                                            { time: applied.to })));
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
            // ② 十字线：鼠标那根的**时间** → 对方最近的一根（不能按索引 ✗）
            chart.subscribeCrosshairMove((param: Record<string, unknown>) => {
                if (!this.linked || !this._linkDims().crosshair
                        || this._linkGuard || !param) return;
                const linkTime = Number(param.time);
                const time = LocalChartPage._barTime({
                    time: Number.isFinite(linkTime)
                        ? this._toRealTime(index, linkTime) : param.time });
                let sourcePrice: number | null = null;
                try {
                    const point = (param.seriesData as Map<unknown, unknown>
                        | undefined)?.get?.(series[index]) as {
                            close?: unknown; value?: unknown } | undefined;
                    const raw = Number(point?.close ?? point?.value);
                    if (Number.isFinite(raw)) sourcePrice = raw;
                } catch { sourcePrice = null; }
                if (sourcePrice === null) {
                    const own = LocalChartPage._nearestBar(
                        this.cellBars[index] || [], time);
                    if (own >= 0) {
                        sourcePrice = Number(
                            (this.cellBars[index] || [])[own]?.close);
                    }
                }
                this._linkGuard = true;
                try {
                    charts.forEach((other, otherIndex) => {
                        if (otherIndex === index) return;
                        if (!Number.isFinite(time) ||
                            !(this.cellBars[otherIndex] || []).length) {
                            other.clearCrosshairPosition?.();
                            return;
                        }
                        const bars = this.cellBars[otherIndex] || [];
                        const at = LocalChartPage._nearestBar(bars, time);
                        if (at < 0) {
                            other.clearCrosshairPosition?.();
                            return;
                        }
                        const bar = bars[at];
                        const same = this._crosshairLinkMode(
                            String(this.cellSymbols?.[index] || ''),
                            String(this.cellSymbols?.[otherIndex] || ''))
                            === 'price';
                        const price = same && sourcePrice !== null
                            ? sourcePrice : Number(bar.close);
                        // ★ 时间轴压缩：`bar.time` 是真实时间 → 换**对方格**的画布时间 ✓
                        other.setCrosshairPosition(
                            price, this._toChartTime(
                                otherIndex, Number(bar.time)) as never,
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
                    const clickTime = Number(param.time);
                    const time = LocalChartPage._barTime({
                        time: Number.isFinite(clickTime)
                            ? this._toRealTime(index, clickTime)
                            : param.time });
                    if (Number.isFinite(time)) {
                        this._syncTimeClick?.(index, time);
                    }
                });
            } catch { /* ignore */ }
        });
    }

    /** 设置 → 图表配置（持仓线 / 挂单线 / 字体大小 ✓） */
    setChartConfig(values: Record<string, unknown>): void {
        if (!values) return;
        if ('drawing_defaults' in values && values.drawing_defaults
                && typeof values.drawing_defaults === 'object') {
            saveDrawingDefaults(values.drawing_defaults as never);
        }
        if ('drawing_tool_defaults' in values
                && values.drawing_tool_defaults
                && typeof values.drawing_tool_defaults === 'object') {
            replaceToolDrawingDefaults(values.drawing_tool_defaults);
        }
        if ('chart_status_auto_hide_seconds' in values) {
            const rawSeconds = Number(values.chart_status_auto_hide_seconds);
            this.chartStatusAutoHideSeconds = [10, 20, 30, 40, 50, 60]
                .includes(rawSeconds) ? rawSeconds : 10;
        }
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
                    || this.globalDefaults.bodyUp,
                bodyDown: String(values.chart_color_down || '')
                    || this.globalDefaults.bodyDown,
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
        // ★ 时间轴压缩（去休市缺口）：设置页开关 → 立刻重画 ✓
        if ('chart_compress_gaps' in values) {
            const raw = values.chart_compress_gaps;
            if (raw !== null && raw !== undefined && raw !== '') {
                const on = raw !== false && Number(raw) !== 0
                    && String(raw) !== 'false';
                if (on !== this.compressGaps) this.setCompressGaps(on);
            }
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
    private _layoutCellsPayload(): Array<Record<string, unknown>> {
        return this.cellSymbols.map((symbol, index) => {
            const layer = this.layers[index] || this.indicators;
            const hidden = this.cellHidden[index] || this.hiddenIndicators;
            const rows = (this.localIndicators[index]?.items
                || this.cellItems[index]
                || []) as unknown as Array<Record<string, unknown>>;
            return {
                symbol,
                settings: cloneChartSettings(this._cellSnapshot(index)),
                // ★ 这一格**当前可视的 K 线根数**（按根数存，不按时间 ✓）
                visibleBars: this.visibleBarsOf(index),
                // ★ A1 窗格锁定（随布局持久化 ✓）
                locked: this.isCellLocked(index),
                indicators: rows.map((item) => {
                    const key = String(item.key || '');
                    const style = (layer?.styleOf?.(key) || {}) as
                        Record<string, unknown>;
                    return {
                        ...item,
                        ...style,
                        visible: style.visible !== undefined
                            ? style.visible
                            : (hidden.has(key) ? false
                                : item.visible !== false),
                    };
                }),
            };
        });
    }



    layoutSavePayload(local = true): Record<string, unknown> | null {
        const bound = this.boundLayout();
        if (!bound) return null;
        return {
            symbol: this.symbolForCell(0), page: this.pageId || '',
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
                    symbol: this.symbolForCell(0), name, local: true,
                    page: this.pageId || '',
                    cols: this.layout.cols, rows: this.layout.rows,
                    cycle: this.cycle, cells,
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
        const payload = this.layoutSavePayload(true);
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
                    symbol: this.symbolForCell(0), key, local: true,
                    page: this.pageId || '',
                });
            };
            this.layoutManager.onDeleteCallback = (key) => {
                this.options.onCommand?.('layout_delete', { key, local: true });
            };
            this.layoutManager.onFavoriteCallback = (key, on) => {
                this.options.onCommand?.('layout_favorite', {
                    key, on, local: true,
                });
            };
            this.layoutManager.onEditCallback = (row) => {
                this.openLayoutParams(row as unknown as
                    Record<string, unknown>);
            };
            this.layoutManager.onExportCallback = () => {
                this.options.onCommand?.('layouts_export', { local: true });
            };
            this.layoutManager.onImportCallback = (text) => {
                this.options.onCommand?.('layouts_import', { text,
                                                              local: true });
            };
        }
        // ★ 同上：先把已有列表画出来，再用后端回包刷新 ✓（用户 2026-12-24）
        this.layoutManager.setRows(this.layouts as never);
        this.layoutManager.open();
        this.options.onCommand?.('layouts', { local: true });
    }

    /** 编辑某个布局的指标参数（✎）✓ */
    openLayoutParams(row: Record<string, unknown>): void {
        if (!this.layoutParams) {
            this.layoutParams = new LayoutParamsDialog();
            this.layoutParams.setTheme(
                this._themeName());
            this.layoutParams.onSaveCallback = (cells) => {
                this.options.onCommand?.('layout_update', {
                    key: row.key, cells, local: true,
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
    }

    /** 布局预设（和看盘窗口同一批：单图 / 上下 / 上1下2 / 上2下1 / 横三 / 竖三 / 四图 ✓） */
    private _layoutPresetItems(): MenuItem[] {
        const current = this.spec?.key || '';
        return DESK_LAYOUTS.map((item) => ({
            label: `${item.label}${item.key === current ? '  ✓' : ''}`
                + (this.strategyCells && item.cells.length < this.strategyCells
                    ? `（策略需要 ${this.strategyCells} 格）` : ''),
            // ★ 加载策略后：比策略合约数少的布局**禁用**（用户要求 ✓）
            disabled: !!this.strategyCells
                && item.cells.length < this.strategyCells,
            run: () => {
                this._historyTouch();
                this.setLayoutSpec(item);
                this._historyCommitSoon();
            },
        }));
    }

    /** 本地图表布局菜单（预设 + 已保存布局 ✓） */
    openLocalLayoutMenu(anchor: HTMLElement): void {
        showMenuBelow(anchor, this._layoutPresetItems());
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
                    symbol: this.symbolForCell(0), key: row.key, local: true,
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
                { label: '复制当前页面（A/B 对比）',
                  run: () => this.options.onCommand?.('duplicate_local_chart', {
                      page: this.options.pageId || '',
                  }) },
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
        this.editor?.setTheme(theme);
        this.indicators?.applyTheme(theme);
        for (const layer of this.layers) layer.applyTheme(theme);
        this.alertDialog?.setTheme(theme);
        this.symbolSearch?.setTheme(theme);
        this.indicatorPicker?.setTheme(theme);
        this.templatePicker?.setTheme(theme);
        this._applyChartType();          // 换主题后重建非蜡烛序列（颜色）✓
        this._applyCrosshairStyle();      // 十字线样式跟主题 ✓
        this._applyChartView();
        this._applyChartExtra();
        const border = (chartOptions(theme).rightPriceScale as {
            borderColor?: string;
        })?.borderColor;
        this.compareSeries.forEach((holder) => holder.setBorderColor?.(border));
        for (const overlay of this.vpOverlays) overlay?.draw();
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

    /** 「交易」按钮：显示/隐藏底部账户面板（显示时按钮高亮 ✓） */
    toggleDock(visible?: boolean): boolean {
        const show = visible === undefined ? !this.dockVisible : !!visible;
        if (show) this._ensureDockPanel();
        this.dockVisible = show;
        this.dock.element.style.display = show ? '' : 'none';
        if (show) {
            (this.dock as unknown as { ensureLoaded?: () => void })
                .ensureLoaded?.();
        }
        if (this.dockSplitter) {
            this.dockSplitter.style.display = show ? '' : 'none';
        }
        if (show) {
            this._ensureDockSplitter();
            // ★ 布局高度（`transform: scale()` 下 rect 会跟着放大 ✗）
            const total = this.element.offsetHeight
                || this.element.clientHeight;
            if (!this._dockSized && total > 240) {
                this.dockRatio = 1 / 4;
                this.dockHeight = Math.round(total * this.dockRatio);
                this._dockSized = true;
            }
            this._applyDockRatio(total);
            this.dock.element.style.height = `${this.dockHeight}px`;
        }
        this._syncToggles();
        this.resize();
        return this.dockVisible;
    }

    /** 打开底部「代码」页签（策略回测页写回参数 / 用户点工具栏 ✓） */
    openEditor(): void {
        this._ensureEditor();
        if (!this.dockVisible) this.toggleDock(true);
        this.dock.setTab('code');
        this.resize();
    }

    /** 「代码」页签的编辑器（惰性创建 ✓） */
    private _ensureEditor(): EditorPanel {
        if (!this.editor) {
            this.editor = createLazyEditorPanel({
                theme: this._themeName(),
                // ★ 图表底部编辑器只做文件编辑：隐藏 PI 交互入口 ✓
                piEnabled: false,
                // 本地图表：加到图表走 `local_add_indicator`（带 CSV 名 + 格号 ✓）
                local: true,
                symbol: () => this.symbolForCell(this.activeCell),
                cell: () => this.activeCell,
                onCommand: (cmd: string, payload?: unknown) =>
                    this.options.onCommand?.(cmd, payload),
                lsp: () => this.options.lsp?.(),
                formatOnSave: this.editorSettings.editor_format_on_save === true,
                keymap: String(this.editorSettings.editor_keymap || 'default'),
                editorOptions: editorOptionsFromSettings(this.editorSettings),
                onToast: (level: string, text: string, _actions?: unknown[],
                          _detail?: string,
                          placement?: 'bottom' | 'top') => {
                    void level;
                    // `top` = 顶部中间（编辑器体检提示 ✓）
                    this.toast(text, placement === 'top' ? 'top' : 'bottom');
                },
                allowLive: false,          // 本地图表不显示「策略实盘」✓
                onBacktest: (path: string) =>
                    this.options.onStrategy?.(path, 'backtest'),
                onOptimize: (path: string) =>
                    this.options.onStrategy?.(path, 'optimize'),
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

    /** app.ts 的编辑器补丁分发要用 ✓ */
    get editorPanel(): EditorPanel | null {
        return this.editor;
    }

    /** 后端「回测 / 参数优化」体检结果 → 转给编辑器 ✓ */
    setStrategyCheck(patch: Record<string, any>): void {
        this.editor?.setStrategyCheck?.(patch);
    }

    /** 策略实盘状态（运行中 / 停止按钮）→ 转给编辑器面板 ✓ */
    setStrategyLive(patch: Record<string, any>): void {
        this.editorPanel?.setStrategyLive?.(patch);
    }

    /** 底部面板「最大化 / 恢复」✓ */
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

    /**
     * 首次布局：**图表 : 编辑器 = 3 : 1**（底部面板 = 页面高度的 1/4）✓
     *
     * 以前这里按 0.34 算、`toggleDock()` 里按 1/3 算、还会从设置里恢复上次
     * 的 `dock_height_local` → **每次初始化比例都不一样**（用户反馈 ✗）。
     * 现在初始化**一律** 1/4，用户拖动后才按拖动的值（本会话内）✓
     */
    private _sizeDockToPage(): void {
        if (this._dockSized) return;
        const total = this.element.offsetHeight
            || this.element.clientHeight;
        if (total <= 240) return;            // 还没挂载 / 高度为 0 → 下次再试
        this.dockRatio = 1 / 4;
        this.dockHeight = Math.max(140, Math.min(
            Math.round(total * this.dockRatio), Math.round(total * 0.72)));
        this.dock.element.style.height = `${this.dockHeight}px`;
        this._dockSized = true;
    }

    /** 图表 / 底部面板之间的可拖动分隔条 ✓ */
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
            // ★ 布局尺寸；鼠标位移按缩放比换算（transform 下 clientY 是视觉像素 ✓）
            const startHeight = this.dock.element.offsetHeight;
            const total = this.element.offsetHeight;
            const move = (moveEvent: MouseEvent) => {
                // ★ 位移按界面缩放比换算（视觉像素 → 布局像素 ✓）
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
                this._dockSized = true;
                this.options.onCommand?.('set_setting', {
                    key: 'dock_height_local', value: this.dockHeight,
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
                || this.element.clientHeight || 720;
            this.dockRatio = 1 / 4;
            this.dockHeight = Math.round(Math.max(140, total * this.dockRatio));
            this.dock.element.style.height = `${this.dockHeight}px`;
            this.options.onCommand?.('set_setting', {
                key: 'dock_height_local', value: this.dockHeight,
            });
            this.resize();
        });
        this.dockSplitter = bar;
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
        this.linkButton?.classList.toggle('on', this.linked);
        this.ticketButton?.classList.toggle('on',
            this.ticketVisible.some((item) => item));
    }

    /** 预警列表（后端 `{type:'alerts'}` 补丁 → 对话框列表 ✓） */
    setAlerts(items: Array<Record<string, unknown>>,
              log: Array<Record<string, unknown>> = []): void {
        this.localAlerts = items || [];
        if (Array.isArray(log)) this.localAlertLog = log;
        this.alertDialog?.setItems(items as never);
        this.sideRail?.setAlerts?.(this.localAlerts as never,
            this.localAlertLog as never);
        this._renderAlertLines();
    }

    /** 仅同步审计 / 触发日志（热力图规则命中数回写，不重建预警列表 ✓） */
    setAlertLog(log: Array<Record<string, unknown>>): void {
        if (!Array.isArray(log)) return;
        this.localAlertLog = log;
        this.sideRail?.setAlertLogOnly?.(this.localAlertLog as never);
    }

    /** 指标线最新值缓存（指标线预警用 ✓） */
    private _rememberLocalIndicatorValues(payload: IndicatorPayload): void {
        for (const item of payload.items || []) {
            const key = String(item.key || '');
            const data = item.data || [];
            const last = data[data.length - 1];
            const value = Number(last?.[1]);
            if (key && Number.isFinite(value)) {
                this.localIndicatorValues.set(key, value);
            }
        }
    }

    /** 画线联动预警：找当前格工具箱里的画线对象 ✓ */
    private _findLocalAlertDrawing(alert: Record<string, unknown>,
                                   cell: number): any {
        const handler = this.cells?.[cell] as any;
        if (!handler) return null;
        if (!handler.toolBox) handler.createToolBox?.();
        const drawings = handler.toolBox?._drawingTool?.drawings
            || handler.toolBox?.drawingDataArray?.() || [];
        const id = String(alert.drawing_id || '');
        if (!id) return null;
        return drawings.find((item: any) =>
            String(item?._id || item?.id || '') === id) || null;
    }

    /** 本地图表画线保存 / 清空后：重置预警穿越基准 / 删除画线暂停预警 ✓ */
    private _syncLocalDrawingAlerts(key: string, items: unknown[]): void {
        const changed = updateDrawingAlertsAfterSave(
            this.localAlerts as Array<Record<string, any>>, key, items);
        if (changed) {
            this.alertDialog?.setItems?.(this.localAlerts as never);
            this._renderAlertLines?.();
            this._saveLocalAlerts?.();
            this.sideRail?.setAlerts?.(this.localAlerts as never,
                (this.localAlertLog || []) as never);
        }
    }

    /** 本地预警：每根回放 K 线 / 加载数据时检查一次 ✓ */
    private _checkLocalAlerts(price: number): void {
        if (!Number.isFinite(price) || price <= 0) return;
        const previous = this.localPrevPrice;
        this.localPrevPrice = price;
        const now = Date.now() / 1000;
        for (const alert of this.localAlerts) {
            if (alert.paused) continue;
            const mutedUntil = Number(alert.muted_until) || 0;
            if (mutedUntil && now < mutedUntil) continue;
            if (mutedUntil && now >= mutedUntil) {
                alert.muted_until = null;
                alert.muted = false;
            }
            const repeat = alert.repeat === true;
            if (alert.fired && !repeat) continue;
            if (repeat && alert.fired) alert.fired = false;
            const expires = Number(alert.expires_at);
            if (Number.isFinite(expires) && expires > 0 && now >= expires) {
                alert.fired = true;
                alert.expired = true;
                alert.triggered_at = now;
                this._recordLocalAlertEvent(alert, 'expired', null);
                if (String(alert.kind || '') === 'indicator_line') {
                    this._saveLocalAlerts();
                }
                continue;
            }
            const cooldown = repeat
                ? Math.max(0, Number(alert.repeat_interval) || 0) : 0;
            const lastFired = Number(alert.last_fired_at) || 0;
            const inCooldown = !!(repeat && lastFired && cooldown > 0
                && now - lastFired < cooldown);
            let hit = false;
            let last: unknown = price;
            if (String(alert.kind || '') === 'drawing') {
                const cell = Math.max(0, Number(alert.cell) || 0);
                const drawing = this._findLocalAlertDrawing(alert, cell);
                if (!drawing) {
                    if (!alert.paused || !alert.drawing_missing) {
                        alert.paused = true;
                        alert.drawing_missing = true;
                        this._saveLocalAlerts?.();
                    }
                    continue;
                }
                const bars = this.cellBars?.[cell] || this.bars || [];
                const tail = bars[bars.length - 1] as any;
                const nowTime = Number(tail?.time);
                const nowLogical = bars.length ? bars.length - 1 : null;
                const drawingType = String(alert.drawing_type
                    || drawing._type || '');
                const target = drawingType === 'VolumeProfile'
                    ? volumeProfileAlertPrice({
                        type: drawingType,
                        points: drawing.points || [],
                        options: drawing._options || {},
                    }, bars as any, String(alert.drawing_level || 'poc'))
                    : drawingLinePriceAt({
                        type: drawingType,
                        points: drawing.points || [],
                    }, Number.isFinite(nowTime) ? nowTime : null, nowLogical);
                if (target === null || !Number.isFinite(target)) continue;
                const prev = alert.prev;
                const prevTarget = alert._prev_target;
                const condition = String(alert.drawing_condition || 'cross');
                if (condition === 'touch' || condition === 'breakout') {
                    const stats = drawingEventStats(drawingType,
                        (drawing.points || []) as any, bars as any);
                    if (condition === 'touch') {
                        const threshold = Math.max(1,
                            Number(alert.touch_count || 1));
                        const count = stats.touchCount;
                        const prevCount = alert._touch_count;
                        alert._touch_count = count;
                        hit = count >= threshold
                            && (prevCount === undefined || prevCount === null
                                || count > Number(prevCount));
                    } else {
                        const count = stats.breakoutCount;
                        const prevCount = alert._breakout_count;
                        alert._breakout_count = count;
                        hit = count >= 1
                            && (prevCount === undefined || prevCount === null
                                || count > Number(prevCount));
                    }
                } else {
                    hit = dynamicCrossed(
                        String(alert.cross || '穿过'),
                        prev === undefined || prev === null ? null : Number(prev),
                        prevTarget === undefined || prevTarget === null
                            ? null : Number(prevTarget),
                        price, target);
                }
                alert.prev = price;
                alert._prev_target = target;
                alert._line_price = target;
                if (hit) alert.price = target;
                last = price;
            } else if (String(alert.kind || '') === 'indicator_line') {
                const value = this.localIndicatorValues.get(
                    String(alert.line_key || ''));
                if (value === undefined || !Number.isFinite(value)) continue;
                const target = Number(alert.price);
                const prev = Number(alert.prev);
                alert.prev = value;
                const cross = String(alert.cross || '穿过');
                hit = cross === '上穿'
                    ? value >= target && (!Number.isFinite(prev) || prev < target)
                    : cross === '下穿'
                        ? value <= target
                            && (!Number.isFinite(prev) || prev > target)
                        : Math.abs(value - target) < 1e-9;
                last = value;
            } else {
                const target = Number(alert.price);
                if (!Number.isFinite(target)) continue;
                const cross = String(alert.cross || '穿过');
                hit = cross === '上穿'
                    ? price >= target && (!previous || previous < target)
                    : cross === '下穿'
                        ? price <= target && (!previous || previous > target)
                        : (!previous ? Math.abs(price - target) < 1e-9
                            : (previous - target) * (price - target) <= 0);
                alert.prev = price;
            }
            const extras = Array.isArray(alert.conditions)
                ? (alert.conditions as Array<Record<string, unknown>>)
                    .filter((item) => !!item && typeof item === 'object')
                : [];
            if (extras.length) {
                const hits = [hit];
                const lasts: unknown[] = [last];
                for (const cond of extras) {
                    const result = this._localAlertConditionHit(
                        cond, price, previous);
                    hits.push(result.hit);
                    lasts.push(result.last);
                }
                hit = String(alert.cond_logic || 'and') === 'or'
                    ? hits.some(Boolean) : hits.every(Boolean);
                if (hit) {
                    const found = lasts.find((value) => value !== null
                        && value !== undefined);
                    if (found !== undefined) last = found;
                }
            }
            if (!hit || inCooldown) continue;
            if (repeat) {
                alert.fired = false;
                alert.triggered_at = now;
                alert.last_fired_at = now;
                alert.repeat_count = Number(alert.repeat_count || 0) + 1;
            } else {
                alert.fired = true;
                alert.triggered_at = now;
            }
            this._recordLocalAlertEvent(alert, 'fired', last);
            if (String(alert.kind || '') === 'indicator_line') {
                this.toast(`指标线预警触发：${alert.indicator_label || ''}`
                    + ` ${alert.line_label || ''} = ${last}`);
            } else if (String(alert.kind || '') === 'drawing') {
                this.toast(`画线预警触发：${alert.drawing_label || '画线'}`
                    + ` @ ${last}`);
            } else {
                this.toast(`预警触发：${alert.message || this.options.symbol}`
                    + ` @ ${last}`);
            }
            try {
                const channels = Array.isArray(alert.notify_channels)
                    ? alert.notify_channels as unknown[] : null;
                if (!channels || channels.includes('sound')) playAlertBeep();
            } catch { /* ignore */ }
            const orderText = this._fireLocalAlertAction(alert, price);
            if (orderText) this._attachLocalAlertOrder(alert, orderText);
        }
        this.alertDialog?.setItems(this.localAlerts as never);
        this._renderAlertLines();
        this._saveLocalAlerts();
    }

    /** 本地高级告警：附加条件判定（价格 / 指标线；本地无指标信号）✓ */
    private _localAlertConditionHit(
        cond: Record<string, unknown>, price: number, previous: number,
    ): { hit: boolean; last: unknown } {
        const kind = String(cond.kind || 'price');
        if (kind === 'signal') return { hit: false, last: null };
        if (kind === 'indicator_line') {
            const value = this.localIndicatorValues.get(
                String(cond.line_key || ''));
            if (value === undefined || !Number.isFinite(value)) {
                return { hit: false, last: null };
            }
            const target = Number(cond.price);
            if (!Number.isFinite(target)) return { hit: false, last: null };
            const prev = Number(cond.prev);
            cond.prev = value;
            const cross = String(cond.cross || '穿过');
            const hit = cross === '上穿'
                ? value >= target && (!Number.isFinite(prev) || prev < target)
                : cross === '下穿'
                    ? value <= target
                        && (!Number.isFinite(prev) || prev > target)
                    : Math.abs(value - target) < 1e-9;
            return { hit, last: value };
        }
        const target = Number(cond.price);
        if (!Number.isFinite(target)) return { hit: false, last: null };
        const rawPrev = cond.prev;
        const prev = rawPrev === undefined || rawPrev === null
            || rawPrev === '' ? previous : Number(rawPrev);
        const cross = String(cond.cross || '穿过');
        const hit = cross === '上穿'
            ? price >= target && (!prev || prev < target)
            : cross === '下穿'
                ? price <= target && (!prev || prev > target)
                : (!prev ? Math.abs(price - target) < 1e-9
                    : (prev - target) * (price - target) <= 0);
        cond.prev = price;
        return { hit, last: price };
    }

    private _attachLocalAlertOrder(alert: Record<string, unknown>,
                                   text: string): void {
        for (let index = this.localAlertLog.length - 1; index >= 0; index -= 1) {
            const row = this.localAlertLog[index] as Record<string, unknown>;
            if (String(row.id) === String(alert.id)
                    && String(row.kind || '') === 'fired') {
                row.order = {
                    ok: true, text,
                    side: String(alert.action || ''),
                    qty: Number(alert.qty || 1),
                    price: alert.price,
                    at: Date.now() / 1000,
                };
                break;
            }
        }
        this.sideRail?.setAlerts?.(this.localAlerts as never,
            this.localAlertLog as never);
    }

    private _recordLocalAlertEvent(alert: Record<string, unknown>,
                                   kind: string, last: unknown): void {
        this.localAlertLog.push({
            id: alert.id, at: Number(alert.triggered_at) || Date.now() / 1000,
            kind, symbol: alert.symbol, cross: alert.cross,
            price: alert.price, last, action: alert.action, qty: alert.qty,
            message: alert.message || '',
            repeat: alert.repeat === true,
        });
        if (this.localAlertLog.length > 200) {
            this.localAlertLog.splice(0, this.localAlertLog.length - 200);
        }
        this.sideRail?.setAlerts?.(this.localAlerts as never,
            this.localAlertLog as never);
    }

    /**
     * 预警触发后的**交易动作**（本地图表 → 本地模拟账户 ✓）
     *
     * 用户 2026-11-08：以前本地预警只弹 toast，「买入 / 卖出 / 平仓」根本没执行 ✗。
     * 这里按 alert.action 走 `local_order`（后端 local_sim 记账，不动真账户）✓
     */
    private _fireLocalAlertAction(
        alert: Record<string, unknown>, price: number): string {
        const raw = String(alert.action || 'none').trim();
        const action = raw === '买' ? 'buy' : (raw === '卖' ? 'sell'
            : (raw === '平' ? 'close' : raw.toLowerCase()));
        if (!['buy', 'sell', 'close'].includes(action)) return '';
        const symbol = String(alert.symbol || this.tradeSymbol
            || this.localName || '');
        if (!symbol) return '';
        const qty = Math.max(1, Number(alert.qty) || 1);
        // 平仓：按当前持仓方向平（多 → 卖平，空 → 买平；无持仓则跳过）
        let side = action === 'sell' ? 'sell' : 'buy';
        let offset = 'open';
        if (action === 'close') {
            if (!this.localNet) {
                this.toast('预警触发平仓，但本地模拟没有持仓');
                return '';
            }
            side = this.localNet > 0 ? 'sell' : 'buy';
            offset = 'close';
        }
        this.options.onCommand?.('local_order', {
            symbol, side, offset, volume: qty, qty,
            price: Number(price) || 0,
            account: 'local',
            alert_id: alert.id,
            label: '预警触发',
        });
        const text = `预警触发 → ${this.labelOfAction(action)} ${qty} 手`
            + '（本地模拟）';
        this.toast(text);
        return text;
    }

    private labelOfAction(action: string): string {
        if (action === 'buy') return '买开';
        if (action === 'sell') return '卖开';
        if (action === 'close') return '平仓';
        return action;
    }

    /** 截图：LWC 自带 `takeScreenshot()` → 直接下 PNG ✓ */
    screenshot(): void {
        // ★ 「指标和策略」打开的图表页：**深色 + 浅色各截一张** ✓
        //   （卡片的封面本来就分深 / 浅两套，只截当前主题的话另一套永远是旧的 ✗）
        if (this.options.tvKey) {
            this._captureBothThemes();
            return;
        }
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
     * `screenshot()` 是工具栏按钮用的（下载 PNG，QtWebEngine 里没反应 ✗），
     * 工具需要的是回执 → 以前只能超时 ✗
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

    /** 当前格的 LWC canvas（`takeScreenshot()`）✓ */
    private _canvasShot(): HTMLCanvasElement | null {
        const chart = (this.handler as unknown as {
            chart?: { takeScreenshot?: () => HTMLCanvasElement };
        } | null)?.chart;
        return chart?.takeScreenshot?.() || null;
    }

    /** 「指标和策略」图表页：同一张图**深 / 浅两套**各截一张 → 覆盖卡片封面 ✓ */
    private _captureBothThemes(): void {
        const current: 'light' | 'dark' =
            this._themeName();
        const other: 'light' | 'dark' = current === 'light' ? 'dark' : 'light';
        const nextFrame = (cb: () => void): void => {
            const raf = (globalThis as unknown as {
                requestAnimationFrame?: (fn: () => void) => number;
            }).requestAnimationFrame;
            if (typeof raf === 'function') raf(() => cb());
            else setTimeout(cb, 16);
        };
        const shot = (theme: 'light' | 'dark'): boolean => {
            const canvas = this._canvasShot();
            if (!canvas) return false;
            this.options.onCommand?.('screenshot', {
                dataUrl: canvas.toDataURL('image/png'),
                card_key: this.options.tvKey,
                theme,
                page: this.options.pageId || '',
                name: `${(this.options.symbol || 'chart')
                    .replace(/[.\/]/g, '_')}_${theme}.png`,
            });
            return true;
        };
        // ① 当前主题：立刻抓（不用等重绘 ✓）
        const first = shot(current);
        if (!first) {
            this.toast('当前图表暂不支持截图');
            return;
        }
        // ② 切到另一套主题 → 等两帧让 LWC 重绘 → 抓 → **切回原主题** ✓
        this.applyTheme(other);
        nextFrame(() => nextFrame(() => {
            shot(other);
            this.applyTheme(current);
            nextFrame(() => this.resize());
        }));
        this.toast('已更新深色 + 浅色两套卡片截图');
    }

    /** 指标线（MA/BOLL 叠主图；MACD/KDJ/RSI 各开一个副图 ✓） */
    setIndicators(payload: IndicatorPayload): void {
        this.setCellLocalIndicators(0, payload);
    }

    /** 记录策略需要的最少格数（后端 payload 里的 `strategyContracts` ✓） */
    private _noteStrategyCells(payload: Record<string, unknown>): void {
        if (Array.isArray(payload.overlays)) {
            this.overlayItems = (payload.overlays as unknown[]).map((row) => {
                if (row && typeof row === 'object') {
                    const item = row as { name?: string; key?: string };
                    return { name: String(item.name || ''),
                             key: String(item.key || item.name || '') };
                }
                return { name: String(row || ''), key: String(row || '') };
            }).filter((item) => !!item.name);
        }
        const strategy = payload.strategy;
        const contracts = payload.strategyContracts;
        if (strategy && typeof strategy === 'object') {
            this.strategyName = String(
                (strategy as { name?: string }).name || '');
        } else if (typeof strategy === 'string') {
            this.strategyName = strategy;
        }
        this.strategyPath = String(
            (payload as { strategyPath?: string }).strategyPath || '');
        if (!this.strategyName) {
            this.strategyCells = 0;
            return;
        }
        if (Array.isArray(contracts)) this.strategyCells = contracts.length;
    }

    /** 工作区快照（重启恢复：布局 / 数据 / 指标 / 策略 ✓） */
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
        return {
            kind: 'local',
            id: this.pageId,
            cells: this.cellNames,
            cycle: this.cycle,
            chartType: String(this.chartType || 'candle'),
            layout: this.spec,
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
            layoutKey: this.boundLayoutKey || undefined,
            layoutName: this.boundLayoutName || undefined,
            // ★ 每格可视 K 线根数（重启后还原同一个视窗 ✓）
            visibleBars: this.cellSymbols.map(
                (_symbol, index) => this.visibleBarsOf(index)),
            // ★ A1/A2：锁定状态 + 联动维度（随工作区持久化 ✓）
            cellLocked: this.cellSymbols.map(
                (_symbol, index) => this.isCellLocked(index)),
            linked: linkState.linked !== false,
            linkDims: linkState.linkDims,
            layoutSave: this.boundLayoutKey ? this.layoutSavePayload(true) : null,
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

    /** 某格的指标（多布局每格独立 ✓）；回放只更新切片数据 */
    setCellLocalIndicators(cell: number, payload: IndicatorPayload): void {
        this._lastIndicatorPayloads[Math.max(0, Number(cell) || 0)] = payload;
        this._rememberLocalIndicatorValues(payload);
        // ★ 「加载了策略」时的最少格数（布局菜单据此禁用更小的布局 ✓）
        this._noteStrategyCells(payload as unknown as Record<string, unknown>);
        // ★ 布局补丁还没到时 `cell` 会被**夹回最后一格** → 第 2 个合约的
        //   指标写进第 1 格（主图均线变成下面那格的 ✗，用户 2026-11-27）。
        //   和 K 线同款：先按格数把布局补出来 ✓
        const rawIndex = Math.max(0, Number(cell) || 0);
        if (rawIndex >= this.cells.length) {
            try {
                this.setLayoutSpec(layoutSpecForCount(rawIndex + 1), false);
            } catch { /* ignore */ }
        }
        const index = Math.max(0, Math.min(rawIndex,
                                         Math.max(0, this.cells.length - 1)));
        this.localIndicators[index] = payload;
        if (this.replaying) {
            const items = payload.items || [];
            if (index === 0) this.replayIndicators = items;
            const cell = this.replayCells.find((item) => item.cell === index);
            if (cell) cell.indicators = items;
            this._applyReplayIndicators();
            return;
        }
        this.setCellIndicators(index, payload);
    }

    /** 第 N 格的指标（后端 `{type:'indicator', cell:n}` ✓） */
    setCellIndicators(index: number, payload: IndicatorPayload): void {
        this._rememberLocalIndicatorValues(payload);
        const rawCell = Math.max(0, Number(index) || 0);
        // ★ 布局补丁可能还没到（后端先推指标 / 事件顺序不同）→ **和 K 线一样
        //   先把格子补出来**：以前这里把 `cell` 夹回最后一格 → 第 2 个合约的
        //   指标写进第 1 格 ✗（用户 2026-11-27：主图均线其实是下面那格的均线，
        //   两条线的最后值都是 7999 ✗）
        if (rawCell >= this.layers.length) {
            try {
                this.setLayoutSpec(layoutSpecForCount(rawCell + 1), false);
            } catch { /* ignore */ }
        }
        const cell = Math.max(0, Math.min(rawCell,
                                         Math.max(0, this.layers.length - 1)));
        if (payload.mode !== 'last') this._setIndicatorErrors?.(cell, payload);
        const researchLayers = (payload as unknown as {
            researchLayers?: Array<Record<string, unknown>>;
        }).researchLayers;
        if (Array.isArray(researchLayers)) {
            this.cellResearch[cell] = researchLayers.length
                ? { ...researchLayers[0] } : null;
        }
        // ★ 安全网：补丁里的合约和这一格实际的合约不一致 → **丢掉**
        //   （否则会出现"主图均线其实是下面那格的均线"✗，用户 2026-11-27）
        const wantSymbol = String((payload as unknown as { symbol?: string })
            .symbol || '');
        const haveSymbol = String(this.cellSymbols[cell] || '');
        if (wantSymbol && haveSymbol && wantSymbol !== haveSymbol) {
            const warned = (this as unknown as {
                __pl_mixed_warned__?: Set<string> }).__pl_mixed_warned__
                || new Set<string>();
            (this as unknown as { __pl_mixed_warned__?: Set<string> })
                .__pl_mixed_warned__ = warned;
            const key = `${cell}:${wantSymbol}:${haveSymbol}`;
            if (!warned.has(key)) {
                warned.add(key);
                // eslint-disable-next-line no-console
                console.warn(
                    `[desk] 指标补丁的合约(${wantSymbol}) 与第 ${cell + 1} 格`
                    + `(${haveSymbol}) 不一致 → 已忽略`);
            }
            return;
        }
        const layer = this.layers[cell] || this.indicators;
        const items = (payload.items || []) as IndicatorLine[];
        this.cellItems[cell] = items;
        if (cell === 0) this.legendItems = items;
        // ★ 隐藏的指标不从 items 里删（删了指标标签也会消失 ✗）
        const hidden = this.cellHidden[cell] || this.hiddenIndicators;
        this._ensureCrosshair(cell);      // ★ 表格跟随鼠标依赖它（每格各自 ✓）
        let paneBefore = 0;
        try {
            paneBefore = Number((this.cells[cell] as unknown as {
                chart?: { panes?: () => unknown[] };
            }).chart?.panes?.()?.length || 0);
        } catch { paneBefore = 0; }
        layer.apply({ ...payload, items: this._drawItems(cell, items) });
        // ★ 指标按完整历史绘制 → K 线也立即补全，防止出现「只有指标、没有历史 K 线」✓
        const totalBars = (this.cellBars[cell] || []).length;
        if (items.length && totalBars > this._cellAppliedCount(cell)) {
            this._loadFullHistory(cell);
        }
        let paneAfter = 0;
        try {
            paneAfter = Number((this.cells[cell] as unknown as {
                chart?: { panes?: () => unknown[] };
            }).chart?.panes?.()?.length || 0);
        } catch { paneAfter = 0; }
        // 新 pane 会使用 LWC 默认分隔线颜色 -> 重新套主题
        this._applyPaneTheme(cell);
        this._applyPaneRatioCell(cell);
        this._bindPaneDrawingResolver(cell);
        // 副图出现 / 重排 / 消失时重挂并重画标记（持久化记录按 pane key 找序列 ✓）
        this._syncMarkers(cell);
        this._syncVpOverlay(cell, items.filter((item) => !hidden.has(item.key)));
        this._renderLegendRows(cell);
        // ★ pending（完整库指标后台算）期间先不提交：等最终补丁到达再记
        //   一步历史，否则后台算完时操作快照已完成、撤销按钮不亮 ✗
        if (!payload.pending) this._historyCommitSoon();
        if (paneAfter !== paneBefore) this.resize();
    }

    // ------------------------------------------------------------- VP 自绘层
    private readonly vpOverlays: Array<VpOverlay | null> = [];

    /** 确保第 N 格有 VP 覆盖层（canvas，贴右边缘 + 鼠标跟随 ✓） */
    private _ensureVpOverlay(cell: number): VpOverlay | null {
        const existing = this.vpOverlays[cell];
        if (existing) return existing;
        const handler = this.cells[cell] as unknown as {
            chart?: unknown } | null;
        const chart = handler?.chart;
        if (!chart) return null;
        // ★ 每格挂在自己的图表容器里：以前所有格都用 this.handler / subHost，
        //   结果 VP 永远画在格 1 的右边缘，切布局后还变成静态 ✗
        const host = this.cellElements[cell] || this.host;
        const overlay = new VpOverlay(host, chart as never,
            () => this.options.theme || 'graphite');
        this.vpOverlays[cell] = overlay;
        this._syncChartTimeMap(cell);        // ★ 时间轴压缩：新层也要映射 ✓
        // 每格自己的十字线 → 只更新自己的 VP（不能用格 1 的十字线驱动全部）
        (chart as unknown as {
            subscribeCrosshairMove?: (cb: (param: {
                time?: unknown }) => void) => void;
        }).subscribeCrosshairMove?.((param) => {
            const raw = param?.time;
            const stamp = typeof raw === 'number' ? raw : Number(raw);
            // ★ 时间轴压缩：画布时间 → 真实时间（VP 的 times / bars 都是真实的 ✓）
            overlay.onCrosshair(Number.isFinite(stamp)
                ? this._toRealTime(cell, stamp) : null);
        });
        this._ensureCrosshair(cell);
        overlay.resize();
        return overlay;
    }

    /** 十字线订阅（**始终**装上：VP 和表格都靠它 ✓，只装一次） */
    /** 每格是否已订阅十字线（多布局各自订阅 ✓） */
    private readonly crosshairBoundCells: unknown[] = [];
    private readonly crosshairLegendCache: any[] = [];

    private _ensureCrosshair(cell = 0): void {
        // ★ **每格**各自订阅（以前只订阅 `this.handler` = 格 1）：
        //   多布局时表格在格 2 / 格 3 的话，鼠标移过去收不到十字线 →
        //   表格变静态 ✗（用户实测 2026-11-03）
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
        this._bindFullHistoryLoader(cell, chart);
        this.crosshairLegendCache[cell] = undefined;
        this._bindChromeRange?.(cell, chart,
            (this.cells[cell] as unknown as { wrapper?: HTMLElement })?.wrapper);
        try {
            chart.subscribeCrosshairMove((param) => {
                // ★ 只更新**本格**的 K 线信息 / 指标值（鼠标在哪格动就只动哪格）✓
                const rawTime = param?.time as unknown;
                const stampTime = typeof rawTime === 'number'
                    ? rawTime : Number(rawTime);
                const hoverTime = Number.isFinite(stampTime) && stampTime > 0
                    ? this._toRealTime(cell, stampTime) : null;
                this._syncCrosshairLegend(cell, hoverTime);
                // ★ 价格轴 `+` 跟随当前格的十字线价格 ✓
                this._syncPricePlusFromPoint(cell, param);
                this._applyMagnetCrosshair(cell, param as Record<string, any>);
                this._updateTrackingTooltip(cell, param as Record<string, any>);
                // ★ 只有鼠标**离开绘图区**才回落到"最新"；停在两根之间
                //   （`param.time` 为空）时保留上一次跟随 ✓
                if (!param || !param.point) {
                    this._syncTableMouse(null, cell);
                    return;
                }
                const raw = param.time as unknown;
                const stamp = typeof raw === 'number' ? raw : Number(raw);
                if (!Number.isFinite(stamp)) {
                    // 右侧空白（最新 K 线之后）→ 表格 / VP 都用**最新**数据 ✓
                    for (const overlay of this.vpOverlays) {
                        overlay?.onCrosshair(null);
                    }
                    this._syncTableIndex(null, true, cell);
                    return;
                }
                // 本地图表的 VP 由覆盖层自己订阅十字线；这里只补"停住回实时" ✓
                // ★ 画布时间是压缩过的 → 先换回**真实时间**再二分查 bars ✓
                this._syncTableMouse(this._toRealTime(cell, stamp), cell);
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

    /** 后端按行重算的表格 → 只刷 tbody ✓ */

    /** 指标补丁里带 `vpMatrix` → 交给自绘层（不再走 custom series ✗） */
    private _syncVpOverlay(cell: number, items: IndicatorLine[]): void {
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
        // ★ 策略名（页面级）一起清：换数据后旧策略已经撤掉了，
        //   「删除指标」菜单不该再列它（后端重算会再推回来 ✓）
        this.strategyName = '';
        this.strategyCells = 0;
        for (let index = 0; index < this.cells.length; index += 1) {
            this.cellItems[index] = [];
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
            if (payload) {
                const saved = this.handler;
                const target = this.cells[cell] || null;
                if (target) this.handler = target;
                try {
                    this._applyPositionLine(payload, cell);
                } finally {
                    if (target) this.handler = saved;
                }
            }
        }
    }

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
        this._renderOrderLines();
        this._syncMirrors();
    }


    private _openChartSettingsDialog(cell = this.activeCell): void {
        const index = this._cellIndex(cell);
        this._ensureCellSettings();
        const defaults = cloneChartSettings(this.globalDefaults);
        const snapshot = cloneChartSettings(this._cellSnapshot(index));
        const name = this.cellSymbols[index] || this.options.symbol;
        const customLabel = this.cellCustom[index]
            ? '已自定义（覆盖全局默认）' : '跟随全局默认';
        const cellLabel = `格 ${index + 1} / ${name} / `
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
                    // ★ 落盘（画线 / 标记）必须存**真实时间** ✓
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
            key = Symbol(`local-tracking-${cell}`);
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










    /** TradingView 风格指标标签（本地图表 ✓） */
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
        scheduleResizeWithRetry(() => this.resize());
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

    private _openIndicatorAlert(group: IndicatorGroup, cell = 0): void {
        this._openIndicatorAlertDialog(group, cell);
    }

    private _openIndicatorAlertDialog(group: IndicatorGroup, cell = 0): void {
        const symbol = this.cellSymbols[cell] || this.tradeSymbol
            || this.localName || this.options.symbol;
        openIndicatorAlertDialog({
            symbol,
            indicator: group.label,
            params: group.paramsText,
            lines: group.lines.map((line) => ({
                key: line.key,
                label: indicatorLineLabel(line),
                value: indicatorLineValue(line),
            })),
            onSave: (payload) => {
                this.localAlertSeq += 1;
                this.localAlerts.push({
                    id: this.localAlertSeq, symbol,
                    price: payload.price, cross: payload.cross,
                    action: payload.action, qty: payload.qty,
                    message: payload.message, line: true, fired: false,
                    expires_at: payload.expire
                        ? Date.now() / 1000 + payload.expire : null,
                    kind: 'indicator_line',
                    indicator: group.source, instance: group.identity,
                    indicator_label: group.label,
                    params: group.paramsText,
                    line_key: payload.line,
                    line_label: payload.lineLabel,
                });
                this.alertDialog?.setItems(this.localAlerts as never);
                this._renderAlertLines();
                this._saveLocalAlerts();
                this.toast(`已加指标线预警：${group.label} ${payload.lineLabel}`);
            },
        });
    }

    /** 图例里的指标行（色点 / 名称 / 值 / 👁 / ⚙；按格 ✓） */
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

    private readonly legendSig = new Map<number, string>();
    /** P0-4：K 线信息 HTML 签名缓存（同 bar 十字线移动不重写 innerHTML）✓ */
    private readonly klineInfoSig = new Map<number, string>();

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
            // ---- P0-3：原地更新（不重建节点 → 不闪、不重复算样式）✓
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
            gear.addEventListener('click', () =>
                this.editIndicator(item, gear, cell));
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
     * ⚠ **只隐藏指标线**：图例行 / 指标标签永远都在（用户要求 ✓）。
     */
    toggleIndicator(key: string, visible?: boolean, cell = 0): void {
        const hidden = this.cellHidden[cell] || this.hiddenIndicators;
        const show = visible === undefined ? hidden.has(key) : !!visible;
        if (show) hidden.delete(key);
        else hidden.add(key);
        const layer = this.layers[cell] || this.indicators;
        // 眼睛与设置菜单的「显示该指标」共用同一份样式状态 ✓
        layer.setVisible(key, show);
        // ★ VP 是 canvas 覆盖层：只算“该画哪些”，**不**去删 items ✓
        this._syncVpOverlay(cell, (this.cellItems[cell] || [])
            .filter((item) => !hidden.has(item.key)));
        this._renderLegendRows(cell);
        scheduleResizeWithRetry(() => this.resize());
    }

    /** 指标（一个 source 的所有线）是否**主图 + 副图混在一起** ✓ */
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

    /** ⚙ 指标设置菜单（参数 / 线型 / 线宽 / 颜色 / 价格线 / 删除 ✓） */
    /** 记住指标参数（内存 + 落盘 `indicator_params` ✓ 用户 2026-11-19） */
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
                    this.options.onCommand?.('local_add_indicator', {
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

    private _openIndicatorSettings(item: IndicatorLine, anchor: HTMLElement,
                                   cell = 0): void {
        const layer = this.layers[cell] || this.indicators;
        const symbol = this.symbolForCell(cell);
        const hidden = this.cellHidden[cell] || this.hiddenIndicators;
        const saved = layer.styleOf(item.key);
        const overlayLocked = this._overlayLocked(item, cell);
        // ★ 当前样式（选颜色「立即预览」与「应用」共用同一套默认值 ✓）
        const baseKey = (item as unknown as { source?: string }).source
            || String(item.key).split(':')[0];
        const remembered = this.savedParams[baseKey] || {};
        const currentState = (color?: string): IndicatorStyleState => ({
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
                    // ★ 参数持久化（下次加载 / 卡片打开都用它 ✓）
                    this._rememberParams(baseKey, state.params);
                    // 样式立刻生效 + 记住（后端全量推送时会重新套上 ✓）
                    layer.applyStyle(item.key, state);
                    rememberColor(state.color);
                    if (wasHidden === state.visible) {
                        // ★ 与图例眼睛走**同一条路径**：只隐藏线，不删指标标签 ✓
                        this.toggleIndicator(item.key, !!state.visible, cell);
                    } else {
                        this._renderLegendRows(cell);
                    }
                    // 显示区域变了 → 重新加一次（主图 ↔ 副图）
                    if (!overlayLocked && !!state.overlay !== !!item.overlay) {
                        this.options.onCommand?.('add_indicator', {
                            symbol,
                            key: (item as unknown as { source?: string }).source
                                || String(item.key).split(':')[0],
                            params: state.params,
                            overlay: state.overlay, update: true,
                            instance: item.key, cell,
                        });
                        return;
                    }
                    // 参数变了 → 让后端重算
                    const before = JSON.stringify(item.params || {});
                    if (JSON.stringify(state.params) !== before) {
                        this.options.onCommand?.('add_indicator', {
                            symbol,
                            key: (item as unknown as { source?: string }).source
                                || String(item.key).split(':')[0],
                            params: state.params, update: true,
                            instance: item.key, cell,
                        });
                    }
                },
                onDelete: () => {
                    this.options.onCommand?.('remove_indicator', {
                        symbol,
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
        const symbol = this.symbolForCell(cell);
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
                    symbol, key: baseKey, params: values,
                    update: true, instance: item.key, cell,
                });
            },
            this._themeName(),
        );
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
    }

    /** 底部「交易账户」面板（11 卡 + 4 表 + 多账户）✓ */
    setAccount(payload: AccountPayload): void {
        this.dock.setAccount(payload);
        const cell = Math.max(0, Number(this.activeCell) || 0);
        this.sideRail?.setAccount?.(payload as never,
            String(this.cellSymbols?.[cell] || this.tradeSymbol
                || this.localName || this.options.symbol || ''));
    }

    /** 预警触发下单的回执 → 写进本地触发记录 ✓ */
    setLocalAlertOrderResult(payload: Record<string, unknown>): void {
        const id = payload?.id;
        if (id === undefined || id === null) return;
        for (let index = this.localAlertLog.length - 1; index >= 0; index -= 1) {
            const row = this.localAlertLog[index] as Record<string, unknown>;
            if (String(row.id) === String(id)
                    && String(row.kind || '') === 'fired') {
                row.order = {
                    ok: payload.ok !== false,
                    text: String(payload.text || ''),
                    side: String(payload.side || ''),
                    qty: Number(payload.qty || 0),
                    price: payload.price,
                    at: Date.now() / 1000,
                };
                break;
            }
        }
        this.sideRail?.setAlerts?.(this.localAlerts as never,
            this.localAlertLog as never);
    }

    /** 运行日志（成交/委托/切换账户…）✓ */
    appendLog(text: string, level = 'info', ts = ''): void {
        this.dock.appendLog(text, level, ts);
    }

    /**
     * 净仓 → **该格**买卖盘标签（多仓右侧平仓 / 空仓左侧平仓 ✓）
     */
    private _setTicketPosition(
            payload: { long?: PosSide | null; short?: PosSide | null },
            cell = 0): void {
        const long = Number(payload?.long?.volume || 0);
        const short = Number(payload?.short?.volume || 0);
        const net = Math.round(long - short);
        this._ensureTickets();
        this.tickets[this._cellIndex(cell)]?.setNet(net);
        // ★ 交易面板四按钮按**多 / 空持仓**切换（锁仓 = 两边都 > 0 ✓）
        //   但只看**当前交易标的**那一格：以前每格的持仓都往上写 →
        //   点第 2 格时「无持仓 / 空仓」两组随每拍补丁来回跳 ✗（用户 2026-11-08）
        if (this._isTradeCell(cell)) {
            this.localTicket?.setPosition(long, short);
        }
    }

    /** 这一格是不是**当前交易标的**所在的格（没有标的时第 1 格算 ✓） */
    private _isTradeCell(cell: number): boolean {
        const index = this._cellIndex(cell);
        const focus = this.tradeSymbol || this.localName || this.options.symbol;
        const symbol = this.cellSymbols[index] || (index === 0 ? focus : '');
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
            onRemoveMissing: () => this.options.onCommand?.(
                'export_remove', { missing_only: true }),
            onClear: () => this.options.onCommand?.('exports_clear', {}),
        });
    }

    /** 播放条开关只看「行情报价页」了 —— 这里保留状态同步（无按钮 ✓） */

    /** 设置页切换指标标签样式：不等后端 settings 回推，立即重画 ✓ */

    /** 偏好设置 + 全局默认图表样式（本地图表同样继承 ✓） */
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
        const ticker = settings?.ticker_only_quoted;
        this.tickerOnlyQuoted = ticker === true || ticker === 1
            || ticker === 'true';
        this._syncTickerButton();
        void settings?.dock_height_local;
        const filter = String(settings?.indicator_overlay_filter || 'all');
        setPickerRemote((settings as { indicator_picker_state?: unknown })
            .indicator_picker_state);
        try {
            const table = settings?.indicator_params;
            if (table && typeof table === 'object') {
                this.savedParams = table as Record<string,
                    Record<string, unknown>>;
            }
        } catch { /* 坏数据 → 忽略 ✓ */ }
        this.indicatorFilter = filter === 'main' || filter === 'sub'
            ? filter : 'all';
        this.indicatorPicker?.setOverlayFilter(this.indicatorFilter);
        const markerRaw = (settings || {})[markerSettingKey(this.chartGroup)];
        if (markerRaw !== undefined && markerRaw !== null) {
            this.markerStore = normalizeMarkerStore(markerRaw);
            this._syncAllMarkers();
        }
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
    }

    /** 每格水印（代码 / 名称；设置或右键切换后立即刷新 ✓） */
    private _refreshWatermarks(): void {
        // ★ 清掉挂在整页 host 上的旧水印（单图 → 多布局不残留居中大水印）✓
        if (this.cellElements.length) {
            try {
                updateChartWatermark(this.host, {
                    on: false, mode: 'code', code: '',
                });
            } catch { /* ignore */ }
        }
        const hosts = this.cellElements.length
            ? this.cellElements : [this.host];
        const names = this.cellNames;
        hosts.forEach((host, index) => {
            const name = names[index] || this.cellSymbols[index]
                || this.localName || this.options.name || '';
            updateChartWatermark(host, {
                on: this._cellSnapshot(index).watermark,
                mode: this.watermarkMode,
                code: name, name,
            });
        });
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
        const book = { bids: data.bids || [], asks: data.asks || [] };
        // ★ 实时图 / 其它合约的盘口不能刷本地图表的买卖盘 ✓
        if (this._isStaleBook(data)) return;
        // 带 `cell` → 只刷那一格的买卖盘（按格订阅推过来的 ✓）
        if (typeof cell === 'number' && Number.isFinite(cell)) {
            this.setTicketBook(book, cell);
            return;
        }
        this.book.setBook(data);
        this.sideRail?.setCurrent?.(
            String(data.symbol || this.options.symbol || ''),
            String(this.options.name || ''),
            (data.info || {}) as Record<string, unknown>);
        this.setTicketBook({ ...book, symbol: String(data.symbol || '') });
        // 买卖盘价格跟买一/卖一走，不填最新价 ✓
    }

    /**
     * 持仓线：**多头 / 空头分别画**（期货锁仓时两条腿同时存在 ✓）。
     * 没有持仓 → 全部移除；开关由「设置 → 图表配置 → 持仓线」控制。
     */
    /** 每格最近一次的持仓（切换持仓线开关时逐格重画 ✓） */
    private readonly lastPositions = new Map<number, {
        long?: PosSide | null; short?: PosSide | null }>();

    /**
     * **价格闸门**（v1.3.7-111，同实时图表）：线的价格必须落在当前 CSV 的
     * 价格带里，否则不画 / 立刻撤 —— 换数据集时旧合约的线不会再压扁新图 ✓
     */
    private _priceBand(cell = 0): [number, number] | null {
        const bars = (this.cellBars[cell] && this.cellBars[cell].length
            ? this.cellBars[cell] : (cell === 0 ? this.bars : [])) || [];
        let low = Number.POSITIVE_INFINITY;
        let high = Number.NEGATIVE_INFINITY;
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

    private _priceFits(price: number, cell = 0, margin = 0.5): boolean {
        const band = this._priceBand(cell);
        if (!band) return true;
        const value = Number(price);
        if (!Number.isFinite(value) || value <= 0) return false;
        const [low, high] = band;
        return value >= low * (1 - margin) && value <= high * (1 + margin);
    }

    /** 撤掉所有「价格不属于当前数据集」的线 ✓ */
    pruneForeignLines(): void {
        let dropped = 0;
        for (const [cell, bucket] of [...this.positionLinesByCell]) {
            const keep: typeof bucket = [];
            for (const item of bucket) {
                if (this._priceFits(item.price, cell)) {
                    keep.push(item);
                } else {
                    try { item.line.detach(); } catch { /* ignore */ }
                    dropped += 1;
                }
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
        const orders: typeof this.orderLines = [];
        for (const item of this.orderLines) {
            if (this._priceFits(item.price, item.cell)) {
                orders.push(item);
            } else {
                try { item.line.detach(); } catch { /* ignore */ }
                item.badge.remove();
                dropped += 1;
            }
        }
        this.orderLines.length = 0;
        this.orderLines.push(...orders);
        const alerts: typeof this.alertLines = [];
        for (const item of this.alertLines) {
            if (this._priceFits(item.price, 0)) {
                alerts.push(item);
            } else {
                try { item.line.detach(); } catch { /* ignore */ }
                item.badge.remove();
                dropped += 1;
            }
        }
        this.alertLines.length = 0;
        this.alertLines.push(...alerts);
        if (dropped) {
            this.positionKey = '';
            this._placePositionBadge?.();
            this.sideRail?.refreshObjectsIfOpen?.();
            console.info(`[local-chart] 撤掉 ${dropped} 条不属于当前数据集的线`);
        }
    }

    /** 一次性清掉所有线（换数据集 / 关页用 ✓） */
    clearAllLines(): void {
        this.hidePositionLine();
        this._clearOrderLines();
        this._clearAlertLines();
        this.positionLinesByCell.clear();
        this.orderItemsByCell.clear();
        this.alertLines.length = 0;
        this.lastPositions.clear();
        this.positionKey = '';
        this.positionBadges.forEach((badge) => badge.remove());
        this.positionBadges = [];
        this.element.querySelectorAll(
            '.desk-pos-badge, .desk-order-badge, .desk-alert-badge')
            .forEach((node) => node.remove());
        this.sideRail?.refreshObjectsIfOpen?.();
    }

    setPosition(payload: { long?: PosSide | null; short?: PosSide | null },
                cell?: number): void {
        const ticketCell = typeof cell === 'number' ? cell : 0;
        this.lastPositions.set(ticketCell, payload);
        // ★ 每格自己的买卖盘都更新（以前只喂格 1 → 其它格「平仓」标签永远不出来 ✗）
        this._setTicketPosition(payload, ticketCell);

        // ★ 多布局：指定格子时临时切到那一格的 handler，画完再切回 ✓
        const saved = this.handler;
        const target = (typeof cell === 'number')
            ? (this.cells[cell] || null) : null;
        if (target) this.handler = target;
        try {
            this._applyPositionLine(payload, typeof cell === 'number' ? cell : 0);
        } finally {
            if (target) this.handler = saved;
        }
        this.sideRail?.refreshObjectsIfOpen?.();
    }

    /** 真正画持仓线（`setPosition` 内部用 ✓） */
    private _applyPositionLine(payload: {
        long?: PosSide | null; short?: PosSide | null }, cell = 0): void {
        this.hidePositionLine(cell);
        if (!this._cellSnapshot(cell).positionLine || !this.handler) return;
        const tail = (this.cellBars[cell] || []).slice(-1)[0] as
            { close?: number } | undefined;
        const fallback = Number(tail?.close) || 0;
        const sides = [payload.long, payload.short].filter(
            (side): side is PosSide => !!side && !!side.volume
                && (Number(side.avg) > 0 || fallback > 0))
            // ★ v1.3.7-111：价格不在当前数据集区间 → 不画（换 CSV 的残留 ✗）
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
                    lineStyle: 2 as never,          // dashed
                    width: 1,
                    text,
                    // 标签用图内左侧色块（不画在价格轴里 ✓）
                    axisLabelVisible: false,
                    labelVisible: false,
                },
                null,
            );
            try {
                const series = this.handler.series as unknown as
                    { attachPrimitive: Function };
                series.attachPrimitive(line);
                const bucket = this.positionLinesByCell.get(cell) || [];
                bucket.push({ side: short ? 'short' : 'long', line,
                              price: avg });
                this.positionLinesByCell.set(cell, bucket);
                keys.push(`${side.side}${side.volume}${avg}`);
                // ★ 标签绑在**持仓所在那一格**（cell），不再放到整页左侧 ✗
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

    /** 当前持仓线标识（多空两条时用 `|` 连接）—— 便于调试/去重 ✓ */
    get positionLineKey(): string {
        return this.positionKey;
    }

    /** 新增一个**图内**持仓标签（带所属格子 / 原始文字 ✓） */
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
        const symbol = this.cellSymbols[cell] || this.tradeSymbol
            || this.localName || this.options.symbol;
        const side = badge.dataset.side === 'short' ? '空' : '多';
        const volume = Math.max(0, Math.round(Number(badge.dataset.volume)));
        openBadgeMenu(event, [{
            label: `市价平仓（${side} ${volume || ''} 手）`,
            run: () => this._lineAction('position_line', 'close',
                { cell, symbol, side, volume }),
        }]);
    }

    /**
     * 缩放 / 拖动 / 改窗口 → 重排本格左侧的持仓线 / 挂单线 / 预警线标签 ✓
     *
     * 本地图表以前只在数据到达 / 持仓补丁时摆一次；缩放后水平线的
     * `priceToCoordinate()` 变了，但 DOM 标签还停在旧高度（用户 2026-12-13
     * 实测：本地图表的预警线 / 挂单线不跟随缩放，实时图表正常 ✗）。
     */
    private _bindLineBadges(cell = 0): void {
        // ★ 统一跟踪：横向缩放 + 价格轴拖拽/纵向缩放 + 窗口 resize ✓
        this._bindLineBadgeEvents(cell);
    }

    /**
     * 把持仓色块放到**对应格子**的左侧（跟着均线高度 ✓）
     *
     * 关键修复：
     * * 每格用自己的 `pane` / `priceToCoordinate`（以前全用 `cells[0]`，
     *   第二格的持仓线/标签会跑到整页左下角 ✗）；
     * * 均价在可视区间外（持仓很久 / 回放价格跑远）→ 标签**贴到该格上沿 /
     *   下沿**并带 ↑/↓，用户始终能看到「多/空几手」；线本身仍在均价处。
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
                    // 均价在可视区间**上方** → 贴上沿 + ↑
                    const label = badge.querySelector('.desk-badge-label') as HTMLElement | null;
                    (label || badge).textContent = `↑ ${text}`;
                    badge.style.top = `${paneRect.top - hostRect.top
                        + 4 + topOffset}px`;
                    topOffset += 20;
                } else if (y > paneRect.height) {
                    // 均价在可视区间**下方** → 贴下沿 + ↓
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

    private hidePositionLine(cell = 0): void {
        // ★ 只删**这一格**的标签；另一格的持仓线/标签不能被顺带清掉 ✗
        this.positionBadges = this.positionBadges.filter((badge) => {
            if (Number(badge.dataset.cell) !== cell) return true;
            badge.remove();
            return false;
        });
        for (const item of (this.positionLinesByCell.get(cell) || [])) {
            try {
                item.line.detach();
            } catch {
                /* ignore */
            }
        }
        this.positionLinesByCell.delete(cell);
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
        this._renderOrderLines();
        this.sideRail?.refreshObjectsIfOpen?.();
    }

    /** 未成交委托（挂单）→ 每条一条虚线 + 左侧色块（参考持仓线 ✓）
     *
     * ``cell`` = 多布局格号（每格只画自己那个数据的挂单 ✓）
     */
    setOrders(items: Array<Record<string, unknown>>, cell = 0): void {
        this.orderItemsByCell.set(Math.max(0, Number(cell) || 0),
                                  Array.isArray(items) ? items : []);
        this._renderOrderLines();
        this.sideRail?.refreshObjectsIfOpen?.();
    }

    private _renderOrderLines(): void {
        this._clearOrderLines();
        for (const [cell, items] of this.orderItemsByCell) {
            if (!this._cellSnapshot(cell).orderLine) continue;
            const handler = this.cells[cell];
            if (!handler) continue;
            for (const item of items) {
                const price = Number(item.price);
                if (!Number.isFinite(price) || price <= 0) continue;
                // ★ v1.3.7-111：不属于当前数据集的挂单线不画
                if (!this._priceFits(price, cell)) continue;
                const side = String(item.side || '买');
                // ★ 平仓委托 → 平仓线（橙色 + 「平仓」字样），成交后自动消失 ✓
                const offset = String(item.offset || '开');
                const isClose = offset.startsWith('平');
                const color = isClose ? '#ffb74d'
                    : (side === '卖' ? '#ef5350' : '#26a69a');
                const line = new HorizontalLine(
                    { time: null, logical: 0 as never, price },
                    {
                        lineColor: color,
                        lineStyle: 2 as never,      // dashed（同持仓线 ✓）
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
                    + price.toFixed(this.localDecimals);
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
                    this.cellSymbols[cell] || this.tradeSymbol
                    || this.localName || this.options.symbol);
                addBadgeAction(badge, (event) => {
                    this._openOrderBadgeMenu(item, cell, event);
                });
                this.element.appendChild(badge);
                this.orderLines.push({ cell, line, badge, price, item });
            }
        }
        this._placeOrderBadges();
    }

    private _openOrderBadgeMenu(item: Record<string, unknown>, cell: number,
                                event: MouseEvent): void {
        const symbol = this.cellSymbols[cell] || this.tradeSymbol
            || this.localName || this.options.symbol;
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

    private _placeOrderBadges(): void {
        if (!this.orderLines.length) return;
        const hostRect = this.element.getBoundingClientRect();
        for (const item of this.orderLines) {
            const cell = this.cells[item.cell] as unknown as {
                series?: { priceToCoordinate?: (p: number) => number | null };
                chart?: { panes?: () => Array<{ getHTMLElement?: Function }> };
            } | undefined;
            const pane = cell?.chart?.panes?.()?.[0]?.getHTMLElement?.();
            const paneRect = pane?.getBoundingClientRect();
            const y = cell?.series?.priceToCoordinate?.(item.price);
            if (y === null || y === undefined || !paneRect) {
                item.badge.style.display = 'none';
                continue;
            }
            item.badge.style.left = `${paneRect.left - hostRect.left + 8}px`;
            item.badge.style.top = `${paneRect.top - hostRect.top + y - 9}px`;
            item.badge.style.display = '';
        }
        this._stackLineBadges();
    }

    private _clearOrderLines(): void {
        for (const item of this.orderLines) {
            try {
                item.line.detach();
            } catch {
                /* ignore */
            }
            item.badge.remove();
        }
        this.orderLines = [];
    }

    /**
     * 左侧色块防重叠：持仓线 / 预警线 / 挂单线价格接近时依次往下让 ✓
     */

    // ------------------------------------------------------------ 预警线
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
        for (const item of this.localAlerts) {
            const symbol = String(item.symbol || '');
            if (symbol && symbol !== this.options.symbol) continue;
            if (item.line === false) continue;
            if (String(item.kind || '') === 'drawing') continue;
            const price = Number(item.price);
            if (!Number.isFinite(price) || price <= 0) continue;
            // ★ v1.3.7-111：不属于当前数据集的预警线不画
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
            // ★ 同上：标签带触发条件（穿过 / 上穿 / 下穿 ✓）
            const cross = String(
                (item as { cross?: string }).cross || '穿过');
            const stateText = ct(fired ? '已触发' : '预警');
            const crossText = ct(cross);
            const text = `${stateText} ${crossText} ${price.toFixed(
                this.localDecimals)}`;
            badge.textContent = text;
            badge.dataset.cross = cross;
            badge.title = item.message ? String(item.message) : text;
            badge.style.borderColor = color;
            badge.style.color = color;
            badge.dataset.price = String(price);
            badge.dataset.id = String(item.id ?? '');
            badge.dataset.cross = cross;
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

    /**
     * 请求切换某格周期：**不乐观更新**，只有后端重采样成功并推回
     * `local_kline` 后才真正切换；失败由后端 toast 提醒，当前周期保持不变 ✓
     */
    setCellCycle(cell: number, cycle: number): void {
        const index = Math.max(0, Math.min(Number(cell) || 0,
            Math.max(0, this.cells.length - 1)));
        const value = Math.round(Number(cycle) || 0);
        if (!(value > 0)) return;
        if (value === this.cycleOfCell(index)) return;
        const base = this._localBaseCycle(index);
        if (base <= 0) {
            this.toast('本地图表还没有加载数据，无法切换周期');
            return;
        }
        if (value < base) {
            this.toast(`不能切换到 ${this._cycleText(value)}：`
                + `本地数据最小周期为 ${this._cycleText(base)}`);
            return;
        }
        const symbol = this.symbolForCell(index)
            || this.localName || this.options.symbol || '';
        if (!symbol) {
            this.toast('本地图表还没有加载数据，无法切换周期');
            return;
        }
        if (this.options.onCommand) {
            this.options.onCommand('set_cycle', {
                cycle: value, cell: index, symbol, name: symbol,
                page: this.pageId, local: true,
            });
            return;
        }
        this.options.onCycleChange?.(value);
    }

    setCycle(cycle: number): void {
        this.cycle = cycle;
        this.cycleLabel.textContent = this._cycleText(cycle);
        this._syncChartFavoritesToolbar?.();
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
        const cell = Math.max(0, Math.min(Number(this.activeCell) || 0,
            Math.max(0, this.cells.length - 1)));
        const base = this._localBaseCycle(cell);
        const current = this.cycleOfCell(cell);
        const pick = (value: number) => this.setCellCycle(cell, value);
        const items: MenuItem[] = [
            { label: '＋ 添加自定义周期…', run: () => this._promptCycle() },
        ];
        for (const group of CYCLE_GROUPS) {
            items.push({
                label: group.label,
                separator: group.label === '秒',
                submenu: group.items.map((item) => {
                    const selected = item.value === current;
                    const disabled = base <= 0 || item.value < base;
                    return {
                        label: item.label,
                        selected,
                        disabled,
                        title: disabled && base > 0
                            ? `低于本地数据周期（${this._cycleText(base)}），不可用`
                            : undefined,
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

    /** 自定义周期（秒；也认 `5分` / `2时` / `3天` 这种写法 ✓） */
    private _promptCycle(): void {
        const cell = Math.max(0, Math.min(Number(this.activeCell) || 0,
            Math.max(0, this.cells.length - 1)));
        const text = window.prompt(
            ct('自定义周期（数字=秒；也可写 5分 / 2时 / 3天 / 1周）'),
            String(this.cycleOfCell(cell)));
        if (!text) return;
        const value = parseCycle(text);
        if (!value) {
            this.toast('周期要大于 0（例：90 / 5分 / 2时 / 3天）');
            return;
        }
        this.setCellCycle(cell, value);
    }

    /** 显示范围（`0` = 全部 ✓；本地预览时先补全完整历史再定位） */
    setRange(bars: number): void {
        const cell = Math.max(0, Math.min(Number(this.activeCell) || 0,
            Math.max(0, this.cells.length - 1)));
        const target = (this.cellBars[cell] || []).length
            || this.bars.length;
        if (!target) return;
        if (bars > 0) {
            if (this._cellAppliedCount(cell) < target) {
                this._loadFullHistory(cell);
            }
            this._setCellVisibleBars(cell, bars);
        } else {
            this.fitAllBars(cell);
        }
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

    /** 每格图例标题（`#1 l2609_60`）→ 加载 / 切换数据后立即刷新 ✓ */
    private _updateLegendTitle(cell = 0): void {
        const title = this.cellLegendTitles[cell];
        if (!title) return;
        const symbol = this.cellSymbols[cell] || this.options.symbol;
        title.textContent = this.cells.length > 1
            ? `#${cell + 1} ${symbol}` : symbol;
    }

    /** 十字线移动 → TradingView 指标线数值跟随该根 K 线 ✓ */

    /** K 线信息一行：图标 + 合约 + 周期 + 市场 + 日期 / OHLC / 量 / 涨跌 ✓ */
    private _klineInfoHtml(cell: number, data: any,
                           param?: any): string {
        const symbol = this.cellSymbols[cell] || this.options.symbol || '';
        const tail = symbol.split('.').pop() || symbol;
        const name = this.cellSymbols[cell] || this.localName
            || this.options.name || tail;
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



    /** 应用首屏 desk.css（`desk.html` 里延迟切换 media=all ✓） */
    private _applyDeskCss(): void {
        try {
            const apply = (window as unknown as {
                __deskApplyCss?: () => boolean;
            }).__deskApplyCss;
            if (typeof apply === 'function') apply();
        } catch { /* 测试环境忽略 */ }
    }

    /** 首帧只显示外壳，LWC 建格拆到下一帧（避免启动后再卡一个 60ms+ 任务）✓ */
    private _scheduleMount(): void {
        if (this.mountScheduled) return;
        this.mountScheduled = true;
        const raf = (globalThis as unknown as {
            requestAnimationFrame?: (cb: () => void) => number;
        }).requestAnimationFrame;
        const run = (): void => {
            this.mountScheduled = false;
            this.mountFrame = undefined;
            if (this.attached) return;
            if (!this.element || this.element.style.display === 'none') return;
            this.mount();
        };
        if (typeof raf === 'function') {
            // ★ 两帧：第一帧让页面壳 + 首屏 CSS 完成布局/绘制，第二帧再建 LWC 格子 ✓
            this.mountFrame = raf(() => {
                this.mountFrame = undefined;
                if (this.attached || !this.element
                        || this.element.style.display === 'none') {
                    this.mountScheduled = false;
                    return;
                }
                this._applyDeskCss();
                this.mountFrame = raf(run);
            });
        } else {
            this._applyDeskCss();
            run();
        }
    }

    show(): void {
        this.element.style.display = '';
        if (!this.attached) {
            this._scheduleMount();
            return;
        }
        this.resize();
    }

    hide(): void {
        this.element.style.display = 'none';
        this.sprite?.close();
    }
}

/** 公共方法来自 chart-page-shared.ts（原型注入；两页特有逻辑仍各自独立 ✓） */
export interface LocalChartPage extends ChartSharedMethods {}
installChartPageSharedMethods(LocalChartPage.prototype);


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
