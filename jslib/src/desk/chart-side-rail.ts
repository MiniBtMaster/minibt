/** ChartRightRail — Talyx 风格图表右侧栏（自选 / 预警 / 对象树+数据窗口 + 深度入口）✓
 *
 * 复用 minibt 现有自选存储（watch-store）、预警数据与后端 `home_symbols` 报价行；
 * 实时图表 / 本地图表共用；本地图表点击自选行打开实时图表。
 */
import {
    addLocalFavorite, addManyToGroup, addToGroup, allGroups, createGroup,
    customGroups, deleteGroup, favorites, groupSymbols, isLocalFavorite,
    localFavoriteSettings, localFavorites, removeFromGroup, watchSourceOf,
    removeManyFromGroup, removeLocalFavorite, renameGroup,
    reorderGroup, reorderLocalFavorites, setLocalFavoriteSettings,
    toggleFavorite, toggleLocalFavorite, WATCH_EVENT,
} from './watch-store';
import {
    menuOpen, showMenuBelow, showMenuTopRight, type MenuItem,
} from './menu';
import { collectWatchSymbols } from './chart-watch-symbols';
import { ct, ctf } from './chart-text-i18n';
import { getAppLanguage } from './app-language';
import { ChartSidePi } from './chart-side-pi';

export { collectWatchSymbols };

const PANEL_KEY = 'minibt.desk.chart.sidePanel';
const WIDTH_KEY = 'minibt.desk.chart.sideWidth';
const SORT_KEY = 'minibt.desk.chart.watchSort';
const SECTIONS_KEY = 'minibt.desk.chart.watchSections';
const ALERT_TAB_KEY = 'minibt.desk.chart.alertTab';
const ALERT_SOUND_KEY = 'minibt.desk.chart.alertSound';
const ALERT_DESKTOP_KEY = 'minibt.desk.chart.alertDesktop';
const AUDIT_OPEN_FOLDER_KEY = 'minibt.desk.chart.auditOpenFolder';
const AUDIT_EXPORT_RANGE_KEY = 'minibt.desk.chart.auditExportRange';
type AuditScope = 'all' | 'today' | 'yesterday' | '24h' | 'week'
    | 'week7' | '1h' | 'filtered' | 'custom';
type AuditKind = 'all' | 'rule' | 'template' | 'snapshot' | 'batch' | 'audit';
interface AuditColumnScheme { name: string; columns: string[]; }
interface AuditHistoryEntry {
    at: number;
    format: 'csv' | 'json';
    rows: number;
    label: string;
    scope: AuditScope;
    from: number;
    to: number;
    kind: AuditKind;
    source: string;
    columns: string[];
    openFolder: boolean;
    filename: string;
}
const OBJECT_SECTIONS_KEY = 'minibt.desk.chart.objectSections';
const OBJECT_TYPES_KEY = 'minibt.desk.chart.objectTypes';
const DATA_COLUMNS_KEY = 'minibt.desk.chart.dataColumns';
/** 「对象 / 数据」页要监测 / 显示的对象类型（默认全开 ✓） */
const OBJECT_TYPE_ITEMS: Array<[string, string]> = [
    ['drawing', '画线'],
    ['position_line', '持仓线'],
    ['order_line', '挂单线'],
    ['alert_line', '预警线'],
    ['indicator', '指标'],
    ['marker', '标记'],
];
const ALL_OBJECT_TYPES = OBJECT_TYPE_ITEMS.map(([key]) => key);
const WIDTH_KEY_PREFIX = 'minibt.desk.chart.sideWidth';
/** 右侧面板宽度：足够放下 代码 / 最新价 / 涨跌% / 走势 四列且不出现横向滚动条 ✓ */
const MIN_PANEL_WIDTH = 280;
const MAX_PANEL_WIDTH = 480;
/** PI 会话页最大宽度：至少窗口一半（取 60%，也给图表留足空间）✓ */
const PI_PANEL_MAX_RATIO = 0.6;
const DEFAULT_PANEL_WIDTH = 320;
const REFRESH_MS = 4000;

const ICON_LIST = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" '
    + 'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" '
    + 'stroke-linejoin="round" aria-hidden="true">'
    + '<path d="M8 6h13M8 12h13M8 18h13"/>'
    + '<circle cx="4" cy="6" r="1"/><circle cx="4" cy="12" r="1"/>'
    + '<circle cx="4" cy="18" r="1"/></svg>';
const ICON_BELL = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" '
    + 'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" '
    + 'stroke-linejoin="round" aria-hidden="true">'
    + '<path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9"/>'
    + '<path d="M10 21h4"/></svg>';
const ICON_LAYERS = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" '
    + 'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" '
    + 'stroke-linejoin="round" aria-hidden="true">'
    + '<path d="M12 3 3 8l9 5 9-5-9-5z"/>'
    + '<path d="m3 13 9 5 9-5M3 18l9 5 9-5"/></svg>';
const ICON_DEPTH = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" '
    + 'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" '
    + 'stroke-linejoin="round" aria-hidden="true">'
    + '<path d="M4 5h16M4 12h16M4 19h16"/>'
    + '<path d="M8 3v4M16 10v4M10 17v4"/></svg>';
const ICON_SOURCES = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" '
    + 'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" '
    + 'stroke-linejoin="round" aria-hidden="true">'
    + '<path d="M4 18V9M9 18V5M14 18v-6M19 18V8"/>'
    + '<circle cx="4" cy="18" r="1"/><circle cx="9" cy="18" r="1"/>'
    + '<circle cx="14" cy="18" r="1"/><circle cx="19" cy="18" r="1"/></svg>';
const ICON_PI = '<span class="desk-side-pi-glyph">PI</span>';
const ICON_REFRESH = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" '
    + 'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" '
    + 'stroke-linejoin="round" aria-hidden="true">'
    + '<path d="M20 11a8 8 0 1 0 2 5"/>'
    + '<path d="M20 4v7h-7"/></svg>';
const ICON_SETTINGS = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" '
    + 'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" '
    + 'stroke-linejoin="round" aria-hidden="true">'
    + '<circle cx="12" cy="12" r="3"/>'
    + '<path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83'
    + 'l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21'
    + 'a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33'
    + 'l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82'
    + 'A1.65 1.65 0 0 0 4.6 14H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9'
    + 'a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06'
    + 'a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0'
    + 'v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06'
    + 'a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9'
    + 'a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/>'
    + '</svg>';

type SidePanelName = '' | 'watchlist' | 'alerts' | 'objects' | 'sources' | 'pi';
type SortKey = 'default' | 'code' | 'last' | 'pct';

export interface WatchQuoteRow {
    symbol?: string;
    name?: string;
    last?: number | null;
    chg?: number | null;
    chg_pct?: number | null;
    decimals?: number;
    [key: string]: unknown;
}

export interface ChromeObjectItem {
    cell?: number;
    index?: number;
    id?: string;
    key?: string;
    source?: string;
    identity?: string;
    label?: string;
    visible?: boolean;
    newLabel?: string;
    group?: string;
    stats?: any;
    alertCount?: number;
    targetIndex?: number;
    item?: any;
    newGroup?: string;
    color?: string;
    /** 线类对象（持仓线 / 挂单线 / 预警线）的操作菜单项 ✓ */
    actions?: Array<{ action: string; label: string; separator?: boolean }>;
    side?: string;
    offset?: string;
    qty?: number;
    volume?: number;
    price?: number;
    symbol?: string;
    raw?: any;
}

export interface ChromeObjects {
    drawings?: ChromeObjectItem[];
    indicators?: ChromeObjectItem[];
    markers?: ChromeObjectItem[];
    positionLines?: ChromeObjectItem[];
    orderLines?: ChromeObjectItem[];
    alertLines?: ChromeObjectItem[];
}

export interface ChromeDataRow {
    label: string;
    value: string;
}

export interface ChartRightRailOptions {
    /** 本地图表页：点击自选行打开实时图表而不是切换本页 CSV ✓ */
    local?: boolean;
    initialSymbol?: string;
    initialName?: string;
    onSymbol?: (symbol: string, name?: string) => void;
    onRefresh?: () => void;
    onToggleBook?: () => boolean | void;
    onPrefetchBook?: () => void;
    onOpenInfo?: (symbol: string, name?: string) => void;
    onAlertAction?: (id: unknown, action: string) => void;
    collectObjects?: (types?: string[]) => ChromeObjects;
    collectData?: () => ChromeDataRow[];
    onObjectAction?: (kind: string, action: string, item: ChromeObjectItem) => void;
    cellLabels?: () => Array<{ index: number; label: string }>;
    onOpenCell?: (symbol: string, name: string, cell: number) => void;
    onNewTab?: (symbol: string, name: string) => void;
    onTrade?: (symbol: string, name: string, side: 'buy' | 'sell') => void;
    onAlert?: (symbol: string, name: string) => void;
    onOpenLocal?: (symbol: string, name: string) => void;
    onToast?: (level: string, text: string) => void;
    /** 每个布局格独立记住面板宽度（返回 scope 字符串，如 `chart:rb#0`）✓ */
    widthScope?: () => string;
    onAlertEdit?: (item: Record<string, unknown>) => void;
    onAlertPrefs?: (prefs: { sound: boolean; desktop: boolean }) => void;
    /** 审计日志导出（CSV / JSON；openFolder = 导出后打开文件夹） ✓ */
    onExportAudit?: (filename: string, text: string,
        openFolder?: boolean) => void;
    /** 重新打开导出文件夹 / 复制导出路径（按文件名） ✓ */
    onOpenExportFile?: (fileName: string,
        options?: { folder?: boolean; copy?: boolean }) => void;
    /** 刷新导出文件存在性 / 大小（发送后端 exports 命令）✓ */
    onRefreshExports?: () => void;
    /** 清理后端导出记录里文件已缺失的条目（missing_only）✓ */
    onRemoveMissingExports?: () => void;
    /** 审计跳转：预警中心 / 热力图 / 规则来源筛选 ✓ */
    onOpenAlerts?: () => void;
    onOpenHeatmap?: () => void;
    onOpenHeatmapRule?: (rule: { scope?: string; key?: string;
        name?: string }) => void;
    /** 审计命中 chip 点击：打开热力图规则菜单（同规则标的列表）✓ */
    onOpenHeatmapRuleMenu?: (rule: { scope?: string; key?: string;
        name?: string }) => void;
    /** 复制文本（侧栏审计摘要等） ✓ */
    onCopyText?: (text: string) => void;
    onBatchAlert?: (symbols: string[], payload: Record<string, unknown>) => void;
    onAlertTemplate?: (action: string, payload: Record<string, unknown>) => void;
    onOpenAccount?: () => void;
    /** 行情源状态面板：刷新快照 / 手动重连某个源 ✓ */
    onSourcesRefresh?: () => void;
    onSourceReconnect?: (kind: string) => void;
    /** 5 个登录接口（未登录 / 断开）→ 点「重连」直接打开对应登录框 ✓ */
    onOpenLogin?: (kind: string) => void;
    onSourceAutoRetryToggle?: (paused: boolean) => void;
    /** PI 侧栏会话页（后端 pi_* / editor_open 命令通道）✓ */
    onCommand?: (cmd: string, payload?: unknown) => void;
    getSettings?: () => Record<string, unknown>;
    getTheme?: () => 'light' | 'dark';
    /** 右侧栏 PI 菜单 / 只读预览头部：打开 PI 助手 / 图表编辑器 / 悬浮球 ✓ */
    onOpenPiAssistant?: (path?: string, line?: number) => void;
    onOpenEditorPi?: (path?: string, line?: number) => void;
    onOpenPiFloat?: () => void;
}

function readStorage(key: string): string | null {
    try {
        return window.localStorage.getItem(key);
    } catch {
        return null;
    }
}

function writeStorage(key: string, value: string): void {
    try {
        window.localStorage.setItem(key, value);
    } catch {
        /* ignore */
    }
}

function numberValue(value: unknown): number | null {
    if (value === null || value === undefined || value === '') return null;
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : null;
}

function formatNumber(value: unknown, decimals = 2): string {
    const number = numberValue(value);
    if (number === null) return '--';
    const digits = Math.max(0, Math.min(6, Number(decimals) || 0));
    return number.toLocaleString('en-US', {
        minimumFractionDigits: digits,
        maximumFractionDigits: digits,
    });
}

function formatPct(value: unknown): string {
    const number = numberValue(value);
    if (number === null) return '--';
    const sign = number > 0 ? '+' : '';
    return `${sign}${number.toFixed(2)}%`;
}

function retryClock(ts: number): string {
    const number = Number(ts || 0);
    if (!Number.isFinite(number) || number <= 0) return '';
    try {
        return new Date(number * 1000).toLocaleTimeString([], {
            hour: '2-digit', minute: '2-digit', second: '2-digit',
            hour12: false,
        });
    } catch { return ''; }
}

function formatChg(value: unknown, decimals = 2): string {
    const number = numberValue(value);
    if (number === null) return '';
    const sign = number > 0 ? '+' : '';
    return `${sign}${formatNumber(number, decimals)}`;
}

function itemsPrefix(item: ChromeObjectItem): string {
    const cell = Number(item.cell || 0) + 1;
    const group = String(item.group || '');
    return `${group ? `[${group}] ` : ''}格${cell} · `;
}

function localizeSourceLabel(raw: unknown): string {
    const text = String(raw || '');
    // 后端有一处全角括号标签本身不含中文 → 英文界面统一成 ASCII 括号 ✓
    if (getAppLanguage() === 'en' && text === 'IB（Interactive Brokers）') {
        return 'IB (Interactive Brokers)';
    }
    return ct(text);
}

function localizeQualityNote(note: unknown): string {
    const raw = String(note || '').trim();
    if (!raw) return '';
    const parts = raw.split(/[；;]/).map((item) => item.trim())
        .filter(Boolean).map((item) => ct(item));
    if (getAppLanguage() === 'en') return parts.join('; ');
    return raw;
}

function changeClass(value: unknown): string {
    const number = numberValue(value);
    if (number === null || number === 0) return '';
    return number > 0 ? 'up' : 'down';
}

function splitSymbol(symbol: string): { code: string; exchange: string } {
    const text = String(symbol || '');
    const dot = text.indexOf('.');
    if (dot <= 0) return { code: text, exchange: '' };
    return { code: text.slice(dot + 1), exchange: text.slice(0, dot) };
}

function sparkPath(values: unknown, width = 46, height = 20): string {
    const list = (Array.isArray(values) ? values : [])
        .map((item) => Number(item))
        .filter((item) => Number.isFinite(item));
    if (list.length < 2) return '';
    const min = Math.min(...list);
    const max = Math.max(...list);
    const span = max - min || 1;
    const pad = 1.5;
    return list.map((value, index) => {
        const x = pad + index * (width - pad * 2) / (list.length - 1);
        const y = height - pad - (value - min) / span * (height - pad * 2);
        return `${index ? 'L' : 'M'}${x.toFixed(1)} ${y.toFixed(1)}`;
    }).join(' ');
}

function sparkSvg(values: unknown, color: string,
                  width = 46, height = 20): string {
    const path = sparkPath(values, width, height);
    if (!path) return '';
    return `<svg viewBox="0 0 ${width} ${height}" preserveAspectRatio="none"`
        + ` aria-hidden="true"><path d="${path}" fill="none"`
        + ` stroke="${color}" stroke-width="1.4" stroke-linecap="round"`
        + ` stroke-linejoin="round" vector-effect="non-scaling-stroke"/></svg>`;
}

function formatLogTime(value: unknown): string {
    const stamp = Number(value);
    if (!Number.isFinite(stamp) || stamp <= 0) return '--';
    const date = new Date(stamp * 1000);
    const pad = (n: number) => String(n).padStart(2, '0');
    return `${pad(date.getMonth() + 1)}-${pad(date.getDate())} `
        + `${pad(date.getHours())}:${pad(date.getMinutes())}:`
        + `${pad(date.getSeconds())}`;
}

/** 当前自选 / 收藏 / 自建分组里所有合约（去重，最多 200）✓ */
// （实现已移到 chart-watch-symbols.ts，避免 chart-core 依赖整个侧栏）✓

export class ChartRightRail {
    readonly element: HTMLDivElement;
    private readonly panel: HTMLDivElement;
    private readonly panelTitle: HTMLSpanElement;
    private readonly objectSettingsButton: HTMLButtonElement;
    private readonly panelBody: HTMLDivElement;
    private readonly infoCard: HTMLDivElement;
    private readonly watchButton: HTMLButtonElement;
    private readonly alertButton: HTMLButtonElement;
    private readonly objectButton: HTMLButtonElement;
    private readonly sourceButton: HTMLButtonElement;
    private readonly bookButton: HTMLButtonElement;
    private readonly piButton!: HTMLButtonElement;
    private readonly headRefreshButton!: HTMLButtonElement;
    private readonly headAddButton!: HTMLButtonElement;
    private readonly resizeHandle: HTMLDivElement;
    /** 图表右侧栏里的 PI 会话页（第一次打开侧栏 PI 时才创建 ✓） */
    private sidePi: ChartSidePi | null = null;
    /**
     * 自选面板「行 → 节点」缓存（增量刷新用）✓
     *
     * 行情 2Hz 推来时，如果结构（分组 / 成员 / 排序 / 折叠 / 选中）没变，
     * 就只把最新价 / 涨跌 / 迷你走势写到这些节点上，**不再整块重建 DOM** ✓
     */
    private readonly watchRowDom = new Map<string, {
        symbol: string;
        row: HTMLDivElement;
        last: HTMLDivElement;
        pct: HTMLDivElement;
        spark: HTMLDivElement;
        sparkKey: string;
    }>();
    /** 上一次整块重建时的结构签名 ✓ */
    private watchSig = '';
    /** 信息卡上一次渲染的签名（没变就不重建）✓ */
    private infoSig = '';
    private readonly options: ChartRightRailOptions;
    private readonly rows = new Map<string, WatchQuoteRow>();
    private readonly collapsed = new Set<string>();
    /** 大列表管理：超过 80 个品种的分组可展开到全部（上限 200）✓ */
    private readonly expandedSections = new Set<string>();
    private readonly selected = new Set<string>();
    private alertItems: Array<Record<string, unknown>> = [];
    private alertLog: Array<Record<string, unknown>> = [];
    private alertTemplates: Array<Record<string, unknown>> = [];
    private alertView: 'list' | 'log' = 'list';
    private alertLogFilter: 'all' | 'audit' = 'all';
    private alertLogHighlight = '';
    private auditExportOpenFolder =
        readStorage(AUDIT_OPEN_FOLDER_KEY) === '1';
    private auditExportScope: AuditScope = 'all';
    private auditExportFrom = 0;
    private auditExportTo = 0;
    private auditExportKind: AuditKind = 'all';
    private auditExportSource = '';
    private auditExportColumns = new Set(
        ['time', 'kind', 'summary', 'changes', 'ids']);
    private auditPreviewPage = 0;
    private auditPreviewQuery = '';
    private auditColumnSchemes: AuditColumnScheme[] = [];
    private auditExportHistory: AuditHistoryEntry[] = [];
    private auditExportHistoryLimit = 10;
    private auditSchemeImportMode: 'overwrite' | 'skip' | 'rename'
        = 'overwrite';
    private auditSchemeImportScope: 'all' | 'new' | 'existing'
        | 'rename_only' = 'all';
    private exportFiles = new Map<string, { exists: boolean; size: number }>();
    /** 导出文件状态刷新节流（打开菜单 / 递归重开不重复刷）✓ */
    private lastExportRefreshAt = 0;
    private auditExportTemplate = '';
    private auditPendingSchemeImport: {
        incoming: AuditColumnScheme[]; anchor: HTMLElement;
    } | null = null;
    private auditExportPrefsLoaded = false;
    private alertPrefs = { sound: true, desktop: true };
    private marketSources: Array<Record<string, unknown>> = [];
    private autoRetryPaused = false;
    private sourceExpanded = new Set<string>();
    private sourceCountdownTimer: number | undefined;
    private objectCollapsed = new Set<string>();
    private objectTypes = new Set<string>((() => {
        try {
            const raw = readStorage(OBJECT_TYPES_KEY);
            if (!raw) return ALL_OBJECT_TYPES;
            const parsed = JSON.parse(raw);
            if (!Array.isArray(parsed)) return ALL_OBJECT_TYPES;
            return parsed.map(String)
                .filter((key) => ALL_OBJECT_TYPES.includes(key));
        } catch { return ALL_OBJECT_TYPES; }
    })());
    private objectSearch = '';
    private objectTypeFilter = 'all';
    private groupCollapsed = new Set<string>(
        (() => {
            try {
                const raw = window.localStorage?.getItem(
                    'minibt.desk.chart.groupCollapsed');
                const parsed = raw ? JSON.parse(raw) : [];
                return Array.isArray(parsed) ? parsed.map(String) : [];
            } catch { return []; }
        })());
    private dragDrawing: ChromeObjectItem | null = null;
    private dataHidden = new Set<string>();
    private currentSymbol = '';
    private currentName = '';
    private currentInfo: Record<string, unknown> = {};
    private dataQuality: Record<string, unknown> | null = null;
    private accountSummary: {
        label: string; long: number; short: number; orders: number;
        symbol: string;
    } | null = null;
    private dragState: { group: string; symbol: string } | null = null;
    private widthScopeId = '';
    private width = DEFAULT_PANEL_WIDTH;
    private activePanel: SidePanelName = 'watchlist';
    private preferredPanel: SidePanelName = 'watchlist';
    private autoCollapsed = false;
    private sortKey: SortKey = 'default';
    private sortDir = 1;
    private refreshTimer: number | undefined;
    private collapsedSaveTimer: number | undefined;
    private readonly watchListener: () => void;
    private resizeObserver: ResizeObserver | null = null;
    private readonly resizeListener: () => void;
    private readonly alertLogKeyListener: (event: KeyboardEvent) => void;

    constructor(options: ChartRightRailOptions = {}) {
        this.options = options;
        this.currentSymbol = String(options.initialSymbol || '');
        this.currentName = String(options.initialName || '');
        this.widthScopeId = this._resolveScope();
        this.element = document.createElement('div');
        this.element.className = 'desk-chart-side';

        this.panel = document.createElement('div');
        this.panel.className = 'desk-side-panel';
        const head = document.createElement('div');
        head.className = 'desk-side-panel-head';
        this.panelTitle = document.createElement('span');
        this.panelTitle.className = 'desk-side-panel-title';
        this.panelTitle.textContent = '自选';
        const actions = document.createElement('div');
        actions.className = 'desk-side-panel-actions';
        // ★ 对象 / 数据页：刷新按钮左边的设置按钮 → 勾选要监测哪些对象 ✓
        const objectSettings = document.createElement('button');
        objectSettings.type = 'button';
        objectSettings.className = 'desk-side-icon-btn desk-side-object-settings';
        objectSettings.title = '设置显示哪些对象';
        objectSettings.innerHTML = ICON_SETTINGS;
        objectSettings.addEventListener('click', () =>
            this._openObjectSettingsMenu(objectSettings));
        this.objectSettingsButton = objectSettings;
        const refresh = document.createElement('button');
        refresh.type = 'button';
        refresh.className = 'desk-side-icon-btn';
        refresh.title = '刷新';
        refresh.innerHTML = ICON_REFRESH;
        refresh.addEventListener('click', () => {
            if (this.activePanel === 'watchlist') this._refresh();
            else if (this.activePanel === 'sources') {
                this.options.onSourcesRefresh?.();
                this._renderSourcesPanel();
            } else this._renderPanel();
        });
        this.headRefreshButton = refresh;
        const add = document.createElement('button');
        add.type = 'button';
        add.className = 'desk-side-icon-btn desk-side-add';
        add.title = '把当前品种加入自选';
        add.textContent = '+';
        add.addEventListener('click', () => this._addCurrent());
        this.headAddButton = add;
        const close = document.createElement('button');
        close.type = 'button';
        close.className = 'desk-side-icon-btn';
        close.title = '收起面板';
        close.textContent = '×';
        close.addEventListener('click', () => this.setPanel(''));
        actions.append(objectSettings, refresh, add, close);
        head.append(this.panelTitle, actions);

        this.panelBody = document.createElement('div');
        this.panelBody.className = 'desk-side-watchlist';
        this.infoCard = document.createElement('div');
        this.infoCard.className = 'desk-side-symbol-card';
        this.infoCard.addEventListener('click', () => {
            if (!this.currentSymbol) return;
            this.options.onOpenInfo?.(this.currentSymbol, this.currentName);
        });
        this.panel.append(head, this.panelBody, this.infoCard);

        this.resizeHandle = document.createElement('div');
        this.resizeHandle.className = 'desk-side-resize';
        this.resizeHandle.title = '拖动调整右侧面板宽度';
        this._bindResize();

        const rail = document.createElement('div');
        rail.className = 'desk-side-rail';
        this.watchButton = this._railButton(ICON_LIST, '自选',
            () => this.setPanel(this.activePanel === 'watchlist' ? '' : 'watchlist'));
        this.alertButton = this._railButton(ICON_BELL, '预警',
            () => this.setPanel(this.activePanel === 'alerts' ? '' : 'alerts'));
        this.objectButton = this._railButton(ICON_LAYERS, '对象树 / 数据窗口',
            () => this.setPanel(this.activePanel === 'objects' ? '' : 'objects'));
        this.sourceButton = this._railButton(ICON_SOURCES, '行情源状态',
            () => this.setPanel(
                this.activePanel === 'sources' ? '' : 'sources'));
        this.bookButton = this._railButton(ICON_DEPTH, '二级报价 / 深度',
            () => {
                const visible = this.options.onToggleBook?.();
                if (typeof visible === 'boolean') this.syncBookButton(visible);
            });
        this.bookButton.addEventListener('pointerenter',
            () => this.options.onPrefetchBook?.());
        this.piButton = this._railButton(ICON_PI, ct('PI 助手 / 会话'),
            (event) => this._openPiMenu(event));
        rail.append(this.watchButton, this.alertButton, this.objectButton,
            this.sourceButton, this.bookButton, this.piButton);
        // ★ 拖动条在**面板左边**（图表 ↔ 面板之间）✓ 用户 2026-12-26
        //   以前是 `[panel][resize][rail]` → 拖动条夹在面板和右侧栏图标中间 ✗
        this.element.append(this.resizeHandle, this.panel, rail);

        const savedWidth = Number(
            readStorage(this._widthKey()) || readStorage(WIDTH_KEY) || 0);
        if (Number.isFinite(savedWidth) && savedWidth >= MIN_PANEL_WIDTH) {
            this.width = Math.min(this._maxPanelWidth('pi'),
                Math.max(MIN_PANEL_WIDTH, Math.round(savedWidth)));
        }
        this._loadPrefs();
        this._applyPanelState();

        this.watchListener = () => {
            if (this.activePanel === 'watchlist') this._renderPanel();
            this._renderInfo();
        };
        window.addEventListener(WATCH_EVENT, this.watchListener);
        this.resizeListener = () => this._autoFit();
        window.addEventListener('resize', this.resizeListener);
        this.alertLogKeyListener = (event: KeyboardEvent) => {
            if (this.activePanel !== 'alerts'
                || this.alertView !== 'log' || menuOpen()) return;
            if (event.defaultPrevented || event.altKey || event.ctrlKey
                || event.metaKey) return;
            const target = event.target as HTMLElement | null;
            const tag = String(target?.tagName || '').toLowerCase();
            if (tag === 'input' || tag === 'textarea' || tag === 'select'
                || target?.isContentEditable) return;
            if (event.key === 'Escape' && this.alertLogHighlight) {
                this.alertLogHighlight = '';
                this._renderAlerts();
                event.preventDefault();
                return;
            }
            if (event.key === 'ArrowLeft') {
                this._setAlertLogFilter('audit');
                event.preventDefault();
                return;
            }
            if (event.key === 'ArrowRight') {
                this._setAlertLogFilter('all');
                event.preventDefault();
                return;
            }
            if (event.key === 'PageUp' || event.key === 'PageDown') {
                const distance = 5;
                if (this.stepAuditLog(
                    event.key === 'PageDown' ? 1 : -1, distance)) {
                    event.preventDefault();
                }
                return;
            }
            if (event.key === 'Home' || event.key === 'End') {
                if (this.jumpAuditLog(
                    event.key === 'Home' ? 'newest' : 'oldest')) {
                    event.preventDefault();
                }
                return;
            }
            if (event.key !== 'ArrowUp' && event.key !== 'ArrowDown') return;
            const step = event.repeat ? 3 : 1;
            if (this.stepAuditLog(
                event.key === 'ArrowDown' ? 1 : -1, step)) {
                event.preventDefault();
            }
        };
        window.addEventListener('keydown', this.alertLogKeyListener);
        if (typeof ResizeObserver !== 'undefined') {
            const target = this.element.parentElement;
            if (target) {
                this.resizeObserver = new ResizeObserver(() => this._autoFit());
                this.resizeObserver.observe(target);
            }
        }
        this._renderPanel();
        this._renderInfo();
        this.refreshTimer = window.setInterval(() => {
            if (this.activePanel === 'watchlist') this._refresh();
            else if (this.activePanel === 'objects') this.refreshObjectsIfOpen();
            else if (this.activePanel === 'sources') {
                this.options.onSourcesRefresh?.();
                this._renderSourcesPanel();
            }
        }, REFRESH_MS);
        if (this.activePanel === 'watchlist') {
            window.setTimeout(() => this._refresh(), 30);
        }
        window.setTimeout(() => this._autoFit(), 60);
    }

