/** 公共图表引擎 barrel：ChartPage / LocalChartPage 共享的底层模块 ✓
 * 由 `desk-chart-core.js` 挂到全局 `DeskChartCommon`；两个页面包通过
 * Rollup external 复用同一份运行时代码（页面类本身仍各自独立）✓ */
export { Drawing, InteractionState } from '../drawing/drawing';
export { chartT } from './i18n/chart-dict';
export {
    defaultOptions, getAllToolDrawingDefaults, getDrawingDefaults,
    getDrawingDefaultsFor, getToolDrawingDefaults, normalizeDrawingDefaults,
    replaceToolDrawingDefaults, saveDrawingDefaults, saveToolDrawingDefaults,
} from '../drawing/options';
export {
    DrawingPaneRenderer, TwoPointDrawingPaneRenderer,
} from '../drawing/pane-renderer';
export {
    DrawingPaneView, TwoPointDrawingPaneView,
} from '../drawing/pane-view';
export { setLineStyle } from '../helpers/canvas-rendering';
export {
    applyDrawingPatch, diffDrawingItems, newDrawingId,
} from '../drawing/document';
export { mapDrawingsToSymbol } from '../drawing/cross-symbol';
export {
    lineIntersection, magnetRange, magnetSnap, normalizeMagnetMode,
    normalizeMagnetTarget,
} from '../drawing/magnet';
export {
    filterItemsForSync, mergeSyncScopeItems, normalizeSyncFilter,
} from '../drawing/sync-scope';
export { Handler } from '../general/handler';
export { EYE_CLOSED, EYE_OPEN, GEAR } from '../general/legend';
export { HorizontalLine } from '../horizontal-line/horizontal-line';
// 低频对话框（预警 / 指标选择器 / 模板 / 商品搜索）走懒加载代理：
// 真实实现拆到 desk-chart-dialogs.js，首次打开才下载 ✓
export { AlertDialog, IndicatorPicker, KeyboardSprite, SymbolSearch, TemplatePicker } from './chart-dialogs-lazy';
export { ensureStyle } from '../panels/emit';
export type { SearchItem } from '../panels/symbol-search';
// 大控件（账户面板 / 二级报价 / 比较商品）按需加载（desk-chart-widgets.js）✓
export {
    AccountDock, QuotePanel, CompareSeries,
    prefetchChartDock, prefetchChartBook, prefetchChartCompare,
} from './chart-widgets-api';
export type { AccountPayload } from './account-dock';
export { ANNOTATION_META, IMAGE_BASE_WIDTH, annotationLabel, createAnnotationNode, openMarkerMenu } from './chart-annotations';
export type { AnnotationPick } from './chart-annotations';
export { cloneChartSettings, globalDefaultsFromSettings } from './chart-cell-settings';
export {
    DEFAULT_PANE_RATIO, PANE_RATIOS, normalizePaneRatio,
} from './chart-pane-ratio';
// 右键菜单本体已移到 chart-extras chunk（首次右键按需加载）；核心只留代理 ✓
export { showChartContextMenu } from './chart-extras-api';
export type { ChartWatchMenuSpec } from './chart-context-menu';
export {
    addLocalFavorite, addManyToGroup, addToGroup, allGroups, createGroup,
    customGroups, deleteGroup, favorites, groupSymbols, isFavorite,
    isLocalFavorite, localFavoriteSettings, localFavorites,
    removeFromGroup, removeManyFromGroup, removeLocalFavorite,
    renameGroup, reorderGroup, reorderLocalFavorites,
    setLocalFavoriteSettings, toggleFavorite, toggleLocalFavorite,
    watchSourceOf, WATCH_EVENT, writableGroups,
} from './watch-store';
export type { LocalFavoriteSettings } from './watch-store';
export { MARKER_ICON_GROUPS, MARKER_STICKERS, glyphIconSvg, iconBaseSize, iconChoiceFields, iconKindOfRecord, iconValueOfRecord, stickerDataUrl } from './chart-icon-catalog';
export type { ChartIconChoice, ChartIconKind } from './chart-icon-catalog';
export { defaultChartExtra, defaultChartSettingsSnapshot, loadChartSettingsTemplates, normalizeChartExtra, normalizeChartSettingsSnapshot, saveChartSettingsTemplates, colorWithOpacity, gridStyleValue, priceModeValue } from './chart-settings';
export type { ChartExtraSettings, ChartSettingsSnapshot } from './chart-settings';
export { CHART_KINDS, createChartSeries, heikinAshiBars, isMainCandleKind, volumeCandleData } from './chart-types';
export { isBrickChartKind, projectChartBars, defaultProjectionBox } from './chart-projection';
export { chartTypeIcon, chartTypeIconSet, chartTypeIconMode, CHART_TYPE_ICON_KINDS } from './chart-type-icons';
export type { BrickKind, ProjectedBar, ChartProjectionOptions } from './chart-projection';
export { CROSSHAIR_MODES, MARKER_POSITIONS, MARKER_SHAPES, chartBackgroundOptions, crosshairModeValue, defaultChartView, loadMarkerStore, markerSettingKey, normalizeChartView, normalizeMarkerStore, isMarkerIconRecord, removeMarkerIcons, removeMarkersKeepIcons, saveMarkerStore } from './chart-view';
export type { ChartViewSettings, MarkerPick, MarkerRecord } from './chart-view';
export { updateChartWatermark, watermarkMode } from './chart-watermark';
export {
    dataQualityDetail, dataQualitySummary, normalizeDataQuality,
} from './chart-data-quality';
export type { DataQuality } from './chart-data-quality';
export { DEFAULT_COMPARE_CANDLE_STYLE, alignCompareBarsToMain, clipReplayCompareBars, compareLegendHtml, compareSymbolBlockReason, filterCompareCandidates, normalizeCompareCandleStyle } from './compare-core';
export type { ComparePayload } from './compare-core';
export { crosshairOptions } from './crosshair';
export type { ExportRow } from './export-history';
export { ICON_BELL, ICON_CAMERA, ICON_DEPTH, ICON_LINK, ICON_ORDER_BOOK, ICON_PANEL, ICON_PAUSE, ICON_PENCIL, ICON_STEP, ICON_PLAY, ICON_REWIND, ICON_REDO, ICON_TRASH, ICON_CODE, ICON_COMPARE, ICON_UNDO } from './icons';
export { IndicatorLayer } from './indicator';
export type { IndicatorLine, IndicatorPayload } from './indicator';
export type { GroupLine } from './indicator-group-settings';
export { dedupeIndicatorItems } from './indicator-key';
export { groupIndicatorLines, filterIndicatorGroupsForPane, renderIndicatorLegend, indicatorLineLabel, indicatorLineValue, latestValueText } from './indicator-label';
export type { IndicatorGroup } from './indicator-label';
export { closeIndicatorMenu } from './indicator-menu';
export type { ParamMeta, IndicatorStyleState } from './indicator-settings';
export { isTypingTarget } from './typing-target';
export type { SpriteItem } from './keyboard-sprite';
export { formatKlineInfo } from './kline-info';
export { LayoutManager, LayoutParamsDialog, SaveLayoutDialog, StrategyManager } from './chart-extras-api';
// ChartPage / LocalChartPage 逐字相同的公共方法（原型注入，核心包只打包一份 ✓）
export {
    chartPageSharedMethods, installChartPageSharedMethods,
    LOCAL_PREVIEW_BARS, TABLE_HOVER_IDLE_MS, shouldPreviewLocalBars,
    // ★ 布局菜单的 `  🎨浅色` 徽标（页面包 external 引用 DeskChartCommon，
    //   不 re-export 的话 `layoutThemeTag is not a function` ✗）
    layoutThemeTag,
} from './chart-page-shared';
export type { ChartSharedMethods } from './chart-page-shared';
export { layoutIconSvg, openLayoutPicker } from './layout-picker';
export { addBadgeAction, openBadgeMenu } from './line-badge-actions';
export { markerNodeSignature } from './marker-layer';
export type { MarkerCategory, MarkerNodeEntry } from './marker-layer';
export {
    closeMenu, menuOpen, showMenu, showMenuBelow, showMenuRight,
    showMenuTopRight,
} from './menu';
// ★ 形态比例读数（谐波 / 头肩 / 艾略特）：toolbox 包按 external 走这个
//   barrel → 不 re-export 的话 `DeskChartCommon.isPatternMetricsType`
//   是 undefined → 抛 `t.isPatternMetricsType is not a function` ✗
//   （用户 2026-12-24）
export {
    PATTERN_METRIC_TYPES, findSwingPivots, formatPatternPrice,
    isPatternMetricsType, patternMetrics, patternValidationReport,
} from '../shapes/pattern-metrics';
export type {
    PatternMetrics, PatternPoint, PatternRatio,
} from '../shapes/pattern-metrics';
export type { MenuItem } from './menu';
export { PageHistory, UNDOABLE_CHART_COMMANDS } from './page-history';
export type { PageHistorySnapshot } from './page-history';

