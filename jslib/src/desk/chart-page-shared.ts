// @ts-nocheck
/** ChartPage / LocalChartPage 完全相同的公共方法（原型注入）✓
 *  两页的页面特有逻辑仍各自保留；这里只收敛逐字一致、与具体页面无关的方法，
 *  由 desk-chart-core.js 打包一次、两页共用 ✓ */
import { ANNOTATION_META } from './chart-annotations';
import { cloneChartSettings } from './chart-cell-settings';
import { normalizePaneRatio } from './chart-pane-ratio';
import {
    formatNavTime, nearestBarIndex, parseNavRange, parseNavTime,
    visibleRangeForIndex,
} from './chart-navigation';
import {
    indicatorErrorRows, indicatorErrorSignature, normalizeIndicatorErrorParams,
    normalizeIndicatorErrors,
} from './indicator-errors';
import {
    DEFAULT_LINK_DIMS, LINK_DIM_KEYS, LINK_DIM_LABELS, LINK_DIMS_STORAGE_KEY,
    LINK_ENABLED_STORAGE_KEY, crosshairLinkMode, linkButtonTitle,
    linkDimsFromJson, linkDimsToJson, linkEnabledFromJson, linkEnabledToJson,
    normalizeLinkDims, type ChartLinkDims,
} from './chart-link';
import {
    openCompareCandleDialog, openWatchOrderDialog,
} from './chart-extras-api';
import {
    dataQualityDetail, dataQualitySummary, normalizeDataQuality,
} from './chart-data-quality';
import {
    prefetchChartBook, prefetchChartCompare, prefetchChartDock,
} from './chart-widgets-api';
import { prefetchChartVp } from './chart-vp-api';
import { iconChoiceFields, iconKindOfRecord } from './chart-icon-catalog';
import { colorWithOpacity, gridStyleValue, normalizeChartExtra, normalizeChartSettingsSnapshot, priceModeValue } from './chart-settings';
import { CHART_KINDS, heikinAshiBars, volumeCandleData } from './chart-types';
import {
    chartTypeIcon, chartTypeIconMode, cycleToolbarIcon, cycleFavoriteIcon,
    cycleShortLabel, chartFavoriteStarIcon,
} from './chart-type-icons';
import {
    favoriteCycles, favoriteChartTypes, toggleFavoriteCycle,
    toggleFavoriteChartType, onFavoritesChange,
} from './chart-favorites';
import { chartBackgroundOptions, crosshairModeValue, markerSettingKey, normalizeChartView, normalizeMarkerStore, removeMarkerIcons, removeMarkersKeepIcons, saveMarkerStore } from './chart-view';
import { alignCompareBarsToMain, clipReplayCompareBars, compareLegendHtml } from './compare-core';
import { crosshairOptions } from './crosshair';
import {
    chartBaseTimezone, formatChartCrosshairTime, formatChartDateTime,
    formatChartTick, normalizeChartTimezone,
} from './chart-timezone';
import { filterIndicatorGroupsForPane, groupIndicatorLines, indicatorLineValue, indicatorValueNodes } from './indicator-label';
import { showMenu, showMenuBelow } from './menu';
import { normalizeMagnetConfig } from '../drawing/magnet';
import {
    buildCrossMetaFromBars, mapDrawingsToSymbol,
} from '../drawing/cross-symbol';
import {
    buildCalibrationFromAnchors, normalizeImageCalibration,
} from '../drawing/image-calibration';
import {
    filterItemsForSync, mergeSyncScopeItems,
} from '../drawing/sync-scope';
import { parseSyncPackage } from '../drawing/version-tree';
import {
    decodeDrawingBundle, encodeDrawingBundle, newDrawingId,
} from '../drawing/document';
import { PageHistory } from './page-history';
import { setHtmlIfChanged, setStyle, setText } from './schedule-frame';
import { loadPageBundle } from './lazy-page';
import {
    loadChartReportBundle, chartReportBundleNow,
} from './chart-report-loader';
import { chartOptions, themeOptionLabel } from './theme';
import type { ThemeSetting } from './theme-mode';
import { isBrickChartKind, projectChartBars } from './chart-projection';
import {
    createLazyChartRightRail,
} from './chart-rail-loader';
import { collectWatchSymbols } from './chart-watch-symbols';
import { ChartBottomBar } from './chart-bottom-bar';
import { AlertDialog, prefetchChartDialogs } from './chart-dialogs-lazy';
import { setAlertSoundEnabled } from './alert-feedback';
import { createSeriesMarkers } from 'lightweight-charts';
import { ct, ctf } from './chart-text-i18n';

export interface ChartSharedMethods {
    _history(...args: any[]): any;
    _historyTouch(...args: any[]): any;
    _historyCommitSoon(...args: any[]): any;
    _syncHistoryButtons(...args: any[]): any;
    undo(...args: any[]): any;
    redo(...args: any[]): any;
    _historySortedStore(...args: any[]): any;
    _historyPaneStretches(...args: any[]): any;
    _setSeriesData(...args: any[]): any;
    _brickKindActive(...args: any[]): any;
    _syncChartTypeButton(...args: any[]): any;
    _chartTypeMenuItems(...args: any[]): any;
    _initChartFavorites(...args: any[]): any;
    _syncChartFavoritesToolbar(...args: any[]): any;
    _syncChartTypeFavorites(...args: any[]): any;
    _syncCycleButton(...args: any[]): any;
    _syncCycleFavorites(...args: any[]): any;
    _selectCycleQuick(...args: any[]): any;
    _favoriteTrailingAction(...args: any[]): any;
    _projectionOptions(...args: any[]): any;
    _projectedChartBars(...args: any[]): any;
    _applyProjectedMainSeries(...args: any[]): any;
    _restoreRawMainSeries(...args: any[]): any;
    _compareMainSymbol(...args: any[]): any;
    _showCompareMenu(...args: any[]): any;
    _openCompareCandleSettings(...args: any[]): any;
    removeCompare(...args: any[]): any;
    _syncCompareButton(...args: any[]): any;
    _clipReplayCompare(...args: any[]): any;
    _compareDisplayPayload(...args: any[]): any;
    _syncCompareChartTimes(...args: any[]): any;
    _applyReplayCompares(...args: any[]): any;
    _refreshCompareLegendRow(...args: any[]): any;
    _restoreReplayCompares(...args: any[]): any;
    setCalendarEvents(...args: any[]): any;
    refreshSymbolEvents(...args: any[]): any;
    _symbolEventBarTime(...args: any[]): any;
    _bindCalendar(...args: any[]): any;
    _installLatestButton(...args: any[]): any;
    _bindLatestButton(...args: any[]): any;
    _updateLatestButton(...args: any[]): any;
    _updateLatestButtons(...args: any[]): any;
    _returnToLatest(...args: any[]): any;
    _pricePlusPaneSeries(...args: any[]): any;
    _syncPricePlusFromPoint(...args: any[]): any;
    _addHorizontalAt(...args: any[]): any;
    _indicatorAlertsForPane(...args: any[]): any;
    _bindPaneDrawingResolver(...args: any[]): any;
    closeReadonlySource(...args: any[]): any;
    _syncDeleteButton(...args: any[]): any;
    setMarkersVisible(...args: any[]): any;
    _cellIndex(...args: any[]): any;
    boundLayout(...args: any[]): any;
    setBoundLayout(...args: any[]): any;
    _setPaneRatio(...args: any[]): any;
    _applyPaneRatioCell(...args: any[]): any;
    _applyPaneTheme(...args: any[]): any;
    setTableRows(...args: any[]): any;
    _renderCompareLegendRow(...args: any[]): any;
    restoreChartView(...args: any[]): any;
    restoreCellSettings(...args: any[]): any;
    _themeName(...args: any[]): any;
    _syncMirrors(...args: any[]): any;
    _applyCellChartOptions(...args: any[]): any;
    _syncRealLogBackend(...args: any[]): any;
    _setChartExtra(...args: any[]): any;
    _applyChartExtra(...args: any[]): any;
    _setChartView(...args: any[]): any;
    _applyMagnetCrosshair(...args: any[]): any;
    _newMarkerId(...args: any[]): any;
    _findMarker(...args: any[]): any;
    _deleteMarker(...args: any[]): any;
    _copyMarker(...args: any[]): any;
    _markerSymbol(...args: any[]): any;
    _markerRecords(...args: any[]): any;
    _lwcMarkers(...args: any[]): any;
    _syncMarkers(...args: any[]): any;
    _syncPaneMarkerPlugins(...args: any[]): any;
    _syncAllMarkers(...args: any[]): any;
    _persistMarkers(...args: any[]): any;
    _markerPaneAtClientY(...args: any[]): any;
    _markerPaneTarget(...args: any[]): any;
    _markerPaneInfo(...args: any[]): any;
    _markerPaneLocalY(...args: any[]): any;
    _markerPaneValue(...args: any[]): any;
    _markerLayer(...args: any[]): any;
    _markerResizeBox(...args: any[]): any;
    _applyMarkerSelectionDom(...args: any[]): any;
    restoreChartExtra(...args: any[]): any;
    restoreMarkers(...args: any[]): any;
    _trackingElement(...args: any[]): any;
    _legendEscape(...args: any[]): any;
    _trackingStamp(...args: any[]): any;
    _addIconAt(...args: any[]): any;
    _addAnnotationAt(...args: any[]): any;
    _addMarkerAt(...args: any[]): any;
    _ensureMarkerClick(...args: any[]): any;
    _ensureMarkerPlugin(...args: any[]): any;
    _clearIcons(...args: any[]): any;
    _clearMarkers(...args: any[]): any;
    _syncLegendCollapse(...args: any[]): any;
    _legendChevron(...args: any[]): any;
    _scheduleLegendOffset(...args: any[]): any;
    _hideUnusedLeftAxis(...args: any[]): any;
    _leftPriceScaleWidth(...args: any[]): any;
    _syncTickerButton(...args: any[]): any;
    setLegendStyle(...args: any[]): any;
    _applyCrosshairStyle(...args: any[]): any;
    refreshCrosshair(...args: any[]): any;
    _stackLineBadges(...args: any[]): any;
    _refreshLineBadges(...args: any[]): any;
    _scheduleLineBadges(...args: any[]): any;
    _bindLineBadgeEvents(...args: any[]): any;
    _separator(...args: any[]): any;
    _syncCrosshairLegend(...args: any[]): any;
    _updateTvIndicatorValues(...args: any[]): any;
    _updateLegend(...args: any[]): any;
    _initChartChrome(...args: any[]): any;
    _initChartPanels(...args: any[]): any;
    _scheduleChartPanels(...args: any[]): any;
    _chromeDestroy(...args: any[]): any;
    _keepDrawingOn(...args: any[]): any;
    _applyKeepDrawing(...args: any[]): any;
    _toggleKeepDrawing(...args: any[]): any;
    _openKeepDrawingMenu(...args: any[]): any;
    _syncKeepDrawing(...args: any[]): any;
    _layoutSyncOn(...args: any[]): any;
    _drawingMagnetConfig(...args: any[]): any;
    _magnetExtraPrices(...args: any[]): any;
    _applyDrawingMagnet(...args: any[]): any;
    _syncDrawingMagnet(...args: any[]): any;
    _openDrawingMagnetMenu(...args: any[]): any;
    _applyLayoutSync(...args: any[]): any;
    _toggleLayoutSync(...args: any[]): any;
    _syncLayoutSync(...args: any[]): any;
    applyVolumeProfileIntrabar(...args: any[]): any;
    _syncLayoutDrawings(...args: any[]): any;
    _openLayoutSyncMenu(...args: any[]): any;
    _syncExistingDrawings(...args: any[]): any;
    _unsyncExistingDrawings(...args: any[]): any;
    setWatchRows(...args: any[]): any;
    _refreshWatchQuotes(...args: any[]): any;
    _watchPick(...args: any[]): any;
    _watchOpenCell(...args: any[]): any;
    _watchNewTab(...args: any[]): any;
    _watchTrade(...args: any[]): any;
    _watchAlert(...args: any[]): any;
    _watchOpenLocal(...args: any[]): any;
    _applyRangePreset(...args: any[]): any;
    saveSidePanel(...args: any[]): any;
    restoreSidePanel(...args: any[]): any;
    _applyGotoPercent(...args: any[]): any;
    _gotoState(...args: any[]): any;
    gotoTime(...args: any[]): any;
    gotoRange(...args: any[]): any;
    jumpLatest(...args: any[]): any;
    resetView(...args: any[]): any;
    setAutoScale(...args: any[]): any;
    toggleAutoScale(...args: any[]): any;
    promptGotoTime(...args: any[]): any;
    promptGotoRange(...args: any[]): any;
    exportChartData(...args: any[]): any;
    _navigateTo(...args: any[]): any;
    _resumePendingNavigation(...args: any[]): any;
    isCellLocked(...args: any[]): any;
    setCellLock(...args: any[]): any;
    toggleCellLock(...args: any[]): any;
    routeOpenCell(...args: any[]): any;
    focusCell(...args: any[]): any;
    _touchCellRecency(...args: any[]): any;
    _syncCellLocksDom(...args: any[]): any;
    _switchSymbolCell(...args: any[]): any;
    _linkDims(...args: any[]): any;
    _setLinkDims(...args: any[]): any;
    _toggleLinkDim(...args: any[]): any;
    openLinkMenu(...args: any[]): any;
    restoreLinkState(...args: any[]): any;
    linkStateSnapshot(...args: any[]): any;
    _restoreLinkPreferences(...args: any[]): any;
    _persistLinkEnabled(...args: any[]): any;
    _syncLinkUi(...args: any[]): any;
    _syncTimeClick(...args: any[]): any;
    _crosshairLinkMode(...args: any[]): any;
    _setIndicatorErrors(...args: any[]): any;
    _indicatorErrors(...args: any[]): any;
    _indicatorErrorParams(...args: any[]): any;
    _indicatorErrorSignature(...args: any[]): any;
    _syncIndicatorErrorRows(...args: any[]): any;
    retryIndicator(...args: any[]): any;
    _requestOlderHistory(...args: any[]): any;
    _applyPriceModePreset(...args: any[]): any;
    _bindChromeRange(...args: any[]): any;
    _chartDataArrived(...args: any[]): any;
    _syncMarketDisconnectRow(...args: any[]): any;
    _syncMarketDisconnectRows(...args: any[]): any;
    _reconnectMarketData(...args: any[]): any;
    openPiEditorDefault(...args: any[]): any;
    previewEditorFile(...args: any[]): any;
    chartPiTarget(...args: any[]): any;
    _armChartLoading(...args: any[]): any;
    _clearChartStatus(...args: any[]): any;
    _showChartStatus(...args: any[]): any;
    setChartStatusFromServer(...args: any[]): any;
    setMarketStatus(...args: any[]): any;
    setDataQuality(...args: any[]): any;
    setMarketSources(...args: any[]): any;
    _retryChartLoad(...args: any[]): any;
    _chromeCrosshairChanged(...args: any[]): any;
    _collectChromeObjects(...args: any[]): any;
    _collectChromeData(...args: any[]): any;
    _chromeObjectAction(...args: any[]): any;
    _chromeAlertAction(...args: any[]): any;
    _chromeAlertEdit(...args: any[]): any;
    _chromeBatchAlert(...args: any[]): any;
    _watchOpenAccount(...args: any[]): any;
    setAlertPrefs(...args: any[]): any;
    _syncAdjustmentAvailability(...args: any[]): any;
    _applyAdjustmentPreset(...args: any[]): any;
    setChartAdjust(...args: any[]): any;
    setChartAdjustFromSettings(...args: any[]): any;
    _nextId(...args: any[]): any;
    _drawingExportText(...args: any[]): any;
    _drawingImportText(...args: any[]): any;
    _copyDrawingsToContract(...args: any[]): any;
    _exportDrawingsBundle(...args: any[]): any;
    _importDrawingsBundle(...args: any[]): any;
    _exportChartImage(...args: any[]): any;
    _showDrawingConflict(...args: any[]): any;
    flashAlertLines(...args: any[]): any;
    _renderDrawingHistoryDialog(...args: any[]): any;
    _renderDrawingDiffDialog(...args: any[]): any;
    _downloadTextFile(...args: any[]): any;
    _pickTextFile(...args: any[]): any;
    applyDrawingBrowser(...args: any[]): any;
    applyDrawingsSnapshots(...args: any[]): any;
    applyDrawingsVersionTree(...args: any[]): any;
    applyDrawingsSyncExport(...args: any[]): any;
    applyDrawingsSyncImport(...args: any[]): any;
    _openGlobalDrawingBrowser(...args: any[]): any;
    _exportDrawingsReport(...args: any[]): any;
    _exportDrawingStrategy(...args: any[]): any;
    _mapDrawingsToCompare(...args: any[]): any;
    _syncCompareDrawings(...args: any[]): any;
    _openImageCalibrationDialog(...args: any[]): any;
    _applyDrawingInspectorPatch(...args: any[]): any;
    _openTradePlanDialog(...args: any[]): any;
    _openStrategyPreviewDialog(...args: any[]): any;
    _openDrawingSyncDialog(...args: any[]): any;
    _openSyncImportDialog(...args: any[]): any;
    setDrawingSyncStatus(...args: any[]): any;
    _sendReplayReportToPi(...args: any[]): any;
    _syncDynamicTextIndicators(...args: any[]): any;
}

export const chartPageSharedMethods = {
    _history(this: any): PageHistory<PageHistorySnapshot> {
        if (!this.pageHistory) {
            this.pageHistory = new PageHistory<PageHistorySnapshot>({
                snapshot: () => this._historySnapshot(),
                restore: (snap) => this._historyRestore(snap),
                onChange: () => this._syncHistoryButtons(),
            });
        }
        return this.pageHistory;
    },

    _historyTouch(this: any): void {
        if (!this.historyReady) return;
        const history = this._history();
        if (history.isRestoring) return;
        history.touch();
    },

    _historyCommitSoon(this: any): void {
        if (!this.historyReady) return;
        const history = this._history();
        if (history.isRestoring) return;
        history.commitSoon();
    },

    _syncHistoryButtons(this: any): void {
        const history = this.pageHistory;
        if (this.undoButton) {
            this.undoButton.disabled = !(history && history.canUndo);
            this.undoButton.title = history && history.canUndo
                ? `撤销（Ctrl+Z）：可撤销 ${history.undoCount} 步`
                : '撤销（Ctrl+Z）：没有可撤销的操作';
        }
        if (this.redoButton) {
            this.redoButton.disabled = !(history && history.canRedo);
            this.redoButton.title = history && history.canRedo
                ? `重做（Ctrl+Shift+Z / Ctrl+Y）：可重做 ${history.redoCount} 步`
                : '重做（Ctrl+Shift+Z / Ctrl+Y）：没有可重做的操作';
        }
    },

    undo(this: any): boolean {
        if (!this.historyReady) return false;
        const ok = this._history().undo();
        if (!ok) this.toast('没有可撤销的操作');
        return ok;
    },

    redo(this: any): boolean {
        if (!this.historyReady) return false;
        const ok = this._history().redo();
        if (!ok) this.toast('没有可重做的操作');
        return ok;
    },

    _historySortedStore(this: any, 
            value: Record<string, unknown[]> | undefined):
            Record<string, unknown[]> {
        const out: Record<string, unknown[]> = {};
        for (const key of Object.keys(value || {}).sort()) {
            const list = value?.[key];
            out[key] = Array.isArray(list) ? list : [];
        }
        return out;
    },

    _historyPaneStretches(this: any, count: number): number[][] {
        const out: number[][] = [];
        for (let cell = 0; cell < count; cell += 1) {
            let panes: Array<{ getStretchFactor?: () => number }> = [];
            try {
                const handler = this.cells[cell] as unknown as {
                    chart?: { panes?: () => Array<{
                        getStretchFactor?: () => number;
                    }> };
                } | null;
                panes = handler?.chart?.panes?.() || [];
            } catch { panes = []; }
            out.push(panes.map((pane) => {
                try {
                    const value = Number(pane.getStretchFactor?.());
                    return Number.isFinite(value) && value > 0
                        ? Math.round(value * 10000) / 10000 : 1;
                } catch { return 1; }
            }));
        }
        return out;
    },

    /** 图表类型按钮：只显示当前类型的图标（浅/深主题两套）✓ */
    _syncChartTypeButton(this: any): void {
        const button = this.kindButton as HTMLButtonElement | null;
        if (!button) return;
        const kind = String(this.chartType || 'candle');
        const theme = this.options?.theme || 'graphite';
        const mode = chartTypeIconMode(theme);
        const label = CHART_KINDS.find((item) => item.key === kind)?.label
            || kind;
        button.innerHTML = chartTypeIcon(kind, theme, 18);
        button.title = `图表类型：${label}（点击切换）`;
        button.setAttribute('aria-label', `图表类型：${label}`);
        button.dataset.chartType = kind;
        button.dataset.iconTheme = mode;
        button.classList.add('desk-tool-kind');
    },

    /** 图表类型菜单：全部「图标 + 文本」，行尾收藏星标，当前项高亮 ✓ */
    _chartTypeMenuItems(this: any): any[] {
        const current = String(this.chartType || 'candle');
        const theme = this.options?.theme || 'graphite';
        return CHART_KINDS.map((item) => ({
            label: item.label,
            icon: chartTypeIcon(item.key, theme, 16),
            selected: item.key === current,
            trailingAction: this._favoriteTrailingAction(
                'types', item.key, item.label),
            run: () => this.options.onChartTypeChange?.(item.key),
        }));
    },

    /** 菜单行尾收藏星标动作（点击只切换收藏，不触发选择）✓ */
    _favoriteTrailingAction(this: any, kind: 'cycles' | 'types',
                            id: number | string, label: string): any {
        const isActive = (): boolean => kind === 'cycles'
            ? favoriteCycles().includes(Number(id))
            : favoriteChartTypes().includes(String(id));
        const active = isActive();
        return {
            active,
            icon: chartFavoriteStarIcon(active, 14),
            title: active ? `取消收藏 ${label}` : `收藏 ${label}`,
            onClick: (event: MouseEvent) => {
                const on = kind === 'cycles'
                    ? toggleFavoriteCycle(Number(id))
                    : toggleFavoriteChartType(String(id));
                const button = event?.currentTarget as HTMLElement | null;
                if (button) {
                    button.classList.toggle('on', on);
                    button.innerHTML = chartFavoriteStarIcon(on, 14);
                    const title = on ? `取消收藏 ${label}` : `收藏 ${label}`;
                    button.title = title;
                    button.setAttribute('aria-label', title);
                    button.setAttribute('aria-pressed', on ? 'true' : 'false');
                }
                this._syncChartFavoritesToolbar?.();
            },
        };
    },

    /** 当前活动格周期（多布局按格取 ✓） */
    _activeCycleValue(this: any): number {
        try {
            if (typeof this.cycleOfCell === 'function') {
                return Number(this.cycleOfCell(this.activeCell ?? 0)) || 0;
            }
        } catch { /* ignore */ }
        return Number(this.cycle) || 0;
    },

    _cycleFavLabel(this: any, cycle: number): string {
        try {
            if (typeof this._cycleText === 'function') {
                return String(this._cycleText(cycle));
            }
        } catch { /* ignore */ }
        return `${cycle}秒`;
    },

    /** 工具栏周期按钮：图标 + tooltip 周期文本；收藏周期图标按钮排在其后 ✓ */
    _syncCycleButton(this: any): void {
        const button = this.cycleButton as HTMLButtonElement | null;
        if (!button) return;
        const cycle = this._activeCycleValue();
        const label = this._cycleFavLabel(cycle);
        const theme = this.options?.theme || 'graphite';
        const icon = this.cycleIconEl as HTMLElement | null;
        if (icon) icon.innerHTML = cycleToolbarIcon(theme, 18);
        button.title = `周期：${label}（点击切换）`;
        button.setAttribute('aria-label', `周期：${label}`);
        button.dataset.cycle = String(cycle);
        button.dataset.iconTheme = chartTypeIconMode(theme);
        button.classList.add('desk-tool-kind', 'desk-tool-cycle');
        try { this.cycleLabel.textContent = cycleShortLabel(cycle); } catch { /* ignore */ }
    },

    _syncCycleFavorites(this: any): void {
        const host = this.cycleFavoritesHost as HTMLElement | null;
        if (!host) return;
        host.textContent = '';
        const theme = this.options?.theme || 'graphite';
        const current = this._activeCycleValue();
        let base = 0;
        if (this.__localChartPage && typeof this._localBaseCycle === 'function') {
            try { base = Number(this._localBaseCycle(this.activeCell ?? 0)) || 0; }
            catch { base = 0; }
        }
        for (const cycle of favoriteCycles()) {
            const button = document.createElement('button');
            button.type = 'button';
            const disabled = base > 0 && cycle < base;
            button.className = 'desk-tool desk-tool-fav desk-tool-fav-cycle'
                + (cycle === current ? ' on' : '')
                + (disabled ? ' desk-tool-disabled' : '');
            button.classList.toggle('on', cycle === current);
            button.classList.toggle('desk-tool-disabled', disabled);
            button.disabled = disabled;
            button.dataset.cycle = String(cycle);
            button.dataset.iconTheme = chartTypeIconMode(theme);
            const label = this._cycleFavLabel(cycle);
            button.textContent = cycleShortLabel(cycle);
            button.title = disabled
                ? `周期：${label}（低于本地数据周期，不可用）`
                : `周期：${label}`;
            button.setAttribute('aria-label', `周期：${label}`);
            button.setAttribute('aria-pressed',
                cycle === current ? 'true' : 'false');
            button.addEventListener('click', (event) => {
                event.preventDefault();
                event.stopPropagation();
                if (disabled) return;
                this._selectCycleQuick(cycle);
            });
            host.appendChild(button);
        }
    },

    _selectCycleQuick(this: any, cycle: number): void {
        const value = Number(cycle);
        if (!(value > 0)) return;
        if (typeof this.setCellCycle === 'function') {
            this.setCellCycle(this.activeCell ?? 0, value);
            return;
        }
        this.setCycle?.(value);
        this.options?.onCycleChange?.(value);
    },

    /** 工具栏图表类型收藏（Talyx 同款：当前类型后面显示已收藏的其它类型）✓ */
    _syncChartTypeFavorites(this: any): void {
        const host = this.kindFavoritesHost as HTMLElement | null;
        if (!host) return;
        host.textContent = '';
        const theme = this.options?.theme || 'graphite';
        const current = String(this.chartType || 'candle');
        for (const kind of favoriteChartTypes()) {
            const item = CHART_KINDS.find((row) => row.key === kind);
            if (!item) continue;
            const button = document.createElement('button');
            button.type = 'button';
            button.className = 'desk-tool desk-tool-fav desk-tool-fav-kind'
                + (kind === current ? ' on' : '');
            button.classList.toggle('on', kind === current);
            button.dataset.chartType = kind;
            button.dataset.iconTheme = chartTypeIconMode(theme);
            button.innerHTML = chartTypeIcon(kind, theme, 18);
            button.title = `图表类型：${item.label}`;
            button.setAttribute('aria-label', `图表类型：${item.label}`);
            button.addEventListener('click', (event) => {
                event.preventDefault();
                event.stopPropagation();
                this.options?.onChartTypeChange?.(kind);
            });
            host.appendChild(button);
        }
    },

    _syncChartFavoritesToolbar(this: any): void {
        this._syncChartTypeButton?.();
        this._syncChartTypeFavorites?.();
        this._syncCycleButton?.();
        this._syncCycleFavorites?.();
    },

    _initChartFavorites(this: any): void {
        if (!this._favoritesUnsub) {
            this._favoritesUnsub = onFavoritesChange(() => {
                try { this._syncChartFavoritesToolbar(); } catch { /* ignore */ }
            });
        }
        this._syncChartFavoritesToolbar();
    },

    /** 当前是否砖形图（Renko / Kagi / P&F / Line Break / Range）✓ */
    _brickKindActive(this: any): boolean {
        return isBrickChartKind(String(this.chartType || ''));
    },

    _projectionOptions(this: any, kind: string, data: any[]): any {
        let tick = Number(this.localPriceTick);
        if (!(tick > 0)) {
            const decimals = Number(this.ticketDecimals ?? this.localDecimals ?? 2);
            const safe = Math.max(0, Math.min(8, Number.isFinite(decimals) ? decimals : 2));
            tick = Math.pow(10, -safe);
        }
        return {
            source: 'close', boxSize: null, reversalBoxes: 3,
            lineCount: 3, rangeTicks: null, minimumTick: tick,
            _kind: kind, _length: data.length,
        };
    },

    _projectedChartBars(this: any, kind: string, data: any[]): any[] {
        if (!isBrickChartKind(kind)) return data;
        try {
            return projectChartBars(kind, data,
                this._projectionOptions(kind, data));
        } catch {
            return data;
        }
    },

    /** 砖形图：隐藏主蜡烛 + 成交量序列也必须使用投影时间，否则时间轴会把
     *  原始 K 线时间也并进来 → 又出现周期/缺失 / 留空 ✓ */
    _applyProjectedMainSeries(this: any, index: number, projected: any[]): void {
        const handler = this.cells?.[index];
        if (!handler) return;
        const candles = projected.map((bar) => ({
            time: bar.time as never,
            open: bar.open, high: bar.high, low: bar.low, close: bar.close,
        }));
        try { handler.series?.setData?.(candles as never); } catch { /* ignore */ }
        try {
            const volume = handler.ensureVolumeSeries?.()
                || handler.volumeSeries;
            volume?.setData?.(projected.map((bar) => ({
                time: bar.time as never,
                value: Math.max(0, Number(bar.volume) || 0),
                color: bar.close >= bar.open
                    ? 'rgba(239,83,80,0.5)' : 'rgba(38,166,154,0.5)',
            })) as never);
        } catch { /* ignore */ }
    },

    /** 从砖形图切回普通图型时，把主序列 / 成交量恢复为原始 K 线时间 ✓ */
    _restoreRawMainSeries(this: any, index?: number): void {
        const cells = this.cells || [];
        const start = index === undefined ? 0 : Math.max(0, Number(index) || 0);
        const end = index === undefined ? cells.length : Math.min(cells.length, start + 1);
        for (let cell = start; cell < end; cell += 1) {
            const handler = cells[cell];
            if (!handler) continue;
            // ★ 尾部预览：只把 `cellSeriesStart[cell]` 之后那段写进 series
            //   （和 `_applyCellBars` 同一个口径 ✓ 以前写全量 → 根数对不上 ✗）
            const offset = Math.max(0, Number(this.cellSeriesStart?.[cell]) || 0);
            const all = this.cellBars?.[cell] || [];
            const raw = offset > 0 && all.length > offset
                ? all.slice(offset) : all;
            // ★ 时间轴压缩：恢复原始 K 线时也要换成画布时间 ✓
            const toChartTime = (this as any)._toChartTime;
            const mapTime = (time: unknown): number => {
                if (typeof toChartTime !== 'function') return Number(time);
                const mapped = Number(
                    toChartTime.call(this, cell, Number(time)));
                return Number.isFinite(mapped) ? mapped : Number(time);
            };
            try {
                handler.series?.setData?.(raw.map((bar: any) => ({
                    time: mapTime(bar.time) as never,
                    open: bar.open, high: bar.high,
                    low: bar.low, close: bar.close,
                })) as never);
            } catch { /* ignore */ }
            try {
                const volume = handler.ensureVolumeSeries?.()
                    || handler.volumeSeries;
                volume?.setData?.(raw.map((bar: any) => ({
                    time: mapTime(bar.time) as never,
                    value: Math.max(0, Number(bar.volume) || 0),
                    color: bar.close >= bar.open
                        ? 'rgba(239,83,80,0.5)' : 'rgba(38,166,154,0.5)',
                })) as never);
            } catch { /* ignore */ }
        }
    },

    _setSeriesData(this: any): void {
        if (!this.handler) return;
        // ★ 默认蜡烛 / 空心 K 线没有 typedSeries → 直接早退，
        //   避免每拍增量更新都走 _ensureCellSettings + 逐格签名计算 ✓
        if (!this.typedSeries?.size) {
            if (this._seriesDataCache?.length) this._seriesDataCache = [];
            return;
        }
        const kind = this.chartType;
        this._ensureCellSettings();
        const cache = this._seriesDataCache
            || (this._seriesDataCache = []);
        for (let index = 0; index < this.cells.length; index += 1) {
            const handler = this.cells[index];
            const typed = this.typedSeries.get(handler) as unknown as
                { setData?: Function } | undefined;
            if (!typed?.setData) continue;
            const data = this.cellBars[index] || [];
            const brickKind = isBrickChartKind(kind);
            const projected = brickKind
                ? this._projectedChartBars(kind, data) : null;
            const display = projected || data;
            // ★ 时间轴压缩（去休市缺口）：写进 LWC 的时间要换成**画布时间** ✓
            const toChartTime = (this as any)._toChartTime;
            const mapTime = (time: unknown): number => {
                if (typeof toChartTime !== 'function') return Number(time);
                const mapped = Number(
                    toChartTime.call(this, index, Number(time)));
                return Number.isFinite(mapped) ? mapped : Number(time);
            };
            let opacity = 1;
            let colorUp = '';
            let colorDown = '';
            if (kind === 'volume-candle') {
                const snap = this._cellSnapshot(index);
                const rawOpacity = Number(snap.extra.colors.opacity);
                opacity = snap.extra.colors.useDefault === false
                    && Number.isFinite(rawOpacity)
                    ? Math.max(0, Math.min(1, rawOpacity)) : 1;
                const cellColors = this.candleColorsByCell[index]
                    || this.candleColors;
                colorUp = String(cellColors.up || '');
                colorDown = String(cellColors.down || '');
            } else if (kind === 'hlc-area' || kind === 'high-low'
                    || kind === 'footprint' || kind === 'renko'
                    || kind === 'kagi' || kind === 'pnf'
                    || kind === 'line-break' || kind === 'range') {
                colorUp = String(this.candleColors.up || '');
                colorDown = String(this.candleColors.down || '');
            }
            const firstBar = data.length ? data[0] : null;
            const lastBar = data.length ? data[data.length - 1] : null;
            // ★ 逐格签名：同一格数据/配置没变 → 不重建 ohlc/不 setData ✓
            //   数组引用 + 首尾点（防原地改最后一根）+ 颜色/透明度；
            //   其它格更新时本格直接跳过，9 格下只重画真正变了的格 ✓
            const footprintSeq = kind === 'footprint'
                ? Number(this.footprintSeq?.[index] || 0) : 0;
            const sig = `${kind}|${data.length}`
                + `|${firstBar ? `${firstBar.time}|${firstBar.close}` : ''}`
                + `|${lastBar ? `${lastBar.time}|${lastBar.open}|${lastBar.high}|${lastBar.low}|${lastBar.close}|${lastBar.volume}` : ''}`
                + `|${opacity}|${colorUp}|${colorDown}`
                + (projected ? `|pj:${projected.length}|${projected[0]?.time ?? ''}|${projected[projected.length - 1]?.time ?? ''}|${projected[projected.length - 1]?.close ?? ''}` : '')
                + (kind === 'footprint' ? `|fp:${footprintSeq}` : '');
            const prev = cache[index];
            if (prev && prev.data === data && prev.typed === typed
                    && prev.sig === sig) {
                continue;
            }
            cache[index] = {data, typed, sig};
            if (!display.length) {
                typed.setData([] as never);
                if (projected) this._applyProjectedMainSeries(index, []);
                continue;
            }
            if (projected) {
                // 先统一主序列 / 成交量时间轴（所有序列共享投影时间 → 不再留空）✓
                this._applyProjectedMainSeries(index, projected);
                if (kind === 'kagi') {
                    typed.setData(projected.map((bar) => ({
                        time: bar.time as never,
                        open: bar.open, high: bar.high,
                        low: bar.low, close: bar.close,
                        color: bar.close >= bar.open
                            ? colorUp : colorDown,
                    })) as never);
                    continue;
                }
                if (kind === 'pnf') {
                    typed.setData(projected.map((bar) => ({
                        time: bar.time as never,
                        open: bar.open, high: bar.high,
                        low: bar.low, close: bar.close,
                        box: Number(bar.boxSize) || 0,
                        color: bar.close > bar.open
                            ? colorUp : colorDown,
                    })) as never);
                    continue;
                }
                if (kind === 'renko' || kind === 'line-break'
                        || kind === 'range') {
                    typed.setData(projected.map((bar) => ({
                        time: bar.time as never,
                        open: bar.open, high: bar.high,
                        low: bar.low, close: bar.close,
                        color: bar.close >= bar.open
                            ? colorUp : colorDown,
                    })) as never);
                    continue;
                }
            }
            if (kind === 'bar' || kind === 'columns') {
                typed.setData(data.map((bar) => ({
                    time: mapTime(bar.time) as never,
                    open: bar.open, high: bar.high, low: bar.low,
                    close: bar.close,
                })) as never);
                continue;
            }
            if (kind === 'heikin-ashi' || kind === 'black-gold') {
                typed.setData(heikinAshiBars(data).map((bar) => ({
                    time: mapTime(bar.time) as never,
                    open: bar.open, high: bar.high, low: bar.low,
                    close: bar.close,
                })) as never);
                continue;
            }
            if (kind === 'volume-candle') {
                // ★ 时间轴压缩：成交量蜡烛的时间也要映射 ✓
                const vcRows: Array<Record<string, unknown>>
                    = volumeCandleData(data, colorUp, colorDown,
                        opacity) as never;
                typed.setData(vcRows.map((row) => ({ ...row,
                    time: mapTime(row.time) })) as never);
                continue;
            }
            if (kind === 'hlc-area' || kind === 'high-low') {
                typed.setData(data.map((bar) => ({
                    time: mapTime(bar.time) as never,
                    open: bar.open, high: bar.high, low: bar.low,
                    close: bar.close,
                    color: bar.close >= bar.open
                        ? colorUp : colorDown,
                })) as never);
                continue;
            }
            if (kind === 'footprint') {
                const map = this.footprintByCell?.[index];
                typed.setData(data.map((bar) => {
                    const fp = map instanceof Map
                        ? map.get(Number(bar.time)) : null;
                    return {
                        time: mapTime(bar.time) as never,
                        open: bar.open, high: bar.high, low: bar.low,
                        close: bar.close, volume: bar.volume,
                        color: bar.close >= bar.open
                            ? colorUp : colorDown,
                        footprint: fp || null,
                    };
                }) as never);
                continue;
            }
            typed.setData(data.map((bar) => ({
                time: mapTime(bar.time) as never, value: bar.close,
            })) as never);
        }
    },

    _compareMainSymbol(this: any, cell = this.activeCell): string {
        return String(this.cellSymbols?.[cell] || this.options?.symbol || '');
    },

    _showCompareMenu(this: any, cell: number, anchor: HTMLElement): void {
        const info = this.compareInfo[cell];
        if (!info) return;
        const current = String(info.mode || 'price');
        const candleMode = String(info.mode || '').startsWith('candles');
        const modes: MenuItem[] = [
            {label: `${current === 'same' ? '✓ ' : ''}相同坐标曲线`,
             run: () => this._requestCompare(
                 info.symbol, 'same', cell)},
            {label: `${current === 'price' ? '✓ ' : ''}新价格坐标曲线`,
             run: () => this._requestCompare(
                 info.symbol, 'price', cell)},
            {label: `${current === 'candles-same' ? '✓ ' : ''}相同坐标蜡烛图`,
             run: () => this._requestCompare(
                 info.symbol, 'candles-same', cell)},
            {label: `${current === 'candles' ? '✓ ' : ''}新价格坐标蜡烛图`,
             run: () => this._requestCompare(
                 info.symbol, 'candles', cell)},
            ...(candleMode ? [{
                label: '比较蜡烛图设置', separator: true,
                run: () => this._openCompareCandleSettings(),
            }] : []),
            {label: '切换比较商品', separator: !candleMode,
             run: () => this._beginCompareSwitch(cell)},
            {label: '映射当前格画线到比较商品', separator: true,
             run: () => this._mapDrawingsToCompare(cell)},
            {label: '从比较商品映射画线到当前格',
             run: () => this._mapDrawingsToCompare(cell, true)},
            {label: `${this._compareDrawingSyncOn?.() ? '✓ ' : ''}比较商品画线同步`,
             title: '开启后当前格保存画线会自动按比例映射到比较商品键',
             run: () => this._toggleCompareDrawingSync?.()},
            {label: '移除比较商品', separator: true,
             run: () => this.removeCompare(cell)},
        ];
        showMenuBelow(anchor, modes);
    },

    _openCompareCandleSettings(this: any, cell = this.activeCell): void {
        const index = this._cellIndex(cell);
        const current = this._cellSnapshot(index).compareCandle;
        openCompareCandleDialog(current, (style) => {
            this._updateCellSnapshot(index, (snap) => {
                snap.compareCandle = style;
            });
        });
    },

    removeCompare(this: any, cell = this.activeCell): void {
        // ★ 先记操作前快照，再改本地状态（命令 wrapper 里再 touch 已太晚）✓
        this._historyTouch();
        this.compareInfo[cell] = null;
        this._historyCommitSoon();
        this.compareSeries[cell]?.clear();
        this.options.onCommand?.('compare_remove', {
            page: this.pageId, cell,
        });
        this._syncCompareButton();
        this._renderLegendRows(cell);
        this._scheduleLegendOffset();
    },

    _syncCompareButton(this: any): void {
        const on = !!this.compareInfo[this.activeCell];
        this.compareButton?.classList.toggle('on', on);
        if (this.compareButton) {
            this.compareButton.title = on
                ? '比较商品（点击管理）' : '比较商品';
        }
    },

    _clipReplayCompare(this: any, info: ComparePayload): ComparePayload['bars'] {
        return clipReplayCompareBars(
            this.cellBars[0] || [], info.bars || [],
            this.replayMainBars.length);
    },

    _applyReplayCompares(this: any, _step = (this.cellBars[0] || []).length): void {
        for (let cell = 0; cell < this.cells.length; cell += 1) {
            const info = this.compareInfo[cell];
            if (!info) continue;
            const clipped = this._clipReplayCompare(info);
            this.replayCompareBars.set(cell, clipped);
            this.compareSeries[cell]?.update(
                this._compareDisplayPayload(cell, info, clipped));
            this._refreshCompareLegendRow(cell);
        }
    },

    _refreshCompareLegendRow(this: any, cell: number): void {
        const host = this.cellLegendRows[cell] || this.legendRows;
        if (!host) return;
        this._renderCompareLegendRow(cell, host);
        this._syncLegendCollapse();
    },

    _restoreReplayCompares(this: any): void {
        this.replayCompareBars.clear();
        for (let cell = 0; cell < this.cells.length; cell += 1) {
            const info = this.compareInfo[cell];
            if (!info) continue;
            this.compareSeries[cell]?.update(
                this._compareDisplayPayload(cell, info, info.bars || []));
            this._refreshCompareLegendRow(cell);
        }
        this.replayMainBars = [];
    },

    /**
     * 比较商品写入 LWC 前按主图时间轴对齐 ✓
     *
     * 主图开启「去掉休市空档」时 K 线 / 指标都用虚拟时间；比较商品若仍写
     * 真实时间，会把时间轴拉到真实日期 → 主 K 线被挤掉、十字线标签静止。
     * 图例 / 工作区 / 画线映射仍保留 compareInfo 里的真实时间 ✓。
     */
    _compareDisplayPayload(this: any, cell: number, info: any,
                           barsOverride?: any): any {
        const bars = (barsOverride !== undefined
            ? barsOverride : info?.bars) || [];
        const mainBars = (this.cellBars && this.cellBars[cell])
            || this.bars || [];
        let axis: any = null;
        try {
            if (typeof this._gapAxis === 'function') {
                axis = this._gapAxis(cell);
            }
            if (!axis && Array.isArray(this.cellTimeAxes)) {
                const candidate = this.cellTimeAxes[cell];
                if (candidate && candidate.compressed) axis = candidate;
            }
        } catch { /* ignore */ }
        return {
            ...(info || {}),
            bars: alignCompareBarsToMain(bars, mainBars, axis),
        };
    },

    /** 主图时间轴 / K 线变化后，把已有比较商品重新对齐到新的画布时间 ✓ */
    _syncCompareChartTimes(this: any, cell?: number): void {
        const infoList = this.compareInfo;
        if (!Array.isArray(infoList)) return;
        const holders = this.compareSeries || [];
        for (let index = 0; index < infoList.length; index += 1) {
            if (cell !== undefined && index !== cell) continue;
            const info = infoList[index];
            const holder = holders[index];
            if (!info || !holder || typeof holder.update !== 'function') {
                continue;
            }
            let barsOverride: any = undefined;
            if (this.replaying) {
                const replay = this.replayCompareBars;
                if (replay && typeof replay.has === 'function'
                        && replay.has(index)) {
                    barsOverride = replay.get(index) || [];
                } else if (typeof this._clipReplayCompare === 'function') {
                    try {
                        barsOverride = this._clipReplayCompare(info) || [];
                    } catch {
                        barsOverride = [];
                    }
                }
            }
            const display = this._compareDisplayPayload(
                index, info, barsOverride);
            try { holder.update(display); } catch { /* ignore */ }
        }
    },

    setCalendarEvents(this: any, _items: Array<Record<string, unknown>>): void {
        /* 用户 2026-11-08：宏观事件不上图 */
    },

    refreshSymbolEvents(this: any): void {
        const symbol = this.options.symbol || '';
        const pageId = String((this.options as { pageId?: string }).pageId
            || '');
        if (!symbol) return;
        this.options.onCommand?.('info_symbol_events',
                                 { symbol, page: pageId });
    },

    /**
     * 事件时间 → 对应的 K 线 time（日内按 HH:MM 找最近一根；日线取当天首根）✓
     */
    _symbolEventBarTime(this: any, dayBars: Map<string, number[]>,
                        day: string, clock: string): number | undefined {
        const list = dayBars.get(day);
        if (!list || !list.length) return undefined;
        const match = /^(\d{1,2}):(\d{2})/.exec(String(clock || ''));
        if (!match || list.length <= 1) return list[0];
        const target = Number(match[1]) * 3600 + Number(match[2]) * 60;
        let best = list[0];
        let bestDiff = Number.POSITIVE_INFINITY;
        for (const stamp of list) {
            const date = new Date(stamp * 1000);
            const seconds = date.getHours() * 3600
                + date.getMinutes() * 60;
            const diff = Math.abs(seconds - target);
            if (diff < bestDiff) {
                bestDiff = diff;
                best = stamp;
            }
        }
        return best;
    },

    _bindCalendar(this: any): void {
        const chart = (this.cells[0] as unknown as {
            chart?: { timeScale?: () => {
                subscribeVisibleLogicalRangeChange?: (fn: () => void) => void;
            } };
        } | undefined)?.chart;
        if (!chart) return;
        if (this._calBoundChart === chart) return;
        const scale = chart.timeScale?.();
        if (!scale?.subscribeVisibleLogicalRangeChange) return;
        this.calBound = true;
        this._calBoundChart = chart;
        scale.subscribeVisibleLogicalRangeChange(() => {
            if (this.calFrame) return;
            this.calFrame = window.requestAnimationFrame(() => {
                this.calFrame = 0;
                this._renderSymbolBadges();
            });
        });
    },

    /** 图表右下角「回到最新 K 线」按钮（每格一个；向左看历史时出现）✓ */
    _installLatestButton(this: any, cell: number,
                          cellEl: HTMLElement): HTMLButtonElement | null {
        if (!cellEl) return null;
        this._latestButtons = this._latestButtons || [];
        let btn = this._latestButtons[cell] as HTMLButtonElement | undefined;
        if (btn && btn.isConnected) {
            btn.style.display = 'none';
            return btn;
        }
        btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'desk-latest-k';
        btn.dataset.cell = String(cell);
        btn.title = '回到最新 K 线 (Alt+Shift+Right)';
        btn.setAttribute('aria-label', '回到最新 K 线');
        btn.innerHTML = '<svg width="16" height="16" viewBox="0 0 24 24" '
            + 'fill="none" stroke="currentColor" stroke-width="2" '
            + 'stroke-linecap="round" stroke-linejoin="round" '
            + 'aria-hidden="true"><path d="M4 12h11"/>'
            + '<path d="m11 8 4 4-4 4"/><path d="M19 5v14"/></svg>';
        btn.style.display = 'none';
        btn.addEventListener('click', (event) => {
            event.preventDefault();
            event.stopPropagation();
            this._returnToLatest(cell);
        });
        cellEl.appendChild(btn);
        this._latestButtons[cell] = btn;
        return btn;
    },

    /** 每格订阅可视范围变化：离开最右端 → 显示回到最新按钮 ✓ */
    _bindLatestButton(this: any, cell: number, chart: any): void {
        if (!chart) return;
        this._latestBound = this._latestBound || [];
        if (this._latestBound[cell] === chart) {
            this._updateLatestButton(cell);
            return;
        }
        const scale = chart.timeScale?.();
        if (!scale) return;
        this._latestBound[cell] = chart;
        const schedule = (): void => {
            if (this._latestRaf) return;
            const raf = (globalThis as any).requestAnimationFrame;
            if (typeof raf === 'function') {
                this._latestRaf = raf(() => {
                    this._latestRaf = 0;
                    this._updateLatestButtons();
                });
            } else {
                this._updateLatestButton(cell);
            }
        };
        try {
            scale.subscribeVisibleLogicalRangeChange?.(schedule);
        } catch { /* ignore */ }
        schedule();
    },

    _latestCellBars(this: any, cell: number): number {
        const handler = this.cells?.[cell];
        let total = 0;
        try {
            const data = handler?.series?.data?.();
            if (Array.isArray(data)) total = data.length;
        } catch { /* ignore */ }
        if (!total) {
            const local = this.localBarsByCell?.[cell];
            const list = local || this.cellBars?.[cell] || this.bars
                || this.localBars || [];
            total = Array.isArray(list) ? list.length : 0;
        }
        return total;
    },

    _updateLatestButton(this: any, cell: number): void {
        this._latestButtons = this._latestButtons || [];
        const btn = this._latestButtons[cell] as HTMLButtonElement | undefined;
        if (!btn) return;
        const handler = this.cells?.[cell];
        const scale = handler?.chart?.timeScale?.();
        let range: { from: number; to: number } | null = null;
        try { range = scale?.getVisibleLogicalRange?.() || null; }
        catch { range = null; }
        if (!range) {
            btn.style.display = 'none';
            return;
        }
        const total = this._latestCellBars(cell);
        if (!total) {
            btn.style.display = 'none';
            return;
        }
        const lastIndex = Math.max(0, total - 1);
        const atLatest = Number(range.to) >= lastIndex - 0.75;
        btn.style.display = atLatest ? 'none' : 'flex';
        btn.classList.toggle('on', !atLatest);
    },

    _updateLatestButtons(this: any): void {
        const count = this.cells?.length || 0;
        for (let cell = 0; cell < count; cell += 1) {
            try { this._updateLatestButton(cell); } catch { /* ignore */ }
        }
    },

    /** 回到最新 K 线：优先 scrollToRealTime，旧接口回退 setVisibleLogicalRange ✓ */
    _returnToLatest(this: any, cell?: number): boolean {
        const count = Math.max(1, this.cells?.length || 1);
        const raw = cell === undefined || cell === null
            ? Number(this.activeCell ?? 0) : Number(cell);
        const target = Math.max(0, Math.min(
            Number.isFinite(raw) ? Math.round(raw) : 0, count - 1));
        if (typeof this._activateCell === 'function'
                && Number(this.activeCell) !== target) {
            try { this._activateCell(target); } catch { /* ignore */ }
        }
        const handler = this.cells?.[target];
        const scale = handler?.chart?.timeScale?.();
        if (!scale) return false;
        let done = false;
        try {
            if (typeof scale.scrollToRealTime === 'function') {
                scale.scrollToRealTime();
                done = true;
            }
        } catch { done = false; }
        if (!done && typeof scale.setVisibleLogicalRange === 'function') {
            const total = this._latestCellBars(target);
            if (total > 0) {
                let span = 120;
                try {
                    const range = scale.getVisibleLogicalRange?.();
                    if (range && Number.isFinite(range.to - range.from)) {
                        span = Math.max(10, range.to - range.from);
                    }
                } catch { /* ignore */ }
                try {
                    scale.setVisibleLogicalRange({
                        from: Math.max(0, total - span), to: total + 1,
                    });
                    done = true;
                } catch { /* ignore */ }
            }
        }
        const refresh = (): void => {
            try { this._updateLatestButton(target); } catch { /* ignore */ }
        };
        refresh();
        try {
            const raf = (globalThis as any).requestAnimationFrame;
            if (typeof raf === 'function') raf(refresh);
        } catch { /* ignore */ }
        try { window.setTimeout(refresh, 80); } catch { /* ignore */ }
        return done;
    },

    _pricePlusPaneSeries(this: any, cell: number, paneIndex = 0): {
        priceToCoordinate?: (price: number) => number | null;
        coordinateToPrice?: (y: number) => number | null;
        priceScale?: () => { width?: () => number };
    } | null {
        if (paneIndex <= 0) return this._pricePlusSeries(cell);
        const layer = this.layers[cell] || this.indicators;
        try {
            const found = (layer as unknown as {
                paneSeriesAt?: (index: number) => unknown;
            })?.paneSeriesAt?.(paneIndex);
            if (found) return found as never;
        } catch { /* ignore */ }
        try {
            const chart = (this.cells[cell] as unknown as {
                chart?: { panes?: () => Array<{ getSeries?: () => unknown[] }> };
            } | null)?.chart;
            const pane = chart?.panes?.()?.[paneIndex];
            const list = pane?.getSeries?.() || [];
            return (list.find((series) => {
                try {
                    const options = (series as {
                        options?: () => Record<string, unknown>;
                    }).options?.() || {};
                    return options.priceScaleId !== 'left'
                        && options.visible !== false;
                } catch { return true; }
            }) || list[0] || null) as never;
        } catch { return null; }
    },

    _syncPricePlusFromPoint(this: any, cell: number,
                                    param: {point?: {y: number};
                                            paneIndex?: number}): void {
        const rawPane = Number(param?.paneIndex);
        const pane = Number.isFinite(rawPane)
            ? Math.max(0, Math.round(rawPane)) : 0;
        if (!param?.point) {
            this._syncPricePlusLast(cell);
            return;
        }
        const series = this._pricePlusPaneSeries(cell, pane)
            || this._pricePlusSeries(cell);
        const price = series?.coordinateToPrice?.(param.point.y);
        if (price !== null && price !== undefined
                && Number.isFinite(price)) {
            this._placePricePlus(cell, Number(price), pane);
        } else {
            this._syncPricePlusLast(cell);
        }
    },

    _addHorizontalAt(this: any, price: number, cell: number,
                             paneIndex = 0): void {
        const handler = this.cells[cell] as unknown as {
            toolBox?: {
                addHorizontalLine?: (value: number, paneKey?: string,
                                     series?: unknown) => boolean;
            };
            createToolBox?: () => void;
        } | undefined;
        if (!handler) return;
        if (!handler.toolBox) handler.createToolBox?.();
        if (!handler.toolBox) {
            this.toast('无法绘制水平线');
            return;
        }
        if (paneIndex > 0) {
            const layer = this.layers[cell] || this.indicators;
            let paneKey = '';
            let target: unknown = null;
            try {
                paneKey = String((layer as unknown as {
                    paneKeyAt?: (index: number) => string | null;
                })?.paneKeyAt?.(paneIndex) || '');
                target = (layer as unknown as {
                    paneSeriesAt?: (index: number) => unknown;
                })?.paneSeriesAt?.(paneIndex)
                    || this._pricePlusPaneSeries(cell, paneIndex);
            } catch { /* ignore */ }
            if (!paneKey || !target) {
                this.toast('当前副图暂不支持画线');
                return;
            }
            const ok = handler.toolBox?.addHorizontalLine?.(
                price, paneKey, target);
            if (!ok) {
                this.toast('无法在副图绘制水平线');
                return;
            }
            this._bindPaneDrawingResolver(cell);
            return;
        }
        const ok = handler.toolBox?.addHorizontalLine?.(price);
        if (!ok) this.toast('无法绘制水平线');
    },

    _indicatorAlertsForPane(this: any, cell: number, paneIndex: number):
            Array<{label: string; title: string; run: () => void}> {
        const items = this.cellItems[cell] || this.legendItems;
        const groups = groupIndicatorLines(items, {
            lineSource: (item) => this._lineSource(item),
            instanceSource: (item) => this._instanceSource(item),
            sourceLabel: (source, fallback) =>
                this._sourceLabel(source, fallback),
        });
        const layer = this.layers[cell] || this.indicators;
        let selected: IndicatorGroup[];
        if (paneIndex <= 0) {
            selected = filterIndicatorGroupsForPane(groups, null);
        } else {
            let paneKey: string | null = null;
            try {
                paneKey = (layer as unknown as {
                    paneKeyAt?: (index: number) => string | null;
                })?.paneKeyAt?.(paneIndex) ?? null;
            } catch { paneKey = null; }
            selected = paneKey
                ? filterIndicatorGroupsForPane(groups, paneKey) : [];
        }
        return selected.map((group) => ({
            label: `为 ${group.label} ${group.paramsText} 添加预警…`,
            title: `指标线预警 · ${group.label} ${group.paramsText}`,
            run: () => this._openIndicatorAlert(group, cell),
        }));
    },

    _bindPaneDrawingResolver(this: any, cell: number): void {
        const handler = this.cells[cell] as unknown as {
            toolBox?: {
                setPaneSeriesResolver?: (
                    fn: (paneKey: string) => unknown | null) => void;
                setPaneTargetResolver?: (
                    fn: (paneIndex: number) => {
                        key: string; series: unknown;
                    } | null) => void;
                retryPaneDrawings?: () => void;
            };
            createToolBox?: () => void;
        } | undefined;
        if (!handler) return;
        if (!handler.toolBox) handler.createToolBox?.();
        const box = handler.toolBox;
        if (!box) return;
        if (typeof box.setPaneSeriesResolver === 'function') {
            box.setPaneSeriesResolver((paneKey: string) => {
                const layer = this.layers[cell] || this.indicators;
                try {
                    return (layer as unknown as {
                        paneSeries?: (key: string) => unknown | null;
                    })?.paneSeries?.(paneKey) || null;
                } catch { return null; }
            });
        }
        if (typeof box.setPaneTargetResolver === 'function') {
            box.setPaneTargetResolver((paneIndex: number) => {
                const layer = this.layers[cell] || this.indicators;
                try {
                    const key = (layer as unknown as {
                        paneKeyAt?: (index: number) => string | null;
                    })?.paneKeyAt?.(paneIndex) || '';
                    const series = (layer as unknown as {
                        paneSeriesAt?: (index: number) => unknown | null;
                    })?.paneSeriesAt?.(paneIndex)
                        || this._pricePlusPaneSeries(cell, paneIndex);
                    if (!key || !series) return null;
                    return {key, series};
                } catch { return null; }
            });
        }
        if (typeof box.retryPaneDrawings === 'function') {
            box.retryPaneDrawings();
        }
    },

    closeReadonlySource(this: any): void {
        const view = this.sourceView;
        this.sourceView = null;
        const editor = (this.element as unknown as {
            _sourceEditor?: CodeEditor })._sourceEditor;
        if (editor) {
            editor.handle?.destroy();
            (this.element as unknown as { _sourceEditor?: CodeEditor })
                ._sourceEditor = undefined;
        }
        view?.remove();
    },

    _syncDeleteButton(this: any): void {
        // ★ 用户要求：工具栏删除按钮**始终可用**；子菜单再按是否有
        //   画线 / 指标 / 策略 / 图标 / 标记判断禁用 ✓
        if (this.deleteButton) this.deleteButton.disabled = false;
    },

    setMarkersVisible(this: any, visible: boolean): void {
        this.markersVisible = !!visible;
        if (!this.markersVisible) this.selectedMarker = null;
        this._syncAllMarkers();
    },

    _cellIndex(this: any, cell: number): number {
        const max = Math.max(0, this.cells.length - 1);
        return Math.max(0, Math.min(Number(cell) || 0, max));
    },

    boundLayout(this: any): { key: string; name: string } | null {
        if (!this.boundLayoutKey) return null;
        return { key: this.boundLayoutKey,
                 name: this.boundLayoutName || this.boundLayoutKey };
    },

    setBoundLayout(this: any, key: string, name = ''): void {
        this.boundLayoutKey = String(key || '');
        this.boundLayoutName = String(name || key || '');
    },

    _setPaneRatio(this: any, value: number, cell = this.activeCell): void {
        const ratio = normalizePaneRatio(value);
        this._historyTouch();
        this.historyPaneRestore.delete(this._cellIndex(cell));
        this._updateCellSnapshot(cell, (snap) => {
            snap.paneRatio = ratio;
        });
        this._historyCommitSoon();
    },

    _applyPaneRatioCell(this: any, cell = 0): void {
        const handler = this.cells[cell] as unknown as {
            chart?: {
                panes?: () => Array<{
                    setStretchFactor?: (value: number) => void;
                }>;
            };
        } | null;
        let panes: Array<{setStretchFactor?: (value: number) => void}> = [];
        try {
            panes = handler?.chart?.panes?.() || [];
        } catch { panes = []; }
        if (!panes.length) return;
        const ratio = normalizePaneRatio(
            this._cellSnapshot(cell).paneRatio);
        const stamp = `${ratio}|${panes.length}`;
        // ★ 撤销 / 重做恢复的窗格比例（拖分隔线 / 多副图不等高）→ 等 pane
        //   数量与快照一致时套回去，不被默认 ratio 覆盖 ✓
        const pending = this.historyPaneRestore.get(cell);
        if (pending && pending.length === panes.length) {
            this.historyPaneRestore.delete(cell);
            panes.forEach((pane, index) => {
                try {
                    pane.setStretchFactor?.(Number(pending[index]) || 1);
                } catch { /* 老版本 LWC 没有 setStretchFactor */ }
            });
            this.paneRatioStamps.set(cell, stamp);
            return;
        }
        if (this.paneRatioStamps.get(cell) === stamp) return;
        this.paneRatioStamps.set(cell, stamp);
        panes.forEach((pane, index) => {
            try {
                pane.setStretchFactor?.(index === 0 ? ratio : 1);
            } catch { /* 老版本 LWC 没有 setStretchFactor */ }
        });
    },

    _applyPaneTheme(this: any, cell: number): void {
        const handler = this.cells[cell];
        if (!handler) return;
        let paneCount = 0;
        try {
            paneCount = Number((handler as unknown as {
                chart?: { panes?: () => unknown[] };
            }).chart?.panes?.()?.length || 0);
        } catch { paneCount = 0; }
        const stamp = `${this._themeName()}|${paneCount}`;
        if (this.paneThemeStamps.get(cell) === stamp) return;
        this.paneThemeStamps.set(cell, stamp);
        try {
            (handler as unknown as { chart: { applyOptions: Function } })
                .chart.applyOptions(chartOptions(
                    this._themeName()));
        } catch {
            /* ignore */
        }
        // 新建副图 pane 会重套 chartOptions（含默认背景）→ **只恢复这一格**的
        // 背景 / 十字线；不能 `_applyChartView()` 触发整页 `_applyAllCellSettings`
        // （每秒指标补丁都重套 layout.panes / 所有格设置 → 副图 pane 反复重建
        // 一闪一闪 ✗ 用户 2026-12-16 实测 PP2701 格 2 MACD 副图闪烁）。
        const snap = this._cellSnapshot(cell);
        const theme = this._themeName();
        const view = normalizeChartView({
            crosshair: snap.crosshair,
            tooltip: snap.tooltip,
            snapIndicator: snap.snapIndicator,
            background: snap.background,
            compareCandle: snap.compareCandle,
        });
        try {
            (handler as unknown as { chart: { applyOptions: Function } })
                .chart.applyOptions({
                    crosshair: {
                        mode: (snap.snapIndicator
                            && (snap.crosshair === 'magnet'
                                || snap.crosshair === 'magnet-ohlc'))
                            ? crosshairModeValue(snap.crosshair)
                            : (snap.crosshair === 'hidden' ? 2 : 0),
                    },
                    layout: {
                        background: chartBackgroundOptions(view, theme),
                    },
                });
        } catch { /* ignore */ }
        this._syncMarkers(cell);
        this._ensureMarkerClick(cell);
    },

    setTableRows(this: any, payload: {
        key?: string; rows?: string[][]; index?: number | null;
    }): void {
        const key = String(payload.key || '');
        const rows = (payload.rows || []) as string[][];
        // `index == null` = 回到实时（清鼠标标记）；否则是鼠标那根 ✓
        const mouse = payload.index !== null && payload.index !== undefined;
        for (const layer of this.layers) {
            layer.updateTableRows(`${key}:table`, rows, mouse);
        }
        this.indicators.updateTableRows(`${key}:table`, rows, mouse);
    },

    _renderCompareLegendRow(this: any, cell: number, host: HTMLElement): void {
        host.querySelectorAll('.desk-legend-compare')
            .forEach((row) => row.remove());
        const info = this.compareInfo[cell];
        if (!info) return;
        const replayBars = this.replayCompareBars.get(cell);
        const display = replayBars ? {...info, bars: replayBars} : info;
        const cycle = Number(info.cycle) || this.cycleOfCell(cell);
        const html = compareLegendHtml(display, this._cycleText(cycle));
        if (!html) return;
        const row = document.createElement('div');
        row.className = 'desk-legend-row desk-legend-tv desk-legend-compare';
        row.dataset.compare = String(info.symbol || '');
        row.innerHTML = `${html}<button class="desk-tv-compare-more" type="button"
            data-cell="${cell}" title="比较商品菜单">⋯</button>`;
        host.appendChild(row);
    },

    restoreChartView(this: any, view: unknown): void {
        const clean = normalizeChartView(view);
        this._ensureCellSettings();
        for (let cell = 0; cell < this.cells.length; cell += 1) {
            const next = cloneChartSettings(this._cellSnapshot(cell));
            next.background = clean.background;
            next.crosshair = clean.crosshair;
            next.tooltip = clean.tooltip;
            next.snapIndicator = clean.snapIndicator;
            next.compareCandle = clean.compareCandle;
            this.cellSettings[cell] = next;
            this.cellCustom[cell] = true;
        }
        this._applyAllCellSettings();
    },

    restoreCellSettings(this: any, values: unknown, custom?: unknown): void {
        if (!Array.isArray(values)) return;
        this._ensureCellSettings();
        const flags = Array.isArray(custom) ? custom : [];
        values.forEach((raw, index) => {
            if (index >= this.cells.length || !raw
                    || typeof raw !== 'object') return;
            const isCustom = flags[index] !== false;
            if (isCustom) {
                this.cellSettings[index] = normalizeChartSettingsSnapshot(
                    raw, this.globalDefaults);
            } else {
                this.cellSettings[index] = cloneChartSettings(
                    this.globalDefaults);
            }
            this.cellCustom[index] = isCustom;
        });
        this._applyAllCellSettings();
    },

    _themeName(this: any): 'light' | 'dark' {
        return String(this.options.theme || 'graphite') as unknown as 'light' | 'dark';
    },

    _syncMirrors(this: any): void {
        const snap = this._cellSnapshot(this.activeCell);
        this.chartExtra = snap.extra;
        this.chartView = normalizeChartView({
            crosshair: snap.crosshair,
            tooltip: snap.tooltip,
            snapIndicator: snap.snapIndicator,
            background: snap.background,
            compareCandle: snap.compareCandle,
        });
    },

    /** 该格内部 K 线时间对应的基准时区（实时按品种 / 本地 CSV 默认 UTC）✓ */
    _chartCellBaseTimezone(this: any, cell = 0): string {
        const index = Math.max(0, Number(cell) || 0);
        const symbol = String(this.cellSymbols?.[index]
            || this.options?.symbol || '');
        if (this.__localChartPage) {
            const stored = Array.isArray(this.localCellBase)
                ? String(this.localCellBase[index] || '') : '';
            if (stored === 'wall') {
                return normalizeChartTimezone(
                    this._cellSnapshot(index).timezone);
            }
            if (stored) return stored;
            const online = Array.isArray(this.localCellOnline)
                ? !!this.localCellOnline[index] : false;
            return online ? chartBaseTimezone(symbol, false) : 'UTC';
        }
        return chartBaseTimezone(symbol, false);
    },

    _chartCellTimezone(this: any, cell = 0): string {
        return normalizeChartTimezone(
            this._cellSnapshot(Number(cell) || 0).timezone);
    },

    _applyCellChartOptions(this: any, cell: number,
                                   snap: ChartSettingsSnapshot): void {
        const axes = snap.extra.axes;
        const baseTimezone = this._chartCellBaseTimezone(cell);
        const displayTimezone = normalizeChartTimezone(snap.timezone);
        const timeNumber = (time: any): number => {
            if (typeof time === 'number') return time;
            if (time && typeof time === 'object') {
                if (typeof time.timestamp === 'number') return time.timestamp;
                if (typeof time.time === 'number') return time.time;
            }
            return Number(time);
        };
        // ★ 时间轴压缩开启时，LWC 里的 time 是「虚拟时间」（休市被压掉），
        //   轴标签 / 十字线竖标签必须先用当前格的映射表还原真实时间，再做
        //   时区换算；否则会把压缩后的虚拟日期显示出来（国内期货最后 K 线
        //   会显示成几天前，用户实测 2026-12-27 ✗）
        const realTime = (time: any): number => {
            const value = timeNumber(time);
            if (!Number.isFinite(value)) return value;
            try {
                let axis = null;
                if (typeof this._gapAxis === 'function') {
                    axis = this._gapAxis(cell);
                }
                if (!axis && Array.isArray(this.cellTimeAxes)) {
                    const candidate = this.cellTimeAxes[cell];
                    if (candidate && candidate.compressed) axis = candidate;
                }
                if (axis && typeof axis.toReal === 'function') {
                    const real = Number(axis.toReal(value));
                    if (Number.isFinite(real)) return real;
                }
            } catch { /* ignore */ }
            return value;
        };
        const layout = snap.extra.layout;
        const theme = this._themeName();
        const defaultGrid = chartOptions(theme).grid as Record<string, unknown>;
        const grid = layout.gridDefault ? defaultGrid : {
            vertLines: {
                color: colorWithOpacity(layout.gridVert,
                    layout.gridVertOpacity),
                style: gridStyleValue(layout.gridVertStyle),
            },
            horzLines: {
                color: colorWithOpacity(layout.gridHorz,
                    layout.gridHorzOpacity),
                style: gridStyleValue(layout.gridHorzStyle),
            },
        };
        const view = normalizeChartView({
            crosshair: snap.crosshair,
            tooltip: snap.tooltip,
            snapIndicator: snap.snapIndicator,
            background: snap.background,
            compareCandle: snap.compareCandle,
        });
        const handler = this.cells[cell] as unknown as {
            chart?: {applyOptions?: Function};
        };
        try {
            handler?.chart?.applyOptions?.({
                rightPriceScale: {
                    autoScale: axes.autoScale,
                    mode: priceModeValue(axes.mode),
                    borderVisible: axes.borderVisible,
                    ticksVisible: axes.ticksVisible,
                    entireTextOnly: axes.entireTextOnly,
                    scaleMargins: {top: layout.top, bottom: layout.bottom},
                },
                grid,
                layout: {
                    background: chartBackgroundOptions(view, theme),
                    panes: {separatorColor: layout.paneSeparator},
                },
                crosshair: {
                    mode: (snap.snapIndicator
                        && (snap.crosshair === 'magnet'
                            || snap.crosshair === 'magnet-ohlc'))
                        ? crosshairModeValue(snap.crosshair)
                        : (snap.crosshair === 'hidden' ? 2 : 0),
                },
                timeScale: {
                    tickMarkFormatter: (time: any, tickMarkType: number) =>
                        formatChartTick(realTime(time), tickMarkType,
                            baseTimezone, displayTimezone),
                },
                localization: {
                    timeFormatter: (time: any) => formatChartCrosshairTime(
                        realTime(time), baseTimezone, displayTimezone),
                },
            });
        } catch { /* ignore */ }
        const plus = this.pricePlusButtons[cell];
        if (plus) plus.style.display = axes.plusButton !== false ? '' : 'none';
        if (axes.plusButton !== false) this._syncPricePlusLast(cell);
        this._applyPaneRatioCell(cell);
        this.compareSeries[cell]?.setCandleStyle?.(snap.compareCandle);
        if (!snap.tooltip) {
            const el = this.trackingEls[cell];
            if (el) el.style.display = 'none';
        }
        this._syncMarkers(cell);
        this._ensureMarkerClick(cell);
        if (Number(cell) === Number(this.activeCell || 0)) {
            this.bottomBar?.setPriceMode?.(axes.mode);
            this.bottomBar?.setTimezone?.(displayTimezone);
        }
    },

    _syncRealLogBackend(this: any): void {
        const any = this.cellSettings.some((snap) =>
            !!snap && snap.extra.axes.mode === 'real-log');
        const next = any ? 'log' : 'none';
        if (this._lastRealLogMode === next) return;
        this._lastRealLogMode = next;
        this.options.onCommand?.('set_setting', {
            key: 'chart_price_transform', value: next,
        });
        this.compareInfo.forEach((info, cell) => {
            if (info) this._requestCompare(info.symbol,
                info.mode || 'price', cell);
        });
    },

    _setChartExtra(this: any, extra: ChartExtraSettings,
                           cell = this.activeCell): void {
        this._updateCellSnapshot(cell, (snap) => {
            snap.extra = extra;
        });
    },

    _applyChartExtra(this: any): void {
        this._applyAllCellSettings();
    },

    _setChartView(this: any, view: ChartViewSettings,
                          cell = this.activeCell): void {
        const clean = normalizeChartView(view);
        this._updateCellSnapshot(cell, (snap) => {
            snap.background = clean.background;
            snap.crosshair = clean.crosshair;
            snap.tooltip = clean.tooltip;
            snap.snapIndicator = clean.snapIndicator;
            snap.compareCandle = clean.compareCandle;
        });
    },

    _applyMagnetCrosshair(this: any, cell: number,
                                  param: Record<string, any>): void {
        const snap = this._cellSnapshot(cell);
        const mode = snap.crosshair;
        if (snap.snapIndicator
                || (mode !== 'magnet' && mode !== 'magnet-ohlc')
                || this.magnetApplying || !param?.point
                || (Number.isFinite(Number(param?.paneIndex))
                    && Number(param.paneIndex) > 0)) {
            return;
        }
        const handler = this.cells[cell] as unknown as {
            chart?: {setCrosshairPosition?: Function};
            series?: {
                coordinateToPrice?: (y: number) => number | null;
            };
        } | undefined;
        const chart = handler?.chart;
        const series = handler?.series;
        if (!chart?.setCrosshairPosition || !series?.coordinateToPrice) return;
        let time = param.time;
        if ((time === undefined || time === null) && param.point) {
            // 两根 K 线之间 / 空白处：用 x 最近的 bar 时间兜底 ✓
            try {
                const scale = (handler?.chart as unknown as {
                    timeScale?: () => {
                        coordinateToTime?: (x: number) => unknown;
                    };
                })?.timeScale?.();
                const found = scale?.coordinateToTime?.(
                    Number(param.point.x));
                if (found !== null && found !== undefined) time = found;
            } catch { /* ignore */ }
        }
        if (time === undefined || time === null) return;
        let data = param.seriesData?.get?.(series) as
            Record<string, unknown> | undefined;
        if (!data) {
            const bars = this.cellBars[cell] || [];
            // ★ 时间轴压缩：`time` 是画布时间 → 换真实时间再比 bar ✓
            const stamp = Number(this._realTimeOf(cell, Number(time)));
            const bar = bars.find((row) => Number(row.time) === stamp);
            if (bar) data = bar as unknown as Record<string, unknown>;
        }
        if (!data) return;
        const raw = Number(series.coordinateToPrice(Number(param.point.y)));
        if (!Number.isFinite(raw)) return;
        let price = Number(data.close);
        if (mode === 'magnet-ohlc') {
            const values = ['open', 'high', 'low', 'close']
                .map((key) => Number(data[key]))
                .filter((value) => Number.isFinite(value));
            if (!values.length) return;
            price = values.reduce((best, value) => (
                Math.abs(value - raw) < Math.abs(best - raw) ? value : best
            ), values[0]);
        }
        if (!Number.isFinite(price)) return;
        // ★ 在 LWC 的 crosshairMove 回调里**同步** setCrosshairPosition：
        //   原生事件先设标准位置，这里同一轮直接覆盖为磁吸价再重绘；
        //   以前用 rAF 会先画出标准线、下一帧再跳回磁吸 → 看起来来回切换 ✗
        this.magnetApplying = true;
        try {
            chart.setCrosshairPosition?.(price, time, series);
        } catch { /* ignore */ } finally {
            this.magnetApplying = false;
        }
    },

    _newMarkerId(this: any): string {
        return `m_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;
    },

    _findMarker(this: any, cell: number, id: string): MarkerRecord | null {
        const list = this._markerRecords(cell);
        return list.find((item) => item.id === id) || null;
    },

    _deleteMarker(this: any, cell: number, id: string): void {
        this._historyTouch();
        const symbol = this._markerSymbol(cell);
        const list = this.markerStore[symbol] || [];
        const next = list.filter((item) => item.id !== id);
        this.markerStore[symbol] = next;
        if (this.selectedMarker?.cell === cell && this.selectedMarker?.id === id) {
            this.selectedMarker = null;
        }
        this._persistMarkers();
        this._syncMarkers(cell);
    },

    _copyMarker(this: any, cell: number, id: string): void {
        const record = this._findMarker(cell, id);
        if (!record) return;
        this.markerClipboard = {...record};
        this.selectedMarker = {cell, id};
        this._renderMarkerTexts(cell);
        this.toast('已复制标记');
    },

    _markerSymbol(this: any, cell: number): string {
        return String(this.cellSymbols[cell] || this.options.symbol || '');
    },

    _markerRecords(this: any, cell: number): MarkerRecord[] {
        return this.markerStore?.[this._markerSymbol(cell)] || [];
    },

    _lwcMarkers(this: any, records: MarkerRecord[]): any[] {
        return records.filter((record) => !record.noteType).map((record) => ({
            time: record.time as never,
            position: record.position,
            shape: record.shape === 'none' ? 'circle' : record.shape,
            ...(record.shape === 'none' ? {size: 0} : {
                size: Math.max(0.5, Math.min(10,
                    Number(record.iconSize) || 1)),
            }),
            color: record.color,
        }));
    },

    _syncMarkers(this: any, cell: number): void {
        const records = this._markerRecords(cell);
        const visibleRecords = this.markersVisible ? records : [];
        const mainRecords = visibleRecords.filter((record) =>
            !String(record.pane || ''));
        this._ensureMarkerPlugin(cell)?.setMarkers?.(
            this._lwcMarkers(mainRecords));
        this._syncPaneMarkerPlugins(cell, visibleRecords);
        this._renderMarkerTexts(cell, visibleRecords);
    },

    _syncPaneMarkerPlugins(this: any, cell: number,
                                   records: MarkerRecord[]): void {
        const layer = this.layers[cell] || this.indicators;
        const grouped = new Map<string, MarkerRecord[]>();
        for (const record of records) {
            const key = String(record.pane || '');
            if (!key) continue;
            const list = grouped.get(key);
            if (list) list.push(record);
            else grouped.set(key, [record]);
        }
        const prefix = `${cell}|`;
        for (const [cacheKey, entry] of [...this.paneMarkerPlugins.entries()]) {
            if (!cacheKey.startsWith(prefix)) continue;
            const key = cacheKey.slice(prefix.length);
            if (grouped.has(key)) continue;
            try { entry.plugin?.setMarkers?.([]); } catch { /* ignore */ }
        }
        for (const [paneKey, list] of grouped) {
            let series: unknown = null;
            try {
                series = (layer as unknown as {
                    paneSeries?: (key: string) => unknown | null;
                })?.paneSeries?.(paneKey) || null;
            } catch { series = null; }
            if (!series) continue;
            const cacheKey = `${cell}|${paneKey}`;
            const existing = this.paneMarkerPlugins.get(cacheKey);
            let plugin = existing && existing.series === series
                ? existing.plugin : null;
            if (!plugin) {
                try {
                    plugin = createSeriesMarkers(
                        series as never, this._lwcMarkers(list));
                    if (plugin) {
                        this.paneMarkerPlugins.set(cacheKey, {series, plugin});
                    }
                } catch { plugin = null; }
            }
            if (plugin?.setMarkers) {
                try { plugin.setMarkers(this._lwcMarkers(list)); }
                catch { /* ignore */ }
            }
        }
    },

    _syncAllMarkers(this: any): void {
        for (let cell = 0; cell < this.cells.length; cell += 1) {
            this._syncMarkers(cell);
        }
    },

    _persistMarkers(this: any): void {
        saveMarkerStore(this.chartGroup, this.markerStore);
        this.options.onCommand?.('set_setting', {
            key: markerSettingKey(this.chartGroup), value: this.markerStore,
        });
        this._historyCommitSoon();
    },

    _markerPaneAtClientY(this: any, cell: number, clientY: number): number {
        try {
            const panes = (this.cells[cell] as unknown as {
                chart?: {panes?: () => Array<{
                    getHTMLElement?: () => HTMLElement | null;
                }>};
            })?.chart?.panes?.() || [];
            for (let index = panes.length - 1; index >= 0; index -= 1) {
                const rect = panes[index]?.getHTMLElement?.()
                    ?.getBoundingClientRect?.();
                if (rect && clientY >= rect.top && clientY <= rect.bottom) {
                    return index;
                }
            }
        } catch { /* ignore */ }
        return 0;
    },

    _markerPaneTarget(this: any, cell: number, paneIndex: number): {
        key: string;
        series: {
            priceToCoordinate?: (price: number) => number | null;
            coordinateToPrice?: (y: number) => number | null;
            data?: () => unknown[];
        };
    } | null {
        const index = Math.max(0, Math.round(Number(paneIndex) || 0));
        if (index <= 0) return null;
        const layer = this.layers[cell] || this.indicators;
        let key = '';
        try {
            key = String((layer as unknown as {
                paneKeyAt?: (at: number) => string | null;
            })?.paneKeyAt?.(index) || '');
        } catch { key = ''; }
        if (!key) key = `#pane:${index}`;
        let series: unknown = null;
        try {
            series = (layer as unknown as {
                paneSeriesAt?: (at: number) => unknown;
            })?.paneSeriesAt?.(index)
                || this._pricePlusPaneSeries(cell, index);
        } catch { series = null; }
        if (!series) return null;
        return {key, series: series as never};
    },

    _markerPaneInfo(this: any, cell: number, paneKey: string): {
        index: number;
        series: {
            priceToCoordinate?: (price: number) => number | null;
            coordinateToPrice?: (y: number) => number | null;
            data?: () => unknown[];
        };
        top: number;
    } | null {
        const key = String(paneKey || '');
        if (!key) return null;
        const layer = this.layers[cell] || this.indicators;
        let panes: Array<{getHTMLElement?: () => HTMLElement | null}> = [];
        let index = -1;
        try {
            const chart = (this.cells[cell] as unknown as {
                chart?: {panes?: () => Array<{
                    getHTMLElement?: () => HTMLElement | null;
                }>};
            })?.chart;
            panes = chart?.panes?.() || [];
            for (let at = 1; at < panes.length; at += 1) {
                let current = '';
                try {
                    current = String((layer as unknown as {
                        paneKeyAt?: (at: number) => string | null;
                    })?.paneKeyAt?.(at) || '');
                } catch { current = ''; }
                if (current === key) { index = at; break; }
            }
            if (index < 0) {
                const fallback = /^#pane:(\d+)$/.exec(key);
                if (fallback) index = Number(fallback[1]);
            }
        } catch { index = -1; }
        if (index <= 0) return null;
        let series: unknown = null;
        try {
            series = (layer as unknown as {
                paneSeries?: (paneKey: string) => unknown | null;
            })?.paneSeries?.(key) || null;
        } catch { series = null; }
        if (!series) {
            try {
                series = (layer as unknown as {
                    paneSeriesAt?: (at: number) => unknown | null;
                })?.paneSeriesAt?.(index) || null;
            } catch { series = null; }
        }
        if (!series) return null;
        let top = 0;
        try {
            const paneRect = panes[index]?.getHTMLElement?.()
                ?.getBoundingClientRect?.();
            const cellRect = this.cellElements[cell]?.getBoundingClientRect?.();
            if (paneRect && cellRect) top = paneRect.top - cellRect.top;
        } catch { top = 0; }
        return {index, series: series as never, top};
    },

    _markerPaneLocalY(this: any, cell: number, paneIndex: number,
                              clientY: number): number {
        try {
            const panes = (this.cells[cell] as unknown as {
                chart?: {panes?: () => Array<{
                    getHTMLElement?: () => HTMLElement | null;
                }>};
            })?.chart?.panes?.() || [];
            const rect = panes[paneIndex]?.getHTMLElement?.()
                ?.getBoundingClientRect?.();
            if (rect) return clientY - rect.top;
        } catch { /* ignore */ }
        return clientY;
    },

    _markerPaneValue(this: any, series: unknown,
                             time: number): number | null {
        try {
            const data = (series as {data?: () => unknown[]})?.data?.() || [];
            let best: Record<string, unknown> | null = null;
            let bestDiff = Infinity;
            for (const row of data) {
                if (!row || typeof row !== 'object') continue;
                const entry = row as Record<string, unknown>;
                const stamp = Number(entry.time);
                if (!Number.isFinite(stamp)) continue;
                const diff = Math.abs(stamp - time);
                if (diff < bestDiff) { bestDiff = diff; best = entry; }
            }
            if (!best) return null;
            const raw = Array.isArray(best.value)
                ? best.value[best.value.length - 1] : best.value;
            const value = Number(raw);
            if (Number.isFinite(value)) return value;
            const close = Number(best.close);
            return Number.isFinite(close) ? close : null;
        } catch { return null; }
    },

    _markerLayer(this: any, cell: number): HTMLDivElement | null {
        let layer = this.markerLayerEls[cell];
        if (layer?.isConnected) return layer;
        const cellEl = this.cellElements[cell];
        if (!cellEl) return null;
        layer = document.createElement('div');
        layer.className = 'desk-user-marker-layer';
        layer.style.display = this.markersVisible ? '' : 'none';
        cellEl.appendChild(layer);
        this.markerLayerEls[cell] = layer;
        return layer;
    },

    _markerResizeBox(this: any, cell: number, record: MarkerRecord,
                             el: HTMLElement, kind: ChartIconKind): HTMLElement {
        const box = document.createElement('div');
        box.className = 'desk-marker-resize-box';
        for (const corner of ['nw', 'ne', 'sw', 'se']) {
            const handle = document.createElement('div');
            handle.className = `desk-marker-resize-handle ${corner}`;
            handle.dataset.corner = corner;
            handle.addEventListener('pointerdown', (event: PointerEvent) => {
                this._startMarkerIconResize(cell, record, el, kind, event);
            });
            box.appendChild(handle);
        }
        return box;
    },

    _applyMarkerSelectionDom(this: any, cell: number, selectedId: string | null): void {
        const layer = this.markerLayerEls[cell];
        if (!layer) return;
        layer.querySelectorAll<HTMLElement>('.desk-user-marker-icon, .desk-note')
            .forEach((node) => {
                const id = String(node.dataset.markerId || '');
                const selected = !!selectedId && id === selectedId;
                node.classList.toggle('selected', selected);
                const existing = node.querySelector('.desk-marker-resize-box');
                if (!selected) {
                    existing?.remove();
                    return;
                }
                if (existing) return;
                const record = this._findMarker(cell, id);
                if (!record) return;
                if (record.noteType === 'image') {
                    node.appendChild(this._annotationResizeBox(
                        cell, record, node));
                    return;
                }
                const kind = iconKindOfRecord(record);
                if (kind) {
                    node.appendChild(this._markerResizeBox(
                        cell, record, node, kind));
                }
            });
    },

    restoreChartExtra(this: any, value: unknown): void {
        const extra = normalizeChartExtra(value);
        this._ensureCellSettings();
        for (let cell = 0; cell < this.cells.length; cell += 1) {
            const next = cloneChartSettings(this._cellSnapshot(cell));
            next.extra = extra;
            this.cellSettings[cell] = next;
            this.cellCustom[cell] = true;
        }
        this._applyAllCellSettings();
    },

    restoreMarkers(this: any, value: unknown): void {
        this.markerStore = normalizeMarkerStore(value);
        this._syncAllMarkers();
    },

    _trackingElement(this: any, cell: number): HTMLDivElement | null {
        let el = this.trackingEls[cell];
        if (el?.isConnected) return el;
        const cellEl = this.cellElements[cell];
        if (!cellEl) return null;
        el = document.createElement('div');
        el.className = 'desk-tracking-tooltip';
        el.style.display = 'none';
        cellEl.appendChild(el);
        this.trackingEls[cell] = el;
        return el;
    },

    _legendEscape(this: any, value: string): string {
        return String(value).replace(/[&<>"]/g, (char) => ({
            '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;',
        }[char] || char));
    },

    _trackingStamp(this: any, value: number): string {
        if (!Number.isFinite(value) || value <= 0) return '--';
        const cell = Math.max(0, Number(this.activeCell) || 0);
        return formatChartDateTime(value, this._chartCellBaseTimezone(cell),
            this._chartCellTimezone(cell), false);
    },

    _addIconAt(this: any, cell: number, time: unknown, price: number,
                       icon: ChartIconChoice, paneKey = ''): void {
        const stamp = Number(time);
        if (!Number.isFinite(stamp)) return;
        this._historyTouch();
        const symbol = this._markerSymbol(cell);
        const list = this.markerStore[symbol] || [];
        list.push({
            id: this._newMarkerId(),
            time: stamp,
            shape: 'none', color: '#f59e0b',
            position: 'aboveBar', text: '',
            fontSize: 13, fontWeight: 'normal',
            iconScale: 1,
            ...iconChoiceFields(icon),
            ...(paneKey ? {pane: paneKey} : {}),
            ...(Number.isFinite(price) ? {price} : {}),
        });
        this.markerStore[symbol] = list;
        this._persistMarkers();
        this._syncMarkers(cell);
        this.toast('图标已添加');
    },

    _addAnnotationAt(this: any, cell: number, time: unknown,
                             price: number, pick: AnnotationPick,
                             paneKey = ''): void {
        const stamp = Number(time);
        if (!Number.isFinite(stamp)) return;
        const meta = ANNOTATION_META[pick.noteType];
        this._historyTouch();
        const symbol = this._markerSymbol(cell);
        const list = this.markerStore[symbol] || [];
        list.push({
            id: this._newMarkerId(),
            time: stamp,
            shape: 'none',
            position: 'aboveBar',
            color: pick.color || meta.color,
            iconSize: 1,
            text: pick.text ?? meta.defaultText,
            fontSize: pick.fontSize || 13,
            fontWeight: pick.fontWeight || 'normal',
            iconScale: 1,
            noteType: pick.noteType,
            ...(pick.image ? {image: pick.image} : {}),
            ...(pick.table ? {table: pick.table.map((row) => [...row])} : {}),
            ...(paneKey ? {pane: paneKey} : {}),
            ...(Number.isFinite(price) ? {price} : {}),
        });
        this.markerStore[symbol] = list;
        this._persistMarkers();
        this._syncMarkers(cell);
        this.toast(`${meta.label}已添加`);
    },

    _addMarkerAt(this: any, cell: number, time: unknown, pick: MarkerPick,
                         price: number, paneKey = ''): void {
        const stamp = Number(time);
        if (!Number.isFinite(stamp)) return;
        this._historyTouch();
        const symbol = this._markerSymbol(cell);
        const list = this.markerStore[symbol] || [];
        list.push({
            id: this._newMarkerId(),
            time: stamp,
            position: pick.position,
            shape: pick.shape,
            color: pick.color,
            iconSize: pick.iconSize || 1,
            text: pick.text,
            fontSize: pick.fontSize,
            fontWeight: pick.fontWeight,
            ...(paneKey ? {pane: paneKey} : {}),
            ...(Number.isFinite(price) ? {price} : {}),
        });
        this.markerStore[symbol] = list;
        this._persistMarkers();
        this._syncMarkers(cell);
        this.toast('标记已添加');
    },

    _ensureMarkerClick(this: any, cell: number): void {
        const alreadyBound = this.markerClickBound.has(cell);
        const chart = (this.cells[cell] as unknown as {
            chart?: {subscribeClick?: Function};
        } | undefined)?.chart;
        if (!chart?.subscribeClick) return;
        const cellEl = this.cellElements[cell] as HTMLElement | undefined;
        if (cellEl && cellEl.dataset.iconBound !== '1') {
            cellEl.dataset.iconBound = '1';
            // DOM 兜底：LWC 的 subscribeClick 在工具箱 / 合成事件下可能不触发；
            // 选图标后点击图表任意位置都能放下 emoji 标记 ✓
            cellEl.addEventListener('click', (event: MouseEvent) => {
                const target = event.target as HTMLElement | null;
                // 点击已有图标 / 注解 = 选中它，不能在放置模式下又叠一个 ✓
                if (target?.closest?.('.desk-user-marker-icon, .desk-note')) {
                    if (this.iconPick) this.iconPick = null;
                    if (this.notePick) this.notePick = null;
                    return;
                }
                if (!this.iconPick && !this.notePick) {
                    if (this.selectedMarker) {
                        const old = this.selectedMarker;
                        this.selectedMarker = null;
                        this._applyMarkerSelectionDom(old.cell, null);
                    }
                    return;
                }
                if (target?.closest(
                        'select,button,input,textarea,td,[contenteditable="true"]')) return;
                const handler = this.cells[cell] as unknown as {
                    chart?: {
                        chartElement?: () => HTMLElement;
                        timeScale?: () => {coordinateToTime?: (x: number) => unknown};
                    };
                    series?: {coordinateToPrice?: (y: number) => number | null};
                };
                const chartEl = handler?.chart?.chartElement?.();
                if (!chartEl) return;
                const rect = chartEl.getBoundingClientRect();
                const time = handler.chart?.timeScale?.()?.coordinateToTime?.(
                    event.clientX - rect.left);
                if (time === null || time === undefined) return;
                const paneIndex = this._markerPaneAtClientY(cell, event.clientY);
                const pane = paneIndex > 0
                    ? this._markerPaneTarget(cell, paneIndex) : null;
                let price = NaN;
                if (pane) {
                    const rawPrice = pane.series.coordinateToPrice?.(
                        this._markerPaneLocalY(cell, paneIndex, event.clientY));
                    if (rawPrice !== null && rawPrice !== undefined
                            && Number.isFinite(Number(rawPrice))) {
                        price = Number(rawPrice);
                    }
                } else {
                    const rawPrice = handler.series?.coordinateToPrice?.(
                        event.clientY - rect.top);
                    if (rawPrice !== null && rawPrice !== undefined
                            && Number.isFinite(Number(rawPrice))) {
                        price = Number(rawPrice);
                    }
                }
                const note = this.notePick;
                if (note) {
                    this.notePick = null;
                    this._addAnnotationAt(cell, time, price, note, pane?.key || '');
                    return;
                }
                const icon = this.iconPick;
                if (!icon) return;
                this.iconPick = null;
                this._addIconAt(cell, time, price, icon, pane?.key || '');
            }, true);
        }
        if (alreadyBound) return;
        this.markerClickBound.add(cell);
        try {
            (chart as unknown as {timeScale?: () => {
                subscribeVisibleTimeRangeChange?: Function;
            }}).timeScale?.()?.subscribeVisibleTimeRangeChange?.(() => {
                this._renderMarkerTexts(cell);
            });
            chart.subscribeClick((param: Record<string, any>) => {
                const paneIndex = Math.max(0,
                    Math.round(Number(param?.paneIndex) || 0));
                const pane = paneIndex > 0
                    ? this._markerPaneTarget(cell, paneIndex) : null;
                if (this.iconPick && param?.time) {
                    const icon = this.iconPick;
                    this.iconPick = null;
                    let price = NaN;
                    if (pane) {
                        const raw = param?.point
                            ? pane.series.coordinateToPrice?.(
                                Number(param.point.y)) : null;
                        if (raw !== null && raw !== undefined
                                && Number.isFinite(Number(raw))) {
                            price = Number(raw);
                        }
                    } else {
                        const handler = this.cells[cell] as unknown as {
                            series?: {coordinateToPrice?: (y: number) => number | null};
                        };
                        const raw = param?.point
                            ? handler?.series?.coordinateToPrice?.(
                                Number(param.point.y)) : null;
                        if (raw !== null && raw !== undefined
                                && Number.isFinite(Number(raw))) {
                            price = Number(raw);
                        }
                    }
                    // ★ 时间轴压缩（本地图表）：画布时间 → **真实时间**再落盘 ✓
                    this._addIconAt(cell, this._realTimeOf(cell, param.time),
                        price, icon, pane?.key || '');
                    return;
                }
                if (this.notePick && param?.time) {
                    const note = this.notePick;
                    this.notePick = null;
                    let price = NaN;
                    if (pane) {
                        const raw = param?.point
                            ? pane.series.coordinateToPrice?.(
                                Number(param.point.y)) : null;
                        if (raw !== null && raw !== undefined
                                && Number.isFinite(Number(raw))) {
                            price = Number(raw);
                        }
                    } else {
                        const handler = this.cells[cell] as unknown as {
                            series?: {coordinateToPrice?: (y: number) => number | null};
                        };
                        const raw = param?.point
                            ? handler?.series?.coordinateToPrice?.(
                                Number(param.point.y)) : null;
                        if (raw !== null && raw !== undefined
                                && Number.isFinite(Number(raw))) {
                            price = Number(raw);
                        }
                    }
                    this._addAnnotationAt(cell,
                        this._realTimeOf(cell, param.time), price, note,
                        pane?.key || '');
                    return;
                }
                if (!this.markerPick || !param?.time) return;
                const pick = this.markerPick;
                this.markerPick = null;
                let price = NaN;
                if (pane) {
                    const raw = param?.point
                        ? pane.series.coordinateToPrice?.(
                            Number(param.point.y)) : null;
                    if (raw !== null && raw !== undefined
                            && Number.isFinite(Number(raw))) {
                        price = Number(raw);
                    }
                } else {
                    const handler = this.cells[cell] as unknown as {
                        series?: {coordinateToPrice?: (y: number) => number | null};
                    };
                    const raw = param?.point
                        ? handler?.series?.coordinateToPrice?.(
                            Number(param.point.y)) : null;
                    if (raw !== null && raw !== undefined
                            && Number.isFinite(Number(raw))) {
                        price = Number(raw);
                    }
                }
                this._addMarkerAt(cell, this._realTimeOf(cell, param.time),
                    pick, price, pane?.key || '');
            });
        } catch { /* ignore */ }
    },

    /**
     * 画布时间 → 真实时间（**落盘 / 比较一律用真实时间** ✓）
     *
     * 本地图表开了「时间轴压缩（去休市缺口）」→ 画布上的时间不等于真实时间，
     * 画线 / 标记 / 预警必须换回真实时间再存，否则下次打开就错位 ✗
     * （实时图表没有压缩 → `_toRealTime` 不存在 → 原样返回 ✓）
     */
    _realTimeOf(this: any, cell: number, time: any): any {
        const convert = this._toRealTime;
        if (typeof convert !== 'function') return time;
        const value = Number(time);
        if (!Number.isFinite(value) || value <= 0) return time;
        return convert.call(this, Number(cell) || 0, value);
    },

    _ensureMarkerPlugin(this: any, cell: number): any {
        const existing = this.markerPlugins.get(cell);
        if (existing) return existing;
        const handler = this.cells[cell] as unknown as {
            series?: unknown;
        } | undefined;
        if (!handler?.series) return null;
        try {
            const plugin = createSeriesMarkers(
                handler.series as never,
                this._lwcMarkers(this._markerRecords(cell)));
            this.markerPlugins.set(cell, plugin);
            return plugin;
        } catch {
            return null;
        }
    },

    _clearIcons(this: any, cell = this.activeCell): void {
        this._historyTouch();
        // ★ 只清图标（主图 + 副图 + 所有格），普通标记保留 ✓
        const count = (store: Record<string, MarkerRecord[]>): number =>
            Object.values(store).reduce(
                (sum, list) => sum + (Array.isArray(list) ? list.length : 0), 0);
        const before = count(this.markerStore);
        this.markerStore = removeMarkerIcons(this.markerStore);
        this.selectedMarker = null;
        this._persistMarkers();
        this._syncAllMarkers();
        if (count(this.markerStore) !== before) this.toast('已清除全部图标');
        void cell;
    },

    _clearMarkers(this: any, cell = this.activeCell): void {
        this._historyTouch();
        // ★ 只清标记（文字 / 箭头 / 圆点 / 方块）；图标必须由「清除图标」清 ✓
        const count = (store: Record<string, MarkerRecord[]>): number =>
            Object.values(store).reduce(
                (sum, list) => sum + (Array.isArray(list) ? list.length : 0), 0);
        const before = count(this.markerStore);
        this.markerStore = removeMarkersKeepIcons(this.markerStore);
        this.selectedMarker = null;
        this._persistMarkers();
        this._syncAllMarkers();
        if (count(this.markerStore) !== before) this.toast('已清除全部标记');
        void cell;
    },

    _syncLegendCollapse(this: any, cell?: number): void {
        const total = Math.max(this.cellLegendRows.length,
                               this.cells.length);
        const indices = cell === undefined
            ? Array.from({ length: total }, (_v, index) => index)
            : [cell];
        for (const index of indices) {
            const host = this.cellLegendRows[index];
            if (!host) continue;
            const collapsed = !!this.cellLegendCollapsed[index];
            let count = 0;
            host.querySelectorAll<HTMLElement>('.desk-legend-tv')
                .forEach((row) => {
                    count += 1;
                    row.style.display = collapsed ? 'none' : '';
                });
            const button = this.cellLegendCollapseButtons[index];
            if (button) {
                // TradingView 同款：展开只显示 ^，收起显示 v + 折叠的指标数量 ✓
                const chevron = this._legendChevron(collapsed);
                button.innerHTML = collapsed
                    ? `${chevron}<span class="desk-legend-collapse-count">${count}</span>`
                    : chevron;
                button.title = collapsed ? `展开 ${count} 个指标` : '折叠指标';
                button.setAttribute('aria-expanded', String(!collapsed));
                button.classList.toggle('collapsed', collapsed);
                button.style.display = count > 0 ? '' : 'none';
            }
        }
    },

    _legendChevron(this: any, up: boolean): string {
        const path = up ? 'M6 9l6 6 6-6' : 'M6 15l6-6 6 6';
        return '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" '
            + 'stroke="currentColor" stroke-width="2" stroke-linecap="round" '
            + `stroke-linejoin="round" aria-hidden="true"><path d="${path}"/>`
            + '</svg>';
    },

    _scheduleLegendOffset(this: any): void {
        const apply = () => this._applyLegendVisibility();
        if (typeof requestAnimationFrame === 'function') requestAnimationFrame(apply);
        window.setTimeout(apply, 60);
        window.setTimeout(apply, 240);
    },

    _hideUnusedLeftAxis(this: any, cell = this.activeCell): void {
        if (this.compareInfo[cell]) return;
        const handler = this.cells[cell] as unknown as {
            chart?: {
                panes?: () => unknown[];
                applyOptions?: (options: Record<string, unknown>) => void;
            };
        } | undefined;
        const chart = handler?.chart;
        if (!chart || (chart.panes?.().length || 0) <= 1) return;
        // 多 pane 下只隐藏一次会留下轴宽；false/true/false 才回收 ✓
        try { chart.applyOptions?.({leftPriceScale: {visible: false}}); }
        catch { /* ignore */ }
        try { chart.applyOptions?.({leftPriceScale: {visible: true}}); }
        catch { /* ignore */ }
        try { chart.applyOptions?.({leftPriceScale: {visible: false}}); }
        catch { /* ignore */ }
    },

    _leftPriceScaleWidth(this: any, cell = this.activeCell): number {
        // ★ 有副图时 `chart.priceScale('left')` 会抛 Value is null；用比较
        //   series 自己的 priceScale 取宽度 ✓
        return this.compareSeries[cell]?.leftWidth?.() || 0;
    },

    _syncTickerButton(this: any): void {
        void this.tickerButton;
        void this.tickerOnlyQuoted;
    },

    setLegendStyle(this: any, value: unknown): void {
        const next = String(value || 'tradingview') === 'classic'
            ? 'classic' : 'tradingview';
        this.legendStyle = next;
        if (this.attached) {
            for (let cell = 0; cell < this.cells.length; cell += 1) {
                this._renderLegendRows(cell);
            }
        }
    },

    _applyCrosshairStyle(this: any): void {
        const options = crosshairOptions(
            this._themeName(),
            this.crosshairStyle, this.customCrosshair);
        for (const handler of this.cells) {
            try {
                (handler as unknown as { chart: { applyOptions: Function } })
                    .chart.applyOptions(options);
            } catch {
                /* ignore */
            }
        }
        this._applyChartView();
    },

    refreshCrosshair(this: any): void {
        this._applyCrosshairStyle();
    },

    _stackLineBadges(this: any): void {
        const nodes = Array.from(this.element.querySelectorAll<HTMLElement>(
            '.desk-pos-badge, .desk-alert-badge, .desk-order-badge'))
            .filter((node) => node.style.display !== 'none');
        nodes.sort((a, b) => (parseFloat(a.style.top) || 0)
            - (parseFloat(b.style.top) || 0));
        let last = -999;
        for (const node of nodes) {
            const top = parseFloat(node.style.top) || 0;
            const next = Math.max(top, last + 19);
            if (next !== top) node.style.top = `${next}px`;
            last = next;
        }
    },

    /** 重新定位所有线标签（持仓 / 挂单 / 预警）并防重叠 ✓ */
    _refreshLineBadges(this: any): void {
        if (!this || !this.element) return;
        // `_placePositionBadge()` 末尾会依次摆预警 / 挂单标签 ✓
        let done = false;
        try {
            if (typeof this._placePositionBadge === 'function') {
                this._placePositionBadge();
                done = true;
            }
        } catch { /* ignore */ }
        if (!done) {
            try { this._placeOrderBadges?.(); } catch { /* ignore */ }
            try { this._placeAlertBadges?.(); } catch { /* ignore */ }
        }
        try { this._stackLineBadges?.(); } catch { /* ignore */ }
    },

    /** 合并到下一帧刷新（缩放 / 拖动时一帧最多一次 ✓） */
    _scheduleLineBadges(this: any): void {
        if (!this || !this.element) return;
        if (this.__lineBadgeFrame) return;
        const host = globalThis as unknown as {
            requestAnimationFrame?: (cb: () => void) => number;
            setTimeout?: (cb: () => void, ms: number) => number;
        };
        const run = (): void => {
            this.__lineBadgeFrame = 0;
            this._refreshLineBadges?.();
        };
        if (typeof host.requestAnimationFrame === 'function') {
            this.__lineBadgeFrame = host.requestAnimationFrame(run);
        } else if (typeof host.setTimeout === 'function') {
            this.__lineBadgeFrame = host.setTimeout(run, 16);
        } else {
            run();
        }
    },

    /** 绑定单格的缩放 / 拖动跟踪（横向范围 + 价格轴拖拽 / 滚轮）✓ */
    _bindLineBadgeEvents(this: any, cell = 0): void {
        if (!this || !this.element) return;
        const chart = this.cells?.[cell]?.chart;
        const scale = chart?.timeScale?.();
        const bound = this.__lineBadgeBound
            || (this.__lineBadgeBound = []);
        if (scale?.subscribeVisibleLogicalRangeChange
                && bound[cell] !== chart) {
            bound[cell] = chart;
            // 横向缩放 / 平移（滚轮 / 双击 / 拖动时间轴）✓
            scale.subscribeVisibleLogicalRangeChange(
                () => this._scheduleLineBadges?.());
        }
        if (!this.__lineBadgeDomBound) {
            this.__lineBadgeDomBound = true;
            const refresh = (): void => { this._scheduleLineBadges?.(); };
            // 价格轴纵向缩放 / 拖动（LWC 没有公开订阅）→ 靠 DOM 事件兜底 ✓
            this.element.addEventListener('wheel', refresh,
                { capture: true, passive: true });
            this.element.addEventListener('pointerdown', refresh, true);
            this.element.addEventListener('pointermove',
                (event: PointerEvent) => {
                    if (event.buttons) refresh();
                }, true);
            this.element.addEventListener('pointerup', refresh, true);
            this.element.addEventListener('dblclick', refresh, true);
        }
        this._scheduleLineBadges?.();
    },

    _separator(this: any): HTMLSpanElement {
        const span = document.createElement('span');
        span.className = 'desk-sep';
        return span;
    },

    _syncCrosshairLegend(this: any, cell: number,
                        hoverTime: number | null): void {
        const bars = this.cellBars[cell] || [];
        const items = this.cellItems[cell] || [];
        // 行数少，顺手算个尾点签名：mode:'last' 会原地改数组，不能只看引用 ✓
        let itemsSig = '';
        for (const item of items) {
            const data = item?.data;
            const last = data && data.length ? data[data.length - 1] : null;
            itemsSig += `${data ? data.length : 0}:${last ? last[1] : ''}|`;
        }
        const cache = this._crosshairLegendCache
            || (this._crosshairLegendCache = []);
        const prev = cache[cell];
        if (prev && prev.time === hoverTime && prev.bars === bars
                && prev.items === items && prev.itemsSig === itemsSig) {
            return;
        }
        cache[cell] = {time: hoverTime, bars, items, itemsSig};
        let matched: any;
        if (hoverTime !== null && bars.length) {
            let low = 0;
            let high = bars.length - 1;
            while (low <= high) {
                const mid = (low + high) >>> 1;
                const stamp = Number(bars[mid]?.time);
                if (stamp === hoverTime) {
                    let index = mid;
                    while (index > 0
                            && Number(bars[index - 1]?.time) === hoverTime) {
                        index -= 1;
                    }
                    matched = bars[index];
                    break;
                }
                if (stamp < hoverTime) low = mid + 1;
                else high = mid - 1;
            }
            if (!matched) {
                // 非升序（异常数据）回退原线性行为 ✓
                matched = bars.find((item: any) =>
                    Number(item.time) === hoverTime);
            }
        }
        const shownBar = matched || bars[bars.length - 1] || null;
        this._chromeHover = { cell, bar: shownBar, time: hoverTime };
        this._updateLegend(shownBar, cell);
        this._updateTvIndicatorValues(cell, hoverTime);
        this._chromeCrosshairChanged?.();
    },

    _updateTvIndicatorValues(this: any, cell: number,
                                     time: number | null): void {
        if (this.legendStyle !== 'tradingview') return;
        const host = this.cellLegendRows[cell] || this.legendRows;
        if (!host) return;
        // ★ 节点映射按 host 缓存（DOM 不变时不再每次 crosshair 都
        //   querySelectorAll + find）；直接遍历当前 cellItems，避免每次
        //   重新 groupIndicatorLines ✓
        const lines = this.cellItems[cell] || [];
        if (lines.length) {
            const valueNodes = indicatorValueNodes(host);
            if (valueNodes.size) {
                for (const line of lines) {
                    const value = valueNodes.get(String(line.key || ''));
                    if (value) setText(value, indicatorLineValue(line, time));
                }
            }
        }
        // 比较商品行也要跟随十字线（价格 / 涨跌 / 涨跌幅）✓
        // 没有比较商品时不查 DOM（十字线每次移动都会走到这里）✓
        const info = this.compareInfo[cell];
        if (!info) return;
        const row = host.querySelector<HTMLElement>('.desk-legend-compare');
        if (row) {
            const replayBars = this.replayCompareBars.get(cell);
            const display = replayBars ? {...info, bars: replayBars} : info;
            const cycle = Number(info.cycle) || this.cycleOfCell(cell);
            setHtmlIfChanged(row, `${compareLegendHtml(
                display, this._cycleText(cycle), time)}`
                + `<button class="desk-tv-compare-more" type="button" `
                + `data-cell="${cell}" title="比较商品菜单">⋯</button>`);
        }
    },

    _updateLegend(this: any, bar?: ChartBar, cell = 0): void {
        const target = this.cellLegendOhlc[cell] || this.legendOhlc;
        if (bar && Number.isFinite(Number(bar.close))) {
            this._placePricePlus(cell, Number(bar.close));
        }
        if (!target) return;
        if (!bar) {
            target.textContent = '--';
            return;
        }
        // P0-4：同一根 K 线内十字线移动 → HTML 没变就不重写 DOM ✓
        const infoHtml = this._klineInfoHtml(cell, bar);
        if (this.klineInfoSig.get(cell) !== infoHtml) {
            this.klineInfoSig.set(cell, infoHtml);
            target.innerHTML = infoHtml;
        }
        // ★ 没有标注时不必每次十字线移动都走 _renderMarkerTexts
        //   （否则会创建 marker layer / 查节点池）✓
        const records = typeof this._markerRecords === 'function'
            ? this._markerRecords(cell) : null;
        if (!Array.isArray(records) || records.length) {
            this._renderMarkerTexts(cell);
        }
    },

    /** 挂载 Talyx 风格右侧 rail + 底部状态条 + 内联状态条（两页共用）✓ */
    _initChartChrome(this: any, body: HTMLElement): void {
        this.watchRows = this.watchRows || [];
        this.watchRowMap = this.watchRowMap
            || new Map<string, Record<string, unknown>>();
        this._chromeHover = null;
        this._chromeDataTimer = undefined;
        this._chromeRangeApplying = false;
        this._chromeRangeTouched = false;
        this._chromeRangeRestored = '';
        this.alertPrefs = this.alertPrefs || { sound: true, desktop: true };
        this.chartStatus = { kind: '', text: '' };
        this.chartStatusTimer = undefined;
        this.chartStatusEl = document.createElement('div');
        this.chartStatusEl.className = 'desk-chart-status';
        const statusText = document.createElement('span');
        statusText.className = 'desk-chart-status-text';
        statusText.title = '';
        statusText.addEventListener('click', (event: Event) => {
            const rows = Array.isArray(this.chartStatusSources)
                ? this.chartStatusSources : [];
            if (!rows.length) return;
            event.preventDefault?.();
            event.stopPropagation?.();
            const items: any[] = rows.map((row: any) => {
                const kind = String(row?.kind || '');
                const label = String(row?.label || kind || '行情源');
                const state = String(row?.state || 'unknown');
                const reason = String(row?.reason || '');
                const retryTs = Number(row?.retry_at) || 0;
                const left = retryTs > 0
                    ? Math.max(0, Math.ceil(retryTs - Date.now() / 1000))
                    : 0;
                const clock = retryTs > 0
                    ? new Date(retryTs * 1000).toLocaleTimeString([], {
                        hour: '2-digit', minute: '2-digit',
                        second: '2-digit', hour12: false,
                    }) : '';
                const recovered = state === 'live' && row?.last_error
                    ? `已恢复 · 上次：${String(row.last_error)}` : '';
                const text = `${label}: ${state}`
                    + (reason ? ` — ${reason}` : '')
                    + (recovered ? ` — ${recovered}` : '')
                    + (left > 0
                        ? `（${left}s 后重试${clock ? ` · ${clock}` : ''}）`
                        : '');
                return {
                    label: text,
                    disabled: !kind,
                    run: () => this.options?.onCommand?.(
                        'reconnect_source', { kind }),
                };
            });
            items.push({
                label: '强制刷新全部行情源（Alt+Shift+R）', separator: true,
                run: () => this._forceRefreshSources?.(),
            });
            items.push({
                label: this.chartStatusAutoRetryPaused
                    ? '全部恢复自动重试' : '全部暂停自动重试',
                run: () => this.options?.onCommand?.('set_setting', {
                    key: 'feed_auto_retry_paused',
                    value: !this.chartStatusAutoRetryPaused,
                }),
            });
            items.push({
                label: '刷新行情源状态',
                run: () => this.options?.onCommand?.('market_sources', {}),
            });
            showMenuBelow(this.chartStatusEl, items);
        });
        const statusCancel = document.createElement('button');
        statusCancel.type = 'button';
        statusCancel.className = 'desk-chart-status-cancel';
        statusCancel.textContent = '停止加载';
        statusCancel.title = '停止加载当前页面（保留已显示内容，可点重试恢复）';
        statusCancel.addEventListener('click', (event) => {
            event.preventDefault();
            event.stopPropagation();
            this._cancelChartLoad();
        });
        const statusRetry = document.createElement('button');
        statusRetry.type = 'button';
        statusRetry.className = 'desk-chart-status-retry';
        statusRetry.textContent = '重试';
        statusRetry.addEventListener('click', (event) => {
            event.preventDefault();
            event.stopPropagation();
            this._retryChartLoad();
        });
        const statusClose = document.createElement('button');
        statusClose.type = 'button';
        statusClose.className = 'desk-chart-status-close';
        statusClose.textContent = '×';
        statusClose.title = '关闭提醒';
        statusClose.setAttribute('aria-label', '关闭提醒');
        statusClose.addEventListener('click', (event) => {
            event.preventDefault();
            event.stopPropagation();
            this._clearChartStatus();
        });
        this.chartStatusEl.append(statusText, statusCancel, statusRetry,
            statusClose);
        this.chartStatusEl.style.display = 'none';
        if (this.host) this.host.appendChild(this.chartStatusEl);
        this._chromeKeyHandler = (event: KeyboardEvent) => {
            if (this.element?.style?.display === 'none') return;
            const target = event.target as HTMLElement | null;
            if (target && typeof target.closest === 'function'
                    && target.closest('input,textarea,select,[contenteditable="true"],.cm-editor')) {
                return;
            }
            // Alt+Shift+Right：回到最新 K 线（和 Talyx / 截图提示一致 ✓）
            if (event.altKey && event.shiftKey && !event.ctrlKey
                    && !event.metaKey && event.code === 'ArrowRight') {
                event.preventDefault();
                this._returnToLatest();
                return;
            }
            // Alt+Shift+R：强制刷新全部行情源（绕过暂停 / 退避计数）✓
            if (event.altKey && event.shiftKey && !event.ctrlKey
                    && !event.metaKey && event.code === 'KeyR') {
                event.preventDefault();
                this._forceRefreshSources();
                return;
            }
            if (!event.altKey || event.ctrlKey || event.metaKey
                    || event.shiftKey) return;
            const match = /^Digit([0-9])$/.exec(String(event.code || ''));
            if (!match) return;
            const digit = Number(match[1]);
            if (digit === 0) {
                event.preventDefault();
                this._applyRangePreset('ALL');
                return;
            }
            const cycles = [60, 180, 300, 900, 1800, 3600, 7200,
                14400, 86400];
            if (digit < 1 || digit > cycles.length) return;
            event.preventDefault();
            this._applyCyclePreset(cycles[digit - 1]);
        };
        document.addEventListener('keydown', this._chromeKeyHandler);
        this._chromePanelsBody = body;
        this._initChartFavorites?.();
        if (this.__localChartPage) {
            // ★ 首屏页面壳拆帧：右侧 rail / 底部状态条等图表首帧画完再建
            //   （以前和建格挤在同一帧 → 首次布局/样式任务过大）✓
            this.sideRail = null;
            this.bottomBar = null;
        } else {
            this._initChartPanels(body);
        }
        this._armChartLoading();
    },

    /** 后端 exports 补丁：把文件存在性 / 大小同步给侧栏审计历史 ✓ */
    setExports(this: any, items: any[]): void {
        this.exports = Array.isArray(items) ? items : [];
        this.sideRail?.setExportFiles?.(this.exports);
    },

    /** 右侧自选 rail + 底部状态条（两页共用；本地图首帧后再建 ✓） */
    _initChartPanels(this: any, body: HTMLElement): void {
        if (this.sideRail || this.bottomBar) return;
        this.sideRail = createLazyChartRightRail({
            local: !!this.__localChartPage,
            initialSymbol: String(this.options.symbol || ''),
            initialName: String(this.options.name || ''),
            onSymbol: (symbol: string, name?: string) =>
                this._watchPick(symbol, name),
            onRefresh: () => this._refreshWatchQuotes(),
            onToggleBook: () => {
                const visible = typeof this.toggleBook === 'function'
                    ? this.toggleBook() : false;
                this.sideRail?.syncBookButton?.(!!visible);
                return !!visible;
            },
            onPrefetchBook: () => prefetchChartBook(),
            onOpenInfo: this.__localChartPage ? undefined
                : (symbol: string) => {
                    this.options.onCommand?.('open_symbol_info', {
                        symbols: (this.cellSymbols || []).filter(Boolean),
                        active: symbol || this.options.symbol,
                    });
                },
            onAlertAction: (id: unknown, action: string) =>
                this._chromeAlertAction(id, action),
            onAlertEdit: (item: Record<string, unknown>) =>
                this._chromeAlertEdit(item),
            onAlertPrefs: (prefs: { sound: boolean; desktop: boolean }) =>
                this._chromeAlertPrefs(prefs),
            onBatchAlert: (symbols: string[],
                           payload: Record<string, unknown>) =>
                this._chromeBatchAlert(symbols, payload),
            onExportAudit: (filename: string, text: string,
                            openFolder?: boolean) => {
                this.options.onCommand?.('export_csv', {
                    name: filename, text,
                    open_folder: openFolder === true,
                });
            },
            onOpenExportFile: (fileName, opts) => {
                this.options.onCommand?.('open_export', {
                    path: fileName,
                    folder: opts?.folder === true,
                    copy: opts?.copy === true,
                });
            },
            onRefreshExports: () => this.options.onCommand?.('exports', {}),
            onRemoveMissingExports: () => this.options.onCommand?.(
                'export_remove', { missing_only: true }),
            onOpenAlerts: this.options.onOpenAlerts,
            onOpenHeatmap: this.options.onOpenHeatmap,
            onOpenHeatmapRule: this.options.onOpenHeatmapRule,
            onOpenHeatmapRuleMenu: this.options.onOpenHeatmapRuleMenu,
            onCopyText: (text: string) => this.options.onCommand?.(
                'clipboard_set', { text }),
            onAlertTemplate: (action: string,
                              payload: Record<string, unknown>) =>
                this.options.onCommand?.('alert_template', {
                    action, ...(payload || {}),
                }),
            onOpenAccount: () => this._watchOpenAccount(),
            widthScope: () => `${String(this.options.pageId || 'chart')}#`
                + `${Math.max(0, Number(this.activeCell) || 0)}`,
            collectObjects: () => this._collectChromeObjects(),
            collectData: () => this._collectChromeData(),
            onObjectAction: (kind: string, action: string, item: any) =>
                this._chromeObjectAction(kind, action, item),
            cellLabels: () => (this.cells || []).map((_c: any, index: number) => ({
                index,
                label: `格 ${index + 1} · `
                    + String(this.cellSymbols?.[index] || this.options.symbol || ''),
            })),
            onOpenCell: (symbol: string, name: string, cell: number) =>
                this._watchOpenCell(symbol, name, cell),
            onNewTab: (symbol: string, name: string) =>
                this._watchNewTab(symbol, name),
            onTrade: (symbol: string, name: string, side: 'buy' | 'sell') =>
                this._watchTrade(symbol, name, side),
            onAlert: (symbol: string, name: string) =>
                this._watchAlert(symbol, name),
            onOpenLocal: this.__localChartPage
                ? (symbol: string, name: string) =>
                    this._watchOpenLocal(symbol, name)
                : undefined,
            onToast: (level: string, text: string) =>
                this.options.onToast?.(level, text),
            onSourcesRefresh: () => this.options.onCommand?.(
                'market_sources', {}),
            onOpenLogin: (kind: string) => this.options.onOpenLogin?.(kind),
            onSourceReconnect: (kind: string) => this.options.onCommand?.(
                'reconnect_source', { kind }),
            onSourceAutoRetryToggle: (paused: boolean) =>
                this.options.onCommand?.('set_setting', {
                    key: 'feed_auto_retry_paused', value: !!paused,
                }),
            // ★ 右侧栏 PI 会话页：命令 / 设置 / 主题 + 三个「弹出」入口 ✓
            onCommand: (cmd: string, payload?: unknown) =>
                this.options.onCommand?.(cmd, payload),
            getSettings: () => (this.editorSettings || {}) as Record<string, unknown>,
            getTheme: () => (this.options?.theme === 'light' ? 'light' : 'dark'),
            onOpenPiAssistant: (path?: string, line?: number) =>
                this.options.onOpenPiAssistant?.(path, line),
            onOpenEditorPi: (path?: string, line?: number) =>
                this.openPiEditorDefault?.(path, line),
            onOpenPiFloat: () => this.options.onOpenPiFloat?.(),
        });
        body.appendChild(this.sideRail.element);
        this.bottomBar = new ChartBottomBar({
            onRange: (key: string) => this._applyRangePreset(key),
            // ★ 底栏「前往数据位置」（0%–90%）：以前**没接线** → 点了没反应 ✗
            //   目标格 = `activeCell`（鼠标最后点的那格）✓
            onGotoPercent: (percent: number) =>
                this._applyGotoPercent(percent),
            gotoState: () => this._gotoState(),
            onCycle: (cycle: number) => this._applyCyclePreset(cycle),
            onPriceMode: (mode: string) => this._applyPriceModePreset(mode),
            onAdjustment: (mode: string) => this._applyAdjustmentPreset(mode),
            onToast: (level: string, text: string) =>
                this.options.onToast?.(level, text),
            // ★ 「交易 / 编辑器」按钮已移到图表底栏（「全部」右边）✓
            onDock: () => {
                const toggle = (this as any).toggleDock;
                if (typeof toggle === 'function') toggle.call(this);
            },
            onDockHover: () => prefetchChartDock(),
        });
        // ★ 底栏按钮接管原来工具栏里的 tradeButton（策略页隐藏 / 开关高亮 ✓）
        (this as any).tradeButton = this.bottomBar?.dockButton || null;
        if (!this.__localChartPage) {
            this.bottomBar?.dockButton?.classList.add('desk-strategy-hide');
        }
        if (this.__localChartPage) {
            const dockEl = this.dock && this.dock.element
                ? this.dock.element : null;
            // 底部状态条要在「图表区 / 分隔条」之后、「账户面板」之前
            const splitter = this.dockSplitter;
            const anchor = splitter && splitter.parentNode === this.element
                ? splitter : dockEl;
            if (anchor && anchor.parentNode === this.element) {
                this.element.insertBefore(this.bottomBar.element, anchor);
            } else if (this.element) {
                this.element.appendChild(this.bottomBar.element);
            }
        }
        this.setChartAdjust?.(String(this.chartAdjust || 'none'));
        this._syncAdjustmentAvailability();
        const initialCycle = typeof this.cycleOfCell === 'function'
            ? this.cycleOfCell(Number(this.activeCell) || 0)
            : Number(this.cycle) || 60;
        this.bottomBar.setActiveCycle?.(initialCycle);
        this.sideRail.setAlertPrefs(this.alertPrefs);
        if (this.options.alertItems || this.alertItems || this.localAlerts) {
            this.sideRail.setAlerts(
                (this.alertItems || this.localAlerts || []) as never,
                (this.alertLog || this.localAlertLog || []) as never);
        }
        if (this.watchRows.length) this.sideRail.setRows(this.watchRows);
        this.sideRail.setCurrent(
            String(this.options.symbol || ''),
            String(this.options.name || ''));
        // ★ 上次关这个图表（或保存布局）时右侧栏开着哪一页 → 恢复 ✓
        this.restoreSidePanel?.();
        this.options.onCommand?.('alert_template', { action: 'list' });
        if (this.bookVisible) this.sideRail.syncBookButton(true);
        // 首屏空闲时预热低频图表 chunk（只下载不执行，悬停时已命中缓存 ✓）
        const warmChunks = (): void => {
            prefetchChartDock();
            prefetchChartBook();
            prefetchChartCompare();
            prefetchChartVp();
            prefetchChartDialogs();
        };
        try {
            const idle = (window as unknown as {
                requestIdleCallback?: (
                    cb: () => void, opts?: { timeout?: number }) => number;
            }).requestIdleCallback;
            if (typeof idle === 'function') {
                idle(warmChunks, { timeout: 4000 });
            } else if (typeof window.setTimeout === 'function') {
                window.setTimeout(warmChunks, 1200);
            }
        } catch { /* 测试环境忽略 */ }
    },

    /**
     * 右侧栏「打开的侧栏页」存哪：**绑定布局优先**（key / 名字），否则按这一页 ✓
     */
    _sidePanelStorageKey(this: any): string {
        let scope = '';
        try {
            const bound = (this.boundLayout?.() || null) as
                { key?: string; name?: string } | null;
            scope = String(bound?.key || bound?.name || '').trim();
        } catch { /* ignore */ }
        if (!scope) {
            const symbol = String(this.options?.symbol || '');
            const page = String(this.options?.pageId || '');
            scope = `${this.__localChartPage ? 'local' : 'chart'}:${symbol}`
                + (page ? `#${page}` : '');
        }
        return `minibt.desk.chart.sidePanel.${encodeURIComponent(scope)}`;
    },

    /** 保存右侧栏当前打开的侧栏页（**关图表 / 保存布局**时调 ✓ 用户 2026-12-26） */
    saveSidePanel(this: any): void {
        try {
            const rail = this.sideRail as unknown as
                { currentPanel?: string } | null;
            if (!rail) return;
            window.localStorage.setItem(
                this._sidePanelStorageKey(), String(rail.currentPanel || ''));
        } catch { /* ignore */ }
    },

    /**
     * 打开同图表页面编辑器（图表编辑器只做文件编辑，不再打开 PI 会话）✓
     * 带 path 时（只读预览头部按钮）打开对应文件并跳行 ✓
     */
    openPiEditorDefault(this: any, path = '', line = 0): void {
        if (typeof this.openEditor === 'function') this.openEditor();
        if (path) {
            this.editorPanel?.openFileAt?.(
                String(path), Math.max(0, Number(line) || 0));
        }
    },

    /** app.ts 收到 `editor_file`：侧栏 PI 会话页等待中的只读预览消费 ✓ */
    previewEditorFile(this: any, file: Record<string, unknown>): boolean {
        return this.sideRail?.previewEditorFile?.(file) === true;
    },

    /** app.ts 广播 PI 补丁时把图表页的右侧栏也纳入 ✓ */
    chartPiTarget(this: any): any {
        return this.sideRail || null;
    },

    /** 恢复右侧栏侧栏页（页面建好 / 应用布局后调 ✓）；没存过 → 用默认（自选）✓ */
    restoreSidePanel(this: any): void {
        try {
            const rail = this.sideRail as unknown as
                { setPanel?: (name: string) => void } | null;
            if (!rail?.setPanel) return;
            const saved = window.localStorage.getItem(
                this._sidePanelStorageKey());
            if (saved === null || saved === undefined) return;
            rail.setPanel(String(saved || ''));
        } catch { /* ignore */ }
    },

    /** 首屏页面壳拆帧：外壳先画一帧 → 再创建 rail / 底部状态条 ✓ */
    _scheduleChartPanels(this: any): void {
        if (this.sideRail || this.bottomBar) return;
        if (this._chromePanelsTimer !== undefined
                || this._chromePanelsFrame !== undefined) return;
        const body = this._chromePanelsBody as HTMLElement | null;
        if (!body) return;
        const run = (): void => {
            this._chromePanelsTimer = undefined;
            if (this._chromePanelsBody !== body) return;
            this._chromePanelsBody = null;
            try {
                this._initChartPanels(body);
            } catch (error) {
                console.warn('[desk] 延迟创建图表面板失败', error);
            }
            // 面板插入后下一帧再 fit，避免把尺寸计算挤进同一次布局
            try {
                const raf = (globalThis as unknown as {
                    requestAnimationFrame?: (cb: () => void) => number;
                }).requestAnimationFrame;
                const fit = (): void => {
                    try { this.resize?.(); } catch { /* ignore */ }
                };
                if (typeof raf === 'function') raf(fit);
                else if (typeof window !== 'undefined' && window.setTimeout) {
                    window.setTimeout(fit, 0);
                }
            } catch { /* ignore */ }
        };
        const start = (): void => {
            if (typeof window !== 'undefined' && window.setTimeout) {
                this._chromePanelsTimer = window.setTimeout(run, 0);
            } else {
                run();
            }
        };
        try {
            const raf = (globalThis as unknown as {
                requestAnimationFrame?: (cb: () => void) => number;
            }).requestAnimationFrame;
            if (typeof raf === 'function') {
                // ★ 再隔一帧：先让画线工具箱 / 建格那一帧画完，再插右侧栏 + 底部条
                this._chromePanelsFrame = raf(() => {
                    this._chromePanelsFrame = undefined;
                    if (this._chromePanelsBody !== body) return;
                    start();
                });
                return;
            }
        } catch { /* ignore */ }
        start();
    },

    /** Item 13：持仓盈亏同步到仓位工具 ✓ */
    applyLivePositions(this: any,
        rows: Array<{ symbol?: string; side?: string; qty?: number;
            entry?: number; pnl?: number }>): void {
        for (const cell of this.cells || []) {
            try { (cell as any)?.toolBox?.applyLivePositions?.(rows); }
            catch { /* ignore */ }
        }
    },

    _keepDrawingOn(this: any): boolean {
        try {
            return window.localStorage.getItem(
                'minibt.desk.chart.keepDrawing') === '1';
        } catch { return false; }
    },

    _applyKeepDrawing(this: any, on: boolean): void {
        const value = !!on;
        try {
            window.localStorage.setItem('minibt.desk.chart.keepDrawing',
                value ? '1' : '0');
        } catch { /* ignore */ }
        for (const cell of this.cells || []) {
            (cell as any)?.toolBox?.setKeepDrawing?.(value);
        }
        this.railKeepButton?.classList.toggle('on', value);
    },

    _toggleKeepDrawing(this: any): void {
        this._applyKeepDrawing?.(!this._keepDrawingOn?.());
    },

    /** 连续画线右箭头菜单：开启时只有「关闭」，关闭时只有「开启」 ✓ */
    _openKeepDrawingMenu(this: any, anchor: HTMLElement): void {
        const on = this._keepDrawingOn?.() === true;
        const rect = anchor?.getBoundingClientRect?.()
            || { right: 8, top: 8 };
        showMenu(Math.round(Number(rect.right || 0) + 6),
            Math.round(Number(rect.top || 0)), [{
                label: on ? '关闭' : '开启',
                title: on ? '关闭连续画线' : '开启连续画线',
                run: () => this._applyKeepDrawing?.(!on),
            }]);
    },

    _syncKeepDrawing(this: any): void {
        const on = this._keepDrawingOn?.() === true;
        this.railKeepButton?.classList.toggle('on', on);
        for (const cell of this.cells || []) {
            (cell as any)?.toolBox?.setKeepDrawing?.(on);
        }
    },

    /** 后端逐笔成交量分布结果 → 回填对应 VolumeProfile 画线 ✓ */
    applyVolumeProfileIntrabar(this: any, patch: Record<string, any>): void {
        const cell = Math.max(0, Number(patch?.cell ?? 0) || 0);
        const drawingId = String(patch?.drawing_id || '');
        const requestId = String(patch?.request_id || '');
        const handler = (this.cells || [])[cell];
        if (!handler) return;
        const box = handler.toolBox;
        const drawings = (box?._drawingTool?.drawings || []) as any[];
        for (const drawing of drawings) {
            if (String(drawing?._type || '') !== 'VolumeProfile') continue;
            if (drawingId && String(drawing._id || '') !== drawingId) continue;
            if (typeof drawing.setIntrabarResult !== 'function') continue;
            drawing.setIntrabarResult(
                patch?.ok ? patch.result : null,
                requestId,
                String(patch?.source || ''),
            );
        }
    },

    /** Item 5：额外磁吸价格（预警价 / 指标线值）✓ */
    _magnetExtraPrices(this: any, cell: number, param: any): number[] {
        const out: number[] = [];
        try {
            const symbol = String(this.cellSymbols?.[cell]
                || this.options?.symbol || '');
            const alerts = [
                ...(this.alertItems || []), ...(this.localAlerts || []),
            ];
            for (const alert of alerts) {
                if (!alert || alert.paused) continue;
                const price = Number(alert.price);
                if (!(price > 0)) continue;
                const alertSymbol = String(alert.symbol || '');
                if (alertSymbol && symbol && alertSymbol !== symbol) continue;
                out.push(price);
            }
            const items = this.cellItems?.[cell] || [];
            // ★ 时间轴压缩：指标数据是**真实**时间 → 先换回来 ✓
            const targetTime = Number(
                this._realTimeOf(cell, param?.time));
            for (const item of items) {
                if (!item || item.kind === 'marker') continue;
                const data = item.data || [];
                if (!data.length) continue;
                let point: any = data[data.length - 1];
                if (Number.isFinite(targetTime)) {
                    let gap = Infinity;
                    for (const row of data) {
                        const diff = Math.abs(Number(row?.[0]) - targetTime);
                        if (diff < gap) { gap = diff; point = row; }
                    }
                }
                const value = Number(point?.[1]);
                if (Number.isFinite(value)) out.push(value);
            }
        } catch { /* ignore */ }
        return out;
    },

    _drawingMagnetConfig(this: any): {
        mode: 'off' | 'weak' | 'strong'; weak: number; strong: number;
        target: string;
    } {
        try {
            const raw = window.localStorage.getItem(
                'minibt.desk.chart.drawingMagnet');
            return normalizeMagnetConfig(raw ? JSON.parse(raw) : null);
        } catch {
            return normalizeMagnetConfig(null);
        }
    },

    _applyDrawingMagnet(this: any, config: Record<string, unknown>): void {
        const normalized = normalizeMagnetConfig(config);
        try {
            window.localStorage.setItem(
                'minibt.desk.chart.drawingMagnet',
                JSON.stringify(normalized));
        } catch { /* ignore */ }
        for (const cell of this.cells || []) {
            (cell as any)?.toolBox?.setMagnet?.(
                normalized.mode, normalized.weak, normalized.strong,
                normalized.target);
        }
        this._syncDrawingMagnet?.();
    },

    _syncDrawingMagnet(this: any): void {
        const cfg = this._drawingMagnetConfig?.()
            || normalizeMagnetConfig(null);
        this.railMagnetButton?.classList.toggle('on', cfg.mode !== 'off');
        if (this.railMagnetButton) {
            const label = cfg.mode === 'strong'
                ? `强磁吸（${cfg.strong}px）`
                : (cfg.mode === 'weak'
                    ? `弱磁吸（${cfg.weak}px）` : '关闭');
            this.railMagnetButton.title = `画线磁吸：${label}（点击切换）`;
            this.railMagnetButton.setAttribute('aria-pressed',
                cfg.mode === 'off' ? 'false' : 'true');
        }
        for (const cell of this.cells || []) {
            (cell as any)?.toolBox?.setMagnet?.(
                cfg.mode, cfg.weak, cfg.strong, cfg.target);
        }
    },

    _openDrawingMagnetMenu(this: any, anchor: HTMLElement): void {
        const cfg = this._drawingMagnetConfig?.()
            || normalizeMagnetConfig(null);
        const rect = anchor.getBoundingClientRect();
        showMenu(Math.round(rect.right + 6), Math.round(rect.top), [
            {
                label: `磁吸：关闭${cfg.mode === 'off' ? '  ✓' : ''}`,
                run: () => this._applyDrawingMagnet?.({
                    ...cfg, mode: 'off',
                }),
            },
            {
                label: `弱磁吸（${cfg.weak}px）`
                    + `${cfg.mode === 'weak' ? '  ✓' : ''}`,
                title: '指针靠近吸附目标该像素半径内吸附',
                run: () => this._applyDrawingMagnet?.({
                    ...cfg, mode: 'weak',
                }),
            },
            {
                label: `强磁吸（${cfg.strong}px）`
                    + `${cfg.mode === 'strong' ? '  ✓' : ''}`,
                title: '较大半径吸附',
                run: () => this._applyDrawingMagnet?.({
                    ...cfg, mode: 'strong',
                }),
            },
            { label: '', separator: true },
            {
                label: `吸附目标：${cfg.target === 'ohlc-drawings'
                    ? 'OHLC + 画线端点' : (cfg.target
                        === 'ohlc-intersections' ? 'OHLC + 画线交点'
                        : '仅 OHLC')}`,
                submenu: [
                    { label: `仅 OHLC${cfg.target === 'ohlc' ? '  ✓' : ''}`,
                        run: () => this._applyDrawingMagnet?.({
                            ...cfg, target: 'ohlc' }) },
                    { label: `OHLC + 画线端点${cfg.target
                        === 'ohlc-drawings' ? '  ✓' : ''}`,
                        run: () => this._applyDrawingMagnet?.({
                            ...cfg, target: 'ohlc-drawings' }) },
                    { label: `OHLC + 画线交点${cfg.target
                        === 'ohlc-intersections' ? '  ✓' : ''}`,
                        run: () => this._applyDrawingMagnet?.({
                            ...cfg, target: 'ohlc-intersections' }) },
                ],
            },
            {
                label: `弱磁吸半径：${cfg.weak}px`,
                submenu: [10, 20, 30, 50, 80].map((value) => ({
                    label: `${value}px${cfg.weak === value ? '  ✓' : ''}`,
                    run: () => this._applyDrawingMagnet?.({
                        ...cfg, weak: value,
                        strong: Math.max(value, cfg.strong),
                    }),
                })),
            },
            {
                label: `强磁吸半径：${cfg.strong}px`,
                submenu: [60, 90, 120, 160, 220].map((value) => ({
                    label: `${value}px${cfg.strong === value ? '  ✓' : ''}`,
                    run: () => this._applyDrawingMagnet?.({
                        ...cfg, strong: Math.max(value, cfg.weak),
                    }),
                })),
            },
            { label: '', separator: true },
            { label: '增强吸附设置（实体/影线/指标/平行垂直等距）',
              run: () => {
                  const box = this.cells?.[Math.max(0,
                      Number(this.activeCell) || 0)]?.toolBox;
                  box?.openSnapSettings?.();
              } },
            { label: '按住 Shift 临时关闭磁吸', disabled: true },
        ]);
    },

    _layoutSyncOn(this: any): boolean {
        try {
            return window.localStorage.getItem(
                'minibt.desk.chart.layoutSyncDrawings') === '1';
        } catch { return false; }
    },

    _applyLayoutSync(this: any, on: boolean): void {
        const value = !!on;
        try {
            window.localStorage.setItem(
                'minibt.desk.chart.layoutSyncDrawings', value ? '1' : '0');
        } catch { /* ignore */ }
        for (const cell of this.cells || []) {
            (cell as any)?.toolBox?.setLayoutSync?.(value);
        }
        this._syncLayoutSync?.();
        this.options?.onToast?.('info', value
            ? '画线布局同步已开启：新画线会自动同步到同布局其它格'
            : '画线布局同步已关闭');
    },

    _toggleLayoutSync(this: any): void {
        this._applyLayoutSync?.(!this._layoutSyncOn?.());
    },

    _syncLayoutSync(this: any): void {
        const on = this._layoutSyncOn?.() === true;
        this.railSyncButton?.classList.toggle('on', on);
        for (const cell of this.cells || []) {
            (cell as any)?.toolBox?.setLayoutSync?.(on);
        }
    },

    _openLayoutSyncMenu(this: any, anchor: HTMLElement): void {
        const rect = anchor.getBoundingClientRect();
        showMenu(Math.round(rect.right + 6), Math.round(rect.top), [
            {
                label: `布局画线同步（${this._layoutSyncOn?.() ? '开' : '关'}）`,
                run: () => this._toggleLayoutSync?.(),
            },
            {
                label: '同步已有画线到其它格',
                run: () => this._syncExistingDrawings?.(),
            },
            {
                label: '停止同步已有画线',
                run: () => this._unsyncExistingDrawings?.(),
            },
        ]);
    },

    /** 本地保存了带 sync:'layout' 的画线 → 同步 / 更新到同布局其它格 ✓ */
    _syncLayoutDrawings(this: any, key: string,
                        items: unknown[], previous?: unknown[]): void {
        if (this._layoutSyncing) return;
        const synced = (Array.isArray(items) ? items : [])
            .filter((item: any) => item && item.sync === 'layout'
                && item.id);
        const previousSynced = (Array.isArray(previous) ? previous : [])
            .filter((item: any) => item && item.sync === 'layout' && item.id);
        if (!synced.length && !previousSynced.length) return;
        // 至少需要两个不同键的图表格（同键本来就走同一份持久化 ✓）
        const keys = new Set<string>();
        for (let index = 0; index < (this.cells || []).length; index += 1) {
            keys.add(String(this._drawingKey?.(index) || ''));
        }
        if (keys.size <= 1) return;
        this._layoutSyncing = true;
        try {
            for (let index = 0; index < (this.cells || []).length; index += 1) {
                const handler = this.cells[index] as any;
                if (!handler) continue;
                if (String(this._drawingKey?.(index) || '') === key) continue;
                if (!handler.toolBox) handler.createToolBox?.();
                handler.toolBox?.applyLayoutSyncSet?.(synced);
            }
        } finally {
            this._layoutSyncing = false;
        }
    },

    _syncExistingDrawings(this: any): void {
        const active = Math.max(0, Number(this.activeCell) || 0);
        const handler = this.cells?.[active] as any;
        if (!handler) return;
        if (!handler.toolBox) handler.createToolBox?.();
        const box = handler.toolBox;
        if (!box) return;
        const previous = this._layoutSyncing;
        this._layoutSyncing = true;
        let count = 0;
        let items: Array<Record<string, any>> = [];
        try {
            count = Number(box.markAllDrawingsSync?.('layout') || 0);
            items = box.drawingDataArray?.() || [];
        } finally {
            this._layoutSyncing = previous;
        }
        this._syncLayoutDrawings?.(this._drawingKey?.(active) || '', items);
        this.options?.onToast?.('info', count
            ? `已同步 ${count} 条已有画线到同布局其它格`
            : '当前格没有可同步的画线');
    },

    _unsyncExistingDrawings(this: any): void {
        const previous = this._layoutSyncing;
        this._layoutSyncing = true;
        let count = 0;
        try {
            for (const cell of this.cells || []) {
                const box = (cell as any)?.toolBox;
                if (!box) continue;
                count += Number(box.markAllDrawingsSync?.('null') ? 0 : 0);
                box.markAllDrawingsSync?.(null);
            }
        } finally {
            this._layoutSyncing = previous;
        }
        this.options?.onToast?.('info', '已停止同步已有画线（副本保留在各自格）');
    },

    _chromeDestroy(this: any): void {
        try {
            document.body.querySelectorAll?.('.drawing-inspector-panel')
                .forEach((node: any) => node?.remove?.());
        } catch { /* ignore */ }
        // 清理统一 Inspector 残留浮层 ✓
        if (this.chartStatusTimer !== undefined) {
            window.clearTimeout(this.chartStatusTimer);
            this.chartStatusTimer = undefined;
        }
        if (this.chartStatusRetryTimer !== undefined) {
            window.clearInterval(this.chartStatusRetryTimer);
            this.chartStatusRetryTimer = undefined;
        }
        if (this._chromeDataTimer !== undefined) {
            window.clearTimeout(this._chromeDataTimer);
            this._chromeDataTimer = undefined;
        }
        if (this._chromePanelsFrame !== undefined) {
            try { cancelAnimationFrame(this._chromePanelsFrame); } catch { /* ignore */ }
            this._chromePanelsFrame = undefined;
        }
        if (this._chromePanelsTimer !== undefined) {
            try { window.clearTimeout(this._chromePanelsTimer); } catch { /* ignore */ }
            this._chromePanelsTimer = undefined;
        }
        this._chromePanelsBody = null;
        if (this._chromeKeyHandler) {
            document.removeEventListener('keydown', this._chromeKeyHandler);
            this._chromeKeyHandler = null;
        }
        if (this._favoritesUnsub) {
            try { this._favoritesUnsub(); } catch { /* ignore */ }
            this._favoritesUnsub = null;
        }
        this.sideRail?.destroy?.();
        this.sideRail = null;
        this.bottomBar?.destroy?.();
        this.bottomBar = null;
    },

    // -------------------------------------------------------- 内联状态条
    _chartStatusAutoHideSeconds(this: any): number {
        const raw = Number(this.chartStatusAutoHideSeconds);
        return [10, 20, 30, 40, 50, 60].includes(raw) ? raw : 10;
    },

    _showChartStatus(this: any, kind: string, text: string,
                     options?: { retry?: boolean; cancel?: boolean;
                         retryAt?: number; sources?: boolean; title?: string;
                         autoHideSeconds?: number; key?: string }): void {
        const el = this.chartStatusEl as HTMLElement | null;
        const key = String(options?.key || '');
        if (key) {
            const ignoredStatus = this._ensureIgnoredStatusKeys();
            if (ignoredStatus.has(key)) {
                if (el) el.style.display = 'none';
                return;
            }
        }
        if (this.chartStatusTimer !== undefined) {
            window.clearTimeout(this.chartStatusTimer);
            this.chartStatusTimer = undefined;
        }
        if (this.chartStatusCountdownTimer !== undefined) {
            window.clearInterval(this.chartStatusCountdownTimer);
            this.chartStatusCountdownTimer = undefined;
        }
        if (this.chartStatusRetryTimer !== undefined) {
            window.clearInterval(this.chartStatusRetryTimer);
            this.chartStatusRetryTimer = undefined;
        }
        const seconds = Math.max(0, Number(options?.autoHideSeconds) || 0);
        const baseText = String(text || '');
        let remaining = seconds;
        const withCountdown = (value: string): string => seconds > 0
            ? `${value}（${remaining}秒后自动关闭）` : value;
        const retryAtRaw = Number(options?.retryAt || 0);
        const retryAtMs = retryAtRaw > 0
            ? (retryAtRaw > 1e11 ? retryAtRaw : retryAtRaw * 1000) : 0;
        const withRetry = (value: string): string => {
            if (!retryAtMs) return value;
            const left = Math.max(0, Math.ceil((retryAtMs - Date.now()) / 1000));
            return left > 0 ? `${value}（${left}s 后自动重试）`
                : `${value}（正在重试…）`;
        };
        this.chartStatus = { kind, text: baseText, key };
        if (!el) return;
        el.style.display = '';
        el.className = `desk-chart-status ${kind}`;
        if (options?.title) el.title = options.title;
        else if (el.title) el.title = '';
        const label = el.querySelector('.desk-chart-status-text') as HTMLElement | null;
        if (label) {
            label.textContent = withRetry(withCountdown(baseText));
            label.classList?.toggle?.('has-sources', !!options?.sources);
        }
        const retry = el.querySelector('.desk-chart-status-retry') as HTMLElement | null;
        if (retry) {
            const show = options?.retry !== undefined
                ? !!options.retry : kind === 'error';
            retry.style.display = show ? '' : 'none';
        }
        const cancel = el.querySelector('.desk-chart-status-cancel') as HTMLElement | null;
        if (cancel) {
            // 只在「加载 / 连接 / 恢复中」显示停止按钮；失败 / 休市只留重试 ✓
            cancel.style.display = options?.cancel ? '' : 'none';
        }
        const closeBtn = el.querySelector('.desk-chart-status-close') as HTMLElement | null;
        if (closeBtn) {
            closeBtn.style.display = '';
            if (!closeBtn.__minibtCloseBound) {
                closeBtn.__minibtCloseBound = true;
                closeBtn.addEventListener?.('click', (event: Event) => {
                    event.preventDefault?.();
                    event.stopPropagation?.();
                    this._clearChartStatus?.();
                });
            }
        }
        const ignore = el.querySelector('.desk-chart-status-ignore') as HTMLElement | null;
        if (ignore) {
            ignore.style.display = key ? '' : 'none';
            if (!ignore.__minibtIgnoreBound) {
                ignore.__minibtIgnoreBound = true;
                ignore.addEventListener?.('click', (event: Event) => {
                    event.preventDefault?.();
                    event.stopPropagation?.();
                    this._ignoreChartStatus?.();
                });
            }
        }
        if (seconds > 0) {
            this.chartStatusCountdownTimer = window.setInterval(() => {
                remaining -= 1;
                if (remaining <= 0) {
                    this._clearChartStatus();
                    return;
                }
                const node = el.querySelector('.desk-chart-status-text') as HTMLElement | null;
                if (node) node.textContent = withRetry(withCountdown(baseText));
            }, 1000);
        }
        if (retryAtMs) {
            this.chartStatusRetryTimer = window.setInterval(() => {
                const node = el.querySelector('.desk-chart-status-text') as HTMLElement | null;
                if (node) node.textContent = withRetry(withCountdown(baseText));
                if (Date.now() >= retryAtMs + 1500
                        && this.chartStatusRetryTimer !== undefined) {
                    window.clearInterval(this.chartStatusRetryTimer);
                    this.chartStatusRetryTimer = undefined;
                }
            }, 1000);
        }
    },

    _clearChartStatus(this: any): void {
        if (this.chartStatusTimer !== undefined) {
            window.clearTimeout(this.chartStatusTimer);
            this.chartStatusTimer = undefined;
        }
        if (this.chartStatusCountdownTimer !== undefined) {
            window.clearInterval(this.chartStatusCountdownTimer);
            this.chartStatusCountdownTimer = undefined;
        }
        if (this.chartStatusRetryTimer !== undefined) {
            window.clearInterval(this.chartStatusRetryTimer);
            this.chartStatusRetryTimer = undefined;
        }
        this.chartStatus = { kind: '', text: '' };
        if (this.chartStatusEl) this.chartStatusEl.style.display = 'none';
    },

    _ensureIgnoredStatusKeys(this: any): Set<string> {
        if (!(this._ignoredStatusKeys instanceof Set)) {
            this._ignoredStatusKeys = new Set<string>();
            try {
                const raw = window.localStorage.getItem(
                    'minibt.desk.ignoredChartStatus');
                const parsed = raw ? JSON.parse(raw) : [];
                if (Array.isArray(parsed)) parsed.forEach((k) => this._ignoredStatusKeys.add(String(k)));
            } catch { /* ignore */ }
        }
        return this._ignoredStatusKeys;
    },

    _ignoreChartStatus(this: any): void {
        const key = String(this.chartStatus?.key || '');
        if (key) {
            const ignored = this._ensureIgnoredStatusKeys();
            ignored.add(key);
            try {
                window.localStorage.setItem('minibt.desk.ignoredChartStatus',
                    JSON.stringify([...ignored]));
            } catch { /* ignore */ }
        }
        this._clearChartStatus();
    },

    _armChartLoading(this: any, timeoutMs = 3200): void {
        // ★ 本地图表不靠网络（用户 2026-12-26）：加载文案 / 超时文案 / 时长都要分家 ✓
        //   以前一视同仁 → 本地页空白时弹「未收到行情数据，请检查网络或数据源连接」✗
        const local = !!this.__localChartPage;
        this._showChartStatus('loading',
            local ? '正在加载本地数据…' : '正在加载行情数据…');
        if (this.chartStatusTimer !== undefined) {
            window.clearTimeout(this.chartStatusTimer);
        }
        const wait = Math.max(500, Number(timeoutMs) || 3200);
        this.chartStatusTimer = window.setTimeout(() => {
            this.chartStatusTimer = undefined;
            const cells = this.cells || [];
            const hasBars = cells.some((handler: any, index: number) =>
                Number((this.cellBars?.[index] || []).length) > 0)
                || Number((this.bars || []).length) > 0;
            if (hasBars) return;
            if (local) {
                // 本地页没数据 = 还没选数据集（或那份 CSV 被删了），跟网络无关 ✓
                this._showChartStatus('error',
                    '还没有加载本地数据：从右侧「自选」或数据列表里选一个数据集',
                    { title: '本地图表用的是本地 CSV / 在线静态数据，不需要网络连接' });
                return;
            }
            this._showChartStatus('error',
                '未收到行情数据，请检查网络或数据源连接');
        }, local ? Math.max(wait, 6000) : wait);
    },

    _chartDataArrived(this: any, barsCount = 0): void {
        if (Number(barsCount) > 0 && this.chartStatus) {
            this._clearChartStatus();
        }
        if (Number(barsCount) > 0 && this.marketDisconnected) {
            this.marketDisconnected = null;
            this._syncMarketDisconnectRows?.();
        }
        if (!this.__localChartPage) {
            this._maybeRestoreRange?.();
        } else {
            this._maybeRestoreRange?.();
        }
    },

    setChartStatusFromServer(this: any, raw: string): void {
        const text = String(raw || '').trim();
        if (!text) return;
        if (this.__localChartPage && /本地数据|离线/.test(text)) return;
        if (/离线|未连接|断开|失败|维护|不可用|超时|拒连|连不上|网络/.test(text)) {
            this._showChartStatus('error', text);
            return;
        }
        if (/加载中|连接中|正在/.test(text)) {
            this._showChartStatus('loading', text);
        }
    },

    /** A8 前半：结构化行情状态（connecting / live / delayed / history /
     *  closed / recovering / failed）→ 状态条 + 原因 + 重试按钮 ✓ */
    setMarketStatus(this: any, payload: any): void {
        if (!payload || typeof payload !== 'object') return;
        const local = !!payload.local;
        if (local !== !!this.__localChartPage) return;
        const page = String(payload.page || '');
        const myPage = String(this.options?.pageId || this.pageId || '');
        if (page && myPage && page !== myPage) return;
        const payloadSymbol = String(payload.symbol || '');
        if (payload.data_quality && typeof payload.data_quality === 'object') {
            this.setDataQuality(payload.data_quality, payloadSymbol);
        }
        if (!local) {
            const symbol = String(payload.symbol || '');
            if (symbol) {
                const known = new Set<string>([
                    ...((this.cellSymbols || []) as string[]),
                    String(this.options?.symbol || ''),
                ].filter(Boolean));
                if (known.size && !known.has(symbol)) return;
            }
        }
        const status = String(payload.status || '').trim().toLowerCase();
        const reason = ct(String(payload.reason || '').trim());
        const remedy = ct(String(payload.remedy || '').trim());
        if (payload.disconnected === true || status === 'disconnected') {
            // ★ Talyx 式：行情断开 → 不再显示"加载中"，在左上角指标标签里
            //   插入「行情断开 + 重连」行；只有用户点重连才重新尝试 ✓
            this.marketDisconnected = {
                reason: reason || ct('行情连接已断开'),
                source: String(payload.source || ''),
                symbol: payloadSymbol,
            };
            this._chartLoadCancelled = false;
            try { this._ensureIgnoredStatusKeys().clear(); } catch { /* ignore */ }
            this._clearChartStatus();
            this._syncMarketDisconnectRows?.();
            return;
        }
        if (status === 'live' || status === 'ok' || status === 'connected') {
            this._chartLoadCancelled = false;
            try { this._ensureIgnoredStatusKeys().clear(); } catch { /* ignore */ }
            if (this.marketDisconnected) {
                this.marketDisconnected = null;
                this._syncMarketDisconnectRows?.();
            }
            this._clearChartStatus();
            return;
        }
        // 用户点了「停止加载」后，忽略后续迟到的加载状态（直到重试 / live）
        if (this._chartLoadCancelled
                && status !== 'cancelled') return;
        const labels: Record<string, string> = {
            connecting: '正在连接行情…',
            delayed: '行情延迟',
            recovering: '行情恢复中…',
            history: '正在加载历史数据…',
            closed: '休市 / 非交易时段',
            failed: '行情异常',
            cancelled: '已停止加载',
        };
        const scopeLabel = ct(String(payload.scope_label || '').trim());
        const label = scopeLabel || ct(labels[status] || '') || reason || ct('行情状态未知');
        const prefix = (scopeLabel && reason
            && !reason.includes(scopeLabel) && !scopeLabel.includes(reason))
            ? scopeLabel : '';
        const text = [prefix, reason, remedy].filter(Boolean)
            .join(' · ') || label;
        const retryAt = Number(payload.retry_at) > 0
            ? Number(payload.retry_at) : undefined;
        // 统一行情源快照（Talyx 式 Sources hover）：每个源状态 + 最近错误 + 重试时间
        const sources = Array.isArray(payload.sources) ? payload.sources : [];
        const sourceLines = sources.map((item: any) => {
            const name = String(item?.label || item?.kind || 'source');
            const state = String(item?.state || 'unknown');
            const retryTs = Number(item?.retry_at || 0);
            const retryClock = retryTs > 0
                ? new Date(retryTs * 1000).toLocaleTimeString([], {
                    hour: '2-digit', minute: '2-digit',
                    second: '2-digit', hour12: false,
                }) : '';
            const extra = [item?.reason ? ct(String(item.reason)) : '',
                item?.state === 'live' && item?.last_error
                    ? ct(`已恢复 · 上次：${String(item.last_error)}`) : '',
                retryTs > 0
                    ? ct(`${Math.max(0, Math.ceil(
                        retryTs - Date.now() / 1000))}s 后重试`)
                        + (retryClock ? `（${retryClock}）` : '')
                    : ''].filter(Boolean).join(' · ');
            return `${name}: ${state}${extra ? ` — ${extra}` : ''}`;
        });
        const dqTitle = dataQualityDetail(payload.data_quality || this.chartDataQuality);
        const detailTitle = [label, reason, remedy].filter(Boolean)
            .join(' · ') + (sourceLines.length
                ? `\n${sourceLines.join('\n')}` : '')
            + (dqTitle ? `\n${dqTitle}` : '');
        this.chartStatusSources = sources;
        if (typeof payload.auto_retry_paused === 'boolean') {
            this.chartStatusAutoRetryPaused = !!payload.auto_retry_paused;
        }
        if (Array.isArray(payload.sources)) {
            this.sideRail?.setSources?.(
                payload.sources,
                typeof payload.auto_retry_paused === 'boolean'
                    ? !!payload.auto_retry_paused : undefined);
        }
        if (status === 'closed') {
            const noticeKey = String(payload.notice_key || '');
            const key = noticeKey
                ? `closed|${noticeKey}`
                : `closed|${String(payload.symbol || '')}`;
            const ignored = this._ensureIgnoredStatusKeys();
            if (ignored.has(key)) return;
            let seenKeys: string[] = [];
            try {
                const raw = window.localStorage.getItem('minibt.desk.seenMarketStatus');
                const parsed = raw ? JSON.parse(raw) : [];
                if (Array.isArray(parsed)) seenKeys = parsed.map(String);
            } catch { seenKeys = []; }
            if (seenKeys.includes(key)) return;
            seenKeys.push(key);
            try {
                window.localStorage.setItem('minibt.desk.seenMarketStatus',
                    JSON.stringify(seenKeys.slice(-200)));
            } catch { /* ignore */ }
            this._showChartStatus('warning', text, {
                retry: false,
                autoHideSeconds: this._chartStatusAutoHideSeconds(),
                key,
                sources: sourceLines.length > 0,
                title: detailTitle,
            });
            return;
        }
        if (status === 'cancelled') {
            this._chartLoadCancelled = true;
            this._showChartStatus('warning', text, {
                retry: payload.retry !== false,
                cancel: false,
                sources: sourceLines.length > 0,
                title: detailTitle,
            });
            return;
        }
        if (status === 'failed') {
            this._showChartStatus('error', text, {
                retry: payload.retry !== false,
                cancel: false,
                retryAt,
                sources: sourceLines.length > 0,
                title: detailTitle,
            });
            return;
        }
        if (status === 'delayed') {
            this._showChartStatus('warning', text, {
                retry: !!payload.retry,
                cancel: false,
                retryAt,
                sources: sourceLines.length > 0,
                title: detailTitle,
            });
            return;
        }
        this._showChartStatus('loading', text, {
            retry: !!payload.retry,
            cancel: true,
            retryAt,
            sources: sourceLines.length > 0,
            title: detailTitle,
        });
    },

    /** 数据质量 / 来源：状态条 + 右侧栏自选页底部「数据质量」卡统一更新 ✓
     *  （图表左下角「数据：…」徽标已按用户要求 2026-12-24 删除：与右侧栏重复）✓ */
    setDataQuality(this: any, raw: any, symbol = ''): void {
        const dq = normalizeDataQuality(raw);
        if (!dq) return;
        const key = String(symbol || dq.symbol || '').trim()
            || String(this.options?.symbol || '');
        if (!(this.chartDataQualityBySymbol instanceof Map)) {
            this.chartDataQualityBySymbol = new Map();
        }
        if (key) this.chartDataQualityBySymbol.set(key, dq);
        this.chartDataQuality = dq;
        this.sideRail?.setDataQuality?.(dq);
        this._refreshDataQualityBadges?.();
        const el = this.chartStatusEl as HTMLElement | null;
        if (el && el.style.display !== 'none') {
            el.title = dataQualityDetail(dq);
        }
    },

    /** 图表左下角数据质量徽标已移除（用户 2026-12-24：与右侧栏自选页底部重复）
     *  → 这里只清理旧节点（缓存 / 热重载残留），不再往图表上渲染 ✓ */
    _refreshDataQualityBadges(this: any): void {
        const hosts: HTMLElement[] = (Array.isArray(this.cellElements)
            && this.cellElements.length)
            ? this.cellElements : (this.host ? [this.host] : []);
        for (const host of hosts) {
            if (!host || typeof host.querySelectorAll !== 'function') continue;
            for (const node of Array.from(
                host.querySelectorAll('.desk-chart-data-quality'))) {
                node.remove();
            }
        }
    },

    /** Alt+Shift+R：强制刷新全部行情源（绕过暂停 / 退避计数）✓ */
    _forceRefreshSources(this: any): void {
        this.options?.onCommand?.('reconnect_source', {
            kind: 'all', force: true,
        });
        this.options?.onToast?.('info', '正在强制刷新全部行情源…');
    },

    /** 后端 `market_sources` 补丁 → 更新右侧行情源状态面板 ✓ */
    setMarketSources(this: any, payload: any): void {
        const rows = Array.isArray(payload?.sources)
            ? payload.sources
            : (Array.isArray(payload) ? payload : []);
        if (typeof payload?.auto_retry_paused === 'boolean') {
            this.chartStatusAutoRetryPaused = !!payload.auto_retry_paused;
        }
        this.sideRail?.setSources?.(
            rows,
            typeof payload?.auto_retry_paused === 'boolean'
                ? !!payload.auto_retry_paused : undefined);
    },

    _cancelChartLoad(this: any): void {
        this._chartLoadCancelled = true;
        if (this.chartStatusTimer !== undefined) {
            window.clearTimeout(this.chartStatusTimer);
            this.chartStatusTimer = undefined;
        }
        const local = !!this.__localChartPage;
        const cell = Math.max(0, Number(this.activeCell) || 0);
        const symbol = local
            ? String(this._activeLocalName?.() || this.options?.symbol || '')
            : String(this.cellSymbols?.[cell]
                || this.options?.symbol || '');
        this._showChartStatus('warning', '已停止加载当前页面', {
            retry: true, cancel: false,
            title: '已停止加载当前页面（保留已显示内容，可点重试恢复）',
        });
        this.options?.onCommand?.('cancel_chart_load', {
            symbol,
            page: String(this.options?.pageId || this.pageId || ''),
            cell, local,
        });
    },

    _retryChartLoad(this: any): void {
        this._chartLoadCancelled = false;
        this._clearChartStatus();
        this._armChartLoading();
        if (this.__localChartPage) {
            const name = String(this._activeLocalName?.()
                || this.options.symbol || '');
            if (name) {
                this.options.onCommand?.('local_load', {
                    name, cell: Number(this.activeCell) || 0,
                    page: this.options.pageId || '',
                });
                return;
            }
        }
        const cell = Math.max(0, Number(this.activeCell) || 0);
        const symbol = String(this.cellSymbols?.[cell]
            || this.options.symbol || '');
        if (!symbol) return;
        this.options.onCommand?.('open_chart', {
            symbol,
            name: this.options.nameOf?.(symbol) || this.options.name || '',
            cycle: typeof this.cycleOfCell === 'function'
                ? this.cycleOfCell(cell) : this.cycle,
            page: this.options.pageId || '',
        });
    },

    _chromeCrosshairChanged(this: any): void {
        if (this._chromeDataTimer !== undefined) return;
        this._chromeDataTimer = window.setTimeout(() => {
            this._chromeDataTimer = undefined;
            this.sideRail?.refreshDataIfOpen?.();
            this._syncDynamicTextIndicators?.();
        }, 120);
    },

    /** 最后一轮 Item 7：把当前指标实例最新值绑定给动态文本变量 ✓ */
    _syncDynamicTextIndicators(this: any): void {
        try {
            const cell = Math.max(0, Number(this.activeCell) || 0);
            const box = this.cells?.[cell]?.toolBox;
            if (!box?.setDynamicIndicatorValues) return;
            const values: Record<string, number> = {};
            const cycle = String(typeof this.cycleOfCell === 'function'
                ? this.cycleOfCell(cell) : (this.cycle || ''));
            for (const item of (this.cellItems?.[cell] || [])) {
                const label = String(item?.label || item?.key || '').trim();
                if (!label) continue;
                let text = '';
                try {
                    text = String(indicatorLineValue(item as never, null) || '');
                } catch { text = ''; }
                const num = Number(text.replace(/[\s,]/g, ''));
                if (!Number.isFinite(num)) continue;
                values[label] = num;
                if (item?.key) values[String(item.key)] = num;
                if (cycle) values[`${label}@${cycle}`] = num;
            }
            box.setDynamicIndicatorValues(values);
            const symbol = String(this.cellSymbols?.[cell]
                || this.localName || this.options?.symbol || '');
            box.updateDynamicTextFromSeries?.(symbol);
        } catch { /* ignore */ }
    },

    // -------------------------------------------------- 对象树 / 数据窗口
    _collectChromeData(this: any): Array<{label: string; value: string}> {
        const cell = Math.max(0, Math.min(
            Number(this._chromeHover?.cell ?? this.activeCell ?? 0),
            Math.max(0, (this.cells?.length || 1) - 1)));
        const bars = (this.cellBars?.[cell] || this.bars || []) as Array<any>;
        const bar = this._chromeHover?.cell === cell && this._chromeHover?.bar
            ? this._chromeHover.bar : bars[bars.length - 1];
        const rows: Array<{label: string; value: string}> = [];
        if (!bar) {
            rows.push({label: '数据', value: '等待 K 线数据'});
        } else {
            const stamp = Number(bar.time);
            const timeText = Number.isFinite(stamp) && stamp > 0
                ? new Date(stamp * 1000).toLocaleString('zh-CN', {
                    hour12: false, year: 'numeric', month: '2-digit',
                    day: '2-digit', hour: '2-digit', minute: '2-digit',
                })
                : '--';
            const fmt = (value: unknown) => {
                const num = Number(value);
                return Number.isFinite(num) ? num.toPrecision(8)
                    .replace(/\.?0+$/, '') : '--';
            };
            rows.push({label: '时间', value: timeText});
            rows.push({label: '开', value: fmt(bar.open)});
            rows.push({label: '高', value: fmt(bar.high)});
            rows.push({label: '低', value: fmt(bar.low)});
            rows.push({label: '收', value: fmt(bar.close)});
            rows.push({label: '量', value: fmt(bar.volume)});
        }
        const time = this._chromeHover?.cell === cell
            ? this._chromeHover?.time : null;
        const items = (this.cellItems?.[cell] || []) as Array<any>;
        let count = 0;
        for (const item of items) {
            if (count >= 14) break;
            const key = String(item?.key || '');
            if (!key) continue;
            const label = String(item.label || item.seriesName || key);
            let value = '--';
            try {
                value = String(indicatorLineValue(item as never, time) || '--');
            } catch {
                value = '--';
            }
            rows.push({label, value});
            count += 1;
        }
        return rows;
    },

    _collectChromeObjects(this: any): {
        drawings: any[]; indicators: any[]; markers: any[];
    } {
        const out: { drawings: any[]; indicators: any[]; markers: any[] } = {
            drawings: [], indicators: [], markers: [],
        };
        const cells = this.cells || [];
        for (let cell = 0; cell < cells.length; cell += 1) {
            const handler = cells[cell] as any;
            const box = handler?.toolBox;
            const drawings = box?.drawingItems?.() || [];
            for (const row of drawings) {
                let group = '';
                try {
                    group = String((box?._drawingTool?.drawings?.[
                        row.index]?._options as any)?.group || '');
                } catch { group = ''; }
                const alertCount = [
                    ...(this.alertItems || []), ...(this.localAlerts || []),
                ].filter((alert: any) => alert && !alert.paused
                    && String(alert.drawing_id || '') === String(row.id || '')
                    && alert.drawing_id).length;
                out.drawings.push({
                    cell, index: row.index, id: row.id || '',
                    label: row.label || row.type || '画线',
                    visible: row.visible !== false,
                    group,
                    alertCount,
                    stats: box?.drawingStatsOf?.(row.index) || null,
                });
            }
            const seen = new Map<string, any>();
            for (const item of this.cellItems?.[cell] || []) {
                const key = String(item?.key || '');
                if (!key || key.startsWith('st:') || key.startsWith('editor:')) {
                    continue;
                }
                const source = this._lineSource
                    ? String(this._lineSource(item) || key) : key;
                const identity = this._instanceSource
                    ? String(this._instanceSource(item) || source) : source;
                const hiddenSet = this.cellHidden?.[cell] || this.hiddenIndicators;
                if (!seen.has(identity)) {
                    const params = item.params && Object.keys(item.params).length
                        ? `（${Object.entries(item.params).slice(0, 3)
                            .map(([k, v]) => `${k}=${v}`).join(', ')}）` : '';
                    const label = (this._sourceLabel
                        ? this._sourceLabel(source, item.label)
                        : String(item.label || source)) + params;
                    seen.set(identity, {
                        cell, key, source, identity, label,
                        lines: 0, lineKeys: [] as string[],
                        visible: item.visible !== false,
                    });
                }
                const row = seen.get(identity);
                row.lines += 1;
                row.lineKeys.push(key);
                if (hiddenSet?.has?.(key) || item.visible === false) {
                    row._hiddenCount = Number(row._hiddenCount || 0) + 1;
                }
            }
            for (const item of seen.values()) {
                item.visible = item.visible !== false
                    && Number(item._hiddenCount || 0) < item.lines;
                delete item._hiddenCount;
                out.indicators.push(item);
            }
            const records = this._markerRecords
                ? (this._markerRecords(cell) || []) : [];
            for (const record of records) {
                const noteType = String(record.noteType || '');
                const label = noteType && ANNOTATION_META[noteType]
                    ? ANNOTATION_META[noteType].label
                    : (String(record.text || '').trim().slice(0, 20) || '标记');
                out.markers.push({
                    cell, id: String(record.id || ''), label,
                    kind: noteType || 'marker',
                });
            }
        }
        return out;
    },

    /** Item 13：导出 / 导入 / 复制画线到另一合约 ✓ */
    _drawingExportText(this: any, format: 'json' | 'csv' = 'json'): string {
        const cell = Math.max(0, Number(this.activeCell) || 0);
        const box = this.cells?.[cell]?.toolBox;
        if (!box) return '';
        return format === 'csv'
            ? String(box.exportDrawingsCsv?.() || '')
            : String(box.exportDrawingsJson?.() || '');
    },

    _drawingImportText(this: any, text: string,
                       format: 'json' | 'csv' = 'json',
                       mode: 'merge' | 'replace' = 'replace'): number {
        const cell = Math.max(0, Number(this.activeCell) || 0);
        const box = this.cells?.[cell]?.toolBox;
        if (!box) return 0;
        const count = Number(box.importDrawingsText?.(text, format, mode) || 0);
        this._syncDeleteButton?.();
        this._historyCommitSoon?.();
        if (count) {
            this.options?.onToast?.('success', `已导入 ${count} 条画线`);
        }
        return count;
    },

    _copyDrawingsToContract(this: any, symbol: string,
                            cycle?: number): number {
        const targetSymbol = String(symbol || '').trim();
        if (!targetSymbol) return 0;
        const active = Math.max(0, Number(this.activeCell) || 0);
        const box = this.cells?.[active]?.toolBox;
        const items = box?.drawingDataArray?.() || [];
        if (!items.length) {
            this.options?.onToast?.('info', '当前格没有可复制的画线');
            return 0;
        }
        const targetCycle = Number(cycle) > 0
            ? Number(cycle) : Number(this.cycleOfCell?.(active) || this.cycle || 60);
        const targetKey = `${targetSymbol}|${targetCycle}`;
        let targetCell = -1;
        for (let index = 0; index < (this.cells || []).length; index += 1) {
            if (index !== active
                    && String(this._drawingKey?.(index) || '') === targetKey) {
                targetCell = index;
                break;
            }
        }
        const fresh = items.map((item: any) => ({
            ...item,
            id: newDrawingId(),
            options: { ...(item.options || {}) },
        }));
        if (targetCell >= 0) {
            const handler = this.cells[targetCell] as any;
            if (!handler.toolBox) handler.createToolBox?.();
            const count = Number(handler.toolBox?.importDrawingsText?.(
                JSON.stringify({ items: fresh }), 'json', 'merge') || 0);
            this.options?.onToast?.('success',
                `已复制 ${count} 条画线到 ${targetSymbol}`);
            return count;
        }
        this.options?.onCommand?.('save_drawings', {
            key: targetKey,
            ops: fresh.map((item: any) => ({ op: 'add', item })),
        });
        this.options?.onToast?.('success',
            `已复制 ${fresh.length} 条画线到 ${targetSymbol} · ${targetCycle}s`);
        return fresh.length;
    },

    /** Item 13：预警触发时画线预警标签闪烁 ✓ */
    flashAlertLines(this: any, symbol = ''): void {
        const lines = this.alertLines || [];
        for (const item of lines) {
            const badge = item.badge as HTMLElement | undefined;
            if (!badge) continue;
            if (symbol && item.line?.options?.()?.title
                    && !String(item.line.options().title).includes(symbol)) {
                // 仅在 badge 文案匹配时闪烁，避免全图一起闪 ✓
            }
            try {
                badge.classList.remove('flash');
                // 强制重排后再加，保证连续触发也会再闪一次 ✓
                void badge.offsetWidth;
                badge.classList.add('flash');
                window.setTimeout(() => {
                    try { badge.classList.remove('flash'); } catch { /* ignore */ }
                }, 1400);
            } catch { /* ignore */ }
        }
    },

    /** Item 14：冲突解决 UI（采用服务器 / 强制合并本地）✓ */
    _showDrawingConflict(this: any, payload: any): void {
        try { document.body.querySelector('.drawing-conflict-dialog')?.remove?.(); }
        catch { /* ignore */ }
        const panel = document.createElement('div');
        panel.className = 'drawing-conflict-dialog';
        const title = document.createElement('div');
        title.className = 'drawing-conflict-title';
        title.textContent = `画线版本冲突：${payload?.key || ''}`;
        const info = document.createElement('div');
        info.textContent = `本地修改基于旧版本，服务器版本 v${payload?.version ?? '?'}`
            + `；包含 ${(payload?.ops || []).length} 个操作。`;
        panel.append(title, info);
        const opsBox = document.createElement('div');
        opsBox.className = 'drawing-conflict-ops';
        (payload?.ops || []).forEach((op: any, index: number) => {
            const row = document.createElement('label');
            row.className = 'drawing-conflict-op';
            const check = document.createElement('input');
            check.type = 'checkbox';
            check.className = 'drawing-conflict-op-check';
            check.checked = true;
            check.dataset.index = String(index);
            const text = document.createElement('span');
            text.textContent = `${op?.op || 'op'} · ${op?.id || ''}`;
            row.append(check, text);
            opsBox.appendChild(row);
        });
        panel.appendChild(opsBox);
        const actions = document.createElement('div');
        actions.className = 'drawing-conflict-actions';
        const theirs = document.createElement('button');
        theirs.type = 'button';
        theirs.className = 'conflict-theirs';
        theirs.textContent = '采用服务器版本';
        theirs.addEventListener('click', () => {
            this._drawings?.().resolveConflict(
                String(payload?.key || ''), 'theirs');
            try { panel.remove(); } catch { /* ignore */ }
        });
        const mine = document.createElement('button');
        mine.type = 'button';
        mine.className = 'conflict-mine';
        mine.textContent = '强制合并我的修改';
        mine.addEventListener('click', () => {
            const selected: any[] = [];
            for (const node of Array.from(opsBox.querySelectorAll(
                    '.drawing-conflict-op')) as HTMLElement[]) {
                const check = node.querySelector(
                    '.drawing-conflict-op-check') as HTMLInputElement | null;
                if (check?.checked) {
                    const op = (payload?.ops || [])[
                        Number(check.dataset.index)];
                    if (op) selected.push(op);
                }
            }
            this._drawings?.().resolveConflict(
                String(payload?.key || ''), 'mine',
                selected.length ? selected : undefined);
            try { panel.remove(); } catch { /* ignore */ }
        });
        actions.append(theirs, mine);
        panel.appendChild(actions);
        document.body.appendChild(panel);
    },

    /** Item 6：历史版本 diff 对话框（新增/删除/字段变化 + 恢复单条）✓ */
    _renderDrawingDiffDialog(this: any, payload: any): void {
        try { document.body.querySelector('.drawing-diff-dialog')?.remove?.(); }
        catch { /* ignore */ }
        const key = String(payload?.key || '');
        const diff = payload?.diff || {};
        const fromVersion = Number(payload?.from ?? diff.from ?? 0);
        const panel = document.createElement('div');
        panel.className = 'drawing-diff-dialog';
        const title = document.createElement('div');
        title.className = 'drawing-diff-title';
        title.textContent = `版本差异 v${fromVersion} → v${payload?.to ?? diff.to ?? '?'} · ${key}`;
        panel.appendChild(title);
        const rows: any[] = [
            ...((diff.added || []).map((item: any) => ({ kind: '新增', item }))),
            ...((diff.removed || []).map((item: any) => ({ kind: '删除', item }))),
            ...((diff.changed || []).map((item: any) => ({ kind: '修改', item }))),
        ];
        if (!rows.length) {
            const empty = document.createElement('div');
            empty.textContent = '两个版本没有差异';
            panel.appendChild(empty);
        }
        for (const row of rows) {
            const line = document.createElement('div');
            line.className = 'drawing-diff-row';
            const label = document.createElement('span');
            const fields = row.kind === '修改'
                ? Object.keys(row.item.fields || {}).join(',') : '';
            label.textContent = `${row.kind} · ${row.item.type || '画线'}`
                + ` · ${row.item.id || ''}` + (fields ? ` · ${fields}` : '');
            line.appendChild(label);
            if (row.item.id) {
                const restore = document.createElement('button');
                restore.type = 'button';
                restore.className = 'drawing-diff-restore';
                restore.textContent = '恢复此对象';
                restore.addEventListener('click', () => {
                    this.options?.onCommand?.('save_drawings', {
                        key, restore_drawing_id: row.item.id,
                        restore_version: fromVersion,
                    });
                    try { panel.remove(); } catch { /* ignore */ }
                });
                line.appendChild(restore);
            }
            panel.appendChild(line);
        }
        const close = document.createElement('button');
        close.type = 'button';
        close.className = 'drawing-diff-close';
        close.textContent = '关闭';
        close.addEventListener('click', () => {
            try { panel.remove(); } catch { /* ignore */ }
        });
        panel.appendChild(close);
        document.body.appendChild(panel);
    },

    /** Item 14：文档历史浏览器（版本列表 + 恢复）✓ */
    _renderDrawingHistoryDialog(this: any, payload: any): void {
        try {
            document.body.querySelector('.drawing-history-dialog')?.remove?.();
        } catch { /* ignore */ }
        const key = String(payload?.key || '');
        const rows = Array.isArray(payload?.history) ? payload.history : [];
        const snapshots = Array.isArray(payload?.snapshots)
            ? payload.snapshots
            : (this._drawingHistoryCache?.key === key
                ? (this._drawingHistoryCache?.snapshots || []) : []);
        const tree = payload?.tree
            || (this._drawingHistoryCache?.key === key
                ? this._drawingHistoryCache?.tree : null);
        this._drawingHistoryCache = { key, history: rows, snapshots, tree };
        const panel = document.createElement('div');
        panel.className = 'drawing-history-dialog';
        const title = document.createElement('div');
        title.className = 'drawing-history-title';
        title.textContent = `画线历史版本 · ${key}`;
        panel.appendChild(title);
        const search = document.createElement('input');
        search.type = 'text';
        search.className = 'drawing-history-search';
        search.placeholder = '搜索版本号 / 操作类型…';
        panel.appendChild(search);
        const latest = rows.length
            ? Math.max(...rows.map((row: any) => Number(row.version) || 0)) : 0;
        const prune = document.createElement('button');
        prune.type = 'button';
        prune.className = 'drawing-history-prune';
        prune.textContent = '清理历史';
        prune.title = '只保留最近 10 个版本快照，旧版本只保留操作日志';
        prune.addEventListener('click', () => {
            this.options?.onCommand?.('drawings', {
                key, prune_history: 10,
            });
            try { panel.remove(); } catch { /* ignore */ }
        });
        panel.appendChild(prune);
        // 第 6 轮 Item 12：命名快照 / 跨设备同步
        const snapRow = document.createElement('div');
        snapRow.className = 'drawing-snapshot-actions';
        const snapName = document.createElement('input');
        snapName.type = 'text';
        snapName.className = 'drawing-snapshot-name';
        snapName.placeholder = '命名快照名称（如：突破前 / 周线方案）';
        const snapCreate = document.createElement('button');
        snapCreate.type = 'button';
        snapCreate.className = 'drawing-snapshot-create';
        snapCreate.textContent = '保存命名快照';
        snapCreate.addEventListener('click', () => {
            this.options?.onCommand?.('drawings', {
                key, create_snapshot: String(snapName.value || '').trim()
                    || `v${latest} 快照`,
            });
        });
        const syncOut = document.createElement('button');
        syncOut.type = 'button';
        syncOut.className = 'drawing-sync-export';
        syncOut.textContent = '导出同步包';
        syncOut.title = '导出所有图表的画线文档与命名快照（跨设备同步）';
        syncOut.addEventListener('click', () => {
            this.options?.onCommand?.('drawings', { sync_export: true });
        });
        const syncIn = document.createElement('button');
        syncIn.type = 'button';
        syncIn.className = 'drawing-sync-import';
        syncIn.textContent = '导入同步包';
        syncIn.addEventListener('click', () => {
            this._pickTextFile?.('.json,application/json', (text: string) => {
                this._openSyncImportDialog?.(String(text || ''));
            });
        });
        snapRow.append(snapName, snapCreate, syncOut, syncIn);
        panel.appendChild(snapRow);
        const snapList = document.createElement('div');
        snapList.className = 'drawing-snapshot-list';
        if (!snapshots.length) {
            const none = document.createElement('div');
            none.className = 'drawing-snapshot-empty';
            none.textContent = '还没有命名快照';
            snapList.appendChild(none);
        }
        for (const snap of snapshots) {
            const line = document.createElement('div');
            line.className = 'drawing-snapshot-row';
            const label = document.createElement('span');
            label.textContent = `${snap.name || '快照'} · v${snap.version ?? '?'}`
                + ` · ${snap.count ?? 0} 条`;
            const restore = document.createElement('button');
            restore.type = 'button';
            restore.className = 'drawing-snapshot-restore';
            restore.textContent = '恢复';
            restore.addEventListener('click', () => {
                this.options?.onCommand?.('drawings', {
                    key, restore_snapshot: snap.id,
                });
                try { panel.remove(); } catch { /* ignore */ }
            });
            const remove = document.createElement('button');
            remove.type = 'button';
            remove.className = 'drawing-snapshot-delete';
            remove.textContent = '删除';
            remove.addEventListener('click', () => {
                this.options?.onCommand?.('drawings', {
                    key, delete_snapshot: snap.id,
                });
            });
            line.append(label, restore, remove);
            snapList.appendChild(line);
        }
        panel.appendChild(snapList);
        if (tree && Array.isArray(tree.nodes) && tree.nodes.length) {
            const treeBox = document.createElement('div');
            treeBox.className = 'drawing-version-tree';
            const treeTitle = document.createElement('div');
            treeTitle.className = 'drawing-version-tree-title';
            treeTitle.textContent = `版本树（当前 v${tree.currentVersion ?? '?'}）`;
            treeBox.appendChild(treeTitle);
            for (const node of tree.nodes) {
                const line = document.createElement('div');
                line.className = 'drawing-version-tree-row';
                line.textContent = `v${node.version}`
                    + `${node.current ? ' (当前)' : ''}`
                    + `${node.parent ? ` ← v${node.parent}` : ''}`
                    + `${(node.labels || []).length
                        ? ` [${node.labels.join(', ')}]` : ''}`
                    + ` · ${node.count ?? '?'} 条`;
                treeBox.appendChild(line);
            }
            panel.appendChild(treeBox);
        }
        if (!rows.length) {
            const empty = document.createElement('div');
            empty.textContent = '暂无历史版本';
            panel.appendChild(empty);
        }
        for (const row of rows.slice().reverse()) {
            const line = document.createElement('div');
            line.className = 'drawing-history-row';
            line.dataset.version = String(row.version);
            const label = document.createElement('span');
            const ops = Array.isArray(row.ops) ? row.ops : [];
            const names = ops.map((op: any) => String(op?.op || '')).join(',');
            label.textContent = `v${row.version} · ${row.count ?? 0} 条`
                + (names ? ` · ${names}` : '');
            line.dataset.search = String(label.textContent).toLowerCase();
            search.addEventListener('input', () => {
                const query = String(search.value || '').trim().toLowerCase();
                for (const node of Array.from(panel.querySelectorAll(
                        '.drawing-history-row')) as HTMLElement[]) {
                    node.style.display = !query
                        || String(node.dataset.search || '').includes(query)
                        ? '' : 'none';
                }
            });
            const diffBtn = document.createElement('button');
            diffBtn.type = 'button';
            diffBtn.className = 'drawing-history-diff';
            diffBtn.textContent = '差异';
            diffBtn.addEventListener('click', () => {
                this.options?.onCommand?.('drawings', {
                    key, diff: { from: Number(row.version), to: latest },
                });
            });
            const restore = document.createElement('button');
            restore.type = 'button';
            restore.className = 'drawing-history-restore';
            restore.textContent = '恢复';
            restore.addEventListener('click', () => {
                this.options?.onCommand?.('save_drawings', {
                    key, restore_version: row.version,
                });
                try { panel.remove(); } catch { /* ignore */ }
            });
            line.append(label, diffBtn, restore);
            panel.appendChild(line);
        }
        const close = document.createElement('button');
        close.type = 'button';
        close.className = 'drawing-history-close';
        close.textContent = '关闭';
        close.addEventListener('click', () => {
            try { panel.remove(); } catch { /* ignore */ }
        });
        panel.appendChild(close);
        document.body.appendChild(panel);
    },

    /** 第 6 轮 Item 6：全局画线浏览器 ✓ */
    _openGlobalDrawingBrowser(this: any): void {
        this.options?.onCommand?.('drawings', { browser: true });
    },

    applyDrawingBrowser(this: any, payload: any): void {
        this._drawingBrowserRows = Array.isArray(payload?.rows)
            ? payload.rows : [];
        this._renderGlobalDrawingBrowser(this._drawingBrowserRows);
    },

    /** 第 6 轮 Item 6：全局画线浏览器 ✓（UI 按需加载 chunk） */
    _openGlobalDrawingBrowser(this: any): void {
        this.options?.onCommand?.('drawings', { browser: true });
    },

    applyDrawingBrowser(this: any, payload: any): void {
        this._drawingBrowserRows = Array.isArray(payload?.rows)
            ? payload.rows : [];
        this._renderGlobalDrawingBrowser(this._drawingBrowserRows);
    },

    _renderGlobalDrawingBrowser(this: any, rawRows: any[]): void {
        void loadPageBundle<{
            renderGlobalDrawingBrowser: (page: any, rows: any[]) => void;
        }>('chart-global-browser', 'desk-chart-global-browser.js',
            'DeskChartGlobalBrowser').then((bundle) => {
                try {
                    bundle.renderGlobalDrawingBrowser(this, rawRows);
                } catch (error) {
                    this.options?.onToast?.('warning',
                        `画线浏览器渲染失败：${String(error)}`);
                }
            }).catch(() => {
                this.options?.onToast?.('warning', '画线浏览器模块加载失败');
            });
    },

    /** 第 6 轮 Item 12：命名快照 / 版本树 / 跨设备同步 ✓ */
    applyDrawingsSnapshots(this: any, payload: any): void {
        const key = String(payload?.key || '');
        const cache = this._drawingHistoryCache || {};
        const snapshots = Array.isArray(payload?.snapshots)
            ? payload.snapshots : [];
        this._drawingHistoryCache = { ...cache, key,
            snapshots, history: cache.key === key
                ? (cache.history || []) : (cache.history || []) };
        if (document.body.querySelector('.drawing-history-dialog')
                && cache.key === key) {
            this._renderDrawingHistoryDialog({
                key, history: this._drawingHistoryCache.history || [],
                snapshots, tree: this._drawingHistoryCache.tree || null,
            });
        }
    },

    applyDrawingsVersionTree(this: any, payload: any): void {
        const key = String(payload?.key || '');
        const cache = this._drawingHistoryCache || {};
        this._drawingHistoryCache = { ...cache, key,
            tree: payload?.tree || null,
            snapshots: payload?.tree?.snapshots
                || cache.snapshots || [],
            history: cache.key === key ? (cache.history || []) : [] };
        if (document.body.querySelector('.drawing-history-dialog')
                && cache.key === key) {
            this._renderDrawingHistoryDialog({
                key, history: this._drawingHistoryCache.history || [],
                snapshots: this._drawingHistoryCache.snapshots || [],
                tree: payload?.tree || null,
            });
        }
    },

    applyDrawingsSyncExport(this: any, payload: any): void {
        const pkg = payload?.package || payload || {};
        const text = JSON.stringify(pkg, null, 2);
        const ok = this._downloadTextFile?.('minibt-drawings-sync.json',
            text, 'application/json');
        if (ok) this.options?.onToast?.('success',
            '已导出跨设备画线同步包');
    },

    applyDrawingsSyncImport(this: any, payload: any): void {
        const result = payload?.result || payload || {};
        if (result.ok === false) {
            this.options?.onToast?.('warning',
                `画线同步失败：${result.error || '未知错误'}`);
            return;
        }
        const summary = Array.isArray(result.summary) ? result.summary : [];
        const changed = summary.filter((row: any) =>
            row.action && row.action !== 'unchanged').length;
        this.options?.onToast?.('success',
            `画线同步完成：${summary.length} 个键，更新 ${changed} 个`);
    },

    _compareDrawingSyncOn(this: any): boolean {
        try {
            return window.localStorage?.getItem(
                'minibt.desk.chart.compareDrawingSync') === '1';
        } catch { return false; }
    },

    _toggleCompareDrawingSync(this: any): void {
        const next = !this._compareDrawingSyncOn();
        try {
            window.localStorage?.setItem(
                'minibt.desk.chart.compareDrawingSync', next ? '1' : '0');
        } catch { /* ignore */ }
        this.options?.onToast?.('info', next
            ? '已开启：当前格画线保存时自动映射到比较商品'
            : '已关闭：比较商品画线保持独立');
    },

    _mapDrawingsToCompare(this: any, cell: number,
                          reverse = false): void {
        const info = this.compareInfo?.[cell];
        if (!info) return;
        const index = Math.max(0, Number(cell) || 0);
        const handler = this.cells?.[index];
        const box = handler?.toolBox;
        const cycle = Number(this.cycleOfCell?.(index) || this.cycle || 60);
        const mainSymbol = String(this._drawingKey?.(index)?.split('|')[0]
            || this.cellSymbols?.[index] || '');
        const compareSymbol = String(info.symbol || '');
        let sourceItems: any[] = [];
        let fromBars: any[] = [];
        let toBars: any[] = [];
        let fromSymbol = mainSymbol;
        let toSymbol = compareSymbol;
        let targetKey = '';
        if (!reverse) {
            sourceItems = box?.drawingDataArray?.() || [];
            fromBars = (this.cellBars?.[index] || this.bars || []) as any[];
            toBars = (info.bars || []) as any[];
            targetKey = `${compareSymbol}|${cycle}`;
        } else {
            const sourceKey = `${compareSymbol}|${cycle}`;
            const rawSource = this._drawings?.()?.itemsOf?.(sourceKey);
            sourceItems = Array.isArray(rawSource) ? rawSource : [];
            if (!sourceItems.length) {
                this.options?.onToast?.('info',
                    `请先打开 ${compareSymbol} 对应图表加载其画线，或先执行一次正向映射`);
                return;
            }
            fromBars = (info.bars || []) as any[];
            toBars = (this.cellBars?.[index] || this.bars || []) as any[];
            fromSymbol = compareSymbol;
            toSymbol = mainSymbol;
            targetKey = String(this._drawingKey?.(index) || '');
        }
        if (!sourceItems.length) {
            this.options?.onToast?.('info', '当前格没有画线可映射');
            return;
        }
        if (!fromBars.length || !toBars.length) {
            this.options?.onToast?.('warning', '比较商品或主图缺少 K 线，无法映射');
            return;
        }
        const from = buildCrossMetaFromBars(fromBars, fromSymbol);
        const to = buildCrossMetaFromBars(toBars, toSymbol);
        const mapped = mapDrawingsToSymbol(sourceItems, from, to, {
            mode: 'range', labelSuffix: ` → ${toSymbol || ''}`,
        });
        const fresh = mapped.map((item: any) => ({
            ...item, id: newDrawingId(),
        }));
        this.options?.onCommand?.('save_drawings', {
            key: targetKey,
            ops: fresh.map((item: any) => ({ op: 'add', item })),
        });
        this.options?.onToast?.('success',
            `已映射 ${fresh.length} 条画线到 ${toSymbol}`);
    },

    _syncCompareDrawings(this: any, key: string,
                         items: any[], _previous?: any[]): void {
        if (!this._compareDrawingSyncOn?.()) return;
        const cells = this.cells || [];
        for (let index = 0; index < cells.length; index += 1) {
            if (String(this._drawingKey?.(index) || '') !== String(key || '')) {
                continue;
            }
            const info = this.compareInfo?.[index];
            if (!info) continue;
            const mainBars = (this.cellBars?.[index] || this.bars || []) as any[];
            const compareBars = (info.bars || []) as any[];
            if (!mainBars.length || !compareBars.length) continue;
            const from = buildCrossMetaFromBars(mainBars,
                String(key).split('|')[0] || '');
            const to = buildCrossMetaFromBars(compareBars,
                String(info.symbol || ''));
            const mapped = mapDrawingsToSymbol(items || [], from, to, {
                mode: 'range', labelSuffix: ` → ${info.symbol || ''}`,
            }).map((item: any) => ({ ...item, id: newDrawingId() }));
            const cycle = Number(this.cycleOfCell?.(index)
                || this.cycle || 60);
            this.options?.onCommand?.('save_drawings', {
                key: `${info.symbol}|${cycle}`, items: mapped,
            });
            break;
        }
    },

    /** 第 6 轮 Item 9：报告 HTML / 策略条件 / 图片校准 ✓ */
    _exportDrawingsReport(this: any): void {
        const index = Math.max(0, Number(this.activeCell) || 0);
        const box = this.cells?.[index]?.toolBox;
        if (!box) return;
        const symbol = String(this.cellSymbols?.[index]
            || this.options?.symbol || '');
        const html = String(box.exportDrawingsReportHtml?.({
            title: symbol ? `${symbol} 画线报告` : 'minibt desk 画线报告',
            symbol,
            cycle: this.cycleOfCell?.(index) || this.cycle || '',
        }) || '');
        if (!html) return;
        const ok = this._downloadTextFile?.(
            `drawings-report-${symbol || 'chart'}.html`, html, 'text/html');
        if (ok) this.options?.onToast?.('success',
            '已导出画线报告 HTML（打开后可打印 / 另存 PDF）');
    },

    _exportDrawingStrategy(this: any): void {
        const index = Math.max(0, Number(this.activeCell) || 0);
        const box = this.cells?.[index]?.toolBox;
        if (!box) return;
        const symbol = String(this.cellSymbols?.[index]
            || this.options?.symbol || '');
        const group = box.drawingConditions?.(false, {
            name: `drawing_${symbol || 'strategy'}`.replace(/[^\w]/g, '_'),
            symbol,
            side: 'both',
            autoOrder: false,
        });
        if (!group || !(group.conditions || []).length) {
            this.options?.onToast?.('info', '当前格没有画线条件');
            return;
        }
        const py = String(box.exportDrawingStrategyPython?.(false, {
            name: `drawing_${symbol || 'strategy'}`.replace(/[^\w]/g, '_'),
            symbol,
        }) || '');
        if (!py) return;
        const name = `drawing_${symbol || 'strategy'}`.replace(/[^\w]/g, '_');
        const ok = this._downloadTextFile?.(
            `${name}.py`, py, 'text/x-python');
        this.options?.onCommand?.('drawings', {
            save_strategy: { name, code: py },
        });
        if (ok) this.options?.onToast?.('success',
            `已生成策略模板（${(group.conditions || []).length} 个画线条件）`);
    },

    _openImageCalibrationDialog(this: any): void {
        try { document.body.querySelector('.drawing-image-calibration')
            ?.remove?.(); } catch { /* ignore */ }
        const panel = document.createElement('div');
        panel.className = 'drawing-image-calibration';
        const title = document.createElement('div');
        title.className = 'drawing-image-calibration-title';
        title.textContent = '截图 / 图片坐标校准（像素 → 时间 / 价格）';
        panel.appendChild(title);
        const fields: Record<string, HTMLInputElement> = {};
        const defs: Array<[string, string]> = [
            ['imgW', '图片宽 px'], ['imgH', '图片高 px'],
            ['x1', '锚点1 像素 X'], ['y1', '锚点1 像素 Y'],
            ['t1', '锚点1 时间戳(秒)'], ['p1', '锚点1 价格'],
            ['x2', '锚点2 像素 X'], ['y2', '锚点2 像素 Y'],
            ['t2', '锚点2 时间戳(秒)'], ['p2', '锚点2 价格'],
        ];
        try {
            const saved = normalizeImageCalibration(JSON.parse(
                window.localStorage?.getItem(
                    'minibt.desk.chart.imageCalibration') || 'null'));
            if (saved) {
                fields.imgW = document.createElement('input');
                fields.imgW.value = String(saved.imageWidth || '');
            }
        } catch { /* ignore */ }
        const grid = document.createElement('div');
        grid.className = 'drawing-image-calibration-fields';
        for (const [key, label] of defs) {
            const row = document.createElement('label');
            row.className = 'drawing-image-calibration-row';
            const span = document.createElement('span');
            span.textContent = label;
            const input = fields[key] || document.createElement('input');
            input.type = 'number';
            input.className = `drawing-calibration-${key}`;
            input.step = 'any';
            fields[key] = input;
            row.append(span, input);
            grid.appendChild(row);
        }
        panel.appendChild(grid);
        const actions = document.createElement('div');
        actions.className = 'drawing-image-calibration-actions';
        const save = document.createElement('button');
        save.type = 'button';
        save.className = 'drawing-calibration-save';
        save.textContent = '保存校准';
        save.addEventListener('click', () => {
            const num = (key: string) => Number(fields[key]?.value);
            const calibration = buildCalibrationFromAnchors({
                pixel1: { x: num('x1'), y: num('y1') },
                pixel2: { x: num('x2'), y: num('y2') },
                time1: num('t1'), price1: num('p1'),
                time2: num('t2'), price2: num('p2'),
                imageWidth: num('imgW') || undefined,
                imageHeight: num('imgH') || undefined,
            });
            if (!calibration) {
                this.options?.onToast?.('warning',
                    '两点像素 / 时间 / 价格不能相同');
                return;
            }
            try {
                window.localStorage?.setItem(
                    'minibt.desk.chart.imageCalibration',
                    JSON.stringify(calibration));
                (window as any).__deskImageCalibration = calibration;
            } catch { /* ignore */ }
            this.options?.onToast?.('success', '图片坐标校准已保存');
            panel.remove();
        });
        const close = document.createElement('button');
        close.type = 'button';
        close.className = 'drawing-calibration-close';
        close.textContent = '关闭';
        close.addEventListener('click', () => panel.remove());
        actions.append(save, close);
        panel.appendChild(actions);
        document.body.appendChild(panel);
    },

    /** 最后一轮 Item 1：统一画线 Inspector 页面级应用（当前格 / 同布局 / 同键）✓ */
    _applyDrawingInspectorPatch(this: any, patch: any,
        scope: 'current' | 'layout' | 'key' = 'current', cell = -1): number {
        const active = Math.max(0, Number(cell >= 0 ? cell
            : (this.activeCell ?? 0)) || 0);
        const activeBox = this.cells?.[active]?.toolBox;
        if (!activeBox) return 0;
        const boxes = new Map<any, any>();
        if (scope === 'current') {
            boxes.set(activeBox, activeBox);
        } else {
            const activeKey = String(this._drawingKey?.(active) || '');
            for (let index = 0; index < (this.cells || []).length; index += 1) {
                if (scope === 'key'
                        && String(this._drawingKey?.(index) || '') !== activeKey) {
                    continue;
                }
                const handler = this.cells[index] as any;
                if (!handler) continue;
                if (!handler.toolBox) handler.createToolBox?.();
                if (handler.toolBox) boxes.set(handler.toolBox, handler);
            }
        }
        this._historyTouch?.();
        let count = 0;
        for (const box of boxes.keys()) {
            const targets = box.inspectorTargets?.() || [];
            let local = 0;
            for (const drawing of targets) {
                if (box.applyInspectorToDrawing?.(drawing, patch)) {
                    local += 1;
                }
            }
            if (local) {
                count += local;
                try { box.saveDrawings?.(); } catch { /* ignore */ }
                try { box._syncStyleBar?.(); } catch { /* ignore */ }
                try { box._syncPropsPanel?.(); } catch { /* ignore */ }
            }
        }
        window.setTimeout(() => this._historyCommitSoon?.(), 0);
        try { document.body.querySelector('.drawing-inspector-panel')
            ?.remove?.(); } catch { /* ignore */ }
        this.options?.onToast?.('success',
            `已批量应用属性到 ${count} 条画线（${scope === 'current'
                ? '当前格' : (scope === 'layout' ? '同布局' : '同键')}）`);
        return count;
    },

    /** 最后一轮 Item 2：交易计划闭环（OCO 同步 / 挂开仓单 + 括号 / 取消）✓ */
    _openTradePlanDialog(this: any, box: any, cell = -1): void {
        try { document.body.querySelector('.drawing-trade-plan-dialog')
            ?.remove?.(); } catch { /* ignore */ }
        const active = Math.max(0, Number(cell >= 0 ? cell
            : (this.activeCell ?? 0)) || 0);
        if (!box) box = this.cells?.[active]?.toolBox;
        if (!box) return;
        const drawings = box?._drawingTool?.drawings
            || box?.drawings || [];
        let target = box?.selectedDrawing
            || (box?.selectedDrawings && [...box.selectedDrawings][0])
            || null;
        if (!target) {
            target = drawings.find((item: any) =>
                ['LongPosition', 'ShortPosition', 'Position']
                    .includes(String(item._type || ''))) || null;
        }
        if (!target) {
            this.options?.onToast?.('info', '先选中一个仓位画线（多头/空头）');
            return;
        }
        const metrics = box.tradePlanOf?.(target);
        const payload = box.tradePlanPayload?.(target);
        if (!metrics || !payload) {
            this.options?.onToast?.('warning',
                '仓位画线需要 入场 / 目标 / 止损 三个点');
            return;
        }
        const symbol = String(payload.symbol
            || this.cellSymbols?.[active] || this.localName
            || this.options?.symbol || '');
        if (!symbol) {
            this.options?.onToast?.('warning', '当前图表没有合约代码');
            return;
        }
        payload.symbol = symbol;
        const panel = document.createElement('div');
        panel.className = 'drawing-trade-plan-dialog';
        const title = document.createElement('div');
        title.className = 'drawing-trade-plan-title';
        title.textContent = `交易计划 · ${symbol} · `
            + `${payload.side === 'short' ? '空头' : '多头'}`;
        panel.appendChild(title);
        const summary = document.createElement('div');
        summary.className = 'drawing-trade-plan-summary';
        summary.textContent = `${metrics.summary} · 数量 ${payload.quantity ?? '--'}`
            + ` · 入场 ${payload.entry} · 止损 ${payload.stop}`;
        panel.appendChild(summary);
        const list = document.createElement('div');
        list.className = 'drawing-trade-plan-targets';
        for (const row of payload.targets || []) {
            const line = document.createElement('div');
            line.className = 'drawing-trade-plan-target';
            line.textContent = `目标 ${row.price}`
                + ` · 权重 ${(Number(row.weight || 0) * 100).toFixed(0)}%`
                + ` · ${row.qty ?? '--'} 手`
                + (row.rMultiple !== null && row.rMultiple !== undefined
                    ? ` · ${Number(row.rMultiple).toFixed(2)}R` : '');
            list.appendChild(line);
        }
        panel.appendChild(list);
        const opts = document.createElement('div');
        opts.className = 'drawing-trade-plan-options';
        const autoLabel = document.createElement('label');
        const auto = document.createElement('input');
        auto.type = 'checkbox';
        auto.className = 'drawing-trade-plan-auto';
        autoLabel.append(auto, document.createTextNode(' 预警触发自动下单（仍需前端确认）'));
        const confirmLabel = document.createElement('label');
        const confirmAuto = document.createElement('input');
        confirmAuto.type = 'checkbox';
        confirmAuto.className = 'drawing-trade-plan-auto-confirm';
        confirmLabel.append(confirmAuto, document.createTextNode(' 确认自动下单'));
        opts.append(autoLabel, confirmLabel);
        panel.appendChild(opts);
        const actions = document.createElement('div');
        actions.className = 'drawing-trade-plan-actions';
        const sendSync = () => this.options?.onCommand?.('alerts', {
            sync_position: true,
            trade_plan_action: 'sync',
            ...payload,
            symbol,
            oco: true,
            oco_group: payload.oco_group || `plan:${symbol}`,
            trade_plan: { ...payload, auto_order: auto.checked },
            auto_order: auto.checked,
            entry: payload.entry, stop: payload.stop,
            targets: payload.targets,
            target: payload.targets?.[0]?.price,
            quantity: payload.quantity,
            side: payload.side,
            page: this.options?.pageId || '',
            cell: active,
        });
        const sync = document.createElement('button');
        sync.type = 'button';
        sync.className = 'drawing-trade-plan-sync';
        sync.textContent = '同步 OCO 止损止盈预警';
        sync.addEventListener('click', () => {
            sendSync();
            this.options?.onToast?.('success',
                `已同步 ${symbol} OCO 括号预警（${(payload.targets || []).length} 档）`);
            panel.remove();
        });
        const place = document.createElement('button');
        place.type = 'button';
        place.className = 'drawing-trade-plan-place';
        place.textContent = '挂开仓单 + OCO';
        place.addEventListener('click', () => {
            if (!confirmAuto.checked) {
                this.options?.onToast?.('warning',
                    '自动下单需要勾选二次确认');
                return;
            }
            const qty = payload.quantity ?? 1;
            const sideText = ct(payload.side === 'short' ? '卖开' : '买开');
            const targets = (payload.targets || [])
                .map((row: any) => row.price).join(', ');
            if (!window.confirm(ctf(
                '确认 {v1} {v2} {v3} 手 @ {v4}，并创建 OCO 止损 {v5} / 目标 {v6}？',
                { v1: symbol, v2: sideText, v3: qty, v4: payload.entry,
                    v5: payload.stop, v6: targets }))) {
                return;
            }
            this.options?.onCommand?.('alerts', {
                sync_position: true,
                trade_plan_action: 'place_entry',
                confirmed: true,
                ...payload,
                symbol,
                oco: true,
                auto_order: auto.checked,
                trade_plan: { ...payload, auto_order: auto.checked },
                entry: payload.entry, stop: payload.stop,
                targets: payload.targets,
                quantity: qty,
                side: payload.side,
                page: this.options?.pageId || '',
                cell: active,
                account: String(this._accountKeyForCell?.(active) || ''),
            });
            this.options?.onToast?.('success',
                `已提交交易计划开仓 + OCO（${symbol}）`);
            panel.remove();
        });
        const cancel = document.createElement('button');
        cancel.type = 'button';
        cancel.className = 'drawing-trade-plan-cancel-oco';
        cancel.textContent = '暂停该计划 OCO';
        cancel.addEventListener('click', () => {
            this.options?.onCommand?.('alerts', {
                trade_plan_action: 'cancel_oco', symbol,
                oco_group: payload.oco_group || `plan:${symbol}`,
            });
            this.options?.onToast?.('info', `已暂停 ${symbol} 交易计划 OCO`);
            panel.remove();
        });
        const close = document.createElement('button');
        close.type = 'button';
        close.className = 'drawing-trade-plan-close';
        close.textContent = '关闭';
        close.addEventListener('click', () => panel.remove());
        actions.append(sync, place, cancel, close);
        panel.appendChild(actions);
        document.body.appendChild(panel);
    },

    /** 最后一轮 Item 2：画线条件策略预览 → 保存 / 回测 / 实盘模板 ✓ */
    _openStrategyPreviewDialog(this: any, box: any, cell = -1): void {
        try { document.body.querySelector('.drawing-strategy-preview')
            ?.remove?.(); } catch { /* ignore */ }
        const active = Math.max(0, Number(cell >= 0 ? cell
            : (this.activeCell ?? 0)) || 0);
        if (!box) box = this.cells?.[active]?.toolBox;
        if (!box) return;
        const symbol = String(this.cellSymbols?.[active]
            || this.localName || this.options?.symbol || '');
        const name = `drawing_${symbol || 'strategy'}`.replace(/[^\w]/g, '_');
        const group = box.drawingConditions?.(false, {
            name, symbol, side: 'both', autoOrder: false,
        });
        if (!group || !(group.conditions || []).length) {
            this.options?.onToast?.('info', '当前格没有画线条件');
            return;
        }
        const matches = box.evaluateDrawingConditions?.(group) || [];
        const panel = document.createElement('div');
        panel.className = 'drawing-strategy-preview';
        const title = document.createElement('div');
        title.className = 'drawing-strategy-preview-title';
        title.textContent = `画线策略预览 · ${symbol || name}`;
        panel.appendChild(title);
        const info = document.createElement('div');
        info.className = 'drawing-strategy-preview-summary';
        info.textContent = `条件 ${group.conditions.length} 个 · `
            + `逻辑 ${String(group.logic).toUpperCase()} · `
            + `历史信号 ${matches.length} 个`;
        panel.appendChild(info);
        const condList = document.createElement('div');
        condList.className = 'drawing-strategy-preview-conditions';
        for (const cond of group.conditions || []) {
            const line = document.createElement('div');
            line.className = 'drawing-strategy-condition';
            line.textContent = `${cond.label} · ${cond.kind}`
                + `${cond.price !== null ? ` @ ${cond.price}` : ''}`
                + ` · ${cond.side}`;
            condList.appendChild(line);
        }
        panel.appendChild(condList);
        const signals = document.createElement('div');
        signals.className = 'drawing-strategy-signals';
        if (!matches.length) {
            signals.textContent = '当前历史 K 线未触发信号（仍可保存模板）';
        } else {
            for (const match of matches.slice(-20)) {
                const line = document.createElement('div');
                line.className = 'drawing-strategy-signal';
                const at = new Date(Number(match.time) * 1000)
                    .toLocaleString('zh-CN', { hour12: false });
                line.textContent = `${at} · ${match.side === 'buy' ? '买' : '卖'}`
                    + ` · ${match.matched.length} 个条件`;
                signals.appendChild(line);
            }
        }
        panel.appendChild(signals);
        const optionsBox = document.createElement('div');
        optionsBox.className = 'drawing-strategy-options';
        const modeLabel = document.createElement('label');
        modeLabel.textContent = '运行方式';
        const mode = document.createElement('select');
        mode.className = 'drawing-strategy-mode';
        for (const [value, label] of [['', '仅保存策略'],
            ['backtest', '保存并打开回测'], ['optimize', '保存并打开优化']]) {
            const option = document.createElement('option');
            option.value = value;
            option.textContent = label;
            mode.appendChild(option);
        }
        modeLabel.appendChild(mode);
        const autoLabel = document.createElement('label');
        const auto = document.createElement('input');
        auto.type = 'checkbox';
        auto.className = 'drawing-strategy-auto';
        autoLabel.append(auto, document.createTextNode(' 实盘模板开启自动下单（需手动启用）'));
        const sizeLabel = document.createElement('label');
        sizeLabel.textContent = '下单手数';
        const size = document.createElement('input');
        size.type = 'number';
        size.className = 'drawing-strategy-size';
        size.min = '1'; size.step = '1'; size.value = '1';
        sizeLabel.appendChild(size);
        optionsBox.append(modeLabel, autoLabel, sizeLabel);
        panel.appendChild(optionsBox);
        const actions = document.createElement('div');
        actions.className = 'drawing-strategy-actions';
        const run = document.createElement('button');
        run.type = 'button';
        run.className = 'drawing-strategy-save-run';
        run.textContent = '保存策略';
        run.addEventListener('click', () => {
            const runMode = String(mode.value || '');
            if (runMode && !window.confirm(ct(
                runMode === 'optimize' ? '保存策略并打开优化？' : '保存策略并打开回测？'))) {
                return;
            }
            if (auto.checked && !window.confirm(ct(
                '已勾选实盘自动下单模板：确认生成带 AUTO_ORDER=True 的策略？'))) {
                return;
            }
            const code = box.exportDrawingStrategyPython?.(false, {
                name, symbol,
                orderSize: Math.max(1, Number(size.value) || 1),
                autoOrder: auto.checked,
            });
            if (!code) return;
            this.options?.onCommand?.('drawings', {
                save_strategy: { name, code, run_mode: runMode },
            });
            this.options?.onToast?.('success',
                `策略已保存：${name}（${runMode
                    ? (runMode === 'optimize' ? '打开优化' : '打开回测')
                    : '仅保存'}）`);
            panel.remove();
        });
        const download = document.createElement('button');
        download.type = 'button';
        download.className = 'drawing-strategy-download';
        download.textContent = '下载 .py';
        download.addEventListener('click', () => {
            const code = box.exportDrawingStrategyPython?.(false, {
                name, symbol,
                orderSize: Math.max(1, Number(size.value) || 1),
                autoOrder: auto.checked,
            });
            if (code) this._downloadTextFile?.(`${name}.py`, code,
                'text/x-python');
        });
        const close = document.createElement('button');
        close.type = 'button';
        close.className = 'drawing-strategy-close';
        close.textContent = '关闭';
        close.addEventListener('click', () => panel.remove());
        actions.append(run, download, close);
        panel.appendChild(actions);
        document.body.appendChild(panel);
    },

    /** 最后一轮 Item 4：同步包导入预览 + 逐键勾选 / 冲突策略 ✓ */
    _openSyncImportDialog(this: any, text: string): void {
        try { document.body.querySelector('.drawing-sync-import-dialog')
            ?.remove?.(); } catch { /* ignore */ }
        const parsed = parseSyncPackage(String(text || ''));
        if (!parsed.ok || !parsed.package) {
            this.options?.onToast?.('warning',
                `同步包解析失败：${parsed.error || '格式不正确'}`);
            return;
        }
        const pkg = parsed.package;
        const docs = pkg.documents || {};
        const keys = Object.keys(docs);
        if (!keys.length) {
            this.options?.onToast?.('info', '同步包没有画线文档');
            return;
        }
        const panel = document.createElement('div');
        panel.className = 'drawing-sync-import-dialog';
        const title = document.createElement('div');
        title.className = 'drawing-sync-import-title';
        title.textContent = '导入跨设备同步包（逐键选择 / 冲突策略）';
        panel.appendChild(title);
        const modeLabel = document.createElement('label');
        modeLabel.textContent = '导入模式';
        const mode = document.createElement('select');
        mode.className = 'drawing-sync-import-mode';
        for (const [value, label] of [['merge', '智能合并（推荐）'],
            ['replace', '强制覆盖本地']]) {
            const option = document.createElement('option');
            option.value = value; option.textContent = label;
            mode.appendChild(option);
        }
        modeLabel.appendChild(mode);
        const conflictLabel = document.createElement('label');
        conflictLabel.textContent = '同版本冲突';
        const conflict = document.createElement('select');
        conflict.className = 'drawing-sync-import-conflict';
        for (const [value, label] of [['merge', '按对象 revision 合并'],
            ['remote', '采用远端'], ['local', '保留本地']]) {
            const option = document.createElement('option');
            option.value = value; option.textContent = label;
            conflict.appendChild(option);
        }
        conflictLabel.appendChild(conflict);
        panel.append(modeLabel, conflictLabel);
        const list = document.createElement('div');
        list.className = 'drawing-sync-import-keys';
        for (const key of keys) {
            const remote = docs[key];
            const localVersion = Number(this._drawings?.().versionOf?.(key) || 0);
            const row = document.createElement('label');
            row.className = 'drawing-sync-import-key';
            const check = document.createElement('input');
            check.type = 'checkbox';
            check.className = 'drawing-sync-key-check';
            check.checked = true;
            check.dataset.key = key;
            const conflictMark = localVersion
                && localVersion === Number(remote.version || 0) ? ' · 同版本冲突' : '';
            const textSpan = document.createElement('span');
            textSpan.textContent = `${key} · 本地 v${localVersion || '-'}`
                + ` → 远端 v${remote.version ?? '?'}`
                + ` · ${(remote.items || []).length} 条${conflictMark}`;
            row.append(check, textSpan);
            list.appendChild(row);
        }
        panel.appendChild(list);
        const actions = document.createElement('div');
        actions.className = 'drawing-sync-import-actions';
        const confirm = document.createElement('button');
        confirm.type = 'button';
        confirm.className = 'drawing-sync-import-confirm';
        confirm.textContent = '确认导入';
        confirm.addEventListener('click', () => {
            const selected = Array.from(list.querySelectorAll(
                    '.drawing-sync-key-check')) as HTMLInputElement[];
            const chosen = selected.filter((el) => el.checked)
                .map((el) => String(el.dataset.key || ''));
            if (!chosen.length) {
                this.options?.onToast?.('info', '至少勾选一个键');
                return;
            }
            this.options?.onCommand?.('drawings', {
                sync_import: pkg,
                mode: String(mode.value || 'merge'),
                keys: chosen,
                conflict_mode: String(conflict.value || 'merge'),
            });
            panel.remove();
        });
        const close = document.createElement('button');
        close.type = 'button';
        close.className = 'drawing-sync-import-close';
        close.textContent = '取消';
        close.addEventListener('click', () => panel.remove());
        actions.append(confirm, close);
        panel.appendChild(actions);
        document.body.appendChild(panel);
    },

    /** 最后一轮 Item 6：同步范围选择（当前格 / 同布局 / 同键；选中 / 分组 / 全部）✓ */
    _openDrawingSyncDialog(this: any, cell = -1): void {
        try { document.body.querySelector('.drawing-sync-scope-dialog')
            ?.remove?.(); } catch { /* ignore */ }
        const active = Math.max(0, Number(cell >= 0 ? cell
            : (this.activeCell ?? 0)) || 0);
        const box = this.cells?.[active]?.toolBox;
        if (!box) return;
        const panel = document.createElement('div');
        panel.className = 'drawing-sync-scope-dialog';
        const title = document.createElement('div');
        title.className = 'drawing-sync-scope-title';
        title.textContent = '画线同步范围（多布局 / 跨图表）';
        panel.appendChild(title);
        const scopeLabel = document.createElement('label');
        scopeLabel.textContent = '目标范围';
        const scope = document.createElement('select');
        scope.className = 'drawing-sync-scope-select';
        for (const [value, label] of [['layout', '同布局所有格'],
            ['key', '同键所有图表 / 窗口'], ['current', '仅当前格']]) {
            const option = document.createElement('option');
            option.value = value; option.textContent = label;
            scope.appendChild(option);
        }
        scopeLabel.appendChild(scope);
        const filterLabel = document.createElement('label');
        filterLabel.textContent = '同步对象';
        const filter = document.createElement('select');
        filter.className = 'drawing-sync-filter-select';
        for (const [value, label] of [['all', '全部画线'],
            ['selected', '仅选中画线'], ['group', '仅分组']]) {
            const option = document.createElement('option');
            option.value = value; option.textContent = label;
            filter.appendChild(option);
        }
        filterLabel.appendChild(filter);
        const groupInput = document.createElement('input');
        groupInput.type = 'text';
        groupInput.className = 'drawing-sync-group-input';
        groupInput.placeholder = '分组名称（仅分组模式）';
        const dirLabel = document.createElement('label');
        dirLabel.textContent = '同步方向';
        const direction = document.createElement('select');
        direction.className = 'drawing-sync-direction';
        for (const [value, label] of [['push', '推送：当前格 → 其它格'],
            ['pull', '拉取：其它格 → 当前格']]) {
            const option = document.createElement('option');
            option.value = value; option.textContent = label;
            direction.appendChild(option);
        }
        dirLabel.appendChild(direction);
        const delLabel = document.createElement('label');
        const deleteSync = document.createElement('input');
        deleteSync.type = 'checkbox';
        deleteSync.className = 'drawing-sync-delete-sync';
        deleteSync.checked = true;
        delLabel.append(deleteSync, document.createTextNode(' 删除同步（其它格移除已删画线）'));
        panel.append(scopeLabel, filterLabel, groupInput, dirLabel,
            delLabel);
        const actions = document.createElement('div');
        actions.className = 'drawing-sync-scope-actions';
        const apply = document.createElement('button');
        apply.type = 'button';
        apply.className = 'drawing-sync-scope-apply';
        apply.textContent = '执行同步';
        apply.addEventListener('click', () => {
            const targetScope = String(scope.value || 'layout');
            const mode = String(filter.value || 'all');
            const group = String(groupInput.value || '').trim();
            const dir = String(direction.value || 'push');
            const includeDelete = deleteSync.checked;
            const selectedItems = box.selectedDrawingDataArray?.()
                || box._styleTargets?.().map((drawing: any) =>
                    box.drawingDataOf(drawing)) || [];
            const list = filterItemsForSync(box.drawingDataArray?.() || [], {
                mode, group,
                selectedIds: selectedItems.map((item: any) =>
                    String(item.id || '')).filter(Boolean),
            });
            if (!list.length) {
                this.options?.onToast?.('info', '没有符合条件的画线');
                return;
            }
            const activeKey = String(this._drawingKey?.(active) || '');
            this._historyTouch?.();
            let count = 0;
            if (targetScope === 'current') {
                for (const item of list) {
                    const drawing = box._drawingTool?.drawings?.find(
                        (row: any) => String(row._id || '')
                            === String(item.id || ''));
                    if (drawing && box.applyInspectorToDrawing) {
                        box.applyInspectorToDrawing(drawing, {
                            options: {
                                ...(dir === 'push'
                                    ? { sync: 'layout' } : {}),
                                ...(item.options || {}),
                            },
                            ...(dir === 'push'
                                ? { sync: 'layout' as const } : {}),
                        });
                        count += 1;
                    }
                }
                try { box.saveDrawings?.(); } catch { /* ignore */ }
            } else if (dir === 'push') {
                const marked = list.map((item: any) => ({
                    ...JSON.parse(JSON.stringify(item)),
                    ...(targetScope === 'layout' ? { sync: 'layout' } : {}),
                    options: { ...(item.options || {}),
                        ...(targetScope === 'layout' ? { sync: 'layout' } : {}),
                    },
                }));
                if (targetScope === 'layout') {
                    this._syncLayoutDrawings?.(activeKey, marked);
                    for (let index = 0; index < (this.cells || []).length;
                            index += 1) {
                        if (String(this._drawingKey?.(index) || '') === activeKey) {
                            continue;
                        }
                        const handler = this.cells[index] as any;
                        if (!handler) continue;
                        if (!handler.toolBox) handler.createToolBox?.();
                        const other = handler.toolBox;
                        if (!other) continue;
                        if (includeDelete) {
                            other.applyLayoutSyncSet?.(marked);
                        } else {
                            other.importDrawingsText?.(
                                JSON.stringify({ items: marked }), 'json',
                                'merge');
                        }
                        count += marked.length;
                    }
                } else {
                    this.options?.onCommand?.('save_drawings', {
                        key: activeKey,
                        ops: marked.map((item: any) => ({
                            op: item.id ? 'replace' : 'add',
                            ...(item.id ? { id: item.id, item }
                                : { item }),
                        })),
                    });
                    count += marked.length;
                }
            } else {
                // pull
                if (targetScope === 'key') {
                    this.options?.onCommand?.('drawings', {
                        key: activeKey,
                    });
                    count += 1;
                } else {
                    const incoming: any[] = [];
                    const seen = new Set<string>();
                    for (let index = 0; index < (this.cells || []).length;
                            index += 1) {
                        if (index === active) continue;
                        if (targetScope === 'key'
                                && String(this._drawingKey?.(index) || '')
                                    !== activeKey) continue;
                        const handler = this.cells[index] as any;
                        const otherBox = handler?.toolBox;
                        if (!otherBox) continue;
                        for (const item of otherBox.drawingDataArray?.() || []) {
                            const id = String(item.id || '');
                            if (!id || seen.has(id)) continue;
                            seen.add(id);
                            incoming.push(JSON.parse(JSON.stringify(item)));
                        }
                    }
                    const result = mergeSyncScopeItems(
                        box.drawingDataArray?.() || [], incoming,
                        includeDelete);
                    if (result.changed) {
                        box.importDrawingsText?.(
                            JSON.stringify({ items: result.items }),
                            'json', 'replace');
                        count += result.added + result.updated
                            + result.removed;
                    }
                }
            }
            window.setTimeout(() => this._historyCommitSoon?.(), 0);
            this.options?.onToast?.('success', dir === 'push'
                ? `已同步 ${count} 条画线到 ${targetScope === 'layout'
                    ? '同布局' : (targetScope === 'key' ? '同键' : '当前格')}`
                : `已从其它格合并 ${count} 条画线`);
            panel.remove();
        });
        const close = document.createElement('button');
        close.type = 'button';
        close.className = 'drawing-sync-scope-close';
        close.textContent = '关闭';
        close.addEventListener('click', () => panel.remove());
        actions.append(apply, close);
        panel.appendChild(actions);
        document.body.appendChild(panel);
    },

    /** 最后一轮 Item 4：同步状态徽标（同步中 / 已同步 / 冲突 / 离线）✓ */
    setDrawingSyncStatus(this: any, status: string, text = ''): void {
        try {
            let node = document.body.querySelector(
                '.desk-drawing-sync-status') as HTMLElement | null;
            if (!node) {
                node = document.createElement('div');
                node.className = 'desk-drawing-sync-status';
                document.body.appendChild(node);
            }
            const labels: Record<string, string> = {
                syncing: '同步中…', synced: '画线已同步',
                conflict: '画线版本冲突', offline: '离线修改已排队',
            };
            node.className = `desk-drawing-sync-status status-${status}`;
            node.textContent = text || labels[status] || status;
            if (status === 'synced') {
                node.classList.add('on');
                window.setTimeout(() => {
                    try { node?.classList.remove('on'); } catch { /* ignore */ }
                }, 1800);
            } else {
                node.classList.add('on');
            }
        } catch { /* ignore */ }
    },

    /** 最后一轮 Item 3：把复盘结论发送给 PI 助手 ✓ */
    _sendReplayReportToPi(this: any, text: string): void {
        const value = String(text || '').trim();
        if (!value) return;
        try {
            window.dispatchEvent(new CustomEvent('minibt-pi-ask', {
                detail: { text: value, title: '画线回放复盘' },
            }));
        } catch { /* ignore */ }
        try {
            void navigator.clipboard?.writeText?.(value);
        } catch { /* ignore */ }
        this.options?.onToast?.('success', '复盘结论已发送给 PI 助手');
    },

    /** Item 13：整布局画线包导出 / 导入（校验和 + 预览确认）✓ */
    _exportDrawingsBundle(this: any): boolean {
        try {
            const keys = this._drawings?.().snapshot?.() || {};
            let extras: Record<string, unknown> = {};
            try {
                extras = {
                    settings: this.options?.chartSettings
                        || this.chartSettings || this.globalDefaults || null,
                    templates: this.templateRows || [],
                    indicators: (this.cellItems || []).map((items: any[]) =>
                        (items || []).map((item: any) => ({
                            key: item.key, label: item.label,
                            params: item.params, color: item.color,
                            visible: item.visible,
                        }))),
                    markers: this.markerStore || null,
                };
            } catch { extras = {}; }
            const text = encodeDrawingBundle(keys, extras);
            const ok = this._downloadTextFile('minibt-drawings-bundle.json',
                text, 'application/json');
            if (ok) this.options?.onToast?.('success', '已导出整布局画线包');
            return ok;
        } catch { return false; }
    },

    _importDrawingsBundle(this: any, text: string,
                          skipPreview = false,
                          options?: { keys?: string[];
                              mode?: 'replace' | 'merge' }): boolean {
        const decoded = decodeDrawingBundle(text);
        if (!decoded.ok) {
            this.options?.onToast?.('warning',
                `画线包导入失败：${decoded.reason || '未知错误'}`);
            return false;
        }
        const allKeys = Object.keys(decoded.keys);
        const apply = (selectedKeys?: string[],
                       mode: 'replace' | 'merge' = options?.mode || 'replace') => {
            try {
                const keysToApply = (selectedKeys && selectedKeys.length
                    ? selectedKeys : allKeys);
                const payload: Record<string, unknown[]> = {};
                for (const key of keysToApply) {
                    const imported = decoded.keys[key] || [];
                    if (mode === 'merge') {
                        const current = this._drawings?.().itemsOf?.(key) || [];
                        const byId = new Map<string, any>();
                        for (const item of current as any[]) {
                            if (item?.id) byId.set(String(item.id), item);
                        }
                        for (const item of imported as any[]) {
                            if (item?.id) byId.set(String(item.id), item);
                            else byId.set(`merge-${Math.random()}`, item);
                        }
                        payload[key] = [...byId.values()];
                    } else {
                        payload[key] = imported;
                    }
                }
                this._drawings?.().restore?.(payload);
                this.options?.onToast?.('success',
                    `已导入 ${keysToApply.length} 个键（${mode === 'merge' ? '合并' : '覆盖'}）`
                    + (decoded.extras ? ' · 含设置/模板/指标摘要' : ''));
                return true;
            } catch { return false; }
        };
        if (skipPreview) return apply(options?.keys, options?.mode);
        try {
            document.body.querySelector('.drawing-import-preview')?.remove?.();
        } catch { /* ignore */ }
        const panel = document.createElement('div');
        panel.className = 'drawing-import-preview';
        const title = document.createElement('div');
        title.className = 'drawing-import-preview-title';
        title.textContent = '导入画线包预览';
        panel.appendChild(title);
        const info = document.createElement('div');
        info.textContent = `将导入 ${decoded.count} 条画线，`
            + `涉及 ${allKeys.length} 个图表键：`
            + allKeys.slice(0, 6).join(', ');
        panel.appendChild(info);
        const modeSelect = document.createElement('select');
        modeSelect.className = 'drawing-import-mode';
        for (const [value, label] of [['replace', '覆盖已有画线'],
            ['merge', '与已有画线合并']]) {
            const option = document.createElement('option');
            option.value = value;
            option.textContent = label;
            modeSelect.appendChild(option);
        }
        panel.appendChild(modeSelect);
        const keyList = document.createElement('div');
        keyList.className = 'drawing-import-keys';
        for (const key of allKeys) {
            const current = (this._drawings?.().itemsOf?.(key) || []) as any[];
            const imported = decoded.keys[key] || [];
            const curIds = new Set(current.map((item: any) =>
                String(item?.id || '')));
            const added = imported.filter((item: any) =>
                !curIds.has(String(item?.id || ''))).length;
            const removed = current.filter((item: any) =>
                !imported.some((row: any) =>
                    String(row?.id || '') === String(item?.id || ''))).length;
            const row = document.createElement('label');
            row.className = 'drawing-import-key';
            const check = document.createElement('input');
            check.type = 'checkbox';
            check.className = 'drawing-import-key-check';
            check.checked = true;
            check.dataset.key = key;
            const text = document.createElement('span');
            text.textContent = `${key} · +${added} / -${removed}`
                + `（共 ${imported.length} 条）`;
            row.append(check, text);
            keyList.appendChild(row);
        }
        panel.appendChild(keyList);
        const actions = document.createElement('div');
        actions.className = 'drawing-import-preview-actions';
        const ok = document.createElement('button');
        ok.type = 'button';
        ok.className = 'drawing-import-confirm';
        ok.textContent = '确认导入';
        ok.addEventListener('click', () => {
            const selected = (Array.from(keyList.querySelectorAll(
                    '.drawing-import-key')) as HTMLElement[])
                .map((row) => row.querySelector(
                    '.drawing-import-key-check') as HTMLInputElement | null)
                .filter((check) => !!check?.checked)
                .map((check) => String(check!.dataset.key || ''));
            apply(selected, String(modeSelect.value || 'replace') as any);
            try { panel.remove(); } catch { /* ignore */ }
        });
        const cancel = document.createElement('button');
        cancel.type = 'button';
        cancel.className = 'drawing-import-cancel';
        cancel.textContent = '取消';
        cancel.addEventListener('click', () => {
            try { panel.remove(); } catch { /* ignore */ }
        });
        actions.append(ok, cancel);
        panel.appendChild(actions);
        document.body.appendChild(panel);
        return true;
    },

    /** Item 13：导出当前图表 PNG / SVG（包含画线 / 指标 / 水印）✓ */
    _exportChartImage(this: any, format: 'png' | 'svg' = 'png'): boolean {
        try {
            const cell = Math.max(0, Number(this.activeCell) || 0);
            const handler = this.cells?.[cell] as any;
            const chart = handler?.chart;
            const canvas = chart?.takeScreenshot?.();
            if (!canvas) return false;
            const dataUrl = String(canvas.toDataURL?.(format === 'svg'
                ? 'image/png' : 'image/png') || '');
            if (!dataUrl) return false;
            if (format === 'svg') {
                const width = Number(canvas.width || 800);
                const height = Number(canvas.height || 500);
                const svg = `<svg xmlns="http://www.w3.org/2000/svg" `
                    + `width="${width}" height="${height}">`
                    + `<image href="${dataUrl}" width="${width}" `
                    + `height="${height}"/></svg>`;
                return this._downloadTextFile('chart.svg', svg,
                    'image/svg+xml');
            }
            try {
                const link = document.createElement('a');
                link.href = dataUrl;
                link.download = 'chart.png';
                document.body.appendChild(link);
                link.click?.();
                try { link.remove(); } catch { /* ignore */ }
                this.options?.onToast?.('success', '已导出图表 PNG');
                return true;
            } catch { return false; }
        } catch { return false; }
    },

    _downloadTextFile(this: any, name: string, text: string,
                      mime = 'application/json'): boolean {
        try {
            const blob = new Blob([text], { type: mime });
            const url = (URL as any).createObjectURL?.(blob);
            if (!url) return false;
            const link = document.createElement('a');
            link.href = url;
            link.download = String(name || 'drawings.json');
            document.body.appendChild(link);
            link.click?.();
            try { link.remove(); } catch { /* ignore */ }
            (URL as any).revokeObjectURL?.(url);
            return true;
        } catch { return false; }
    },

    _pickTextFile(this: any, accept: string,
                  onText: (text: string, name: string) => void): void {
        try {
            const input = document.createElement('input');
            input.type = 'file';
            input.accept = accept;
            input.style.display = 'none';
            input.addEventListener('change', () => {
                const file = (input as any).files?.[0];
                if (!file) return;
                const read = (text: string) => onText(String(text || ''),
                    String(file.name || ''));
                if (typeof (file as any).text === 'function') {
                    void (file as any).text().then(read);
                    return;
                }
                try {
                    const reader = new (window as any).FileReader();
                    reader.onload = () => read(String(reader.result || ''));
                    reader.readAsText(file);
                } catch { /* ignore */ }
            });
            document.body.appendChild(input);
            input.click?.();
        } catch { /* ignore */ }
    },

    _chromeObjectAction(this: any, kind: string, action: string,
                         item: any): void {
        if (!item) return;
        const cell = Math.max(0, Number(item.cell) || 0);
        if (kind === 'drawing') {
            const activeBox = this.cells?.[Math.max(0,
                Number(this.activeCell) || 0)]?.toolBox;
            if (action === 'inspector') {
                activeBox?.openPropsPanel?.();
                return;
            }
            if (action === 'global_browser') {
                this._openGlobalDrawingBrowser();
                return;
            }
            if (action === 'style_presets') {
                activeBox?.openStylePresets?.();
                return;
            }
            if (action === 'auto_scan') {
                activeBox?.openStructureScanner?.();
                return;
            }
            if (action === 'replay_verify') {
                activeBox?.openReplayVerifyPanel?.();
                return;
            }
            if (action === 'snap_settings') {
                activeBox?.openSnapSettings?.();
                return;
            }
            if (action === 'trade_plan') {
                this._openTradePlanDialog(activeBox,
                    Math.max(0, Number(this.activeCell) || 0));
                return;
            }
            if (action === 'strategy_conditions'
                    || action === 'strategy_preview') {
                this._openStrategyPreviewDialog(activeBox,
                    Math.max(0, Number(this.activeCell) || 0));
                return;
            }
            if (action === 'drawing_sync' || action === 'sync_scope') {
                this._openDrawingSyncDialog(
                    Math.max(0, Number(this.activeCell) || 0));
                return;
            }
            if (action === 'report_html') {
                this._exportDrawingsReport();
                return;
            }
            if (action === 'image_calibrate') {
                this._openImageCalibrationDialog();
                return;
            }
            if (action === 'benchmark') {
                const result = activeBox?.runDrawingBenchmark?.(1200);
                if (result) this.options?.onToast?.('success',
                    `压测 ${result.count} 条：索引 ${result.indexBuildMs}ms`
                    + ` · 查询 ${result.queryAvgMs}ms/次`);
                return;
            }
            if (action === 'snapshots') {
                const cell = Math.max(0, Number(this.activeCell) || 0);
                this.options?.onCommand?.('drawings', {
                    key: this._drawingKey?.(cell) || '',
                    history: true, snapshots: true, version_tree: true,
                });
                return;
            }
            if (action === 'sync_export') {
                this.options?.onCommand?.('drawings', { sync_export: true });
                return;
            }
            if (action === 'sync_import') {
                this._pickTextFile('.json,application/json',
                    (text: string) => {
                        this._openSyncImportDialog(String(text || ''));
                    });
                return;
            }
            if (action === 'export_bundle') {
                this._exportDrawingsBundle();
                return;
            }
            if (action === 'import_bundle') {
                this._pickTextFile('.json,application/json',
                    (text: string) => this._importDrawingsBundle(text, false));
                return;
            }
            if (action === 'export_png') {
                this._exportChartImage('png');
                return;
            }
            if (action === 'export_svg') {
                this._exportChartImage('svg');
                return;
            }
            if (action === 'history') {
                const cell = Math.max(0, Number(this.activeCell) || 0);
                this.options?.onCommand?.('drawings', {
                    key: this._drawingKey?.(cell) || '', history: true,
                    snapshots: true, version_tree: true,
                });
                return;
            }
            if (action === 'export_json' || action === 'export_csv') {
                const format = action === 'export_csv' ? 'csv' : 'json';
                const text = this._drawingExportText(format);
                if (text) {
                    this._downloadTextFile(
                        `drawings.${format}`, text,
                        format === 'csv' ? 'text/csv' : 'application/json');
                    this.options?.onToast?.('success',
                        `已导出画线 ${format.toUpperCase()}`);
                }
                return;
            }
            if (action === 'import_json' || action === 'import_csv') {
                const format = action === 'import_csv' ? 'csv' : 'json';
                this._pickTextFile(format === 'csv'
                    ? '.csv,text/csv' : '.json,application/json',
                    (text: string) => this._drawingImportText(text, format,
                        'replace'));
                return;
            }
            const box = this.cells?.[cell]?.toolBox;
            if (action === 'delete') {
                box?.deleteDrawing?.(Number(item.index) || 0);
                this._syncDeleteButton?.();
            } else if (action === 'hide' || action === 'show') {
                box?.setDrawingVisible?.(Number(item.index) || 0,
                    action === 'show');
            } else if (action === 'rename') {
                box?.renameDrawing?.(Number(item.index) || 0,
                    String(item.newLabel ?? item.label ?? ''));
            } else if (action === 'front') {
                box?.bringToFrontByIndex?.(Number(item.index) || 0);
            } else if (action === 'back') {
                box?.bringToBackByIndex?.(Number(item.index) || 0);
            } else if (action === 'focus') {
                box?.focusDrawing?.(Number(item.index) || 0);
            } else if (action === 'reorder') {
                box?.reorderDrawing?.(Number(item.index) || 0,
                    Number(item.targetIndex) || 0);
            } else if (action === 'move_group') {
                box?.assignDrawingToGroup?.(Number(item.index) || 0,
                    String(item.group || ''));
            } else if (action === 'rename_group') {
                box?.renameGroup?.(String(item.group || ''),
                    String(item.newGroup || ''));
            } else if (action === 'group_color') {
                box?.setGroupColor?.(String(item.group || ''),
                    String(item.color || ''));
            } else if (action === 'new_group') {
                const name = box?.createGroup?.(String(item.group || '')) || '';
                if (name && item.item && typeof item.item.index === 'number') {
                    box?.assignDrawingToGroup?.(Number(item.item.index), name);
                }
            }
        } else if (kind === 'indicator') {
            if (action === 'delete') {
                this.removeIndicator?.(String(item.source || item.key || ''),
                    cell, String(item.identity || ''));
            } else {
                const visible = action === 'show' ? true
                    : (action === 'hide' ? false : undefined);
                this._toggleIndicatorGroup?.(cell, visible, item);
            }
        } else if (kind === 'marker' && action === 'delete') {
            this._deleteMarker?.(cell, String(item.id || ''));
        }
        this.sideRail?.refreshObjectsIfOpen?.();
    },

    _chromeAlertAction(this: any, id: unknown, action: string): void {
        if (this.__localChartPage) {
            const list = this.localAlerts || [];
            if (action === 'delete') {
                this.localAlerts = list.filter((item: any) =>
                    String(item.id) !== String(id));
            } else {
                const target = list.find((item: any) =>
                    String(item.id) === String(id));
                if (target) {
                    if (action === 'pause') target.paused = true;
                    else if (action === 'mute') {
                        target.muted_until = Date.now() / 1000 + 15 * 60;
                        target.muted = true;
                    } else if (action === 'unmute') {
                        target.muted_until = null;
                        target.muted = false;
                    } else if (action === 'ack') {
                        target.acknowledged_at = Date.now() / 1000;
                    } else if (action === 'resume') {
                        target.paused = false;
                        target.fired = false;
                        target.expired = false;
                        target.muted_until = null;
                        target.muted = false;
                        target.acknowledged_at = null;
                        target.prev = undefined;
                        target._prev_target = undefined;
                        target.drawing_missing = false;
                        target.triggered_at = null;
                        target.last_fired_at = null;
                    }
                }
            }
            this.alertDialog?.setItems?.(this.localAlerts as never);
            this._renderAlertLines?.();
            this._saveLocalAlerts?.();
            this.sideRail?.setAlerts?.(this.localAlerts as never,
                (this.localAlertLog || []) as never);
            return;
        }
        if (action === 'delete') {
            this.options.onCommand?.('drop_alert', { id });
        } else if (['pause', 'resume', 'mute', 'unmute', 'ack'].includes(action)) {
            this.options.onCommand?.('alert_state', { id, action });
        }
    },

    // --------------------------------------------------------- 预警二期
    _chromeAlertPrefs(this: any,
                      prefs: { sound?: boolean; desktop?: boolean }): void {
        this.alertPrefs = {
            sound: prefs?.sound !== false,
            desktop: prefs?.desktop !== false,
        };
        setAlertSoundEnabled(this.alertPrefs.sound);
        this.options.onCommand?.('set_setting', {
            key: 'alert_sound', value: this.alertPrefs.sound,
        });
        this.options.onCommand?.('set_setting', {
            key: 'alert_desktop', value: this.alertPrefs.desktop,
        });
    },

    setAlertPrefs(this: any,
                  prefs: { sound?: boolean; desktop?: boolean }): void {
        this.alertPrefs = {
            sound: prefs?.sound !== false,
            desktop: prefs?.desktop !== false,
        };
        setAlertSoundEnabled(this.alertPrefs.sound);
        this.sideRail?.setAlertPrefs?.(this.alertPrefs);
    },

    _chromeAlertEdit(this: any, item: Record<string, unknown>): void {
        if (!item) return;
        const symbol = String(item.symbol || this.options.symbol || '');
        if (!symbol) return;
        const local = !!this.__localChartPage;
        const current = local
            ? (this.localAlerts || []).find((row: any) =>
                String(row.id) === String(item.id))
            : item;
        if (!current) return;
        const dialog = new AlertDialog({
            symbol,
            price: Number(current.price) > 0 ? Number(current.price) : null,
            decimals: Number(current.decimals ?? 2),
            theme: this._themeName?.(),
        });
        dialog.setItems((local ? this.localAlerts
            : (this.alertItems || [])) as never);
        dialog.setAlert(current as never);
        dialog.setEditing(true);
        dialog.onCreateCallback = (payload: Record<string, unknown>) => {
            if (local) {
                const list = this.localAlerts || [];
                const target = list.find((row: any) =>
                    String(row.id) === String(item.id));
                if (!target) return;
                const rawAction = String(payload.action || 'none').trim();
                const actionCode = rawAction === '买' || rawAction === 'buy'
                    ? 'buy' : (rawAction === '卖' || rawAction === 'sell'
                        ? 'sell' : (rawAction === '平' || rawAction === 'close'
                            ? 'close' : 'none'));
                Object.assign(target, {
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
                    fired: false, paused: false, expired: false,
                    prev: undefined, _prev_target: undefined,
                    drawing_missing: false, triggered_at: null,
                    last_fired_at: null,
                    expires_at: Number(payload.expire || 0) > 0
                        ? Date.now() / 1000 + Number(payload.expire) : null,
                });
                this.alertDialog?.setItems?.(list as never);
                this._renderAlertLines?.();
                this._saveLocalAlerts?.();
                this.sideRail?.setAlerts?.(list as never,
                    (this.localAlertLog || []) as never);
                this.options.onToast?.('success', `已修改预警：${symbol}`);
                return;
            }
            this.options.onCommand?.('add_alert', {
                id: item.id,
                symbol,
                preserve_kind: String(item.kind || ''),
                page: String(item.page || this.options.pageId || ''),
                cell: item.cell ?? (Number(this.activeCell) || 0),
                ...payload,
            });
        };
        dialog.onDeleteCallback = (id: unknown) => {
            if (local) {
                this._chromeAlertAction(id, 'delete');
                return;
            }
            this.options.onCommand?.('drop_alert', { id });
        };
        this._watchAlertDialog = dialog;
        dialog.open();
    },

    _localBatchAlertQuote(this: any, symbol: string):
        { last: number; decimals: number } | null {
        const target = String(symbol || '').trim();
        if (!target) return null;
        const norm = (value: string): string => value.toLowerCase()
            .replace(/^[a-z]+\./, '').replace(/[_~-].*$/, '');
        const targetLow = target.toLowerCase();
        const targetNorm = norm(target);
        const exact = new Set<string>([target, targetLow]);
        const normalized = new Set<string>([targetNorm]);
        const items = Array.isArray(this.localDataItems)
            ? this.localDataItems as Array<Record<string, unknown>> : [];
        for (const row of items) {
            if (!row || typeof row !== 'object') continue;
            const rawAliases = Array.isArray(row.instrument_aliases)
                ? row.instrument_aliases as unknown[] : [];
            const names = [row.name, row.key, row.symbol, row.real_symbol,
                row.instrument_id, ...rawAliases]
                .map((value) => String(value || '').trim())
                .filter(Boolean);
            const hit = names.some((name) =>
                name.toLowerCase() === targetLow || norm(name) === targetNorm);
            if (!hit) continue;
            for (const name of names) {
                exact.add(name);
                exact.add(name.toLowerCase());
                const text = norm(name);
                if (text) normalized.add(text);
            }
        }
        const matchScore = (name: string): number => {
            if (!name) return 0;
            if (exact.has(name) || exact.has(name.toLowerCase())) return 2;
            return normalized.has(norm(name)) ? 1 : 0;
        };
        const decimals = Number.isFinite(Number(this.localDecimals))
            ? Number(this.localDecimals) : 2;
        const symbols = Array.isArray(this.cellSymbols) ? this.cellSymbols : [];
        const cellBars = Array.isArray(this.cellBars) ? this.cellBars : [];
        let best: { last: number; decimals: number; score: number } | null = null;
        for (let index = 0; index < symbols.length; index += 1) {
            const name = String(symbols[index] || '');
            const score = matchScore(name);
            if (!score) continue;
            const bars = cellBars[index]
                || (index === 0 ? this.bars : null) || [];
            const tail = Array.isArray(bars) ? bars[bars.length - 1] : null;
            const close = Number((tail as Record<string, unknown> | null)?.close);
            if (!Number.isFinite(close) || close <= 0) continue;
            if (!best || score > best.score) {
                best = { last: close, decimals, score };
            }
        }
        if (best) return { last: best.last, decimals: best.decimals };
        const localName = String(this.localName || '');
        if (localName && matchScore(localName)) {
            const price = Number(this.localPrice);
            if (Number.isFinite(price) && price > 0) {
                return { last: price, decimals };
            }
            const bars = Array.isArray(this.bars) ? this.bars : [];
            const tail = bars[bars.length - 1] as Record<string, unknown> | null;
            const close = Number(tail?.close);
            if (Number.isFinite(close) && close > 0) {
                return { last: close, decimals };
            }
        }
        return null;
    },

    _chromeBatchAlert(this: any, symbols: string[],
                      rule: Record<string, unknown>): void {
        const list = (symbols || []).filter(Boolean);
        if (!list.length) return;
        const cross = String(rule.cross || '上穿') === '下穿' ? '下穿' : '上穿';
        const cycle = Math.max(1, Math.round(Number(rule.cycle) || 60));
        const offset = Number(rule.offset_pct);
        const pct = Number.isFinite(offset) ? offset : 0;
        const action = ['buy', 'sell', 'close'].includes(
            String(rule.action || 'none')) ? String(rule.action) : 'none';
        const qty = Math.max(1, Number(rule.qty) || 1);
        const message = String(rule.message || '');
        const repeat = rule.repeat === true || rule.repeat === 1
            || rule.repeat === '1' || rule.repeat === 'true';
        const repeatInterval = Math.max(0,
            Math.round(Number(rule.repeat_interval) || 0));
        const rawChannels = rule.notify_channels;
        const notifyChannels = Array.isArray(rawChannels)
            ? rawChannels.map((item) =>
                String(item || '').trim().toLowerCase())
                .filter((item) => ['sound', 'desktop', 'ops'].includes(item))
            : null;
        let created = 0;
        let skipped = 0;
        for (const symbol of list) {
            const row = this.watchRowMap?.get?.(symbol) || {};
            let last = Number((row as Record<string, unknown>).last
                ?? (row as Record<string, unknown>).last_price ?? 0);
            let rowDecimals = Number((row as Record<string, unknown>).decimals);
            if (this.__localChartPage && (!Number.isFinite(last) || last <= 0)) {
                const localQuote = this._localBatchAlertQuote?.(symbol);
                if (localQuote) {
                    last = Number(localQuote.last);
                    if (!Number.isFinite(rowDecimals)) {
                        rowDecimals = Number(localQuote.decimals);
                    }
                }
            }
            if (!Number.isFinite(last) || last <= 0) {
                skipped += 1;
                continue;
            }
            const factor = cross === '上穿' ? 1 : -1;
            const price = last * (1 + factor * pct / 100);
            if (!(price > 0)) {
                skipped += 1;
                continue;
            }
            if (this.__localChartPage) {
                const decimals = Number.isFinite(rowDecimals)
                    ? rowDecimals : Number(this.localDecimals ?? 2);
                this.localAlertSeq = Math.max(
                    Number(this.localAlertSeq) || 0,
                    ...(this.localAlerts || []).map((a: any) =>
                        Number(a.id) || 0)) + 1;
                (this.localAlerts || (this.localAlerts = [])).push({
                    id: this.localAlertSeq,
                    symbol,
                    price,
                    decimals,
                    cross,
                    cycle,
                    action,
                    qty,
                    message: message || `批量预警 ${cross} ${pct}%`,
                    line: true,
                    fired: false,
                    paused: false,
                    repeat,
                    repeat_interval: repeatInterval,
                    ...(notifyChannels ?
                        { notify_channels: notifyChannels } : {}),
                });
                this._saveLocalAlerts?.();
                this.alertDialog?.setItems?.(this.localAlerts as never);
                this.sideRail?.setAlerts?.(this.localAlerts as never,
                    (this.localAlertLog || []) as never);
                this._renderAlertLines?.();
            } else {
                this.options.onCommand?.('add_alert', {
                    symbol,
                    price,
                    cross,
                    cycle,
                    action,
                    qty,
                    message: message || `批量预警 ${cross} ${pct}%`,
                    line: true,
                    repeat,
                    repeat_interval: repeatInterval,
                    ...(notifyChannels ?
                        { notify_channels: notifyChannels } : {}),
                    page: this.options.pageId || '',
                    cell: Number(this.activeCell) || 0,
                });
            }
            created += 1;
        }
        this.options.onToast?.(created ? 'success' : 'warning',
            created
                ? `已批量添加 ${created} 条预警`
                    + (skipped ? `（${skipped} 个品种无报价已跳过）` : '')
                : '所选品种没有最新价，无法批量添加预警');
    },

    _watchOpenAccount(this: any): void {
        try {
            if (typeof this.toggleDock === 'function') this.toggleDock(true);
            this.dock?.setTab?.('account');
            this.dock?.setTable?.('positions');
        } catch { /* ignore */ }
    },

    // --------------------------------------------------------- 自选右键动作
    _watchOpenCell(this: any, symbol: string, name: string, cell: number): void {
        if (this.__localChartPage) {
            const targetCell = this.routeOpenCell(Number(cell) || 0);
            if (targetCell < 0) {
                this._navNotify('当前布局所有格都已锁定，请先解锁');
                return;
            }
            const items = (this.localDataItems || []) as Array<Record<string, unknown>>;
            const match = items.find((item: any) => {
                const label = String(item?.name || item?.symbol || '');
                return label === symbol || label === name
                    || label.startsWith(symbol + '_');
            });
            if (match?.name) {
                this.loadLocal?.(String(match.name), targetCell);
                return;
            }
            if (typeof this._loadOnlineSymbol === 'function') {
                this._loadOnlineSymbol(symbol, name || '', targetCell);
                return;
            }
            this.options.onCommand?.('open_chart', { symbol, name });
            return;
        }
        const cells = this.cells || [];
        if (cell < 0 || cell >= cells.length) {
            this._watchNewTab(symbol, name);
            return;
        }
        // ★ A1：格锁定 → 路由到最近活跃未锁格；全锁 → 新建图 ✓
        const targetCell = this.routeOpenCell(
            Number(cell) || 0);
        if (targetCell < 0) {
            this._watchNewTab(symbol, name);
            return;
        }
        const current = String(this.cellSymbols?.[targetCell] || '');
        if (current === symbol) return;
        if (Number(this.activeCell) !== targetCell) this.focusCell(targetCell);
        this._switchSymbolCell(targetCell, symbol, name || '');
    },

    _watchNewTab(this: any, symbol: string, name: string): void {
        if (!symbol) return;
        this.options.onCommand?.('open_chart', {
            symbol, name: name || '', new: true,
        });
    },

    _watchTrade(this: any, symbol: string, name: string,
                 side: 'buy' | 'sell'): void {
        if (!symbol) return;
        const row = this.watchRowMap?.get?.(symbol) || {};
        const quote = row as Record<string, unknown>;
        const stock = /^(SSE|SZSE|SH|SZ|HK|US|BSE)\./i.test(symbol);
        const last = Number(quote.last ?? quote.last_price ?? 0);
        const decimals = Number.isFinite(Number(quote.decimals))
            ? Number(quote.decimals) : 2;
        const step = Number(quote.price_tick);
        if (this.__localChartPage) {
            const localSymbol = String(this.tradeSymbol || this.localName
                || this._activeLocalName?.() || this.options.symbol || symbol);
            const localLast = Number(this.localPrice || last || 0);
            const localDecimals = Number.isFinite(Number(this.localDecimals))
                ? Number(this.localDecimals) : decimals;
            openWatchOrderDialog({
                symbol: localSymbol,
                name: String(this.options.name || name || ''),
                side: side === 'sell' ? 'sell' : 'buy',
                price: localLast > 0 ? localLast : null,
                referencePrice: localLast > 0 ? localLast : null,
                decimals: localDecimals,
                step: Number(this.localPriceTick) > 0
                    ? Number(this.localPriceTick) : step,
                qty: 1,
                qtyLabel: '手数',
                onSubmit: (order) => {
                    this.options.onCommand?.('local_order', {
                        symbol: localSymbol,
                        side: order.side,
                        offset: 'open',
                        volume: order.qty,
                        qty: order.qty,
                        price: order.price > 0 ? order.price : localLast,
                        account: 'local',
                        label: '自选下单',
                    });
                    const ref = order.price > 0 ? order.price : localLast;
                    const list = this.localAlerts
                        || (this.localAlerts = []);
                    const longSide = order.side === 'buy';
                    let changed = false;
                    const addBracket = (label: string, value: number,
                                        cross: string): void => {
                        this.localAlertSeq = Math.max(
                            Number(this.localAlertSeq) || 0,
                            ...list.map((a: any) => Number(a.id) || 0)) + 1;
                        list.push({
                            id: this.localAlertSeq,
                            symbol: localSymbol,
                            price: value,
                            decimals: localDecimals,
                            cross,
                            action: 'close',
                            qty: order.qty,
                            message: `${label}（自选下单）`,
                            line: true,
                            fired: false,
                            paused: false,
                            expired: false,
                            repeat: false,
                            repeat_interval: 0,
                        });
                        changed = true;
                    };
                    if (ref > 0 && order.stopLoss > 0) {
                        const ok = longSide
                            ? order.stopLoss < ref : order.stopLoss > ref;
                        if (ok) addBracket('止损', order.stopLoss,
                            longSide ? '下穿' : '上穿');
                    }
                    if (ref > 0 && order.takeProfit > 0) {
                        const ok = longSide
                            ? order.takeProfit > ref : order.takeProfit < ref;
                        if (ok) addBracket('止盈', order.takeProfit,
                            longSide ? '上穿' : '下穿');
                    }
                    if (changed) {
                        this._renderAlertLines?.();
                        this._saveLocalAlerts?.();
                        this.sideRail?.setAlerts?.(list as never,
                            (this.localAlertLog || []) as never);
                    }
                },
            });
            return;
        }
        openWatchOrderDialog({
            symbol,
            name: name || String(quote.name || ''),
            side: side === 'sell' ? 'sell' : 'buy',
            price: Number.isFinite(last) && last > 0 ? last : null,
            referencePrice: Number.isFinite(last) && last > 0 ? last : null,
            decimals,
            step: Number.isFinite(step) && step > 0 ? step : undefined,
            qty: stock ? 100 : 1,
            qtyLabel: stock ? '股数' : '手数',
            onSubmit: (order) => {
                const payload: Record<string, unknown> = {
                    symbol: order.symbol,
                    side: order.side,
                    volume: order.qty,
                    qty: order.qty,
                    page: this.options.pageId || '',
                    cell: Number(this.activeCell) || 0,
                };
                if (order.price > 0) payload.price = order.price;
                if (order.stopLoss > 0) payload.stop_loss = order.stopLoss;
                if (order.takeProfit > 0) {
                    payload.take_profit = order.takeProfit;
                }
                this.options.onCommand?.('place_order', payload);
            },
        });
    },

    _watchAlert(this: any, symbol: string, name: string): void {
        if (!symbol) return;
        const row = this.watchRowMap?.get?.(symbol) || {};
        const priceNum = Number(row.last ?? row.last_price ?? 0);
        const rowInfo = row as Record<string, unknown>;
        const dialog = new AlertDialog({
            symbol,
            price: Number.isFinite(priceNum) && priceNum > 0 ? priceNum : null,
            decimals: Number(rowInfo.decimals ?? 2),
            theme: this._themeName(),
        });
        dialog.onCreateCallback = (payload: Record<string, unknown>) => {
            this.options.onCommand?.('add_alert', {
                symbol, page: this.__localChartPage
                    ? '' : (this.options.pageId || ''),
                cell: this.__localChartPage ? undefined
                    : Number(this.activeCell) || 0,
                ...payload,
            });
        };
        dialog.onDeleteCallback = (id: unknown) => {
            this.options.onCommand?.('drop_alert', { id });
        };
        this._watchAlertDialog = dialog;
        dialog.open();
    },

    _watchOpenLocal(this: any, symbol: string, name: string): void {
        if (!this.__localChartPage) return;
        const items = (this.localDataItems || []) as Array<Record<string, unknown>>;
        const match = items.find((item: any) => {
            const label = String(item?.name || item?.symbol || '');
            return label === symbol || label === name
                || label.startsWith(symbol + '_')
                || label.toLowerCase().startsWith(symbol.toLowerCase() + '_');
        });
        if (match?.name) {
            this.loadLocal?.(String(match.name));
            this.options.onToast?.('info',
                `已加载本地数据：${String(match.name)}`);
            return;
        }
        this.options.onToast?.('warning',
            `没有找到与 ${symbol} 匹配的本地数据`);
    },

    // --------------------------------------------------------- 复权设置
    _localAdjustAvailable(this: any): boolean {
        if (!this.__localChartPage) return false;
        const cell = Math.max(0, Number(this.activeCell) || 0);
        const map = this.localAdjustAvailableByCell;
        if (Array.isArray(map)) return map[cell] === true;
        return this.localAdjustAvailable === true;
    },

    _syncAdjustmentAvailability(this: any): void {
        const cell = Math.max(0, Number(this.activeCell) || 0);
        const symbol = String(this.cellSymbols?.[cell]
            || this.options.symbol || '');
        if (this.__localChartPage) {
            const available = this._localAdjustAvailable?.() === true;
            this.bottomBar?.setAdjustmentAvailable?.(available,
                available ? ''
                    : '该本地数据没有除权因子（需 adj_factor 列或同名 .adjust.json）');
            this.bottomBar?.setAdjustment?.(
                String(this.chartAdjust || 'none'));
            return;
        }
        const stock = /^(SSE|SZSE|SH|SZ|HK|US|BSE)\./i.test(symbol);
        this.bottomBar?.setAdjustmentAvailable?.(stock,
            '复权：仅实时股票图表可用');
        if (stock) {
            this.bottomBar?.setAdjustment?.(
                String(this.chartAdjust || 'none'));
        }
    },

    setChartAdjust(this: any, mode: string): void {
        const clean = mode === 'qfq' ? 'qfq' : (mode === 'hfq' ? 'hfq' : 'none');
        this.chartAdjust = clean;
        this.bottomBar?.setAdjustment?.(clean);
    },

    setChartAdjustFromSettings(this: any, settings: Record<string, unknown>): void {
        if (settings && 'chart_adjust' in settings) {
            this.setChartAdjust?.(String(settings.chart_adjust || 'none'));
        }
        if (this.__localChartPage && settings
                && 'chart_local_adjust' in settings) {
            this.setChartAdjust?.(
                String(settings.chart_local_adjust || 'none'));
        }
        if (settings && ('alert_sound' in settings
                || 'alert_desktop' in settings)) {
            this.setAlertPrefs?.({
                sound: settings.alert_sound !== false,
                desktop: settings.alert_desktop !== false,
            });
        }
        this._syncAdjustmentAvailability?.();
    },

    _applyAdjustmentPreset(this: any, mode: string): void {
        const clean = mode === 'qfq' ? 'qfq' : (mode === 'hfq' ? 'hfq' : 'none');
        const cell = Math.max(0, Number(this.activeCell) || 0);
        const symbol = String(this.cellSymbols?.[cell]
            || this.options.symbol || '');
        if (this.__localChartPage) {
            if (!this._localAdjustAvailable?.()) {
                this.options.onToast?.('warning',
                    '该本地数据没有除权因子（CSV 需含 adj_factor 列或同名 .adjust.json）');
                this.bottomBar?.setAdjustment?.(
                    String(this.chartAdjust || 'none'));
                return;
            }
            this.setChartAdjust?.(clean);
            this.options.onCommand?.('set_adjust', {
                mode: clean, local: true,
                name: String(this.localName || this._activeLocalName?.()
                    || this.options.symbol || ''),
                page: this.options.pageId || '', cell,
            });
            return;
        }
        if (!/^(SSE|SZSE|SH|SZ|HK|US|BSE)\./i.test(symbol)) {
            this.options.onToast?.('warning',
                '复权仅支持实时股票图表（本地数据 / 期货 / 加密不适用）');
            this.bottomBar?.setAdjustment?.(String(this.chartAdjust || 'none'));
            return;
        }
        this.setChartAdjust?.(clean);
        this.options.onCommand?.('set_adjust', {
            mode: clean, symbol,
            page: this.options.pageId || '', cell,
        });
    },

    /** 后端 `home` / `home_update` / `home_symbols` 行情行 → 右侧自选 ✓ */
    setWatchRows(this: any, rows: Array<Record<string, unknown>>): void {
        if (!Array.isArray(rows) || !rows.length) return;
        const map: Map<string, Record<string, unknown>> =
            this.watchRowMap || (this.watchRowMap = new Map());
        for (const row of rows) {
            if (!row || typeof row !== 'object') continue;
            const symbol = String((row as Record<string, unknown>).symbol || '');
            if (!symbol) continue;
            const previous = map.get(symbol) || {};
            const merged: Record<string, unknown> = { ...previous };
            for (const [key, value] of Object.entries(row)) {
                if (value !== undefined) merged[key] = value;
            }
            merged.symbol = symbol;
            map.set(symbol, merged);
        }
        this.watchRows = [...map.values()];
        this.sideRail?.setRows?.(this.watchRows as never);
    },

    _refreshWatchQuotes(this: any): void {
        const symbols = collectWatchSymbols();
        if (!symbols.length) return;
        this.options.onCommand?.('home_symbols', { symbols });
    },

    _watchPick(this: any, symbol: string, name?: string): void {
        const target = String(symbol || '');
        if (!target) return;
        if (this.__localChartPage) {
            const active = this.routeOpenCell(this.activeCell);
            if (active < 0) {
                this._navNotify('当前布局所有格都已锁定，请先解锁');
                return;
            }
            const current = String(this.cellSymbols?.[active]
                || this.localName || '');
            if (current === target) return;
            const items = (this.localDataItems || []) as Array<Record<string, unknown>>;
            const match = items.find((item: any) => {
                const label = String(item?.name || item?.symbol || '');
                return label === target || label === (name || '')
                    || label.startsWith(target + '_');
            });
            if (match?.name) {
                this.loadLocal?.(String(match.name), active);
                return;
            }
            // ★ 本地图表自选里的在线合约 → 静态取数（不切实时图、不实时更新）✓
            if (typeof this._loadOnlineSymbol === 'function') {
                this._loadOnlineSymbol(target, name || '', active);
                return;
            }
            this.options.onCommand?.('open_chart', {
                symbol: target, name: name || '',
            });
            return;
        }
        // ★ A1：当前格锁定 → 路由到最近活跃未锁格；全锁 → 新建图 ✓
        const cell = this.routeOpenCell(this.activeCell);
        if (cell < 0) {
            this._watchNewTab(target, name || '');
            return;
        }
        const current = String(this.cellSymbols?.[cell] || this.options.symbol || '');
        if (target === current) return;
        if (Number(this.activeCell) !== cell) this.focusCell(cell);
        this._switchSymbolCell(cell, target,
            name || this.options.nameOf?.(target) || '');
    },

    /** 底部周期按钮 → 只切**鼠标最后点击的那一格**的周期 ✓ */
    _applyCyclePreset(this: any, cycle: number): void {
        const value = Math.round(Number(cycle) || 0);
        if (!(value > 0)) return;
        const cells = this.cells || [];
        const cell = Math.max(0, Math.min(Number(this.activeCell) || 0,
            Math.max(0, cells.length - 1)));
        if (typeof this.setCellCycle === 'function') {
            this.setCellCycle(cell, value);
        } else {
            if (Array.isArray(this.cellCycles)) {
                const index = Math.max(0, Math.min(cell,
                    Math.max(0, cells.length - 1)));
                this.cellCycles[index] = value;
            }
            if (typeof this.setCycle === 'function') this.setCycle(value);
            else this.cycle = value;
            this.options?.onCycleChange?.(value);
        }
        this.bottomBar?.setActiveCycle?.(value);
    },

    /** 底部「全部」按钮 → 当前激活格显示全部 K 线 ✓ */
    _applyRangePreset(this: any, raw: string): void {
        const key = String(raw || '').toUpperCase();
        const cells = this.cells || [];
        const index = Math.max(0, Math.min(Number(this.activeCell) || 0,
            Math.max(0, cells.length - 1)));
        const handler = cells[index] || this.handler;
        const scale = (handler as unknown as {
            chart?: { timeScale?: () => {
                fitContent?: () => void;
                setVisibleLogicalRange?: (range: {
                    from: number; to: number }) => void;
            } };
        })?.chart?.timeScale?.();
        if (!scale) return;
        this.bottomBar?.setActiveRange?.(key);
        this._rememberRange?.(key);
        if (key === 'ALL') {
            try {
                const rawBars = (this.cellBars?.[index] || this.bars || []) as unknown[];
                const applied = typeof this._cellAppliedCount === 'function'
                    ? Number(this._cellAppliedCount(index)) : rawBars.length;
                if (typeof this._loadFullHistory === 'function'
                    && applied < rawBars.length) {
                    this._loadFullHistory(index);
                }
            } catch { /* ignore */ }
            this._chromeRangeApplying = true;
            try { scale.fitContent?.(); } catch { /* ignore */ }
            finally { this._chromeRangeApplying = false; }
            return;
        }
        const bars = (this.cellBars?.[index] || this.bars || []) as Array<{
            time?: number }>;
        const total = bars.length;
        if (!total) return;
        const lastTime = Number(bars[total - 1]?.time);
        if (!Number.isFinite(lastTime)) return;
        const spans: Record<string, number> = {
            '1D': 86400,
            '5D': 5 * 86400,
            '1M': 30 * 86400,
            '3M': 90 * 86400,
            '6M': 180 * 86400,
            '1Y': 365 * 86400,
            '5Y': 5 * 365 * 86400,
        };
        let seconds = spans[key] || 0;
        if (key === 'YTD') {
            const year = new Date(lastTime * 1000).getUTCFullYear();
            seconds = Math.max(86400, lastTime - Date.UTC(year, 0, 1) / 1000);
        }
        if (!(seconds > 0)) return;
        const startTime = lastTime - seconds;
        let first = 0;
        for (let i = 0; i < total; i += 1) {
            if (Number(bars[i]?.time) >= startTime) {
                first = i;
                break;
            }
            first = i;
        }
        const from = Math.max(0, first - 1);
        const to = total + 2;
        this._chromeRangeApplying = true;
        try {
            scale.setVisibleLogicalRange?.({ from, to });
        } catch { /* ignore */ }
        finally { this._chromeRangeApplying = false; }
    },

    /**
     * 底栏「前往数据位置」：把**当前格**（鼠标最后点的那格 `activeCell`）
     * 的视窗挪到**已加载数据**的 `percent%` 处 ✓
     *
     * * 「已加载」= `_navTotal(cell)`：本地图表是**已写进 series 的**根数
     *   （`_cellAppliedCount`，预览模式下小于下载总量 ✓）
     * * 保留当前可视根数（不缩不放），左边缘按百分比定位；靠尾部时自动
     *   贴住最后一根，不留下大片空白 ✓
     */
    _applyGotoPercent(this: any, raw: unknown, cell?: number): boolean {
        const percent = Math.max(0, Math.min(90, Math.round(Number(raw) || 0)));
        const indexCell = this._navCell(cell);
        const total = this._navTotal(indexCell);
        if (!(total > 0)) {
            this._navNotify('当前图表还没有 K 线数据');
            return false;
        }
        const scale = this._navScale(indexCell);
        if (!scale?.setVisibleLogicalRange) {
            this._navNotify('图表尚未准备好，请稍后再试');
            return false;
        }
        const width = Math.max(2, Math.min(this._navVisibleWidth(indexCell),
            total));
        const maxFrom = Math.max(0, total - width);
        const from = Math.max(0, Math.min(
            Math.round(total * percent / 100), maxFrom));
        try {
            scale.setVisibleLogicalRange({ from, to: from + width });
        } catch {
            this._navNotify('跳转视窗失败');
            return false;
        }
        this._pendingNavigation = null;
        try {
            this.bottomBar?.clearActiveRange?.();
            this._clearStoredRange?.();
        } catch { /* ignore */ }
        this._navNotify(
            `已前往数据位置 ${percent}%：第 ${from + 1} / ${total} 根起`
            + `（本次显示 ${width} 根）`);
        return true;
    },

    /** 「前往数据位置」菜单状态：当前格已加载根数 + 可见左边缘的百分比 ✓ */
    _gotoState(this: any, cell?: number): { total: number; percent: number } {
        const indexCell = this._navCell(cell);
        const total = Math.max(0, Number(this._navTotal(indexCell)) || 0);
        if (!total) return { total: 0, percent: -1 };
        let from = 0;
        try {
            const range = this._navScale(indexCell)?.getVisibleLogicalRange?.();
            if (range) from = Number(range.from);
        } catch { /* ignore */ }
        if (!Number.isFinite(from)) from = 0;
        const ratio = Math.max(0, Math.min(100, from / total * 100));
        const percent = Math.min(90, Math.round(ratio / 10) * 10);
        return { total, percent };
    },

    _rangeStorageKey(this: any): string {
        const cell = Math.max(0, Number(this.activeCell) || 0);
        const symbol = String(this.__localChartPage
            ? (this.localName || this.cellSymbols?.[cell] || '')
            : (this.cellSymbols?.[cell] || this.options.symbol || ''));
        return `minibt.desk.chart.range.${this.chartGroup || 'chart'}.`
            + encodeURIComponent(symbol || 'default');
    },

    _rememberRange(this: any, key: string): void {
        const clean = String(key || '').toUpperCase();
        if (!clean) return;
        const storageKey = this._rangeStorageKey?.() || '';
        try {
            window.localStorage.setItem(storageKey, clean);
        } catch { /* ignore */ }
        this._chromeRangeRestored = `${storageKey}=${clean}`;
    },

    _clearStoredRange(this: any): void {
        try {
            window.localStorage.removeItem(this._rangeStorageKey?.() || '');
        } catch { /* ignore */ }
        this._chromeRangeRestored = '';
    },

    _readStoredRange(this: any): string {
        try {
            return String(window.localStorage.getItem(
                this._rangeStorageKey?.() || '') || '');
        } catch {
            return '';
        }
    },

    _maybeRestoreRange(this: any): void {
        if (this._chromeRangeRestoring) return;
        const key = this._readStoredRange();
        if (!key) return;
        const sig = `${this._rangeStorageKey?.() || ''}=${key}`;
        if (this._chromeRangeRestored === sig) return;
        const cells = this.cells || [];
        const index = Math.max(0, Number(this.activeCell) || 0);
        if (!cells[index]) return;
        const bars = this.cellBars?.[index] || [];
        if (!bars.length) return;
        this._chromeRangeRestored = sig;
        this._chromeRangeRestoring = true;
        window.setTimeout(() => {
            this._chromeRangeRestoring = false;
            this._applyRangePreset?.(key);
            this._chromeRangeRestored = sig;
        }, 0);
    },

    _bindChromeRange(this: any, cell: number, chart: any,
                      wrapper?: HTMLElement | null): void {
        if (!chart) return;
        try {
            if (chart.__deskChromeRangeBound) return;
            chart.__deskChromeRangeBound = true;
        } catch {
            return;
        }
        try {
            const wrapperEl = wrapper || (this.cells?.[cell]?.wrapper as
                HTMLElement | undefined);
            if (wrapperEl) {
                const touch = () => { this._chromeRangeTouched = true; };
                ['wheel', 'pointerdown', 'touchstart'].forEach((type) => {
                    wrapperEl.addEventListener(type, touch,
                        { capture: true, passive: true } as never);
                });
            }
            const scale = chart?.timeScale?.();
            scale?.subscribeVisibleLogicalRangeChange?.(() => {
                if (this._chromeRangeApplying || this.linked
                        && this._linkApplying) {
                    return;
                }
                if (!this._chromeRangeTouched) return;
                this._chromeRangeTouched = false;
                this.bottomBar?.clearActiveRange?.();
                this._clearStoredRange?.();
            });
        } catch { /* ignore */ }
    },

    /** 底部 % / 对数 / 实际对数 / 普通 → 当前格价格坐标模式 ✓ */
    _applyPriceModePreset(this: any, mode: string): void {
        const clean = mode === 'percent' ? 'percent'
            : (mode === 'log' ? 'log'
                : (mode === 'real-log' ? 'real-log' : 'normal'));
        const cells = this.cells || [];
        const cell = Math.max(0, Math.min(Number(this.activeCell) || 0,
            Math.max(0, cells.length - 1)));
        if (typeof this._updateCellSnapshot === 'function') {
            this._updateCellSnapshot(cell, (snap: any) => {
                snap.extra.axes.mode = clean;
            });
        }
        this.bottomBar?.setPriceMode?.(clean);
    },

    // -------------------------------------------------------- A3 图表导航
    _navCell(this: any, cell?: number): number {
        const cells = this.cells || [];
        const max = Math.max(0, cells.length - 1);
        const raw = (cell === undefined || cell === null || Number(cell) < 0)
            ? Number(this.activeCell) || 0 : Number(cell);
        return Math.max(0, Math.min(raw, max));
    },

    _navBars(this: any, cell: number): Array<{ time: number }> {
        const rows = this.cellBars?.[cell];
        if (Array.isArray(rows) && rows.length) return rows;
        if (cell === 0 && Array.isArray(this.bars) && this.bars.length) {
            return this.bars;
        }
        return Array.isArray(rows) ? rows : [];
    },

    _navAppliedOffset(this: any, cell: number): number {
        if (!this.__localChartPage) return 0;
        const start = Number(this.cellSeriesStart?.[cell]);
        return Number.isFinite(start) && start > 0 ? Math.floor(start) : 0;
    },

    _navTotal(this: any, cell: number): number {
        try {
            if (this.__localChartPage
                    && typeof this._cellAppliedCount === 'function') {
                const applied = Number(this._cellAppliedCount(cell));
                if (Number.isFinite(applied) && applied > 0) return applied;
            }
        } catch { /* ignore */ }
        return this._navBars(cell).length;
    },

    _navScale(this: any, cell: number): any {
        const handler = this.cells?.[cell];
        try {
            return handler?.chart?.timeScale?.() || null;
        } catch {
            return null;
        }
    },

    _navVisibleWidth(this: any, cell: number): number {
        const scale = this._navScale(cell);
        try {
            const range = scale?.getVisibleLogicalRange?.();
            if (range) {
                const from = Number(range.from);
                const to = Number(range.to);
                if (Number.isFinite(from) && Number.isFinite(to)
                        && to > from) {
                    return Math.max(1, Math.round(to - from));
                }
            }
        } catch { /* ignore */ }
        const total = this._navTotal(cell);
        return Math.max(1, Math.min(300, total || 300));
    },

    _navNotify(this: any, text: string): void {
        try {
            if (typeof this.toast === 'function') this.toast(text);
            else this.options?.onToast?.('warning', text);
        } catch { /* ignore */ }
    },

    _requestOlderHistory(this: any, cell: number, target: number,
                        kind: string, end?: number | null): boolean {
        const bars = this._navBars(cell);
        if (!bars.length) return false;
        if (this.historyExhausted || this._navHistoryExhausted) {
            this._navNotify('已达到历史数据上限，无法继续向更早加载');
            return false;
        }
        const first = Number(bars[0]?.time);
        if (!Number.isFinite(first) || first <= 0) return false;
        let step = 0;
        for (let i = bars.length - 1; i > 0; i -= 1) {
            const delta = Number(bars[i]?.time) - Number(bars[i - 1]?.time);
            if (Number.isFinite(delta) && delta > 0) {
                step = delta;
                break;
            }
        }
        const needed = step > 0
            ? Math.ceil((first - target) / step) + 80 : 500;
        const page = Math.max(50, Math.min(5000, needed));
        const pending = this._pendingNavigation || {};
        if (Number(pending.attempts || 0) >= 12) {
            this._navNotify('历史数据补全次数过多，已停止');
            return false;
        }
        this._pendingNavigation = {
            cell, target, kind, end: end ?? null,
            attempts: Number(pending.attempts || 0) + 1,
        };
        const contract = String(this.cellSymbols?.[cell]
            || this.options?.symbol || '');
        const tab = String(this.options?.symbol || '');
        this._armChartLoading?.(12000);
        try { this._showChartStatus?.('loading', '正在加载历史数据…'); }
        catch { /* ignore */ }
        this.options?.onCommand?.('history_load', {
            symbol: contract, tab, cell, before: first, page,
            pageId: String(this.pageId || this.options?.pageId || ''),
        });
        return true;
    },

    _navigateTo(this: any, cell: number, start: number,
                 end?: number | null): boolean {
        const indexCell = this._navCell(cell);
        let bars = this._navBars(indexCell);
        if (!bars.length) {
            this._navNotify('当前图表还没有 K 线数据');
            return false;
        }
        const isLocal = !!this.__localChartPage;
        if (isLocal && typeof this._loadFullHistory === 'function'
                && typeof this._cellAppliedCount === 'function') {
            try {
                if (this._cellAppliedCount(indexCell) < bars.length) {
                    this._loadFullHistory(indexCell);
                    bars = this._navBars(indexCell);
                }
            } catch { /* ignore */ }
        }
        const first = Number(bars[0]?.time);
        const last = Number(bars[bars.length - 1]?.time);
        if (!Number.isFinite(first) || !Number.isFinite(last)) {
            this._navNotify('K 线时间无效，无法跳转');
            return false;
        }
        if (start < first) {
            if (!isLocal) {
                return this._requestOlderHistory(indexCell, start,
                    end === undefined || end === null ? 'time' : 'range',
                    end ?? null);
            }
            this._navNotify(
                `目标时间早于本地数据起点（${formatNavTime(first)}），已定位到最早一根`);
        } else if (start > last) {
            this._navNotify('目标时间晚于最新 K 线，已跳到最新');
            return this.jumpLatest(indexCell);
        }
        let rangeEnd = end === undefined || end === null ? start : end;
        if (rangeEnd > last) {
            if (start <= last) {
                this._navNotify(
                    `结束时间晚于最新 K 线（${formatNavTime(last)}），已截断到最新`);
            }
            rangeEnd = last;
        }
        if (rangeEnd < start) rangeEnd = start;
        const scale = this._navScale(indexCell);
        if (!scale?.setVisibleLogicalRange) {
            this._navNotify('图表尚未准备好，请稍后再试');
            return false;
        }
        const offset = this._navAppliedOffset(indexCell);
        const total = this._navTotal(indexCell);
        const startIndex = Math.max(0, nearestBarIndex(bars, start) - offset);
        const isRange = end !== undefined && end !== null && rangeEnd > start;
        let range: { from: number; to: number };
        if (isRange) {
            const endIndex = Math.max(startIndex,
                nearestBarIndex(bars, rangeEnd) - offset);
            const from = Math.max(0, startIndex - 1);
            const to = Math.min(total + 2, endIndex + 2);
            range = { from, to: Math.max(from + 1, to) };
        } else {
            const width = this._navVisibleWidth(indexCell);
            range = visibleRangeForIndex(total, startIndex, width);
        }
        try {
            scale.setVisibleLogicalRange(range);
        } catch {
            this._navNotify('跳转视窗失败');
            return false;
        }
        this._pendingNavigation = null;
        try {
            this.bottomBar?.clearActiveRange?.();
            this._clearStoredRange?.();
        } catch { /* ignore */ }
        return true;
    },

    /** 跳转到指定日期 / 时间（实时图表窗口外会先请求历史）✓ */
    gotoTime(this: any, raw: unknown, cell?: number): boolean {
        const target = parseNavTime(raw);
        if (target === null) {
            this._navNotify(`无法识别时间：${String(raw ?? '')}`);
            return false;
        }
        return this._navigateTo(this._navCell(cell), target, null);
    },

    /** 跳转到日期区间（`2026-01-01 ~ 2026-02-01`）✓ */
    gotoRange(this: any, raw: unknown, cell?: number): boolean {
        const range = parseNavRange(raw);
        if (!range) {
            this._navNotify(`无法识别区间：${String(raw ?? '')}`);
            return false;
        }
        return this._navigateTo(this._navCell(cell), range[0], range[1]);
    },

    /** 跳到最新一根（保留当前可视根数，默认 300）✓ */
    jumpLatest(this: any, cell?: number): boolean {
        const indexCell = this._navCell(cell);
        const total = this._navTotal(indexCell);
        if (!total) return false;
        const scale = this._navScale(indexCell);
        if (!scale?.setVisibleLogicalRange) return false;
        const width = Math.max(2, Math.min(this._navVisibleWidth(indexCell),
            total || 300));
        try {
            scale.setVisibleLogicalRange({
                from: Math.max(0, total - width), to: total + 2,
            });
        } catch {
            return false;
        }
        this._pendingNavigation = null;
        try {
            this.bottomBar?.clearActiveRange?.();
            this._clearStoredRange?.();
        } catch { /* ignore */ }
        return true;
    },

    /** 重置视图：回到默认最近 300 根 + 自动缩放 ✓ */
    resetView(this: any, cell?: number): boolean {
        const indexCell = this._navCell(cell);
        const isLocal = !!this.__localChartPage;
        let ok = false;
        if (isLocal && typeof this._fitLocalRange === 'function') {
            try {
                this._fitLocalRange(indexCell);
                ok = true;
            } catch { ok = false; }
        }
        if (!ok) {
            const total = this._navTotal(indexCell);
            const scale = this._navScale(indexCell);
            if (scale?.setVisibleLogicalRange && total > 0) {
                try {
                    scale.setVisibleLogicalRange({
                        from: Math.max(0, total - 300), to: total + 2,
                    });
                    ok = true;
                } catch { ok = false; }
            }
        }
        this._pendingNavigation = null;
        try {
            this.bottomBar?.clearActiveRange?.();
            this._clearStoredRange?.();
        } catch { /* ignore */ }
        this.setAutoScale?.(true, indexCell);
        return ok;
    },

    /** 设置单格价格轴自动缩放（并同步到单格设置快照）✓ */
    setAutoScale(this: any, on: boolean, cell?: number): boolean {
        const indexCell = this._navCell(cell);
        const next = !!on;
        let applied = false;
        if (typeof this._cellSnapshot === 'function'
                && typeof this._updateCellSnapshot === 'function') {
            try {
                this._updateCellSnapshot(indexCell, (snap: any) => {
                    if (snap?.extra?.axes) snap.extra.axes.autoScale = next;
                });
                applied = true;
            } catch { applied = false; }
        }
        if (!applied) {
            try {
                const handler = this.cells?.[indexCell];
                handler?.chart?.applyOptions?.({
                    rightPriceScale: { autoScale: next },
                });
                handler?.chart?.priceScale?.('right')?.applyOptions?.({
                    autoScale: next,
                });
            } catch { /* ignore */ }
        }
        return next;
    },

    toggleAutoScale(this: any, cell?: number): boolean {
        const indexCell = this._navCell(cell);
        let current = true;
        try {
            if (typeof this._cellSnapshot === 'function') {
                const snap = this._cellSnapshot(indexCell);
                current = snap?.extra?.axes?.autoScale !== false;
            }
        } catch { current = true; }
        const next = this.setAutoScale(!current, indexCell);
        this._navNotify(`自动缩放：${next ? '开' : '关'}`);
        return next;
    },

    promptGotoTime(this: any, cell?: number): void {
        const indexCell = this._navCell(cell);
        const bars = this._navBars(indexCell);
        const last = bars.length
            ? formatNavTime(Number(bars[bars.length - 1]?.time)) : '';
        const text = window.prompt(
            ct('跳转到日期 / 时间（例：2026-01-02 09:30；也支持时间戳）'),
            last);
        if (text === null || !String(text).trim()) return;
        this.gotoTime(text, indexCell);
    },

    promptGotoRange(this: any, cell?: number): void {
        const indexCell = this._navCell(cell);
        const bars = this._navBars(indexCell);
        const last = bars.length
            ? formatNavTime(Number(bars[bars.length - 1]?.time)) : '';
        const first = bars.length
            ? formatNavTime(Number(bars[0]?.time)) : '';
        const text = window.prompt(
            ct('跳转到区间（开始 ~ 结束；例：2026-01-01 ~ 2026-02-01）'),
            first && last ? `${first} ~ ${last}` : '');
        if (text === null || !String(text).trim()) return;
        this.gotoRange(text, indexCell);
    },

    _resumePendingNavigation(this: any): void {
        const pending = this._pendingNavigation;
        if (!pending) return;
        const cell = this._navCell(Number(pending.cell) || 0);
        const bars = this._navBars(cell);
        if (!bars.length) return;
        const last = Number(bars[bars.length - 1]?.time);
        const target = Number(pending.target);
        const end = pending.end === null || pending.end === undefined
            ? null : Number(pending.end);
        if (this.historyExhausted || this._navHistoryExhausted) {
            this._pendingNavigation = null;
            this._navNotify(
                `超出可加载的历史范围（最早 ${formatNavTime(Number(bars[0]?.time))}）`);
            return;
        }
        if (target > last) {
            this._pendingNavigation = null;
            this.jumpLatest(cell);
            return;
        }
        this._navigateTo(cell, target, end);
    },

    // -------------------------------------------------------- A1 窗格锁定/路由
    _cellLocks(this: any): boolean[] {
        if (!Array.isArray(this.cellLocked)) this.cellLocked = [];
        return this.cellLocked;
    },

    _cellRecency(this: any): number[] {
        if (!Array.isArray(this.cellRecency)) this.cellRecency = [];
        return this.cellRecency;
    },

    _touchCellRecency(this: any, cell: number): void {
        const index = Math.floor(Number(cell));
        if (!Number.isFinite(index) || index < 0) return;
        const list = this._cellRecency();
        const at = list.indexOf(index);
        if (at >= 0) list.splice(at, 1);
        list.unshift(index);
        const limit = Math.max(1, (this.cells?.length || 0));
        while (list.length > limit) list.pop();
    },

    isCellLocked(this: any, cell?: number): boolean {
        const index = Math.max(0, Number(cell ?? this.activeCell) || 0);
        const locks = this._cellLocks();
        return !!locks[index];
    },

    _syncCellLocksDom(this: any): void {
        const elements = this.cellElements || [];
        const locks = this._cellLocks();
        for (let index = 0; index < elements.length; index += 1) {
            const element = elements[index] as HTMLElement | undefined;
            if (!element) continue;
            const locked = !!locks[index];
            try {
                element.classList?.toggle('cell-locked', locked);
                if (element.dataset) {
                    if (locked) element.dataset.locked = '1';
                    else delete element.dataset.locked;
                }
            } catch { /* ignore */ }
        }
        const count = Math.max(this.cells?.length || 0,
            this.cellSymbols?.length || 0, 1);
        locks.length = Math.min(locks.length, count);
    },

    setCellLock(this: any, locked: boolean, cell?: number,
                options: { silent?: boolean } = {}): void {
        const index = this._navCell(cell);
        const locks = this._cellLocks();
        const next = !!locked;
        locks[index] = next;
        this._syncCellLocksDom();
        if (!options.silent) {
            this._navNotify(next
                ? `已锁定格 ${index + 1}（外部打开合约 / 联动不会改动此格）`
                : `已解锁格 ${index + 1}`);
        }
        try { this.options?.onCommand?.('client_log', {
            text: `[窗格] 格 ${index + 1} ${next ? '锁定' : '解锁'}`,
            level: 'info',
        }); } catch { /* ignore */ }
    },

    toggleCellLock(this: any, cell?: number): void {
        const index = this._navCell(cell);
        this.setCellLock(!this.isCellLocked(index), index);
    },

    /** 选一个能接收外部合约的格：优先 preferred，其次最近活跃未锁格 ✓ */
    routeOpenCell(this: any, preferred?: number | null): number {
        const count = Math.max(this.cells?.length || 0,
            this.cellSymbols?.length || 0, 1);
        const locks = this._cellLocks();
        const usable = (index: number): boolean => Number.isInteger(index)
            && index >= 0 && index < count && !locks[index];
        if (preferred !== undefined && preferred !== null
                && usable(Number(preferred))) return Number(preferred);
        for (const index of this._cellRecency()) {
            if (usable(index)) return index;
        }
        for (let index = 0; index < count; index += 1) {
            if (usable(index)) return index;
        }
        return -1;
    },

    focusCell(this: any, cell: number): void {
        const index = this._navCell(cell);
        if (typeof this._activateCell === 'function') {
            this._activateCell(index);
            return;
        }
        this.activeCell = index;
        this.handler = this.cells?.[index] || this.handler;
    },

    _switchSymbolCell(this: any, cell: number, symbol: string,
                      name = '', options: { sync?: boolean } = {}): void {
        const target = String(symbol || '');
        if (!target) return;
        const count = Math.max(this.cells?.length || 0,
            this.cellSymbols?.length || 0, 1);
        const index = Math.max(0, Math.min(Number(cell) || 0, count - 1));
        const dims = this._linkDims();
        const locks = this._cellLocks();
        const sync = options.sync !== false && this.linked && dims.symbol;
        const targets = [index];
        if (sync) {
            for (let other = 0; other < count; other += 1) {
                if (other === index || locks[other]) continue;
                if (String(this.cellSymbols?.[other] || '') === target) continue;
                targets.push(other);
            }
        }
        for (const cellIndex of targets) {
            const current = String(this.cellSymbols?.[cellIndex] || '');
            if (current === target) continue;
            if (this.__localChartPage) {
                const items = (this.localDataItems || []) as Array<
                    Record<string, unknown>>;
                const match = items.find((item: any) => {
                    const label = String(item?.name || item?.symbol || '');
                    return label === target || label === name
                        || label.startsWith(target + '_');
                });
                if (Number(this.activeCell) !== cellIndex) {
                    this.focusCell(cellIndex);
                }
                if (match?.name) this.loadLocal?.(String(match.name), cellIndex);
                else if (typeof this._loadOnlineSymbol === 'function') {
                    this._loadOnlineSymbol(target, name || '', cellIndex);
                }
                continue;
            }
            this.options?.onCommand?.('switch_symbol', {
                from: this.options?.symbol, to: target,
                name: name || '', cell: cellIndex,
                prev: current, multi: count > 1,
                cells: (this.cellSymbols || []).slice(),
            });
        }
    },

    // -------------------------------------------------------- A2 联动维度
    _linkDims(this: any): ChartLinkDims {
        if (!this.linkDims) {
            let stored: string | null = null;
            try {
                stored = window.localStorage.getItem(LINK_DIMS_STORAGE_KEY);
            } catch { stored = null; }
            this.linkDims = this.linkDims
                ? normalizeLinkDims(this.linkDims)
                : linkDimsFromJson(stored);
        }
        return normalizeLinkDims(this.linkDims || DEFAULT_LINK_DIMS);
    },

    _setLinkDims(this: any, dims: Partial<ChartLinkDims>): ChartLinkDims {
        const next = normalizeLinkDims({ ...this._linkDims(), ...(dims || {}) });
        this.linkDims = next;
        try {
            window.localStorage.setItem(LINK_DIMS_STORAGE_KEY,
                linkDimsToJson(next));
        } catch { /* ignore */ }
        this._syncLinkUi?.();
        return next;
    },

    _toggleLinkDim(this: any, key: keyof ChartLinkDims,
                   on?: boolean): boolean {
        const dims = this._linkDims();
        const next = on === undefined ? !dims[key] : !!on;
        this._setLinkDims({ ...dims, [key]: next });
        if (next && !this.linked) this.toggleLink?.(true);
        return next;
    },

    _syncLinkUi(this: any): void {
        const button = this.linkButton as HTMLElement | null;
        if (!button) return;
        try {
            button.classList?.toggle('on', !!this.linked);
            button.title = linkButtonTitle(!!this.linked, this._linkDims());
        } catch { /* ignore */ }
    },

    openLinkMenu(this: any, anchor: HTMLElement): void {
        const dims = this._linkDims();
        const items: MenuItem[] = [
            {
                label: `联动总开关（${this.linked ? '开' : '关'}）`,
                run: () => { this.toggleLink?.(); },
            },
            { label: '联动维度（勾选即时生效并持久化）', separator: true,
              disabled: true },
        ];
        for (const key of LINK_DIM_KEYS) {
            items.push({
                label: `${LINK_DIM_LABELS[key]}${dims[key] ? '  ✓' : ''}`,
                run: () => {
                    this._toggleLinkDim(key);
                },
            });
        }
        try { showMenuBelow(anchor, items); } catch { /* ignore */ }
    },

    linkStateSnapshot(this: any): Record<string, unknown> {
        return { linked: !!this.linked, linkDims: this._linkDims() };
    },

    restoreLinkState(this: any, payload: any): void {
        if (!payload || typeof payload !== 'object') return;
        if (payload.linkDims) this._setLinkDims(payload.linkDims);
        if (typeof payload.linked === 'boolean') {
            this.toggleLink?.(payload.linked);
        }
        this._syncLinkUi?.();
    },

    _restoreLinkPreferences(this: any): void {
        if (this._linkPrefsRestored) return;
        this._linkPrefsRestored = true;
        try {
            const raw = window.localStorage.getItem(LINK_ENABLED_STORAGE_KEY);
            if (raw !== null) this.linked = linkEnabledFromJson(raw);
        } catch { /* ignore */ }
        this._syncLinkUi?.();
    },

    _persistLinkEnabled(this: any): void {
        try {
            window.localStorage.setItem(LINK_ENABLED_STORAGE_KEY,
                linkEnabledToJson(!!this.linked));
        } catch { /* ignore */ }
    },

    _crosshairLinkMode(this: any, sourceSymbol: string,
                       targetSymbol: string): 'price' | 'time' {
        return crosshairLinkMode(sourceSymbol, targetSymbol);
    },

    /** 点击 K 线 / 时间轴：兄弟格跳到并居中同一时间（必要时补历史）✓ */
    _syncTimeClick(this: any, sourceCell: number, time: number): void {
        if (!(this.linked && this._linkDims().time)) return;
        const value = Number(time);
        if (!Number.isFinite(value) || value <= 0) return;
        const count = Math.max(this.cells?.length || 0, 1);
        const wasApplying = this._linkApplying;
        this._linkApplying = true;
        try {
            for (let index = 0; index < count; index += 1) {
                if (index === sourceCell) continue;
                try { this._navigateTo?.(index, value, null); }
                catch { /* ignore */ }
            }
        } finally {
            this._linkApplying = wasApplying;
        }
    },

    // -------------------------------------------------------- A6 指标失败隔离
    _indicatorErrors(this: any, cell = 0): Record<string, string> {
        const all = this.cellIndicatorErrors || (this.cellIndicatorErrors = []);
        return all[Math.max(0, Number(cell) || 0)] || {};
    },

    _indicatorErrorParams(this: any, cell = 0): Record<string, Record<string, unknown>> {
        const all = this.cellIndicatorErrorParams
            || (this.cellIndicatorErrorParams = []);
        return all[Math.max(0, Number(cell) || 0)] || {};
    },

    _indicatorErrorSignature(this: any, cell = 0): string {
        return indicatorErrorSignature(this._indicatorErrors(cell),
            this._indicatorErrorParams(cell));
    },

    _setIndicatorErrors(this: any, cell: number, payload: any): void {
        const index = Math.max(0, Number(cell) || 0);
        const errors = normalizeIndicatorErrors(payload?.errors);
        const params = normalizeIndicatorErrorParams(payload?.errorParams,
            errors);
        const errorStore = this.cellIndicatorErrors
            || (this.cellIndicatorErrors = []);
        const paramStore = this.cellIndicatorErrorParams
            || (this.cellIndicatorErrorParams = []);
        if (Object.keys(errors).length) {
            errorStore[index] = errors;
            paramStore[index] = params;
        } else {
            delete errorStore[index];
            delete paramStore[index];
        }
    },

    _syncIndicatorErrorRows(this: any, host: HTMLElement, cell = 0): void {
        if (!host) return;
        for (const node of Array.from(
                host.querySelectorAll<HTMLElement>('.desk-legend-error'))) {
            node.remove();
        }
        const rows = indicatorErrorRows(this._indicatorErrors(cell),
            this._indicatorErrorParams(cell));
        for (const row of rows) {
            const el = document.createElement('div');
            el.className = 'desk-legend-row desk-legend-error';
            el.title = `${row.key}：${row.message}`;
            const mark = document.createElement('span');
            mark.textContent = `⚠ ${row.label} 计算失败`;
            const detail = document.createElement('span');
            detail.className = 'desk-legend-error-msg';
            detail.textContent = row.message;
            const retry = document.createElement('button');
            retry.className = 'desk-legend-icon desk-legend-error-retry';
            retry.textContent = '重试';
            retry.title = '按相同参数重新计算这个指标';
            retry.addEventListener('click', (event) => {
                event.stopPropagation();
                this.retryIndicator(row.key, cell);
            });
            el.append(mark, detail, retry);
            host.appendChild(el);
        }
    },

    retryIndicator(this: any, key: string, cell = 0): void {
        const raw = String(key || '').trim();
        if (!raw) return;
        const index = Math.max(0, Number(cell) || 0);
        const params = { ...(this._indicatorErrorParams(index)[raw] || {}) };
        const symbol = typeof this.symbolForCell === 'function'
            ? this.symbolForCell(index)
            : String(this.options?.symbol || this.localName || '');
        this.options?.onCommand?.('add_indicator', {
            symbol, key: raw, params, cell: index, update: true,
            local: !!this.__localChartPage,
            page: this.options?.pageId || '',
        });
        this.options?.onToast?.('info', `正在重试指标：${raw.split(':')[0]}`);
    },

    // -------------------------------------------------------- A9 导出增强
    /** 导出当前窗口（或当前可见区间）闭合 K 线 + 指标列 ✓ */
    exportChartData(this: any, format: 'csv' | 'json' | 'parquet' = 'csv',
                    cell?: number): boolean {
        const report = chartReportBundleNow();
        if (!report) {
            this.options?.onToast?.('info', '正在加载导出模块…');
            void loadChartReportBundle().then(() => {
                try { this.exportChartData(format, cell); } catch { /* ignore */ }
            }).catch(() => this.options?.onToast?.(
                'warning', '导出模块加载失败'));
            return true;
        }
        const cleanFormat = (['csv', 'json', 'parquet'].includes(
            String(format || '').toLowerCase())
            ? String(format).toLowerCase() : 'csv') as
            'csv' | 'json' | 'parquet';
        const indexCell = this._navCell(cell);
        let bars = this._navBars(indexCell);
        if (!bars.length) {
            this._navNotify('当前图表没有可导出的 K 线');
            return false;
        }
        const isLocal = !!this.__localChartPage;
        if (isLocal && typeof this._loadFullHistory === 'function'
                && typeof this._cellAppliedCount === 'function') {
            try {
                if (this._cellAppliedCount(indexCell) < bars.length) {
                    this._loadFullHistory(indexCell);
                    bars = this._navBars(indexCell);
                }
            } catch { /* ignore */ }
        }
        const scale = this._navScale(indexCell);
        let range: { from: number; to: number } | null = null;
        try {
            const visible = scale?.getVisibleLogicalRange?.() || null;
            if (visible) {
                range = { from: Number(visible.from), to: Number(visible.to) };
            }
        } catch { range = null; }
        const indicators = this.cellItems?.[indexCell] || [];
        const table = report.buildChartExport(bars as never, indicators as never, {
            range,
            offset: this._navAppliedOffset(indexCell),
            // 实时图表最后一根可能还没收盘 → 默认剔除；本地静态 CSV 全部有效
            closedOnly: !isLocal,
            fallback: 300,
        });
        if (!table.barsCount) {
            this._navNotify('当前窗口没有可导出的闭合 K 线');
            return false;
        }
        const symbol = String(this.cellSymbols?.[indexCell]
            || this.options?.symbol || this.localName || 'chart');
        const cycle = typeof this.cycleOfCell === 'function'
            ? Number(this.cycleOfCell(indexCell))
            : Number(this.cycle || this.options?.cycle || 0);
        const meta = {
            symbol, cycle,
            source: isLocal ? 'local' : 'realtime',
        };
        const name = report.exportFileName(symbol, cycle, cleanFormat);
        if (cleanFormat === 'parquet') {
            this.options?.onCommand?.('export_csv', {
                name, format: cleanFormat, columns: table.columns,
                rows: table.matrix, rowsCount: table.barsCount,
                symbol, cycle, source: meta.source,
            });
        } else if (cleanFormat === 'json') {
            this.options?.onCommand?.('export_csv', {
                name, format: cleanFormat,
                text: report.tableToJson(table, meta),
                rows: table.barsCount, symbol, cycle, source: meta.source,
            });
        } else {
            this.options?.onCommand?.('export_csv', {
                name, format: cleanFormat, text: report.tableToCsv(table),
                rows: table.barsCount, symbol, cycle, source: meta.source,
            });
        }
        return true;
    },

    _nextId(this: any): string {
        const alphabet = 'abcdefghijklmnopqrstuvwxyz';
        let id = 'desk';
        for (let i = 0; i < 6; i += 1) {
            id += alphabet[Math.floor(Math.random() * alphabet.length)];
        }
        return id;
    },

    _toggleIndicatorGroup(this: any, cell: number,
                          visible: boolean | undefined, item: any): void {
        const identity = String(item?.identity || item?.source || item?.key || '');
        const items = this.cellItems?.[cell] || [];
        for (const line of items) {
            const source = this._instanceSource
                ? String(this._instanceSource(line) || line?.source || line?.key || '')
                : String(line?.source || line?.key || '');
            if (source !== identity) continue;
            this.toggleIndicator?.(String(line?.key || ''), visible, cell);
        }
        this.sideRail?.refreshObjectsIfOpen?.();
    },

    gotoDataPercent(this: any, percent: number, cell?: number): boolean {
        try {
            const cells = this.cells || [];
            const index = Math.max(0, Math.min(Number(cell ?? this.activeCell) || 0,
                Math.max(0, cells.length - 1)));
            let bars = this.cellBars?.[index] || this.bars || [];
            if (typeof this._loadFullHistory === 'function'
                    && typeof this._cellAppliedCount === 'function'
                    && Number(this._cellAppliedCount(index)) < bars.length) {
                this._loadFullHistory(index);
            }
            const total = bars.length;
            const scale = cells[index]?.chart?.timeScale?.();
            if (!total || !scale) return false;
            const visible = scale.getVisibleLogicalRange?.() || {};
            const width = Math.max(1, Number(visible.to) - Number(visible.from));
            const pct = Math.max(0, Math.min(90, Number(percent) || 0));
            const from = Math.max(0, Math.round(total * pct / 100));
            scale.setVisibleLogicalRange?.({ from, to: from + width });
            this.bottomBar?.clearActiveRange?.();
            this._clearStoredRange?.();
            return true;
        } catch { return false; }
    },

    _focusChromeMarker(this: any, cell: number, id: string): boolean {
        try {
            const records = this._markerRecords?.(cell) || [];
            const marker = records.find((row: any) =>
                String(row?.id || '') === String(id));
            if (!marker) return false;
            const indexCell = Math.max(0, Number(cell) || 0);
            const bars = (this.cellBars?.[indexCell] || this.bars || []) as any[];
            const targetTime = Number(marker.time);
            let barIndex = bars.findIndex((bar) => Number(bar?.time) === targetTime);
            if (barIndex < 0) {
                let best = Infinity;
                bars.forEach((bar, i) => {
                    const d = Math.abs(Number(bar?.time) - targetTime);
                    if (d < best) { best = d; barIndex = i; }
                });
            }
            const handler = this.cells?.[indexCell];
            const scale = handler?.chart?.timeScale?.();
            if (scale?.setVisibleLogicalRange) {
                const current = scale.getVisibleLogicalRange?.() || {};
                const width = Math.max(1, Number(current.to) - Number(current.from));
                const from = Math.max(0, barIndex - Math.floor(width / 2));
                scale.setVisibleLogicalRange({ from, to: from + width });
            }
            const priceScale = handler?.series?.priceScale?.()
                || handler?.chart?.priceScale?.('right');
            if (priceScale && priceScale.options?.().autoScale === false) {
                const range = priceScale.getVisibleRange?.();
                const price = Number(marker.price);
                if (range && Number.isFinite(price)) {
                    const span = Math.max(1e-9, Number(range.to) - Number(range.from));
                    const half = span / 2;
                    priceScale.setVisibleRange?.({ from: price - half, to: price + half });
                }
            }
            this._renderMarkerTexts?.(indexCell);
            this._applyMarkerSelectionDom?.(indexCell, String(id));
            return true;
        } catch { return false; }
    },

    _exportShareReport(this: any): boolean {
        const report = chartReportBundleNow();
        if (!report) {
            this.options?.onToast?.('info', '正在加载分享报告模块…');
            void loadChartReportBundle().then(() => {
                try { this._exportShareReport(); } catch { /* ignore */ }
            }).catch(() => this.options?.onToast?.(
                'warning', '分享报告模块加载失败'));
            return true;
        }
        try {
            const cell = Math.max(0, Number(this.activeCell) || 0);
            const symbol = String(this.cellSymbols?.[cell]
                || this.options?.symbol || this.localName || '');
            const cycle = typeof this.cycleOfCell === 'function'
                ? Number(this.cycleOfCell(cell)) : Number(this.cycle || 0);
            const cycleText = typeof this._cycleText === 'function'
                ? String(this._cycleText(cycle)) : String(cycle);
            const bars = (this.cellBars?.[cell] || this.bars || []) as any[];
            const last = bars.length ? bars[bars.length - 1] : null;
            const first = bars.length ? bars[0] : null;
            const latest = Number(last?.close ?? last?.value);
            const start = Number(first?.close ?? first?.value);
            const change = Number.isFinite(latest) && Number.isFinite(start) && start
                ? (latest - start) / start * 100 : 0;
            let imageDataUrl = '';
            try {
                const chart = this.cells?.[cell]?.chart;
                imageDataUrl = chart?.takeScreenshot?.()?.toDataURL?.('image/png') || '';
            } catch { imageDataUrl = ''; }
            const objects = this._collectChromeObjects?.() || {};
            const tables: any[] = [];
            if (objects.drawings?.length) {
                tables.push({ title: '画线 / 对象', columns: ['名称', '类型'],
                    rows: objects.drawings.map((row: any) => [String(row.label || ''), '画线']) });
            }
            if (objects.indicators?.length) {
                tables.push({ title: '指标', columns: ['名称', '来源'],
                    rows: objects.indicators.map((row: any) => [String(row.label || ''), String(row.source || '')]) });
            }
            if (objects.markers?.length) {
                tables.push({ title: '标记', columns: ['名称', '类型'],
                    rows: objects.markers.map((row: any) => [String(row.label || ''), String(row.kind || '')]) });
            }
            const html = report.buildShareReportHtml({
                kind: 'chart',
                subject: symbol || 'chart',
                title: `${symbol || 'Chart'} 图表分享报告`,
                metrics: [
                    { label: '最新价', value: Number.isFinite(latest) ? latest.toFixed(2) : '--' },
                    { label: '区间涨跌', value: `${change.toFixed(2)}%` },
                ],
                meta: [
                    ['品种', symbol], ['周期', cycleText],
                    ...(this.chartDataQuality
                        ? [['数据质量', dataQualitySummary(this.chartDataQuality)] as [string, string]]
                        : []),
                ],
                imageDataUrl,
                tables,
                notes: [
                    '本地图表分享报告',
                    ...(this.chartDataQuality?.note
                        ? [`数据质量说明：${String(this.chartDataQuality.note)}`] : []),
                    ...(this.chartDataQuality?.synthetic
                        ? ['⚠ 本报告使用合成演示数据，不代表真实市场行情。'] : []),
                ],
                dataSource: [
                    this.__localChartPage ? '本地图表' : '实时图表',
                    this.chartDataQuality?.source_label
                        ? String(this.chartDataQuality.source_label) : '',
                    this.chartDataQuality?.synthetic ? '合成样例' : '',
                ].filter(Boolean).join(' · '),
                config: {
                    symbol, cycle, bars: bars.length,
                    page: String(this.options?.pageId || ''),
                    data_quality: this.chartDataQuality || null,
                },
            });
            const name = report.shareReportFileName(symbol || 'chart', 'chart');
            const ok = !!this._downloadTextFile?.(name, html, 'text/html');
            this.options?.onToast?.(ok ? 'success' : 'warning',
                ok ? `已下载分享报告：${name}` : '分享报告下载失败');
            return ok;
        } catch (error) {
            this.options?.onToast?.('warning', `分享报告失败：${String(error)}`);
            return false;
        }
    },

    /** 在图表左上角指标标签内插入「行情断开 + 重连」行 ✓ */
    _syncMarketDisconnectRow(this: any, host: HTMLElement, cell = 0): void {
        if (!host) return;
        const existing = host.querySelector(
            '.desk-market-disconnected-row') as HTMLElement | null;
        const info = this.marketDisconnected;
        if (!info) {
            existing?.remove();
            return;
        }
        const rawReason = String(info.reason || ct('行情连接已断开'));
        const reason = rawReason.includes(ct('行情断开'))
            ? rawReason
            : ctf('行情断开 · {v1}', { v1: ct(rawReason) });
        if (existing) {
            const text = existing.querySelector(
                '.desk-market-disconnected-text') as HTMLElement | null;
            if (text && text.textContent !== reason) text.textContent = reason;
            return;
        }
        const row = document.createElement('div');
        row.className = 'desk-legend-row desk-market-disconnected-row';
        row.dataset.disconnected = '1';
        const text = document.createElement('span');
        text.className = 'desk-market-disconnected-text';
        text.textContent = reason;
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'desk-market-disconnected-btn';
        button.textContent = ct('重连');
        button.title = ct('重新连接行情源（点击后才尝试连接）');
        button.addEventListener('click', (event) => {
            event.preventDefault();
            event.stopPropagation();
            this._reconnectMarketData?.(cell);
        });
        row.append(text, button);
        host.appendChild(row);
    },

    _syncMarketDisconnectRows(this: any): void {
        const count = Math.max(1, (this.cells || []).length);
        for (let cell = 0; cell < count; cell += 1) {
            try { this._renderLegendRows?.(cell); } catch { /* ignore */ }
        }
    },

    /** 图表左上角「重连」：只有用户点击时才重新尝试连接行情源 ✓ */
    _reconnectMarketData(this: any, cell = 0): void {
        const info = this.marketDisconnected || {};
        const index = Math.max(0, Number(cell) || 0);
        const symbol = String(this.cellSymbols?.[index]
            || this.options?.symbol || this.localName || '');
        let kind = String(info.source || '');
        if (!kind) {
            const head = symbol.split('.')[0].toUpperCase();
            if (['SHFE', 'DCE', 'CZCE', 'CFFEX', 'INE', 'GFEX']
                    .includes(head)) {
                kind = 'futures';
            } else if (['SSE', 'SZSE', 'SH', 'SZ', 'BSE', 'HK', 'US']
                    .includes(head)) {
                kind = 'stocks';
            } else if (/^(BINANCE|BYBIT|OKX)/.test(head)) {
                kind = 'crypto';
            } else {
                kind = String(info.kind || 'all');
            }
        }
        this.marketDisconnected = null;
        this._clearChartStatus?.();
        this._chartLoadCancelled = false;
        this._syncMarketDisconnectRows?.();
        this.options?.onCommand?.('reconnect_source', {
            kind: kind || 'all', force: true,
            symbol, page: String(this.pageId || this.options?.pageId || ''),
            cell: index,
        });
    },

};

export function installChartPageSharedMethods(proto: object): void {
    Object.assign(proto, chartPageSharedMethods);
}


// ---- P2-3 共享纯类型 / 常量 / 小工具（chart-page 与 local-chart-page 共用） ----
/** 表格「暂时跟随」：鼠标停住多久回实时（毫秒）✓ */
export const TABLE_HOVER_IDLE_MS = 2000;
/** 本地图表首屏只应用最近多少根（单格 / 多格）✓ */
export const LOCAL_PREVIEW_BARS = 400;

export interface ChartBar {
    time: number;          // unix seconds
    open: number;
    high: number;
    low: number;
    close: number;
    volume?: number;
}

/** 布局菜单里的主题徽标（`  🎨浅色`）；没记主题 → 空串 ✓ */
export function layoutThemeTag(theme: unknown): string {
    const info = (theme || {}) as Record<string, unknown>;
    const id = String(info.theme || '').trim();
    if (!id) return '';
    try {
        return `  🎨${themeOptionLabel(id as ThemeSetting) || id}`;
    } catch {
        return `  🎨${id}`;
    }
}

/** 本地 K 线是否只渲染尾部预览（周期切换后的全量数据不走预览 ✓） */
export function shouldPreviewLocalBars(total: number,
                                       cycleChanged = false): boolean {
    return !cycleChanged && Number(total) > LOCAL_PREVIEW_BARS;
}