    /** 当前面板（`watchlist` / `alerts` / `objects` / `''`） */
    get panelName(): string {
        return this.activePanel;
    }

    private _railButton(icon: string, title: string,
                        run: (event?: MouseEvent) => void): HTMLButtonElement {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'desk-side-rail-btn';
        button.title = title;
        button.setAttribute('aria-label', title);
        button.innerHTML = icon;
        button.addEventListener('click',
            (event) => run(event as unknown as MouseEvent));
        return button;
    }

    /** 右侧栏 PI 按钮：菜单右上角贴着鼠标（向左、向下展开）✓ */
    private _openPiMenu(event?: MouseEvent): void {
        const button = this.piButton;
        const rect = button ? button.getBoundingClientRect() : null;
        const rawX = Number(event?.clientX);
        const rawY = Number(event?.clientY);
        const x = Number.isFinite(rawX) && rawX > 0 ? rawX
            : Number(rect?.right || 0);
        const y = Number.isFinite(rawY) && rawY > 0 ? rawY
            : Number(rect?.top || 0);
        showMenuTopRight(x, y, [
            {
                label: ct('侧栏打开'),
                title: ct('在右侧栏嵌入默认 PI 会话（只读预览文件）'),
                run: () => this.setPanel('pi'),
            },
            {
                label: ct('PI 助手打开'),
                title: ct('打开 / 切换到 PI 助手页的默认会话'),
                run: () => this.options.onOpenPiAssistant?.(),
            },
            {
                label: ct('PI 悬浮球'),
                title: ct('打开 PI 悬浮球 / 悬浮对话窗'),
                run: () => this.options.onOpenPiFloat?.(),
            },
        ]);
    }

    private _ensureSidePi(): ChartSidePi {
        if (!this.sidePi) {
            this.sidePi = new ChartSidePi({
                onCommand: (cmd, payload) =>
                    this.options.onCommand?.(cmd, payload),
                onToast: (level, text) => this.options.onToast?.(level, text),
                onOpenPiAssistant: (path, line) =>
                    this.options.onOpenPiAssistant?.(path, line),
                onOpenEditorPi: (path, line) =>
                    this.options.onOpenEditorPi?.(path, line),
                onOpenPiFloat: () => this.options.onOpenPiFloat?.(),
                getSettings: () => this.options.getSettings?.() || {},
                getTheme: () => this.options.getTheme?.() || 'dark',
            });
        }
        return this.sidePi;
    }

    /** app.ts 广播的 PI 补丁 → 转给侧栏 PI 会话页 ✓ */
    piOnPatch(patch: Record<string, unknown>): void {
        this.sidePi?.piOnPatch(patch);
    }

    /** app.ts 收到 `editor_file`：侧栏 PI 会话页等待的路径 → 只读预览消费 ✓ */
    previewEditorFile(file: Record<string, unknown>): boolean {
        return this.sidePi?.previewEditorFile(file) === true;
    }

    /** 设置页 PI 设置变化 → 转发给已打开的会话 ✓ */
    setPiSettings(values: Record<string, unknown>): void {
        this.sidePi?.setPiSettings(values);
    }

    private _loadPrefs(): void {
        // ★ 用户要求（2026-12-26）：**新建的图表（本地 / 实时）右侧栏默认收起**，
        //   只有用户点了右侧图标才显示 ✓
        //   → 初始状态一律 `''`：不再拿「全局上次用的面板」当默认（那样新建的
        //   图表会被上一次留下的 watchlist 直接撑开 ✗）。
        //   上次开着哪一页由 `restoreSidePanel()` 按「布局 key / 数据集」scope
        //   恢复（见 chart-page-shared.ts），跟单张图表一一对应 ✓
        this.preferredPanel = '';
        this.activePanel = '';
        try {
            const raw = JSON.parse(readStorage(SORT_KEY) || 'null');
            if (raw && ['default', 'code', 'last', 'pct'].includes(
                    String(raw.key))) {
                this.sortKey = raw.key as SortKey;
                this.sortDir = raw.dir === -1 ? -1 : 1;
            }
        } catch { /* ignore */ }
        try {
            const list = JSON.parse(readStorage(SECTIONS_KEY) || '[]');
            if (Array.isArray(list)) {
                for (const id of list) this.collapsed.add(String(id));
            }
        } catch { /* ignore */ }
        const savedTab = readStorage(ALERT_TAB_KEY);
        this.alertView = savedTab === 'log' ? 'log' : 'list';
        this.alertPrefs = {
            sound: readStorage(ALERT_SOUND_KEY) !== '0',
            desktop: readStorage(ALERT_DESKTOP_KEY) !== '0',
        };
        try {
            const list = JSON.parse(
                readStorage(OBJECT_SECTIONS_KEY) || '[]');
            if (Array.isArray(list)) {
                for (const id of list) this.objectCollapsed.add(String(id));
            }
        } catch { /* ignore */ }
        try {
            const list = JSON.parse(readStorage(DATA_COLUMNS_KEY) || '[]');
            if (Array.isArray(list)) {
                for (const id of list) this.dataHidden.add(String(id));
            }
        } catch { /* ignore */ }
    }

    private _resolveScope(): string {
        try {
            return String(this.options.widthScope?.() || '');
        } catch {
            return '';
        }
    }

    /** 当前面板允许的最大宽度：PI 会话页动态到窗口 60%（≥50%），其它 480 ✓ */
    private _maxPanelWidth(panel: SidePanelName | '' = this.activePanel): number {
        const viewport = Number(window.innerWidth
            || (document.documentElement
                && document.documentElement.clientWidth) || 0);
        if (panel === 'pi' && Number.isFinite(viewport) && viewport > 0) {
            return Math.max(MAX_PANEL_WIDTH,
                Math.floor(viewport * PI_PANEL_MAX_RATIO));
        }
        return MAX_PANEL_WIDTH;
    }

    private _widthKey(scope = this.widthScopeId): string {
        return scope
            ? `${WIDTH_KEY_PREFIX}.${encodeURIComponent(scope)}`
            : WIDTH_KEY;
    }

    /** 切换布局 / 格：各自记住面板宽度 ✓ */
    setScope(next?: string): void {
        const scope = next === undefined ? this._resolveScope()
            : String(next || '');
        if (scope === this.widthScopeId) return;
        writeStorage(this._widthKey(), String(this.width));
        this.widthScopeId = scope;
        const savedWidth = Number(readStorage(this._widthKey())
            || readStorage(WIDTH_KEY) || 0);
        if (Number.isFinite(savedWidth) && savedWidth >= MIN_PANEL_WIDTH) {
            this.width = Math.min(this._maxPanelWidth('pi'),
                Math.max(MIN_PANEL_WIDTH, Math.round(savedWidth)));
        }
        this.panel.style.width = `${Math.max(MIN_PANEL_WIDTH,
            Math.min(this.width, this._maxPanelWidth()))}px`;
    }

    setAlertPrefs(prefs: { sound?: boolean; desktop?: boolean }): void {
        const next = {
            sound: prefs?.sound !== false,
            desktop: prefs?.desktop !== false,
        };
        this.alertPrefs = next;
        writeStorage(ALERT_SOUND_KEY, next.sound ? '1' : '0');
        writeStorage(ALERT_DESKTOP_KEY, next.desktop ? '1' : '0');
        if (this.activePanel === 'alerts') this._renderPanel();
    }

    /** 图表侧栏预警图标同步通知免打扰状态 ✓ */
    setNotifyDnd(active: boolean, label = ''): void {
        this.alertButton.style.boxShadow = active
            ? 'inset 0 0 0 2px #ffb74d' : '';
        this.alertButton.title = active
            ? `预警 · ${label || '免打扰中'}` : '预警';
    }

    /** 账户页持仓 / 委托 → 右侧品种卡联动显示 ✓ */
    setAccount(payload: Record<string, unknown> | null | undefined,
               symbol = ''): void {
        if (!payload || payload.empty) {
            this.accountSummary = null;
            this._renderInfo();
            return;
        }
        const target = String(symbol || this.currentSymbol || '');
        const tables = (payload.tables || {}) as Record<string, any>;
        const pos = tables.positions || {};
        const ord = tables.orders || {};
        const posRaw = Array.isArray(pos.raw) ? pos.raw : [];
        const ordRaw = Array.isArray(ord.raw) ? ord.raw : [];
        const match = (row: any): boolean => {
            const sym = String(row?.symbol || '');
            return !target || !sym || sym === target;
        };
        let long = 0;
        let short = 0;
        for (const row of posRaw) {
            if (!match(row)) continue;
            const volume = Math.abs(Number(row.volume ?? row.qty ?? 0) || 0);
            const side = String(row.side || '').toLowerCase();
            if (/多|long|buy/.test(side)) long += volume;
            else if (/空|short|sell/.test(side)) short += volume;
        }
        let orders = ordRaw.length
            ? ordRaw.filter(match).length
            : (Array.isArray(ord.rows) ? ord.rows.length : 0);
        const labels = Array.isArray(payload.labels) ? payload.labels : [];
        const index = Number(payload.index ?? 0);
        const label = String(payload.label || payload.account_label
            || labels[index] || labels[0] || '');
        this.accountSummary = {
            label, long, short, orders, symbol: target,
        };
        this._renderInfo();
    }

    private _saveSectionsSoon(): void {
        if (this.collapsedSaveTimer !== undefined) {
            window.clearTimeout(this.collapsedSaveTimer);
        }
        this.collapsedSaveTimer = window.setTimeout(() => {
            this.collapsedSaveTimer = undefined;
            writeStorage(SECTIONS_KEY, JSON.stringify([...this.collapsed]));
        }, 100);
    }

    /** 当前打开的侧栏页面（'' = 全收起）—— 图表面板状态存 / 恢复用 ✓
     *  ⚠ 不能叫 `panel`：那已经是面板容器 div（`this.panel`）✗ */
    get currentPanel(): string {
        return this.activePanel;
    }

    setPanel(name: string): void {
        const next: SidePanelName = name === 'watchlist' || name === 'alerts'
            || name === 'objects' || name === 'sources' || name === 'pi'
            ? name : '';
        this.preferredPanel = next;
        this.autoCollapsed = false;
        this.activePanel = next;
        if (next !== 'sources' && this.sourceCountdownTimer !== undefined) {
            window.clearTimeout(this.sourceCountdownTimer);
            this.sourceCountdownTimer = undefined;
        }
        // ⚠ 只作「上次用过的面板」留档（排查 / 以后要用），**不再当初始状态** ✓
        writeStorage(PANEL_KEY, next);
        this._applyPanelState();
        this._renderPanel();
        if (next === 'watchlist') this._refresh();
        if (next === 'sources') this.options.onSourcesRefresh?.();
        if (next === 'pi') this._ensureSidePi().openDefaultSession();
    }

    /** 更新统一行情源快照（后端 `market_sources` / `market_status.sources`）✓ */
    setSources(rows: unknown, autoRetryPaused?: boolean): void {
        this.marketSources = Array.isArray(rows)
            ? rows.filter((row): row is Record<string, unknown> =>
                !!row && typeof row === 'object') : [];
        if (typeof autoRetryPaused === 'boolean') {
            this.autoRetryPaused = autoRetryPaused;
        }
        if (this.activePanel === 'sources') this._renderSourcesPanel();
    }

    private _applyPanelState(): void {
        const open = !!this.activePanel;
        this.panel.style.display = open ? '' : 'none';
        this.resizeHandle.style.display = open ? '' : 'none';
        this.panel.style.width = `${Math.max(MIN_PANEL_WIDTH,
            Math.min(this.width, this._maxPanelWidth()))}px`;
        const titles: Record<string, string> = {
            watchlist: '自选', alerts: '预警', objects: '对象 / 数据',
            sources: '行情源状态', pi: 'PI 会话',
        };
        this.panelTitle.textContent = titles[this.activePanel] || '自选';
        this.objectSettingsButton.style.display = this.activePanel === 'objects'
            ? '' : 'none';
        this.headRefreshButton.style.display = this.activePanel === 'pi'
            ? 'none' : '';
        this.headAddButton.style.display = this.activePanel === 'pi'
            ? 'none' : '';
        this.infoCard.style.display = this.activePanel === 'watchlist'
            ? '' : 'none';
        this.panelBody.classList.toggle('desk-side-pi-host',
            this.activePanel === 'pi');
        const pairs: Array<[HTMLButtonElement, SidePanelName]> = [
            [this.watchButton, 'watchlist'],
            [this.alertButton, 'alerts'],
            [this.objectButton, 'objects'],
            [this.sourceButton, 'sources'],
            [this.piButton, 'pi'],
        ];
        for (const [button, name] of pairs) {
            const on = this.activePanel === name;
            button.classList.toggle('on', on);
            button.setAttribute('aria-pressed', on ? 'true' : 'false');
        }
    }

    /** 小窗口自动折叠 / 变宽恢复（不覆盖用户手动选择的偏好）✓ */
    private _autoFit(): void {
        const host = this.element.parentElement;
        const width = Number(host?.clientWidth || 0);
        if (!(width > 0)) return;
        if (width < 720) {
            if (this.activePanel && !this.autoCollapsed) {
                this.autoCollapsed = true;
                this.activePanel = '';
                this._applyPanelState();
            }
            return;
        }
        if (width >= 820 && this.autoCollapsed) {
            this.autoCollapsed = false;
            if (this.preferredPanel) {
                this.activePanel = this.preferredPanel;
                this._applyPanelState();
            }
        }
        if (this.activePanel) {
            this.panel.style.width = `${Math.max(MIN_PANEL_WIDTH,
                Math.min(this.width, this._maxPanelWidth()))}px`;
        }
    }

    /**
     * 图表 ↔ 右侧栏拖动条（改面板宽度）。
     *
     * ⚠ 拖动期间**一帧只改一次宽度**（rAF 节流）：以前每个 pointermove 都写
     *   `panel.style.width`，加上图表 ResizeObserver 和侧栏内容重排，QtWebEngine
     *   在拖动时容易卡死 / 闪退（2026-12-27 实测）。这里只写样式、不读布局；
     *   上限在按下时算一次（拖动中窗口大小不会变）。
     */
    private _bindResize(): void {
        this.resizeHandle.addEventListener('pointerdown', (event: PointerEvent) => {
            if (event.button !== 0) return;
            event.preventDefault();
            // ★ 不调用 pointer capture：window 上的 pointermove 已覆盖整个窗口，
            //   也避免 QtWebEngine 在 pointer capture 下拖拽改布局时原生闪退
            //   （2026-12-27 用户实测：拖图表 ↔ 侧栏中间拖动条时闪退）
            document.body?.classList.add('desk-resizing-side');
            const startX = event.clientX;
            const limit = this._maxPanelWidth();
            const startWidth = Math.max(MIN_PANEL_WIDTH,
                Math.min(this.width, limit));
            let pendingWidth = startWidth;
            let frame = 0;
            let frameId = 0;
            let finished = false;
            const apply = (): void => {
                frame = 0;
                if (finished) return;
                if (pendingWidth !== this.width) {
                    this.width = pendingWidth;
                    this.panel.style.width = `${pendingWidth}px`;
                }
            };
            const schedule = (): void => {
                if (frame || finished) return;
                frame = 1;
                const host = (typeof window !== 'undefined'
                    ? window : globalThis) as {
                    requestAnimationFrame?: (cb: () => void) => number;
                };
                if (typeof host.requestAnimationFrame === 'function') {
                    frameId = host.requestAnimationFrame(() => {
                        frameId = 0;
                        apply();
                    }) || 1;
                } else {
                    apply();
                }
            };
            const move = (ev: PointerEvent) => {
                pendingWidth = Math.max(MIN_PANEL_WIDTH, Math.min(limit,
                    Math.round(startWidth - (ev.clientX - startX))));
                schedule();
            };
            const up = () => {
                if (finished) return;
                finished = true;
                if (frame && frameId) {
                    const host = (typeof window !== 'undefined'
                        ? window : globalThis) as {
                        cancelAnimationFrame?: (id: number) => void;
                    };
                    try { host.cancelAnimationFrame?.(frameId); } catch { /* ignore */ }
                    frame = 0;
                    frameId = 0;
                }
                this.width = pendingWidth;
                this.panel.style.width = `${pendingWidth}px`;
                window.removeEventListener('pointermove', move);
                window.removeEventListener('pointerup', up);
                window.removeEventListener('pointercancel', up);
                window.removeEventListener('blur', up);
                document.body?.classList.remove('desk-resizing-side');
                writeStorage(this._widthKey(), String(this.width));
                if (!this.widthScopeId) {
                    writeStorage(WIDTH_KEY, String(this.width));
                }
            };
            window.addEventListener('pointermove', move);
            window.addEventListener('pointerup', up);
            window.addEventListener('pointercancel', up);
            window.addEventListener('blur', up);
        });
    }

    syncBookButton(visible: boolean): void {
        this.bookButton.classList.toggle('on', !!visible);
        this.bookButton.setAttribute('aria-pressed',
            visible ? 'true' : 'false');
    }

    setRows(rows: WatchQuoteRow[]): void {
        for (const row of rows || []) {
            if (!row || typeof row !== 'object') continue;
            const symbol = String(row.symbol || '').trim();
            if (!symbol) continue;
            const previous = this.rows.get(symbol) || {};
            const merged: WatchQuoteRow = { ...previous };
            for (const [key, value] of Object.entries(row)) {
                if (value !== undefined) {
                    (merged as Record<string, unknown>)[key] = value;
                }
            }
            merged.symbol = symbol;
            this.rows.set(symbol, merged);
        }
        if (this.activePanel === 'watchlist') this._renderPanel();
        this._renderInfo();
    }

    /** 数据质量 / 来源（状态条 / 水印徽标 / 右侧面板统一消费）✓ */
    setDataQuality(quality: unknown): void {
        this.dataQuality = quality && typeof quality === 'object'
            ? { ...(quality as Record<string, unknown>) } : null;
        if (this.activePanel === 'watchlist') this._renderInfo();
        if (this.activePanel === 'sources') this._renderSourcesPanel();
    }

    setCurrent(symbol: string, name = '',
               info?: Record<string, unknown>): void {
        this.setScope();
        const next = String(symbol || '');
        let changed = false;
        if (next !== this.currentSymbol) {
            this.currentSymbol = next;
            this.currentName = String(name || '');
            this.currentInfo = {};
            changed = true;
        } else if (name && name !== this.currentName) {
            this.currentName = String(name);
            changed = true;
        }
        if (info && typeof info === 'object') {
            this.currentInfo = { ...this.currentInfo, ...info };
            changed = true;
        }
        if (!changed) return;
        if (this.activePanel === 'watchlist') this._renderPanel();
        this._renderInfo();
    }

    setAlerts(items: Array<Record<string, unknown>>,
              log: Array<Record<string, unknown>> = []): void {
        this.alertItems = Array.isArray(items) ? items : [];
        this.alertLog = Array.isArray(log) ? log : [];
        if (this.activePanel === 'alerts') this._renderPanel();
    }

    setAlertTemplates(items: Array<Record<string, unknown>>): void {
        this.alertTemplates = Array.isArray(items) ? items : [];
    }

    /** 仅同步审计 / 触发日志（不重建预警列表 ✓） */
    setAlertLogOnly(log: Array<Record<string, unknown>>): void {
        this.alertLog = Array.isArray(log) ? log : [];
        if (this.activePanel === 'alerts') this._renderPanel();
    }

    /** 后端 exports 补丁：记录导出文件是否存在 / 大小（审计历史展示用 ✓） */
    setExportFiles(items: Array<Record<string, unknown>>): void {
        this.exportFiles.clear();
        for (const item of Array.isArray(items) ? items : []) {
            if (!item || typeof item !== 'object') continue;
            const name = String(item.name || '');
            if (!name) continue;
            this.exportFiles.set(name, {
                exists: item.exists !== false,
                size: Math.max(0, Number(item.size || 0) || 0),
            });
        }
        if (this.activePanel === 'alerts') this._renderPanel();
    }

    /** 打开导出菜单时主动拉一次 exports 补丁刷新文件状态（1.5s 节流）✓ */
    private _refreshExportFiles(): void {
        if (!this.options.onRefreshExports) return;
        const now = Date.now();
        if (now - this.lastExportRefreshAt < 1500) return;
        this.lastExportRefreshAt = now;
        try {
            this.options.onRefreshExports();
        } catch { /* ignore */ }
    }

    private _formatExportSize(bytes: number): string {
        const value = Math.max(0, Number(bytes) || 0);
        if (value >= 1024 * 1024) {
            return `${(value / (1024 * 1024)).toFixed(1)}MB`;
        }
        if (value >= 1024) return `${(value / 1024).toFixed(1)}KB`;
        return `${value}B`;
    }

    /** 面板控件正在交互（原生下拉展开 / 输入框聚焦）→ 不能整块重建 ✓ */
    private _panelControlBusy(): boolean {
        const active = document.activeElement as HTMLElement | null;
        if (!active || !this.panelBody.contains(active)) return false;
        const tag = String(active.tagName || '').toLowerCase();
        return tag === 'select' || tag === 'input' || tag === 'textarea';
    }

    refreshObjectsIfOpen(): void {
        if (this.activePanel !== 'objects') return;
        // ★ 定时 / 数据更新刷新会清空 panelBody → 原生下拉菜单（如「画线工具…」）
        //   展开几秒就被销毁 ✗；用户没选择 / 没点别处前保持菜单不动 ✓
        if (this._panelControlBusy()) return;
        this._renderPanel();
    }

    refreshDataIfOpen(): void {
        if (this.activePanel !== 'objects') return;
        if (this._panelControlBusy()) return;
        this._renderPanel();
    }

    private _refresh(): void {
        if (!collectWatchSymbols().length) return;
        this.options.onRefresh?.();
    }

    private _addCurrent(): void {
        const symbol = this.currentSymbol;
        if (!symbol) {
            this.options.onRefresh?.();
            return;
        }
        // ★ 本地图表：+ = 收藏到「本地收藏」（本地图表专属分组 ✓）
        if (this.options.local) {
            if (addLocalFavorite(symbol)) {
                this._renderPanel();
                this._renderInfo();
                this.options.onToast?.('success',
                    `已收藏到本地收藏：${symbol}`);
            } else {
                this.options.onToast?.('info', '该品种已在本地收藏里');
            }
            return;
        }
        if (addToGroup('all', symbol)) {
            this._renderPanel();
            this._renderInfo();
            this._refresh();
        } else {
            this.options.onToast?.('info', '该品种已在自选里');
        }
    }

    /** 本地 CSV / 通达信裸名：不能进入在线收藏 / 在线分组 ✓ */
    private _isLocalSymbol(symbol: string): boolean {
        return watchSourceOf(symbol) === 'local';
    }

    private _sections(): Array<{
        id: string; label: string; symbols: string[]; custom: boolean;
        local?: boolean;
    }> {
        const out: Array<{
            id: string; label: string; symbols: string[]; custom: boolean;
            local?: boolean;
        }> = [];
        // ★ 本地图表专属：本地收藏排最前面（只有本地图表才有 ✓）
        if (this.options.local) {
            out.push({ id: 'localFavorites', label: '本地收藏',
                symbols: localFavorites(), custom: false, local: true });
        }
        const all = groupSymbols('all');
        if (all.length) {
            out.push({ id: 'all', label: '自选', symbols: all, custom: false });
        }
        const fav = favorites();
        if (fav.length) {
            out.push({ id: 'favorites', label: '收藏', symbols: fav,
                custom: false });
        }
        for (const group of customGroups()) {
            out.push({ id: group.id, label: group.label,
                symbols: group.symbols || [], custom: true });
        }
        return out;
    }

    private _sortedSymbols(symbols: string[]): string[] {
        if (this.sortKey === 'default') return symbols.slice();
        const out = symbols.slice();
        const valueOf = (symbol: string, key: SortKey): number => {
            const row = this.rows.get(symbol) || {};
            const value = numberValue(key === 'pct' ? row.chg_pct : row.last);
            return value === null ? -Infinity : value;
        };
        out.sort((a, b) => {
            let diff = 0;
            if (this.sortKey === 'code') {
                diff = splitSymbol(a).code.localeCompare(splitSymbol(b).code);
            } else {
                diff = valueOf(a, this.sortKey) - valueOf(b, this.sortKey);
            }
            if (!diff) diff = a.localeCompare(b);
            return diff * this.sortDir;
        });
        return out;
    }