export { createPricePlusButton, openPriceLineMenu } from './price-line-menu';
export type { PriceLineOrder } from './price-line-menu';
export type { BookData } from './quote-panel';
export { REPLAY_SEEKS, REPLAY_SPEEDS, Replay } from './replay';
export type { ReplayBar } from './replay';
export { replayCycleOptions } from './replay-cycle';
export { observeResize, scheduleResize, scheduleResizeWithRetry } from './resize-scheduler';
export { scheduleFrame, setHtmlIfChanged, setStyle } from './schedule-frame';
// ★ 所有 theme 导出都挂到 DeskChartCommon：按需 chunk（chart-extras/settings/layout）
// 把 `./theme` external 到该全局，缺 pickerPalette 会导致指标设置弹窗打不开 ✗
export * from './theme';
export { TicketBar } from './ticket-bar';
export { getToolboxOn, setToolboxOn, TOOLBOX_KEY_REALTIME, TOOLBOX_KEY_LOCAL } from './tool-state';
// VP 自绘层只在成交量分布指标出现时才有用 → 按需加载（desk-chart-vp.js）✓
export { VpOverlay, prefetchChartVp } from './chart-vp-api';
// 画线工具箱 chunk（desk-chart-toolbox.js）按需加载 / 悬停预取 ✓
export { prefetchHandlerToolBox } from './chart-toolbox-lazy';

// 低频对话框 / 设置面板：核心包只保留懒加载代理（首次交互才加载
// desk-chart-extras.js ✓）
export {
    openBackgroundDialog, openChartIconPicker, openChartSettings,
    openCompareCandleDialog, openIndicatorAlertDialog,
    openIndicatorGroupSettings, openIndicatorSettings, openMarkerDialog,
    openOrderModifyDialog, openParamPopover, showExportHistory,
    prefetchChartExtras, prefetchChartLayout, prefetchChartSettings,
} from './chart-extras-api';