    private _renderPanel(): void {
        // ★ 自选面板：结构没变 → **只更新数字**（一个 DOM 节点都不新建）✓
        //   行情 2Hz 推来 → 以前每拍 `panelBody.textContent=''` 整块重建 ✗
        if (this.activePanel === 'watchlist' && this._patchWatchValues()) {
            this._renderInfo();
            return;
        }
        this.panelBody.textContent = '';
        if (this.activePanel === 'pi') {
            const side = this._ensureSidePi();
            this.panelBody.appendChild(side.element);
        } else if (this.activePanel === 'watchlist') this._renderWatchlist();
        else if (this.activePanel === 'alerts') this._renderAlerts();
        else if (this.activePanel === 'objects') this._renderObjects();
        else if (this.activePanel === 'sources') this._renderSourcesPanel();
        this._renderInfo();
    }

    /** 行情源状态面板：每个源 + 最近错误 + 重试倒计时 + 单源重连 ✓ */
    private _renderSourcesPanel(): void {
        this.panelBody.textContent = '';
        if (this.sourceCountdownTimer !== undefined) {
            window.clearTimeout(this.sourceCountdownTimer);
            this.sourceCountdownTimer = undefined;
        }
        if (this.dataQuality && this.dataQuality.label) {
            const dq = this.dataQuality;
            const kind = String(dq.kind || 'unknown');
            const line = document.createElement('div');
            line.className = `desk-side-source-quality kind-${kind}`;
            const parts = [ct(String(dq.label || ''))];
            const sourceText = dq.source_label
                ? localizeSourceLabel(dq.source_label) : '';
            if (sourceText) parts.push(sourceText);
            if (Number(dq.bars)) {
                parts.push(ctf('{v1} 根', { v1: Number(dq.bars) }));
            }
            if (dq.last_bar_time) {
                parts.push(ctf('末根 {v1}', { v1: String(dq.last_bar_time) }));
            }
            if (Number(dq.gap_count)) {
                parts.push(ctf('缺口 {v1}', { v1: Number(dq.gap_count) }));
            }
            if (dq.synthetic) parts.push(ct('非真实行情'));
            const head = document.createElement('div');
            head.className = 'desk-side-source-quality-main';
            head.textContent = ctf('当前数据质量：{v1}', {
                v1: parts.filter(Boolean).join(' · '),
            });
            line.appendChild(head);
            line.title = [localizeQualityNote(dq.note),
                sourceText ? ctf('数据源：{v1}', { v1: sourceText }) : '',
                dq.last_bar_time ? ctf('最后更新：{v1}', {
                    v1: String(dq.last_bar_time) }) : '']
                .filter(Boolean).join('\n');
            if (dq.note) {
                const note = document.createElement('div');
                note.className = 'desk-side-source-quality-note';
                note.textContent = localizeQualityNote(dq.note);
                line.appendChild(note);
            }
            this.panelBody.appendChild(line);
        }
        if (!this.marketSources.length) {
            const empty = document.createElement('div');
            empty.className = 'desk-side-empty';
            empty.textContent = ct('正在读取行情源状态…');
            this.panelBody.appendChild(empty);
            return;
        }
        const rows = this.marketSources.slice();
        for (const row of rows) {
            const kind = String(row.kind || '');
            const state = String(row.state || 'unknown');
            const rawLabel = String(row.label || kind || '行情源');
            const label = localizeSourceLabel(rawLabel);
            const reason = String(row.reason || '');
            const retryAt = Number(row.retry_at || 0);
            const lastError = String(row.last_error || '');
            const recoveredAt = Number(row.recovered_at || 0);
            const history = Array.isArray(row.history)
                ? row.history as Array<Record<string, unknown>> : [];
            const line = document.createElement('div');
            line.className = `desk-side-source-row state-${state}`;
            line.dataset.kind = kind;
            const head = document.createElement('div');
            head.className = 'desk-side-source-head';
            const name = document.createElement('b');
            name.textContent = label;
            const headRight = document.createElement('span');
            headRight.className = 'desk-side-source-head-right';
            const badge = document.createElement('span');
            badge.className = `desk-side-source-state ${state}`;
            badge.textContent = state;
            headRight.appendChild(badge);
            if (history.length) {
                const histBtn = document.createElement('button');
                histBtn.type = 'button';
                histBtn.className = 'desk-side-source-history-btn';
                const open = this.sourceExpanded.has(kind);
                histBtn.textContent = `${open ? '▾' : '▸'} `
                    + ctf('历史 {v1}', { v1: history.length });
                histBtn.title = ct('展开最近 5 条错误历史');
                histBtn.addEventListener('click', (event) => {
                    event.preventDefault();
                    event.stopPropagation();
                    if (this.sourceExpanded.has(kind)) {
                        this.sourceExpanded.delete(kind);
                    } else {
                        this.sourceExpanded.add(kind);
                    }
                    this._renderSourcesPanel();
                });
                headRight.appendChild(histBtn);
            }
            head.append(name, headRight);
            const sub = document.createElement('div');
            sub.className = 'desk-side-source-sub';
            const parts = [];
            if (reason) parts.push(ct(reason));
            if (state === 'live' && lastError) {
                parts.push(ctf('已恢复 · 上次：{v1}', {
                    v1: ct(lastError),
                }));
            } else if (state === 'live' && recoveredAt) {
                parts.push(ct('已恢复'));
            }
            const clock = retryClock(retryAt);
            if (retryAt > 0) {
                const left = Math.max(0, Math.ceil(
                    retryAt * 1000 - Date.now()) / 1000);
                if (this.autoRetryPaused) {
                    parts.push(left > 0
                        ? ctf('自动重试已暂停（原定 {v1}）', {
                            v1: clock || ctf('{v1}s 后', { v1: left }),
                        })
                        : ct('自动重试已暂停'));
                } else {
                    parts.push(left > 0
                        ? ctf('{v1} 后重试（{v2}）', {
                            v1: `${left}s`, v2: clock,
                        })
                        : ct('正在重试…'));
                }
                line.title = ctf('下一次自动重试：{v1}', {
                    v1: clock || '--',
                });
            } else if (!row.available) {
                parts.push(ct('未连接'));
            }
            sub.textContent = parts.join(' · ') || ct('运行正常');
            const actions = document.createElement('div');
            actions.className = 'desk-side-source-actions';
            const reconnect = document.createElement('button');
            reconnect.type = 'button';
            reconnect.className = 'desk-book-btn plain';
            reconnect.textContent = state === 'live' ? ct('刷新') : ct('重连');
            reconnect.title = state === 'live'
                ? ct('刷新该行情源状态')
                : ctf('重新连接 {v1}', { v1: label });
            reconnect.addEventListener('click', (event) => {
                event.preventDefault();
                event.stopPropagation();
                if (state === 'live') {
                    this.options.onSourcesRefresh?.();
                } else if (row.login_entry && this.options.onOpenLogin) {
                    // 5 个固定登录接口：未登录时「重连」= 顶栏加号里的登录入口 ✓
                    this.options.onOpenLogin(kind);
                } else {
                    this.options.onSourceReconnect?.(kind);
                }
            });
            actions.appendChild(reconnect);
            line.append(head, sub, actions);
            if (this.sourceExpanded.has(kind) && history.length) {
                const histBox = document.createElement('div');
                histBox.className = 'desk-side-source-history';
                const items = history.slice(-5).reverse();
                for (const item of items) {
                    const at = Number(item.at || 0);
                    const h = document.createElement('div');
                    h.className = 'desk-side-source-history-row';
                    const time = at > 0
                        ? new Date(at * 1000).toLocaleTimeString([], {
                            hour: '2-digit', minute: '2-digit', second: '2-digit',
                            hour12: false })
                        : '--';
                    h.textContent = `${time} [${String(item.state || '')}] `
                        + `${String(item.reason || item.error || '')}`;
                    histBox.appendChild(h);
                }
                line.appendChild(histBox);
            }
            this.panelBody.appendChild(line);
        }
        const foot = document.createElement('div');
        foot.className = 'desk-side-source-foot';
        const all = document.createElement('button');
        all.type = 'button';
        all.className = 'desk-book-btn plain';
        all.textContent = ct('全部重连');
        all.title = ct('重置退避并依次重连所有异常行情源（快捷键 Alt+Shift+R 强制刷新）');
        all.addEventListener('click', () => this.options.onSourceReconnect?.('all'));
        const reset = document.createElement('button');
        reset.type = 'button';
        reset.className = 'desk-book-btn plain';
        reset.textContent = ct('重置退避');
        reset.title = ct('只清零失败计数，不立即重连');
        reset.addEventListener('click', () => this.options.onSourceReconnect?.('reset'));
        const refresh = document.createElement('button');
        refresh.type = 'button';
        refresh.className = 'desk-book-btn plain';
        refresh.textContent = ct('刷新');
        refresh.addEventListener('click', () => {
            this.options.onSourcesRefresh?.();
            this._renderSourcesPanel();
        });
        const pause = document.createElement('button');
        pause.type = 'button';
        pause.className = 'desk-book-btn plain';
        pause.textContent = this.autoRetryPaused ? ct('全部恢复') : ct('全部暂停');
        pause.title = this.autoRetryPaused
            ? ct('恢复全部行情源自动重连')
            : ct('暂停全部行情源自动重连（手动重试仍可用）');
        pause.addEventListener('click', () => {
            this.autoRetryPaused = !this.autoRetryPaused;
            this.options.onSourceAutoRetryToggle?.(this.autoRetryPaused);
            this._renderSourcesPanel();
        });
        foot.append(all, reset, refresh, pause);
        this.panelBody.appendChild(foot);
        // 有 retry_at 的源 → 每秒刷新一次倒计时（只重绘面板，不重复请求后端）
        if (rows.some((row) => Number(row.retry_at || 0) > 0)) {
            this.sourceCountdownTimer = window.setTimeout(() => {
                this.sourceCountdownTimer = undefined;
                if (this.activePanel === 'sources') this._renderSourcesPanel();
            }, 1000);
        }
    }

    /** 自选面板的**结构签名**（分组 / 成员 / 排序 / 折叠 / 选中 / 本地模式）✓ */
    private _watchStructSig(): string {
        const sections = this._sections().map((section) => ({
            id: section.id,
            label: section.label,
            symbols: this._sortedSymbols(section.symbols),
            collapsed: this.collapsed.has(section.id),
            expanded: this.expandedSections.has(section.id),
        }));
        return JSON.stringify({
            sections,
            selected: [...this.selected].sort(),
            sortKey: this.sortKey,
            sortDir: this.sortDir,
            local: !!this.options.local,
            current: this.currentSymbol,
        });
    }

    /**
     * 只把行情数字 / 颜色 / 迷你走势写到**已有**的行节点上 ✓
     *
     * @returns 结构没变（已就地更新）→ true；结构变了 → false（走整块重建）
     */
    private _patchWatchValues(): boolean {
        if (!this.watchRowDom.size) return false;
        // ★ 面板被关掉时 `_renderPanel()` 会把 panelBody 清空 → 缓存的行还在、
        //   但已经不在 DOM 里了 → 这时候必须**整块重建**，否则开关一次面板就白板 ✗
        //   （用户 2026-12-26：「初始有分组 → 点自选关掉 → 再点开 → 分组没了」）
        const sample = this.watchRowDom.values().next().value;
        if (!sample || !this.panelBody.contains(sample.row)) return false;
        if (this._watchStructSig() !== this.watchSig) return false;
        for (const parts of this.watchRowDom.values()) {
            const quote = this.rows.get(parts.symbol) || {};
            const decimals = Number(quote.decimals ?? 2);
            const lastText = formatNumber(quote.last, decimals);
            if (parts.last.textContent !== lastText) {
                parts.last.textContent = lastText;
            }
            const pctText = formatPct(quote.chg_pct);
            if (parts.pct.textContent !== pctText) {
                parts.pct.textContent = pctText;
            }
            const pctClass = 'desk-watch-pct ' + changeClass(quote.chg_pct);
            if (parts.pct.className !== pctClass) parts.pct.className = pctClass;
            const series = Array.isArray(quote.spark) ? quote.spark : [];
            const up = (numberValue(quote.chg_pct) ?? 0) >= 0;
            const sparkKey = series.length >= 2
                ? `${series.length}|${series[0]}|${series[series.length - 1]}|${up}`
                : '';
            if (parts.sparkKey !== sparkKey) {
                parts.sparkKey = sparkKey;
                parts.spark.innerHTML = series.length >= 2
                    ? sparkSvg(series, up ? 'var(--desk-up)' : 'var(--desk-down)')
                    : '';
            }
            parts.row.classList.toggle('on',
                parts.symbol === this.currentSymbol);
        }
        return true;
    }

    private _renderWatchlist(): void {
        this.panelBody.textContent = '';
        this.watchRowDom.clear();          // 整块重建 → 节点缓存重来 ✓
        const sections = this._sections();
        if (this.selected.size) {
            const bar = document.createElement('div');
            bar.className = 'desk-watch-selection';
            const label = document.createElement('span');
            label.textContent = `已选 ${this.selected.size}`;
            const addGroup = document.createElement('button');
            addGroup.type = 'button';
            addGroup.className = 'desk-watch-sel-btn';
            addGroup.textContent = '加入分组 ▾';
            addGroup.addEventListener('click', () => {
                const items: MenuItem[] = [
                    ...(this.options.local ? [{
                        label: '本地收藏',
                        run: () => this._addSelected('localFavorites'),
                    }] : []),
                    { label: '收藏', run: () => this._addSelected('favorites') },
                    ...allGroups().map((group) => ({
                        label: group.label,
                        run: () => this._addSelected(group.id),
                    })),
                    { label: '', separator: true },
                    { label: '新建分组…', run: () => this._createGroupWithSelected() },
                ];
                showMenuBelow(addGroup, items);
            });
            const removeGroup = document.createElement('button');
            removeGroup.type = 'button';
            removeGroup.className = 'desk-watch-sel-btn';
            removeGroup.textContent = '移出 ▾';
            removeGroup.addEventListener('click', () => {
                const items: MenuItem[] = [
                    ...(this.options.local ? [{
                        label: '本地收藏',
                        run: () => this._removeSelected('localFavorites'),
                    }] : []),
                    { label: '收藏', run: () => this._removeSelected('favorites') },
                    ...allGroups().map((group) => ({
                        label: group.label,
                        run: () => this._removeSelected(group.id),
                    })),
                ];
                showMenuBelow(removeGroup, items);
            });
            const batchAlert = document.createElement('button');
            batchAlert.type = 'button';
            batchAlert.className = 'desk-watch-sel-btn';
            batchAlert.textContent = '批量预警';
            batchAlert.addEventListener('click', () => {
                this._openBatchAlertDialog([...this.selected]);
            });
            const clear = document.createElement('button');
            clear.type = 'button';
            clear.className = 'desk-watch-sel-btn';
            clear.textContent = '取消';
            clear.addEventListener('click', () => {
                this.selected.clear();
                this._renderPanel();
            });
            bar.append(label, addGroup, removeGroup, batchAlert, clear);
            this.panelBody.appendChild(bar);
        } else {
            const tools = document.createElement('div');
            tools.className = 'desk-watch-tools';
            const newGroup = document.createElement('button');
            newGroup.type = 'button';
            newGroup.className = 'desk-watch-sel-btn desk-watch-newgroup';
            newGroup.textContent = '＋分组';
            newGroup.title = '新建自定义自选分组';
            newGroup.addEventListener('click', () => this._createGroupWithSelected());
            const watchAlert = document.createElement('button');
            watchAlert.type = 'button';
            watchAlert.className = 'desk-watch-sel-btn desk-watch-alert-all';
            watchAlert.textContent = '自选预警';
            watchAlert.title = '为自选 / 收藏 / 分组里的全部品种批量添加预警（最多 200）';
            watchAlert.addEventListener('click', () => {
                this._openBatchAlertDialog(collectWatchSymbols());
            });
            tools.append(newGroup, watchAlert);
            this.panelBody.appendChild(tools);
        }
        if (!sections.length) {
            const empty = document.createElement('div');
            empty.className = 'desk-side-empty';
            empty.textContent = this.currentSymbol
                ? '还没有自选：点右上角 + 把当前品种加入自选'
                : '还没有自选：在图表或行情表点 ☆ 收藏';
            this.panelBody.appendChild(empty);
            return;
        }
        const columns = document.createElement('div');
        columns.className = 'desk-watch-columns';
        const addSort = (key: SortKey, text: string): void => {
            const button = document.createElement('button');
            button.type = 'button';
            button.className = 'desk-watch-sort'
                + (this.sortKey === key ? ' on' : '');
            const arrow = this.sortKey === key
                ? (this.sortDir > 0 ? ' ▲' : ' ▼') : '';
            button.textContent = text + arrow;
            button.title = key === 'code' ? '按代码排序'
                : (key === 'last' ? '按最新价排序' : '按涨跌幅排序');
            button.addEventListener('click', () => {
                if (this.sortKey === key) {
                    this.sortDir = this.sortDir > 0 ? -1 : 1;
                } else {
                    this.sortKey = key;
                    this.sortDir = 1;
                }
                writeStorage(SORT_KEY, JSON.stringify({
                    key: this.sortKey, dir: this.sortDir,
                }));
                this._renderPanel();
            });
            columns.appendChild(button);
        };
        addSort('code', '代码');
        addSort('last', '最新价');
        addSort('pct', '涨跌%');
        const sparkHead = document.createElement('span');
        sparkHead.className = 'desk-watch-spark-head';
        sparkHead.textContent = '走势';
        columns.appendChild(sparkHead);
        this.panelBody.appendChild(columns);
        for (const section of sections) {
            const box = document.createElement('div');
            box.className = 'desk-watch-section';
            box.dataset.group = section.id;
            const head = document.createElement('div');
            head.className = 'desk-watch-section-head';
            head.setAttribute('role', 'button');
            const isCollapsed = this.collapsed.has(section.id);
            const arrow = document.createElement('span');
            arrow.className = 'desk-watch-section-arrow';
            arrow.textContent = isCollapsed ? '▸' : '▾';
            const label = document.createElement('span');
            label.className = 'desk-watch-section-label';
            label.textContent = section.label;
            const count = document.createElement('span');
            count.className = 'desk-watch-section-count';
            count.textContent = String(section.symbols.length);
            head.append(arrow, label, count);
            if (section.local) {
                const settings = document.createElement('button');
                settings.type = 'button';
                settings.className = 'desk-watch-group-btn desk-local-fav-settings-btn';
                settings.textContent = '⚙';
                settings.title = '本地收藏设置（周期 / 长度）';
                settings.setAttribute('aria-label', '本地收藏设置');
                settings.addEventListener('click', (event) => {
                    event.stopPropagation();
                    this._openLocalFavSettings();
                });
                head.append(settings);
            }
            if (section.custom) {
                const rename = document.createElement('button');
                rename.type = 'button';
                rename.className = 'desk-watch-group-btn';
                rename.textContent = '✎';
                rename.title = '重命名分组';
                rename.addEventListener('click', (event) => {
                    event.stopPropagation();
                    const text = window.prompt?.(ct('分组名称'), section.label);
                    if (text && String(text).trim()) {
                        renameGroup(section.id, String(text).trim());
                        this._renderPanel();
                    }
                });
                const del = document.createElement('button');
                del.type = 'button';
                del.className = 'desk-watch-group-btn danger';
                del.textContent = '×';
                del.title = '删除分组';
                del.addEventListener('click', (event) => {
                    event.stopPropagation();
                    const ok = typeof window.confirm === 'function'
                        ? window.confirm(ctf('删除分组「{v1}」？', { v1: section.label }))
                        : true;
                    if (!ok) return;
                    deleteGroup(section.id);
                    this.collapsed.delete(section.id);
                    this.selected.clear();
                    this._renderPanel();
                    this._refresh();
                });
                head.append(rename, del);
            }
            head.addEventListener('click', () => {
                if (this.collapsed.has(section.id)) {
                    this.collapsed.delete(section.id);
                } else {
                    this.collapsed.add(section.id);
                }
                this._saveSectionsSoon();
                this._renderWatchlist();
            });
            head.addEventListener('dragover', (event) => event.preventDefault());
            head.addEventListener('drop', (event) => {
                event.preventDefault();
                this._dropOnGroup(section.id, '');
            });
            box.appendChild(head);
            if (!isCollapsed) {
                if (!section.symbols.length) {
                    const empty = document.createElement('div');
                    empty.className = 'desk-watch-drop-empty';
                    empty.textContent = section.local
                        ? '还没有本地收藏：商品搜索点 ☆ 或图表右键「收藏」'
                        : '空分组 · 拖入品种或右键加入';
                    empty.addEventListener('dragover', (event) =>
                        event.preventDefault());
                    empty.addEventListener('drop', (event) => {
                        event.preventDefault();
                        this._dropOnGroup(section.id, '');
                    });
                    box.appendChild(empty);
                }
                const expanded = this.expandedSections.has(section.id);
                const visible = this._sortedSymbols(section.symbols)
                    .slice(0, expanded ? 200 : 80);
                for (const symbol of visible) {
                    box.appendChild(this._buildRow(section.id, symbol));
                }
                if (section.symbols.length > 80) {
                    const more = document.createElement('button');
                    more.type = 'button';
                    more.className = 'desk-watch-sel-btn desk-watch-more';
                    more.textContent = expanded
                        ? '收起（仅显示前 80）'
                        : `显示全部（${Math.min(200, section.symbols.length)}）`;
                    more.title = '大列表管理：分组最多显示 200 个品种';
                    more.addEventListener('click', (event) => {
                        event.stopPropagation();
                        if (expanded) this.expandedSections.delete(section.id);
                        else this.expandedSections.add(section.id);
                        this._renderWatchlist();
                    });
                    box.appendChild(more);
                }
            }
            this.panelBody.appendChild(box);
        }
        // ★ 记下这次的结构签名（下次行情推来能判断「只用改数字」）✓
        this.watchSig = this._watchStructSig();
    }

    private _createGroupWithSelected(): void {
        const text = window.prompt?.(ct('新建自选分组名称'), '');
        const label = String(text || '').trim();
        if (!label) return;
        const group = createGroup(label);
        if (!group) return;
        const symbols = this.selected.size
            ? [...this.selected] : (this.currentSymbol ? [this.currentSymbol] : []);
        const online = symbols.filter((item) => !this._isLocalSymbol(item));
        const local = symbols.filter((item) => this._isLocalSymbol(item));
        if (online.length) addManyToGroup(group.id, online);
        for (const symbol of local) addLocalFavorite(symbol);
        this.selected.clear();
        this._renderPanel();
        this._refresh();
        this.options.onToast?.('success', local.length
            ? `已新建分组：${label}（${local.length} 个本地 CSV 已放本地收藏）`
            : `已新建分组：${label}`);
    }

    private _removeSelected(groupId: string): void {
        const symbols = [...this.selected];
        const removed = groupId === 'localFavorites'
            ? (() => {
                let count = 0;
                for (const symbol of symbols) {
                    if (removeLocalFavorite(symbol)) count += 1;
                }
                return count;
            })()
            : removeManyFromGroup(groupId, symbols);
        this.selected.clear();
        this._renderPanel();
        this._refresh();
        const label = groupId === 'localFavorites' ? '本地收藏'
            : (groupId === 'favorites' ? '收藏'
                : (allGroups().find((group) => group.id === groupId)?.label
                    || groupId));
        if (removed) this.options.onToast?.('success',
            `已从「${label}」移出 ${removed} 个品种`);
    }

    private _dropOnGroup(groupId: string, targetSymbol: string): void {
        const drag = this.dragState;
        this.dragState = null;
        if (!drag) return;
        const localTarget = groupId === 'localFavorites';
        const localSource = drag.group === 'localFavorites';
        if (!localTarget && this._isLocalSymbol(drag.symbol)) {
            this.options.onToast?.('warning',
                '本地 CSV 只能放在「本地收藏」，不能加入在线分组');
            return;
        }
        const contains = localTarget
            ? isLocalFavorite(drag.symbol)
            : groupSymbols(groupId).includes(drag.symbol);
        if (drag.group !== groupId && !contains) {
            if (localTarget) addLocalFavorite(drag.symbol);
            else addToGroup(groupId, drag.symbol);
            if (localSource) removeLocalFavorite(drag.symbol);
            else removeFromGroup(drag.group, drag.symbol);
        } else if (drag.group === groupId && !targetSymbol) {
            return;
        }
        if (targetSymbol && drag.symbol !== targetSymbol) {
            const list = (localTarget
                ? localFavorites() : groupSymbols(groupId)).slice();
            const from = list.indexOf(drag.symbol);
            const targetIndex = list.indexOf(targetSymbol);
            if (from >= 0 && targetIndex >= 0) {
                list.splice(from, 1);
                const at = list.indexOf(targetSymbol);
                list.splice(at < 0 ? targetIndex : at, 0, drag.symbol);
                if (localTarget) reorderLocalFavorites(list);
                else reorderGroup(groupId, list);
            }
        }
        this._renderPanel();
        this._refresh();
    }

    private _openBatchAlertDialog(symbols: string[]): void {
        const list = symbols.filter(Boolean);
        if (!list.length) {
            this.options.onToast?.('info', '请先勾选要添加预警的品种');
            return;
        }
        const overlay = document.createElement('div');
        overlay.className = 'desk-modal-overlay';
        const box = document.createElement('div');
        box.className = 'desk-modal desk-batch-alert';
        const title = document.createElement('div');
        title.className = 'desk-modal-title';
        title.textContent = `批量添加预警（${list.length} 个品种）`;
        const makeRow = (label: string, control: HTMLElement): HTMLElement => {
            const row = document.createElement('div');
            row.className = 'desk-local-ticket-row';
            const key = document.createElement('span');
            key.className = 'k';
            key.textContent = label;
            row.append(key, control);
            return row;
        };
        const cycle = document.createElement('select');
        cycle.className = 'pylc-al-input desk-batch-alert-cycle';
        for (const [value, text] of [['60', '1 分钟'], ['180', '3 分钟'],
            ['300', '5 分钟'], ['900', '15 分钟'], ['1800', '30 分钟'],
            ['3600', '1 小时'], ['7200', '2 小时'], ['86400', '日线']]) {
            const option = document.createElement('option');
            option.value = value;
            option.textContent = text;
            cycle.appendChild(option);
        }
        cycle.value = '60';
        const cross = document.createElement('select');
        cross.className = 'pylc-al-input desk-batch-alert-cross';
        for (const [value, text] of [['上穿', '上破（现价 + 偏移）'],
                                      ['下穿', '下破（现价 − 偏移）']]) {
            const option = document.createElement('option');
            option.value = value;
            option.textContent = text;
            cross.appendChild(option);
        }
        cross.value = '上穿';
        const offset = document.createElement('input');
        offset.type = 'number';
        offset.step = '0.1';
        offset.className = 'desk-batch-alert-offset';
        offset.value = '1';
        const action = document.createElement('select');
        action.className = 'pylc-al-input desk-batch-alert-action';
        for (const [value, text] of [['none', '无操作（只提醒）'],
                                      ['buy', '买'], ['sell', '卖']]) {
            const option = document.createElement('option');
            option.value = value;
            option.textContent = text;
            action.appendChild(option);
        }
        const qty = document.createElement('input');
        qty.type = 'number';
        qty.min = '1';
        qty.value = '1';
        qty.className = 'desk-batch-alert-qty';
        action.value = 'none';
        const message = document.createElement('input');
        message.className = 'pylc-al-input desk-batch-alert-message';
        message.placeholder = '提醒内容（可留空）';
        const template = document.createElement('select');
        template.className = 'pylc-al-input desk-batch-alert-template';
        const fillTemplateOptions = (): void => {
            template.textContent = '';
            const emptyTemplate = document.createElement('option');
            emptyTemplate.value = '';
            emptyTemplate.textContent = '不使用模板';
            template.appendChild(emptyTemplate);
            for (const row of this.alertTemplates) {
                const name = String(row?.name || '');
                if (!name) continue;
                const option = document.createElement('option');
                option.value = name;
                option.textContent = row?.default
                    ? `${name}（默认）` : name;
                template.appendChild(option);
            }
        };
        fillTemplateOptions();
        const hint = document.createElement('div');
        hint.className = 'desk-modal-tip';
        hint.textContent = '按各品种最新价 ± 偏移百分比计算预警价（无报价的品种会跳过）';
        const templateName = document.createElement('input');
        templateName.className = 'pylc-al-input desk-batch-alert-template-name';
        templateName.placeholder = '模板名称（保存当前规则）';
        const saveTemplate = document.createElement('button');
        saveTemplate.type = 'button';
        saveTemplate.className = 'desk-book-btn plain desk-batch-alert-template-save';
        saveTemplate.textContent = '保存模板';
        const deleteTemplate = document.createElement('button');
        deleteTemplate.type = 'button';
        deleteTemplate.className = 'desk-book-btn plain desk-batch-alert-template-delete';
        deleteTemplate.textContent = '删除模板';
        deleteTemplate.title = '删除当前选中的预警模板';
        const defaultTemplate = document.createElement('button');
        defaultTemplate.type = 'button';
        defaultTemplate.className
            = 'desk-book-btn plain desk-batch-alert-template-default';
        defaultTemplate.textContent = '设为默认';
        defaultTemplate.title = '把当前选中的模板设为默认模板';
        const exportTemplate = document.createElement('button');
        exportTemplate.type = 'button';
        exportTemplate.className
            = 'desk-book-btn plain desk-batch-alert-template-export';
        exportTemplate.textContent = '导出';
        exportTemplate.title = '导出全部预警模板为 JSON';
        const importTemplate = document.createElement('button');
        importTemplate.type = 'button';
        importTemplate.className
            = 'desk-book-btn plain desk-batch-alert-template-import';
        importTemplate.textContent = '导入';
        importTemplate.title = '从 JSON 文件导入预警模板';
        const importFile = document.createElement('input');
        importFile.type = 'file';
        importFile.accept = '.json,application/json';
        importFile.className = 'desk-batch-alert-template-file';
        importFile.style.display = 'none';
        const replaceImportLabel = document.createElement('label');
        replaceImportLabel.className
            = 'desk-batch-alert-import-replace-label';
        const replaceImport = document.createElement('input');
        replaceImport.type = 'checkbox';
        replaceImport.className = 'desk-batch-alert-template-replace';
        replaceImportLabel.append(replaceImport,
            document.createTextNode('覆盖全部'));
        const templateBox = document.createElement('div');
        templateBox.className = 'desk-batch-alert-template-box';
        templateBox.append(templateName, saveTemplate, deleteTemplate,
            defaultTemplate, exportTemplate, importTemplate, importFile,
            replaceImportLabel);
        const notifyBox = document.createElement('div');
        notifyBox.className = 'desk-batch-alert-channels';
        const channelInputs = new Map<string, HTMLInputElement>();
        for (const [value, label] of [
            ['sound', '声音'], ['desktop', '桌面'], ['ops', 'Ops'],
        ] as Array<[string, string]>) {
            const labelEl = document.createElement('label');
            labelEl.className = 'desk-batch-alert-channel-label';
            const input = document.createElement('input');
            input.type = 'checkbox';
            input.value = value;
            input.checked = true;
            input.className
                = `desk-batch-alert-channel desk-batch-alert-channel-${value}`;
            labelEl.append(input, document.createTextNode(label));
            notifyBox.appendChild(labelEl);
            channelInputs.set(value, input);
        }
        const ruleValues = (): Record<string, unknown> => {
            const off = Number(offset.value);
            return {
                cycle: Math.max(1, Math.round(Number(cycle.value) || 60)),
                cross: cross.value,
                offset_pct: Number.isFinite(off) ? off : 0,
                action: action.value,
                qty: Math.max(1, Number(qty.value) || 1),
                message: message.value.trim(),
                notify_channels: Array.from(channelInputs.entries())
                    .filter(([, input]) => !!input.checked)
                    .map(([name]) => name),
            };
        };
        template.addEventListener('change', () => {
            const chosen = this.alertTemplates.find((row) =>
                String(row?.name || '') === template.value);
            const rule = (chosen?.rule || {}) as Record<string, unknown>;
            if (!chosen) return;
            if (rule.cycle !== undefined) cycle.value = String(rule.cycle);
            if (rule.cross !== undefined) cross.value = String(rule.cross);
            if (rule.offset_pct !== undefined) {
                offset.value = String(rule.offset_pct);
            }
            if (rule.action !== undefined) action.value = String(rule.action);
            if (rule.qty !== undefined) qty.value = String(rule.qty);
            if (rule.message !== undefined) {
                message.value = String(rule.message || '');
            }
            if (Array.isArray(rule.notify_channels)) {
                const selected = new Set(
                    (rule.notify_channels as unknown[]).map((item) =>
                        String(item || '').trim().toLowerCase()));
                for (const [name, input] of channelInputs) {
                    input.checked = selected.has(name);
                }
            } else {
                for (const input of channelInputs.values()) input.checked = true;
            }
            templateName.value = String(chosen.name || '');
        });
        saveTemplate.addEventListener('click', () => {
            const name = templateName.value.trim();
            if (!name) {
                this.options.onToast?.('warning', '请先填写模板名称');
                return;
            }
            const rule = ruleValues();
            const existing = this.alertTemplates.findIndex((row) =>
                String(row?.name || '') === name);
            if (existing >= 0) {
                this.alertTemplates[existing] = {
                    ...this.alertTemplates[existing], name, rule,
                };
            } else {
                this.alertTemplates.push({ name, rule });
            }
            fillTemplateOptions();
            template.value = name;
            this.options.onAlertTemplate?.('save', { name, rule });
            this.options.onToast?.('success', `已保存预警模板：${name}`);
        });
        deleteTemplate.addEventListener('click', () => {
            const name = String(template.value || templateName.value || '').trim();
            if (!name) {
                this.options.onToast?.('warning', '请先选择要删除的模板');
                return;
            }
            this.alertTemplates = this.alertTemplates.filter((row) =>
                String(row?.name || '') !== name);
            fillTemplateOptions();
            template.value = '';
            templateName.value = '';
            this.options.onAlertTemplate?.('delete', { name });
            this.options.onToast?.('success', `已删除预警模板：${name}`);
        });
        defaultTemplate.addEventListener('click', () => {
            const name = String(template.value || templateName.value || '').trim();
            if (!name) {
                this.options.onToast?.('warning', '请先选择要设为默认的模板');
                return;
            }
            this.alertTemplates = this.alertTemplates.map((row) => ({
                ...row, default: String(row?.name || '') === name,
            }));
            fillTemplateOptions();
            template.value = name;
            this.options.onAlertTemplate?.('default', { name });
            this.options.onToast?.('success', `已设为默认模板：${name}`);
        });
        exportTemplate.addEventListener('click', () => {
            const items = this.alertTemplates
                .map((row) => {
                    const name = String(row?.name || '');
                    const rule = (row?.rule || {}) as Record<string, unknown>;
                    const record: Record<string, unknown> = {
                        name, rule: { ...rule },
                    };
                    if (row?.default) record.default = true;
                    return record;
                })
                .filter((row) => !!row.name);
            if (!items.length) {
                this.options.onToast?.('warning', '还没有可导出的预警模板');
                return;
            }
            const blob = new Blob(
                [JSON.stringify({ templates: items }, null, 2)],
                { type: 'application/json' });
            const url = (URL as any).createObjectURL?.(blob);
            const link = document.createElement('a');
            link.href = url || '';
            link.download = 'minibt_alert_templates.json';
            link.click();
            if (url) (URL as any).revokeObjectURL?.(url);
            this.options.onToast?.('success', `已导出 ${items.length} 个预警模板`);
        });
        importTemplate.addEventListener('click', () => importFile.click());
        importFile.addEventListener('change', () => {
            const picked = (importFile as any).files?.[0];
            if (!picked) return;
            const finish = (text: string): void => {
                let parsed: any;
                try {
                    parsed = JSON.parse(text);
                } catch {
                    this.options.onToast?.('warning', '模板文件不是有效的 JSON');
                    return;
                }
                const raw = Array.isArray(parsed)
                    ? parsed : (parsed && parsed.templates);
                if (!Array.isArray(raw)) {
                    this.options.onToast?.('warning', '模板文件缺少 templates 列表');
                    return;
                }
                const items: Array<Record<string, unknown>> = [];
                for (const entry of raw) {
                    if (!entry || typeof entry !== 'object') continue;
                    const name = String((entry as any).name || '').trim();
                    if (!name) continue;
                    const rule = (entry as any).rule;
                    const record: Record<string, unknown> = {
                        name, rule: rule && typeof rule === 'object'
                            ? { ...rule } : {},
                    };
                    if ((entry as any).default) record.default = true;
                    items.push(record);
                }
                if (!items.length) {
                    this.options.onToast?.('warning', '模板文件中没有有效的模板');
                    return;
                }
                const replace = !!replaceImport.checked;
                if (replace) {
                    this.alertTemplates = items.map((item) => ({ ...item }));
                } else {
                    const byName = new Map<string, Record<string, unknown>>();
                    for (const row of this.alertTemplates) {
                        byName.set(String(row?.name || ''), row);
                    }
                    for (const item of items) {
                        byName.set(String(item.name), item);
                    }
                    this.alertTemplates = Array.from(byName.values());
                }
                const defaultName = items.find((item) => item.default)?.name;
                if (defaultName) {
                    this.alertTemplates = this.alertTemplates.map((row) => ({
                        ...row,
                        default: String(row?.name || '') === String(defaultName),
                    }));
                }
                fillTemplateOptions();
                this.options.onAlertTemplate?.('import', { items, replace });
                this.options.onToast?.('success',
                    `已导入 ${items.length} 个预警模板`
                    + (replace ? '（覆盖全部）' : ''));
            };
            if (typeof picked.text === 'function') {
                void picked.text().then(finish);
                return;
            }
            const reader = new FileReader();
            reader.onload = () => finish(String(reader.result || ''));
            reader.readAsText(picked);
        });
        const foot = document.createElement('div');
        foot.className = 'desk-modal-foot';
        const cancel = document.createElement('button');
        cancel.type = 'button';
        cancel.className = 'desk-book-btn plain';
        cancel.textContent = '取消';
        const submit = document.createElement('button');
        submit.type = 'button';
        submit.className = 'desk-book-btn flat desk-batch-alert-submit';
        submit.textContent = '创建预警';
        foot.append(cancel, submit);
        box.append(title, makeRow('模板', template),
            makeRow('模板名称', templateBox),
            makeRow('通知通道', notifyBox),
            makeRow('监控周期', cycle),
            makeRow('方向', cross), makeRow('偏移 %', offset),
            makeRow('触发动作', action), makeRow('手数', qty),
            makeRow('消息', message), hint, foot);
        overlay.appendChild(box);
        const close = (): void => overlay.remove();
        cancel.addEventListener('click', close);
        overlay.addEventListener('click', (event) => {
            if (event.target === overlay) close();
        });
        submit.addEventListener('click', () => {
            const payload = ruleValues();
            close();
            this.options.onBatchAlert?.(list, payload);
            this.selected.clear();
            this._renderPanel();
        });
        document.body.appendChild(overlay);
    }

    private _addSelected(groupId: string): void {
        const symbols = [...this.selected];
        const localTarget = groupId === 'localFavorites';
        const localSymbols = symbols.filter((item) => this._isLocalSymbol(item));
        const onlineSymbols = symbols.filter((item) => !this._isLocalSymbol(item));
        if (localTarget) {
            for (const symbol of symbols) addLocalFavorite(symbol);
        } else {
            // 本地 CSV 不进在线分组，自动归到「本地收藏」✓
            for (const symbol of localSymbols) addLocalFavorite(symbol);
            if (onlineSymbols.length) addManyToGroup(groupId, onlineSymbols);
        }
        this.selected.clear();
        this._renderPanel();
        this._refresh();
        const label = localTarget ? '本地收藏'
            : (groupId === 'favorites' ? '收藏'
                : (allGroups().find((group) => group.id === groupId)?.label
                    || groupId));
        this.options.onToast?.('success',
            !localTarget && localSymbols.length
                ? `已加入「${label}」${onlineSymbols.length} 个；${localSymbols.length} 个本地数据已放本地收藏`
                : `已加入分组：${label}`);
    }

    private _removeSymbol(groupId: string, symbol: string): boolean {
        const removed = groupId === 'localFavorites'
            ? (isLocalFavorite(symbol)
                ? (removeLocalFavorite(symbol), true) : false)
            : (groupId === 'favorites'
                ? (favorites().includes(symbol)
                    ? (toggleFavorite(symbol), true) : false)
                : removeFromGroup(groupId, symbol));
        if (removed) {
            this.selected.delete(symbol);
            this._renderPanel();
            this._renderInfo();
            this._refresh();
        }
        return removed;
    }

    private _buildRow(groupId: string, symbol: string): HTMLElement {
        const row = document.createElement('div');
        row.className = 'desk-watch-row'
            + (symbol === this.currentSymbol ? ' on' : '');
        row.dataset.symbol = symbol;
        row.dataset.group = groupId;
        const quote = this.rows.get(symbol) || {};
        const decimals = Number(quote.decimals ?? 2);
        const parts = splitSymbol(symbol);
        const first = document.createElement('div');
        first.className = 'desk-watch-code';
        const check = document.createElement('button');
        check.type = 'button';
        check.className = 'desk-watch-check'
            + (this.selected.has(symbol) ? ' on' : '');
        check.title = '多选（可批量加入分组）';
        check.textContent = this.selected.has(symbol) ? '☑' : '☐';
        check.addEventListener('click', (event) => {
            event.preventDefault();
            event.stopPropagation();
            if (this.selected.has(symbol)) this.selected.delete(symbol);
            else this.selected.add(symbol);
            this._renderWatchlist();
        });
        const textBox = document.createElement('div');
        textBox.className = 'desk-watch-code-text';
        const code = document.createElement('span');
        code.className = 'desk-watch-symbol';
        code.textContent = parts.code || symbol;
        const sub = document.createElement('span');
        sub.className = 'desk-watch-sub';
        sub.textContent = String(quote.name || parts.exchange || '');
        textBox.append(code, sub);
        first.append(check, textBox);
        const last = document.createElement('div');
        last.className = 'desk-watch-last';
        last.textContent = formatNumber(quote.last, decimals);
        const pct = document.createElement('div');
        pct.className = 'desk-watch-pct ' + changeClass(quote.chg_pct);
        pct.textContent = formatPct(quote.chg_pct);
        const spark = document.createElement('div');
        spark.className = 'desk-watch-spark';
        const sparkColor = (numberValue(quote.chg_pct) ?? 0) >= 0
            ? 'var(--desk-up)' : 'var(--desk-down)';
        if (Array.isArray(quote.spark) && quote.spark.length >= 2) {
            spark.innerHTML = sparkSvg(quote.spark, sparkColor);
        }
        const remove = document.createElement('button');
        remove.type = 'button';
        remove.className = 'desk-watch-remove';
        remove.title = '从当前分组移除';
        remove.textContent = '×';
        remove.addEventListener('click', (event) => {
            event.preventDefault();
            event.stopPropagation();
            this._removeSymbol(groupId, symbol);
        });
        row.title = `${symbol} ${String(quote.name || '')}`
            + (quote.chg !== undefined && quote.chg !== null
                ? ` · 涨跌 ${formatChg(quote.chg, decimals)}` : '');
        row.append(first, last, pct, spark, remove);
        row.addEventListener('click', (event) => {
            if (event.ctrlKey || event.metaKey) {
                if (this.selected.has(symbol)) this.selected.delete(symbol);
                else this.selected.add(symbol);
                this._renderPanel();
                return;
            }
            this.options.onSymbol?.(symbol, String(quote.name || ''));
        });
        row.draggable = true;
        row.addEventListener('dragstart', (event) => {
            this.dragState = { group: groupId, symbol };
            try {
                event.dataTransfer?.setData('text/plain', symbol);
                if (event.dataTransfer) {
                    event.dataTransfer.effectAllowed = 'move';
                }
            } catch { /* ignore */ }
        });
        row.addEventListener('dragend', () => {
            this.dragState = null;
        });
        row.addEventListener('dragover', (event) => {
            event.preventDefault();
            row.classList.add('drag-over');
        });
        row.addEventListener('dragleave', () => {
            row.classList.remove('drag-over');
        });
        row.addEventListener('drop', (event) => {
            event.preventDefault();
            event.stopPropagation();
            row.classList.remove('drag-over');
            if (this.dragState) {
                this._dropOnGroup(groupId, symbol);
            }
        });
        row.addEventListener('contextmenu', (event) => {
            event.preventDefault();
            event.stopPropagation();
            this._openRowMenu(groupId, symbol,
                String(quote.name || ''), event.clientX, event.clientY);
        });
        // ★ 记下这一行的几个节点：结构没变时**原地更新数字**（不重建 DOM）✓
        this.watchRowDom.set(`${groupId}\u0000${symbol}`, {
            symbol, row, last, pct, spark, sparkKey: '',
        });
        return row;
    }

    private _openRowMenu(groupId: string, symbol: string, name: string,
                         x: number, y: number): void {
        const anchor = document.createElement('div');
        anchor.style.cssText = `position:fixed;left:${x}px;top:${y}px;`
            + 'width:1px;height:1px;pointer-events:none;';
        document.body.appendChild(anchor);
        const items: MenuItem[] = [
            { label: '切换到当前格', run: () =>
                this.options.onSymbol?.(symbol, name) },
        ];
        const cells = this.options.cellLabels?.() || [];
        if (cells.length > 1 && this.options.onOpenCell) {
            items.push({
                label: '打开到多布局格',
                submenu: cells.map((cell) => ({
                    label: cell.label,
                    run: () => this.options.onOpenCell?.(
                        symbol, name, cell.index),
                })),
            });
        }
        if (this.options.onNewTab) {
            items.push({ label: '在新标签页打开', run: () =>
                this.options.onNewTab?.(symbol, name) });
        }
        if (this.options.onOpenLocal) {
            items.push({ label: '用本地数据源打开', run: () =>
                this.options.onOpenLocal?.(symbol, name) });
        }
        items.push({ label: '', separator: true });
        if (this.options.onTrade) {
            items.push({ label: '下单…（手数 / 价格 / 止损止盈）', run: () =>
                this.options.onTrade?.(symbol, name, 'buy') });
        }
        if (this.options.onAlert) {
            items.push({ label: '添加预警…', run: () =>
                this.options.onAlert?.(symbol, name) });
        }
        if (this.options.onOpenAccount) {
            items.push({ label: '查看持仓 / 委托', run: () =>
                this.options.onOpenAccount?.() });
        }
        items.push({ label: '', separator: true });
        const groupItems: MenuItem[] = [];
        if (this.options.local) {
            const active = isLocalFavorite(symbol);
            groupItems.push({
                label: active ? '从本地收藏删除' : '添加到本地收藏',
                run: () => {
                    toggleLocalFavorite(symbol);
                    this._renderPanel();
                    this._refresh();
                },
            });
        }
        const addGroupItem = (groupId: string, label: string): MenuItem => {
            const active = groupId === 'favorites'
                ? favorites().includes(symbol)
                : groupSymbols(groupId).includes(symbol);
            return {
                label: active ? `从${label}删除` : `添加到${label}`,
                run: () => {
                    if (active) removeFromGroup(groupId, symbol);
                    else addToGroup(groupId, symbol);
                    this._renderPanel();
                    this._refresh();
                },
            };
        };
        if (this._isLocalSymbol(symbol)) {
            groupItems.push({ label: '本地 CSV 不支持加入在线分组', disabled: true });
        } else {
            groupItems.push(addGroupItem('favorites', '收藏'));
            for (const group of allGroups()) {
                groupItems.push(addGroupItem(group.id, group.label));
            }
        }
        items.push({
            label: '加入自选分组',
            submenu: groupItems,
        });
        items.push({ label: '移出当前分组', run: () =>
            this._removeSymbol(groupId, symbol) });
        showMenuBelow(anchor, items);
        window.setTimeout(() => anchor.remove(), 0);
    }

    /** 本地收藏设置（周期 / 长度）✓ */
    private _openLocalFavSettings(): void {
        const current = localFavoriteSettings();
        const overlay = document.createElement('div');
        overlay.className = 'desk-modal-overlay desk-local-fav-settings';
        const box = document.createElement('div');
        box.className = 'desk-modal desk-batch-alert';
        const title = document.createElement('div');
        title.className = 'desk-modal-title';
        title.textContent = '本地收藏设置';
        const makeRow = (label: string,
                         control: HTMLElement): HTMLElement => {
            const row = document.createElement('div');
            row.className = 'desk-local-ticket-row';
            const key = document.createElement('span');
            key.className = 'k';
            key.textContent = label;
            row.append(key, control);
            return row;
        };
        const cycle = document.createElement('input');
        cycle.type = 'number';
        cycle.min = '1';
        cycle.step = '1';
        cycle.value = String(current.cycle);
        cycle.className = 'desk-local-fav-cycle';
        cycle.title = '在线取数的 K 线周期（秒）';
        const length = document.createElement('input');
        length.type = 'number';
        length.min = '1';
        length.max = '30000';
        length.step = '1';
        length.value = String(current.length);
        length.className = 'desk-local-fav-length';
        length.title = '在线取数的 K 线长度（根）';
        const hint = document.createElement('div');
        hint.className = 'desk-modal-tip';
        hint.textContent = '点击本地收藏 / 自选里的在线合约时，'
            + '按这个周期和长度获取静态 K 线（不实时更新）；'
            + '本地 CSV 数据不联网。';
        const foot = document.createElement('div');
        foot.className = 'desk-modal-foot';
        const cancel = document.createElement('button');
        cancel.type = 'button';
        cancel.className = 'desk-book-btn plain';
        cancel.textContent = '取消';
        const save = document.createElement('button');
        save.type = 'button';
        save.className = 'desk-book-btn flat desk-local-fav-save';
        save.textContent = '保存';
        foot.append(cancel, save);
        box.append(
            title,
            makeRow('周期（秒）', cycle),
            makeRow('长度（根）', length),
            hint, foot);
        overlay.appendChild(box);
        const close = (): void => overlay.remove();
        cancel.addEventListener('click', close);
        overlay.addEventListener('click', (event) => {
            if (event.target === overlay) close();
        });
        save.addEventListener('click', () => {
            const cycleValue = Math.round(Number(cycle.value));
            const lengthValue = Math.round(Number(length.value));
            if (!(cycleValue > 0)) {
                this.options.onToast?.('warning', '周期必须大于 0 秒');
                return;
            }
            if (!(lengthValue > 0)) {
                this.options.onToast?.('warning', '长度必须大于 0 根');
                return;
            }
            const saved = setLocalFavoriteSettings({
                cycle: cycleValue,
                length: lengthValue,
            });
            close();
            this.options.onToast?.('success',
                `已保存本地收藏设置：周期 ${saved.cycle} 秒 · `
                + `长度 ${saved.length} 根`);
        });
        document.body.appendChild(overlay);
    }

    private _renderAlerts(): void {
        this.panelBody.textContent = '';
        const prefs = document.createElement('div');
        prefs.className = 'desk-side-alert-prefs';
        const soundBtn = document.createElement('button');
        soundBtn.type = 'button';
        soundBtn.className = 'desk-watch-sel-btn'
            + (this.alertPrefs.sound ? ' on' : '');
        soundBtn.textContent = this.alertPrefs.sound ? '🔔 声音开' : '🔔 声音关';
        soundBtn.title = '预警触发时播放提示音';
        soundBtn.addEventListener('click', () => {
            this.alertPrefs = { ...this.alertPrefs,
                sound: !this.alertPrefs.sound };
            writeStorage(ALERT_SOUND_KEY, this.alertPrefs.sound ? '1' : '0');
            this.options.onAlertPrefs?.(this.alertPrefs);
            this._renderAlerts();
        });
        const desktopBtn = document.createElement('button');
        desktopBtn.type = 'button';
        desktopBtn.className = 'desk-watch-sel-btn'
            + (this.alertPrefs.desktop ? ' on' : '');
        desktopBtn.textContent = this.alertPrefs.desktop
            ? '🖥 桌面通知开' : '🖥 桌面通知关';
        desktopBtn.title = '窗口不在前台时弹出桌面提醒';
        desktopBtn.addEventListener('click', () => {
            this.alertPrefs = { ...this.alertPrefs,
                desktop: !this.alertPrefs.desktop };
            writeStorage(ALERT_DESKTOP_KEY,
                this.alertPrefs.desktop ? '1' : '0');
            this.options.onAlertPrefs?.(this.alertPrefs);
            this._renderAlerts();
        });
        prefs.append(soundBtn, desktopBtn);
        this.panelBody.appendChild(prefs);
        const tabs = document.createElement('div');
        tabs.className = 'desk-side-tabs';
        const makeTab = (view: 'list' | 'log', text: string): void => {
            const button = document.createElement('button');
            button.type = 'button';
            button.className = 'desk-side-tab'
                + (this.alertView === view ? ' on' : '');
            button.textContent = text;
            button.addEventListener('click', () => {
                this.alertView = view;
                writeStorage(ALERT_TAB_KEY, view);
                this._renderAlerts();
            });
            tabs.appendChild(button);
        };
        makeTab('list', `条件 (${this.alertItems.length})`);
        makeTab('log', `触发记录 (${this.alertLog.length})`);
        this.panelBody.appendChild(tabs);
        if (this.alertView === 'log') {
            this._renderAlertLog();
            return;
        }
        if (!this.alertItems.length) {
            const empty = document.createElement('div');
            empty.className = 'desk-side-empty';
            empty.textContent = '还没有预警：在图表右键 / 工具栏 🔔 添加';
            this.panelBody.appendChild(empty);
            return;
        }
        for (const item of this.alertItems) {
            const row = document.createElement('div');
            row.className = 'desk-side-alert-row'
                + (item.paused ? ' paused' : '')
                + (item.fired ? ' fired' : '');
            const main = document.createElement('div');
            main.className = 'desk-side-alert-main';
            const title = document.createElement('div');
            title.className = 'desk-side-alert-title';
            const symbol = String(item.symbol || '');
            const price = Number(item.price);
            const decimals = Number(item.decimals ?? 2);
            const kind = String(item.kind || 'price');
            const extras = Array.isArray(item.conditions)
                ? (item.conditions as Array<Record<string, unknown>>)
                    .filter((cond) => !!cond && typeof cond === 'object')
                : [];
            const comboLogic = String(item.cond_logic || 'and') === 'or'
                ? ' 或 ' : ' 且 ';
            const formatCond = (cond: Record<string, unknown>): string => {
                const ck = String(cond.kind || 'price');
                const cp = Number(cond.price);
                const cpd = Number.isFinite(cp) ? cp.toFixed(decimals) : '--';
                if (ck === 'drawing') {
                    return `画线 ${String(cond.drawing_label || '画线')}`
                        + ` ${String(cond.cross || '穿过')}`;
                }
                if (ck === 'formula') {
                    return `公式 ${String(cond.expr || cond.formula || '')}`;
                }
                if (ck === 'signal') {
                    return `信号 ${String(cond.indicator_label
                        || cond.key || '')} → ${String(cond.op || '')}`;
                }
                if (ck === 'indicator_line') {
                    return `${String(cond.indicator_label
                        || cond.line_label || cond.line_key || '指标')}`
                        + ` ${String(cond.line_label || '')}`
                        + ` ${String(cond.cross || '')} ${cpd}`;
                }
                return `价格 ${String(cond.cross || '穿过')} ${cpd}`;
            };
            const condition = (kind === 'drawing'
                ? `画线 ${String(item.drawing_label
                    || item.drawing_type || '画线')}`
                    + (item.drawing_level
                        ? `(${String(item.drawing_level).toUpperCase()})` : '')
                    + ` ${String(item.cross || '穿过')}`
                    + (item.drawing_missing ? ' · 画线已删除' : '')
                : kind === 'indicator_line'
                ? `${String(item.indicator_label || item.indicator || '指标')}`
                    + ` ${String(item.line_label || '')} ${String(item.cross || '')}`
                    + ` ${Number.isFinite(price) ? price.toFixed(decimals) : '--'}`
                : kind === 'signal'
                    ? `信号 ${String(item.indicator_label || item.key || '')}`
                    + ` → ${String(item.op || '')}`
                    : `${String(item.cross || '穿过')} `
                    + `${Number.isFinite(price) ? price.toFixed(decimals) : '--'}`)
                + (extras.length ? extras.map((cond) =>
                    comboLogic + formatCond(cond)).join('') : '');
            title.textContent = `${symbol} · ${condition}`;
            const sub = document.createElement('div');
            sub.className = 'desk-side-alert-sub';
            const state = item.muted ? '已静音'
                : (item.paused ? '已暂停'
                    : (item.expired ? '已过期'
                        : (item.fired ? (item.acknowledged_at
                            ? '已确认' : '已触发')
                            : (item.repeat ? `重复触发${Number(item.repeat_count || 0) > 0
                                ? ` ×${Number(item.repeat_count || 0)}` : ''}`
                                : '等待中'))));
            const action = item.action === 'buy' ? '买'
                : (item.action === 'sell' ? '卖'
                    : (item.action === 'close' ? '平' : '无操作'));
            const alertCycle = Number(item.cycle || 0);
            sub.textContent = `${state} · ${action} ${Number(item.qty || 1)} 手`
                + (alertCycle > 0 ? ` · 周期 ${alertCycle} 秒` : '')
                + (item.repeat
                    ? ` · 冷却 ${Math.max(1, Math.round(Number(item.repeat_interval || 60) / 60))} 分`
                    : '')
                + (extras.length
                    ? ` · 组合${comboLogic.trim() === '或' ? 'OR' : 'AND'}`
                    : '')
                + (item.message ? ` · ${String(item.message)}` : '');
            main.append(title, sub);
            const actions = document.createElement('div');
            actions.className = 'desk-side-alert-actions';
            if (this.options.onAlertEdit) {
                const edit = document.createElement('button');
                edit.type = 'button';
                edit.className = 'desk-watch-sel-btn';
                edit.textContent = '编辑';
                edit.title = '修改预警条件 / 重复触发';
                edit.addEventListener('click', () => {
                    this.options.onAlertEdit?.(item);
                });
                actions.appendChild(edit);
            }
            const ack = document.createElement('button');
            ack.type = 'button';
            ack.className = 'desk-watch-sel-btn';
            ack.textContent = '确认';
            ack.title = '确认已查看触发结果';
            ack.addEventListener('click', () => {
                this.options.onAlertAction?.(item.id, 'ack');
            });
            if (item.fired && !item.acknowledged_at) {
                actions.appendChild(ack);
            }
            const mute = document.createElement('button');
            mute.type = 'button';
            mute.className = 'desk-watch-sel-btn';
            mute.textContent = item.muted ? '取消静音' : '静音';
            mute.title = item.muted ? '恢复通知' : '静音 15 分钟（不触发通知）';
            mute.addEventListener('click', () => {
                this.options.onAlertAction?.(item.id,
                    item.muted ? 'unmute' : 'mute');
            });
            actions.appendChild(mute);
            const toggle = document.createElement('button');
            toggle.type = 'button';
            toggle.className = 'desk-watch-sel-btn';
            toggle.textContent = item.paused ? '恢复' : '暂停';
            toggle.title = item.paused ? '恢复预警' : '暂停预警';
            toggle.addEventListener('click', () => {
                this.options.onAlertAction?.(item.id,
                    item.paused ? 'resume' : 'pause');
            });
            const drop = document.createElement('button');
            drop.type = 'button';
            drop.className = 'desk-watch-sel-btn danger';
            drop.textContent = '删除';
            drop.addEventListener('click', () => {
                this.options.onAlertAction?.(item.id, 'delete');
            });
            actions.append(mute, toggle, drop);
            row.append(main, actions);
            this.panelBody.appendChild(row);
        }
    }

    private _renderAlertLog(): void {
        const isAuditItem = (item: Record<string, unknown>): boolean =>
            this._isAuditLogItem(item);
        const filterRow = document.createElement('div');
        filterRow.className = 'desk-side-log-filter';
        filterRow.style.cssText = 'display:flex;flex-wrap:wrap;gap:6px;padding:4px 8px;';
        const makeFilter = (key: 'all' | 'audit',
                            label: string): HTMLButtonElement => {
            const button = document.createElement('button');
            button.type = 'button';
            button.className = 'desk-tool'
                + (this.alertLogFilter === key ? ' on' : '');
            button.textContent = label;
            button.addEventListener('click', () => {
                this._setAlertLogFilter(key);
            });
            return button;
        };
        const exportButton = document.createElement('button');
        exportButton.type = 'button';
        exportButton.className = 'desk-tool';
        exportButton.textContent = '导出审计…';
        exportButton.title = '按范围导出操作审计（CSV / JSON）';
        exportButton.disabled = !this.alertLog.some(isAuditItem);
        exportButton.addEventListener('click', () =>
            this._showAuditExportMenu(exportButton));
        filterRow.append(makeFilter('all', '全部'),
            makeFilter('audit', '只看批量操作'), exportButton);
        this.panelBody.appendChild(filterRow);
        const visible = this.alertLog.slice().reverse().filter((item) =>
            this.alertLogFilter === 'all' || isAuditItem(item));
        if (!visible.length) {
            const empty = document.createElement('div');
            empty.className = 'desk-side-empty';
            empty.textContent = this.alertLogFilter === 'audit'
                ? '还没有批量操作记录' : '还没有触发记录';
            this.panelBody.appendChild(empty);
            return;
        }
        const limit = this.alertLogHighlight ? 500 : 100;
        for (const item of visible.slice(0, limit)) {
            const kindRaw = String(item.kind || '');
            const isAudit = isAuditItem(item);
            const row = document.createElement('div');
            row.className = 'desk-side-log-row '
                + (kindRaw === 'expired' ? 'expired'
                    : (isAudit ? 'audit' : 'fired'));
            const rowKey = this._auditRowKey(item);
            row.dataset.auditKey = rowKey;
            const highlighted = !!this.alertLogHighlight
                && this.alertLogHighlight === rowKey;
            if (highlighted) {
                row.classList.add('highlight');
                row.style.boxShadow = 'inset 0 0 0 2px #ffca42';
                row.style.background = 'rgba(255,202,66,.12)';
            }
            const head = document.createElement('div');
            head.className = 'desk-side-log-head';
            const time = document.createElement('span');
            time.className = 'desk-side-log-time';
            time.textContent = formatLogTime(item.at);
            const symbol = document.createElement('span');
            symbol.className = 'desk-side-log-symbol';
            symbol.textContent = isAudit
                ? '批量操作' : String(item.symbol || '');
            const kind = document.createElement('span');
            kind.className = 'desk-side-log-kind';
            kind.textContent = isAudit
                ? ({
                    batch_undo: '撤销', batch_redo: '重做',
                    batch_edit: '批量', rule_edit: '规则',
                    snapshot_clear: '快照', snapshot_prune: '快照',
                    template_apply: '模板', template_undo: '模板',
                }[kindRaw] || '操作')
                : (kindRaw === 'expired' ? '过期' : '触发');
            head.append(time, symbol, kind);
            const detail = document.createElement('div');
            detail.className = 'desk-side-log-detail';
            const price = Number(item.price);
            const last = item.last === null || item.last === undefined
                ? '' : `（最新 ${String(item.last)}）`;
            detail.textContent = isAudit
                ? String(item.summary || item.message || '')
                : `${String(item.cross || '')} `
                    + `${Number.isFinite(price) ? price : '--'}${last}`
                    + (item.message ? ` · ${String(item.message)}` : '');
            row.append(head, detail);
            if (isAudit) {
                const changes = Array.isArray(item.changes)
                    ? item.changes.map((entry) => String(entry)) : [];
                const ids = Array.isArray(item.ids)
                    ? item.ids.map((entry) => String(entry)) : [];
                const ruleItems = Array.isArray(item.rule_items)
                    ? item.rule_items as Array<Record<string, unknown>> : [];
                if (changes.length || ids.length || ruleItems.length
                    || highlighted) {
                    row.style.cursor = 'pointer';
                    row.title = '点击展开 / 收起详情';
                    const more = document.createElement('div');
                    more.className = 'desk-side-log-audit';
                    more.style.cssText = (highlighted ? '' : 'display:none;')
                        + 'font-size:10.5px;opacity:.9;margin-top:2px;'
                        + 'white-space:pre-wrap;';
                    more.textContent = (changes.length
                        ? '变更：' + changes.join('；') : '')
                        + (ids.length ? (changes.length ? '\n' : '')
                            + `关联预警：#${ids.join(' / #')}` : '');
                    if (ruleItems.length) {
                        const chips = document.createElement('div');
                        chips.style.cssText = 'display:flex;flex-wrap:wrap;'
                            + 'gap:4px;margin-top:4px;';
                        for (const rule of ruleItems) {
                            if (!rule || typeof rule !== 'object') continue;
                            const chip = document.createElement('button');
                            chip.type = 'button';
                            chip.className = 'desk-tool';
                            chip.style.cssText =
                                'padding:1px 6px;font-size:10.5px;';
                            const ruleName = String(rule.name
                                || rule.key || '规则');
                            const ruleCount = Number(rule.count || 0);
                            const scopeLabels: Record<string, string> = {
                                market: '市场默认', industry: '行业',
                                bucket: '分组', group: '自选',
                            };
                            const scopeLabel = scopeLabels[
                                String(rule.scope || '')] || '';
                            chip.textContent = (scopeLabel
                                ? `${scopeLabel}·${ruleName}` : ruleName)
                                + (ruleCount > 0
                                    ? `（命中 ${ruleCount}）` : '');
                            chip.title = '点击在热力图按该规则来源筛选'
                                + (ruleCount > 0
                                    ? `（命中 ${ruleCount} 个标的）` : '')
                                + '；Shift+点击 只看 · Alt+点击 高亮';
                            chip.addEventListener('click', (event) => {
                                event.stopPropagation();
                                const payload = {
                                    scope: String(rule.scope || ''),
                                    key: String(rule.key || ''),
                                    name: String(rule.name || ''),
                                };
                                if (this.options.onOpenHeatmapRuleMenu) {
                                    this.options.onOpenHeatmapRuleMenu(
                                        payload);
                                } else {
                                    this.options.onOpenHeatmapRule?.(
                                        payload);
                                }
                            });
                            chips.appendChild(chip);
                        }
                        if (chips.childElementCount) more.appendChild(chips);
                    }
                    const actions = document.createElement('div');
                    actions.style.cssText =
                        'display:flex;gap:4px;margin-top:4px;';
                    const addAction = (label: string,
                                       run: () => void,
                                       title?: string): void => {
                        const button = document.createElement('button');
                        button.type = 'button';
                        button.className = 'desk-tool';
                        button.style.cssText =
                            'padding:1px 6px;font-size:10.5px;';
                        button.textContent = label;
                        if (title) button.title = title;
                        button.addEventListener('click', (event) => {
                            event.stopPropagation();
                            run();
                        });
                        actions.appendChild(button);
                    };
                    if (highlighted) {
                        const copyText = [
                            `${formatLogTime(item.at)} `
                                + `${this._auditKindLabel(item)}`,
                            String(item.summary || item.message || ''),
                            ...changes,
                            ...(ids.length
                                ? [`关联预警：#${ids.join(' / #')}`] : []),
                        ].filter(Boolean).join('\n');
                        addAction('复制摘要', () => {
                            if (this.options.onCopyText) {
                                this.options.onCopyText(copyText);
                            } else {
                                try {
                                    void navigator.clipboard?.writeText(
                                        copyText);
                                } catch { /* ignore */ }
                            }
                            this.options.onToast?.('info', '已复制审计摘要');
                        }, '复制当前记录的摘要与变更');
                        const firstRule = ruleItems.find((rule) =>
                            !!rule && typeof rule === 'object');
                        if (firstRule && this.options.onOpenHeatmapRule) {
                            const ruleName = String(firstRule.name
                                || firstRule.key || '该规则');
                            const pct = Number(firstRule.pct || 0);
                            const ratio = Number(firstRule.ratio || 0);
                            const threshold = [
                                pct > 0 ? `${pct}%` : '',
                                ratio > 0 ? `放量${ratio}倍` : '',
                            ].filter(Boolean).join(' / ') || '阈值关闭';
                            addAction('回到热力图', () =>
                                this.options.onOpenHeatmapRule?.({
                                    scope: String(firstRule.scope || ''),
                                    key: String(firstRule.key || ''),
                                    name: String(firstRule.name || ''),
                                }),
                                `回到热力图并只看规则：${ruleName}`
                                + `（${threshold}）`);
                        } else if (this.options.onOpenHeatmap) {
                            addAction('回到热力图', () =>
                                this.options.onOpenHeatmap?.(),
                                '回到热力图查看当前分组');
                        }
                    }
                    if (this.options.onOpenAlerts) {
                        addAction('打开预警中心', () =>
                            this.options.onOpenAlerts?.());
                    }
                    if (this.options.onOpenHeatmap) {
                        addAction('打开热力图', () =>
                            this.options.onOpenHeatmap?.());
                    }
                    if (actions.childElementCount) more.appendChild(actions);
                    row.addEventListener('click', () => {
                        more.style.display = more.style.display === 'none'
                            ? '' : 'none';
                    });
                    row.appendChild(more);
                }
            }
            const snapshot = item.snapshot as Record<string, unknown> | undefined;
            if (snapshot && typeof snapshot === 'object') {
                const bar = snapshot.bar as Record<string, unknown> | undefined;
                const indicators = Array.isArray(snapshot.indicators)
                    ? snapshot.indicators as Array<Record<string, unknown>> : [];
                const snapLine = document.createElement('div');
                snapLine.className = 'desk-side-log-snapshot';
                const parts: string[] = [];
                if (bar && bar.close !== undefined) {
                    parts.push(`闭合 bar 收 ${String(bar.close)}`);
                }
                if (indicators.length) {
                    parts.push('指标 ' + indicators.slice(0, 4).map((row) =>
                        `${String(row.key || '')}=${String(row.value ?? '')}`)
                        .join(' / '));
                }
                const delivery = item.delivery as Record<string, unknown> | undefined;
                if (delivery && typeof delivery === 'object') {
                    const sent = ['ops', 'sound', 'desktop']
                        .filter((key) => delivery[key]);
                    parts.push('通道 ' + (sent.length ? sent.join(',') : '无'));
                }
                if (parts.length) {
                    snapLine.textContent = parts.join(' · ');
                    row.appendChild(snapLine);
                }
            }
            const order = item.order as Record<string, unknown> | undefined;
            if (order && (order.text || order.ok !== undefined)) {
                const orderLine = document.createElement('div');
                orderLine.className = 'desk-side-log-order '
                    + (order.ok === false ? 'fail' : 'ok');
                orderLine.textContent = order.ok === false
                    ? `下单失败：${String(order.text || '')}`
                    : `下单：${String(order.text || '已提交')}`;
                row.appendChild(orderLine);
            }
            this.panelBody.appendChild(row);
        }
    }

    private _isAuditLogItem(item: Record<string, unknown>): boolean {
        return item.audit === true
            || String(item.kind || '').startsWith('batch_')
            || ['rule_edit', 'snapshot_clear', 'snapshot_prune',
                'template_apply', 'template_undo'].includes(
                    String(item.kind || ''));
    }

    private _auditKindLabel(item: Record<string, unknown>): string {
        const kind = String(item.kind || '');
        const labels: Record<string, string> = {
            batch_edit: '批量编辑', batch_undo: '批量撤销',
            batch_redo: '批量重做', rule_edit: '规则',
            snapshot_clear: '快照清空', snapshot_prune: '快照清理',
            template_apply: '模板应用', template_undo: '模板撤销',
        };
        return labels[kind] || (item.audit === true ? '审计' : kind || '操作');
    }

    private _auditKindGroup(item: Record<string, unknown>): string {
        const kind = String(item.kind || '');
        if (kind.startsWith('batch_')) return 'batch';
        if (kind === 'rule_edit') return 'rule';
        if (kind === 'template_apply' || kind === 'template_undo') {
            return 'template';
        }
        if (kind === 'snapshot_clear' || kind === 'snapshot_prune') {
            return 'snapshot';
        }
        return item.audit === true ? 'audit' : 'other';
    }

    private _auditKindFilterLabel(): string {
        const labels: Record<string, string> = {
            all: '全部类型', rule: '仅规则', template: '仅模板',
            snapshot: '仅快照', batch: '仅批量', audit: '仅审计',
        };
        return labels[this.auditExportKind] || '全部类型';
    }

    private _auditKindFilterMatch(item: Record<string, unknown>): boolean {
        return this.auditExportKind === 'all'
            || this._auditKindGroup(item) === this.auditExportKind;
    }

    private _auditSourceOf(item: Record<string, unknown>): string {
        return String(item.label || item.source || item.actor
            || '未标注').slice(0, 80);
    }

    private _auditAllowedColumns(): string[] {
        return ['time', 'kind', 'summary', 'changes', 'ids', 'source'];
    }

    private _auditColumnPresetLabel(): string {
        const keys = [...this.auditExportColumns].sort().join(',');
        const scheme = this.auditColumnSchemes.find((item) =>
            item.columns.slice().sort().join(',') === keys);
        if (scheme) return `方案·${scheme.name}`;
        if (keys === 'kind,summary,time') return '简洁';
        if (this.auditExportColumns.size === 6) return '完整';
        return '自定义';
    }

    private _setAuditColumns(columns: string[],
                             anchor: HTMLElement): void {
        this.auditExportColumns = new Set(columns);
        this._saveAuditExportPrefs();
        this._showAuditExportMenu(anchor);
    }

    private _auditSchemeImportLabel(): string {
        return this.auditSchemeImportMode === 'skip' ? '同名跳过'
            : (this.auditSchemeImportMode === 'rename' ? '同名重命名'
                : '同名覆盖');
    }

    private _auditSchemeImportScopeLabel(): string {
        return this.auditSchemeImportScope === 'new' ? '仅新增'
            : (this.auditSchemeImportScope === 'existing'
                ? '仅更新已存在'
                : (this.auditSchemeImportScope === 'rename_only'
                    ? '仅重命名已存在' : '全部方案'));
    }

    private _applyAuditColumnScheme(name: string, anchor: HTMLElement): void {
        const scheme = this.auditColumnSchemes.find(
            (item) => item.name === name);
        if (!scheme) return;
        this.auditExportColumns = new Set(scheme.columns);
        this._saveAuditExportPrefs();
        this.options.onToast?.('info', `已切换列方案：${name}`);
        this._showAuditExportMenu(anchor);
    }

    private _deleteAuditColumnScheme(name: string,
                                     anchor: HTMLElement): void {
        const next = this.auditColumnSchemes.filter(
            (item) => item.name !== name);
        if (next.length === this.auditColumnSchemes.length) return;
        this.auditColumnSchemes = next;
        this._saveAuditExportPrefs();
        this.options.onToast?.('info', `已删除列方案：${name}`);
        this._showAuditExportMenu(anchor);
    }

    private _exportAuditColumnSchemes(): void {
        if (!this.auditColumnSchemes.length) {
            this.options.onToast?.('warning', '还没有保存列方案');
            return;
        }
        const now = new Date();
        const pad = (value: number) => String(value).padStart(2, '0');
        const stamp = `${now.getFullYear()}${pad(now.getMonth() + 1)}`
            + `${pad(now.getDate())}-${pad(now.getHours())}`
            + `${pad(now.getMinutes())}${pad(now.getSeconds())}`;
        const text = JSON.stringify({
            schema: 'minibt.audit.column_schemes',
            version: 1,
            exported_at: new Date().toISOString(),
            schemes: this.auditColumnSchemes.map((item) => ({
                name: item.name, columns: [...item.columns],
            })),
        }, null, 2);
        if (this.options.onExportAudit) {
            this.options.onExportAudit(
                `desk-audit-column-schemes-${stamp}.json`, text,
                this.auditExportOpenFolder);
            this.options.onToast?.('success',
                `已导出 ${this.auditColumnSchemes.length} 个列方案`);
            return;
        }
        try {
            void navigator.clipboard?.writeText(text);
            this.options.onToast?.('info', '列方案 JSON 已复制到剪贴板');
        } catch { /* ignore */ }
    }

    private _pickAuditSchemesFile(anchor: HTMLElement): void {
        const input = document.createElement('input');
        input.type = 'file';
        input.accept = '.json,application/json';
        input.style.display = 'none';
        input.addEventListener('change', () => {
            const file = input.files && input.files[0];
            if (!file) {
                input.remove();
                return;
            }
            const reader = new FileReader();
            reader.onload = () => {
                input.remove();
                this._importAuditColumnSchemesText(
                    String(reader.result || ''), anchor);
            };
            reader.onerror = () => {
                input.remove();
                this.options.onToast?.('error', '读取列方案文件失败');
            };
            reader.readAsText(file);
        });
        document.body.appendChild(input);
        input.click();
    }

    private _importAuditColumnSchemesText(text: string,
                                          anchor: HTMLElement): void {
        let parsed: unknown;
        try {
            parsed = JSON.parse(text);
        } catch {
            this.options.onToast?.('warning', '列方案 JSON 解析失败');
            return;
        }
        const record = parsed && typeof parsed === 'object'
            ? parsed as Record<string, unknown> : null;
        const raw = Array.isArray(parsed) ? parsed
            : (record && Array.isArray(record.schemes)
                ? record.schemes as unknown[] : []);
        const allowed = this._auditAllowedColumns();
        const incoming: AuditColumnScheme[] = [];
        for (const item of raw.slice(0, 12)) {
            if (!item || typeof item !== 'object') continue;
            const src = item as Record<string, unknown>;
            const name = String(src.name || '').trim().slice(0, 24);
            const columns = (Array.isArray(src.columns)
                ? src.columns as unknown[] : [])
                .map(String).filter((col) => allowed.includes(col));
            if (!name || !columns.length) continue;
            incoming.push({ name, columns: [...new Set(columns)] });
        }
        if (!incoming.length) {
            this.options.onToast?.('warning', '文件中没有可用列方案');
            return;
        }
        this._showAuditSchemeImportPreview(incoming, anchor);
    }

    /** 导入前预览：算出每条方案的处置（新增 / 覆盖 / 重命名 / 跳过）✓ */
    private _planAuditSchemeImport(incoming: AuditColumnScheme[]): {
        plan: Array<{ scheme: AuditColumnScheme;
            action: 'add' | 'overwrite' | 'rename' | 'skip';
            target: string }>;
        next: AuditColumnScheme[];
    } {
        let merged = [...this.auditColumnSchemes];
        const plan: Array<{ scheme: AuditColumnScheme;
            action: 'add' | 'overwrite' | 'rename' | 'skip';
            target: string }> = [];
        for (const scheme of incoming) {
            const index = merged.findIndex(
                (item) => item.name === scheme.name);
            const exists = index >= 0;
            if ((this.auditSchemeImportScope === 'new' && exists)
                || (this.auditSchemeImportScope === 'existing' && !exists)) {
                plan.push({ scheme, action: 'skip', target: scheme.name });
                continue;
            }
            if (this.auditSchemeImportScope === 'rename_only') {
                if (!exists) {
                    plan.push({
                        scheme, action: 'skip', target: scheme.name,
                    });
                    continue;
                }
                let seq = 2;
                let name = `${scheme.name} (${seq})`.slice(0, 24);
                while (merged.some((item) => item.name === name)) {
                    name = `${scheme.name} (${++seq})`.slice(0, 24);
                }
                merged = [...merged, { ...scheme, name }];
                plan.push({ scheme, action: 'rename', target: name });
                continue;
            }
            if (!exists) {
                merged = [...merged, scheme];
                plan.push({ scheme, action: 'add', target: scheme.name });
                continue;
            }
            if (this.auditSchemeImportMode === 'skip') {
                plan.push({ scheme, action: 'skip', target: scheme.name });
                continue;
            }
            if (this.auditSchemeImportMode === 'rename') {
                let seq = 2;
                let name = `${scheme.name} (${seq})`.slice(0, 24);
                while (merged.some((item) => item.name === name)) {
                    name = `${scheme.name} (${++seq})`.slice(0, 24);
                }
                merged = [...merged, { ...scheme, name }];
                plan.push({ scheme, action: 'rename', target: name });
                continue;
            }
            merged[index] = scheme;
            plan.push({
                scheme, action: 'overwrite', target: scheme.name,
            });
        }
        return { plan, next: merged.slice(-12) };
    }

    private _showAuditSchemeImportPreview(incoming: AuditColumnScheme[],
                                          anchor: HTMLElement): void {
        this.auditPendingSchemeImport = { incoming, anchor };
        const { plan } = this._planAuditSchemeImport(incoming);
        const labels: Record<string, string> = {
            add: '新增', overwrite: '覆盖', rename: '重命名', skip: '跳过',
        };
        const items: MenuItem[] = [
            {
                label: `列方案导入预览（${incoming.length} 个`
                    + ` · 策略：${this._auditSchemeImportLabel()}`
                    + ` · 范围：${this._auditSchemeImportScopeLabel()}）`,
                disabled: true,
            },
            ...plan.map((entry): MenuItem => ({
                label: `${labels[entry.action]} ${entry.scheme.name}`
                    + (entry.action === 'rename'
                        ? ` → ${entry.target}` : '')
                    + `（${entry.scheme.columns.join('/')}）`,
                disabled: true,
            })),
            { label: '', separator: true },
            {
                label: '确认导入',
                title: '按上面的预览结果写入列方案',
                run: () => this._commitAuditSchemeImport(),
            },
            {
                label: '取消',
                title: '不导入，保留当前列方案',
                run: () => {
                    this.auditPendingSchemeImport = null;
                },
            },
        ];
        showMenuBelow(anchor, items);
    }

    private _commitAuditSchemeImport(): void {
        const pending = this.auditPendingSchemeImport;
        if (!pending) return;
        this.auditPendingSchemeImport = null;
        const { plan, next } = this._planAuditSchemeImport(pending.incoming);
        const counts: Record<string, number> = {
            add: 0, overwrite: 0, rename: 0, skip: 0,
        };
        for (const entry of plan) counts[entry.action] += 1;
        this.auditColumnSchemes = next;
        this._saveAuditExportPrefs();
        this.options.onToast?.('success',
            `已导入 ${pending.incoming.length} 个列方案（新增 ${counts.add}`
            + ` / 覆盖 ${counts.overwrite} / 重命名 ${counts.rename}`
            + ` / 跳过 ${counts.skip}）`);
        this._showAuditExportMenu(pending.anchor);
    }

    private _setAuditSchemeImportMode(mode: 'overwrite' | 'skip' | 'rename',
                                      anchor: HTMLElement): void {
        this.auditSchemeImportMode = mode;
        this._saveAuditExportPrefs();
        const labels: Record<string, string> = {
            overwrite: '同名覆盖', skip: '同名跳过', rename: '同名重命名',
        };
        this.options.onToast?.('info',
            `列方案导入策略：${labels[mode]}`);
        this._showAuditExportMenu(anchor);
    }

    private _setAuditSchemeImportScope(
            scope: 'all' | 'new' | 'existing' | 'rename_only',
            anchor: HTMLElement): void {
        this.auditSchemeImportScope = scope;
        this._saveAuditExportPrefs();
        this.options.onToast?.('info',
            `列方案导入范围：${this._auditSchemeImportScopeLabel()}`);
        this._showAuditExportMenu(anchor);
    }

    private _setAuditHistoryLimit(limit: number,
                                  anchor: HTMLElement): void {
        if (![5, 10, 20, 30].includes(limit)) return;
        this.auditExportHistoryLimit = limit;
        this.auditExportHistory = this.auditExportHistory.slice(0, limit);
        this._saveAuditExportPrefs();
        this.options.onToast?.('info',
            `导出历史保留最近 ${limit} 条`);
        this._showAuditExportMenu(anchor);
    }

    private _clearAuditExportHistory(anchor: HTMLElement): void {
        if (!this.auditExportHistory.length) return;
        this.auditExportHistory = [];
        this._saveAuditExportPrefs();
        this.options.onToast?.('info', '已清空导出历史');
        this._showAuditExportMenu(anchor);
    }

    private _setAuditExportTemplate(template: string,
                                     anchor: HTMLElement): void {
        this.auditExportTemplate = String(template || '').trim().slice(0, 120);
        this._saveAuditExportPrefs();
        this.options.onToast?.('info', this.auditExportTemplate
            ? `文件名模板：${this.auditExportTemplate}`
            : '文件名模板：默认');
        this._showAuditExportMenu(anchor);
    }

    private _promptAuditExportTemplate(anchor: HTMLElement): void {
        const overlay = document.createElement('div');
        overlay.style.cssText = 'position:fixed;inset:0;'
            + 'background:rgba(0,0,0,.45);z-index:13000;display:flex;'
            + 'align-items:center;justify-content:center;';
        const box = document.createElement('div');
        box.style.cssText = 'min-width:320px;padding:14px;border-radius:10px;'
            + 'background:var(--desk-panel,#161a20);'
            + 'color:var(--desk-text,#d8d9db);'
            + 'border:1px solid var(--desk-border,#262c36);font-size:12.5px;';
        const title = document.createElement('div');
        title.textContent = '导出文件名模板';
        title.style.cssText = 'font-weight:600;margin-bottom:6px;';
        const hint = document.createElement('div');
        hint.textContent = '可用占位：{date} {time} {stamp} {kind} {scope} {ext}';
        hint.style.cssText = 'opacity:.75;font-size:11px;margin-bottom:8px;';
        const input = document.createElement('input');
        input.type = 'text';
        input.value = this.auditExportTemplate
            || 'desk-audit-{date}-{kind}.{ext}';
        input.placeholder = 'desk-audit-{date}-{kind}.{ext}';
        input.maxLength = 120;
        input.style.cssText = 'width:100%;box-sizing:border-box;height:28px;'
            + 'padding:0 8px;border-radius:6px;'
            + 'border:1px solid var(--desk-border,#262c36);'
            + 'background:var(--desk-panel,#161a20);color:inherit;'
            + 'margin-bottom:10px;font-size:12.5px;';
        const row = document.createElement('div');
        row.style.cssText = 'display:flex;justify-content:flex-end;gap:8px;';
        const cancel = document.createElement('button');
        cancel.type = 'button';
        cancel.className = 'desk-tool';
        cancel.textContent = '取消';
        const ok = document.createElement('button');
        ok.type = 'button';
        ok.className = 'desk-tool primary';
        ok.textContent = '保存';
        const close = (): void => overlay.remove();
        cancel.addEventListener('click', close);
        ok.addEventListener('click', () => {
            close();
            this._setAuditExportTemplate(input.value, anchor);
        });
        input.addEventListener('keydown', (event) => {
            if (event.key === 'Enter') ok.click();
            else if (event.key === 'Escape') close();
        });
        row.append(cancel, ok);
        box.append(title, hint, input, row);
        overlay.appendChild(box);
        document.body.appendChild(overlay);
        input.focus();
        input.select();
    }

    /** 套用文件名模板（未设置时保持旧命名）✓ */
    private _auditFileName(format: 'csv' | 'json', stamp: string,
                           dateTag: string, timeTag: string): string {
        const kindTag = this.auditExportKind === 'all'
            ? '' : `-${this.auditExportKind}`;
        const raw = String(this.auditExportTemplate || '').trim();
        if (!raw) return `desk-audit-${stamp}${kindTag}.${format}`;
        const replaced = raw
            .replace(/\{stamp\}/g, stamp)
            .replace(/\{date\}/g, dateTag)
            .replace(/\{time\}/g, timeTag)
            .replace(/\{kind\}/g, this.auditExportKind === 'all'
                ? '' : this.auditExportKind)
            .replace(/\{scope\}/g, this.auditExportScope)
            .replace(/\{ext\}/g, format);
        let clean = replaced.replace(/[\\/:*?"<>|\s]+/g, '-')
            .replace(/-+/g, '-').replace(/^[-.]+|[-.]+$/g, '');
        if (!clean) clean = `desk-audit-${stamp}`;
        clean = clean.replace(/\.(csv|json)$/i, '');
        return `${clean}.${format}`;
    }

    private _reopenAuditExportFolder(entry: AuditHistoryEntry): void {
        if (!entry.filename) {
            this.options.onToast?.('warning', '该导出记录缺少文件名');
            return;
        }
        if (!this.options.onOpenExportFile) {
            this.options.onToast?.('warning', '当前页面不支持打开导出目录');
            return;
        }
        this.options.onOpenExportFile(entry.filename, { folder: true });
    }

    private _copyAuditExportPath(entry: AuditHistoryEntry): void {
        if (!entry.filename) {
            this.options.onToast?.('warning', '该导出记录缺少文件名');
            return;
        }
        if (this.options.onOpenExportFile) {
            this.options.onOpenExportFile(entry.filename, { copy: true });
            return;
        }
        if (this.options.onCopyText) {
            this.options.onCopyText(entry.filename);
            this.options.onToast?.('info', '已复制导出文件名');
            return;
        }
        this.options.onToast?.('warning', '当前页面不支持复制导出路径');
    }

    /** 保存当前导出列为命名方案（重名覆盖） / 重命名旧方案 ✓ */
    private _promptAuditColumnSchemeName(anchor: HTMLElement,
                                         renameFrom = ''): void {
        const overlay = document.createElement('div');
        overlay.style.cssText = 'position:fixed;inset:0;'
            + 'background:rgba(0,0,0,.45);z-index:13000;display:flex;'
            + 'align-items:center;justify-content:center;';
        const box = document.createElement('div');
        box.style.cssText = 'min-width:300px;padding:14px;border-radius:10px;'
            + 'background:var(--desk-panel,#161a20);'
            + 'color:var(--desk-text,#d8d9db);'
            + 'border:1px solid var(--desk-border,#262c36);font-size:12.5px;';
        const title = document.createElement('div');
        title.textContent = renameFrom
            ? '重命名列方案' : '保存当前导出列为命名方案';
        title.style.cssText = 'font-weight:600;margin-bottom:8px;';
        const input = document.createElement('input');
        input.type = 'text';
        input.value = renameFrom || `方案 ${this.auditColumnSchemes.length + 1}`;
        input.placeholder = '方案名称（最多 24 字）';
        input.maxLength = 24;
        input.style.cssText = 'width:100%;box-sizing:border-box;height:28px;'
            + 'padding:0 8px;border-radius:6px;'
            + 'border:1px solid var(--desk-border,#262c36);'
            + 'background:var(--desk-panel,#161a20);color:inherit;'
            + 'margin-bottom:10px;font-size:12.5px;';
        const row = document.createElement('div');
        row.style.cssText = 'display:flex;justify-content:flex-end;gap:8px;';
        const cancel = document.createElement('button');
        cancel.type = 'button';
        cancel.className = 'desk-tool';
        cancel.textContent = '取消';
        const ok = document.createElement('button');
        ok.type = 'button';
        ok.className = 'desk-tool primary';
        ok.textContent = '保存';
        const close = (): void => overlay.remove();
        cancel.addEventListener('click', close);
        ok.addEventListener('click', () => {
            const name = input.value.trim().slice(0, 24);
            if (!name) {
                input.focus();
                return;
            }
            if (renameFrom) {
                if (name === renameFrom) {
                    close();
                    return;
                }
                if (this.auditColumnSchemes.some(
                    (item) => item.name === name)) {
                    this.options.onToast?.('warning',
                        `已存在同名方案：${name}`);
                    return;
                }
                this.auditColumnSchemes = this.auditColumnSchemes.map(
                    (item) => (item.name === renameFrom
                        ? { ...item, name } : item));
                this._saveAuditExportPrefs();
                close();
                this.options.onToast?.('success', `已重命名为：${name}`);
                this._showAuditExportMenu(anchor);
                return;
            }
            const columns = this._auditAllowedColumns().filter(
                (col) => this.auditExportColumns.has(col));
            if (!columns.length) return;
            const scheme = { name, columns };
            const index = this.auditColumnSchemes.findIndex(
                (item) => item.name === name);
            this.auditColumnSchemes = index >= 0
                ? this.auditColumnSchemes.map((item, idx) =>
                    (idx === index ? scheme : item))
                : [...this.auditColumnSchemes, scheme].slice(-12);
            this._saveAuditExportPrefs();
            close();
            this.options.onToast?.('success', `已保存列方案：${name}`);
            this._showAuditExportMenu(anchor);
        });
        input.addEventListener('keydown', (event) => {
            if (event.key === 'Enter') ok.click();
            else if (event.key === 'Escape') close();
        });
        row.append(cancel, ok);
        box.append(title, input, row);
        overlay.appendChild(box);
        document.body.appendChild(overlay);
        input.focus();
        input.select();
    }

    private _reExportAuditHistory(entry: AuditHistoryEntry): void {
        if (!entry) return;
        this.auditExportScope = entry.scope;
        this.auditExportFrom = Number(entry.from) || 0;
        this.auditExportTo = Number(entry.to) || 0;
        this.auditExportKind = entry.kind;
        this.auditExportSource = String(entry.source || '');
        const columns = (entry.columns || []).filter(
            (col) => this._auditAllowedColumns().includes(col));
        if (columns.length) this.auditExportColumns = new Set(columns);
        this.auditExportOpenFolder = !!entry.openFolder;
        this._saveAuditExportPrefs();
        this._exportAuditLog(entry.format);
    }

    /** 预览搜索词：空格分隔多个包含词；`-词` / `!词` 为排除词 ✓ */
    private _auditPreviewTokens(query: string): {
        include: string[]; exclude: string[];
    } {
        const include: string[] = [];
        const exclude: string[] = [];
        for (const raw of String(query || '').trim().split(/\s+/)) {
            const token = raw.trim();
            if (!token) continue;
            if ((token.startsWith('-') || token.startsWith('!'))
                && token.length > 1) {
                exclude.push(token.slice(1).toLowerCase());
            } else {
                include.push(token.toLowerCase());
            }
        }
        return { include, exclude };
    }

    private _auditRowMatchesQuery(item: Record<string, unknown>,
                                  query: string): boolean {
        const { include, exclude } = this._auditPreviewTokens(query);
        if (!include.length && !exclude.length) return true;
        const hay = [
            String(item.summary || item.message || ''),
            this._auditKindLabel(item), String(item.kind || ''),
            this._auditSourceOf(item),
            Array.isArray(item.changes)
                ? (item.changes as unknown[]).map(String).join('；') : '',
            Array.isArray(item.ids)
                ? (item.ids as unknown[]).map(String).join(' ') : '',
        ].join(' ').toLowerCase();
        if (include.some((token) => !hay.includes(token))) return false;
        if (exclude.some((token) => hay.includes(token))) return false;
        return true;
    }

    private _promptAuditPreviewQuery(anchor: HTMLElement): void {
        const overlay = document.createElement('div');
        overlay.style.cssText = 'position:fixed;inset:0;'
            + 'background:rgba(0,0,0,.45);z-index:13000;display:flex;'
            + 'align-items:center;justify-content:center;';
        const box = document.createElement('div');
        box.style.cssText = 'min-width:300px;padding:14px;border-radius:10px;'
            + 'background:var(--desk-panel,#161a20);'
            + 'color:var(--desk-text,#d8d9db);'
            + 'border:1px solid var(--desk-border,#262c36);font-size:12.5px;';
        const title = document.createElement('div');
        title.textContent = '预览搜索关键词';
        title.style.cssText = 'font-weight:600;margin-bottom:8px;';
        const input = document.createElement('input');
        input.type = 'text';
        input.value = this.auditPreviewQuery;
        input.placeholder = '空格分隔多个关键词；-词 表示排除';
        input.style.cssText = 'width:100%;box-sizing:border-box;height:28px;'
            + 'padding:0 8px;border-radius:6px;'
            + 'border:1px solid var(--desk-border,#262c36);'
            + 'background:var(--desk-panel,#161a20);color:inherit;'
            + 'margin-bottom:10px;font-size:12.5px;';
        const row = document.createElement('div');
        row.style.cssText = 'display:flex;justify-content:flex-end;gap:8px;';
        const cancel = document.createElement('button');
        cancel.type = 'button';
        cancel.className = 'desk-tool';
        cancel.textContent = '取消';
        const clear = document.createElement('button');
        clear.type = 'button';
        clear.className = 'desk-tool';
        clear.textContent = '清除';
        const ok = document.createElement('button');
        ok.type = 'button';
        ok.className = 'desk-tool primary';
        ok.textContent = '应用';
        const close = (): void => overlay.remove();
        cancel.addEventListener('click', close);
        clear.addEventListener('click', () => {
            this.auditPreviewQuery = '';
            this.auditPreviewPage = 0;
            close();
            this._showAuditExportMenu(anchor);
        });
        ok.addEventListener('click', () => {
            this.auditPreviewQuery = input.value.trim().slice(0, 80);
            this.auditPreviewPage = 0;
            close();
            this._showAuditExportMenu(anchor);
        });
        input.addEventListener('keydown', (event) => {
            if (event.key === 'Enter') ok.click();
            else if (event.key === 'Escape') close();
        });
        row.append(clear, cancel, ok);
        box.append(title, input, row);
        overlay.appendChild(box);
        document.body.appendChild(overlay);
        input.focus();
        input.select();
    }

    private _auditExportLabel(): string {
        return `${this._auditScopeLabel()}`
            + (this.auditExportKind === 'all'
                ? '' : ` · ${this._auditKindFilterLabel()}`)
            + (this.auditExportSource
                ? ` · ${this.auditExportSource}` : '');
    }

    private _auditRowKey(item: Record<string, unknown>): string {
        return `${Number(item.at || 0)}|${String(item.kind || '')}|`
            + `${String(item.summary || item.message || '')}`;
    }

    private _scrollToAuditHighlight(): void {
        const scroll = (): void => {
            const row = this.panelBody
                .querySelector<HTMLElement>('.desk-side-log-row.highlight');
            if (row && typeof row.scrollIntoView === 'function') {
                row.scrollIntoView({ block: 'center', behavior: 'smooth' });
            }
        };
        try {
            if (typeof window.requestAnimationFrame === 'function') {
                window.requestAnimationFrame(scroll);
            } else {
                scroll();
            }
        } catch { /* ignore */ }
    }

    private _setAlertLogFilter(filter: 'all' | 'audit'): void {
        if (this.alertLogFilter === filter) return;
        this.alertLogFilter = filter;
        this._renderAlerts();
        this._scrollToAuditHighlight();
    }

    private _focusAuditKey(key: string,
                           filter: 'all' | 'audit' = 'audit'): boolean {
        if (!key) return false;
        this.alertView = 'log';
        this.alertLogFilter = filter;
        this.alertLogHighlight = key;
        writeStorage(ALERT_TAB_KEY, 'log');
        this.setPanel('alerts');
        this._scrollToAuditHighlight();
        return true;
    }

    /** 切到侧栏「触发记录」并高亮 / 滚动到指定审计记录 ✓ */
    public focusAuditLog(record: Record<string, unknown>,
                         filter: 'all' | 'audit' = 'audit'): boolean {
        if (!record || typeof record !== 'object') return false;
        const key = this._auditRowKey(record);
        if (!this.alertLog.some((item) =>
            this._auditRowKey(item) === key)) return false;
        return this._focusAuditKey(key, filter);
    }

    private _auditLogKeys(): string[] {
        return this.alertLog.slice().reverse()
            .filter((item) => this._isAuditLogItem(item))
            .map((item) => this._auditRowKey(item));
    }

    /** 侧栏日志键盘上下切换审计记录（-1 上一条 / +1 下一条） ✓ */
    public stepAuditLog(direction: -1 | 1, distance = 1): boolean {
        const keys = this._auditLogKeys();
        if (!keys.length) return false;
        const current = keys.indexOf(this.alertLogHighlight);
        const step = Math.max(1, Math.round(Number(distance) || 1));
        const next = current < 0 ? 0 : Math.max(0, Math.min(
            keys.length - 1, current + direction * step));
        if (next === current) return false;
        return this._focusAuditKey(keys[next]);
    }

    /** Home / End 跳到最新 / 最早一条审计记录 ✓ */
    public jumpAuditLog(edge: 'newest' | 'oldest'): boolean {
        const keys = this._auditLogKeys();
        if (!keys.length) return false;
        const key = edge === 'newest'
            ? keys[0] : keys[keys.length - 1];
        if (key === this.alertLogHighlight) return false;
        return this._focusAuditKey(key);
    }

    private _loadAuditExportPrefs(): void {
        if (this.auditExportPrefsLoaded) return;
        this.auditExportPrefsLoaded = true;
        try {
            const raw = readStorage(AUDIT_EXPORT_RANGE_KEY);
            if (!raw) return;
            const data = JSON.parse(raw) as Record<string, unknown>;
            const scope = String(data?.scope || 'all');
            if (['all', 'today', 'yesterday', '24h', 'week', 'week7', '1h',
                'filtered', 'custom'].includes(scope)) {
                this.auditExportScope = scope as typeof this.auditExportScope;
            }
            this.auditExportFrom = Number(data?.from) || 0;
            this.auditExportTo = Number(data?.to) || 0;
            const kind = String(data?.kind || 'all');
            if (['all', 'rule', 'template', 'snapshot', 'batch', 'audit']
                .includes(kind)) {
                this.auditExportKind = kind as typeof this.auditExportKind;
            }
            this.auditExportSource = String(data?.source || '')
                .slice(0, 80);
            const rawColumns = data?.columns;
            if (Array.isArray(rawColumns)) {
                const allowed = this._auditAllowedColumns();
                const columns = rawColumns.map(String)
                    .filter((item) => allowed.includes(item));
                if (columns.length) {
                    this.auditExportColumns = new Set(columns);
                }
            }
            const rawSchemes = data?.schemes;
            if (Array.isArray(rawSchemes)) {
                const allowed = this._auditAllowedColumns();
                this.auditColumnSchemes = rawSchemes.slice(0, 12)
                    .map((item): AuditColumnScheme | null => {
                        const src = (item && typeof item === 'object'
                            ? item : {}) as Record<string, unknown>;
                        const name = String(src.name || '').trim()
                            .slice(0, 24);
                        const cols = (Array.isArray(src.columns)
                            ? src.columns as unknown[] : [])
                            .map(String).filter((col) => allowed.includes(col));
                        return name && cols.length
                            ? { name, columns: [...new Set(cols)] } : null;
                    })
                    .filter((item): item is AuditColumnScheme => !!item);
            }
            const rawLimit = Number(data?.history_limit);
            if ([5, 10, 20, 30].includes(rawLimit)) {
                this.auditExportHistoryLimit = rawLimit;
            }
            const rawSchemeMode = String(data?.scheme_import_mode || '');
            if (['overwrite', 'skip', 'rename'].includes(rawSchemeMode)) {
                this.auditSchemeImportMode = rawSchemeMode as
                    'overwrite' | 'skip' | 'rename';
            }
            const rawTemplate = String(data?.file_template || '').trim();
            this.auditExportTemplate = rawTemplate.slice(0, 120);
            const rawScope = String(data?.scheme_import_scope || '');
            if (['all', 'new', 'existing', 'rename_only'].includes(
                    rawScope)) {
                this.auditSchemeImportScope = rawScope as
                    'all' | 'new' | 'existing' | 'rename_only';
            }
            const rawHistory = data?.history;
            if (Array.isArray(rawHistory)) {
                const scopes = ['all', 'today', 'yesterday', '24h', 'week',
                    'week7', '1h', 'filtered', 'custom'];
                const kinds = ['all', 'rule', 'template', 'snapshot',
                    'batch', 'audit'];
                const allowed = this._auditAllowedColumns();
                this.auditExportHistory = rawHistory
                    .slice(0, this.auditExportHistoryLimit)
                    .map((item): AuditHistoryEntry | null => {
                        const src = (item && typeof item === 'object'
                            ? item : {}) as Record<string, unknown>;
                        const format = String(src.format || '');
                        if (format !== 'csv' && format !== 'json') return null;
                        const scope = String(src.scope || 'all');
                        const kind = String(src.kind || 'all');
                        const cols = (Array.isArray(src.columns)
                            ? src.columns as unknown[] : [])
                            .map(String).filter((col) => allowed.includes(col));
                        return {
                            at: Number(src.at) || 0,
                            format: format as 'csv' | 'json',
                            rows: Math.max(0, Number(src.rows) || 0),
                            label: String(src.label || '').slice(0, 120),
                            scope: (scopes.includes(scope) ? scope
                                : 'all') as AuditScope,
                            from: Number(src.from) || 0,
                            to: Number(src.to) || 0,
                            kind: (kinds.includes(kind) ? kind
                                : 'all') as AuditKind,
                            source: String(src.source || '').slice(0, 80),
                            columns: cols.length ? [...new Set(cols)]
                                : [...allowed],
                            openFolder: src.openFolder === true,
                            filename: String(src.filename || '').slice(0, 160),
                        };
                    })
                    .filter((item): item is AuditHistoryEntry => !!item);
            }
        } catch { /* ignore */ }
    }

    private _saveAuditExportPrefs(): void {
        try {
            writeStorage(AUDIT_EXPORT_RANGE_KEY, JSON.stringify({
                scope: this.auditExportScope,
                from: this.auditExportFrom,
                to: this.auditExportTo,
                kind: this.auditExportKind,
                source: this.auditExportSource,
                columns: [...this.auditExportColumns],
                schemes: this.auditColumnSchemes.map((item) => ({
                    name: item.name, columns: [...item.columns],
                })),
                history_limit: this.auditExportHistoryLimit,
                scheme_import_mode: this.auditSchemeImportMode,
                scheme_import_scope: this.auditSchemeImportScope,
                file_template: this.auditExportTemplate,
                history: this.auditExportHistory.slice(
                    0, this.auditExportHistoryLimit),
            }));
        } catch { /* ignore */ }
    }

    private _auditScopeLabel(scope = this.auditExportScope): string {
        const labels: Record<string, string> = {
            all: '全部审计', today: '仅今日', yesterday: '昨天',
            '24h': '最近 24 小时', week: '本周',
            week7: '近 7 个交易日', '1h': '最近 1 小时',
            filtered: '仅当前筛选', custom: '自定义时间',
        };
        return labels[scope] || scope;
    }

    private _showAuditExportMenu(anchor: HTMLElement): void {
        this._loadAuditExportPrefs();
        // 打开时刷新一次导出文件存在性 / 大小（exports 补丁回来会更新）✓
        this._refreshExportFiles();
        const scopeOptions: Array<[typeof this.auditExportScope, string]> = [
            ['all', '全部审计'],
            ['today', '仅今日'],
            ['yesterday', '昨天'],
            ['24h', '最近 24 小时'],
            ['week', '本周'],
            ['week7', '近 7 个交易日'],
            ['1h', '最近 1 小时'],
            ['filtered', '仅当前筛选'],
            ['custom', '自定义时间范围…'],
        ];
        const kindLabels: Record<string, string> = {
            all: '全部类型', rule: '仅规则', template: '仅模板',
            snapshot: '仅快照', batch: '仅批量', audit: '仅审计',
        };
        const sourceRows = this._auditRowsForScope(
            this.auditExportScope, true);
        const sources = [...new Set(sourceRows.map(
            (row) => this._auditSourceOf(row)))].slice(0, 20);
        const rows = this._auditRowsForCurrentScope();
        const byKind = new Map<string, number>();
        for (const row of rows) {
            const label = this._auditKindLabel(row);
            byKind.set(label, (byKind.get(label) || 0) + 1);
        }
        const kindEntries = [...byKind.entries()]
            .sort((a, b) => b[1] - a[1]);
        const kindBrief = kindEntries.slice(0, 4)
            .map(([label, count]) => `${label}${count}`).join('/');
        const kindItems: MenuItem[] = kindEntries.length
            ? kindEntries.map(([label, count]): MenuItem => ({
                label: `${label}（${count} 条）`, disabled: true,
            }))
            : [{ label: '暂无记录', disabled: true }];
        const pageSize = 5;
        const previewSource = this.auditPreviewQuery
            ? rows.filter((row) =>
                this._auditRowMatchesQuery(row, this.auditPreviewQuery))
            : rows;
        const totalPages = Math.max(1,
            Math.ceil(previewSource.length / pageSize));
        const page = Math.max(0,
            Math.min(totalPages - 1, this.auditPreviewPage));
        this.auditPreviewPage = page;
        const newest = previewSource.slice().reverse();
        const previewRows = newest.slice(page * pageSize,
            (page + 1) * pageSize);
        const previewItems: MenuItem[] = previewRows.length
            ? previewRows.map((row): MenuItem => {
                const at = Number(row.at || 0);
                const time = at > 0 ? new Date(at * 1000)
                    .toLocaleString('zh-CN', { hour12: false }) : '--';
                const summary = String(row.summary || row.message || '')
                    .slice(0, 60);
                const rawLabel = (`${time} ${this._auditKindLabel(row)}`
                    + ` · ${summary}`).slice(0, 120);
                const tokens = this._auditPreviewTokens(
                    this.auditPreviewQuery);
                return {
                    label: rawLabel,
                    highlight: tokens.include,
                    excludeHighlight: tokens.exclude,
                    title: '点击在侧栏日志中定位该记录',
                    run: () => this.focusAuditLog(row,
                        this._isAuditLogItem(row) ? 'audit' : 'all'),
                };
            })
            : [{ label: '暂无记录', disabled: true }];
        if (previewSource.length) {
            previewItems.push({ label: '', separator: true });
            previewItems.push({
                label: `第 ${page + 1} / ${totalPages} 页`,
                disabled: true,
            });
            previewItems.push({
                label: '上一页',
                disabled: page <= 0,
                run: () => {
                    this.auditPreviewPage = page - 1;
                    this._showAuditExportMenu(anchor);
                },
            });
            previewItems.push({
                label: '下一页',
                disabled: page >= totalPages - 1,
                run: () => {
                    this.auditPreviewPage = page + 1;
                    this._showAuditExportMenu(anchor);
                },
            });
        }
        const items: MenuItem[] = [
            { label: '导出范围（会记住上次选择）', disabled: true },
            ...scopeOptions.map(([scope, label]): MenuItem => {
                const count = this._auditRowsForScope(scope).length;
                return {
                    label: `${this.auditExportScope === scope ? '☑' : '☐'}`
                        + ` ${label}（${count} 条）`,
                    selected: this.auditExportScope === scope,
                    run: () => {
                        if (scope === 'custom') {
                            this._promptAuditRange(anchor);
                            return;
                        }
                        this.auditExportScope = scope;
                        this.auditPreviewPage = 0;
                        this._saveAuditExportPrefs();
                        this._showAuditExportMenu(anchor);
                    },
                };
            }),
            {
                label: `操作类型：${this._auditKindFilterLabel()}`,
                title: '叠加操作类型过滤后再统计 / 导出',
                submenu: (['all', 'rule', 'template', 'snapshot',
                    'batch', 'audit'] as const).map((kind): MenuItem => ({
                    label: `${this.auditExportKind === kind ? '☑' : '☐'}`
                        + ` ${kindLabels[kind]}`,
                    run: () => {
                        this.auditExportKind = kind;
                        this.auditPreviewPage = 0;
                        this._saveAuditExportPrefs();
                        this._showAuditExportMenu(anchor);
                    },
                })),
            },
            {
                label: `操作来源：${this.auditExportSource || '全部来源'}`,
                title: '按审计 label / source / actor 过滤',
                submenu: [
                    {
                        label: `${this.auditExportSource ? '☐' : '☑'}`
                            + ' 全部来源',
                        run: () => {
                            this.auditExportSource = '';
                            this.auditPreviewPage = 0;
                            this._saveAuditExportPrefs();
                            this._showAuditExportMenu(anchor);
                        },
                    },
                    ...sources.map((source): MenuItem => ({
                        label: `${this.auditExportSource === source
                            ? '☑' : '☐'} ${source}`,
                        run: () => {
                            this.auditExportSource = source;
                            this.auditPreviewPage = 0;
                            this._saveAuditExportPrefs();
                            this._showAuditExportMenu(anchor);
                        },
                    })),
                ],
            },
            {
                label: `导出列：${[...this.auditExportColumns]
                    .join('/')}`,
                title: '勾选 CSV / JSON 导出的列',
                submenu: [
                    {
                        label: `当前方案：${this._auditColumnPresetLabel()}`,
                        disabled: true,
                    },
                    {
                        label: '简洁列（时间/类型/摘要）',
                        run: () => this._setAuditColumns(
                            ['time', 'kind', 'summary'], anchor),
                    },
                    {
                        label: '完整列（全部 6 列）',
                        run: () => this._setAuditColumns(
                            ['time', 'kind', 'summary', 'changes',
                                'ids', 'source'], anchor),
                    },
                    {
                        label: '保存当前列为命名方案…',
                        title: '把当前勾选的导出列存成命名方案，随时一键切换',
                        run: () => this._promptAuditColumnSchemeName(anchor),
                    },
                    {
                        label: '导入列方案 JSON…',
                        run: () => this._pickAuditSchemesFile(anchor),
                    },
                    {
                        label: `列方案导入策略：${this._auditSchemeImportLabel()}`,
                        submenu: (['overwrite', 'skip', 'rename'] as const).map(
                            (mode): MenuItem => ({
                                label: `${this.auditSchemeImportMode === mode
                                    ? '☑' : '☐'} ${mode === 'skip'
                                    ? '同名跳过' : (mode === 'rename'
                                        ? '同名重命名' : '同名覆盖')}`,
                                run: () => this._setAuditSchemeImportMode(
                                    mode, anchor),
                            })),
                    },
                    {
                        label: `导入范围：${this._auditSchemeImportScopeLabel()}`,
                        title: '限制导入时只处理新增方案或只更新已存在方案',
                        submenu: ([
                            ['all', '全部方案'],
                            ['new', '仅新增（跳过同名）'],
                            ['existing', '仅更新已存在'],
                            ['rename_only', '仅重命名已存在'],
                        ] as const).map(([scope, label]): MenuItem => ({
                            label: `${this.auditSchemeImportScope === scope
                                ? '☑' : '☐'} ${label}`,
                            run: () => this._setAuditSchemeImportScope(
                                scope, anchor),
                        })),
                    },
                    {
                        label: '导出列方案 JSON',
                        disabled: !this.auditColumnSchemes.length,
                        run: () => this._exportAuditColumnSchemes(),
                    },
                    ...this.auditColumnSchemes.map((scheme): MenuItem => ({
                        label: `应用列方案：${scheme.name}`
                            + `（${scheme.columns.join('/')}）`,
                        title: '点击立即切换；✎ 重命名 / ✕ 删除',
                        run: () => this._applyAuditColumnScheme(
                            scheme.name, anchor),
                        trailingAction: {
                            icon: '✎',
                            title: '重命名该方案',
                            onClick: () => this._promptAuditColumnSchemeName(
                                anchor, scheme.name),
                        },
                        onDelete: () => this._deleteAuditColumnScheme(
                            scheme.name, anchor),
                    })),
                    { label: '', separator: true },
                    ['time', '时间'], ['kind', '类型'],
                    ['summary', '摘要'], ['changes', '变更'],
                    ['ids', '关联ID'], ['source', '来源'],
                ].map((entry): MenuItem => {
                    const [key, label] = entry as [string, string];
                    return {
                    label: `${this.auditExportColumns.has(key)
                        ? '☑' : '☐'} ${label}（${key}）`,
                    run: () => {
                        const next = new Set(this.auditExportColumns);
                        if (next.has(key)) {
                            if (next.size <= 1) {
                                this.options.onToast?.('warning',
                                    '至少保留一列');
                                return;
                            }
                            next.delete(key);
                        } else {
                            next.add(key);
                        }
                        this.auditExportColumns = next;
                        this._saveAuditExportPrefs();
                        this._showAuditExportMenu(anchor);
                    },
                    };
                }),
            },
            {
                label: this.auditPreviewQuery
                    ? `预览搜索：${this.auditPreviewQuery}`
                    : '预览搜索…',
                title: '按摘要 / 类型 / 变更 / 来源过滤当前预览',
                submenu: [
                    {
                        label: this.auditPreviewQuery
                            ? '修改关键词…' : '输入关键词…',
                        run: () => this._promptAuditPreviewQuery(anchor),
                    },
                    ...(this.auditPreviewQuery ? [{
                        label: '清除预览搜索',
                        run: () => {
                            this.auditPreviewQuery = '';
                            this.auditPreviewPage = 0;
                            this._showAuditExportMenu(anchor);
                        },
                    }] as MenuItem[] : []),
                ],
            },
            { label: '', separator: true },
            {
                label: `范围统计：${rows.length} 条`
                    + (kindBrief ? ` · ${kindBrief}` : ''),
                disabled: true,
            },
            {
                label: `按操作类型统计（${kindEntries.length} 类）`,
                disabled: !rows.length,
                submenu: kindItems,
            },
            {
                label: `导出预览（第 ${page + 1}/${totalPages} 页`
                    + ` · 每页 ${pageSize} 条`
                    + (this.auditPreviewQuery
                        ? ` · 匹配 ${previewSource.length}` : '') + '）',
                disabled: !rows.length,
                submenu: previewItems,
            },
            { label: '', separator: true },
            {
                label: `导出 CSV（${this._auditExportLabel()}）`,
                run: () => this._exportAuditLog('csv'),
            },
            {
                label: `导出 JSON（${this._auditExportLabel()}）`,
                run: () => this._exportAuditLog('json'),
            },
            {
                label: this.auditExportHistory.length
                    ? `最近导出（${this.auditExportHistory.length}）`
                    : '最近导出（暂无）',
                title: '点击任一条按相同范围 / 列 / 格式重新导出',
                submenu: [
                    ...(this.auditExportHistory.length
                        ? this.auditExportHistory.map((entry): MenuItem => {
                            const time = Number(entry.at) > 0
                                ? new Date(Number(entry.at) * 1000)
                                    .toLocaleString('zh-CN', { hour12: false })
                                : '--';
                            const text = `${time} ${entry.format.toUpperCase()}`
                                + ` · ${entry.rows} 条 · ${entry.label}`;
                            const fileInfo = entry.filename
                                ? this.exportFiles.get(entry.filename)
                                : undefined;
                            const fileStatus = !entry.filename ? ''
                                : (fileInfo
                                    ? (fileInfo.exists
                                        ? ` · ${this._formatExportSize(
                                            fileInfo.size)}`
                                        : ' · 文件缺失')
                                    : '');
                            return {
                                label: (text + fileStatus).slice(0, 130),
                                title: '重新导出 / 打开导出文件夹 / 复制路径',
                                submenu: [
                                    ...(fileInfo && fileInfo.exists === false
                                        ? [{
                                            label: '⚠ 文件缺失 · 立即重新导出',
                                            title: '导出文件已被移动 / 删除，按相同范围重新导出',
                                            run: () => this._reExportAuditHistory(
                                                entry),
                                        }] : []),
                                    {
                                        label: '一键重新导出',
                                        title: '沿用该次范围 / 列 / 格式',
                                        run: () => this._reExportAuditHistory(entry),
                                    },
                                    {
                                        label: `路径：~/.minibt/exports/${
                                            entry.filename || '（未知）'}`,
                                        title: '导出文件保存在本地数据目录 exports/ 下',
                                        disabled: true,
                                    },
                                    {
                                        label: !entry.filename
                                            ? '校验：缺少文件名'
                                            : (fileInfo
                                                ? (fileInfo.exists
                                                    ? `校验：文件存在 · ${
                                                        fileInfo.size} 字节`
                                                    : '校验：文件已删除 / 不存在')
                                                : '校验：尚未收到文件状态'),
                                        title: '由后端 exports 补丁回报文件存在性 / 大小',
                                        disabled: true,
                                    },
                                    {
                                        label: '重新打开导出文件夹',
                                        disabled: !entry.filename,
                                        run: () => this._reopenAuditExportFolder(entry),
                                    },
                                    {
                                        label: '复制路径',
                                        disabled: !entry.filename,
                                        run: () => this._copyAuditExportPath(entry),
                                    },
                                ],
                            };
                        })
                        : [{ label: '暂无导出记录', disabled: true } as MenuItem]),
                    { label: '', separator: true },
                    {
                        label: `保留最近导出条数：${this.auditExportHistoryLimit}`,
                        submenu: [5, 10, 20, 30].map((limit): MenuItem => ({
                            label: `${this.auditExportHistoryLimit === limit
                                ? '☑' : '☐'} 最近 ${limit} 条`,
                            run: () => this._setAuditHistoryLimit(limit, anchor),
                        })),
                    },
                    {
                        label: '清空导出历史',
                        disabled: !this.auditExportHistory.length,
                        run: () => this._clearAuditExportHistory(anchor),
                    },
                    ...(() => {
                        const missing = this.auditExportHistory.filter(
                            (entry) => entry.filename
                                && this.exportFiles.get(entry.filename)
                                    ?.exists === false);
                        if (!missing.length) return [] as MenuItem[];
                        return [
                            {
                                label: `重新导出全部缺失文件（${missing.length}）`,
                                title: '按各自范围 / 列 / 格式重新导出缺失文件',
                                run: () => {
                                    for (const entry of missing) {
                                        this._reExportAuditHistory(entry);
                                    }
                                    this.options.onToast?.('info',
                                        `已重新导出 ${missing.length} 个缺失文件`);
                                },
                            },
                            {
                                label: `清理失效导出记录（${missing.length}）`,
                                title: '清理文件已缺失的导出记录（同时同步后端 exports 历史）',
                                run: () => {
                                    const names = new Set(missing.map(
                                        (entry) => entry.filename
                                    ).filter(Boolean) as string[]);
                                    this.auditExportHistory =
                                        this.auditExportHistory.filter(
                                            (entry) => !entry.filename
                                                || !names.has(entry.filename));
                                    this._saveAuditExportPrefs();
                                    this.options.onRemoveMissingExports?.();
                                    this.options.onToast?.('info',
                                        `已清理 ${names.size} 条失效导出记录`);
                                    this._showAuditExportMenu(anchor);
                                },
                            },
                        ] as MenuItem[];
                    })(),
                    { label: '', separator: true },
                    {
                        label: `文件名模板：${this.auditExportTemplate
                            || '默认（desk-audit-{stamp}.{ext}）'}`,
                        title: '可用占位：{date} {time} {stamp} {kind} {scope} {ext}',
                        submenu: [
                            {
                                label: `${this.auditExportTemplate ? '☐' : '☑'}`
                                    + ' 默认（内置）',
                                run: () => this._setAuditExportTemplate(
                                    '', anchor),
                            },
                            ...['desk-audit-{date}-{kind}.{ext}',
                                'audit-{stamp}.{ext}',
                                '{date}-audit-{scope}.{ext}'].map(
                                (tpl): MenuItem => ({
                                    label: `${this.auditExportTemplate === tpl
                                        ? '☑' : '☐'} ${tpl}`,
                                    run: () => this._setAuditExportTemplate(
                                        tpl, anchor),
                                })),
                            {
                                label: '自定义模板…',
                                run: () => this._promptAuditExportTemplate(
                                    anchor),
                            },
                        ],
                    },
                    {
                        label: '导出目录：~/.minibt/exports/',
                        title: '导出文件保存在本地数据目录的 exports/ 下',
                        disabled: true,
                    },
                ],
            },
            { label: '', separator: true },
            {
                label: `${this.auditExportOpenFolder ? '☑' : '☐'} 导出后打开文件夹`,
                title: '导出成功后自动打开导出目录',
                run: () => {
                    this.auditExportOpenFolder =
                        !this.auditExportOpenFolder;
                    writeStorage(AUDIT_OPEN_FOLDER_KEY,
                        this.auditExportOpenFolder ? '1' : '0');
                    this._showAuditExportMenu(anchor);
                },
            },
        ];
        showMenuBelow(anchor, items);
    }

    private _promptAuditRange(anchor: HTMLElement): void {
        const pad = (value: number) => String(value).padStart(2, '0');
        const toText = (ms: number): string => {
            const date = new Date(ms);
            return `${date.getFullYear()}-${pad(date.getMonth() + 1)}`
                + `-${pad(date.getDate())}T${pad(date.getHours())}`
                + `:${pad(date.getMinutes())}`;
        };
        const now = Date.now();
        const overlay = document.createElement('div');
        overlay.style.cssText = 'position:fixed;inset:0;background:rgba(0,0,0,.45);'
            + 'z-index:13000;display:flex;align-items:center;'
            + 'justify-content:center;';
        const box = document.createElement('div');
        box.style.cssText = 'min-width:320px;padding:16px;border-radius:10px;'
            + 'background:var(--desk-panel,#161a20);'
            + 'color:var(--desk-text,#d8d9db);'
            + 'border:1px solid var(--desk-border,#262c36);'
            + 'font-size:12.5px;box-shadow:0 18px 48px rgba(0,0,0,.45);';
        const title = document.createElement('div');
        title.textContent = '导出审计时间范围';
        title.style.cssText = 'font-weight:600;margin-bottom:8px;';
        box.appendChild(title);
        const makeInput = (label: string,
                           value: string): HTMLInputElement => {
            const row = document.createElement('label');
            row.style.cssText = 'display:flex;align-items:center;gap:8px;'
                + 'margin-bottom:8px;';
            const span = document.createElement('span');
            span.textContent = label;
            span.style.cssText = 'width:42px;opacity:.8;';
            const input = document.createElement('input');
            input.type = 'datetime-local';
            input.value = value;
            input.style.cssText = 'flex:1;height:28px;padding:0 6px;'
                + 'border-radius:6px;border:1px solid var(--desk-border,#262c36);'
                + 'background:var(--desk-panel,#161a20);color:inherit;'
                + 'font-size:12px;';
            row.append(span, input);
            box.appendChild(row);
            return input;
        };
        const fromInput = makeInput('开始', toText(
            this.auditExportFrom || now - 3600 * 1000));
        const toInputEl = makeInput('结束', toText(this.auditExportTo || now));
        const actions = document.createElement('div');
        actions.style.cssText = 'display:flex;justify-content:flex-end;gap:8px;'
            + 'margin-top:10px;';
        const cancel = document.createElement('button');
        cancel.type = 'button';
        cancel.className = 'desk-tool';
        cancel.textContent = '取消';
        const ok = document.createElement('button');
        ok.type = 'button';
        ok.className = 'desk-tool primary';
        ok.textContent = '应用';
        const close = (): void => overlay.remove();
        cancel.addEventListener('click', close);
        overlay.addEventListener('click', (event) => {
            if (event.target === overlay) close();
        });
        ok.addEventListener('click', () => {
            const fromMs = new Date(fromInput.value).getTime();
            const toMs = new Date(toInputEl.value).getTime();
            if (!Number.isFinite(fromMs) || !Number.isFinite(toMs)) {
                this.options.onToast?.('warning',
                    '请输入有效的开始 / 结束时间');
                return;
            }
            if (fromMs > toMs) {
                this.options.onToast?.('warning', '开始时间不能晚于结束时间');
                return;
            }
            this.auditExportFrom = fromMs;
            this.auditExportTo = toMs;
            this.auditExportScope = 'custom';
            this._saveAuditExportPrefs();
            close();
            this._showAuditExportMenu(anchor);
        });
        actions.append(cancel, ok);
        box.appendChild(actions);
        overlay.appendChild(box);
        document.body.appendChild(overlay);
    }

    private _auditRowsForCurrentScope(): Array<Record<string, unknown>> {
        return this._auditRowsForScope(this.auditExportScope);
    }

    private _auditRowsForScope(
            scope: typeof this.auditExportScope,
            skipSource = false)
            : Array<Record<string, unknown>> {
        let rows: Array<Record<string, unknown>>;
        if (scope === 'filtered') {
            rows = this.alertLog.filter((item) =>
                this.alertLogFilter === 'audit'
                    ? this._isAuditLogItem(item) : true);
        } else {
            const auditRows = this.alertLog.filter(
                (item) => this._isAuditLogItem(item));
            if (scope === 'week7') {
                const start = new Date();
                start.setHours(0, 0, 0, 0);
                let counted = 0;
                const cursor = new Date(start);
                while (counted < 7) {
                    const day = cursor.getDay();
                    if (day !== 0 && day !== 6) counted += 1;
                    if (counted >= 7) break;
                    cursor.setDate(cursor.getDate() - 1);
                }
                const since = cursor.getTime() / 1000;
                rows = auditRows.filter((item) =>
                    Number(item.at || 0) >= since);
            } else if (scope === 'today' || scope === 'yesterday'
                || scope === 'week') {
                const start = new Date();
                start.setHours(0, 0, 0, 0);
                if (scope === 'yesterday') {
                    start.setDate(start.getDate() - 1);
                    const end = new Date(start);
                    end.setDate(end.getDate() + 1);
                    const from = start.getTime() / 1000;
                    const to = end.getTime() / 1000;
                    rows = auditRows.filter((item) => {
                        const at = Number(item.at || 0);
                        return at >= from && at < to;
                    });
                } else {
                    if (scope === 'week') {
                        const day = (start.getDay() + 6) % 7;
                        start.setDate(start.getDate() - day);
                    }
                    const startSec = start.getTime() / 1000;
                    rows = auditRows.filter((item) =>
                        Number(item.at || 0) >= startSec);
                }
            } else if (scope === '24h') {
                const since = Date.now() / 1000 - 24 * 3600;
                rows = auditRows.filter((item) =>
                    Number(item.at || 0) >= since);
            } else if (scope === '1h') {
                const since = Date.now() / 1000 - 3600;
                rows = auditRows.filter((item) =>
                    Number(item.at || 0) >= since);
            } else if (scope === 'custom') {
                const from = this.auditExportFrom / 1000;
                const to = this.auditExportTo / 1000;
                rows = auditRows.filter((item) => {
                    const at = Number(item.at || 0);
                    return (!from || at >= from) && (!to || at <= to);
                });
            } else {
                rows = auditRows;
            }
        }
        const filtered = rows.filter(
            (item) => this._auditKindFilterMatch(item));
        if (skipSource || !this.auditExportSource) return filtered;
        return filtered.filter((item) =>
            this._auditSourceOf(item) === this.auditExportSource);
    }

    private _exportAuditLog(format: 'csv' | 'json'): void {
        this._loadAuditExportPrefs();
        const rows = this._auditRowsForCurrentScope();
        if (!rows.length) {
            this.options.onToast?.('warning', '所选范围内没有审计记录');
            return;
        }
        if (!this.options.onExportAudit) {
            this.options.onToast?.('warning', '当前页面不支持导出审计记录');
            return;
        }
        const allowed = ['time', 'kind', 'summary', 'changes',
            'ids', 'source'];
        const columns = allowed.filter(
            (col) => this.auditExportColumns.has(col));
        if (!columns.length) {
            this.options.onToast?.('warning', '请至少选择一列');
            return;
        }
        const valueOf = (item: Record<string, unknown>,
                         col: string): unknown => {
            if (col === 'time') {
                const at = Number(item.at || 0);
                return at > 0 ? new Date(at * 1000)
                    .toLocaleString('zh-CN', { hour12: false }) : '';
            }
            if (col === 'kind') return String(item.kind || '');
            if (col === 'summary') {
                return String(item.summary || item.message || '');
            }
            if (col === 'changes') {
                return Array.isArray(item.changes)
                    ? (item.changes as unknown[]).map(String).join('；')
                    : '';
            }
            if (col === 'ids') {
                return Array.isArray(item.ids)
                    ? (item.ids as unknown[]).map(String).join(' ') : '';
            }
            return this._auditSourceOf(item);
        };
        const now = new Date();
        const pad = (value: number) => String(value).padStart(2, '0');
        const dateTag = `${now.getFullYear()}${pad(now.getMonth() + 1)}`
            + `${pad(now.getDate())}`;
        const timeTag = `${pad(now.getHours())}`
            + `${pad(now.getMinutes())}${pad(now.getSeconds())}`;
        const stamp = `${dateTag}-${timeTag}`;
        const esc = (value: unknown): string => {
            const text = String(value ?? '');
            return /[",\n]/.test(text)
                ? `"${text.replace(/"/g, '""')}"` : text;
        };
        const fileName = this._auditFileName(
            format, stamp, dateTag, timeTag);
        if (format === 'json') {
            const payload = rows.map((item) => {
                const out: Record<string, unknown> = {};
                for (const col of columns) out[col] = valueOf(item, col);
                return out;
            });
            this.options.onExportAudit?.(
                fileName, JSON.stringify(payload, null, 2),
                this.auditExportOpenFolder);
        } else {
            const lines = [columns.join(',')];
            for (const item of rows) {
                lines.push(columns.map((col) =>
                    esc(valueOf(item, col))).join(','));
            }
            this.options.onExportAudit?.(
                fileName, lines.join('\n'),
                this.auditExportOpenFolder);
        }
        const entry: AuditHistoryEntry = {
            at: Math.round(Date.now() / 1000),
            format,
            rows: rows.length,
            label: this._auditExportLabel(),
            scope: this.auditExportScope,
            from: this.auditExportFrom,
            to: this.auditExportTo,
            kind: this.auditExportKind,
            source: this.auditExportSource,
            columns: [...this.auditExportColumns],
            openFolder: this.auditExportOpenFolder,
            filename: fileName,
        };
        this.auditExportHistory = [entry,
            ...this.auditExportHistory.filter((item) => !(
                item.format === entry.format && item.label === entry.label
                && item.rows === entry.rows))].slice(
                    0, this.auditExportHistoryLimit);
        this._saveAuditExportPrefs();
        this.options.onToast?.('info',
            `已导出 ${rows.length} 条审计记录（${this._auditExportLabel()}）`);
    }

    private _dataField(label: string): string {
        const text = String(label || '');
        if (text === '时间') return 'time';
        if (['开', '高', '低', '收'].includes(text)) return 'price';
        if (text === '量') return 'volume';
        if (text === '数据' || text === '提示') return 'time';
        return 'indicator';
    }

    private _saveObjectPrefs(): void {
        writeStorage(OBJECT_SECTIONS_KEY,
            JSON.stringify([...this.objectCollapsed]));
        writeStorage(OBJECT_TYPES_KEY, JSON.stringify([...this.objectTypes]));
        writeStorage(DATA_COLUMNS_KEY, JSON.stringify([...this.dataHidden]));
    }

    /** 对象 / 数据页右上角设置：勾选要监测 / 显示的对象类型 ✓ */
    private _openObjectSettingsMenu(anchor: HTMLElement): void {
        const items: MenuItem[] = [{
            label: '显示的对象（取消勾选后不再监测 / 显示）',
            heading: true,
        }];
        for (const [key, label] of OBJECT_TYPE_ITEMS) {
            const on = this.objectTypes.has(key);
            items.push({
                label,
                selected: on,
                trailingIcon: on ? '✓' : '',
                run: () => {
                    if (this.objectTypes.has(key)) this.objectTypes.delete(key);
                    else this.objectTypes.add(key);
                    if (this.objectTypeFilter !== 'all'
                        && !this.objectTypes.has(this.objectTypeFilter)) {
                        this.objectTypeFilter = 'all';
                    }
                    this._saveObjectPrefs();
                    this._renderObjects();
                },
            });
        }
        showMenuBelow(anchor, items);
    }

    private _renderObjects(): void {
        this.panelBody.textContent = '';
        const columns = document.createElement('div');
        columns.className = 'desk-data-columns';
        const label = document.createElement('span');
        label.className = 'desk-data-columns-label';
        label.textContent = '列';
        columns.appendChild(label);
        for (const [key, text] of [['time', '时间'], ['price', '价格'],
                ['volume', '成交量'], ['indicator', '指标']] as Array<
                [string, string]>) {
            const button = document.createElement('button');
            button.type = 'button';
            button.className = 'desk-data-col-btn'
                + (this.dataHidden.has(key) ? '' : ' on');
            button.dataset.field = key;
            button.textContent = text;
            button.title = this.dataHidden.has(key)
                ? `显示${text}列` : `隐藏${text}列`;
            button.addEventListener('click', () => {
                if (this.dataHidden.has(key)) this.dataHidden.delete(key);
                else this.dataHidden.add(key);
                this._saveObjectPrefs();
                this._renderObjects();
            });
            columns.appendChild(button);
        }
        this.panelBody.appendChild(columns);
        const search = document.createElement('input');
        search.type = 'text';
        search.className = 'desk-object-search';
        search.placeholder = '搜索对象（画线 / 指标 / 标记）…';
        search.value = this.objectSearch;
        search.addEventListener('input', () => {
            this.objectSearch = String(search.value || '');
            this._renderObjects();
        });
        this.panelBody.appendChild(search);
        const actionSelect = document.createElement('select');
        actionSelect.className = 'desk-object-action-select';
        actionSelect.title = ct('画线工具：导出 / 导入 / 历史 / 分析 / 设置');
        const placeholder = document.createElement('option');
        placeholder.value = '';
        placeholder.textContent = ct('画线工具…');
        placeholder.disabled = true;
        placeholder.selected = true;
        actionSelect.appendChild(placeholder);
        const actionGroups: Array<{
            label: string;
            items: Array<[string, string, string]>;
        }> = [
            { label: '导出 / 导入', items: [
                ['export_json', '导出画线 JSON', '导出当前格画线 JSON'],
                ['export_csv', '导出画线 CSV', '导出当前格画线 CSV'],
                ['import_json', '导入画线 JSON', '从 JSON 导入画线（覆盖当前格）'],
                ['import_csv', '导入画线 CSV', '从 CSV 导入画线（覆盖当前格）'],
                ['export_bundle', '导出整布局', '导出整布局所有键画线包'],
                ['import_bundle', '导入整布局', '导入整布局画线包（带预览）'],
                ['export_png', '导出图表 PNG', '导出当前图表 PNG'],
                ['export_svg', '导出图表 SVG', '导出当前图表 SVG'],
                ['report_html', '导出报告 HTML', '导出可打印 / 另存 PDF 的画线报告'],
                ['share_report', '导出分享报告 HTML', '导出图表截图 + 指标 + 画线 / 复现信息的静态 HTML'],
            ] },
            { label: '历史与同步', items: [
                ['history', '历史版本', '查看 / 恢复画线历史版本'],
                ['snapshots', '命名快照 / 同步', '命名快照 / 版本树 / 跨设备同步'],
                ['global_browser', '全局画线浏览器', '跨图表 / 跨合约画线浏览器'],
                ['drawing_sync', '同步范围', '多布局 / 跨图表同步范围与方向'],
                ['inspector', '属性面板', '打开画线属性面板（锚点 / 样式 / 可见性）'],
            ] },
            { label: '样式与结构', items: [
                ['style_presets', '样式预设', '多套画线样式 / 主题方案'],
                ['auto_scan', '自动结构', '自动识别趋势 / 通道 / 形态 / BOS'],
                ['snap_settings', '吸附设置', '实体 / 影线 / 指标 / 平行垂直等距'],
                ['image_calibrate', '图片校准', '截图 / 图片坐标校准到时间价格'],
            ] },
            { label: '策略与回放', items: [
                ['replay_verify', '回放验证', '画线逐根回放与历史触碰统计'],
                ['trade_plan', '交易计划', '费用 / 滑点 / 强平 / 分批止盈计划'],
                ['strategy_conditions', '生成策略', '画线条件导出为策略模板'],
                ['strategy_preview', '策略预览', '画线条件策略预览 / 保存 / 回测'],
            ] },
            { label: '调试', items: [
                ['benchmark', '性能压测', '1000+ 画线本地压测'],
            ] },
        ];
        for (const group of actionGroups) {
            const optgroup = document.createElement('optgroup');
            optgroup.label = ct(group.label);
            for (const [action, label, title] of group.items) {
                const option = document.createElement('option');
                option.value = action;
                option.textContent = ct(label);
                option.title = ct(title);
                optgroup.appendChild(option);
            }
            actionSelect.appendChild(optgroup);
        }
        actionSelect.addEventListener('change', () => {
            const action = String(actionSelect.value || '');
            actionSelect.value = '';
            actionSelect.blur();
            if (action) this.options.onObjectAction?.('drawing', action, {});
        });
        this.panelBody.appendChild(actionSelect);
        const enabledType = (key: string): boolean => this.objectTypes.has(key);
        if (this.objectTypeFilter !== 'all'
            && !enabledType(this.objectTypeFilter)) {
            this.objectTypeFilter = 'all';
        }
        const filter = document.createElement('select');
        filter.className = 'desk-object-type-filter';
        const typeItems: Array<[string, string]> = [['all', '全部类型']];
        for (const [key, label] of OBJECT_TYPE_ITEMS) {
            if (enabledType(key)) typeItems.push([key, label]);
        }
        for (const [value, label] of typeItems) {
            const option = document.createElement('option');
            option.value = value;
            option.textContent = label;
            filter.appendChild(option);
        }
        filter.value = this.objectTypeFilter;
        filter.addEventListener('change', () => {
            this.objectTypeFilter = String(filter.value || 'all');
            this._renderObjects();
        });
        this.panelBody.appendChild(filter);
        const rawData = this.options.collectData?.() || [];
        const data = rawData.filter((row) =>
            !this.dataHidden.has(this._dataField(row.label)));
        this._appendObjectSection('数据窗口', data.length
            ? data.map((row) => ({ label: row.label, value: row.value }))
            : [{ label: '提示', value: this.dataHidden.size
                ? '当前列已全部隐藏，点上方「列」重新显示'
                : '移动十字线查看 OHLC / 指标' }],
        'data');
        const objects = this.options.collectObjects?.([...this.objectTypes]) || {};
        const query = this.objectSearch.trim().toLowerCase();
        const filterObjects = (rows: ChromeObjectItem[]) => query
            ? rows.filter((item) => String(item.label || item.id
                || item.source || '').toLowerCase().includes(query))
            : rows;
        const drawings = filterObjects(objects.drawings || []);
        const positionLines = filterObjects(objects.positionLines || []);
        const orderLines = filterObjects(objects.orderLines || []);
        const alertLines = filterObjects(objects.alertLines || []);
        const indicators = filterObjects(objects.indicators || []);
        const markers = filterObjects(objects.markers || []);
        if (enabledType('drawing') && (this.objectTypeFilter === 'all'
                || this.objectTypeFilter === 'drawing')) {
            this._appendDrawingGroups(drawings);
        }
        if (enabledType('position_line') && (this.objectTypeFilter === 'all'
                || this.objectTypeFilter === 'position_line')) {
            this._appendObjectList('持仓线', positionLines, 'position_line');
        }
        if (enabledType('order_line') && (this.objectTypeFilter === 'all'
                || this.objectTypeFilter === 'order_line')) {
            this._appendObjectList('挂单线', orderLines, 'order_line');
        }
        if (enabledType('alert_line') && (this.objectTypeFilter === 'all'
                || this.objectTypeFilter === 'alert_line')) {
            this._appendObjectList('预警线', alertLines, 'alert_line');
        }
        if (enabledType('indicator') && (this.objectTypeFilter === 'all'
                || this.objectTypeFilter === 'indicator')) {
            this._appendObjectList('指标', indicators, 'indicator');
        }
        if (enabledType('marker') && (this.objectTypeFilter === 'all'
                || this.objectTypeFilter === 'marker')) {
            this._appendObjectList('标记', markers, 'marker');
        }
    }

    private _appendObjectSection(title: string, rows: Array<{
        label: string; value: string }>, kind: string): void {
        const section = document.createElement('div');
        section.className = 'desk-object-section';
        const head = document.createElement('div');
        head.className = 'desk-object-head';
        const collapsed = this.objectCollapsed.has(`data:${kind}`);
        head.textContent = `${collapsed ? '▸' : '▾'} ${title}`;
        head.addEventListener('click', () => {
            if (collapsed) this.objectCollapsed.delete(`data:${kind}`);
            else this.objectCollapsed.add(`data:${kind}`);
            this._saveObjectPrefs();
            this._renderObjects();
        });
        section.appendChild(head);
        if (collapsed) {
            this.panelBody.appendChild(section);
            return;
        }
        for (const row of rows) {
            const line = document.createElement('div');
            line.className = 'desk-object-data-row';
            line.dataset.kind = kind;
            const label = document.createElement('span');
            label.textContent = row.label;
            const value = document.createElement('span');
            value.textContent = row.value;
            line.append(label, value);
            section.appendChild(line);
        }
        this.panelBody.appendChild(section);
    }

    private _appendDrawingGroups(items: ChromeObjectItem[]): void {
        if (!items.length) {
            this._appendObjectList('画线', [], 'drawing');
            return;
        }
        const groups: string[] = [];
        for (const item of items) {
            const group = String(item.group || '');
            if (group && !groups.includes(group)) groups.push(group);
        }
        if (!groups.length) {
            this._appendObjectList('画线', items, 'drawing');
            return;
        }
        const ungrouped = items.filter((item) => !item.group);
        const addGroup = document.createElement('button');
        addGroup.type = 'button';
        addGroup.className = 'desk-object-group-add';
        addGroup.textContent = '+ 新建分组';
        addGroup.title = '选中画线后点击创建分组';
        addGroup.addEventListener('click', () => {
            const name = `组 ${new Set(groups).size + 1}`;
            this.options.onObjectAction?.('drawing', 'new_group', {
                group: name,
                item: [...((this as any).selectedDrawings || [])][0] || null,
            });
            this.refreshObjectsIfOpen();
        });
        if ((this as any).selectedDrawings?.size) this.panelBody.appendChild(addGroup);
        for (const group of groups) {
            const rows = items.filter((item) => item.group === group);
            const collapsed = this.groupCollapsed.has(group);
            const section = document.createElement('div');
            section.className = 'desk-object-section desk-object-group';
            const head = document.createElement('div');
            head.className = 'desk-object-group-head';
            head.textContent = `${collapsed ? '▸' : '▾'} ${group} (${rows.length})`;
            const colorInput = document.createElement('input');
            colorInput.type = 'color';
            colorInput.className = 'desk-object-group-color';
            colorInput.title = '分组颜色';
            colorInput.value = /^#[0-9a-f]{6}$/i.test(
                String(rows[0]?.stats?.groupColor
                    || (rows[0] as any)?.groupColor || ''))
                ? String((rows[0] as any).groupColor) : '#7fb0ff';
            colorInput.addEventListener('click', (ev) => ev.stopPropagation());
            colorInput.addEventListener('input', () => {
                this.options.onObjectAction?.('drawing', 'group_color', {
                    group, color: colorInput.value,
                });
                this.refreshObjectsIfOpen();
            });
            const renameBtn = document.createElement('button');
            renameBtn.type = 'button';
            renameBtn.className = 'desk-object-group-rename';
            renameBtn.textContent = '✎';
            renameBtn.title = '重命名分组';
            renameBtn.addEventListener('click', (ev) => {
                ev.stopPropagation();
                const input = document.createElement('input');
                input.type = 'text';
                input.className = 'desk-object-rename-input';
                input.value = group;
                head.textContent = '';
                head.append(input);
                const finish = (ok: boolean) => {
                    const next = String(input.value || '').trim();
                    if (ok && next && next !== group) {
                        this.options.onObjectAction?.('drawing', 'rename_group', {
                            group, newGroup: next,
                        });
                    }
                    this.refreshObjectsIfOpen();
                };
                input.addEventListener('keydown', (ev2: any) => {
                    if (ev2.key === 'Enter') finish(true);
                    else if (ev2.key === 'Escape') finish(false);
                });
                input.addEventListener('blur', () => finish(true));
            });
            head.append(colorInput, renameBtn);
            head.addEventListener('click', () => {
                if (this.groupCollapsed.has(group)) {
                    this.groupCollapsed.delete(group);
                } else this.groupCollapsed.add(group);
                try {
                    window.localStorage?.setItem(
                        'minibt.desk.chart.groupCollapsed',
                        JSON.stringify([...this.groupCollapsed]));
                } catch { /* ignore */ }
                this._renderObjects();
            });
            head.addEventListener('dragover', (event: any) => {
                if (this.dragDrawing) event.preventDefault?.();
            });
            head.addEventListener('drop', (event: any) => {
                event.preventDefault?.();
                if (!this.dragDrawing) return;
                this.options.onObjectAction?.('drawing', 'move_group', {
                    ...this.dragDrawing, group,
                });
                this.dragDrawing = null;
                this.refreshObjectsIfOpen();
            });
            section.appendChild(head);
            if (!collapsed) {
                for (const item of rows) {
                    section.appendChild(this._buildObjectRow('drawing', item));
                }
            }
            this.panelBody.appendChild(section);
        }
        if (ungrouped.length) {
            this._appendObjectList('画线', ungrouped, 'drawing');
        }
    }

    private _buildObjectRow(kind: string,
                            item: ChromeObjectItem): HTMLDivElement {
        const row = document.createElement('div');
        row.className = 'desk-object-row';
        row.draggable = kind === 'drawing';
        if (kind === 'drawing') {
            row.addEventListener('dragstart', (event: any) => {
                this.dragDrawing = item;
                try { event.dataTransfer?.setData('text/plain', 'drawing'); }
                catch { /* ignore */ }
            });
            row.addEventListener('dragover', (event: any) => {
                if (this.dragDrawing) event.preventDefault?.();
            });
            row.addEventListener('drop', (event: any) => {
                event.preventDefault?.();
                if (!this.dragDrawing) return;
                this.options.onObjectAction?.(kind, 'reorder', {
                    ...this.dragDrawing, targetIndex: item.index,
                });
                this.dragDrawing = null;
                this.refreshObjectsIfOpen();
            });
        }
        const label = document.createElement('span');
        label.className = 'desk-object-label';
        const cell = Number(item.cell || 0) + 1;
        label.textContent = `${itemsPrefix(item)}`
            + String(item.label || item.id || item.source || '');
        if (kind === 'drawing' || kind === 'marker') {
            label.title = kind === 'marker'
                ? '点击选中并定位标记' : '点击定位并选中';
            label.addEventListener('click', () => {
                this.options.onObjectAction?.(kind, 'focus', item);
                this.refreshObjectsIfOpen();
            });
        }
        const actions = document.createElement('span');
        actions.className = 'desk-object-actions';
        const isLine = kind === 'position_line' || kind === 'order_line'
            || kind === 'alert_line';
        if (isLine) {
            // ★ 和图内标签右侧的「⋯」同一套操作（删除 / 修改挂单 / 平仓…）✓
            const more = document.createElement('button');
            more.type = 'button';
            more.className = 'desk-object-btn desk-object-more';
            more.textContent = '⋯';
            more.title = '操作';
            more.addEventListener('click', (event) => {
                event.preventDefault();
                event.stopPropagation();
                const items = (item.actions || []).map((entry) => ({
                    label: String(entry.label || entry.action || ''),
                    separator: !!entry.separator,
                    run: () => {
                        this.options.onObjectAction?.(
                            kind, String(entry.action || ''), item);
                        this.refreshObjectsIfOpen();
                    },
                }));
                if (items.length) showMenuBelow(more, items);
            });
            actions.appendChild(more);
        }
        if (!isLine && item.alertCount) {
            const badge = document.createElement('span');
            badge.className = 'desk-object-alert-count';
            badge.textContent = `🔔${item.alertCount}`;
            actions.appendChild(badge);
        }
        if (item.stats && item.stats.summary) {
            const stats = document.createElement('span');
            stats.className = 'desk-object-stats';
            stats.textContent = String(item.stats.summary);
            stats.title = String(item.stats.summary);
            actions.appendChild(stats);
        }
        if (kind === 'indicator' || kind === 'drawing') {
            const eye = document.createElement('button');
            eye.type = 'button';
            eye.className = 'desk-object-btn desk-object-eye';
            eye.textContent = item.visible === false ? '显示' : '隐藏';
            eye.title = item.visible === false
                ? `显示该${kind === 'drawing' ? '画线' : '指标'}`
                : `隐藏该${kind === 'drawing' ? '画线' : '指标'}`;
            eye.addEventListener('click', () => {
                this.options.onObjectAction?.(kind,
                    item.visible === false ? 'show' : 'hide', item);
                this.refreshObjectsIfOpen();
            });
            actions.appendChild(eye);
        }
        if (!isLine && kind === 'drawing') {
            const rename = document.createElement('button');
            rename.type = 'button';
            rename.className = 'desk-object-btn desk-object-rename';
            rename.textContent = '✎';
            rename.title = '重命名';
            rename.addEventListener('click', () => {
                const input = document.createElement('input');
                input.type = 'text';
                input.className = 'desk-object-rename-input';
                input.value = String(item.label || '');
                label.replaceWith(input);
                input.focus?.();
                input.select?.();
                const finish = (commit: boolean) => {
                    const value = String(input.value || '').trim();
                    input.replaceWith(label);
                    if (commit && value && value !== String(
                            item.label || '')) {
                        this.options.onObjectAction?.(kind, 'rename', {
                            ...item, newLabel: value,
                        });
                    }
                    this.refreshObjectsIfOpen();
                };
                input.addEventListener('keydown', (ev: any) => {
                    if (ev.key === 'Enter') { ev.preventDefault(); finish(true); }
                    else if (ev.key === 'Escape') finish(false);
                });
                input.addEventListener('blur', () => finish(true));
                void cell;
            });
            actions.appendChild(rename);
        }
        if (!isLine) {
            const del = document.createElement('button');
            del.type = 'button';
            del.className = 'desk-object-btn danger';
            del.textContent = '×';
            del.title = '删除';
            del.addEventListener('click', () => {
                this.options.onObjectAction?.(kind, 'delete', item);
                this.refreshObjectsIfOpen();
            });
            actions.appendChild(del);
        }
        row.append(label, actions);
        return row;
    }

    private _appendObjectList(title: string, items: ChromeObjectItem[],
                              kind: string): void {
        const section = document.createElement('div');
        section.className = 'desk-object-section';
        const head = document.createElement('div');
        head.className = 'desk-object-head';
        const collapsed = this.objectCollapsed.has(`objects:${kind}`);
        head.textContent = `${collapsed ? '▸' : '▾'} ${title} (${items.length})`;
        head.addEventListener('click', () => {
            if (collapsed) this.objectCollapsed.delete(`objects:${kind}`);
            else this.objectCollapsed.add(`objects:${kind}`);
            this._saveObjectPrefs();
            this._renderObjects();
        });
        section.appendChild(head);
        if (collapsed) {
            this.panelBody.appendChild(section);
            return;
        }
        if (!items.length) {
            const empty = document.createElement('div');
            empty.className = 'desk-object-empty';
            empty.textContent = '（无）';
            section.appendChild(empty);
            this.panelBody.appendChild(section);
            return;
        }
        for (const item of items) {
            section.appendChild(this._buildObjectRow(kind, item));
        }
        this.panelBody.appendChild(section);
    }

    private _infoData(): {
        symbol: string; name: string; exchange: string; kind: string;
        last: number | null; chg: number | null; pct: number | null;
        decimals: number;
    } {
        const quote = this.rows.get(this.currentSymbol) || {};
        const info = this.currentInfo || {};
        const symbol = this.currentSymbol;
        const parts = splitSymbol(symbol);
        const last = numberValue(info.last) ?? numberValue(quote.last);
        const chg = numberValue(info.chg) ?? numberValue(quote.chg);
        const pct = numberValue(info.chg_pct) ?? numberValue(quote.chg_pct);
        const decimals = Number(quote.decimals ?? 2);
        return {
            symbol,
            name: String(this.currentName || quote.name || ''),
            exchange: parts.exchange,
            kind: /^(SSE|SZSE|SH|SZ|HK|US|BSE)\./i.test(symbol)
                ? '股票' : (parts.exchange ? '合约' : '本地数据'),
            last,
            chg,
            pct,
            decimals,
        };
    }

    private _renderInfo(): void {
        if (this.activePanel !== 'watchlist') return;
        const data = this._infoData();
        // ★ 内容没变就不重建（行情 2Hz → 这张卡也每拍重建 ✗ 用户 2026-12-26）
        const sig = JSON.stringify({
            data, quality: this.dataQuality || null,
            account: this.accountSummary || null,
        });
        if (sig === this.infoSig && this.infoCard.firstChild) return;
        this.infoSig = sig;
        this.infoCard.textContent = '';
        if (!data.symbol) {
            const empty = document.createElement('div');
            empty.className = 'desk-side-info-empty';
            empty.textContent = ct('选择品种查看详情');
            this.infoCard.appendChild(empty);
            return;
        }
        const parts = splitSymbol(data.symbol);
        const name = document.createElement('div');
        name.className = 'desk-side-info-symbol';
        name.textContent = parts.code || data.symbol;
        const full = document.createElement('div');
        full.className = 'desk-side-info-name';
        full.textContent = data.name || data.symbol;
        const priceRow = document.createElement('div');
        priceRow.className = 'desk-side-info-price-row';
        const price = document.createElement('span');
        price.className = 'desk-side-info-price';
        price.textContent = formatNumber(data.last, data.decimals);
        const change = document.createElement('span');
        change.className = 'desk-side-info-change '
            + changeClass(data.pct ?? data.chg);
        change.textContent = [
            formatChg(data.chg, data.decimals),
            formatPct(data.pct),
        ].filter(Boolean).join('  ');
        priceRow.append(price, change);
        const meta = document.createElement('div');
        meta.className = 'desk-side-info-meta';
        meta.textContent = [data.exchange, ct(data.kind)]
            .filter(Boolean).join(' · ');
        this.infoCard.append(name, full, priceRow, meta);
        const dq = this.dataQuality;
        if (dq && dq.label) {
            const quality = document.createElement('div');
            const kind = String(dq.kind || 'unknown');
            quality.className = `desk-side-info-quality kind-${kind}`
                + (dq.complete === false ? ' incomplete' : '');
            const head = document.createElement('span');
            head.className = 'desk-side-info-quality-label';
            head.textContent = ctf('数据质量：{v1}', {
                v1: ct(String(dq.label)),
            });
            const detail = document.createElement('span');
            detail.className = 'desk-side-info-quality-detail';
            const pieces: string[] = [];
            if (dq.source_label) pieces.push(localizeSourceLabel(dq.source_label));
            if (Number(dq.bars)) {
                pieces.push(ctf('{v1} 根', { v1: Number(dq.bars) }));
            }
            if (dq.last_bar_time) {
                pieces.push(ctf('末根 {v1}', { v1: String(dq.last_bar_time) }));
            }
            if (Number(dq.gap_count)) {
                pieces.push(ctf('缺口 {v1}', { v1: Number(dq.gap_count) }));
            }
            if (dq.synthetic) pieces.push(ct('非真实行情'));
            detail.textContent = pieces.join(' · ');
            const titleParts = [localizeQualityNote(dq.note),
                dq.source_label ? ctf('数据源：{v1}', {
                    v1: localizeSourceLabel(dq.source_label) }) : '',
                dq.first_bar_time ? ctf('起始：{v1}', {
                    v1: String(dq.first_bar_time) }) : '',
                dq.last_bar_time ? ctf('最后更新：{v1}', {
                    v1: String(dq.last_bar_time) }) : '',
                Number(dq.gap_count)
                    ? ctf('时间缺口：{v1} 处', { v1: Number(dq.gap_count) })
                        + (Number(dq.missing_bars)
                            ? ctf('（缺 {v1} 根）', {
                                v1: Number(dq.missing_bars) }) : '')
                    : '',
            ].filter(Boolean);
            quality.title = titleParts.join('\n');
            quality.append(head, detail);
            quality.addEventListener('click', (event) => event.stopPropagation());
            this.infoCard.appendChild(quality);
        }
        const account = this.accountSummary;
        if (account && (!account.symbol || account.symbol === data.symbol)) {
            const row = document.createElement('div');
            row.className = 'desk-side-account';
            row.title = ct('点击查看交易账户持仓 / 委托');
            row.textContent = ctf(
                '账户：{v1} · 多 {v2} / 空 {v3} · 委托 {v4}', {
                    v1: ct(account.label || '当前'),
                    v2: account.long,
                    v3: account.short,
                    v4: account.orders,
                });
            row.addEventListener('click', (event) => {
                event.stopPropagation();
                this.options.onOpenAccount?.();
            });
            this.infoCard.appendChild(row);
        }
    }

    destroy(): void {
        try { this.sidePi?.destroy(); } catch { /* ignore */ }
        this.sidePi = null;
        if (this.refreshTimer !== undefined) {
            window.clearInterval(this.refreshTimer);
            this.refreshTimer = undefined;
        }
        if (this.collapsedSaveTimer !== undefined) {
            window.clearTimeout(this.collapsedSaveTimer);
            this.collapsedSaveTimer = undefined;
        }
        if (this.sourceCountdownTimer !== undefined) {
            window.clearTimeout(this.sourceCountdownTimer);
            this.sourceCountdownTimer = undefined;
        }
        try {
            window.removeEventListener(WATCH_EVENT, this.watchListener);
            window.removeEventListener('resize', this.resizeListener);
            window.removeEventListener('keydown', this.alertLogKeyListener);
        } catch {
            /* ignore */
        }
        try { this.resizeObserver?.disconnect(); } catch { /* ignore */ }
        this.resizeObserver = null;
    }
}
