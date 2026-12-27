/**
 * QuotePage — the initial page of the desk (mirrors miniqt 行情报价).
 *
 * Layout (top → bottom), exactly like the screenshot:
 *
 *   1. search row       商品代码、名称  +  「N 行」
 *   2. market chips     期货 / 股票 / 加密货币（新增；`''` = 全部，兼容旧行为）
 *   3. type chips       期货 / 主连 / 指数 / 期权 / 股票 / 主力（随市场变）
 *   4. exchange chips   中金所 / 上期所 / 币安 …（随类型变）
 *   5. data grid        Lib.DataGrid (virtualised, sortable, sparkline cells)
 *   6. ticker tape      Lib.TickerTape (click → open chart)
 *
 * P0 ships the structure + empty grid; P1 fills rows from the backend.
 */
import { DataGrid, type DataGridColumn, type RowData } from '../panels/data-grid';
import type { Heatmap, HeatGroup } from '../panels/heatmap';
import { createLazyQuoteHeatmap } from './quote-heatmap-loader';
import { showExportHistory, type ExportRow } from './export-history';
import { menuOpen, showMenu, showMenuBelow, type MenuItem } from './menu';
import { gridPalette, tickerPalette, type DeskTheme } from './theme';
import { Ticker } from '../panels/ticker';
import {
    DND_MARKET_LABELS, DND_MODE_LABELS, marketTradingActive,
} from './notify-dnd';
import { getAppLanguage } from './app-language';
// ★ 英文词典已拆到懒加载包 `desk-quote-en.js`（注册在 quote-page-en-bundle）
import { quotePageT } from './i18n/quote-page-dict';

const NOTIFY_HISTORY_KEY = 'minibt.desk.notifyHistory';
const NOTIFY_DAILY_KEY = 'minibt.desk.notifyDaily';
const NOTIFY_TREND_KEY = 'minibt.desk.notifyTrend';
const NOTIFY_THROTTLE_MS = 60_000;
const CONFLICT_PRESET_MERGE_KEY = 'minibt.desk.conflictPresetMerge';
const CONFLICT_PRESET_MERGE_BY_SOURCE_KEY =
    'minibt.desk.conflictPresetMergeBySource';
type ConflictMergeMode = 'overwrite' | 'skip' | 'rename';
type ConflictPresetAction = 'add' | 'overwrite' | 'rename' | 'skip';
const CONFLICT_PRESET_TEMPLATES: Array<{ name: string; rules: Array<{
    keyword: string; choice: 'overwrite' | 'keep' }> }> = [
    {
        name: '银行保留、其余覆盖',
        rules: [
            { keyword: '银行', choice: 'keep' },
            { keyword: '*', choice: 'overwrite' },
        ],
    },
    {
        name: 'ETF/指数保留、其余覆盖',
        rules: [
            { keyword: 'ETF', choice: 'keep' },
            { keyword: '指数', choice: 'keep' },
            { keyword: '*', choice: 'overwrite' },
        ],
    },
];

function loadConflictPresetMerge(): 'overwrite' | 'skip' | 'rename' {
    try {
        if (typeof localStorage === 'undefined') return 'overwrite';
        const raw = localStorage.getItem(CONFLICT_PRESET_MERGE_KEY);
        return raw === 'skip' || raw === 'rename' ? raw : 'overwrite';
    } catch {
        return 'overwrite';
    }
}

function loadConflictPresetMergeBySource(): Record<string, ConflictMergeMode> {
    try {
        if (typeof localStorage === 'undefined') return {};
        const raw = localStorage.getItem(CONFLICT_PRESET_MERGE_BY_SOURCE_KEY);
        if (!raw) return {};
        const data = JSON.parse(raw) as Record<string, unknown>;
        const out: Record<string, ConflictMergeMode> = {};
        if (!data || typeof data !== 'object') return out;
        for (const [key, value] of Object.entries(data)) {
            if (value === 'overwrite' || value === 'skip' || value === 'rename') {
                out[key] = value;
            }
        }
        return out;
    } catch {
        return {};
    }
}

function saveConflictPresetMergeBySource(
        map: Record<string, ConflictMergeMode>): void {
    try {
        if (typeof localStorage === 'undefined') return;
        localStorage.setItem(CONFLICT_PRESET_MERGE_BY_SOURCE_KEY,
            JSON.stringify(map));
    } catch { /* ignore */ }
}

/** 导入文件名 → 来源记忆键（去掉路径 / 扩展名 / 时间戳） ✓ */
function conflictSourceKey(fileName: string): string {
    return String(fileName || '').trim()
        .replace(/^.*[\\/]/, '')
        .replace(/\.json$/i, '')
        .replace(/-\d{8}-\d{6}$/, '')
        .slice(0, 60).toLowerCase();
}
const NOTIFY_DND_START_OPTIONS = ['20:00', '21:00', '22:00', '23:00'];
const NOTIFY_DND_END_OPTIONS = ['06:00', '07:00', '08:00', '09:00'];
const CONFLICT_MERGE_LABELS: Record<string, string> = {
    overwrite: '同名覆盖', skip: '同名跳过', rename: '同名重命名',
};

function notifyDateStamp(now = Date.now()): string {
    const date = new Date(now);
    const pad = (value: number) => String(value).padStart(2, '0');
    return `${date.getFullYear()}-${pad(date.getMonth() + 1)}`
        + `-${pad(date.getDate())}`;
}

function loadNotifyDaily(): { date: string; sent: number; merged: number } {
    try {
        if (typeof localStorage === 'undefined') {
            return { date: '', sent: 0, merged: 0 };
        }
        const raw = localStorage.getItem(NOTIFY_DAILY_KEY);
        if (!raw) return { date: '', sent: 0, merged: 0 };
        const data = JSON.parse(raw) as Record<string, unknown>;
        return {
            date: String(data.date || ''),
            sent: Math.max(0, Number(data.sent) || 0),
            merged: Math.max(0, Number(data.merged) || 0),
        };
    } catch {
        return { date: '', sent: 0, merged: 0 };
    }
}

function loadNotifyTrend(): Array<{ date: string; sent: number;
    merged: number }> {
    try {
        if (typeof localStorage === 'undefined') return [];
        const raw = localStorage.getItem(NOTIFY_TREND_KEY);
        if (!raw) return [];
        const list = JSON.parse(raw);
        if (!Array.isArray(list)) return [];
        return list.filter((item) => item && typeof item === 'object')
            .map((item) => ({
                date: String(item.date || ''),
                sent: Math.max(0, Number(item.sent) || 0),
                merged: Math.max(0, Number(item.merged) || 0),
            }))
            .filter((item) => item.date)
            .slice(-7);
    } catch {
        return [];
    }
}

function loadNotifyHistory(): Array<{ at: number; title: string;
    body: string }> {
    try {
        if (typeof localStorage === 'undefined') return [];
        const raw = localStorage.getItem(NOTIFY_HISTORY_KEY);
        if (!raw) return [];
        const list = JSON.parse(raw);
        if (!Array.isArray(list)) return [];
        return list.filter((item) => item && typeof item === 'object')
            .map((item) => ({
                at: Number(item.at) || 0,
                title: String(item.title || '').slice(0, 80),
                body: String(item.body || '').slice(0, 140),
            }))
            .filter((item) => item.at > 0)
            .slice(-12);
    } catch {
        return [];
    }
}

export interface ChipItem {
    /** machine key sent to the backend (`FUT`, `SHFE`, …) */
    key: string;
    /** display text (`期货`, `上期所`, …) */
    label: string;
}

export interface QuotePageOptions {
    /** called when the user clicks a row (preview bubble) */
    onRowClick?: (key: string, row: RowData, at: { x: number; y: number }) => void;
    /** called on double click → open a chart tab */
    onRowDoubleClick?: (key: string, row: RowData) => void;
    /** called on right click → period menu */
    onRowContext?: (key: string, row: RowData, event: MouseEvent) => void;
    /** called when the type/exchange/search filter changes */
    onFilterChange?: (filter: QuoteFilter) => void;
    /** called when the visible row set changes (incremental updates) */
    onVisibleChange?: (keys: string[]) => void;
    /** 「刷新」按钮 → 后端 reload_contracts（绕过缓存 ✓） */
    onRefresh?: () => void;
    /** 「导出」按钮没数据时的提示 ✓ */
    onExportEmpty?: () => void;
    /** CSV 导出交给宿主（Qt 里落盘到 `~/.minibt/exports/` ✓） */
    onExportCsv?: (filename: string, text: string) => boolean | void;
    /** 「导出历史」按钮 → 让后端推 `exports` 补丁 ✓ */
    onExportHistory?: () => void;
    /** 打开某个导出文件 / 它的文件夹 ✓ */
    onOpenExport?: (path: string, folder?: boolean) => void;
    /** 删除一条导出记录 / 清空历史 ✓ */
    onExportRemove?: (path: string) => void;
    onExportRemoveMissing?: () => void;
    onExportClear?: () => void;
    /** 搜索框 → **全市场**搜索（本地没命中时用 ✓） */
    onGlobalSearch?: (text: string) => void;
    /** 「高级筛选」→ 打开独立筛选页并带入当前范围 ✓ */
    onOpenScreener?: (filter: QuoteFilter) => void;
    /** 播放条开关（只显示有报价的合约 ✓） */
    onTickerSetting?: (key: string, value: unknown) => void;
    /** 开关变了 → 让后端重推一次播放条 ✓ */
    onTickerRefresh?: () => void;
    /** 点「其他市场」条目 → 打开该合约的看盘页 ✓ */
    onOpenSymbol?: (symbol: string, name?: string) => void;
    /** ★ 收藏（末列的星标；只影响「收藏」这一类 ✓） */
    favorites?: string[];
    /** 返回**最新**收藏列表（前端据此重画 ★/☆ ✓） */
    onToggleFavorite?: (symbol: string) => string[] | void;
    /** 表格 / 热力图切换、热力图指标与分组变化 ✓ */
    onHeatmapChange?: (payload: Record<string, unknown>) => void;
    /** 热力图 PNG 保存（复用后端 screenshot 落盘 ✓） */
    onScreenshot?: (dataUrl: string, name: string) => void;
    /** 热力图摘要发给 PI 助手 ✓ */
    onSendToPi?: (text: string) => void;
    /** 热力图状态持久化（分组/范围/配色/下钻 ✓） */
    onHeatmapStateChange?: (state: Record<string, unknown>) => void;
    /** 热力图视图模板持久化（筛选条件 + 分组/配色/区间 ✓） */
    onHeatmapViewsChange?: (views: Array<Record<string, unknown>>) => void;
    /** 热力图相关偏好设置（快照上限等 ✓） */
    onHeatmapSettingChange?: (key: string, value: unknown) => void;
    /** 在图表侧栏「触发记录」中定位某条审计记录（activate = 切到该图表页） ✓ */
    onFocusAuditLog?: (record: Record<string, unknown>,
        activate?: boolean) => void;
    /** 刷新行情源健康状态（源状态菜单打开期间定时拉取 ✓；probe = 立即探测） */
    onHeatmapSourcesRefresh?: (market: string, probe?: boolean) => void;
    /** 热力图操作审计（规则编辑 / 模板应用 / 快照清理等 ✓） */
    onHeatmapAudit?: (payload: Record<string, unknown>) => void;
    /** 规则命中数回写后同步告警中心 / 图表侧栏的审计日志 ✓ */
    onAlertLogUpdate?: (log: Array<Record<string, unknown>>) => void;
    /** 热力图右键菜单加价格预警 ✓ */
    onAddAlert?: (symbol: string, payload: Record<string, unknown>) => void;
    /** 多选批量操作 ✓ */
    batchGroups?: () => Array<{ id: string; label: string }>;
    onBatchFavorite?: (symbols: string[]) => void;
    onBatchUnfavorite?: (symbols: string[]) => void;
    onBatchAddGroup?: (groupId: string, symbols: string[]) => void;
    onBatchRemoveGroup?: (groupId: string, symbols: string[]) => void;
    onRerunScreener?: (spec: Record<string, unknown>) => void;
    onToast?: (level: string, text: string) => void;
}

interface HeatmapImportPreview {
    incoming: Array<Record<string, any>>;
    skipped: number;
    record: Record<string, any> | null;
    conflicts: Array<Record<string, any>>;
    conflictChoices: Record<string, 'global' | 'overwrite' | 'keep'>;
    templateCount: number;
    duplicateTemplates: number;
    strategy: '' | 'overwrite' | 'keep' | 'rules';
    rulesCount: number;
    importViews: boolean;
    importTemplates: boolean;
    restoreStrategy: boolean;
}

export interface QuoteFilter {
    /** 市场（`futures` / `stocks` / `crypto`；`''` = 旧的全量混排 ✓） */
    market?: string;
    type: string;
    exchange: string;
    text: string;
    /** 从热力图分组 / 筛选结果回填的代码集合 ✓ */
    symbols?: string[];
}

/**
 * 价格列的小数位：跟**合约**的 `decimals`（后端由 `price_tick` 推）走 ✓
 *
 * 没拿到（首屏用缓存清单时）才退回 3 位 —— 之前是**全部硬编码 3 位**，
 * 螺纹 / 铁矿这种 `price_tick = 1` 的品种会显示 `3600.000` ✗
 */
function rowDecimals(fallback = 3) {
    return (row: RowData): number | undefined => {
        const value = Number((row as unknown as { decimals?: number }).decimals);
        return Number.isFinite(value) ? value : fallback;
    };
}

/** CSV 最后多带的一列：「小数位」（该合约的 `decimals` ✓） */
export const CSV_DECIMALS_COLUMN: DataGridColumn = {
    key: 'decimals', title: '小数位', type: 'number', decimals: 0,
};

/** 最右一列：★ 收藏（点击切换，只针对「收藏」分组 ✓） */
export const FAVORITE_COLUMN: DataGridColumn = {
    key: 'favorite', title: '自选', width: 0.55, align: 'center',
    type: 'action',
    action: {
        text: () => '☆',           // 真实状态由 `setFavorites` 覆盖 ✓
        title: (row) => `收藏 ${String(row.symbol ?? '')}`,
        run: () => undefined,
    },
};

/**
 * 行级「延迟」徽标：后端给延迟行情打了 `delay`（如 `PT30M`）→ 代码后显示「延迟」✓
 *
 * 例：全球市场（Yahoo）延迟 15~30 分钟；天勤 / 富途 / 加密实时 → 无徽标。
 */
export function quoteDelayBadge(row: RowData): string {
    const delay = String((row as unknown as { delay?: string }).delay || '');
    return delay ? '延迟' : '';
}

/** 徽标悬浮说明：`delay` 是什么就写什么（`PT30M` → 延迟 30 分钟）✓ */
export function quoteDelayTitle(row: RowData): string {
    const delay = String((row as unknown as { delay?: string }).delay || '');
    if (!delay) return '';
    const source = String((row as unknown as { source?: string }).source || '');
    const label = source ? `${source} · ` : '';
    return `${label}延迟行情（${delay}）—— 不是实时数据`;
}

/** Column set copied 1:1 from miniqt (`_COLUMNS`, market_quote_preview.py:99). */
export const QUOTE_COLUMNS: DataGridColumn[] = [
    { key: 'symbol', title: '代码', width: 1.7, type: 'text',
      badge: quoteDelayBadge, badgeTitle: quoteDelayTitle },
    { key: 'name', title: '名称', width: 1.3, type: 'text' },
    { key: 'last', title: '最新价', type: 'number', decimals: 3, trim: true,
      decimalsOf: rowDecimals() },
    { key: 'bid_price1', title: '买一价', type: 'number', decimals: 3,
      trim: true, decimalsOf: rowDecimals() },
    { key: 'bid_volume1', title: '买一量', type: 'number', decimals: 0 },
    { key: 'ask_price1', title: '卖一价', type: 'number', decimals: 3,
      trim: true, decimalsOf: rowDecimals() },
    { key: 'ask_volume1', title: '卖一量', type: 'number', decimals: 0 },
    { key: 'upper_limit', title: '涨停价', type: 'number', decimals: 3,
      trim: true, decimalsOf: rowDecimals() },
    { key: 'lower_limit', title: '跌停价', type: 'number', decimals: 3,
      trim: true, decimalsOf: rowDecimals() },
    { key: 'chg', title: '涨跌', type: 'change', decimals: 3,
      decimalsOf: rowDecimals(), colorBy: 'sign' },
    { key: 'chg_pct', title: '涨跌幅', type: 'percent', decimals: 2,
      colorBy: 'sign' },
    { key: 'volume', title: '成交量', type: 'number', decimals: 0,
      compact: true },
    { key: 'open', title: '今开盘', type: 'number', decimals: 3, trim: true,
      decimalsOf: rowDecimals() },
    { key: 'high', title: '最高价', type: 'number', decimals: 3, trim: true,
      decimalsOf: rowDecimals() },
    { key: 'low', title: '最低价', type: 'number', decimals: 3, trim: true,
      decimalsOf: rowDecimals() },
    { key: 'pre_close', title: '昨收盘', type: 'number', decimals: 3,
      trim: true, decimalsOf: rowDecimals() },
    { key: 'pre_settlement', title: '昨结算', type: 'number', decimals: 3,
      trim: true, decimalsOf: rowDecimals() },
    { key: 'quote_time', title: '行情更新时间', width: 1.5, type: 'text' },
    { key: 'price_tick', title: '最小价位', type: 'number', decimals: 3,
      trim: true },
    { key: 'spark', title: '走势', width: 1.4, type: 'spark' },
    FAVORITE_COLUMN,
];

/** Option contracts insert 行权价 / 到期日 after 名称 (miniqt `_OPTION_COLUMNS`). */
export const OPTION_COLUMNS: DataGridColumn[] = [
    ...QUOTE_COLUMNS.slice(0, 2),
    { key: 'strike', title: '行权价', width: 1.0, type: 'number', decimals: 3, trim: true },
    { key: 'expiry', title: '到期日', width: 1.1, type: 'text' },
    ...QUOTE_COLUMNS.slice(2),
];

export class QuotePage {
    /** 顶栏「全局搜索」→ 打开报价页并聚焦搜索框 ✓ */
    focusSearch(): void {
        this.search.focus();
        this.search.select();
    }

    public readonly element: HTMLDivElement;

    private readonly search: HTMLInputElement;
    private readonly count: HTMLSpanElement;
    private readonly categoryRow: HTMLDivElement;
    private readonly typeRow: HTMLDivElement;
    private readonly exchangeRow: HTMLDivElement;
    private readonly gridHost: HTMLDivElement;
    private readonly heatmapHost: HTMLDivElement;
    private readonly heatmapRow: HTMLDivElement;
    private readonly heatmapStatus: HTMLSpanElement;
    private heatmapRuleChip: HTMLButtonElement | null = null;
    private heatmapRuleHighlightChip: HTMLButtonElement | null = null;
    private heatmapTemplateUndoButton: HTMLButtonElement | null = null;
    private heatmapTemplateUndoLimit = 5;
    private heatmapTemplateUndoStack: Array<{
        templateId: string;
        name: string;
        appliedTemplate: string;
        limit_mb: number;
        policy: Record<string, { keep_minutes: number; max_mb: number }>;
        context: Record<string, string>;
    }> = [];
    private heatmapSourceBadge: HTMLSpanElement | null = null;
    private heatmapNotifyButton: HTMLButtonElement | null = null;
    private heatmapProbePending = 0;
    private heatmapProbeNotify = true;
    private heatmapProbeNotifyMode: 'off' | 'fail' | 'all' = 'fail';
    private heatmapProbeNotifyForegroundOnly = false;
    private alertSound = true;
    private alertDesktop = true;
    private probeNotifyHistory: Array<{ at: number; title: string;
        body: string }> = loadNotifyHistory();
    private probeNotifyLastAt = 0;
    private probeNotifyMerged = 0;
    private notifyDndEnabled = false;
    private notifyDndAlertEnabled = false;
    private notifyDndMode: 'window' | 'trading' | 'all' = 'window';
    private notifyDndMarket: 'all' | 'CN' | 'HK' | 'US' = 'all';
    private notifyDndStart = '22:00';
    private notifyDndEnd = '08:00';
    private notifyDaily = loadNotifyDaily();
    private notifyTrend = loadNotifyTrend();
    private heatmapRuleKeyFilter: { scope: string; key: string;
        name: string } | null = null;
    private heatmapRuleMarked = new Set<string>();
    private heatmapRuleClearArm = 0;
    private heatmapRuleClearTimer: number | undefined;
    private alertAuditLog: Array<Record<string, unknown>> = [];
    private heatmapLastProbeKey = '';
    private readonly heatmapCrumb: HTMLDivElement;
    private readonly tickerHost: HTMLDivElement;
    private tableButton: HTMLButtonElement | null = null;
    private heatmapButton: HTMLButtonElement | null = null;
    private heatmap: Heatmap | null = null;
    private heatmapMetric = 'amount';
    private heatmapGroup = 'auto';
    private heatmapScope = 'all';
    private heatmapScheme: 'cn' | 'tv' = 'cn';
    private heatmapAlertMove = 7;
    private heatmapAlertQuiet = 0;
    private heatmapSource = 'auto';
    private heatmapDelta = 0;
    private heatmapDeltaAlert = 0;
    private heatmapDeltaAmountRatio = 0;
    private heatmapDeltaAlerts: Record<string, { pct: number; ratio: number }> = {
        CN: { pct: 0, ratio: 0 },
        HK: { pct: 0, ratio: 0 },
        US: { pct: 0, ratio: 0 },
    };
    private heatmapDeltaRules: Array<{
        scope: 'group' | 'industry' | 'bucket'; key: string;
        pct: number; ratio: number;
    }> = [];
    /** 最近 3 次批量删除 / 清空的规则（撤销栈，随热力图状态持久化）✓ */
    private deltaRulesUndoStack: Array<{
        rules: Array<{ scope: 'group' | 'industry' | 'bucket';
            key: string; pct: number; ratio: number }>;
        label: string;
        at: number;
    }> = [];
    /** 最近一次批量删除的规则（撤销栈顶部；菜单/按钮显示用）✓ */
    private get lastRemovedDeltaRules(): Array<{
        scope: 'group' | 'industry' | 'bucket'; key: string;
        pct: number; ratio: number;
    }> {
        const top = this.deltaRulesUndoStack[0];
        return top ? top.rules : [];
    }
    /** 导入区间规则时上次选定的同名冲突策略（记住选择）✓ */
    private deltaRuleImportStrategy: 'overwrite' | 'skip' | 'rename'
        = 'overwrite';
    /** 「生效规则来源」列表排序：默认 / 按命中数降序 ✓ */
    private heatmapRuleSort: 'default' | 'hits' = 'default';
    private heatmapSourceAutoSwitch = false;
    private heatmapSnapshotLimitMb = 8;
    private heatmapSnapshotPolicy: Record<string, {
        keep_minutes: number; max_mb: number;
    }> = {
        CN: { keep_minutes: 60, max_mb: 4 },
        HK: { keep_minutes: 30, max_mb: 2 },
        US: { keep_minutes: 30, max_mb: 2 },
    };
    private heatmapSnapshotTemplates: Array<Record<string, any>> = [];
    private heatmapImportStrategy: '' | 'overwrite' | 'keep' | 'rules' = '';
    private heatmapImportPrefs: { views: boolean; templates: boolean;
        strategy: boolean } = { views: true, templates: true, strategy: true };
    private heatmapConflictPresets: Array<{
        name: string;
        rules: Array<{ keyword: string; choice: 'overwrite' | 'keep' }>;
    }> = [];
    private pendingConflictRules: Array<{
        keyword: string; choice: 'overwrite' | 'keep';
    }> = [];
    private conflictPresetMergeMode: 'overwrite' | 'skip' | 'rename'
        = loadConflictPresetMerge();
    private lastConflictPresetName = '';
    private conflictPresetUndo = new WeakMap<object, {
        name: string;
        choices: Record<string, 'global' | 'overwrite' | 'keep'>;
    }>();
    private heatmapRuleFilter: '' | 'market' | 'industry' | 'bucket' | 'group' = '';
    private heatmapAppliedTemplate = '';
    private heatmapSourcesAt = 0;
    private heatmapSourcesTimer: number | undefined;
    private heatmapRecommended = '';
    private heatmapRuleMeta: Record<string, any> = {};
    private heatmapRuleMap: Record<string, any> = {};
    private heatmapSnapshots: Record<string, any> = {};
    private heatmapViews: Array<Record<string, any>> = [];
    private heatmapScreenerSymbols: string[] = [];
    private heatmapScreenerSpec: Record<string, unknown> | null = null;
    private heatmapBatchButton: HTMLButtonElement | null = null;
    private heatmapRerunButton: HTMLButtonElement | null = null;
    private heatmapSources: Record<string, Record<string, unknown>> = {};
    private heatmapAlerted = new Set<string>();
    private heatmapAlertTimer: number | undefined;
    private tableScopeTimer: number | undefined;
    private selectedSymbol: string | null = null;
    private selectedSymbols = new Set<string>();
    private heatmapDrill: string[] = [];
    private heatmapGroups: HeatGroup[] = [];
    private heatmapMeta: Record<string, unknown> = {};
    private heatmapCanDrill = false;
    private heatmapMetricSelect: HTMLSelectElement | null = null;
    private heatmapGroupSelect: HTMLSelectElement | null = null;
    private heatmapScopeSelect: HTMLSelectElement | null = null;
    private heatmapSchemeSelect: HTMLSelectElement | null = null;
    private heatmapAlertSelect: HTMLSelectElement | null = null;
    private heatmapAlertQuietSelect: HTMLSelectElement | null = null;
    private heatmapSourceSelect: HTMLSelectElement | null = null;
    private heatmapDeltaSelect: HTMLSelectElement | null = null;
    private heatmapDeltaAlertSelect: HTMLSelectElement | null = null;
    private heatmapDeltaRatioSelect: HTMLSelectElement | null = null;
    private currentTheme: DeskTheme | null = null;
    private view: 'table' | 'heatmap' = 'table';

    private grid: DataGrid;
    private ticker: Ticker;
    private columns: DataGridColumn[] = QUOTE_COLUMNS;
    private filter: QuoteFilter = { market: '', type: '', exchange: '',
                                    text: '' };
    private rowsByKey = new Map<string, RowData>();
    private searchTimer: number | undefined;
    private visibleTimer: number | undefined;
    /** last pointer position inside the grid (px, viewport) — used to anchor
     *  the preview bubble and the context menu ✓ */
    private pointer: { x: number; y: number } = { x: 0, y: 0 };
    /** 收藏的合约（★ / ☆ 两种状态 ✓） */
    private favorites = new Set<string>();
    /** 是否正在加载合约（决定空表文案 ✓） */
    private loading = false;
    /** 最近导出的文件（后端 `exports` 补丁 ✓） */
    private exports: ExportRow[] = [];
    /** 点了「导出历史」但列表还没到 → 到了再弹菜单 ✓ */
    private pendingHistory = false;
    private historyButton: HTMLButtonElement | null = null;
    /** 「其他市场」候选（本地过滤不到时出现 ✓） */
    private globalHost: HTMLDivElement | null = null;
    private globalTimer: number | undefined;
    private lastQuery = '';
    /** 播放条：只显示有报价的合约（settings.ticker_only_quoted ✓） */
    private tickerOnlyQuoted = false;
    private tickerButton: HTMLButtonElement | null = null;
    private loadingText = '正在加载合约…';
    private optionMode = false;

    constructor(private readonly options: QuotePageOptions = {}) {
        this.element = document.createElement('div');
        this.element.className = 'desk-quote-page';

        // ---- 1. search row -------------------------------------------------
        const searchRow = document.createElement('div');
        searchRow.className = 'desk-quote-search-row';
        this.search = document.createElement('input');
        this.search.className = 'desk-input';
        this.search.placeholder = '商品代码、名称';
        this.search.title = '按代码 / 名称过滤当前列表（本地过滤）';
        this.search.addEventListener('input', () => this._scheduleSearch());
        this.count = document.createElement('span');
        this.count.className = 'desk-muted desk-rows-count';
        this.count.textContent = '暂无数据';
        const refresh = document.createElement('button');
        refresh.className = 'desk-tool';
        refresh.textContent = '刷新';
        refresh.title = '绕过缓存重新拉当前类型/交易所的合约';
        refresh.addEventListener('click', () => {
            this._refreshContracts();
        });
        // 导出 CSV（当前筛选/排序后的列表；小数位跟合约走 ✓）
        const exportButton = document.createElement('button');
        exportButton.className = 'desk-tool';
        exportButton.textContent = '导出';
        exportButton.title = '把当前列表导出成 CSV'
            + '（价格按合约小数位：rb → 3600、au → 456.32 ✓）';
        exportButton.addEventListener('click', () => {
            const count = this.grid.exportCsv(
                `quotes_${new Date().toISOString().slice(0, 19)
                    .replace(/[:T]/g, '-')}.csv`);
            if (!count) this.options.onExportEmpty?.();
        });
        // 高级筛选（独立页面；带入当前市场 / 类型 / 交易所范围 ✓）
        const screenerButton = document.createElement('button');
        screenerButton.className = 'desk-tool';
        screenerButton.textContent = '高级筛选';
        screenerButton.title = '打开独立筛选页（报价字段条件筛选 / 自选 / 导出）';
        screenerButton.addEventListener('click', () => {
            this.options.onOpenScreener?.({ ...this.filter });
        });
        // 导出历史（最近 20 条，点一下用系统程序打开 ✓）
        const historyButton = document.createElement('button');
        historyButton.className = 'desk-tool';
        historyButton.textContent = '导出历史';
        historyButton.title = '最近导出的文件（~/.minibt/exports/，点一下打开）';
        historyButton.addEventListener('click', () => this.openExportHistory());
        this.historyButton = historyButton;
        // 播放条开关：只显示有报价的合约（存 settings ✓）
        const tickerButton = document.createElement('button');
        tickerButton.className = 'desk-tool';
        tickerButton.textContent = '播放条';
        tickerButton.title = 'Ticker-Tape：只显示**有报价**的合约（开关存偏好 ✓）';
        tickerButton.addEventListener('click', () => {
            this.tickerOnlyQuoted = !this.tickerOnlyQuoted;
            this._syncTickerButton();
            this.options.onTickerSetting?.('ticker_only_quoted',
                                           this.tickerOnlyQuoted);
            this.options.onTickerRefresh?.();
        });
        this.tickerButton = tickerButton;
        const optionButton = document.createElement('button');
        optionButton.className = 'desk-tool';
        optionButton.textContent = '期权列';
        optionButton.title = '切换「行权价 / 到期日」列（期权合约）';
        optionButton.addEventListener('click', () => {
            this.setOptionMode(!this.optionMode);
            optionButton.classList.toggle('on', this.optionMode);
        });
        searchRow.append(this.search, this.count, refresh, exportButton,
                         screenerButton, historyButton, tickerButton,
                         optionButton);
        // 「其他市场」候选列表（绝对定位在搜索框下面 ✓）
        this.globalHost = document.createElement('div');
        this.globalHost.className = 'desk-quote-global';
        this.globalHost.style.display = 'none';
        this.element.appendChild(this.globalHost);

        // ---- 2/3/4. chip rows ----------------------------------------------
        this.categoryRow = document.createElement('div');
        this.categoryRow.className = 'desk-chip-row desk-chip-row-market';
        this.typeRow = document.createElement('div');
        this.typeRow.className = 'desk-chip-row';
        this.exchangeRow = document.createElement('div');
        this.exchangeRow.className = 'desk-chip-row';

        // ---- 视图切换 + 热力图工具栏 --------------------------------------
        const tableViewButton = document.createElement('button');
        tableViewButton.className = 'desk-tool on';
        tableViewButton.textContent = '表格';
        tableViewButton.title = '按表格查看行情';
        tableViewButton.addEventListener('click', () => this.setView('table'));
        this.tableButton = tableViewButton;
        const heatmapViewButton = document.createElement('button');
        heatmapViewButton.className = 'desk-tool';
        heatmapViewButton.textContent = '热力图';
        heatmapViewButton.title = '按分组显示涨跌热力图（红涨绿跌）';
        heatmapViewButton.addEventListener('click', () => this.setView('heatmap'));
        this.heatmapButton = heatmapViewButton;
        searchRow.insertBefore(tableViewButton, refresh);
        searchRow.insertBefore(heatmapViewButton, refresh);

        this.heatmapRow = document.createElement('div');
        this.heatmapRow.className = 'desk-chip-row desk-quote-heatmap-row';
        this.heatmapRow.style.display = 'none';
        const metricLabel = document.createElement('span');
        metricLabel.className = 'desk-muted desk-quote-heatmap-label';
        metricLabel.textContent = '大小';
        const metricSelect = document.createElement('select');
        metricSelect.className = 'desk-quote-heatmap-select';
        metricSelect.title = '方块面积代表的指标';
        for (const [value, label] of [['amount', '成交额'],
            ['amount_delta', '区间成交额'],
            ['volume', '成交量'], ['cap', '市值'], ['equal', '等权']]) {
            const option = document.createElement('option');
            option.value = value;
            option.textContent = label;
            metricSelect.appendChild(option);
        }
        metricSelect.value = this.heatmapMetric;
        this.heatmapMetricSelect = metricSelect;
        metricSelect.addEventListener('change', () => {
            this.heatmapMetric = metricSelect.value;
            this.heatmap?.setOptions({ metric: this.heatmapMetric });
            this._saveHeatmapState();
            this._emitHeatmap(true);
        });
        const groupLabel = document.createElement('span');
        groupLabel.className = 'desk-muted desk-quote-heatmap-label';
        groupLabel.textContent = '分组';
        const groupSelect = document.createElement('select');
        groupSelect.className = 'desk-quote-heatmap-select';
        groupSelect.title = '热力图分组方式';
        for (const [value, label] of [['auto', '自动'],
            ['industry', '行业'], ['concept', '概念'],
            ['region', '地区'], ['cap', '市值档'],
            ['exchange', '交易所'], ['variety', '品种'],
            ['none', '不分']]) {
            const option = document.createElement('option');
            option.value = value;
            option.textContent = label;
            groupSelect.appendChild(option);
        }
        groupSelect.value = this.heatmapGroup;
        this.heatmapGroupSelect = groupSelect;
        groupSelect.addEventListener('change', () => {
            this.heatmapGroup = groupSelect.value;
            this.heatmapDrill = [];
            this._renderHeatmapCrumb();
            this._saveHeatmapState();
            this._emitHeatmap(true);
        });
        const scopeLabel = document.createElement('span');
        scopeLabel.className = 'desk-muted desk-quote-heatmap-label';
        scopeLabel.textContent = '范围';
        const scopeSelect = document.createElement('select');
        scopeSelect.className = 'desk-quote-heatmap-select';
        scopeSelect.title = '热力图显示的标的范围';
        for (const [value, label] of [['all', '全部'],
            ['favorites', '自选'], ['positions', '持仓'],
            ['table', '表格筛选'], ['screener', '筛选结果']]) {
            const option = document.createElement('option');
            option.value = value;
            option.textContent = label;
            scopeSelect.appendChild(option);
        }
        scopeSelect.value = this.heatmapScope;
        this.heatmapScopeSelect = scopeSelect;
        scopeSelect.addEventListener('change', () => {
            this.heatmapScope = scopeSelect.value;
            this.heatmapDrill = [];
            this._renderHeatmapCrumb();
            this._saveHeatmapState();
            this._emitHeatmap(true);
        });
        const schemeLabel = document.createElement('span');
        schemeLabel.className = 'desk-muted desk-quote-heatmap-label';
        schemeLabel.textContent = '配色';
        const schemeSelect = document.createElement('select');
        schemeSelect.className = 'desk-quote-heatmap-select';
        schemeSelect.title = '涨跌颜色方案';
        for (const [value, label] of [['cn', '红涨绿跌'],
            ['tv', '绿涨红跌']]) {
            const option = document.createElement('option');
            option.value = value;
            option.textContent = label;
            schemeSelect.appendChild(option);
        }
        schemeSelect.value = this.heatmapScheme;
        this.heatmapSchemeSelect = schemeSelect;
        schemeSelect.addEventListener('change', () => {
            this.heatmapScheme = schemeSelect.value === 'tv' ? 'tv' : 'cn';
            this.heatmap?.setOptions({ colorScheme: this.heatmapScheme });
            this._applyHeatmapTheme();
            this._saveHeatmapState();
        });
        const alertLabel = document.createElement('span');
        alertLabel.className = 'desk-muted desk-quote-heatmap-label';
        alertLabel.textContent = '异动';
        const alertSelect = document.createElement('select');
        alertSelect.className = 'desk-quote-heatmap-select';
        alertSelect.title = '涨跌幅超过该阈值时提醒（0 = 关闭自动提醒）';
        for (const [value, label] of [['0', '关闭'], ['3', '3%'],
            ['5', '5%'], ['7', '7%'], ['10', '10%']]) {
            const option = document.createElement('option');
            option.value = value;
            option.textContent = label;
            alertSelect.appendChild(option);
        }
        alertSelect.value = String(this.heatmapAlertMove);
        this.heatmapAlertSelect = alertSelect;
        alertSelect.addEventListener('change', () => {
            this.heatmapAlertMove = Number(alertSelect.value) || 0;
            this._saveHeatmapState();
            this._emitHeatmap(true);
        });
        const quietLabel = document.createElement('span');
        quietLabel.className = 'desk-muted desk-quote-heatmap-label';
        quietLabel.textContent = '静默';
        const quietSelect = document.createElement('select');
        quietSelect.className = 'desk-quote-heatmap-select';
        quietSelect.title = '开盘后 / 收盘前静默区间预警（避免集合竞价和开收盘瞬间误报）';
        for (const [value, label] of [['0', '关闭'], ['5', '开收盘5分'],
            ['10', '10分'], ['15', '15分']]) {
            const option = document.createElement('option');
            option.value = value;
            option.textContent = label;
            quietSelect.appendChild(option);
        }
        quietSelect.value = String(this.heatmapAlertQuiet);
        this.heatmapAlertQuietSelect = quietSelect;
        quietSelect.addEventListener('change', () => {
            this.heatmapAlertQuiet = Number(quietSelect.value) || 0;
            this._saveHeatmapState();
            this._emitHeatmap(true);
        });
        const sourceLabel = document.createElement('span');
        sourceLabel.className = 'desk-muted desk-quote-heatmap-label';
        sourceLabel.textContent = '源';
        const sourceSelect = document.createElement('select');
        sourceSelect.className = 'desk-quote-heatmap-select';
        sourceSelect.title = '股票行情数据源（自动 = 按健康度推荐：东财优先保留行业/概念，限流时用腾讯/新浪）';
        for (const [value, label] of [['auto', '自动'],
            ['eastmoney', '东财'], ['tencent', '腾讯'], ['sina', '新浪']]) {
            const option = document.createElement('option');
            option.value = value;
            option.textContent = label;
            sourceSelect.appendChild(option);
        }
        sourceSelect.value = this.heatmapSource;
        this.heatmapSourceSelect = sourceSelect;
        sourceSelect.addEventListener('change', () => {
            this.heatmapSource = sourceSelect.value || 'auto';
            this._saveHeatmapState();
            this._emitHeatmap(true);
            this.heatmapStatus.textContent = '热力图：切换数据源…';
        });
        const sourceHealthButton = document.createElement('button');
        sourceHealthButton.type = 'button';
        sourceHealthButton.className = 'desk-tool desk-quote-heatmap-tool';
        sourceHealthButton.textContent = '源状态';
        sourceHealthButton.title = '查看东财 / 腾讯 / 新浪数据源状态';
        const sourceBadge = document.createElement('span');
        sourceBadge.className = 'desk-source-badge';
        sourceBadge.style.cssText = 'margin-left:3px;font-size:10px;';
        sourceHealthButton.appendChild(sourceBadge);
        this.heatmapSourceBadge = sourceBadge;
        sourceHealthButton.addEventListener('click', () =>
            this._showHeatmapSources(sourceHealthButton));
        const notifyButton = document.createElement('button');
        notifyButton.type = 'button';
        notifyButton.className = 'desk-tool desk-quote-heatmap-tool';
        notifyButton.textContent = '通知';
        notifyButton.title = '通知中心：探测通知 / 预警提示音 / 桌面通知 / 浏览器权限';
        notifyButton.addEventListener('click', () =>
            this._showNotificationCenter(notifyButton));
        this.heatmapNotifyButton = notifyButton;
        const batchButton = document.createElement('button');
        batchButton.type = 'button';
        batchButton.className = 'desk-tool desk-quote-heatmap-tool';
        batchButton.textContent = '批量';
        batchButton.title = '多选后批量加自选 / 分组 / 发 PI / 加预警';
        batchButton.addEventListener('click', () =>
            this._showBatchMenu(batchButton));
        this.heatmapBatchButton = batchButton;
        const rerunButton = document.createElement('button');
        rerunButton.type = 'button';
        rerunButton.className = 'desk-tool desk-quote-heatmap-tool';
        rerunButton.textContent = '重跑筛选';
        rerunButton.title = '用上次回填热力图的筛选条件重新运行并更新热力图';
        rerunButton.style.display = 'none';
        rerunButton.addEventListener('click', () => {
            if (this.heatmapScreenerSpec) {
                this.options.onRerunScreener?.({ ...this.heatmapScreenerSpec });
            }
        });
        this.heatmapRerunButton = rerunButton;
        const viewsButton = document.createElement('button');
        viewsButton.type = 'button';
        viewsButton.className = 'desk-tool desk-quote-heatmap-tool';
        viewsButton.textContent = '视图';
        viewsButton.title = '保存 / 恢复热力图视图（筛选条件 + 分组 / 配色 / 区间设置）';
        viewsButton.addEventListener('click', () =>
            this._showHeatmapViews(viewsButton));
        const deltaLabel = document.createElement('span');
        deltaLabel.className = 'desk-muted desk-quote-heatmap-label';
        deltaLabel.textContent = '变化';
        const deltaSelect = document.createElement('select');
        deltaSelect.className = 'desk-quote-heatmap-select';
        deltaSelect.title = '颜色按当日涨跌幅，或相对前 5 / 30 分钟的涨跌幅';
        for (const [value, label] of [['0', '当日'],
            ['1', '1分钟'], ['3', '3分钟'], ['5', '5分钟'],
            ['15', '15分钟'], ['30', '30分钟']]) {
            const option = document.createElement('option');
            option.value = value;
            option.textContent = label;
            deltaSelect.appendChild(option);
        }
        deltaSelect.value = String(this.heatmapDelta);
        this.heatmapDeltaSelect = deltaSelect;
        deltaSelect.addEventListener('change', () => {
            this.heatmapDelta = Number(deltaSelect.value) || 0;
            this.heatmap?.setOptions({ maxShock: this._heatmapMaxShock() });
            this._saveHeatmapState();
            this._emitHeatmap(true);
            this.heatmapStatus.textContent = '热力图：计算区间变化…';
        });
        const deltaAlertLabel = document.createElement('span');
        deltaAlertLabel.className = 'desk-muted desk-quote-heatmap-label';
        deltaAlertLabel.textContent = '区间预警';
        const deltaAlertSelect = document.createElement('select');
        deltaAlertSelect.className = 'desk-quote-heatmap-select';
        deltaAlertSelect.title = '相对「变化」所选区间的涨跌幅超过该阈值时提醒（按当前市场保存，关闭 = 不提醒）';
        for (const [value, label] of [['0', '关闭'], ['1', '1%'],
            ['2', '2%'], ['3', '3%'], ['5', '5%']]) {
            const option = document.createElement('option');
            option.value = value;
            option.textContent = label;
            deltaAlertSelect.appendChild(option);
        }
        deltaAlertSelect.value = String(this.heatmapDeltaAlert);
        this.heatmapDeltaAlertSelect = deltaAlertSelect;
        deltaAlertSelect.addEventListener('change', () => {
            this._setDeltaThreshold(this._currentSourceMarket(), 'pct',
                Number(deltaAlertSelect.value) || 0);
        });
        const deltaRatioLabel = document.createElement('span');
        deltaRatioLabel.className = 'desk-muted desk-quote-heatmap-label';
        deltaRatioLabel.textContent = '放量';
        const deltaRatioSelect = document.createElement('select');
        deltaRatioSelect.className = 'desk-quote-heatmap-select';
        deltaRatioSelect.title = '区间成交额相对前一同长度区间放大到该倍数时提醒（按当前市场保存，关闭 = 不提醒）';
        for (const [value, label] of [['0', '关闭'], ['2', '2倍'],
            ['3', '3倍'], ['5', '5倍'], ['10', '10倍']]) {
            const option = document.createElement('option');
            option.value = value;
            option.textContent = label;
            deltaRatioSelect.appendChild(option);
        }
        deltaRatioSelect.value = String(this.heatmapDeltaAmountRatio);
        this.heatmapDeltaRatioSelect = deltaRatioSelect;
        deltaRatioSelect.addEventListener('change', () => {
            this._setDeltaThreshold(this._currentSourceMarket(), 'ratio',
                Number(deltaRatioSelect.value) || 0);
        });
        const deltaMenuButton = document.createElement('button');
        deltaMenuButton.type = 'button';
        deltaMenuButton.className = 'desk-tool desk-quote-heatmap-tool';
        deltaMenuButton.textContent = '市场阈值';
        deltaMenuButton.title = '分别设置 A股 / 港股 / 美股 的区间涨跌幅与放量阈值';
        deltaMenuButton.addEventListener('click', () =>
            this._showDeltaAlertMenu(deltaMenuButton));
        const pngButton = document.createElement('button');
        pngButton.type = 'button';
        pngButton.className = 'desk-tool desk-quote-heatmap-tool';
        pngButton.textContent = 'PNG';
        pngButton.title = '把当前热力图保存为 PNG';
        pngButton.addEventListener('click', () => this._exportHeatmapPng());
        const csvButton = document.createElement('button');
        csvButton.type = 'button';
        csvButton.className = 'desk-tool desk-quote-heatmap-tool';
        csvButton.textContent = 'CSV';
        csvButton.title = '把当前热力图导出为 CSV';
        csvButton.addEventListener('click', () => this._exportHeatmapCsv());
        const piButton = document.createElement('button');
        piButton.type = 'button';
        piButton.className = 'desk-tool desk-quote-heatmap-tool';
        piButton.textContent = '发给PI';
        piButton.title = '把热力图摘要发给 PI 助手';
        piButton.addEventListener('click', () => this._sendHeatmapToPi());
        this.heatmapCrumb = document.createElement('div');
        this.heatmapCrumb.className = 'desk-quote-heatmap-crumb';
        this.heatmapStatus = document.createElement('span');
        this.heatmapStatus.className = 'desk-muted desk-quote-heatmap-status';
        this.heatmapStatus.textContent = '热力图：等待数据…';
        this.heatmapStatus.addEventListener('click', () => {
            if (!this._heatmapRuleCounts()) {
                this.options.onToast?.('info',
                    '当前还没有区间规则命中来源');
                return;
            }
            this._showHeatmapRuleFilterMenu(this.heatmapStatus);
        });
        const ruleChip = document.createElement('button');
        ruleChip.type = 'button';
        ruleChip.className = 'desk-tool desk-quote-heatmap-tool';
        ruleChip.style.display = 'none';
        ruleChip.title = '点击清除规则来源筛选';
        ruleChip.addEventListener('click', () =>
            this._clearHeatmapRuleFilters());
        this.heatmapRuleChip = ruleChip;
        const highlightChip = document.createElement('button');
        highlightChip.type = 'button';
        highlightChip.className = 'desk-tool desk-quote-heatmap-tool';
        highlightChip.style.display = 'none';
        highlightChip.title = '点击清除同规则标的的高亮';
        highlightChip.addEventListener('click', () =>
            this._clearHeatmapRuleHighlight());
        this.heatmapRuleHighlightChip = highlightChip;
        const templateUndoButton = document.createElement('button');
        templateUndoButton.type = 'button';
        templateUndoButton.className = 'desk-tool desk-quote-heatmap-tool';
        templateUndoButton.style.display = 'none';
        templateUndoButton.title = '撤销上一次模板应用（一次性）';
        templateUndoButton.addEventListener('click', () =>
            this._undoSnapshotTemplateApply());
        this.heatmapTemplateUndoButton = templateUndoButton;
        this.heatmapRow.append(metricLabel, metricSelect,
                               groupLabel, groupSelect,
                               scopeLabel, scopeSelect,
                               schemeLabel, schemeSelect,
                               alertLabel, alertSelect,
                               quietLabel, quietSelect,
                               sourceLabel, sourceSelect, sourceHealthButton,
                               notifyButton,
                               batchButton, rerunButton, viewsButton,
                               deltaLabel, deltaSelect,
                               deltaAlertLabel, deltaAlertSelect,
                               deltaRatioLabel, deltaRatioSelect,
                               deltaMenuButton,
                               pngButton, csvButton, piButton,
                               this.heatmapCrumb, ruleChip, highlightChip,
                               templateUndoButton, this.heatmapStatus);
        this.heatmapHost = document.createElement('div');
        this.heatmapHost.className = 'desk-quote-heatmap-host';
        this.heatmapHost.style.display = 'none';

        // ---- 4. grid -------------------------------------------------------
        this.gridHost = document.createElement('div');
        this.gridHost.className = 'desk-quote-grid-host';
        this.grid = new DataGrid({
            columns: this.columns,
            // CSV 里多带一列「小数位」（方便二次计算 ✓）
            exportColumns: [...QUOTE_COLUMNS, CSV_DECIMALS_COLUMN],
            onExport: (filename, text) => this.options.onExportCsv?.(
                filename, text),
            rowKey: 'symbol',
            searchable: false,            // page-level search (like miniqt)
            colorScheme: 'cn',
            striped: true,
            emptyText: '（正在加载合约…）',   // setLoading 会改掉 ✓
            onRowClick: (key, row) => this.options.onRowClick?.(
                key, row, { ...this.pointer }),
            onRowDoubleClick: (key, row) => this.options.onRowDoubleClick?.(key, row),
            onSelectionChange: (keys) => {
                this.selectedSymbols = new Set(keys);
                this.selectedSymbol = keys.length ? keys[keys.length - 1] : null;
                this.heatmap?.setOptions({
                    selected: this.selectedSymbol,
                    multiSelected: [...this.selectedSymbols],
                });
                this._syncBatchButton();
            },
            onViewportChange: (keys) => {
                if (this.view !== 'table') return;
                const first = keys[0] || '';
                if (first && first !== this.selectedSymbol) {
                    this.selectedSymbol = first;
                    this.heatmap?.setOptions({ selected: first });
                }
            },
        }, this.gridHost);
        this.grid.element.addEventListener('mousedown', (event) => {
            this.pointer = { x: event.clientX, y: event.clientY };
        });
        this.grid.element.addEventListener('contextmenu', (event) => {
            this.pointer = { x: event.clientX, y: event.clientY };
            const target = (event.target as HTMLElement | null)?.closest('.pylc-dg-row');
            const key = target?.getAttribute('data-key') || '';
            if (!key) return;
            event.preventDefault();
            event.stopPropagation();
            const row = this.rowsByKey.get(key) || { symbol: key };
            this.options.onRowContext?.(key, row, event);
        });
        // ★ 用户 2026-12-27：右键空白处（类型/交易所右侧、表格之外）不再弹
        //   原始菜单 → 只弹「刷新」一个菜单项，和顶部刷新按钮功能相同 ✓
        this.element.addEventListener('contextmenu', (event) => {
            const target = event.target as HTMLElement | null;
            if (!target || typeof target.closest !== 'function') return;
            if (target.closest(
                '.pylc-dg-row, .pylc-heatmap, input, textarea, select,'
                + ' [contenteditable="true"], button, a')) return;
            event.preventDefault();
            event.stopPropagation();
            showMenu(event.clientX, event.clientY, [{
                label: '刷新',
                run: () => this._refreshContracts(),
            }]);
        });
        this.grid.element.addEventListener('scroll', () => this._scheduleVisible(), true);

        // ---- 5. ticker -----------------------------------------------------
        this.tickerHost = document.createElement('div');
        this.tickerHost.className = 'desk-quote-ticker-host';
        this.ticker = new Ticker({
            speed: 60, showName: true, colorScheme: 'cn', decimals: 2,
            onItemClick: (symbol) => this.options.onRowDoubleClick?.(symbol, {}),
        }, this.tickerHost);

        this.element.append(searchRow, this.categoryRow, this.typeRow,
                            this.exchangeRow, this.heatmapRow,
                            this.heatmapHost, this.gridHost, this.tickerHost);
        // ★ 收藏列：进页面先按当前收藏集合装一遍 ✓
        this.favorites = new Set((this.options.favorites || [])
            .map((item) => String(item)));
        this._applyFavoriteColumn();
        this._syncExchangeRowVisibility();
    }

    // ------------------------------------------------------------- chips
    /** 市场 chips（期货 / 股票 / 加密货币）——后端 `categories` 补丁 ✓ */
    setCategories(items: ChipItem[], current = ''): this {
        const active = current || items[0]?.key || '';
        this.filter = { ...this.filter, market: active };
        this._renderChips(this.categoryRow, items, active, 'market');
        this._syncExchangeRowVisibility();
        return this;
    }

    setTypes(items: ChipItem[], current = ''): this {
        const active = current || items[0]?.key || '';
        this.filter = { ...this.filter, type: active };
        this._renderChips(this.typeRow, items, active, 'type');
        return this;
    }

    setExchanges(items: ChipItem[], current = ''): this {
        const active = current || items[0]?.key || '';
        this.filter = { ...this.filter, exchange: active };
        this._renderChips(this.exchangeRow, items, active, 'exchange');
        this._syncExchangeRowVisibility();
        this._syncDeltaAlertSelects();
        return this;
    }

    /** 全球市场只分类型、不分交易所 → 交易所行整体隐藏 ✓ */
    private _syncExchangeRowVisibility(): void {
        const market = String(this.filter.market || '').toLowerCase();
        const hasChips = this.exchangeRow.children.length > 0;
        this.exchangeRow.style.display = (market !== 'global' && hasChips)
            ? '' : 'none';
    }

    private _renderChips(row: HTMLDivElement, items: ChipItem[], current: string,
                         field: 'market' | 'type' | 'exchange'): void {
        row.textContent = '';
        items.forEach((item) => {
            const chip = document.createElement('button');
            chip.className = 'desk-chip';
            chip.dataset.key = item.key;
            const label = quotePageT(item.label);
            chip.textContent = label;
            chip.title = field === 'type'
                ? quotePageT('切换到「{v1}」', { v1: label })
                : (field === 'market'
                    ? quotePageT('只看「{v1}」', { v1: label })
                    : quotePageT('只显示「{v1}」的合约', { v1: label }));
            if (item.key === current) chip.classList.add('on');
            chip.addEventListener('click', () => {
                row.querySelectorAll('.desk-chip.on').forEach((node) => {
                    node.classList.remove('on');
                });
                chip.classList.add('on');
                const patch: Partial<QuoteFilter> = { [field]: item.key };
                // 全球市场没有交易所 → 切到全球时立刻清掉旧交易所，行先隐藏 ✓
                if (field === 'market' && item.key === 'global') {
                    patch.exchange = '';
                }
                this.filter = { ...this.filter, ...patch };
                this._syncExchangeRowVisibility();
                this._syncDeltaAlertSelects();
                this.options.onFilterChange?.({ ...this.filter });
            });
            row.appendChild(chip);
        });
    }

    setFilter(filter: Partial<QuoteFilter>): this {
        this.filter = { ...this.filter, ...filter };
        this._syncExchangeRowVisibility();
        this._syncDeltaAlertSelects();
        const hadDrill = this.heatmapDrill.length > 0;
        this.heatmapDrill = [];
        this._renderHeatmapCrumb();
        if (hadDrill) this._saveHeatmapState();
        this.heatmap?.setOptions({
            maxShock: this._heatmapMaxShock(),
            query: this.filter.text,
        });
        this.options.onFilterChange?.({ ...this.filter });
        return this;
    }

    // ------------------------------------------------------------- data
    /** Option contracts swap the column set (行权价 / 到期日). */
    setOptionMode(on: boolean): this {
        const next = on ? OPTION_COLUMNS : QUOTE_COLUMNS;
        this.optionMode = !!on;
        if (next === this.columns) return this;
        this.columns = next;
        this.grid.setColumns(next.map((column) => ({ ...column })));
        // ★ 换列后重新把「★ 收藏」动作装到末列，避免点击变 no-op ✗
        this._applyFavoriteColumn();
        return this;
    }

    // ------------------------------------------------------------- 热力图
    /** 非 All 范围没有可用标的（表格筛选空 / 筛选结果空）→ 回退 All ✓ */
    private _ensureHeatmapScopeAvailable(): boolean {
        if (this.heatmapScope === 'all') return false;
        const empty = (this.heatmapScope === 'table'
                && !(this.grid?.viewRows?.length))
            || (this.heatmapScope === 'screener'
                && !this.heatmapScreenerSymbols.length);
        if (!empty) return false;
        this.heatmapScope = 'all';
        if (this.heatmapScopeSelect) this.heatmapScopeSelect.value = 'all';
        this.heatmapDrill = [];
        return true;
    }

    private _emitHeatmap(enabled: boolean): void {
        const payload: Record<string, unknown> = {
            enabled,
            metric: this.heatmapMetric,
            group: this.heatmapGroup,
            scope: this.heatmapScope,
            drill: [...this.heatmapDrill],
            alert_move: this.heatmapAlertMove,
            alert_quiet: this.heatmapAlertQuiet,
            source: this.heatmapSource,
            delta_minutes: this.heatmapDelta,
            delta_alert_pct: this.heatmapDeltaAlert,
            delta_amount_ratio: this.heatmapDeltaAmountRatio,
            delta_alerts: {
                CN: { ...this.heatmapDeltaAlerts.CN },
                HK: { ...this.heatmapDeltaAlerts.HK },
                US: { ...this.heatmapDeltaAlerts.US },
            },
            delta_rules: this.heatmapDeltaRules.map(
                (rule) => ({ ...rule })),
            source_auto_switch: this.heatmapSourceAutoSwitch,
        };
        if (this.heatmapScope === 'table') {
            payload.symbols = this.grid.viewRows
                .map((row) => String(row.symbol ?? ''))
                .filter(Boolean).slice(0, 3000);
        } else if (this.heatmapScope === 'screener') {
            payload.symbols = [...this.heatmapScreenerSymbols].slice(0, 3000);
        }
        this.options.onHeatmapChange?.(payload);
    }

    private _syncBatchButton(): void {
        const button = this.heatmapBatchButton;
        if (!button) return;
        const count = this.selectedSymbols.size;
        button.textContent = count > 0 ? `批量(${count})` : '批量';
        button.classList.toggle('on', count > 0);
    }

    private _heatmapItems(): Map<string, HeatGroup['items'][number]> {
        const map = new Map<string, HeatGroup['items'][number]>();
        for (const group of this.heatmapGroups) {
            for (const item of group.items || []) map.set(item.symbol, item);
        }
        return map;
    }

    private _heatmapRuleCounts(): Record<string, unknown> | null {
        const counts = this.heatmapRuleMeta?.counts;
        return counts && typeof counts === 'object'
            ? counts as Record<string, unknown> : null;
    }

    private _heatmapRuleSourceLabels(): Record<string, string> {
        return {
            market: '市场默认', industry: '行业规则',
            bucket: '分组规则', group: '自选规则',
        };
    }

    private _heatmapRuleDisplayName(source: string, key: string): string {
        if (key) return key;
        return source === 'market' ? '市场默认'
            : (this._heatmapRuleSourceLabels()[source] || source || '规则');
    }

    private _heatmapRuleMetaCount(source: string, key: string): number {
        const rules = Array.isArray(this.heatmapRuleMeta?.rules)
            ? this.heatmapRuleMeta.rules as Array<Record<string, any>> : [];
        const found = rules.find((item) =>
            String(item.scope || '') === source
            && (!key || String(item.key || '') === key));
        if (found) return Number(found.count || 0);
        let count = 0;
        for (const symbol of Object.keys(this.heatmapRuleMap)) {
            const info = this.heatmapRuleMap[symbol];
            if (info && typeof info === 'object'
                && String(info.source || '') === source
                && (!key || String(info.key || '') === key)) {
                count += 1;
            }
        }
        return count;
    }

    private _heatmapRuleSourceOf(symbol: string): string {
        const entry = this.heatmapRuleMap[symbol];
        if (entry && typeof entry === 'object') {
            const source = String((entry as Record<string, unknown>).source
                || '');
            if (source) return source;
        }
        return 'market';
    }

    private _visibleHeatmapGroups(
            groups: HeatGroup[] = this.heatmapGroups): HeatGroup[] {
        const keyFilter = this.heatmapRuleKeyFilter;
        const filter = this.heatmapRuleFilter;
        let selected = groups;
        if (keyFilter || filter) {
            const out: HeatGroup[] = [];
            for (const group of groups) {
                const source = group.items || [];
                const items = source.filter((item) => {
                    const symbol = String(item?.symbol || '');
                    const entry = this.heatmapRuleMap[symbol];
                    const info = (entry && typeof entry === 'object')
                        ? entry as Record<string, unknown> : null;
                    if (keyFilter) {
                        return !!info
                            && String(info.source || '') === keyFilter.scope
                            && String(info.key || '') === keyFilter.key;
                    }
                    return this._heatmapRuleSourceOf(symbol) === filter;
                });
                if (!items.length) continue;
                out.push(items.length === source.length
                    ? group : { name: group.name, items });
            }
            selected = out;
        }
        if (!Object.keys(this.heatmapRuleMap).length) return selected;
        return this._decorateHeatmapRules(selected);
    }

    private _decorateHeatmapRules(groups: HeatGroup[]): HeatGroup[] {
        const keyFilter = this.heatmapRuleKeyFilter;
        const filter = this.heatmapRuleFilter;
        return groups.map((group) => {
            const items = (group.items || []).map((item) => {
                const symbol = String(item?.symbol || '');
                const entry = this.heatmapRuleMap[symbol];
                if (!entry || typeof entry !== 'object') return item;
                const info = entry as Record<string, unknown>;
                const source = String(info.source || '');
                const key = String(info.key || '');
                const filtered = keyFilter
                    ? (source === keyFilter.scope && key === keyFilter.key)
                    : (!!filter && source === filter);
                const ruleName = this._heatmapRuleDisplayName(source, key);
                const ruleCount = this._heatmapRuleMetaCount(source, key);
                return {
                    ...item,
                    rule: {
                        source, key, name: ruleName, count: ruleCount,
                        pct: Number(info.pct || 0),
                        ratio: Number(info.ratio || 0),
                        highlighted: this.heatmapRuleMarked.has(symbol),
                        filtered,
                    },
                };
            });
            return { ...group, items };
        });
    }

    private _locateRuleAudit(symbol: string,
            rule: { source?: string; key?: string; name?: string;
                pct?: number; ratio?: number }): void {
        const scope = String(rule?.source || '').toLowerCase();
        const key = String(rule?.key || '');
        const name = String(rule?.name || key || symbol);
        const matches = this.alertAuditLog.filter((item) => {
            if (item.audit !== true
                && !String(item.kind || '').startsWith('batch_')) {
                return false;
            }
            const rules = Array.isArray(item.rule_items)
                ? item.rule_items as Array<Record<string, unknown>> : [];
            if (rules.some((entry) => {
                const scopeMatch = !entry.scope
                    || String(entry.scope) === scope;
                const keyMatch = !key || String(entry.key || '') === key
                    || String(entry.name || '') === key
                    || String(entry.name || '') === name;
                return scopeMatch && keyMatch;
            })) return true;
            const summary = `${String(item.summary || '')} `
                + `${String(item.message || '')}`;
            return !!key && summary.includes(key);
        }).slice(-10).reverse();
        if (!matches.length) {
            this.options.onToast?.('warning',
                `暂无 ${name || '该规则'} 的审计记录`);
            return;
        }
        const items: MenuItem[] = [
            { label: `规则审计记录 · ${name || key}`, disabled: true },
            { label: `标的：${symbol}`, disabled: true },
            { label: '', separator: true },
            {
                label: `只看该规则（${this._ruleSymbols(rule).length} 个标的）`,
                title: '切到热力图并仅显示命中该规则的标的',
                disabled: !scope && !key,
                run: () => this.applyRuleFilterFromAudit({
                    scope: rule?.source || '', key, name,
                }),
            },
            { label: '', separator: true },
            ...matches.map((record): MenuItem => {
                const at = Number(record.at || 0);
                const time = at > 0 ? new Date(at * 1000)
                    .toLocaleTimeString('zh-CN', { hour12: false }) : '--';
                const summary = String(record.summary
                    || record.message || '审计记录');
                const changes = Array.isArray(record.changes)
                    ? (record.changes as unknown[]).map(String) : [];
                return {
                    label: `${time} ${summary}`.slice(0, 120),
                    title: changes.join('；'),
                    run: () => {
                        const marked = this._highlightRuleSymbols(
                            rule, symbol);
                        this.options.onFocusAuditLog?.(record);
                        const detail = changes.length
                            ? `${summary}：${changes.join('；')}`
                            : summary;
                        this.options.onToast?.('info', detail
                            + (marked
                                ? `（已高亮 ${marked} 个同规则标的）` : ''));
                    },
                };
            }),
            { label: '', separator: true },
            {
                label: '切到图表侧栏日志查看最新记录',
                disabled: !this.options.onFocusAuditLog,
                run: () => this.options.onFocusAuditLog?.(matches[0], true),
            },
        ];
        const x = typeof window !== 'undefined'
            ? Math.round(window.innerWidth / 2) : 100;
        const y = typeof window !== 'undefined'
            ? Math.round(window.innerHeight / 3) : 100;
        showMenu(x, y, items);
    }

    private _ruleSymbols(rule: { source?: string; key?: string;
            name?: string }): string[] {
        const scope = String(rule?.source || '').toLowerCase();
        const key = String(rule?.key || '');
        const out: string[] = [];
        const seen = new Set<string>();
        for (const group of this.heatmapGroups) {
            for (const item of group.items || []) {
                const symbol = String(item?.symbol || '');
                if (!symbol || seen.has(symbol)) continue;
                const entry = this.heatmapRuleMap[symbol];
                const info = (entry && typeof entry === 'object')
                    ? entry as Record<string, unknown> : null;
                let hit = false;
                if (info) {
                    hit = String(info.source || '') === scope
                        && (!key || String(info.key || '') === key);
                } else if (scope === 'market') {
                    hit = this._heatmapRuleSourceOf(symbol) === 'market';
                }
                if (hit) {
                    seen.add(symbol);
                    out.push(symbol);
                }
            }
        }
        return out;
    }

    /** tooltip / 规则面板：同规则标的列表（点击打开图表） ✓ */
    private _showRuleSymbolsMenu(rule: { source?: string; key?: string;
            name?: string }): void {
        const symbols = this._ruleSymbols(rule);
        const itemsMap = this._heatmapItems();
        const items: MenuItem[] = [
            {
                label: `同规则标的（${symbols.length}）`
                    + (rule.name ? ` · ${rule.name}` : ''),
                disabled: true,
            },
            { label: '', separator: true },
            ...symbols.slice(0, 30).map((symbol): MenuItem => {
                const item = itemsMap.get(symbol) as unknown as
                    Record<string, unknown> | undefined;
                const name = String(item?.name || '');
                return {
                    label: `${symbol}${name ? ' · ' + name : ''}`,
                    title: '打开该标的图表',
                    run: () => this.options.onOpenSymbol?.(symbol, name),
                };
            }),
            ...(symbols.length > 30 ? [{
                label: `… 其余 ${symbols.length - 30} 个`, disabled: true,
            }] as MenuItem[] : []),
            { label: '', separator: true },
            {
                label: '只看该规则',
                run: () => this.applyRuleFilterFromAudit({
                    scope: rule.source, key: rule.key, name: rule.name,
                }),
            },
            {
                label: '高亮该规则标的',
                run: () => {
                    const count = this._highlightRuleSymbols(rule, '');
                    this.options.onToast?.('info',
                        `已高亮同规则 ${count} 个标的`);
                },
            },
            { label: '', separator: true },
            {
                label: `全部加入自选（${symbols.length}）`,
                title: '把该规则命中的全部标的加入自选',
                disabled: !symbols.length || !this.options.onBatchFavorite,
                run: () => {
                    this.options.onBatchFavorite?.(symbols);
                    this.options.onToast?.('info',
                        `已加入自选 ${symbols.length} 个标的`);
                },
            },
            ...((this.options.batchGroups?.() || []).length ? [{
                label: '加入自选分组…',
                title: '把该规则命中的全部标的加入一个自选分组',
                disabled: !symbols.length || !this.options.onBatchAddGroup,
                submenu: (this.options.batchGroups?.() || []).map(
                    (group): MenuItem => ({
                        label: group.label || group.id,
                        run: () => {
                            this.options.onBatchAddGroup?.(
                                group.id, symbols);
                            this.options.onToast?.('info',
                                `已把 ${symbols.length} 个标的加入分组：`
                                + `${group.label || group.id}`);
                        },
                    })),
            }] as MenuItem[] : []),
            { label: '', separator: true },
            {
                label: `批量 ${symbols.length} 个：+5% 上破预警`,
                title: '为同规则全部标的快速创建上破预警',
                disabled: !symbols.length,
                run: () => this._batchAddAlerts(symbols, 1.05, '上穿'),
            },
            {
                label: `批量 ${symbols.length} 个：-5% 下破预警`,
                title: '为同规则全部标的快速创建下破预警',
                disabled: !symbols.length,
                run: () => this._batchAddAlerts(symbols, 0.95, '下穿'),
            },
            {
                label: `发给 PI 分析（${symbols.length}）`,
                title: '把该规则命中的全部标的发给 PI 助手',
                disabled: !symbols.length,
                run: () => this._sendBatchToPi(symbols),
            },
        ];
        const x = typeof window !== 'undefined'
            ? Math.round(window.innerWidth / 2) : 100;
        const y = typeof window !== 'undefined'
            ? Math.round(window.innerHeight / 3) : 100;
        showMenu(x, y, items);
    }

    private _highlightRuleSymbols(rule: { source?: string; key?: string;
            name?: string }, _symbol: string): number {
        const symbols = this._ruleSymbols(rule);
        this.heatmapRuleMarked = new Set(symbols);
        this._applyHeatmapMarks();
        this.heatmap?.setGroups(this._visibleHeatmapGroups());
        this._saveHeatmapState();
        this._syncHeatmapStatusSuffixes();
        return symbols.length;
    }

    /** 供全局设置变更后同步通知免打扰徽标 ✓ */
    public setNotifyDndBadge(active: boolean, probe = false,
                             alert = false): void {
        const btn = this.heatmapNotifyButton;
        if (btn) {
            btn.textContent = active ? '通知●' : '通知';
            btn.title = active
                ? `通知中心（免打扰：${[probe ? '探测' : '',
                    alert ? '预警' : ''].filter(Boolean).join('+')}）`
                : '通知中心：探测通知 / 预警提示音 / 桌面通知 / 浏览器权限';
        }
        this._syncHeatmapStatusSuffixes();
    }

    /** 命令面板：只看当前规则（无上下文时提示先选标的 ✓） */
    public toggleOnlyHeatmapRule(): void {
        const ctx = this._currentHeatmapRuleContext();
        if (!ctx) {
            this.options.onToast?.('warning',
                '请先选择一个标的或启用规则筛选');
            return;
        }
        const active = this.heatmapRuleKeyFilter;
        if (active && active.scope === ctx.scope && active.key === ctx.key) {
            this._clearHeatmapRuleFilters();
            return;
        }
        this.applyRuleFilterFromAudit({
            scope: ctx.scope, key: ctx.key, name: ctx.name,
        });
    }

    /** 命令面板：高亮 / 取消高亮当前规则标的 ✓ */
    public toggleHighlightHeatmapRule(): void {
        const ctx = this._currentHeatmapRuleContext();
        if (!ctx) {
            this.options.onToast?.('warning',
                '请先选择一个标的或启用规则筛选');
            return;
        }
        const rule = { source: ctx.scope, key: ctx.key, name: ctx.name };
        const symbols = this._ruleSymbols(rule);
        const same = symbols.length > 0
            && symbols.every((item) => this.heatmapRuleMarked.has(item));
        if (same) {
            this._clearHeatmapRuleHighlight(true);
            return;
        }
        const count = this._highlightRuleSymbols(rule, '');
        this.options.onToast?.('info', `已高亮同规则 ${count} 个标的`);
    }

    public clearHeatmapRuleHighlightAll(): void {
        this._clearHeatmapRuleHighlight(true);
    }

    /** 命令面板 / 状态栏：当前规则上下文摘要（名称 / 命中数 / 高亮数） ✓ */
    public heatmapRuleContextSummary(): {
        name: string; scope: string; count: number;
        highlighted: number; only: boolean;
    } | null {
        const ctx = this._currentHeatmapRuleContext();
        if (!ctx) return null;
        const count = this._ruleSymbols({
            source: ctx.scope, key: ctx.key, name: ctx.name,
        }).length;
        return {
            name: ctx.name || ctx.key || ctx.scope,
            scope: ctx.scope, count,
            highlighted: this.heatmapRuleMarked.size,
            only: !!this.heatmapRuleKeyFilter,
        };
    }

    private _heatmapRuleShortcutHint(): string {
        return 'Shift+点击规则 只看 · Alt+点击规则 高亮';
    }

    private _currentHeatmapRuleContext(): { scope: string; key: string;
        name: string } | null {
        const keyFilter = this.heatmapRuleKeyFilter;
        if (keyFilter) {
            return { scope: keyFilter.scope, key: keyFilter.key,
                name: keyFilter.name || keyFilter.key };
        }
        if (this.heatmapRuleFilter) {
            return { scope: this.heatmapRuleFilter, key: '',
                name: this._heatmapRuleFilterLabel() };
        }
        const symbol = this.selectedSymbol
            || [...this.favorites][0] || '';
        if (!symbol) return null;
        const entry = this.heatmapRuleMap[symbol];
        const info = entry && typeof entry === 'object'
            ? entry as Record<string, unknown> : null;
        const scope = info
            ? String(info.source || '')
            : this._heatmapRuleSourceOf(symbol);
        const key = info ? String(info.key || '') : '';
        if (scope === 'market' && !key) {
            return { scope, key, name: '市场默认' };
        }
        return { scope, key, name: key || scope };
    }

    private _ruleTooltipClick(symbol: string,
            rule: { source?: string; key?: string; name?: string;
                pct?: number; ratio?: number }, event?: MouseEvent): void {
        const scope = String(rule?.source || '').toLowerCase();
        const key = String(rule?.key || '');
        if (event?.shiftKey) {
            const active = this.heatmapRuleKeyFilter;
            if (active && active.scope === scope && active.key === key) {
                this._clearHeatmapRuleFilters();
            } else {
                this.applyRuleFilterFromAudit({
                    scope, key,
                    name: String(rule?.name || key),
                });
            }
            return;
        }
        if (event?.altKey) {
            const symbols = this._ruleSymbols(rule);
            const same = symbols.length > 0
                && symbols.every((item) =>
                    this.heatmapRuleMarked.has(item));
            if (same) {
                this._clearHeatmapRuleHighlight(true);
            } else {
                const count = this._highlightRuleSymbols(rule, symbol);
                this.options.onToast?.('info',
                    `已高亮同规则 ${count} 个标的`);
            }
            return;
        }
        this._locateRuleAudit(symbol, rule);
    }

    private _pruneRuleMarked(): number {
        if (!this.heatmapRuleMarked.size) return 0;
        const valid = new Set<string>();
        for (const group of this.heatmapGroups) {
            for (const item of group.items || []) {
                const symbol = String(item?.symbol || '');
                if (symbol) valid.add(symbol);
            }
        }
        if (!valid.size) return 0;
        const before = this.heatmapRuleMarked.size;
        this.heatmapRuleMarked = new Set(
            [...this.heatmapRuleMarked].filter((symbol) => valid.has(symbol)));
        return before - this.heatmapRuleMarked.size;
    }

    private _visibleHeatmapCount(): number {
        return this._visibleHeatmapGroups().reduce(
            (sum, group) => sum + (group.items || []).length, 0);
    }

    private _heatmapRuleFilterLabel(): string {
        return this._heatmapRuleSourceLabels()[this.heatmapRuleFilter] || '';
    }

    private _showHeatmapRuleFilterMenu(anchor: HTMLElement): void {
        const counts = this._heatmapRuleCounts();
        if (!counts) return;
        const labels = this._heatmapRuleSourceLabels();
        const total = Object.values(counts).reduce<number>(
            (sum, value) => sum + (Number(value) || 0), 0);
        const items: MenuItem[] = [
            { label: '按规则来源筛选热力图', disabled: true },
            { label: '', separator: true },
        ];
        const ctx = this._currentHeatmapRuleContext();
        const summary = ctx ? this.heatmapRuleContextSummary() : null;
        if (ctx) {
            items.push({
                label: summary
                    ? `当前规则：${summary.name}（命中 ${summary.count} 个）`
                    : `当前规则：${ctx.name}`,
                title: 'Shift+点击规则 只看 · Alt+点击规则 高亮',
                disabled: true,
            });
            items.push({
                label: `同规则标的列表（命中 ${summary?.count || 0}）`,
                disabled: !(summary && summary.count > 0),
                run: () => this._showRuleSymbolsMenu({
                    source: ctx.scope, key: ctx.key, name: ctx.name,
                }),
            });
            items.push({
                label: `调整规则阈值 / 新建规则…（共 ${this.heatmapDeltaRules.length} 条）`,
                submenu: this._deltaRuleMenuItems(
                    [[0, '关闭'], [1, '1%'], [2, '2%'], [3, '3%'], [5, '5%']],
                    [[0, '关闭'], [2, '2倍'], [3, '3倍'], [5, '5倍'], [10, '10倍']]),
            });
            items.push({ label: '', separator: true });
        }
        items.push(
            {
                label: `全部来源（${total}）`,
                selected: !this.heatmapRuleFilter
                    && !this.heatmapRuleKeyFilter,
                run: () => this._clearHeatmapRuleFilters(),
            },
            ...(['market', 'industry', 'bucket', 'group'] as const).map(
                (key): MenuItem => ({
                    label: `${labels[key]}（${Number(counts[key] || 0)}）`,
                    title: key === 'market'
                        ? '未命中行业 / 分组 / 自选规则，按市场默认阈值'
                        : '只显示命中该来源规则的标的',
                    selected: this.heatmapRuleFilter === key
                        && !this.heatmapRuleKeyFilter,
                    run: () => this._setHeatmapRuleFilter(key),
                })),
            { label: '', separator: true },
            {
                label: `清除规则高亮（${this.heatmapRuleMarked.size}）`,
                disabled: !this.heatmapRuleMarked.size,
                run: () => this._clearHeatmapRuleHighlight(true),
            },
            {
                label: '清除筛选与高亮',
                disabled: !this.heatmapRuleFilter
                    && !this.heatmapRuleKeyFilter
                    && !this.heatmapRuleMarked.size,
                run: () => this._clearHeatmapRuleFilters(),
            },
            {
                label: '清除筛选（显示全部）',
                run: () => this._clearHeatmapRuleFilters(),
            },
        );
        showMenuBelow(anchor, items);
    }

    private _setHeatmapRuleFilter(
            filter: '' | 'market' | 'industry' | 'bucket' | 'group'): void {
        if (!filter) {
            this._clearHeatmapRuleFilters();
            return;
        }
        this.heatmapRuleFilter = filter;
        this.heatmapRuleKeyFilter = null;
        this.heatmapRuleMarked.clear();
        this.heatmap?.setGroups(this._visibleHeatmapGroups());
        this._applyHeatmapMarks();
        this._saveHeatmapState();
        this._syncHeatmapStatusSuffixes();
        this.options.onToast?.('info',
            `热力图仅显示：${this._heatmapRuleFilterLabel()}`
            + `（${this._visibleHeatmapCount()} 个标的）`);
    }

    private _clearHeatmapRuleFilters(): void {
        this.heatmapRuleFilter = '';
        this.heatmapRuleKeyFilter = null;
        this.heatmapRuleMarked.clear();
        this.heatmap?.setGroups(this._visibleHeatmapGroups());
        this._applyHeatmapMarks();
        this._saveHeatmapState();
        this._syncHeatmapStatusSuffixes();
        this.options.onToast?.('info', '已显示全部规则来源的标的');
    }

    /** 从审计日志点击规则项 → 切到热力图并只看命中该条规则的标的 ✓ */
    /** 从侧栏审计命中 chip 打开规则菜单（切换热力图视图 + 同规则标的列表）✓ */
    public openHeatmapRuleMenu(rule: Record<string, unknown>): void {
        this.setView('heatmap');
        this._showRuleSymbolsMenu({
            source: String(rule?.scope || rule?.source || ''),
            key: String(rule?.key || ''),
            name: String(rule?.name || ''),
        });
    }

    public applyRuleFilterFromAudit(rule: Record<string, unknown>): void {
        const scope = String(rule?.scope || '').toLowerCase();
        const key = String(rule?.key || '').trim();
        const name = String(rule?.name || key).trim();
        const scopeMap: Record<
            string, 'market' | 'industry' | 'bucket' | 'group'> = {
            market: 'market', industry: 'industry',
            bucket: 'bucket', group: 'group',
        };
        const filter = scopeMap[scope];
        this.setView('heatmap');
        if (filter) {
            this.heatmapRuleFilter = filter;
            this.heatmapRuleKeyFilter = key ? {
                scope: filter, key, name: name || key,
            } : null;
            this.heatmapRuleMarked.clear();
            this.heatmap?.setGroups(this._visibleHeatmapGroups());
            this._applyHeatmapMarks();
            this._saveHeatmapState();
            this._syncHeatmapStatusSuffixes();
        }
        this.options.onToast?.('info', key
            ? `已只看规则：${this._heatmapRuleSourceLabels()[filter || '']
                || scope} · ${name || key}`
                + `（${this._visibleHeatmapCount()} 个标的）`
            : `已按规则筛选：${this._heatmapRuleSourceLabels()[filter || '']
                || scope}${name ? ' · ' + name : ''}`);
    }

    private _syncHeatmapStatusSuffixes(): void {
        if (!this.heatmapStatus) return;
        let text = String(this.heatmapStatus.textContent || '');
        text = text.replace(/ · 免打扰中[^·]*$/, '')
            .replace(/ · 已应用模板：[\s\S]*$/, '')
            .replace(/ · 仅看[\s\S]*$/, '')
            .replace(/ · 已高亮规则[\s\S]*$/, '')
            .replace(/ · Shift\+点击规则[\s\S]*$/, '')
            .replace(/ · 点击打开规则面板[\s\S]*$/, '');
        if (this.heatmapRuleKeyFilter) {
            const keyFilter = this.heatmapRuleKeyFilter;
            text += ` · 仅看规则：${keyFilter.name || keyFilter.key}`
                + `(${this._visibleHeatmapCount()})`;
        } else if (this.heatmapRuleFilter) {
            text += ` · 仅看${this._heatmapRuleFilterLabel()}`
                + `(${this._visibleHeatmapCount()})`;
        }
        if (this.heatmapRuleMarked.size) {
            text += ` · 已高亮规则 ${this.heatmapRuleMarked.size} 个标的`;
        }
        if (this.heatmapAppliedTemplate) {
            text += ` · 已应用模板：${this.heatmapAppliedTemplate}`;
        }
        if (this.heatmapRuleKeyFilter || this.heatmapRuleFilter
            || this.heatmapRuleMarked.size) {
            text += ` · ${this._heatmapRuleShortcutHint()}`;
        }
        const ruleCounts = this._heatmapRuleCounts();
        const hasRules = !!ruleCounts
            && Object.values(ruleCounts).some(
                (value) => Number(value || 0) > 0);
        if (hasRules) {
            text += ' · 点击打开规则面板';
            this.heatmapStatus.title =
                '点击打开规则面板（Shift+点击规则 只看 / Alt+点击规则 高亮）';
        }
        const dndKinds: string[] = [];
        if (this._inNotifyDndFor('probe')) dndKinds.push('探测');
        if (this._inNotifyDndFor('alert')) dndKinds.push('预警');
        if (dndKinds.length) {
            text += ` · 免打扰中(${dndKinds.join('+')})`;
        }
        const notifyBtn = this.heatmapNotifyButton;
        if (notifyBtn) {
            notifyBtn.textContent = dndKinds.length ? '通知●' : '通知';
            notifyBtn.title = dndKinds.length
                ? `通知中心（当前处于免打扰：${dndKinds.join('+')}）`
                : '通知中心：探测通知 / 预警提示音 / 桌面通知 / 浏览器权限';
        }
        this.heatmapStatus.textContent = text;
        this._syncHeatmapRuleChip();
        this._syncHeatmapTemplateUndoButton();
    }

    private _syncHeatmapRuleChip(): void {
        const chip = this.heatmapRuleChip;
        if (chip) {
            const keyFilter = this.heatmapRuleKeyFilter;
            const active = !!(keyFilter || this.heatmapRuleFilter);
            chip.style.display = active ? '' : 'none';
            chip.classList.toggle('on', active);
            if (active) {
                chip.textContent = keyFilter
                    ? `仅看规则：${keyFilter.name || keyFilter.key}`
                        + `(${this._visibleHeatmapCount()}) ✕`
                    : `仅看：${this._heatmapRuleFilterLabel()}`
                        + `(${this._visibleHeatmapCount()}) ✕`;
            }
        }
        const highlightChip = this.heatmapRuleHighlightChip;
        if (!highlightChip) return;
        const count = this.heatmapRuleMarked.size;
        if (!count) this.heatmapRuleClearArm = 0;
        highlightChip.style.display = count ? '' : 'none';
        highlightChip.classList.toggle('on', count > 0);
        highlightChip.textContent = count
            ? (this.heatmapRuleClearArm === count
                ? `确认清除 ${count} 个高亮？`
                : `已高亮 ${count} 个标的 ✕`)
            : '';
    }

    private _clearHeatmapRuleHighlight(force = false): void {
        const count = this.heatmapRuleMarked.size;
        if (!count) return;
        if (!force && count >= 3 && this.heatmapRuleClearArm !== count) {
            this.heatmapRuleClearArm = count;
            this._syncHeatmapRuleChip();
            this.options.onToast?.('info',
                `再次点击确认清除 ${count} 个高亮标的`);
            if (this.heatmapRuleClearTimer !== undefined) {
                window.clearTimeout(this.heatmapRuleClearTimer);
            }
            this.heatmapRuleClearTimer = window.setTimeout(() => {
                this.heatmapRuleClearArm = 0;
                this._syncHeatmapRuleChip();
            }, 4000);
            return;
        }
        this.heatmapRuleClearArm = 0;
        if (this.heatmapRuleClearTimer !== undefined) {
            window.clearTimeout(this.heatmapRuleClearTimer);
            this.heatmapRuleClearTimer = undefined;
        }
        this.heatmapRuleMarked.clear();
        this._applyHeatmapMarks();
        this.heatmap?.setGroups(this._visibleHeatmapGroups());
        this._saveHeatmapState();
        this._syncHeatmapStatusSuffixes();
        this.options.onToast?.('info', '已清除规则高亮');
    }

    private _syncHeatmapTemplateUndoButton(): void {
        const button = this.heatmapTemplateUndoButton;
        if (!button) return;
        const stack = this.heatmapTemplateUndoStack;
        const undo = stack.length ? stack[stack.length - 1] : null;
        button.style.display = undo ? '' : 'none';
        button.classList.toggle('on', !!undo);
        if (undo) {
            button.textContent = `撤销模板：${undo.name}`
                + (stack.length > 1 ? ` (${stack.length})` : '') + ' ✕';
            const names = stack.slice().reverse().map(
                (item, index) => `${index + 1}. ${item.name}`);
            button.title = `撤销上一次模板应用（共 ${stack.length} 步可撤销）`
                + (names.length ? '\n' + names.join('\n') : '');
        }
    }

    private _templateUndoLimit(): number {
        return [3, 5, 10].includes(this.heatmapTemplateUndoLimit)
            ? this.heatmapTemplateUndoLimit : 5;
    }

    private _setTemplateUndoLimit(limit: number): void {
        if (![3, 5, 10].includes(limit)) return;
        this.heatmapTemplateUndoLimit = limit;
        if (this.heatmapTemplateUndoStack.length > limit) {
            this.heatmapTemplateUndoStack =
                this.heatmapTemplateUndoStack.slice(-limit);
            this._persistTemplateUndo();
            this._syncHeatmapStatusSuffixes();
        }
        this.options.onHeatmapSettingChange?.(
            'quote_heatmap_template_undo_limit', limit);
        this.options.onToast?.('info', `模板撤销栈容量已设为 ${limit} 步`);
    }

    private _normalizeTemplateUndoStack(raw: unknown): Array<{
        templateId: string;
        name: string;
        appliedTemplate: string;
        limit_mb: number;
        policy: Record<string, { keep_minutes: number; max_mb: number }>;
        context: Record<string, string>;
    }> {
        if (!Array.isArray(raw)) return [];
        const out: Array<{
            templateId: string;
            name: string;
            appliedTemplate: string;
            limit_mb: number;
            policy: Record<string, { keep_minutes: number; max_mb: number }>;
            context: Record<string, string>;
        }> = [];
        const limit = this._templateUndoLimit();
        for (const item of raw.slice(-limit)) {
            if (!item || typeof item !== 'object') continue;
            const src = item as Record<string, any>;
            const policySrc = (src.policy && typeof src.policy === 'object')
                ? src.policy as Record<string, any> : {};
            const policy: Record<string, {
                keep_minutes: number; max_mb: number;
            }> = {};
            for (const key of ['CN', 'HK', 'US']) {
                const p = (policySrc[key] && typeof policySrc[key] === 'object')
                    ? policySrc[key] as Record<string, any> : {};
                const keep = Number(p.keep_minutes);
                const mb = Number(p.max_mb);
                policy[key] = {
                    keep_minutes: Number.isFinite(keep) && keep > 0
                        ? Math.min(240, keep) : 60,
                    max_mb: Number.isFinite(mb) && mb > 0
                        ? Math.min(64, mb) : 2,
                };
            }
            const ctxSrc = (src.context && typeof src.context === 'object')
                ? src.context as Record<string, unknown> : {};
            const context: Record<string, string> = {};
            for (const key of ['source', 'scheme', 'group', 'metric',
                'scope']) {
                const value = String(ctxSrc[key] || '').slice(0, 40);
                if (value) context[key] = value;
            }
            out.push({
                templateId: String(src.templateId || src.template_id
                    || '').slice(0, 64),
                name: String(src.name || '模板').slice(0, 40),
                appliedTemplate: String(src.appliedTemplate || '').slice(0, 80),
                limit_mb: Math.round(Number(src.limit_mb) || 8),
                policy,
                context,
            });
        }
        return out.slice(-limit);
    }

    private _persistTemplateUndo(): void {
        this.options.onHeatmapSettingChange?.(
            'quote_heatmap_template_undo',
            this.heatmapTemplateUndoStack.slice(
                -this._templateUndoLimit()).map((item) => ({
                ...item,
                policy: Object.fromEntries(
                    Object.entries(item.policy).map(
                        ([market, value]) => [market, { ...value }])),
                context: { ...item.context },
            })));
    }

    private _heatmapTemplateContext(): Record<string, string> {
        return {
            source: this.heatmapSource,
            scheme: this.heatmapScheme,
            group: this.heatmapGroup,
            metric: this.heatmapMetric,
            scope: this.heatmapScope,
        };
    }

    private _snapshotTemplateContextTag(
            template: Record<string, any>): string {
        const ctx = template?.context;
        if (!ctx || typeof ctx !== 'object') return '';
        const src = ctx as Record<string, unknown>;
        const parts: string[] = [];
        const scheme = String(src.scheme || '');
        if (scheme) parts.push(scheme === 'tv' ? '绿涨红跌' : '红涨绿跌');
        const group = String(src.group || '');
        if (group) {
            const labels: Record<string, string> = {
                auto: '自动分组', industry: '行业', concept: '概念',
                region: '地区', cap: '市值档', exchange: '交易所',
                variety: '品种', none: '不分',
            };
            parts.push(labels[group] || group);
        }
        const metric = String(src.metric || '');
        if (metric === 'amount_delta') parts.push('区间成交额');
        else if (metric === 'volume') parts.push('成交量');
        else if (metric === 'cap') parts.push('市值');
        else if (metric === 'equal') parts.push('等权');
        const source = String(src.source || '');
        if (source && source !== 'auto') {
            const sourceLabels: Record<string, string> = {
                eastmoney: '东财', tencent: '腾讯', sina: '新浪',
            };
            parts.push(sourceLabels[source] || source);
        }
        const scope = String(src.scope || '');
        if (scope && scope !== 'all') {
            const scopeLabels: Record<string, string> = {
                favorites: '自选', positions: '持仓', table: '表格筛选',
                screener: '筛选结果',
            };
            parts.push(scopeLabels[scope] || scope);
        }
        return parts.slice(0, 3).join('·');
    }

    private _snapshotTemplateContextDiff(template: Record<string, any>):
            Array<{ label: string; from: string; to: string }> {
        const raw = template?.context;
        if (!raw || typeof raw !== 'object') return [];
        const ctx = raw as Record<string, unknown>;
        const schemeLabels: Record<string, string> = {
            cn: '红涨绿跌', tv: '绿涨红跌',
        };
        const groupLabels: Record<string, string> = {
            auto: '自动分组', industry: '行业', concept: '概念',
            region: '地区', cap: '市值档', exchange: '交易所',
            variety: '品种', none: '不分',
        };
        const metricLabels: Record<string, string> = {
            amount: '成交额', amount_delta: '区间成交额',
            volume: '成交量', cap: '市值', equal: '等权',
        };
        const sourceLabels: Record<string, string> = {
            auto: '自动', eastmoney: '东财', tencent: '腾讯', sina: '新浪',
        };
        const scopeLabels: Record<string, string> = {
            all: '全部', favorites: '自选', positions: '持仓',
            table: '表格筛选', screener: '筛选结果',
        };
        const diffs: Array<{ label: string; from: string; to: string }> = [];
        const add = (label: string, from: string, to: string): void => {
            if (from !== to) diffs.push({ label, from, to });
        };
        const scheme = String(ctx.scheme || '') === 'tv' ? 'tv' : 'cn';
        add('配色', schemeLabels[this.heatmapScheme] || this.heatmapScheme,
            schemeLabels[scheme] || scheme);
        const group = String(ctx.group || 'auto');
        add('分组', groupLabels[this.heatmapGroup] || this.heatmapGroup,
            groupLabels[group] || group);
        const metric = String(ctx.metric || 'amount');
        add('大小指标', metricLabels[this.heatmapMetric] || this.heatmapMetric,
            metricLabels[metric] || metric);
        const source = String(ctx.source || 'auto');
        add('数据源', sourceLabels[this.heatmapSource] || this.heatmapSource,
            sourceLabels[source] || source);
        const scope = String(ctx.scope || 'all');
        add('范围', scopeLabels[this.heatmapScope] || this.heatmapScope,
            scopeLabels[scope] || scope);
        return diffs;
    }

    private _confirmSnapshotTemplateContext(
            template: Record<string, any>): void {
        const diffs = this._snapshotTemplateContextDiff(template);
        const name = String(template.name || '模板');
        if (!diffs.length) {
            this._applySnapshotTemplate(template, true);
            return;
        }
        const items: MenuItem[] = [
            { label: `应用模板：${name}`, disabled: true },
            { label: `将修改 ${diffs.length} 项上下文`, disabled: true },
            { label: '', separator: true },
            ...diffs.map((diff): MenuItem => ({
                label: `${diff.label}：${diff.from} → ${diff.to}`,
                disabled: true,
            })),
            { label: '', separator: true },
            {
                label: '确认应用（策略 + 上下文）',
                run: () => this._applySnapshotTemplate(template, true),
            },
            {
                label: '仅应用策略',
                run: () => this._applySnapshotTemplate(template, false),
            },
            {
                label: '取消',
                run: () => undefined,
            },
        ];
        const x = typeof window !== 'undefined'
            ? Math.round(window.innerWidth / 2) : 100;
        const y = typeof window !== 'undefined'
            ? Math.round(window.innerHeight / 3) : 100;
        showMenu(x, y, items);
    }

    private _showBatchMenu(anchor: HTMLElement): void {
        const symbols = [...this.selectedSymbols];
        if (!symbols.length) {
            this.options.onToast?.('info',
                '先用 Ctrl / Shift 在热力图或表格里多选标的');
            return;
        }
        const groups = this.options.batchGroups?.() || [];
        const items: MenuItem[] = [
            {
                label: `加入自选（${symbols.length}）`,
                run: () => this.options.onBatchFavorite?.(symbols),
            },
            {
                label: '从自选移除',
                run: () => this.options.onBatchUnfavorite?.(symbols),
            },
        ];
        if (groups.length) {
            items.push({
                label: '加入自选分组',
                submenu: groups.map((group) => ({
                    label: group.label || group.id,
                    run: () => this.options.onBatchAddGroup?.(
                        group.id, symbols),
                })),
            });
            items.push({
                label: '从自选分组移除',
                submenu: groups.map((group) => ({
                    label: group.label || group.id,
                    run: () => this.options.onBatchRemoveGroup?.(
                        group.id, symbols),
                })),
            });
        }
        items.push(
            { label: '发给 PI 助手', run: () => this._sendBatchToPi(symbols) },
            {
                label: '批量 +5% 上破预警',
                run: () => this._batchAddAlerts(symbols, 1.05, '上穿'),
            },
            {
                label: '批量 -5% 下破预警',
                run: () => this._batchAddAlerts(symbols, 0.95, '下穿'),
            },
            {
                label: '清空选择', separator: true,
                run: () => this.grid.select(null),
            },
        );
        showMenuBelow(anchor, items);
    }

    private _sendBatchToPi(symbols: string[]): void {
        const map = this._heatmapItems();
        const lines = ['请分析下面这批标的（来自行情热力图多选）：'];
        for (const symbol of symbols.slice(0, 80)) {
            const item = map.get(symbol);
            const chg = Number(item?.chg_pct ?? 0) || 0;
            lines.push(`- ${symbol}${item?.name ? ` ${item.name}` : ''}`
                + ` ${chg >= 0 ? '+' : ''}${chg.toFixed(2)}%`);
        }
        if (symbols.length > 80) lines.push(`（其余 ${symbols.length - 80} 个已省略）`);
        if (this.options.onSendToPi) this.options.onSendToPi(lines.join('\n'));
        else { try { void navigator.clipboard?.writeText(lines.join('\n')); } catch { /* ignore */ } }
    }

    private _batchAddAlerts(symbols: string[], factor = 1.05,
                           cross = '上穿'): void {
        const map = this._heatmapItems();
        let created = 0;
        const label = factor >= 1 ? '+5% 上破' : '-5% 下破';
        for (const symbol of symbols) {
            const item = map.get(symbol);
            const last = Number((item as unknown as { last?: number })?.last || 0);
            if (!last || last <= 0) continue;
            const name = String(item?.name || symbol);
            this.options.onAddAlert?.(symbol, {
                symbol,
                price: Number((last * factor).toFixed(4)),
                cross,
                action: 'none',
                message: `热力图批量：${name} ${label}`,
            });
            created += 1;
        }
        this.options.onToast?.('info', `已创建 ${created} 条 ${label}预警`);
    }

    private _heatmapGroupMenu(name: string, event: MouseEvent): void {
        const group = this.heatmapGroups.find((item) => item.name === name);
        const symbols = (group?.items || []).map((item) => item.symbol)
            .filter(Boolean);
        const items: MenuItem[] = [];
        items.push({
            label: `按该分组打开高级筛选（${symbols.length}）`,
            run: () => this.options.onOpenScreener?.({
                ...this.filter, symbols: symbols.slice(0, 3000),
            }),
        });
        items.push({
            label: '把该分组加入自选',
            run: () => this.options.onBatchFavorite?.(symbols),
        });
        const currentRule = this.heatmapDeltaRules.find(
            (rule) => rule.scope === 'bucket' && rule.key === name);
        const ruleMenu: MenuItem[] = [];
        if (currentRule) {
            const pctText = currentRule.pct > 0
                ? `${currentRule.pct}%` : '关';
            const ratioText = currentRule.ratio > 0
                ? `${currentRule.ratio}倍` : '关';
            ruleMenu.push({
                label: `当前：涨 ${pctText} / 放量 ${ratioText}`,
                disabled: true,
            });
        }
        for (const [pct, ratio, text] of [
            [2, 3, '2% / 3倍'], [1, 2, '1% / 2倍'],
            [3, 5, '3% / 5倍'], [0, 0, '关闭'],
        ] as Array<[number, number, string]>) {
            ruleMenu.push({
                label: `设为 ${text}`,
                run: () => {
                    this._setDeltaRule('bucket', name, pct, ratio, name);
                    this.options.onToast?.('info',
                        `分组「${name}」区间阈值已更新`);
                },
            });
        }
        if (currentRule) {
            ruleMenu.push({ label: '', separator: true });
            ruleMenu.push({
                label: '删除分组阈值',
                run: () => this._removeDeltaRule('bucket', name),
            });
        }
        items.push({
            label: '为当前分组设置阈值',
            title: '将该热力图分组单独设置区间涨跌幅 / 放量阈值',
            submenu: ruleMenu,
        });
        showMenu(event.clientX, event.clientY, items);
    }

    /** 从筛选结果回填热力图 ✓ */
    setScreenerSymbols(symbols: string[],
                       spec?: Record<string, unknown>): void {
        this.heatmapScreenerSymbols = (symbols || [])
            .map((item) => String(item)).filter(Boolean).slice(0, 3000);
        if (spec && typeof spec === 'object') {
            this.heatmapScreenerSpec = { ...spec };
        }
        this._syncRerunButton();
        this.heatmapScope = 'screener';
        if (this.heatmapScopeSelect) {
            this.heatmapScopeSelect.value = 'screener';
        }
        this.heatmapDrill = [];
        this._renderHeatmapCrumb();
        this._saveHeatmapState();
        if (this.view === 'heatmap') {
            this._emitHeatmap(true);
            this.heatmapStatus.textContent = '热力图：加载筛选结果…';
        } else {
            this.setView('heatmap');
        }
    }

    private _syncRerunButton(): void {
        const button = this.heatmapRerunButton;
        if (!button) return;
        button.style.display = this.heatmapScreenerSpec ? '' : 'none';
    }

    private _syncChipsSelection(): void {
        const mark = (row: HTMLDivElement | null | undefined,
                      current: string): void => {
            if (!row) return;
            row.querySelectorAll<HTMLElement>('.desk-chip').forEach(
                (node) => {
                    node.classList.toggle('on',
                        String(node.dataset.key || '') === current);
                });
        };
        mark(this.categoryRow, String(this.filter.market || ''));
        mark(this.typeRow, String(this.filter.type || ''));
        mark(this.exchangeRow, String(this.filter.exchange || ''));
    }

    private _currentSourceMarket(): 'CN' | 'HK' | 'US' {
        const market = String(this.filter.market || '').toLowerCase();
        const type = String(this.filter.type || '').toUpperCase();
        const exchange = String(this.filter.exchange || '').toUpperCase();
        if (market === 'stocks' || type === 'STOCK'
            || type === 'STOCK_HK' || type === 'STOCK_US') {
            if (exchange === 'HK' || exchange === 'HKEX') return 'HK';
            if (['US', 'NASDAQ', 'NYSE', 'AMEX'].includes(exchange)) {
                return 'US';
            }
            return 'CN';
        }
        if (exchange === 'HK' || exchange === 'HKEX') return 'HK';
        if (['US', 'NASDAQ', 'NYSE', 'AMEX'].includes(exchange)) return 'US';
        return 'CN';
    }

    private _syncDeltaAlertSelects(): void {
        const key = this._currentSourceMarket();
        const item = this.heatmapDeltaAlerts[key] || { pct: 0, ratio: 0 };
        this.heatmapDeltaAlert = Number(item.pct) || 0;
        this.heatmapDeltaAmountRatio = Number(item.ratio) || 0;
        if (this.heatmapDeltaAlertSelect) {
            const value = String(this.heatmapDeltaAlert);
            this.heatmapDeltaAlertSelect.value =
                ['0', '1', '2', '3', '5'].includes(value) ? value : '0';
        }
        if (this.heatmapDeltaRatioSelect) {
            const value = String(this.heatmapDeltaAmountRatio);
            this.heatmapDeltaRatioSelect.value =
                ['0', '2', '3', '5', '10'].includes(value) ? value : '0';
        }
    }

    private _setDeltaThreshold(market: string, kind: 'pct' | 'ratio',
                               value: number): void {
        const key = String(market || 'CN').toUpperCase();
        const base = this.heatmapDeltaAlerts[key] || { pct: 0, ratio: 0 };
        this.heatmapDeltaAlerts[key] = {
            pct: kind === 'pct' ? value : base.pct,
            ratio: kind === 'ratio' ? value : base.ratio,
        };
        this._syncDeltaAlertSelects();
        this._saveHeatmapState();
        this._emitHeatmap(true);
        this.heatmapStatus.textContent = '热力图：计算区间变化…';
    }

    private _showDeltaAlertMenu(anchor: HTMLElement): void {
        const markets: Array<[string, string]> = [
            ['CN', 'A股'], ['HK', '港股'], ['US', '美股'],
        ];
        const pctOptions: Array<[number, string]> = [
            [0, '关闭'], [1, '1%'], [2, '2%'], [3, '3%'], [5, '5%'],
        ];
        const ratioOptions: Array<[number, string]> = [
            [0, '关闭'], [2, '2倍'], [3, '3倍'], [5, '5倍'], [10, '10倍'],
        ];
        const items: MenuItem[] = [];
        for (const [key, label] of markets) {
            const cur = this.heatmapDeltaAlerts[key] || { pct: 0, ratio: 0 };
            const pctText = cur.pct > 0 ? `${cur.pct}%` : '关';
            const ratioText = cur.ratio > 0 ? `${cur.ratio}倍` : '关';
            items.push({
                label: `${label}：涨 ${pctText} / 放量 ${ratioText}`,
                submenu: [
                    ...pctOptions.map(([value, text]) => ({
                        label: `涨跌幅 ${text}`,
                        selected: Number(cur.pct) === value,
                        run: () => {
                            this._setDeltaThreshold(key, 'pct', value);
                            this.options.onToast?.('info',
                                `${label} 区间涨跌幅阈值已更新`);
                        },
                    })),
                    { label: '', separator: true },
                    ...ratioOptions.map(([value, text]) => ({
                        label: `放量 ${text}`,
                        selected: Number(cur.ratio) === value,
                        run: () => {
                            this._setDeltaThreshold(key, 'ratio', value);
                            this.options.onToast?.('info',
                                `${label} 放量阈值已更新`);
                        },
                    })),
                    { label: '', separator: true },
                    {
                        label: '自定义阈值…',
                        title: '输入 涨跌幅% / 放量倍数（0~20，0 表示关闭）',
                        run: () => this._promptCustomThreshold(
                            `${label} 自定义阈值`,
                            Number(cur.pct) || 0, Number(cur.ratio) || 0,
                            (pct, ratio) => {
                                this._setDeltaThreshold(key, 'pct', pct);
                                this._setDeltaThreshold(key, 'ratio', ratio);
                                this.options.onToast?.('info',
                                    `${label} 区间阈值已更新`);
                            }),
                    },
                ],
            });
        }
        items.push({ label: '', separator: true });
        items.push({
            label: `分组 / 行业规则（${this.heatmapDeltaRules.length}）`,
            title: '自选分组 / 行业单独设置区间阈值（优先于市场阈值）',
            submenu: this._deltaRuleMenuItems(pctOptions, ratioOptions),
        });
        items.push({
            label: '生效规则来源',
            title: '查看各规则命中标的数（市场 → 行业 → 当前分组 → 自选分组）',
            submenu: this._deltaRuleMetaMenuItems(anchor),
        });
        items.push({ label: '', separator: true });
        items.push({
            label: '导入规则 JSON…',
            title: '从 JSON 批量导入分组 / 行业区间规则',
            run: () => this._importDeltaRules(),
        });
        items.push({
            label: '导出规则 JSON',
            title: '把全部分组 / 行业区间规则导出为 JSON',
            run: () => this._exportDeltaRules(),
        });
        items.push({
            label: '复制规则 JSON',
            title: '把分组 / 行业区间规则 JSON 复制到剪贴板',
            run: () => this._copyDeltaRulesJson(),
        });
        showMenuBelow(anchor, items);
    }

    private _ruleScopeOf(value: unknown): 'group' | 'industry' | 'bucket' {
        const scope = String(value || '').toLowerCase();
        return scope === 'industry' || scope === 'bucket'
            ? scope : 'group';
    }

    private _normalizeDeltaRules(
            raw: unknown
            ): Array<{ scope: 'group' | 'industry' | 'bucket'; key: string;
                      pct: number; ratio: number }> {
        if (!Array.isArray(raw)) return [];
        const out: Array<{ scope: 'group' | 'industry' | 'bucket';
                           key: string; pct: number; ratio: number }> = [];
        for (const item of raw.slice(0, 50)) {
            if (!item || typeof item !== 'object') continue;
            const src = item as Record<string, any>;
            const scope = this._ruleScopeOf(src.scope);
            const key = String(src.key || '').trim().slice(0, 80);
            if (!key) continue;
            const pct = Number(src.pct);
            const ratio = Number(src.ratio);
            out.push({
                scope,
                key,
                pct: Number.isFinite(pct) && pct >= 0 && pct <= 20 ? pct : 0,
                ratio: Number.isFinite(ratio) && ratio >= 0 && ratio <= 20
                    ? ratio : 0,
            });
        }
        return out;
    }

    private _deltaRulesExportText(): string {
        return JSON.stringify({
            schema: 'minibt.heatmap.delta_rules',
            version: 1,
            exported_at: new Date().toISOString(),
            rules: this.heatmapDeltaRules.map((rule) => ({ ...rule })),
        }, null, 2);
    }

    private _copyDeltaRulesJson(): void {
        if (!this.heatmapDeltaRules.length) {
            this.options.onToast?.('warning', '还没有分组 / 行业区间规则');
            return;
        }
        try {
            void navigator.clipboard?.writeText(this._deltaRulesExportText());
            this.options.onToast?.('info', '规则 JSON 已复制到剪贴板');
        } catch {
            this.options.onToast?.('warning', '复制失败，请用导出规则 JSON');
        }
    }

    private _exportDeltaRules(): void {
        if (!this.heatmapDeltaRules.length) {
            this.options.onToast?.('warning', '还没有分组 / 行业区间规则');
            return;
        }
        const now = new Date();
        const pad = (value: number) => String(value).padStart(2, '0');
        const stamp = `${now.getFullYear()}${pad(now.getMonth() + 1)}`
            + `${pad(now.getDate())}-${pad(now.getHours())}`
            + `${pad(now.getMinutes())}${pad(now.getSeconds())}`;
        const text = this._deltaRulesExportText();
        if (this.options.onExportCsv) {
            this.options.onExportCsv(
                `heatmap-delta-rules-${stamp}.json`, text);
            this.options.onToast?.('success',
                `已导出 ${this.heatmapDeltaRules.length} 条区间规则`);
        } else {
            try {
                void navigator.clipboard?.writeText(text);
                this.options.onToast?.('info', '规则 JSON 已复制到剪贴板');
            } catch { /* ignore */ }
        }
    }

    private _mergeDeltaRules(incoming: Array<{
        scope: 'group' | 'industry' | 'bucket'; key: string;
        pct: number; ratio: number;
    }>, strategy: 'overwrite' | 'skip' | 'rename' = 'overwrite',
        rename?: { prefix?: string; suffix?: string }): number {
        const prefix = rename?.prefix === undefined
            ? '' : String(rename.prefix);
        const suffix = rename?.suffix === undefined
            ? ' (导入)' : String(rename.suffix);
        const merged = [...this.heatmapDeltaRules];
        let added = 0;
        for (const rule of incoming) {
            const index = merged.findIndex(
                (item) => item.scope === rule.scope && item.key === rule.key);
            if (index >= 0) {
                if (strategy === 'skip') continue;
                if (strategy === 'rename') {
                    const base = (prefix || suffix)
                        ? `${prefix}${rule.key}${suffix}`
                        : `${rule.key} (导入)`;
                    let key = base;
                    let seq = 2;
                    while (merged.some((item) => item.scope === rule.scope
                            && item.key === key)) {
                        key = `${prefix || ''}${rule.key}${
                            suffix || ' (导入)'} ${seq++}`;
                    }
                    merged.push({ ...rule, key });
                    added += 1;
                    continue;
                }
                merged[index] = { ...rule };
            } else {
                merged.push({ ...rule });
                added += 1;
            }
        }
        this.heatmapDeltaRules = merged.slice(0, 50);
        return added;
    }

    private _pickJsonFile(
            onText: (text: string, fileName?: string) => void): void {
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
                onText(String(reader.result || ''), String(file.name || ''));
            };
            reader.onerror = () => {
                input.remove();
                this.options.onToast?.('error', '读取 JSON 文件失败');
            };
            reader.readAsText(file);
        });
        document.body.appendChild(input);
        input.click();
    }

    private _importDeltaRules(): void {
        this._pickJsonFile((text) => this._importDeltaRulesText(text));
    }

    private _importDeltaRulesText(text: string): void {
        let parsed: unknown;
        try {
            parsed = JSON.parse(text);
        } catch {
            this.options.onToast?.('warning', '规则 JSON 解析失败');
            return;
        }
        const record = parsed && typeof parsed === 'object'
            ? parsed as Record<string, any> : null;
        const raw = Array.isArray(parsed)
            ? parsed
            : (record && Array.isArray(record.rules)
                ? record.rules
                : (record && Array.isArray(record.delta_rules)
                    ? record.delta_rules : []));
        const incoming = this._normalizeDeltaRules(raw);
        if (!incoming.length) {
            this.options.onToast?.('warning', '规则文件中没有可用规则');
            return;
        }
        this._showDeltaRuleImportPreview(incoming);
    }

    /** 导入区间规则预览：新增 / 覆盖（同名 scope+key）先确认再合并
     *  同名冲突可选「覆盖 / 跳过 / 重命名后导入」✓ */
    private _showDeltaRuleImportPreview(incoming: Array<{
        scope: 'group' | 'industry' | 'bucket'; key: string;
        pct: number; ratio: number;
    }>): void {
        const existing = new Map(this.heatmapDeltaRules.map(
            (rule) => [`${rule.scope}:${rule.key}`, rule]));
        const added: string[] = [];
        const overwritten: string[] = [];
        const seen = new Set<string>();
        const textOf = (rule: { pct: number; ratio: number }): string =>
            `涨 ${rule.pct > 0 ? `${rule.pct}%` : '关'}`
            + ` / 放量 ${rule.ratio > 0 ? `${rule.ratio}倍` : '关'}`;
        for (const rule of incoming) {
            const key = `${rule.scope}:${rule.key}`;
            if (seen.has(key)) continue;
            seen.add(key);
            const label = (rule.scope === 'industry' ? '行业'
                : (rule.scope === 'bucket' ? '当前分组' : '自选分组'))
                + `·${rule.key}`;
            const old = existing.get(key);
            if (old) {
                overwritten.push(`${label}：${textOf(old)} → ${textOf(rule)}`);
            } else {
                added.push(`${label}：${textOf(rule)}`);
            }
        }
        const lines = [
            `共 ${incoming.length} 条：新增 ${added.length} 条`
                + ` / 覆盖 ${overwritten.length} 条`,
            ...(added.length ? ['新增：', ...added.slice(0, 8)] : []),
            ...(overwritten.length
                ? ['覆盖：', ...overwritten.slice(0, 8)] : []),
        ];
        const overlay = document.createElement('div');
        overlay.className = 'desk-rule-import-overlay';
        overlay.style.cssText = 'position:fixed;inset:0;z-index:13000;'
            + 'background:rgba(0,0,0,.45);display:flex;'
            + 'align-items:center;justify-content:center;';
        const box = document.createElement('div');
        box.className = 'desk-rule-import-dialog';
        box.style.cssText = 'min-width:360px;max-width:560px;padding:14px;'
            + 'border-radius:10px;background:var(--desk-panel,#161a20);'
            + 'color:var(--desk-text,#d8d9db);'
            + 'border:1px solid var(--desk-border,#262c36);'
            + 'font-size:12.5px;';
        const title = document.createElement('div');
        title.textContent = '导入区间规则预览';
        title.style.cssText = 'font-weight:600;margin-bottom:6px;';
        const summary = document.createElement('div');
        summary.className = 'desk-rule-import-summary';
        summary.textContent = lines.join('\n');
        summary.style.cssText = 'opacity:.85;font-size:11.5px;'
            + 'white-space:pre-wrap;margin-bottom:8px;';
        box.append(title, summary);
        let strategy: 'overwrite' | 'skip' | 'rename'
            = this.deltaRuleImportStrategy;
        let renameRow: HTMLDivElement | null = null;
        let renamePrefix = '';
        let renameSuffix = ' (导入)';
        if (overwritten.length) {
            const bar = document.createElement('div');
            bar.className = 'desk-rule-import-strategy';
            bar.style.cssText = 'display:flex;flex-wrap:wrap;gap:10px;'
                + 'margin-bottom:10px;';
            const options: Array<[
                'overwrite' | 'skip' | 'rename', string, string,
            ]> = [
                ['overwrite', '覆盖同名规则', '用导入值替换已有同名规则'],
                ['skip', '跳过同名规则', '保留已有规则，只导入新规则'],
                ['rename', '重命名后导入', '保留已有规则，导入项自动改名'],
            ];
            for (const [value, labelText, tip] of options) {
                const label = document.createElement('label');
                label.className = 'desk-rule-import-strategy-item';
                label.title = tip;
                label.style.cssText = 'display:flex;align-items:center;'
                    + 'gap:4px;cursor:pointer;';
                const radio = document.createElement('input');
                radio.type = 'radio';
                radio.name = 'desk-rule-import-strategy';
                radio.value = value;
                radio.checked = value === strategy;
                radio.addEventListener('change', () => {
                    if (radio.checked) strategy = value;
                    if (renameRow) {
                        renameRow.style.display = strategy === 'rename'
                            ? 'flex' : 'none';
                    }
                });
                const span = document.createElement('span');
                span.textContent = labelText;
                label.append(radio, span);
                bar.appendChild(label);
            }
            box.appendChild(bar);
            renameRow = document.createElement('div');
            renameRow.className = 'desk-rule-import-rename';
            renameRow.style.cssText = 'display:flex;flex-wrap:wrap;'
                + 'gap:8px;align-items:center;margin-bottom:10px;'
                + 'font-size:11.5px;';
            const mkRenameInput = (value: string, placeholder: string,
                onInput: (text: string) => void): HTMLInputElement => {
                const input = document.createElement('input');
                input.type = 'text';
                input.className = 'desk-tool';
                input.value = value;
                input.placeholder = placeholder;
                input.style.cssText = 'height:26px;padding:0 7px;'
                    + 'border-radius:5px;border:1px solid '
                    + 'var(--desk-border,#262c36);background:transparent;'
                    + 'color:inherit;font-size:11.5px;';
                input.addEventListener('input', () => onInput(input.value));
                return input;
            };
            const prefixWrap = document.createElement('label');
            prefixWrap.style.cssText = 'display:flex;align-items:center;gap:4px;';
            const prefixInput = mkRenameInput('', '前缀', (v) => {
                renamePrefix = v;
            });
            prefixWrap.append('前缀', prefixInput);
            const suffixWrap = document.createElement('label');
            suffixWrap.style.cssText = 'display:flex;align-items:center;gap:4px;';
            const suffixInput = mkRenameInput(' (导入)', '后缀', (v) => {
                renameSuffix = v;
            });
            suffixWrap.append('后缀', suffixInput);
            renameRow.append(prefixWrap, suffixWrap);
            renameRow.style.display = strategy === 'rename' ? 'flex' : 'none';
            box.appendChild(renameRow);
        }
        const actions = document.createElement('div');
        actions.style.cssText = 'display:flex;justify-content:flex-end;'
            + 'gap:8px;';
        const cancel = document.createElement('button');
        cancel.type = 'button';
        cancel.className = 'desk-tool';
        cancel.textContent = '取消';
        cancel.addEventListener('click', () => overlay.remove());
        const ok = document.createElement('button');
        ok.type = 'button';
        ok.className = 'desk-tool primary';
        ok.textContent = '确认导入';
        ok.addEventListener('click', () => {
            overlay.remove();
            this._applyDeltaRulesImport(incoming, strategy,
                strategy === 'rename'
                    ? { prefix: renamePrefix, suffix: renameSuffix }
                    : undefined);
        });
        actions.append(cancel, ok);
        box.appendChild(actions);
        overlay.appendChild(box);
        overlay.addEventListener('click', (event) => {
            if (event.target === overlay) overlay.remove();
        });
        document.body.appendChild(overlay);
    }

    private _applyDeltaRulesImport(incoming: Array<{
        scope: 'group' | 'industry' | 'bucket'; key: string;
        pct: number; ratio: number;
    }>, strategy: 'overwrite' | 'skip' | 'rename' = 'overwrite',
        rename?: { prefix?: string; suffix?: string }): void {
        this.deltaRuleImportStrategy = strategy;
        const added = this._mergeDeltaRules(incoming, strategy, rename);
        this._saveHeatmapState();
        this._emitHeatmap(true);
        const strategyText = strategy === 'skip' ? '跳过同名'
            : (strategy === 'rename' ? '重命名导入' : '覆盖同名');
        this.options.onToast?.('success',
            `已导入 ${added} 条区间规则（${strategyText}）`);
        this.heatmapStatus.textContent = '热力图：计算区间变化…';
    }

    private _ruleHitCount(scope: string, key: string): number {
        const rules = Array.isArray(this.heatmapRuleMeta?.rules)
            ? this.heatmapRuleMeta.rules as Array<Record<string, any>> : [];
        const found = rules.find((rule) =>
            String(rule?.scope || '') === scope
            && String(rule?.key || '') === key);
        return found ? Number(found.count || 0) : 0;
    }

    private _deltaRuleMetaMenuItems(anchor?: HTMLElement): MenuItem[] {
        const counts = (this.heatmapRuleMeta?.counts
            && typeof this.heatmapRuleMeta.counts === 'object')
            ? this.heatmapRuleMeta.counts as Record<string, unknown> : {};
        const rules = Array.isArray(this.heatmapRuleMeta?.rules)
            ? this.heatmapRuleMeta.rules as Array<Record<string, any>> : [];
        if (!Object.keys(counts).length && !rules.length) {
            return [{ label: '暂无规则命中数据（刷新热力图后显示）',
                disabled: true }];
        }
        const sortedRules = rules.slice();
        if (this.heatmapRuleSort === 'hits') {
            sortedRules.sort((a, b) =>
                Number(b?.count || 0) - Number(a?.count || 0));
        }
        const items: MenuItem[] = [];
        const sourceText = [
            `市场 ${Number(counts.market || 0)}`,
            `行业 ${Number(counts.industry || 0)}`,
            `当前分组 ${Number(counts.bucket || 0)}`,
            `自选分组 ${Number(counts.group || 0)}`,
        ].join(' · ');
        items.push({ label: `命中标的：${sourceText}`, disabled: true });
        items.push({
            label: `规则命中排序：${
                this.heatmapRuleSort === 'hits' ? '按命中数' : '默认'} ›`,
            title: '按命中数降序 / 默认顺序',
            submenu: [
                {
                    label: '默认顺序',
                    selected: this.heatmapRuleSort !== 'hits',
                    run: () => {
                        this.heatmapRuleSort = 'default';
                        this._saveHeatmapState();
                        this.options.onToast?.('info',
                            '规则命中排序：默认顺序');
                        if (anchor) this._showDeltaAlertMenu(anchor);
                    },
                },
                {
                    label: '按命中数（降序）',
                    selected: this.heatmapRuleSort === 'hits',
                    run: () => {
                        this.heatmapRuleSort = 'hits';
                        this._saveHeatmapState();
                        this.options.onToast?.('info',
                            '规则命中排序：按命中数');
                        if (anchor) this._showDeltaAlertMenu(anchor);
                    },
                },
            ],
        });
        items.push({
            label: `复制规则命中列表（${sortedRules.length}）`,
            title: '把各规则的命中标的数复制到剪贴板',
            disabled: !sortedRules.length,
            run: () => this._copyDeltaRuleMetaList(sortedRules),
        });
        items.push({
            label: `导出规则命中 CSV（${sortedRules.length}）`,
            title: '把各规则命中标的数导出为 CSV（复用后端导出落盘）',
            disabled: !sortedRules.length,
            run: () => this._exportDeltaRuleMetaCsv(sortedRules),
        });
        if (sortedRules.length) items.push({ label: '', separator: true });
        for (const rule of sortedRules) {
            const scope = String(rule?.scope || '');
            const scopeLabel = scope === 'industry' ? '行业'
                : (scope === 'bucket' ? '当前分组' : '自选分组');
            const pct = Number(rule?.pct || 0);
            const ratio = Number(rule?.ratio || 0);
            const count = Number(rule?.count || 0);
            items.push({
                label: `${scopeLabel}·${String(rule?.key || '')}`
                    + `：涨 ${pct > 0 ? `${pct}%` : '关'}`
                    + ` / 放量 ${ratio > 0 ? `${ratio}倍` : '关'}`
                    + ` · 命中 ${count} 只`,
                disabled: true,
            });
        }
        items.push({ label: '', separator: true });
        items.push({ label: '右键热力图标的可查看单只命中来源', disabled: true });
        return items;
    }

    /** 复制「生效规则来源」命中清单（按当前排序）✓ */
    private _copyDeltaRuleMetaList(
            rules: Array<Record<string, any>>): void {
        if (!rules.length) {
            this.options.onToast?.('warning', '还没有规则命中数据');
            return;
        }
        const lines = rules.map((rule) => {
            const scope = String(rule?.scope || '');
            const scopeLabel = scope === 'industry' ? '行业'
                : (scope === 'bucket' ? '当前分组' : '自选分组');
            const pct = Number(rule?.pct || 0);
            const ratio = Number(rule?.ratio || 0);
            const count = Number(rule?.count || 0);
            return `${scopeLabel}·${String(rule?.key || '')}`
                + `：涨 ${pct > 0 ? `${pct}%` : '关'}`
                + ` / 放量 ${ratio > 0 ? `${ratio}倍` : '关'}`
                + ` · 命中 ${count} 只`;
        });
        const text = ['生效规则命中列表：', ...lines].join('\n');
        try {
            void navigator.clipboard?.writeText(text);
            this.options.onToast?.('info',
                `已复制 ${rules.length} 条规则命中列表`);
        } catch {
            this.options.onToast?.('warning', '复制失败，请稍后重试');
        }
    }

    /** 导出「生效规则来源」命中清单 CSV（复用后端导出落盘）✓ */
    private _exportDeltaRuleMetaCsv(
            rules: Array<Record<string, any>>): void {
        if (!rules.length) {
            this.options.onToast?.('warning', '还没有规则命中数据');
            return;
        }
        const cell = (value: unknown): string => {
            const text = String(value ?? '');
            return /[",\n\r]/.test(text)
                ? `"${text.replace(/"/g, '""')}"` : text;
        };
        const rows: string[][] = [[
            quotePageT('范围'), quotePageT('键'),
            quotePageT('涨跌幅阈值(%)'), quotePageT('放量倍数'),
            quotePageT('命中标的数'),
        ]];
        for (const rule of rules) {
            const scope = String(rule?.scope || '');
            const scopeLabel = quotePageT(scope === 'industry' ? '行业'
                : (scope === 'bucket' ? '当前分组' : '自选分组'));
            rows.push([
                scopeLabel, String(rule?.key || ''),
                String(Number(rule?.pct || 0)),
                String(Number(rule?.ratio || 0)),
                String(Number(rule?.count || 0)),
            ]);
        }
        const text = rows.map((row) => row.map(cell).join(','))
            .join('\n') + '\n';
        const now = new Date();
        const pad = (value: number) => String(value).padStart(2, '0');
        const stamp = `${now.getFullYear()}${pad(now.getMonth() + 1)}`
            + `${pad(now.getDate())}-${pad(now.getHours())}`
            + `${pad(now.getMinutes())}${pad(now.getSeconds())}`;
        const filename = `heatmap-rule-hits-${stamp}.csv`;
        if (this.options.onExportCsv) {
            this.options.onExportCsv(filename, text);
            this.options.onToast?.('success',
                `已导出 ${rules.length} 条规则命中 CSV`);
            return;
        }
        try {
            void navigator.clipboard?.writeText(text);
            this.options.onToast?.('info', '规则命中 CSV 已复制到剪贴板');
        } catch {
            this.options.onToast?.('warning', '导出失败，请稍后重试');
        }
    }

    private _deltaRuleMenuItems(
            pctOptions: Array<[number, string]>,
            ratioOptions: Array<[number, string]>): MenuItem[] {
        const items: MenuItem[] = [];
        for (const rule of this.heatmapDeltaRules) {
            const scopeLabel = rule.scope === 'industry' ? '行业'
                : (rule.scope === 'bucket' ? '分组' : '分组');
            const pctText = rule.pct > 0 ? `${rule.pct}%` : '关';
            const ratioText = rule.ratio > 0 ? `${rule.ratio}倍` : '关';
            const hits = this._ruleHitCount(rule.scope, rule.key);
            items.push({
                label: `${scopeLabel}·${rule.key}：涨 ${pctText} / 放量 ${ratioText}`
                    + ` · 命中 ${hits} 只`,
                submenu: [
                    ...pctOptions.map(([value, text]) => ({
                        label: `涨跌幅 ${text}`,
                        selected: Number(rule.pct) === value,
                        run: () => this._setDeltaRule(rule.scope, rule.key,
                            value, rule.ratio),
                    })),
                    { label: '', separator: true },
                    ...ratioOptions.map(([value, text]) => ({
                        label: `放量 ${text}`,
                        selected: Number(rule.ratio) === value,
                        run: () => this._setDeltaRule(rule.scope, rule.key,
                            rule.pct, value),
                    })),
                    { label: '', separator: true },
                    {
                        label: '自定义阈值…',
                        title: '输入 涨跌幅% / 放量倍数（0~20，0 表示关闭）',
                        run: () => this._promptCustomThreshold(
                            `自定义阈值：${rule.key}`,
                            Number(rule.pct) || 0, Number(rule.ratio) || 0,
                            (pct, ratio) => this._setDeltaRule(
                                rule.scope, rule.key, pct, ratio)),
                    },
                    {
                        label: '删除规则',
                        run: () => this._removeDeltaRule(
                            rule.scope, rule.key),
                    },
                ],
            });
        }
        if (items.length) items.push({ label: '', separator: true });
        const presets: Array<[number, number, string]> = [
            [2, 3, '2% / 3倍'], [1, 2, '1% / 2倍'],
            [3, 5, '3% / 5倍'], [0, 0, '关闭'],
        ];
        const groups = [
            { id: 'favorites', label: '自选(★)' },
            ...(this.options.batchGroups?.() || []),
        ];
        items.push({
            label: '新建分组规则',
            submenu: groups.map((group) => ({
                label: group.label || group.id,
                submenu: presets.map(([pct, ratio, text]) => ({
                    label: `创建：${text}`,
                    run: () => this._setDeltaRule('group', group.id,
                        pct, ratio, group.label || group.id),
                })),
            })),
        });
        const industries = this._heatmapIndustryOptions();
        items.push({
            label: '新建行业规则',
            submenu: industries.length
                ? industries.map((name) => ({
                    label: name,
                    submenu: presets.map(([pct, ratio, text]) => ({
                        label: `创建：${text}`,
                        run: () => this._setDeltaRule('industry', name,
                            pct, ratio, name),
                    })),
                }))
                : [{ label: '当前热力图没有行业数据', disabled: true }],
        });
        if (this.heatmapDeltaRules.length) {
            items.push({ label: '', separator: true });
            items.push({
                label: `批量删除规则（勾选 ${this.heatmapDeltaRules.length} 条）…`,
                title: '勾选要删除的自定义区间规则，一次删除',
                run: () => this._showRuleBatchDeleteDialog(),
            });
            items.push({
                label: `清空分组 / 行业规则（${this.heatmapDeltaRules.length}）`,
                title: '一次删除全部自定义的区间规则',
                run: () => this._clearAllDeltaRules(),
            });
        }
        if (this.lastRemovedDeltaRules.length) {
            items.push({ label: '', separator: true });
            items.push({
                label: `撤销最近一次批量删除（恢复 ${
                    this.lastRemovedDeltaRules.length} 条）`,
                title: '恢复最近一次批量删除 / 清空的区间规则',
                run: () => this._undoLastRemovedDeltaRules(),
            });
            if (this.deltaRulesUndoStack.length > 1) {
                items.push({
                    label: `撤销历史（${this.deltaRulesUndoStack.length} 步） ›`,
                    title: '最多保留 3 步批量删除 / 清空撤销',
                    submenu: this.deltaRulesUndoStack.map(
                        (entry, index) => ({
                            label: index === 0
                                ? quotePageT('最近：{v1}（{v2} 条）', {
                                    v1: entry.label,
                                    v2: entry.rules.length,
                                })
                                : quotePageT('第 {v1} 步：{v2}（{v3} 条）', {
                                    v1: index + 1,
                                    v2: entry.label,
                                    v3: entry.rules.length,
                                }),
                            run: () => this._undoRemovedDeltaRules(index),
                        })),
                });
            }
        }
        return items;
    }

    /** 批量删除规则：复选框勾选后一次删除（不把 ui-dialogs 打进 quote chunk）✓ */
    private _showRuleBatchDeleteDialog(): void {
        const rules = [...this.heatmapDeltaRules];
        if (!rules.length) {
            this.options.onToast?.('warning', '还没有分组 / 行业区间规则');
            return;
        }
        const keyOf = (rule: { scope: string; key: string }): string =>
            `${rule.scope}:${rule.key}`;
        const checked = new Set<string>();
        const overlay = document.createElement('div');
        overlay.className = 'desk-rule-batch-overlay';
        overlay.style.cssText = 'position:fixed;inset:0;z-index:13000;'
            + 'background:rgba(0,0,0,.45);display:flex;'
            + 'align-items:center;justify-content:center;';
        const box = document.createElement('div');
        box.className = 'desk-rule-batch-dialog';
        box.style.cssText = 'min-width:340px;max-width:520px;padding:14px;'
            + 'border-radius:10px;background:var(--desk-panel,#161a20);'
            + 'color:var(--desk-text,#d8d9db);'
            + 'border:1px solid var(--desk-border,#262c36);'
            + 'font-size:12.5px;';
        const title = document.createElement('div');
        title.textContent = '批量删除区间规则';
        title.style.cssText = 'font-weight:600;margin-bottom:6px;';
        const hint = document.createElement('div');
        hint.textContent = `勾选要删除的规则（共 ${rules.length} 条）`;
        hint.style.cssText = 'opacity:.8;font-size:11.5px;margin-bottom:8px;';
        const list = document.createElement('div');
        list.style.cssText = 'display:flex;flex-direction:column;gap:4px;'
            + 'margin-bottom:10px;max-height:220px;overflow:auto;';
        const deleteBtn = document.createElement('button');
        deleteBtn.type = 'button';
        deleteBtn.className = 'desk-tool primary';
        const thresholdBtn = document.createElement('button');
        thresholdBtn.type = 'button';
        thresholdBtn.className = 'desk-tool desk-rule-batch-threshold';
        thresholdBtn.textContent = '批量设置阈值…';
        thresholdBtn.addEventListener('click', () => {
            const selected = this.heatmapDeltaRules.filter(
                (rule) => checked.has(keyOf(rule)));
            if (!selected.length) return;
            const first = selected[0];
            const target = new Set(checked);
            overlay.remove();
            this._promptCustomThreshold(
                `批量设置阈值（${selected.length} 条）`,
                Number(first.pct) || 0, Number(first.ratio) || 0,
                (pct, ratio) => {
                    this.heatmapDeltaRules = this.heatmapDeltaRules.map(
                        (rule) => (target.has(keyOf(rule))
                            ? { ...rule, pct, ratio } : rule));
                    this._saveHeatmapState();
                    this._emitHeatmap(true);
                    this.options.onToast?.('info',
                        `已更新 ${selected.length} 条区间规则阈值`);
                    this.heatmapStatus.textContent = '热力图：计算区间变化…';
                });
        });
        const refresh = (): void => {
            deleteBtn.textContent = `删除选中（${checked.size}）`;
            deleteBtn.disabled = !checked.size;
            deleteBtn.style.opacity = checked.size ? '' : '.5';
            thresholdBtn.disabled = !checked.size;
            thresholdBtn.style.opacity = checked.size ? '' : '.5';
        };
        const boxes: HTMLInputElement[] = [];
        for (const rule of rules) {
            const row = document.createElement('label');
            row.className = 'desk-rule-batch-row';
            row.style.cssText = 'display:flex;align-items:center;gap:7px;'
                + 'cursor:pointer;padding:3px 4px;border-radius:5px;';
            const cb = document.createElement('input');
            cb.type = 'checkbox';
            cb.className = 'desk-rule-batch-check';
            cb.value = keyOf(rule);
            cb.addEventListener('change', () => {
                if (cb.checked) checked.add(keyOf(rule));
                else checked.delete(keyOf(rule));
                refresh();
            });
            const scopeLabel = rule.scope === 'industry' ? '行业'
                : (rule.scope === 'bucket' ? '当前分组' : '自选分组');
            const text = document.createElement('span');
            text.textContent = `${scopeLabel}·${rule.key}`
                + `：涨 ${rule.pct > 0 ? `${rule.pct}%` : '关'}`
                + ` / 放量 ${rule.ratio > 0 ? `${rule.ratio}倍` : '关'}`
                + ` · 命中 ${this._ruleHitCount(rule.scope, rule.key)} 只`;
            row.append(cb, text);
            list.appendChild(row);
            boxes.push(cb);
        }
        const scopeBar = document.createElement('div');
        scopeBar.className = 'desk-rule-batch-scopes';
        scopeBar.style.cssText = 'display:flex;flex-wrap:wrap;gap:6px;'
            + 'margin-bottom:6px;';
        for (const [scope, label] of [
            ['industry', '行业'], ['bucket', '分组'], ['group', '自选'],
        ] as const) {
            if (!rules.some((rule) => rule.scope === scope)) continue;
            const btn = document.createElement('button');
            btn.type = 'button';
            btn.className = 'desk-tool desk-rule-batch-scope';
            btn.dataset.scope = scope;
            btn.textContent = `选中${label}`;
            btn.addEventListener('click', () => {
                for (const cb of boxes) {
                    const rule = rules.find((item) => keyOf(item) === cb.value);
                    if (!rule || rule.scope !== scope) continue;
                    cb.checked = true;
                    checked.add(cb.value);
                }
                refresh();
            });
            scopeBar.appendChild(btn);
        }
        scopeBar.appendChild(thresholdBtn);
        box.append(title, hint, scopeBar, list);
        // ★ 批量删除对话框展示 3 步撤销历史（可逐条恢复）✓
        if (this.deltaRulesUndoStack.length) {
            const undoBox = document.createElement('div');
            undoBox.className = 'desk-rule-batch-undo-history';
            undoBox.style.cssText = 'margin-top:8px;padding-top:8px;'
                + 'border-top:1px solid var(--desk-border,#262c36);'
                + 'font-size:11.5px;';
            const undoTitle = document.createElement('div');
            undoTitle.textContent = '可撤销的批量删除（最多 3 步）';
            undoTitle.style.cssText = 'opacity:.8;margin-bottom:4px;';
            undoBox.appendChild(undoTitle);
            this.deltaRulesUndoStack.forEach((entry, index) => {
                const row = document.createElement('div');
                row.className = 'desk-rule-batch-undo-row';
                row.style.cssText = 'display:flex;align-items:center;'
                    + 'justify-content:space-between;gap:8px;padding:2px 0;';
                const text = document.createElement('span');
                text.textContent = index === 0
                    ? quotePageT('最近：{v1}（{v2} 条）', {
                        v1: entry.label,
                        v2: entry.rules.length,
                    })
                    : quotePageT('第 {v1} 步：{v2}（{v3} 条）', {
                        v1: index + 1,
                        v2: entry.label,
                        v3: entry.rules.length,
                    });
                const restore = document.createElement('button');
                restore.type = 'button';
                restore.className = 'desk-tool desk-rule-batch-undo-entry';
                restore.textContent = '恢复';
                restore.addEventListener('click', () => {
                    overlay.remove();
                    this._undoRemovedDeltaRules(index);
                });
                row.append(text, restore);
                undoBox.appendChild(row);
            });
            box.appendChild(undoBox);
        }
        const actions = document.createElement('div');
        actions.style.cssText = 'display:flex;justify-content:flex-end;'
            + 'gap:8px;';
        const toggle = document.createElement('button');
        toggle.type = 'button';
        toggle.className = 'desk-tool';
        toggle.textContent = '全选 / 取消全选';
        toggle.addEventListener('click', () => {
            const all = checked.size < rules.length;
            for (const cb of boxes) {
                cb.checked = all;
                if (all) checked.add(cb.value);
                else checked.delete(cb.value);
            }
            refresh();
        });
        const cancel = document.createElement('button');
        cancel.type = 'button';
        cancel.className = 'desk-tool';
        cancel.textContent = '取消';
        cancel.addEventListener('click', () => overlay.remove());
        deleteBtn.addEventListener('click', () => {
            if (!checked.size) return;
            const removedRules = this.heatmapDeltaRules.filter(
                (rule) => checked.has(keyOf(rule)));
            const remaining = this.heatmapDeltaRules.filter(
                (rule) => !checked.has(keyOf(rule)));
            const removed = removedRules.length;
            if (!removed) return;
            this._recordRemovedDeltaRules(removedRules, '批量删除');
            this.heatmapDeltaRules = remaining;
            this._saveHeatmapState();
            this._emitHeatmap(true);
            this.options.onToast?.('info',
                `已删除 ${removed} 条区间规则（可撤销）`);
            this.heatmapStatus.textContent = '热力图：计算区间变化…';
            overlay.remove();
        });
        const undoBtn = document.createElement('button');
        undoBtn.type = 'button';
        undoBtn.className = 'desk-tool desk-rule-batch-undo';
        undoBtn.textContent = this.lastRemovedDeltaRules.length
            ? `撤销上次删除（${this.lastRemovedDeltaRules.length}）`
            : '撤销上次删除';
        undoBtn.title = `最多可撤销 ${
            Math.max(1, this.deltaRulesUndoStack.length)} 步批量删除`;
        undoBtn.disabled = !this.lastRemovedDeltaRules.length;
        undoBtn.style.opacity = this.lastRemovedDeltaRules.length ? '' : '.5';
        undoBtn.addEventListener('click', () => {
            if (!this.lastRemovedDeltaRules.length) return;
            overlay.remove();
            this._undoLastRemovedDeltaRules();
        });
        actions.append(toggle, undoBtn, cancel, deleteBtn);
        box.appendChild(actions);
        overlay.appendChild(box);
        overlay.addEventListener('click', (event) => {
            if (event.target === overlay) overlay.remove();
        });
        document.body.appendChild(overlay);
        refresh();
    }

    /** 轻量模态（避免把 i18n / ui-dialogs 打进 quote chunk ✓） */
    private _ruleOverlay(kind: 'prompt' | 'confirm', titleText: string,
                         hint: string, initial: string, okText: string,
                         onOk: (value: string) => boolean | void): void {
        const overlay = document.createElement('div');
        overlay.style.cssText = 'position:fixed;inset:0;'
            + 'background:rgba(0,0,0,.45);z-index:13000;display:flex;'
            + 'align-items:center;justify-content:center;';
        const box = document.createElement('div');
        box.style.cssText = 'min-width:300px;max-width:420px;padding:14px;'
            + 'border-radius:10px;background:var(--desk-panel,#161a20);'
            + 'color:var(--desk-text,#d8d9db);'
            + 'border:1px solid var(--desk-border,#262c36);font-size:12.5px;';
        const title = document.createElement('div');
        title.textContent = titleText;
        title.style.cssText = 'font-weight:600;margin-bottom:6px;';
        const message = document.createElement('div');
        message.textContent = hint;
        message.style.cssText = 'opacity:.8;margin-bottom:10px;'
            + 'font-size:11.5px;white-space:pre-wrap;';
        box.append(title, message);
        let input: HTMLInputElement | null = null;
        if (kind === 'prompt') {
            input = document.createElement('input');
            input.type = 'text';
            input.value = initial;
            input.style.cssText = 'width:100%;box-sizing:border-box;'
                + 'height:28px;padding:0 8px;border-radius:6px;'
                + 'border:1px solid var(--desk-border,#262c36);'
                + 'background:var(--desk-panel,#161a20);color:inherit;'
                + 'margin-bottom:10px;font-size:12.5px;';
            box.appendChild(input);
        }
        const row = document.createElement('div');
        row.style.cssText = 'display:flex;justify-content:flex-end;gap:8px;';
        const cancel = document.createElement('button');
        cancel.type = 'button';
        cancel.className = 'desk-tool';
        cancel.textContent = '取消';
        const ok = document.createElement('button');
        ok.type = 'button';
        ok.className = 'desk-tool primary';
        ok.textContent = okText;
        const close = (): void => overlay.remove();
        cancel.addEventListener('click', close);
        ok.addEventListener('click', () => {
            const value = input ? input.value : '';
            if (onOk(value) !== false) close();
        });
        overlay.addEventListener('click', (event) => {
            if (event.target === overlay) close();
        });
        if (input) {
            input.addEventListener('keydown', (event) => {
                if (event.key === 'Enter') ok.click();
                else if (event.key === 'Escape') close();
            });
        }
        row.append(cancel, ok);
        box.appendChild(row);
        overlay.appendChild(box);
        document.body.appendChild(overlay);
        if (input) {
            input.focus();
            input.select();
        }
    }

    /** 自定义区间阈值输入（0~20，单填表示只改涨跌幅） ✓ */
    private _promptCustomThreshold(titleText: string, currentPct: number,
                                   currentRatio: number,
                                   onApply: (pct: number, ratio: number) => void
    ): void {
        const current = `${currentPct || 0} / ${currentRatio || 0}`;
        this._ruleOverlay('prompt', titleText,
            '输入 涨跌幅% / 放量倍数（0~20，0 表示关闭）',
            current, '应用', (text) => {
                const parsed = this._parseRuleThresholdInput(
                    text, currentPct, currentRatio);
                if (!parsed) {
                    this.options.onToast?.('warning',
                        '阈值格式无效：请输入 0~20 的数字，如 2.5 / 4');
                    return false;
                }
                onApply(parsed.pct, parsed.ratio);
                return true;
            });
    }

    private _parseRuleThresholdInput(raw: string, defaultPct: number,
                                     defaultRatio: number):
            { pct: number; ratio: number } | null {
        const parts = String(raw || '').trim()
            .split(/[\/,;，；\s]+/).filter(Boolean);
        if (!parts.length) return null;
        const clamp = (value: string): number | null => {
            const num = Number(value);
            if (!Number.isFinite(num) || num < 0 || num > 20) return null;
            return Math.round(num * 100) / 100;
        };
        const pct = clamp(parts[0]);
        const ratio = parts.length > 1 ? clamp(parts[1])
            : Math.max(0, Math.min(20, Number(defaultRatio) || 0));
        if (pct === null || ratio === null) return null;
        void defaultPct;
        return { pct, ratio };
    }

    private _clearAllDeltaRules(): void {
        const count = this.heatmapDeltaRules.length;
        if (!count) return;
        this._ruleOverlay('confirm', '清空区间规则',
            `清空全部 ${count} 条分组 / 行业区间规则？`, '', '清空', () => {
                this._recordRemovedDeltaRules(this.heatmapDeltaRules, '清空规则');
                this.heatmapDeltaRules = [];
                this._saveHeatmapState();
                this._emitHeatmap(true);
                this.options.onToast?.('info',
                    `已清空 ${count} 条区间规则（可撤销）`);
                this.heatmapStatus.textContent = '热力图：计算区间变化…';
                return true;
            });
    }

    /** 记一步批量删除 / 清空快照（最多保留 3 步）✓ */
    private _recordRemovedDeltaRules(rules: Array<{
        scope: 'group' | 'industry' | 'bucket'; key: string;
        pct: number; ratio: number;
    }>, label: string): void {
        if (!rules.length) return;
        this.deltaRulesUndoStack = [
            {
                rules: rules.map((rule) => ({ ...rule })),
                label,
                at: Date.now(),
            },
            ...this.deltaRulesUndoStack,
        ].slice(0, 3);
    }

    /** 撤销最近一次批量删除 / 清空（恢复上次删掉的规则）✓ */
    private _undoLastRemovedDeltaRules(): void {
        this._undoRemovedDeltaRules(0);
    }

    /** 按撤销栈下标恢复（0 = 最近一次）✓ */
    private _undoRemovedDeltaRules(index = 0): void {
        const entry = this.deltaRulesUndoStack[index];
        if (!entry || !entry.rules.length) {
            this.options.onToast?.('info', '没有可撤销的批量删除');
            return;
        }
        const removed = entry.rules;
        this.deltaRulesUndoStack = this.deltaRulesUndoStack.filter(
            (_item, position) => position !== index);
        this._mergeDeltaRules(removed, 'overwrite');
        this._saveHeatmapState();
        this._emitHeatmap(true);
        this.options.onToast?.('success',
            `已恢复 ${removed.length} 条区间规则（${entry.label}）`);
        this.heatmapStatus.textContent = '热力图：计算区间变化…';
    }

    private _heatmapIndustryOptions(): string[] {
        const names = new Set<string>();
        for (const group of this.heatmapGroups) {
            for (const item of group.items || []) {
                const industry = String((item as unknown as {
                    industry?: unknown;
                }).industry || '').trim();
                if (industry) names.add(industry);
            }
        }
        const groupMode = String(this.heatmapGroup || 'auto');
        const market = String(this.filter.market || '').toLowerCase();
        const type = String(this.filter.type || '').toUpperCase();
        if (['industry', 'auto'].includes(groupMode)
            && (market === 'stocks' || type === 'STOCK')) {
            const skip = new Set(['上交所', '深交所', '北交所',
                '港股', '美股', '其他', '全部']);
            for (const group of this.heatmapGroups) {
                const name = String(group.name || '').trim();
                if (name && !skip.has(name)) names.add(name);
            }
        }
        return [...names].sort().slice(0, 60);
    }

    private _setDeltaRule(scope: 'group' | 'industry' | 'bucket',
                          key: string, pct: number, ratio: number,
                          label = ''): void {
        const cleanKey = String(key || '').trim().slice(0, 80);
        if (!cleanKey) return;
        const clamp = (value: number): number => {
            const num = Number(value);
            return Number.isFinite(num) && num >= 0 && num <= 20
                ? num : 0;
        };
        const next = {
            scope,
            key: cleanKey,
            pct: clamp(pct),
            ratio: clamp(ratio),
        };
        const index = this.heatmapDeltaRules.findIndex(
            (rule) => rule.scope === scope && rule.key === cleanKey);
        if (index >= 0) {
            this.heatmapDeltaRules = this.heatmapDeltaRules.map(
                (rule, idx) => (idx === index ? next : rule));
        } else {
            this.heatmapDeltaRules = [...this.heatmapDeltaRules, next]
                .slice(-50);
        }
        this._saveHeatmapState();
        this._emitHeatmap(true);
        this.options.onToast?.('info',
            `${scope === 'industry' ? '行业' : '分组'}规则已更新：${label || cleanKey}`);
        this.heatmapStatus.textContent = '热力图：计算区间变化…';
    }

    private _removeDeltaRule(scope: 'group' | 'industry' | 'bucket',
                             key: string): void {
        const before = this.heatmapDeltaRules.length;
        this.heatmapDeltaRules = this.heatmapDeltaRules.filter(
            (rule) => !(rule.scope === scope && rule.key === key));
        if (this.heatmapDeltaRules.length === before) return;
        this._saveHeatmapState();
        this._emitHeatmap(true);
        this.options.onToast?.('info', '已删除区间规则');
    }

    private _showHeatmapViews(anchor: HTMLElement): void {
        const items: MenuItem[] = [
            {
                label: '保存当前视图',
                title: '保存当前筛选条件 + 分组 / 配色 / 区间设置',
                run: () => this._saveHeatmapView(),
            },
            {
                label: '导入视图 JSON…',
                title: '从导出的 JSON 文件恢复视图（自动重名编号）',
                run: () => this._importHeatmapViews(),
            },
            {
                label: '导出视图 JSON',
                title: '把全部视图保存为 JSON（~/.minibt/exports/）',
                run: () => this._exportHeatmapViews(),
            },
            {
                label: '复制视图 JSON',
                title: '把视图 JSON 复制到剪贴板分享',
                run: () => this._copyViewsJson(),
            },
            {
                label: '视图发给 PI',
                title: '把视图 JSON 发给 PI 助手备份 / 分析',
                run: () => this._sendViewsToPi(),
            },
        ];
        if (this.heatmapViews.length) {
            items.push({ label: '', separator: true });
            for (const view of this.heatmapViews) {
                const name = String(view?.name || '未命名视图');
                items.push({
                    label: name,
                    title: '点击恢复该视图',
                    run: () => this._applyHeatmapView(view),
                    onDelete: () => this._deleteHeatmapView(
                        String(view?.id || name)),
                });
            }
        } else {
            items.push({ label: '还没有保存的视图', disabled: true });
        }
        showMenuBelow(anchor, items);
    }

    private _saveHeatmapView(): void {
        const marketLabels: Record<string, string> = {
            futures: '期货', stocks: '股票', crypto: '加密货币',
        };
        const groupLabels: Record<string, string> = {
            auto: '自动', industry: '行业', concept: '概念',
            region: '地区', cap: '市值档', exchange: '交易所',
            variety: '品种', none: '不分',
        };
        const scopeLabels: Record<string, string> = {
            favorites: '自选', positions: '持仓', screener: '筛选结果',
            table: '表格筛选',
        };
        const parts = [
            marketLabels[String(this.filter.market || '')]
                || String(this.filter.market || '') || '全部市场',
            String(this.filter.exchange || ''),
            groupLabels[this.heatmapGroup] || this.heatmapGroup,
            this.heatmapDelta > 0
                ? `${this.heatmapDelta}分钟` : '当日',
        ];
        const scopeLabel = scopeLabels[this.heatmapScope];
        if (scopeLabel) parts.push(scopeLabel);
        const base = parts.filter(Boolean).join('·');
        const now = new Date();
        const stamp = `${String(now.getHours()).padStart(2, '0')}:`
            + `${String(now.getMinutes()).padStart(2, '0')}`;
        let name = `${base} ${stamp}`;
        let seq = 2;
        while (this.heatmapViews.some(
            (item) => String(item?.name || '') === name)) {
            name = `${base} ${stamp} (${seq++})`;
        }
        const view: Record<string, any> = {
            id: `v${Date.now()}${Math.floor(Math.random() * 1000)}`,
            name,
            created_at: now.getTime(),
            state: this._heatmapState(),
            spec: this.heatmapScreenerSpec
                ? { ...this.heatmapScreenerSpec } : null,
            symbols: [...this.heatmapScreenerSymbols].slice(0, 1000),
            filter: {
                market: String(this.filter.market || ''),
                type: String(this.filter.type || ''),
                exchange: String(this.filter.exchange || ''),
                text: String(this.filter.text || ''),
            },
        };
        this.heatmapViews = [view, ...this.heatmapViews].slice(0, 20);
        this.options.onHeatmapViewsChange?.([...this.heatmapViews]);
        this.options.onToast?.('success', `已保存视图：${name}`);
    }

    private _importHeatmapViews(): void {
        this._pickJsonFile((text) => this._importHeatmapViewsText(text));
    }

    private _sanitizeImportedView(raw: unknown,
                                  fallbackIndex: number
                                  ): Record<string, any> | null {
        if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return null;
        const src = raw as Record<string, any>;
        const safeObject = (value: unknown,
                             maxBytes = 200000
                             ): Record<string, any> | null => {
            if (!value || typeof value !== 'object' || Array.isArray(value)) {
                return null;
            }
            try {
                if (JSON.stringify(value).length > maxBytes) return null;
            } catch { return null; }
            return value as Record<string, any>;
        };
        const stateSrc = safeObject(src.state);
        const state: Record<string, unknown> = {};
        if (stateSrc) {
            const keys = ['metric', 'group', 'scope', 'scheme',
                'alertMove', 'alertQuiet', 'source', 'delta',
                'deltaAlert', 'deltaAmountRatio', 'deltaAlerts',
                'deltaRules', 'sourceAutoSwitch', 'screenerSpec', 'drill'];
            for (const key of keys) {
                if (!(key in stateSrc)) continue;
                const value = stateSrc[key];
                if (key === 'drill') {
                    if (Array.isArray(value)) {
                        state.drill = value.map(String).filter(Boolean)
                            .slice(0, 10);
                    }
                } else if (key === 'screenerSpec') {
                    const spec = safeObject(value, 100000);
                    if (spec) state.screenerSpec = spec;
                } else if (key === 'deltaAlerts') {
                    const map = safeObject(value, 10000);
                    if (map) state.deltaAlerts = map;
                } else if (key === 'deltaRules') {
                    if (Array.isArray(value)) {
                        state.deltaRules = value
                            .filter((item) => item && typeof item === 'object')
                            .slice(0, 50)
                            .map((item) => {
                                const rule = item as Record<string, any>;
                                const scopeRaw = String(rule.scope || '')
                                    .toLowerCase();
                                const scope = scopeRaw === 'industry'
                                    ? 'industry'
                                    : (scopeRaw === 'bucket'
                                        ? 'bucket' : 'group');
                                const ruleKey = String(rule.key || '')
                                    .trim().slice(0, 80);
                                const pct = Number(rule.pct);
                                const ratio = Number(rule.ratio);
                                return {
                                    scope, key: ruleKey,
                                    pct: Number.isFinite(pct) && pct >= 0
                                        && pct <= 20 ? pct : 0,
                                    ratio: Number.isFinite(ratio) && ratio >= 0
                                        && ratio <= 20 ? ratio : 0,
                                };
                            })
                            .filter((rule) => rule.key);
                    }
                } else if (key === 'sourceAutoSwitch') {
                    state.sourceAutoSwitch = value === true;
                } else if (typeof value === 'string') {
                    state[key] = value.slice(0, 80);
                } else if (typeof value === 'number'
                    && Number.isFinite(value)) {
                    state[key] = value;
                }
            }
        }
        const spec = safeObject(src.spec, 100000);
        const filterSrc = safeObject(src.filter, 10000);
        const filter = filterSrc ? {
            market: String(filterSrc.market || '').slice(0, 20),
            type: String(filterSrc.type || '').slice(0, 20),
            exchange: String(filterSrc.exchange || '').slice(0, 20),
            text: String(filterSrc.text || '').slice(0, 100),
        } : null;
        const symbols = Array.isArray(src.symbols)
            ? src.symbols.map(String).filter(Boolean).slice(0, 1000)
            : [];
        const nameRaw = String(src.name || '').trim().slice(0, 60);
        const idRaw = String(src.id || '').trim().slice(0, 64);
        const createdRaw = Number(src.created_at);
        const hasContent = nameRaw || Object.keys(state).length
            || filter || spec || symbols.length;
        if (!hasContent) return null;
        return {
            id: idRaw || `v${Date.now()}${fallbackIndex}`,
            name: nameRaw || '导入视图',
            created_at: Number.isFinite(createdRaw)
                ? createdRaw : Date.now(),
            state,
            spec: spec || null,
            symbols,
            filter,
        };
    }

    private _importHeatmapViewsText(text: string): void {
        this.pendingConflictRules = [];
        let parsed: unknown;
        try {
            parsed = JSON.parse(text);
        } catch {
            this.options.onToast?.('warning', '视图 JSON 解析失败');
            return;
        }
        const record = parsed && typeof parsed === 'object'
            ? parsed as Record<string, any> : null;
        const version = Number(record?.version ?? 1);
        if (Number.isFinite(version) && version > 1) {
            this.options.onToast?.('warning',
                `视图文件版本 v${version} 较新，尝试兼容导入`);
        }
        const schema = String(record?.schema || '');
        if (schema && schema !== 'minibt.heatmap.views') {
            this.options.onToast?.('warning',
                `未知视图文件类型：${schema}，尝试导入`);
        }
        const rawList = Array.isArray(parsed)
            ? parsed
            : (record && Array.isArray(record.views)
                ? record.views : (record ? [record] : []));
        const incoming: Array<Record<string, any>> = [];
        let skipped = 0;
        for (const item of rawList.slice(0, 50)) {
            const view = this._sanitizeImportedView(item, incoming.length);
            if (view) incoming.push(view);
            else skipped += 1;
            if (incoming.length >= 20) break;
        }
        if (!incoming.length) {
            const hasExtras = !!record && (
                Array.isArray(record.snapshot_templates)
                || Array.isArray(record.template_undo)
                || Array.isArray(record.conflict_presets)
                || this._normalizeImportStrategy(
                    record.import_strategy) !== '');
            if (!hasExtras) {
                this.options.onToast?.('warning',
                    skipped ? `视图文件中没有可用视图（跳过 ${skipped} 项）`
                        : '文件中没有可用视图');
                return;
            }
            const emptyPreview = this._buildImportPreview(
                incoming, skipped, record, []);
            emptyPreview.importViews = false;
            this._showImportPreviewMenu(emptyPreview);
            return;
        }
        const existingIds = new Set(
            this.heatmapViews.map((item) => String(item?.id || '')));
        const existingNames = new Set(
            this.heatmapViews.map((item) => String(item?.name || '')));
        const conflicts = incoming.filter((view) =>
            existingNames.has(String(view.name || ''))
            || existingIds.has(String(view.id || '')));
        this._showImportPreviewMenu(
            this._buildImportPreview(incoming, skipped, record, conflicts));
    }

    private _normalizeImportStrategy(
            value: unknown): '' | 'overwrite' | 'keep' | 'rules' {
        const raw = String(value || '');
        return ['overwrite', 'keep', 'rules'].includes(raw)
            ? raw as 'overwrite' | 'keep' | 'rules' : '';
    }

    private _importStrategyLabel(strategy: string): string {
        return {
            overwrite: '覆盖同名', keep: '保留两者', rules: '只导入规则',
        }[strategy] || strategy;
    }

    private _buildImportPreview(
            incoming: Array<Record<string, any>>,
            skipped: number,
            record: Record<string, any> | null,
            conflicts: Array<Record<string, any>>): HeatmapImportPreview {
        const rawTemplates = record?.snapshot_templates;
        const templates = Array.isArray(rawTemplates)
            ? this._normalizeSnapshotTemplates(rawTemplates) : [];
        const existingNames = new Set(this.heatmapSnapshotTemplates.map(
            (item) => String(item?.name || '')));
        const duplicateTemplates = templates.filter(
            (item) => existingNames.has(String(item.name || ''))).length;
        const strategy = this._normalizeImportStrategy(
            record?.import_strategy);
        const collected: unknown[] = [];
        const topRules = record?.delta_rules ?? record?.rules;
        if (Array.isArray(topRules)) collected.push(...topRules);
        for (const view of incoming) {
            const state = view.state as Record<string, any> | undefined;
            if (state && Array.isArray(state.deltaRules)) {
                collected.push(...state.deltaRules);
            }
        }
        const rulesCount = this._normalizeDeltaRules(collected).length;
        return {
            incoming, skipped, record, conflicts,
            conflictChoices: {},
            templateCount: templates.length,
            duplicateTemplates,
            strategy,
            rulesCount,
            importViews: this.heatmapImportPrefs.views,
            importTemplates: templates.length > 0
                && this.heatmapImportPrefs.templates,
            restoreStrategy: strategy !== ''
                && this.heatmapImportPrefs.strategy,
        };
    }

    private _rememberImportPrefs(preview: HeatmapImportPreview): void {
        const prefs = {
            views: preview.importViews,
            templates: preview.importTemplates,
            strategy: preview.restoreStrategy,
        };
        if (prefs.views === this.heatmapImportPrefs.views
            && prefs.templates === this.heatmapImportPrefs.templates
            && prefs.strategy === this.heatmapImportPrefs.strategy) {
            return;
        }
        this.heatmapImportPrefs = prefs;
        this.options.onHeatmapSettingChange?.(
            'quote_heatmap_import_prefs', { ...prefs });
    }

    private _showImportPreviewMenu(preview: HeatmapImportPreview,
                                   x?: number, y?: number): void {
        const count = preview.incoming.length;
        const conflictText = preview.conflicts.length
            ? `发现 ${count} 个视图（冲突 ${preview.conflicts.length} 个）`
            : `发现 ${count} 个视图（无冲突）`;
        const templateText = preview.templateCount
            ? `快照模板 ${preview.templateCount} 个`
                + (preview.duplicateTemplates
                    ? `（同名覆盖 ${preview.duplicateTemplates} 个）` : '')
            : '快照模板 0 个';
        const strategyText = preview.strategy
            ? `导入策略：${this._importStrategyLabel(preview.strategy)}`
            : '导入策略：未记录（沿用当前）';
        const mark = (on: boolean): string => (on ? '☑' : '☐');
        const conflictKeys = preview.conflicts.map(
            (view) => this._previewViewKey(view));
        const conflictItems: MenuItem[] = preview.conflicts.length
            ? [{
                label: `查看冲突视图（${preview.conflicts.length}）`,
                title: '展开后可逐项或批量选择覆盖 / 保留',
                submenu: [
                    {
                        label: `全部覆盖（${conflictKeys.length}）`,
                        run: () => {
                            for (const key of conflictKeys) {
                                preview.conflictChoices[key] = 'overwrite';
                            }
                            this._showImportPreviewMenu(preview, x, y);
                        },
                    },
                    {
                        label: `全部保留（${conflictKeys.length}）`,
                        run: () => {
                            for (const key of conflictKeys) {
                                preview.conflictChoices[key] = 'keep';
                            }
                            this._showImportPreviewMenu(preview, x, y);
                        },
                    },
                    {
                        label: '全部跟随全局策略',
                        run: () => {
                            preview.conflictChoices = {};
                            this._showImportPreviewMenu(preview, x, y);
                        },
                    },
                    {
                        label: '按名称规则批量指定',
                        title: '按视图名称关键词批量设置冲突处理',
                        submenu: [
                            {
                                label: '匹配名称 → 覆盖同名…',
                                run: () => this._promptConflictRule(
                                    preview, 'overwrite'),
                            },
                            {
                                label: '匹配名称 → 保留两者…',
                                run: () => this._promptConflictRule(
                                    preview, 'keep'),
                            },
                        ],
                    },
                    {
                        label: `冲突处理预设（${this.heatmapConflictPresets.length}）`,
                        title: '把常用名称规则保存为命名预设，下次导入一键应用',
                        submenu: this._conflictPresetMenuItems(
                            preview.conflicts, preview.conflictChoices,
                            () => this._showImportPreviewMenu(preview)),
                    },
                    { label: '', separator: true },
                    ...preview.conflicts.slice(0, 20).map(
                        (view): MenuItem => {
                            const key = this._previewViewKey(view);
                            const choice = preview.conflictChoices[key]
                                || 'global';
                            const prefix = choice === 'overwrite' ? '覆盖'
                                : choice === 'keep' ? '保留' : '全局';
                            return {
                                label: `[${prefix}] ${String(view.name || '未命名视图')}`
                                    + `（${String(view.id || '无 ID')}）`,
                                title: '逐项选择该冲突视图的处理方式',
                                submenu: [
                                    {
                                        label: `${mark(choice === 'global')} 跟随全局策略`,
                                        run: () => {
                                            delete preview.conflictChoices[key];
                                            this._showImportPreviewMenu(
                                                preview, x, y);
                                        },
                                    },
                                    {
                                        label: `${mark(choice === 'overwrite')} 覆盖同名`,
                                        run: () => {
                                            preview.conflictChoices[key] =
                                                'overwrite';
                                            this._showImportPreviewMenu(
                                                preview, x, y);
                                        },
                                    },
                                    {
                                        label: `${mark(choice === 'keep')} 保留两者（自动重命名）`,
                                        run: () => {
                                            preview.conflictChoices[key] =
                                                'keep';
                                            this._showImportPreviewMenu(
                                                preview, x, y);
                                        },
                                    },
                                ],
                            };
                        }),
                ],
            }] : [];
        const items: MenuItem[] = [
            { label: '导入预览', disabled: true },
            { label: conflictText, disabled: true },
            ...(this.lastConflictPresetName ? [{
                label: `上次应用冲突预设：${this.lastConflictPresetName}`,
                disabled: true,
            }] as MenuItem[] : []),
            ...conflictItems,
            { label: templateText, disabled: true },
            { label: strategyText, disabled: true },
            { label: `区间规则 ${preview.rulesCount} 条`, disabled: true },
            { label: '', separator: true },
            {
                label: `${mark(preview.importViews)} 导入视图（${count}）`,
                title: '取消勾选可只恢复模板 / 导入策略',
                run: () => {
                    preview.importViews = !preview.importViews;
                    this._showImportPreviewMenu(preview, x, y);
                },
            },
            {
                label: `${mark(preview.importTemplates)} 合并快照模板`
                    + `（${preview.templateCount}）`,
                disabled: !preview.templateCount,
                run: () => {
                    preview.importTemplates = !preview.importTemplates;
                    this._showImportPreviewMenu(preview, x, y);
                },
            },
            {
                label: `${mark(preview.restoreStrategy)} 恢复导入策略`
                    + (preview.strategy
                        ? `（${this._importStrategyLabel(preview.strategy)}）`
                        : ''),
                disabled: !preview.strategy,
                run: () => {
                    preview.restoreStrategy = !preview.restoreStrategy;
                    this._showImportPreviewMenu(preview, x, y);
                },
            },
            { label: '', separator: true },
            {
                label: '恢复全部勾选',
                run: () => {
                    preview.importViews = true;
                    preview.importTemplates = preview.templateCount > 0;
                    preview.restoreStrategy = preview.strategy !== '';
                    this._showImportPreviewMenu(preview, x, y);
                },
            },
            {
                label: '只看视图',
                run: () => {
                    preview.importViews = true;
                    preview.importTemplates = false;
                    preview.restoreStrategy = false;
                    this._showImportPreviewMenu(preview, x, y);
                },
            },
            {
                label: '按备份内容建议',
                title: '根据文件里实际包含的视图 / 模板 / 策略自动勾选',
                run: () => {
                    preview.importViews = preview.incoming.length > 0;
                    preview.importTemplates = preview.templateCount > 0;
                    preview.restoreStrategy = preview.strategy !== '';
                    this._showImportPreviewMenu(preview, x, y);
                },
            },
            { label: '', separator: true },
            {
                label: '确认导入',
                title: '按勾选内容导入',
                run: () => this._confirmImportPreview(preview),
            },
            {
                label: '只导入区间规则',
                title: '不导入视图 / 模板 / 策略，只合并区间规则',
                run: () => this._applyImportedRulesOnly(
                    preview.incoming, preview.record, false, false),
            },
            {
                label: '取消导入',
                run: () => this.options.onToast?.('info', '已取消导入视图'),
            },
        ];
        const cx = x ?? (typeof window !== 'undefined'
            ? Math.round(window.innerWidth / 2) : 100);
        const cy = y ?? (typeof window !== 'undefined'
            ? Math.round(window.innerHeight / 3) : 100);
        showMenu(cx, cy, items);
    }

    private _confirmImportPreview(preview: HeatmapImportPreview): void {
        const hasUndo = Array.isArray(preview.record?.template_undo)
            && preview.record.template_undo.length > 0;
        const hasPresets = Array.isArray(preview.record?.conflict_presets)
            && preview.record.conflict_presets.length > 0;
        if (!preview.importViews && !preview.importTemplates
            && !preview.restoreStrategy && !hasUndo && !hasPresets) {
            this.options.onToast?.('warning', '请至少勾选一项要导入的内容');
            return;
        }
        this._rememberImportPrefs(preview);
        const restoreStrategy = preview.restoreStrategy
            && preview.strategy !== '';
        if (!preview.importViews) {
            if (restoreStrategy) {
                this._setImportStrategy(preview.strategy as
                    'overwrite' | 'keep' | 'rules');
                this.options.onToast?.('info',
                    `已恢复导入策略：${this._importStrategyLabel(preview.strategy)}`);
            }
            if (preview.importTemplates || hasUndo || hasPresets) {
                this._applyImportedExtras(preview.record, false, true);
            }
            return;
        }
        if (preview.conflicts.length) {
            const strategy = this.heatmapImportStrategy;
            if (strategy === 'overwrite' || strategy === 'keep') {
                this._applyImportedViews(preview.incoming, strategy,
                    preview.skipped, preview.record, restoreStrategy,
                    preview.importTemplates, preview.conflictChoices);
                return;
            }
            if (strategy === 'rules') {
                this._applyImportedRulesOnly(preview.incoming, preview.record,
                    restoreStrategy, preview.importTemplates);
                return;
            }
            this._showImportConflictMenu(preview.incoming, preview.skipped,
                preview.record, preview.conflicts,
                preview.importTemplates, restoreStrategy,
                preview.conflictChoices);
            return;
        }
        this._applyImportedViews(preview.incoming, 'keep', preview.skipped,
            preview.record, restoreStrategy, preview.importTemplates,
            preview.conflictChoices);
    }

    private _previewViewKey(view: Record<string, any>): string {
        return String(view.id || view.name || '');
    }

    private _promptConflictRule(preview: HeatmapImportPreview,
                                choice: 'overwrite' | 'keep'): void {
        const actionLabel = choice === 'overwrite' ? '覆盖同名' : '保留两者';
        void this._promptText(`按名称关键词批量指定（${actionLabel}）`, '')
            .then((keyword) => {
                const text = String(keyword || '').trim();
                if (!text) return;
                let matched = 0;
                for (const view of preview.conflicts) {
                    const hay = `${String(view.name || '')} `
                        + `${String(view.id || '')}`;
                    if (text !== '*' && !hay.includes(text)) continue;
                    preview.conflictChoices[this._previewViewKey(view)] = choice;
                    matched += 1;
                }
                if (matched) {
                    const last = this.pendingConflictRules[
                        this.pendingConflictRules.length - 1];
                    if (!last || last.keyword !== text
                        || last.choice !== choice) {
                        this.pendingConflictRules = [
                            ...this.pendingConflictRules,
                            { keyword: text, choice },
                        ].slice(-20);
                    }
                }
                this.options.onToast?.(matched ? 'info' : 'warning',
                    matched
                        ? `已对 ${matched} 个冲突视图应用「${actionLabel}」`
                        : `没有名称包含「${text}」的冲突视图`);
                this._showImportPreviewMenu(preview);
            });
    }

    private _normalizeConflictPresets(raw: unknown): Array<{
        name: string;
        rules: Array<{ keyword: string; choice: 'overwrite' | 'keep' }>;
    }> {
        if (!Array.isArray(raw)) return [];
        const out: Array<{
            name: string;
            rules: Array<{ keyword: string; choice: 'overwrite' | 'keep' }>;
        }> = [];
        for (const item of raw.slice(0, 20)) {
            if (!item || typeof item !== 'object') continue;
            const src = item as Record<string, any>;
            const name = String(src.name || '').trim().slice(0, 40);
            if (!name) continue;
            const rules: Array<{
                keyword: string; choice: 'overwrite' | 'keep';
            }> = [];
            const rawRules = Array.isArray(src.rules) ? src.rules : [];
            for (const entry of rawRules.slice(0, 20)) {
                if (!entry || typeof entry !== 'object') continue;
                const keyword = String(entry.keyword || '').trim()
                    .slice(0, 80);
                const choice = String(entry.choice || '');
                if (!keyword
                    || (choice !== 'overwrite' && choice !== 'keep')) {
                    continue;
                }
                if (rules.some((rule) => rule.keyword === keyword
                    && rule.choice === choice)) continue;
                rules.push({ keyword,
                    choice: choice as 'overwrite' | 'keep' });
            }
            if (rules.length) out.push({ name, rules });
        }
        return out;
    }

    private _persistConflictPresets(): void {
        this.options.onHeatmapSettingChange?.(
            'quote_heatmap_conflict_presets',
            this.heatmapConflictPresets.map((preset) => ({
                name: preset.name,
                rules: preset.rules.map((rule) => ({ ...rule })),
            })));
    }

    private _applyConflictPresetChoices(
            conflicts: Array<Record<string, any>>,
            choices: Record<string, 'global' | 'overwrite' | 'keep'>,
            preset: { name: string; rules: Array<{
                keyword: string; choice: 'overwrite' | 'keep' }> }): number {
        let matched = 0;
        for (const view of conflicts) {
            const hay = `${String(view.name || '')} `
                + `${String(view.id || '')}`;
            for (const rule of preset.rules) {
                if (rule.keyword !== '*' && !hay.includes(rule.keyword)) {
                    continue;
                }
                choices[this._previewViewKey(view)] = rule.choice;
                matched += 1;
                break;
            }
        }
        return matched;
    }

    private _conflictPresetMenuItems(
            conflicts: Array<Record<string, any>>,
            choices: Record<string, 'global' | 'overwrite' | 'keep'>,
            rerender: () => void): MenuItem[] {
        const items: MenuItem[] = [];
        const applyPreset = (preset: { name: string; rules: Array<{
                keyword: string; choice: 'overwrite' | 'keep' }> }): void => {
            const snapshot = { ...choices };
            const matched = this._applyConflictPresetChoices(
                conflicts, choices, preset);
            if (matched) {
                this.lastConflictPresetName = preset.name;
                this.conflictPresetUndo.set(choices, {
                    name: preset.name, choices: snapshot,
                });
            }
            this.options.onToast?.(matched ? 'info' : 'warning',
                matched
                    ? `已按预设「${preset.name}」设置 ${matched} 个冲突视图`
                    : `预设「${preset.name}」没有匹配到冲突视图`);
            rerender();
        };
        this.heatmapConflictPresets.forEach((preset, presetIndex) => {
            const submenu: MenuItem[] = [
                { label: '应用预设', run: () => applyPreset(preset) },
                {
                    label: '上移预设',
                    disabled: presetIndex === 0,
                    run: () => this._moveConflictPreset(
                        preset.name, -1, rerender),
                },
                {
                    label: '下移预设',
                    disabled: presetIndex
                        === this.heatmapConflictPresets.length - 1,
                    run: () => this._moveConflictPreset(
                        preset.name, 1, rerender),
                },
                {
                    label: '置顶预设',
                    disabled: presetIndex === 0,
                    run: () => this._pinConflictPreset(
                        preset.name, rerender),
                },
                {
                    label: '置底预设',
                    disabled: presetIndex
                        === this.heatmapConflictPresets.length - 1,
                    run: () => this._moveConflictPreset(
                        preset.name, 999, rerender),
                },
                {
                    label: '复制预设…',
                    run: () => this._duplicateConflictPreset(
                        preset.name, rerender),
                },
                {
                    label: '重命名预设…',
                    run: () => this._renameConflictPreset(
                        preset.name, rerender),
                },
                {
                    label: '删除预设',
                    run: () => this._deleteConflictPreset(
                        preset.name, rerender),
                },
                { label: '', separator: true },
                ...preset.rules.map((rule, idx): MenuItem => ({
                    label: `${idx + 1}. ${rule.keyword} → `
                        + `${rule.choice === 'overwrite' ? '覆盖' : '保留'}`,
                    submenu: [
                        {
                            label: '上移',
                            disabled: idx === 0,
                            run: () => this._moveConflictRule(
                                preset.name, idx, -1, rerender),
                        },
                        {
                            label: '下移',
                            disabled: idx === preset.rules.length - 1,
                            run: () => this._moveConflictRule(
                                preset.name, idx, 1, rerender),
                        },
                        {
                            label: '删除规则',
                            run: () => this._deleteConflictRule(
                                preset.name, idx, rerender),
                        },
                    ],
                })),
            ];
            items.push({
                label: `${preset.name}（${preset.rules.length} 条规则）`,
                title: preset.rules.map((rule) =>
                    `${rule.keyword} → ${rule.choice === 'overwrite'
                        ? '覆盖' : '保留'}`).join('；'),
                onDelete: () => this._deleteConflictPreset(
                    preset.name, rerender),
                submenu,
            });
        });
        const undo = this.conflictPresetUndo.get(choices);
        if (undo) {
            items.push({
                label: `撤销上一次预设应用（${undo.name}）`,
                title: '恢复应用预设之前的逐项冲突选择',
                run: () => {
                    const entry = this.conflictPresetUndo.get(choices);
                    if (!entry) return;
                    for (const key of Object.keys(choices)) {
                        delete choices[key];
                    }
                    Object.assign(choices, entry.choices);
                    this.conflictPresetUndo.delete(choices);
                    this.options.onToast?.('info',
                        `已撤销预设应用：${entry.name}`);
                    rerender();
                },
            });
        }
        const mergeLabels = CONFLICT_MERGE_LABELS;
        items.push({
            label: '内置示例预设',
            submenu: [
                ...CONFLICT_PRESET_TEMPLATES.map(
                    (template): MenuItem => ({
                        label: template.name,
                        title: template.rules.map((rule) =>
                            `${rule.keyword} → ${rule.choice === 'overwrite'
                                ? '覆盖' : '保留'}`).join('；'),
                        submenu: [
                            {
                                label: '应用示例',
                                run: () => applyPreset(template),
                            },
                            {
                                label: '添加到我的预设',
                                run: () => this._addConflictPresetTemplate(
                                    template, rerender),
                            },
                        ],
                    })),
                { label: '', separator: true },
                {
                    label: '恢复全部内置示例',
                    title: '把内置示例写回我的预设（同名覆盖）',
                    run: () => this._restoreBuiltinConflictPresets(rerender),
                },
            ],
        });
        items.push({
            label: '管理预设顺序（拖拽排序）…',
            title: '打开列表后按住行拖动即可调整顺序',
            run: () => this._showConflictPresetManager(rerender),
        });
        items.push({
            label: '从当前冲突自动生成预设…',
            run: () => this._autoConflictPreset(
                conflicts, choices, rerender),
        });
        items.push({
            label: `导入合并策略：${mergeLabels[this.conflictPresetMergeMode]}`,
            title: '覆盖 / 跳过 / 重命名同名预设（备份 JSON 与独立文件共用）',
            submenu: [
                ...(['overwrite', 'skip', 'rename'] as const).map(
                    (mode): MenuItem => ({
                        label: `${this.conflictPresetMergeMode === mode
                            ? '☑' : '☐'} ${mergeLabels[mode]}`,
                        run: () => this._setConflictPresetMergeMode(
                            mode, rerender),
                    })),
                ...this._conflictSourceMemoryItems(rerender),
            ],
        });
        if (items.length) items.push({ label: '', separator: true });
        items.push({
            label: this.pendingConflictRules.length
                ? `保存刚才 ${this.pendingConflictRules.length} 条规则为预设…`
                : '保存当前逐项选择为预设…',
            run: () => this._saveConflictPresetFromChoices(
                conflicts, choices, rerender),
        });
        items.push({
            label: '导出预设 JSON',
            run: () => this._exportConflictPresets(),
        });
        items.push({
            label: '导入预设 JSON…',
            run: () => this._importConflictPresets(),
        });
        return items;
    }

    private _saveConflictPresetFromChoices(
            conflicts: Array<Record<string, any>>,
            choices: Record<string, 'global' | 'overwrite' | 'keep'>,
            rerender: () => void): void {
        let rules: Array<{ keyword: string;
            choice: 'overwrite' | 'keep' }> = [];
        if (this.pendingConflictRules.length) {
            rules = this.pendingConflictRules.map((rule) => ({ ...rule }));
        } else {
            for (const view of conflicts) {
                const choice = choices[this._previewViewKey(view)];
                if (choice !== 'overwrite' && choice !== 'keep') continue;
                const keyword = String(view.name || '').trim();
                if (!keyword) continue;
                if (rules.some((rule) => rule.keyword === keyword
                    && rule.choice === choice)) continue;
                rules.push({ keyword: keyword.slice(0, 80), choice });
            }
        }
        if (!rules.length) {
            this.options.onToast?.('warning',
                '请先逐项选择冲突处理，或输入名称规则后再保存预设');
            return;
        }
        const defaultName = this.pendingConflictRules.length
            ? `规则 ${this.pendingConflictRules.length} 条` : '我的冲突预设';
        void this._promptText('保存冲突处理预设', defaultName)
            .then((name) => {
                const presetName = String(name || '').trim().slice(0, 40);
                if (!presetName) return;
                this.pendingConflictRules = [];
                this._storeConflictPreset(presetName, rules, rerender);
                this.options.onToast?.('success',
                    `已保存冲突预设：${presetName}`);
            });
    }

    private _storeConflictPreset(name: string,
            rules: Array<{ keyword: string; choice: 'overwrite' | 'keep' }>,
            rerender?: () => void): void {
        const preset = { name, rules };
        const index = this.heatmapConflictPresets.findIndex(
            (item) => item.name === name);
        this.heatmapConflictPresets = index >= 0
            ? this.heatmapConflictPresets.map((item, idx) =>
                (idx === index ? preset : item))
            : [...this.heatmapConflictPresets, preset].slice(-20);
        this._persistConflictPresets();
        rerender?.();
    }

    private _setConflictPresetMergeMode(
            mode: 'overwrite' | 'skip' | 'rename',
            rerender?: () => void, source = ''): void {
        this.conflictPresetMergeMode = mode;
        try {
            if (typeof localStorage !== 'undefined') {
                localStorage.setItem(CONFLICT_PRESET_MERGE_KEY, mode);
            }
        } catch { /* ignore */ }
        const sourceKey = conflictSourceKey(source);
        if (sourceKey) {
            this._rememberConflictPresetMergeForSource(mode, sourceKey);
        }
        this.options.onToast?.('info',
            `预设导入合并策略：${CONFLICT_MERGE_LABELS[mode]}`
            + (sourceKey ? `（已按来源「${sourceKey}」记住）` : ''));
        rerender?.();
    }

    /** 来源记忆查看 / 单条清除 / 全部清除 ✓ */
    private _conflictSourceMemoryItems(rerender?: () => void): MenuItem[] {
        const memory = loadConflictPresetMergeBySource();
        const entries = Object.entries(memory);
        return [
            { label: '', separator: true },
            {
                label: entries.length
                    ? `已记住来源（${entries.length}）`
                    : '已记住来源（暂无）',
                disabled: !entries.length,
                submenu: entries.map(([key, mode]): MenuItem => ({
                    label: `清除来源「${key}」（${CONFLICT_MERGE_LABELS[mode]}）`,
                    title: '点击清除该文件的合并策略记忆',
                    run: () => {
                        const map = loadConflictPresetMergeBySource();
                        delete map[key];
                        saveConflictPresetMergeBySource(map);
                        this.options.onToast?.('info',
                            `已清除来源记忆：${key}`);
                        rerender?.();
                    },
                })),
            },
            {
                label: '清除全部来源记忆',
                disabled: !entries.length,
                run: () => {
                    saveConflictPresetMergeBySource({});
                    this.options.onToast?.('info', '已清除全部来源记忆');
                    rerender?.();
                },
            },
        ];
    }

    private _rememberConflictPresetMergeForSource(
            mode: ConflictMergeMode, sourceKey: string): void {
        if (!sourceKey) return;
        const map = loadConflictPresetMergeBySource();
        map[sourceKey] = mode;
        saveConflictPresetMergeBySource(map);
    }

    private _mergeConflictPresets(incoming: Array<{
        name: string;
        rules: Array<{ keyword: string; choice: 'overwrite' | 'keep' }>;
    }>, actions?: ConflictPresetAction[]): number {
        let merged = [...this.heatmapConflictPresets];
        let added = 0;
        for (let idx = 0; idx < incoming.length; idx += 1) {
            const preset = incoming[idx];
            const index = merged.findIndex(
                (item) => item.name === preset.name);
            const mode = this.conflictPresetMergeMode;
            const fallback: ConflictPresetAction = index >= 0
                ? (mode === 'skip' ? 'skip'
                    : (mode === 'rename' ? 'rename' : 'overwrite'))
                : 'add';
            const action = actions?.[idx] || fallback;
            if (action === 'skip') continue;
            if (index >= 0) {
                if (action === 'rename' || action === 'add') {
                    let seq = 2;
                    let name = `${preset.name} (${seq})`.slice(0, 40);
                    while (merged.some((item) => item.name === name)) {
                        name = `${preset.name} (${++seq})`.slice(0, 40);
                    }
                    merged = [...merged, { ...preset, name }];
                } else {
                    merged[index] = preset;
                }
            } else {
                merged.unshift(preset);
            }
            added += 1;
        }
        this.heatmapConflictPresets = merged.slice(0, 20);
        if (added) this._persistConflictPresets();
        return added;
    }

    private _moveConflictPreset(name: string, offset: number,
                               rerender?: () => void): void {
        const index = this.heatmapConflictPresets.findIndex(
            (item) => item.name === name);
        if (index < 0) return;
        const target = offset > 0
            ? Math.min(this.heatmapConflictPresets.length - 1, index + offset)
            : Math.max(0, index + offset);
        if (target === index) return;
        const targetName = this.heatmapConflictPresets[target]?.name || '';
        this._reorderConflictPreset(name,
            targetName, rerender);
    }

    /** 把预设 fromName 换到 toName 的位置（拖拽 / 上移下移共用） ✓ */
    private _reorderConflictPreset(fromName: string, toName: string,
                                  rerender?: () => void): boolean {
        const from = this.heatmapConflictPresets.findIndex(
            (item) => item.name === fromName);
        const to = this.heatmapConflictPresets.findIndex(
            (item) => item.name === toName);
        if (from < 0 || to < 0 || from === to) return false;
        const next = [...this.heatmapConflictPresets];
        const [row] = next.splice(from, 1);
        next.splice(to, 0, row);
        this.heatmapConflictPresets = next;
        this._persistConflictPresets();
        this.options.onToast?.('info', '已调整冲突预设顺序');
        rerender?.();
        return true;
    }

    /** 预设管理器：真实拖拽排序（HTML5 draggable）✓ */
    private _showConflictPresetManager(rerender?: () => void): void {
        document.querySelector('.desk-conflict-preset-manager')?.remove();
        const overlay = document.createElement('div');
        overlay.className = 'desk-mask desk-conflict-preset-manager';
        const dialog = document.createElement('div');
        dialog.className = 'desk-dialog desk-dialog-wide';
        const title = document.createElement('div');
        title.className = 'desk-dialog-title';
        title.textContent = '冲突处理预设 · 拖拽排序';
        dialog.appendChild(title);
        const tip = document.createElement('div');
        tip.className = 'desk-muted';
        tip.textContent = '按住行拖动或用 ↑/↓ 按钮 / 方向键调整顺序（自动保存）；Delete 删除';
        dialog.appendChild(tip);
        const list = document.createElement('div');
        list.className = 'desk-conflict-preset-list';
        list.setAttribute('role', 'list');
        list.setAttribute('aria-label', '冲突处理预设列表');
        const refresh = (): void => {
            overlay.remove();
            this._showConflictPresetManager(rerender);
        };
        const total = this.heatmapConflictPresets.length;
        let dragging = '';
        if (!total) {
            const empty = document.createElement('div');
            empty.className = 'desk-muted';
            empty.textContent = '还没有冲突预设';
            list.appendChild(empty);
        }
        this.heatmapConflictPresets.forEach((preset, index) => {
            const row = document.createElement('div');
            row.className = 'desk-dialog-row desk-conflict-preset-row';
            row.draggable = true;
            row.tabIndex = 0;
            row.setAttribute('role', 'listitem');
            row.setAttribute('aria-label',
                `预设 ${preset.name}，第 ${index + 1} 个，共 ${total} 个；`
                + '方向键上/下调整顺序，Delete 删除');
            row.dataset.preset = preset.name;
            row.title = '拖动调整顺序（键盘 ↑ / ↓，Delete 删除）';
            const grip = document.createElement('span');
            grip.className = 'desk-conflict-preset-grip';
            grip.textContent = '⋮⋮';
            grip.setAttribute('aria-hidden', 'true');
            const up = document.createElement('button');
            up.type = 'button';
            up.className = 'desk-tool desk-conflict-preset-move';
            up.textContent = '↑';
            up.title = '上移（键盘 ↑）';
            up.setAttribute('aria-label', `上移预设 ${preset.name}`);
            up.disabled = index === 0;
            const down = document.createElement('button');
            down.type = 'button';
            down.className = 'desk-tool desk-conflict-preset-move';
            down.textContent = '↓';
            down.title = '下移（键盘 ↓）';
            down.setAttribute('aria-label', `下移预设 ${preset.name}`);
            down.disabled = index >= total - 1;
            const moveTo = (target: string): void => {
                if (!target || target === preset.name) return;
                if (this._reorderConflictPreset(preset.name, target)) refresh();
            };
            up.addEventListener('click', (event) => {
                event.stopPropagation();
                moveTo(this.heatmapConflictPresets[index - 1]?.name || '');
            });
            down.addEventListener('click', (event) => {
                event.stopPropagation();
                moveTo(this.heatmapConflictPresets[index + 1]?.name || '');
            });
            const name = document.createElement('span');
            name.className = 'desk-conflict-preset-name';
            name.textContent = `${index + 1}. ${preset.name}`;
            const count = document.createElement('span');
            count.className = 'desk-muted';
            count.textContent = `${preset.rules.length} 条规则`;
            const rename = document.createElement('button');
            rename.type = 'button';
            rename.className = 'desk-tool';
            rename.textContent = '重命名';
            rename.setAttribute('aria-label', `重命名预设 ${preset.name}`);
            rename.addEventListener('click', () => {
                this._renameConflictPreset(preset.name, refresh);
            });
            const del = document.createElement('button');
            del.type = 'button';
            del.className = 'desk-tool';
            del.textContent = '删除';
            del.setAttribute('aria-label', `删除预设 ${preset.name}`);
            del.addEventListener('click', () => {
                this._deleteConflictPreset(preset.name, refresh);
            });
            row.addEventListener('keydown', (event) => {
                if (event.key === 'ArrowUp') {
                    event.preventDefault();
                    moveTo(this.heatmapConflictPresets[index - 1]?.name || '');
                } else if (event.key === 'ArrowDown') {
                    event.preventDefault();
                    moveTo(this.heatmapConflictPresets[index + 1]?.name || '');
                } else if (event.key === 'Home') {
                    event.preventDefault();
                    moveTo(this.heatmapConflictPresets[0]?.name || '');
                } else if (event.key === 'End') {
                    event.preventDefault();
                    moveTo(this.heatmapConflictPresets[total - 1]?.name || '');
                } else if (event.key === 'Delete') {
                    event.preventDefault();
                    this._deleteConflictPreset(preset.name, refresh);
                }
            });
            row.addEventListener('dragstart', (event) => {
                dragging = preset.name;
                row.classList.add('dragging');
                try {
                    event.dataTransfer?.setData('text/plain', preset.name);
                    if (event.dataTransfer) {
                        event.dataTransfer.effectAllowed = 'move';
                    }
                } catch { /* ignore */ }
            });
            row.addEventListener('dragend', () => {
                row.classList.remove('dragging');
                dragging = '';
            });
            row.addEventListener('dragover', (event) => {
                if (!dragging || dragging === preset.name) return;
                event.preventDefault();
                row.classList.add('drop-target');
            });
            row.addEventListener('dragleave', () =>
                row.classList.remove('drop-target'));
            row.addEventListener('drop', (event) => {
                event.preventDefault();
                row.classList.remove('drop-target');
                const from = dragging
                    || String(event.dataTransfer?.getData('text/plain') || '');
                dragging = '';
                if (!from || from === preset.name) return;
                if (this._reorderConflictPreset(from, preset.name)) {
                    refresh();
                }
            });
            row.append(grip, up, down, name, count, rename, del);
            list.appendChild(row);
        });
        dialog.appendChild(list);
        const actions = document.createElement('div');
        actions.className = 'desk-dialog-actions';
        const close = document.createElement('button');
        close.type = 'button';
        close.className = 'desk-tool on';
        close.textContent = '关闭';
        close.addEventListener('click', () => overlay.remove());
        actions.appendChild(close);
        dialog.appendChild(actions);
        overlay.addEventListener('mousedown', (event) => {
            if (event.target === overlay) overlay.remove();
        });
        overlay.appendChild(dialog);
        document.body.appendChild(overlay);
    }

    private _restoreBuiltinConflictPresets(rerender?: () => void): void {
        let merged = [...this.heatmapConflictPresets];
        for (const template of CONFLICT_PRESET_TEMPLATES) {
            const copy = {
                name: template.name,
                rules: template.rules.map((rule) => ({ ...rule })),
            };
            const index = merged.findIndex(
                (item) => item.name === copy.name);
            if (index >= 0) merged[index] = copy;
            else merged.push(copy);
        }
        this.heatmapConflictPresets = merged.slice(-20);
        this._persistConflictPresets();
        this.options.onToast?.('success', '已恢复内置示例预设');
        rerender?.();
    }

    private _addConflictPresetTemplate(
            template: { name: string; rules: Array<{
                keyword: string; choice: 'overwrite' | 'keep' }> },
            rerender?: () => void): void {
        if (this.heatmapConflictPresets.some(
            (item) => item.name === template.name)) {
            this.options.onToast?.('info', '该示例预设已存在');
            return;
        }
        this.heatmapConflictPresets = [...this.heatmapConflictPresets, {
            name: template.name,
            rules: template.rules.map((rule) => ({ ...rule })),
        }].slice(-20);
        this._persistConflictPresets();
        this.options.onToast?.('success',
            `已添加示例预设：${template.name}`);
        rerender?.();
    }

    private _autoConflictPreset(
            conflicts: Array<Record<string, any>>,
            choices: Record<string, 'global' | 'overwrite' | 'keep'>,
            rerender: () => void): void {
        const fallback = this.heatmapImportStrategy === 'overwrite'
            ? 'overwrite' : 'keep';
        const rules: Array<{ keyword: string;
            choice: 'overwrite' | 'keep' }> = [];
        for (const view of conflicts) {
            const choice = choices[this._previewViewKey(view)];
            const finalChoice = choice === 'overwrite' || choice === 'keep'
                ? choice : fallback;
            const keyword = String(view.name || '').trim().slice(0, 80);
            if (!keyword) continue;
            if (rules.some((rule) => rule.keyword === keyword)) continue;
            rules.push({ keyword, choice: finalChoice });
        }
        if (!rules.length) {
            this.options.onToast?.('warning',
                '当前没有可生成预设的冲突视图');
            return;
        }
        void this._promptText('从当前冲突生成预设', '当前冲突预设')
            .then((name) => {
                const presetName = String(name || '').trim().slice(0, 40);
                if (!presetName) return;
                this._storeConflictPreset(presetName, rules, rerender);
                this.options.onToast?.('success',
                    `已生成冲突预设：${presetName}`);
            });
    }

    private _renameConflictPreset(name: string,
                                 rerender?: () => void): void {
        const preset = this.heatmapConflictPresets.find(
            (item) => item.name === name);
        if (!preset) return;
        void this._promptText('重命名冲突预设', name).then((next) => {
            const nextName = String(next || '').trim().slice(0, 40);
            if (!nextName || nextName === name) return;
            if (this.heatmapConflictPresets.some(
                (item) => item.name === nextName)) {
                this.options.onToast?.('warning',
                    `已存在同名预设：${nextName}`);
                return;
            }
            this.heatmapConflictPresets = this.heatmapConflictPresets.map(
                (item) => (item.name === name
                    ? { ...item, name: nextName } : item));
            this._persistConflictPresets();
            this.options.onToast?.('success', `已重命名为：${nextName}`);
            rerender?.();
        });
    }

    private _moveConflictRule(presetName: string, index: number,
            direction: -1 | 1, rerender?: () => void): void {
        const current = this.heatmapConflictPresets.find(
            (item) => item.name === presetName);
        if (!current) return;
        const target = index + direction;
        if (index < 0 || index >= current.rules.length
            || target < 0 || target >= current.rules.length) return;
        const rules = current.rules.map((rule) => ({ ...rule }));
        const [row] = rules.splice(index, 1);
        rules.splice(target, 0, row);
        this.heatmapConflictPresets = this.heatmapConflictPresets.map(
            (item) => (item.name === presetName
                ? { ...item, rules } : item));
        this._persistConflictPresets();
        this.options.onToast?.('info',
            `已调整预设「${presetName}」规则顺序`);
        rerender?.();
    }

    private _deleteConflictRule(presetName: string, index: number,
            rerender?: () => void): void {
        const current = this.heatmapConflictPresets.find(
            (item) => item.name === presetName);
        if (!current || index < 0 || index >= current.rules.length) return;
        if (current.rules.length <= 1) {
            this.options.onToast?.('warning',
                '预设至少保留一条规则，可直接删除预设');
            return;
        }
        this.heatmapConflictPresets = this.heatmapConflictPresets.map(
            (item) => (item.name === presetName
                ? { ...item,
                    rules: item.rules.filter((_, idx) => idx !== index) }
                : item));
        this._persistConflictPresets();
        this.options.onToast?.('info',
            `已删除预设「${presetName}」中的规则`);
        rerender?.();
    }

    private _deleteConflictPreset(name: string,
                                 rerender?: () => void): void {
        const next = this.heatmapConflictPresets.filter(
            (item) => item.name !== name);
        if (next.length === this.heatmapConflictPresets.length) return;
        this.heatmapConflictPresets = next;
        this._persistConflictPresets();
        this.options.onToast?.('info', `已删除冲突预设：${name}`);
        rerender?.();
    }

    private _pinConflictPreset(name: string,
                              rerender?: () => void): void {
        const index = this.heatmapConflictPresets.findIndex(
            (item) => item.name === name);
        if (index <= 0) return;
        const preset = this.heatmapConflictPresets[index];
        this.heatmapConflictPresets = [preset,
            ...this.heatmapConflictPresets.filter(
                (_, idx) => idx !== index)];
        this._persistConflictPresets();
        this.options.onToast?.('info', `已置顶预设：${name}`);
        rerender?.();
    }

    private _duplicateConflictPreset(name: string,
                                     rerender?: () => void): void {
        const preset = this.heatmapConflictPresets.find(
            (item) => item.name === name);
        if (!preset) return;
        void this._promptText('复制冲突预设',
            `${name} 副本`.slice(0, 40)).then((next) => {
            const nextName = String(next || '').trim().slice(0, 40);
            if (!nextName) return;
            if (this.heatmapConflictPresets.some(
                (item) => item.name === nextName)) {
                this.options.onToast?.('warning',
                    `已存在同名预设：${nextName}`);
                return;
            }
            this._storeConflictPreset(nextName,
                preset.rules.map((rule) => ({ ...rule })), rerender);
            this.options.onToast?.('success', `已复制预设：${nextName}`);
        });
    }

    private _conflictPresetsExportText(): string {
        return JSON.stringify({
            schema: 'minibt.heatmap.conflict_presets',
            version: 1,
            exported_at: new Date().toISOString(),
            presets: this.heatmapConflictPresets.map((preset) => ({
                name: preset.name,
                rules: preset.rules.map((rule) => ({ ...rule })),
            })),
        }, null, 2);
    }

    private _exportConflictPresets(): void {
        if (!this.heatmapConflictPresets.length) {
            this.options.onToast?.('warning', '还没有冲突预设');
            return;
        }
        const text = this._conflictPresetsExportText();
        const now = new Date();
        const pad = (value: number) => String(value).padStart(2, '0');
        const stamp = `${now.getFullYear()}${pad(now.getMonth() + 1)}`
            + `${pad(now.getDate())}-${pad(now.getHours())}`
            + `${pad(now.getMinutes())}${pad(now.getSeconds())}`;
        if (this.options.onExportCsv) {
            this.options.onExportCsv(
                `heatmap-conflict-presets-${stamp}.json`, text);
            this.options.onToast?.('success',
                `已导出 ${this.heatmapConflictPresets.length} 个冲突预设`);
        } else {
            try {
                void navigator.clipboard?.writeText(text);
                this.options.onToast?.('info',
                    '冲突预设 JSON 已复制到剪贴板');
            } catch { /* ignore */ }
        }
    }

    private _importConflictPresets(): void {
        this._pickJsonFile((text, fileName) =>
            this._importConflictPresetsText(text, fileName));
    }

    private _importConflictPresetsText(text: string, fileName = ''): void {
        let parsed: unknown;
        try {
            parsed = JSON.parse(text);
        } catch {
            this.options.onToast?.('warning', '冲突预设 JSON 解析失败');
            return;
        }
        const record = parsed && typeof parsed === 'object'
            ? parsed as Record<string, any> : null;
        const raw = Array.isArray(parsed)
            ? parsed
            : (record && Array.isArray(record.presets)
                ? record.presets : []);
        const incoming = this._normalizeConflictPresets(raw);
        if (!incoming.length) {
            this.options.onToast?.('warning', '文件中没有可用冲突预设');
            return;
        }
        this._showConflictPresetImportPreview(incoming,
            conflictSourceKey(fileName));
    }

    private _showConflictPresetImportPreview(
            incoming: Array<{ name: string; rules: Array<{
                keyword: string; choice: 'overwrite' | 'keep' }> }>,
            source = '',
            overrides: ConflictPresetAction[] = []): void {
        const sourceKey = conflictSourceKey(source);
        if (sourceKey) {
            const saved = loadConflictPresetMergeBySource()[sourceKey];
            if (saved) this.conflictPresetMergeMode = saved;
        }
        const existing = new Set(
            this.heatmapConflictPresets.map((item) => item.name));
        const actionLabels: Record<ConflictPresetAction, string> = {
            add: '新增', overwrite: '覆盖', rename: '重命名', skip: '跳过',
        };
        const buckets: Record<ConflictPresetAction, string[]> = {
            add: [], overwrite: [], rename: [], skip: [],
        };
        const actions: ConflictPresetAction[] = [];
        for (let idx = 0; idx < incoming.length; idx += 1) {
            const preset = incoming[idx];
            let action: ConflictPresetAction;
            if (overrides[idx]) action = overrides[idx];
            else if (!existing.has(preset.name)) action = 'add';
            else {
                const mode = this.conflictPresetMergeMode;
                action = mode === 'skip' ? 'skip'
                    : (mode === 'rename' ? 'rename' : 'overwrite');
            }
            if (action === 'skip') {
                actions.push('skip');
                buckets.skip.push(`跳过：${preset.name}`);
                continue;
            }
            if (action === 'rename'
                || (action === 'add' && existing.has(preset.name))) {
                let seq = 2;
                let name = `${preset.name} (${seq})`.slice(0, 40);
                while (existing.has(name)) {
                    name = `${preset.name} (${++seq})`.slice(0, 40);
                }
                existing.add(name);
                buckets.rename.push(`重命名：${preset.name} → ${name}`);
                actions.push('rename');
                continue;
            }
            if (existing.has(preset.name) && action === 'overwrite') {
                buckets.overwrite.push(`覆盖：${preset.name}`);
                actions.push('overwrite');
            } else {
                existing.add(preset.name);
                buckets.add.push(`新增：${preset.name}`);
                actions.push('add');
            }
        }
        const groupDefs: Array<[ConflictPresetAction, string]> = [
            ['add', '新增'], ['overwrite', '覆盖'], ['rename', '重命名'],
            ['skip', '跳过'],
        ];
        const planItems: MenuItem[] = [];
        for (const [action, label] of groupDefs) {
            const rows = buckets[action];
            if (!rows.length) continue;
            if (planItems.length) {
                planItems.push({ label: '', separator: true });
            }
            planItems.push({
                label: `${label}（${rows.length}）`, disabled: true,
            });
            for (const row of rows.slice(0, 12)) {
                planItems.push({ label: row.slice(0, 100), disabled: true });
            }
            if (rows.length > 12) {
                planItems.push({
                    label: `… 其余 ${rows.length - 12} 个`, disabled: true,
                });
            }
        }
        const overrideItems: MenuItem[] = incoming.slice(0, 20).map(
            (preset, idx): MenuItem => ({
                label: `第 ${idx + 1} 个：${preset.name} → `
                    + `${actionLabels[actions[idx]]}`,
                title: '逐条选择该预设的导入动作',
                submenu: (['add', 'overwrite', 'rename', 'skip'] as const)
                    .map((act): MenuItem => ({
                        label: `${actions[idx] === act ? '☑' : '☐'} `
                            + `${actionLabels[act]}`,
                        run: () => {
                            const next = actions.slice();
                            next[idx] = act;
                            this._showConflictPresetImportPreview(
                                incoming, sourceKey, next);
                        },
                    })),
            }));
        const hasOverrides = overrides.some((item) => !!item);
        const changeCount = actions.filter((act) => act !== 'skip').length;
        const skipCount = actions.length - changeCount;
        const items: MenuItem[] = [
            { label: `导入冲突预设（${incoming.length} 个）`, disabled: true },
            {
                label: `合并策略：${CONFLICT_MERGE_LABELS[
                    this.conflictPresetMergeMode]}`
                    + (sourceKey ? `（来源记忆：${sourceKey}）` : ''),
                title: '按导入文件来源记住合并策略，下次同名文件自动沿用',
                submenu: [
                    ...(['overwrite', 'skip', 'rename'] as const).map(
                        (mode): MenuItem => ({
                            label: `${this.conflictPresetMergeMode === mode
                                ? '☑' : '☐'} ${CONFLICT_MERGE_LABELS[mode]}`,
                            run: () => this._setConflictPresetMergeMode(
                                mode, () => this._showConflictPresetImportPreview(
                                    incoming, sourceKey), sourceKey),
                        })),
                    ...(sourceKey ? [
                        { label: '', separator: true },
                        {
                            label: `清除当前来源记忆（${sourceKey}）`,
                            run: () => {
                                const map = loadConflictPresetMergeBySource();
                                delete map[sourceKey];
                                saveConflictPresetMergeBySource(map);
                                this.options.onToast?.('info',
                                    `已清除来源记忆：${sourceKey}`);
                                this._showConflictPresetImportPreview(
                                    incoming, sourceKey);
                            },
                        },
                    ] as MenuItem[] : []),
                ],
            },
            {
                label: `变更摘要：新增 ${buckets.add.length}`
                    + ` / 覆盖 ${buckets.overwrite.length}`
                    + ` / 重命名 ${buckets.rename.length}`
                    + ` / 跳过 ${buckets.skip.length}`,
                disabled: true,
            },
            {
                label: '撤销逐条动作修改',
                disabled: !hasOverrides,
                run: () => this._showConflictPresetImportPreview(
                    incoming, sourceKey),
            },
            { label: '', separator: true },
            { label: '逐条动作（点开可单独修改）', disabled: true },
            ...overrideItems,
            ...(incoming.length > 20 ? [{
                label: `… 其余 ${incoming.length - 20} 个按默认动作`,
                disabled: true,
            }] as MenuItem[] : []),
            { label: '', separator: true },
            ...planItems,
            { label: '', separator: true },
            {
                label: `确认导入（变更 ${changeCount} 项`
                    + (skipCount ? ` / 跳过 ${skipCount}` : '') + '）',
                run: () => {
                    if (sourceKey) {
                        this._rememberConflictPresetMergeForSource(
                            this.conflictPresetMergeMode, sourceKey);
                    }
                    const added = this._mergeConflictPresets(
                        incoming, actions);
                    this.options.onToast?.(added ? 'success' : 'info',
                        added ? `已导入 ${added} 个冲突预设`
                            : '没有新增冲突预设（同名已跳过）');
                },
            },
            {
                label: '取消导入',
                run: () => this.options.onToast?.('info',
                    '已取消导入冲突预设'),
            },
        ];
        const cx = typeof window !== 'undefined'
            ? Math.round(window.innerWidth / 2) : 100;
        const cy = typeof window !== 'undefined'
            ? Math.round(window.innerHeight / 3) : 100;
        showMenu(cx, cy, items);
    }

    private _showImportConflictMenu(
            incoming: Array<Record<string, any>>,
            skipped: number,
            record: Record<string, any> | null,
            conflicts: Array<Record<string, any>>,
            allowTemplates = true,
            restoreStrategy = false,
            conflictChoices: Record<string,
                'global' | 'overwrite' | 'keep'> = {}): void {
        const menuItems: MenuItem[] = [
            {
                label: `发现 ${conflicts.length} 个同名 / 同 ID 视图`,
                disabled: true,
            },
            { label: '', separator: true },
            {
                label: `覆盖同名（${conflicts.length}）`,
                title: '用导入的同名视图替换已有视图',
                run: () => this._applyImportedViews(
                    incoming, 'overwrite', skipped, record,
                    restoreStrategy, allowTemplates, conflictChoices),
            },
            {
                label: '保留两者（自动重命名）',
                title: '保留已有视图，导入的同名视图自动加序号',
                run: () => this._applyImportedViews(
                    incoming, 'keep', skipped, record,
                    restoreStrategy, allowTemplates, conflictChoices),
            },
            {
                label: '只导入规则 (delta_rules)',
                title: '不导入视图，只合并文件里的分组 / 行业区间规则',
                run: () => this._applyImportedRulesOnly(
                    incoming, record, restoreStrategy, allowTemplates),
            },
            { label: '', separator: true },
            {
                label: `冲突处理预设（${this.heatmapConflictPresets.length}）`,
                title: '把常用名称规则保存为命名预设，下次导入一键应用',
                submenu: this._conflictPresetMenuItems(
                    conflicts, conflictChoices,
                    () => this._showImportConflictMenu(incoming, skipped,
                        record, conflicts, allowTemplates,
                        restoreStrategy, conflictChoices)),
            },
            {
                label: '记住导入策略',
                title: '以后多文件导入冲突时直接应用，不再询问',
                submenu: [
                    {
                        label: '始终覆盖同名',
                        run: () => this._rememberImportStrategy(
                            'overwrite', incoming, skipped, record,
                            allowTemplates, conflictChoices),
                    },
                    {
                        label: '始终保留两者',
                        run: () => this._rememberImportStrategy(
                            'keep', incoming, skipped, record,
                            allowTemplates, conflictChoices),
                    },
                    {
                        label: '始终只导入规则',
                        run: () => this._rememberImportStrategy(
                            'rules', incoming, skipped, record,
                            allowTemplates, conflictChoices),
                    },
                    { label: '', separator: true },
                    {
                        label: this.heatmapImportStrategy
                            ? '每次询问（清除记忆）' : '每次询问',
                        run: () => {
                            this._setImportStrategy('');
                            this.options.onToast?.('info',
                                '已恢复每次询问导入策略');
                            this._showImportConflictMenu(incoming, skipped,
                                record, conflicts, allowTemplates,
                                restoreStrategy, conflictChoices);
                        },
                    },
                ],
            },
            { label: '', separator: true },
            {
                label: '取消导入',
                run: () => this.options.onToast?.('info', '已取消导入视图'),
            },
        ];
        const x = typeof window !== 'undefined'
            ? Math.round(window.innerWidth / 2) : 100;
        const y = typeof window !== 'undefined'
            ? Math.round(window.innerHeight / 3) : 100;
        showMenu(x, y, menuItems);
    }

    private _setImportStrategy(
            strategy: '' | 'overwrite' | 'keep' | 'rules'): void {
        this.heatmapImportStrategy = strategy;
        this.options.onHeatmapSettingChange?.(
            'quote_heatmap_import_strategy', strategy);
    }

    private _rememberImportStrategy(
            strategy: 'overwrite' | 'keep' | 'rules',
            incoming: Array<Record<string, any>>,
            skipped: number,
            record: Record<string, any> | null,
            allowTemplates = true,
            conflictChoices: Record<string,
                'global' | 'overwrite' | 'keep'> = {}): void {
        this._setImportStrategy(strategy);
        this.options.onToast?.('info',
            `已记住导入策略：${this._importStrategyLabel(strategy)}`);
        if (strategy === 'rules') {
            this._applyImportedRulesOnly(incoming, record, false,
                allowTemplates);
        } else {
            this._applyImportedViews(incoming, strategy, skipped, record,
                false, allowTemplates, conflictChoices);
        }
    }

    private _applyImportedViews(
            incoming: Array<Record<string, any>>,
            strategy: 'overwrite' | 'keep',
            skipped: number,
            record: Record<string, any> | null,
            restoreStrategy = true,
            mergeTemplates = true,
            conflictChoices: Record<string,
                'global' | 'overwrite' | 'keep'> = {}): void {
        const originalNames = new Set(
            this.heatmapViews.map((item) => String(item?.name || '')));
        const originalIds = new Set(
            this.heatmapViews.map((item) => String(item?.id || '')));
        const choices = conflictChoices || {};
        const effectiveStrategy = (view: Record<string, any>):
            'overwrite' | 'keep' => {
            const choice = choices[this._previewViewKey(view)] || 'global';
            if (choice === 'overwrite' || choice === 'keep') return choice;
            return strategy;
        };
        const dropNames = new Set<string>();
        const dropIds = new Set<string>();
        for (const view of incoming) {
            const name = String(view.name || '');
            const id = String(view.id || '');
            const conflict = originalNames.has(name) || originalIds.has(id);
            if (conflict && effectiveStrategy(view) === 'overwrite') {
                dropNames.add(name);
                dropIds.add(id);
            }
        }
        let base = [...this.heatmapViews];
        if (dropNames.size || dropIds.size) {
            base = base.filter((item) =>
                !dropNames.has(String(item?.name || ''))
                && !dropIds.has(String(item?.id || '')));
        }
        const existingIds = new Set(
            base.map((item) => String(item?.id || '')));
        const existingNames = new Set(
            base.map((item) => String(item?.name || '')));
        const prepared: Array<Record<string, any>> = [];
        let added = 0;
        for (const view of incoming) {
            let id = String(view.id || `v${Date.now()}${added}`);
            if (existingIds.has(id)) {
                id = `v${Date.now()}${Math.floor(Math.random() * 1000)}`;
            }
            const baseName = String(view.name || '导入视图');
            let name = baseName;
            let seq = 2;
            while (existingNames.has(name)) name = `${baseName} (${seq++})`;
            prepared.push({ ...view, id, name });
            existingIds.add(id);
            existingNames.add(name);
            added += 1;
        }
        this.heatmapViews = [...prepared, ...base].slice(0, 20);
        this.options.onHeatmapViewsChange?.([...this.heatmapViews]);
        const viewCarriesRules = incoming.some((view) => {
            const state = view.state as Record<string, any> | undefined;
            return !!state && Array.isArray(state.deltaRules)
                && state.deltaRules.length > 0;
        });
        if (!viewCarriesRules) {
            const topRules = this._normalizeDeltaRules(
                record?.delta_rules ?? record?.rules);
            if (topRules.length) {
                this._mergeDeltaRules(topRules);
                this._saveHeatmapState();
                this._emitHeatmap(true);
            }
        }
        this._applyImportedExtras(record, restoreStrategy, mergeTemplates);
        this.options.onToast?.('success',
            `${strategy === 'overwrite' ? '已覆盖导入' : '已导入'} ${added} 个视图`
            + (skipped ? `（忽略 ${skipped} 个无效项）` : ''));
    }

    private _applyImportedRulesOnly(
            incoming: Array<Record<string, any>>,
            record: Record<string, any> | null,
            restoreStrategy = true,
            mergeTemplates = true): void {
        const collected: unknown[] = [];
        const topRules = record?.delta_rules ?? record?.rules;
        if (Array.isArray(topRules)) collected.push(...topRules);
        for (const view of incoming) {
            const state = view.state as Record<string, any> | undefined;
            if (state && Array.isArray(state.deltaRules)) {
                collected.push(...state.deltaRules);
            }
        }
        const rules = this._normalizeDeltaRules(collected);
        this._applyImportedExtras(record, restoreStrategy, mergeTemplates);
        if (!rules.length) {
            this.options.onToast?.('warning', '文件里没有可导入的区间规则');
            return;
        }
        this._mergeDeltaRules(rules);
        this._saveHeatmapState();
        this._emitHeatmap(true);
        this.options.onToast?.('success',
            `只导入了 ${rules.length} 条区间规则`);
        this.heatmapStatus.textContent = '热力图：计算区间变化…';
    }

    private _applyImportedExtras(
            record: Record<string, any> | null,
            restoreStrategy = true,
            mergeTemplates = true): void {
        if (!record) return;
        const parts: string[] = [];
        if (restoreStrategy) {
            const strategy = String(record.import_strategy || '');
            if (['overwrite', 'keep', 'rules'].includes(strategy)
                && this.heatmapImportStrategy !== strategy) {
                this._setImportStrategy(
                    strategy as 'overwrite' | 'keep' | 'rules');
                parts.push(`导入策略：${this._importStrategyLabel(strategy)}`);
            }
        }
        const rawTemplates = mergeTemplates
            ? record.snapshot_templates : null;
        if (Array.isArray(rawTemplates)) {
            const incoming = this._normalizeSnapshotTemplates(rawTemplates);
            if (incoming.length) {
                const merged = [...this.heatmapSnapshotTemplates];
                for (const template of incoming) {
                    const index = merged.findIndex(
                        (item) => String(item.name || '') === template.name);
                    if (index >= 0) merged[index] = template;
                    else merged.unshift(template);
                }
                this.heatmapSnapshotTemplates = merged.slice(0, 20);
                this._persistSnapshotTemplates();
                parts.push(`${incoming.length} 个快照模板`);
            }
        }
        if (mergeTemplates) {
            const rawUndoLimit = Number(record.template_undo_limit);
            if ([3, 5, 10].includes(rawUndoLimit)
                && rawUndoLimit !== this.heatmapTemplateUndoLimit) {
                this.heatmapTemplateUndoLimit = rawUndoLimit;
                this.options.onHeatmapSettingChange?.(
                    'quote_heatmap_template_undo_limit', rawUndoLimit);
                parts.push(`撤销栈容量 ${rawUndoLimit} 步`);
            }
            if (Array.isArray(record.template_undo)) {
                const incomingUndo = this._normalizeTemplateUndoStack(
                    record.template_undo);
                if (incomingUndo.length) {
                    this.heatmapTemplateUndoStack = incomingUndo
                        .slice(-this._templateUndoLimit());
                    this._persistTemplateUndo();
                    this._syncHeatmapStatusSuffixes();
                    parts.push(`${incomingUndo.length} 步模板撤销历史`);
                }
            }
            const mergeMode = String(record.conflict_preset_merge || '');
            if (['overwrite', 'skip', 'rename'].includes(mergeMode)) {
                this.conflictPresetMergeMode =
                    mergeMode as 'overwrite' | 'skip' | 'rename';
                try {
                    if (typeof localStorage !== 'undefined') {
                        localStorage.setItem(CONFLICT_PRESET_MERGE_KEY,
                            mergeMode);
                    }
                } catch { /* ignore */ }
                parts.push(`冲突合并策略：${
                    CONFLICT_MERGE_LABELS[mergeMode]}`);
            }
            if (Array.isArray(record.conflict_presets)) {
                const incomingPresets = this._normalizeConflictPresets(
                    record.conflict_presets);
                if (incomingPresets.length) {
                    const added = this._mergeConflictPresets(incomingPresets);
                    if (added) parts.push(`${added} 个冲突预设`);
                }
            }
        }
        if (parts.length) {
            this.options.onToast?.('info',
                `已随备份恢复：${parts.join('、')}`);
        }
    }

    private _viewsExportText(): string {
        return JSON.stringify({
            schema: 'minibt.heatmap.views',
            version: 1,
            exported_at: new Date().toISOString(),
            delta_rules: this.heatmapDeltaRules.map((rule) => ({ ...rule })),
            import_strategy: this.heatmapImportStrategy,
            snapshot_templates: this.heatmapSnapshotTemplates.map(
                (item) => ({
                    ...item,
                    policy: Object.fromEntries(
                        Object.entries(item.policy || {}).map(
                            ([market, value]) => [market,
                                { ...(value as object) }])),
                })),
            conflict_preset_merge: this.conflictPresetMergeMode,
            conflict_presets: this.heatmapConflictPresets.map((preset) => ({
                name: preset.name,
                rules: preset.rules.map((rule) => ({ ...rule })),
            })),
            template_undo_limit: this._templateUndoLimit(),
            template_undo: this.heatmapTemplateUndoStack.map((item) => ({
                ...item,
                policy: Object.fromEntries(
                    Object.entries(item.policy || {}).map(
                        ([market, value]) => [market,
                            { ...(value as object) }])),
                context: { ...item.context },
            })),
            views: this.heatmapViews,
        }, null, 2);
    }

    private _copyViewsJson(): void {
        if (!this.heatmapViews.length) {
            this.options.onToast?.('warning', '还没有保存的视图');
            return;
        }
        const text = this._viewsExportText();
        try {
            void navigator.clipboard?.writeText(text);
            this.options.onToast?.('info', '视图 JSON 已复制到剪贴板');
        } catch {
            this.options.onToast?.('warning', '复制失败，请用导出视图 JSON');
        }
    }

    private _exportHeatmapViews(): void {
        if (!this.heatmapViews.length) {
            this.options.onToast?.('warning', '还没有保存的视图');
            return;
        }
        const text = this._viewsExportText();
        const now = new Date();
        const pad = (value: number) => String(value).padStart(2, '0');
        const stamp = `${now.getFullYear()}${pad(now.getMonth() + 1)}`
            + `${pad(now.getDate())}-${pad(now.getHours())}`
            + `${pad(now.getMinutes())}${pad(now.getSeconds())}`;
        if (this.options.onExportCsv) {
            this.options.onExportCsv(
                `heatmap-views-${stamp}.json`, text);
            this.options.onToast?.('success',
                `已导出 ${this.heatmapViews.length} 个视图`);
        } else {
            try {
                void navigator.clipboard?.writeText(text);
                this.options.onToast?.('info', '视图 JSON 已复制到剪贴板');
            } catch { /* ignore */ }
        }
    }

    private _sendViewsToPi(): void {
        if (!this.heatmapViews.length) {
            this.options.onToast?.('warning', '还没有保存的视图');
            return;
        }
        const text = [
            '请保存下面这些行情热力图视图（JSON）：',
            '```json',
            this._viewsExportText(),
            '```',
        ].join('\n');
        if (this.options.onSendToPi) {
            this.options.onSendToPi(text);
        } else {
            try {
                void navigator.clipboard?.writeText(text);
                this.options.onToast?.('info', '视图 JSON 已复制到剪贴板');
            } catch { /* ignore */ }
        }
    }

    private _deleteHeatmapView(id: string): void {
        const before = this.heatmapViews.length;
        this.heatmapViews = this.heatmapViews.filter(
            (item) => String(item?.id || '') !== id);
        if (this.heatmapViews.length === before) return;
        this.options.onHeatmapViewsChange?.([...this.heatmapViews]);
        this.options.onToast?.('info', '已删除视图');
    }

    private _applyHeatmapView(view: Record<string, any>): void {
        if (!view || typeof view !== 'object') return;
        const filter = (view.filter && typeof view.filter === 'object')
            ? view.filter as Record<string, unknown> : null;
        if (filter) {
            this.setFilter({
                market: String(filter.market || ''),
                type: String(filter.type || ''),
                exchange: String(filter.exchange || ''),
                text: String(filter.text || ''),
            });
            this._syncChipsSelection();
        }
        const state = (view.state && typeof view.state === 'object')
            ? view.state as Record<string, unknown> : {};
        this._applyHeatmapState(state);
        if (view.spec && typeof view.spec === 'object') {
            this.heatmapScreenerSpec = {
                ...(view.spec as Record<string, unknown>),
            };
        } else if (state.screenerSpec
            && typeof state.screenerSpec === 'object') {
            this.heatmapScreenerSpec = {
                ...(state.screenerSpec as Record<string, unknown>),
            };
        }
        if (Array.isArray(view.symbols)) {
            this.heatmapScreenerSymbols = view.symbols
                .map(String).filter(Boolean).slice(0, 3000);
        }
        if (state.scope === 'screener'
            && this.heatmapScreenerSymbols.length) {
            this.heatmapScope = 'screener';
            if (this.heatmapScopeSelect) {
                this.heatmapScopeSelect.value = 'screener';
            }
        }
        this._syncRerunButton();
        this._saveHeatmapState();
        if (this.view !== 'heatmap') this.setView('heatmap');
        this._emitHeatmap(true);
        this.heatmapStatus.textContent = '热力图：加载视图…';
    }

    private _cooldownBar(remain: number, total: number): string {
        const totalSafe = Number(total) > 0 ? Number(total) : 300;
        const ratio = Math.max(0, Math.min(1, Number(remain) / totalSafe));
        const width = 8;
        const filled = Math.round(ratio * width);
        return '▰'.repeat(filled) + '▱'.repeat(Math.max(0, width - filled));
    }

    private _latencySparkline(history: unknown): string {
        if (!Array.isArray(history)) return '';
        const values: number[] = [];
        for (const row of history) {
            if (!row || typeof row !== 'object') continue;
            const item = row as { ok?: unknown; ms?: unknown };
            if (item.ok === false) continue;
            const ms = Number(item.ms);
            if (Number.isFinite(ms) && ms >= 0) values.push(ms);
        }
        if (!values.length) return '';
        const bars = '▁▂▃▄▅▆▇█';
        const recent = values.slice(-12);
        const max = Math.max(...recent);
        const min = Math.min(...recent);
        const span = max - min || 1;
        return recent.map((value) => {
            const level = Math.round(
                ((value - min) / span) * (bars.length - 1));
            return bars[Math.max(0, Math.min(bars.length - 1, level))];
        }).join('');
    }

    private _scheduleTableScopeEmit(): void {
        if (this.heatmapScope !== 'table' || this.view !== 'heatmap') return;
        if (this.tableScopeTimer !== undefined) {
            window.clearTimeout(this.tableScopeTimer);
        }
        this.tableScopeTimer = window.setTimeout(() => {
            this.tableScopeTimer = undefined;
            if (this.heatmapScope === 'table' && this.view === 'heatmap') {
                this._emitHeatmap(true);
            }
        }, 250);
    }

    private _resetCooldown(market = ''): void {
        const payload: Record<string, unknown> = {
            enabled: this.view === 'heatmap', reset_cooldown: true,
        };
        if (market) payload.reset_market = market;
        this.options.onHeatmapChange?.(payload);
        this.heatmapStatus.textContent = market
            ? `热力图：重置 ${market} 东财冷却…`
            : '热力图：重置东财冷却…';
    }

    private _refreshHeatmapSources(probe = false): void {
        this.options.onHeatmapSourcesRefresh?.(
            this._currentSourceMarket(), probe);
    }

    private _probeEastmoneyNow(market: string): void {
        const label = market === 'ALL' ? '全部市场' : market;
        this.heatmapProbePending = Date.now();
        this.options.onHeatmapSourcesRefresh?.(market, true);
        this.options.onToast?.('info', `已发起东财探测：${label}`);
    }

    private _sourceLastProbe(): Record<string, unknown> | null {
        const info = (this.heatmapSources['eastmoney']
            || {}) as Record<string, any>;
        const history = Array.isArray(info.history)
            ? info.history as Array<Record<string, unknown>> : [];
        return history.length
            ? history[history.length - 1] as Record<string, unknown> : null;
    }

    private _syncSourceHealthBadge(): void {
        const badge = this.heatmapSourceBadge;
        if (!badge) return;
        const last = this._sourceLastProbe();
        if (!last) {
            badge.textContent = '';
            badge.title = '';
            return;
        }
        const ok = last.ok === true;
        const ms = Number(last.ms || 0);
        badge.textContent = ok ? '●' : '!';
        badge.style.color = ok ? '#3fb950' : '#f85149';
        badge.title = `最近探测：${ok ? '成功' : '失败'} · ${ms}ms`;
        if (badge.parentElement) {
            badge.parentElement.title = '查看数据源状态 · 最近探测'
                + `${ok ? '成功' : '失败'} ${ms}ms`;
        }
    }

    private _maybeToastProbeResult(): void {
        const last = this._sourceLastProbe();
        if (!last) return;
        const key = `${Number(last.at || 0)}|${last.ok ? 1 : 0}`
            + `|${Number(last.ms || 0)}`;
        if (key === this.heatmapLastProbeKey) return;
        this.heatmapLastProbeKey = key;
        if (!this.heatmapProbePending
            || Date.now() - this.heatmapProbePending > 15000) {
            this.heatmapProbePending = 0;
            return;
        }
        this.heatmapProbePending = 0;
        const ok = last.ok === true;
        const ms = Number(last.ms || 0);
        if (ok) {
            const text = `东财探测成功：${ms}ms`;
            this.options.onToast?.('success', text);
            this._notifyProbeSuccess(text);
            return;
        }
        const info = (this.heatmapSources['eastmoney']
            || {}) as Record<string, any>;
        const msg = String(info.msg || '').slice(0, 80);
        const text = `东财探测失败：${ms}ms${msg ? ' · ' + msg : ''}`;
        this.options.onToast?.('warning', text);
        this._notifyProbeFailure(text);
    }

    private _windowInForeground(): boolean {
        try {
            if (typeof document === 'undefined') return false;
            if (document.visibilityState !== 'visible') return false;
            if (typeof document.hasFocus === 'function') {
                return document.hasFocus();
            }
        } catch { /* ignore */ }
        return false;
    }

    private _clockMinutes(text: string, fallback: number): number {
        const match = /^(\d{1,2}):(\d{2})$/.exec(String(text || '').trim());
        if (!match) return fallback;
        const hours = Math.max(0, Math.min(23, Number(match[1])));
        const minutes = Math.max(0, Math.min(59, Number(match[2])));
        return hours * 60 + minutes;
    }

    private _marketTrading(market: string, now: number): boolean {
        return marketTradingActive(market, now);
    }

    private _inTradingHours(now: number): boolean {
        const markets = this.notifyDndMarket === 'all'
            ? ['CN', 'HK', 'US'] : [this.notifyDndMarket];
        return markets.some((market) =>
            this._marketTrading(market, now));
    }

    private _inNotifyDndFor(kind: 'probe' | 'alert',
                            now = Date.now()): boolean {
        if (kind === 'probe' && !this.notifyDndEnabled) return false;
        if (kind === 'alert' && !this.notifyDndAlertEnabled) return false;
        if (this.notifyDndMode === 'all') return true;
        if (this.notifyDndMode === 'trading') {
            return this._inTradingHours(now);
        }
        const date = new Date(now);
        const cur = date.getHours() * 60 + date.getMinutes();
        const start = this._clockMinutes(this.notifyDndStart, 22 * 60);
        const end = this._clockMinutes(this.notifyDndEnd, 8 * 60);
        if (start === end) return false;
        return start < end
            ? (cur >= start && cur < end)
            : (cur >= start || cur < end);
    }

    private _inNotifyDnd(now = Date.now()): boolean {
        return this._inNotifyDndFor('probe', now);
    }

    private _notifyDndSummary(): string {
        if (!this.notifyDndEnabled && !this.notifyDndAlertEnabled) {
            return quotePageT('已关闭');
        }
        const parts: string[] = [];
        if (this.notifyDndEnabled) parts.push(quotePageT('探测'));
        if (this.notifyDndAlertEnabled) parts.push(quotePageT('预警'));
        const market = quotePageT(this.notifyDndMarket === 'all'
            ? '全部市场'
            : (DND_MARKET_LABELS[this.notifyDndMarket]
                || this.notifyDndMarket));
        const mode = this.notifyDndMode === 'all'
            ? quotePageT(DND_MODE_LABELS.all)
            : this.notifyDndMode === 'trading'
                ? quotePageT('仅交易时段({v1})', { v1: market })
                : `${this.notifyDndStart}–${this.notifyDndEnd}`;
        return `${parts.join('+')} · ${mode}`;
    }

    private _persistNotifyDnd(): void {
        this.options.onHeatmapSettingChange?.('quote_heatmap_notify_dnd', {
            enabled: this.notifyDndEnabled,
            alertEnabled: this.notifyDndAlertEnabled,
            mode: this.notifyDndMode,
            market: this.notifyDndMarket,
            start: this.notifyDndStart,
            end: this.notifyDndEnd,
        });
        this._syncHeatmapStatusSuffixes();
    }

    private _bumpNotifyDaily(kind: 'sent' | 'merged'): void {
        const today = notifyDateStamp();
        const base = this.notifyDaily.date === today
            ? this.notifyDaily : { date: today, sent: 0, merged: 0 };
        const next = {
            date: today,
            sent: base.sent + (kind === 'sent' ? 1 : 0),
            merged: base.merged + (kind === 'merged' ? 1 : 0),
        };
        this.notifyDaily = next;
        this.notifyTrend = [
            ...this.notifyTrend.filter((item) => item.date !== today),
            { date: today, sent: next.sent, merged: next.merged },
        ].slice(-7);
        try {
            if (typeof localStorage === 'undefined') return;
            localStorage.setItem(NOTIFY_DAILY_KEY, JSON.stringify(next));
            localStorage.setItem(NOTIFY_TREND_KEY,
                JSON.stringify(this.notifyTrend));
        } catch { /* ignore */ }
    }

    private _promptNotifyDndRange(anchor: HTMLElement): void {
        const valid = (text: string): boolean => {
            const match = /^(\d{1,2}):(\d{2})$/.exec(text);
            return !!match && Number(match[1]) <= 23
                && Number(match[2]) <= 59;
        };
        void this._promptText('免打扰开始时间（HH:mm）',
            this.notifyDndStart).then((start) => {
            const startText = String(start || '').trim();
            if (!startText) return;
            if (!valid(startText)) {
                this.options.onToast?.('warning',
                    '时间格式应为 HH:mm，例如 22:30');
                return;
            }
            void this._promptText('免打扰结束时间（HH:mm）',
                this.notifyDndEnd).then((end) => {
                const endText = String(end || '').trim();
                if (!endText) return;
                if (!valid(endText)) {
                    this.options.onToast?.('warning',
                        '时间格式应为 HH:mm，例如 08:00');
                    return;
                }
                this.notifyDndStart = startText;
                this.notifyDndEnd = endText;
                this.notifyDndMode = 'window';
                this._persistNotifyDnd();
                this.options.onToast?.('info',
                    `免打扰时段已设为 ${startText}–${endText}`);
                this._showNotificationCenter(anchor);
            });
        });
    }

    private _persistNotifyHistory(): void {
        try {
            if (typeof localStorage === 'undefined') return;
            localStorage.setItem(NOTIFY_HISTORY_KEY,
                JSON.stringify(this.probeNotifyHistory.slice(-12)));
        } catch { /* ignore */ }
    }

    private _sendProbeNotification(title: string, body: string,
                                   force = false): void {
        if (!force && this.heatmapProbeNotifyForegroundOnly
            && this._windowInForeground()) {
            return;
        }
        const now = Date.now();
        if (!force && this._inNotifyDnd(now)) {
            this.probeNotifyMerged += 1;
            this._bumpNotifyDaily('merged');
            return;
        }
        if (!force && this.probeNotifyLastAt
            && now - this.probeNotifyLastAt < NOTIFY_THROTTLE_MS) {
            this.probeNotifyMerged += 1;
            this._bumpNotifyDaily('merged');
            return;
        }
        const merged = force ? 0 : this.probeNotifyMerged;
        if (!force) {
            this.probeNotifyLastAt = now;
            this.probeNotifyMerged = 0;
        }
        const bodyText = String(body || '');
        const finalBody = merged > 0
            ? `${bodyText}（已合并 ${merged} 条通知）` : bodyText;
        this.probeNotifyHistory = [...this.probeNotifyHistory, {
            at: now, title, body: finalBody.slice(0, 140),
        }].slice(-12);
        this._persistNotifyHistory();
        this._bumpNotifyDaily('sent');
        try {
            const scope = window as unknown as {
                Notification?: typeof Notification;
            };
            const Ctor = scope.Notification;
            if (!Ctor) return;
            if (Ctor.permission === 'granted') {
                new Ctor(title, { body: finalBody });
                return;
            }
            if (Ctor.permission === 'default') {
                void Ctor.requestPermission?.().then((permission) => {
                    if (permission === 'granted') {
                        new Ctor(title, { body: finalBody });
                    }
                }).catch(() => undefined);
            }
        } catch { /* ignore */ }
    }

    private _notifyProbeFailure(text: string): void {
        if (!this.heatmapProbeNotify
            || this.heatmapProbeNotifyMode === 'off') return;
        this._sendProbeNotification('东财探测失败', text);
    }

    private _notifyProbeSuccess(text: string): void {
        if (this.heatmapProbeNotifyMode !== 'all') return;
        this._sendProbeNotification('东财探测成功', text);
    }

    private _setProbeNotifyMode(mode: 'off' | 'fail' | 'all'): void {
        this.heatmapProbeNotifyMode = mode;
        this.heatmapProbeNotify = mode !== 'off';
        this.options.onHeatmapSettingChange?.(
            'quote_heatmap_probe_notify_mode', mode);
        this.options.onHeatmapSettingChange?.(
            'quote_heatmap_probe_notify', this.heatmapProbeNotify);
        const labels: Record<string, string> = {
            off: '关闭', fail: '仅失败通知', all: '成功和失败都通知',
        };
        this.options.onToast?.('info',
            `探测桌面通知：${labels[mode] || mode}`);
    }

    private _testProbeNotification(): void {
        if (this.heatmapProbeNotifyMode === 'off') {
            this.options.onToast?.('warning', '请先开启探测桌面通知');
            return;
        }
        const body = `这是一条测试通知（${this.heatmapProbeNotifyMode
            === 'all' ? '成功和失败都通知' : '仅失败通知'}）`;
        this._sendProbeNotification('东财探测测试通知', body, true);
        this.options.onToast?.('info',
            '已发送测试通知（若被浏览器拦截请检查通知权限）');
    }

    private _notificationPermission():
            'granted' | 'denied' | 'default' | 'unsupported' {
        try {
            const scope = window as unknown as {
                Notification?: typeof Notification;
            };
            const Ctor = scope.Notification;
            if (!Ctor) return 'unsupported';
            const perm = String(Ctor.permission || 'default');
            return perm === 'granted' || perm === 'denied'
                ? perm : 'default';
        } catch {
            return 'unsupported';
        }
    }

    private _recentNotifications(): Array<{ at: number; title: string;
        body: string }> {
        const out = this.probeNotifyHistory.map((row) => ({ ...row }));
        for (const item of this.alertAuditLog.slice(-40).reverse()) {
            const delivery = item.delivery as
                Record<string, unknown> | undefined;
            if (!delivery || typeof delivery !== 'object') continue;
            const sent = ['desktop', 'sound'].filter((key) => delivery[key]);
            if (!sent.length) continue;
            const at = Number(item.at || 0) * 1000;
            if (!at) continue;
            out.push({
                at,
                title: `预警${sent.includes('desktop')
                    ? '桌面通知' : '提示音'}`,
                body: `${String(item.symbol || '')} `
                    + `${String(item.message || item.cross || '')}`.trim(),
            });
        }
        return out.sort((a, b) => b.at - a.at).slice(0, 8);
    }

    private _showNotificationCenter(anchor: HTMLElement): void {
        const perm = this._notificationPermission();
        const permLabels: Record<string, string> = {
            granted: '已授权',
            denied: '已拒绝（请在浏览器站点设置中允许）',
            default: '未授权', unsupported: '浏览器不支持',
        };
        const probeModeLabels: Record<string, string> = {
            off: '关闭', fail: '仅失败通知', all: '成功和失败都通知',
        };
        const items: MenuItem[] = [
            { label: '通知中心（探测 + 预警）', heading: true },
            {
                label: `浏览器通知权限：${permLabels[perm] || perm}`,
                disabled: true,
            },
        ];
        if (perm === 'default') {
            items.push({
                label: '请求浏览器通知权限…',
                run: () => {
                    try {
                        const scope = window as unknown as {
                            Notification?: typeof Notification;
                        };
                        void scope.Notification?.requestPermission?.()
                            .then((next) => {
                                const label = next === 'granted'
                                    ? '已授权' : next === 'denied'
                                        ? '已拒绝' : '未授权';
                                this.options.onToast?.('info',
                                    `浏览器通知权限：${label}`);
                                this._showNotificationCenter(anchor);
                            }).catch(() => undefined);
                    } catch { /* ignore */ }
                },
            });
        }
        items.push({ label: '', separator: true });
        items.push({
            label: `探测桌面通知：${probeModeLabels[this.heatmapProbeNotifyMode]
                || this.heatmapProbeNotifyMode}`,
            title: '探测失败桌面通知 / 成功通知设置',
            submenu: (['off', 'fail', 'all'] as const).map(
                (mode): MenuItem => ({
                    label: `${this.heatmapProbeNotifyMode === mode
                        ? '☑' : '☐'} ${probeModeLabels[mode]}`,
                    run: () => {
                        this._setProbeNotifyMode(mode);
                        this._showNotificationCenter(anchor);
                    },
                })),
        });
        items.push({
            label: `仅窗口不在前台时通知：${this.heatmapProbeNotifyForegroundOnly
                ? '已开启' : '已关闭'}`,
            run: () => {
                this.heatmapProbeNotifyForegroundOnly =
                    !this.heatmapProbeNotifyForegroundOnly;
                this.options.onHeatmapSettingChange?.(
                    'quote_heatmap_probe_notify_foreground_only',
                    this.heatmapProbeNotifyForegroundOnly);
                this.options.onToast?.('info',
                    this.heatmapProbeNotifyForegroundOnly
                        ? '已开启：仅窗口不在前台时通知'
                        : '已关闭：窗口在前台也会通知');
                this._showNotificationCenter(anchor);
            },
        });
        const dndModeLabels = DND_MODE_LABELS;
        const dndMarketLabels = DND_MARKET_LABELS;
        items.push({
            label: `免打扰时段：${this._notifyDndSummary()}`,
            title: '分别控制探测通知 / 预警通知的免打扰时段与生效模式',
            submenu: [
                {
                    label: `${this.notifyDndEnabled ? '☑' : '☐'}`
                        + ' 探测通知免打扰',
                    run: () => {
                        this.notifyDndEnabled = !this.notifyDndEnabled;
                        this._persistNotifyDnd();
                        this.options.onToast?.('info',
                            `探测通知免打扰已${this.notifyDndEnabled
                                ? '开启' : '关闭'}`);
                        this._showNotificationCenter(anchor);
                    },
                },
                {
                    label: `${this.notifyDndAlertEnabled ? '☑' : '☐'}`
                        + ' 预警通知免打扰',
                    run: () => {
                        this.notifyDndAlertEnabled =
                            !this.notifyDndAlertEnabled;
                        this._persistNotifyDnd();
                        this.options.onToast?.('info',
                            `预警通知免打扰已${this.notifyDndAlertEnabled
                                ? '开启' : '关闭'}`);
                        this._showNotificationCenter(anchor);
                    },
                },
                { label: '', separator: true },
                {
                    label: `生效模式：${dndModeLabels[this.notifyDndMode]
                        || this.notifyDndMode}`,
                    disabled: true,
                },
                ...(['window', 'trading', 'all'] as const).map(
                    (mode): MenuItem => ({
                        label: `${this.notifyDndMode === mode
                            ? '☑' : '☐'} ${dndModeLabels[mode]}`,
                        run: () => {
                            this.notifyDndMode = mode;
                            this._persistNotifyDnd();
                            this.options.onToast?.('info',
                                `免打扰模式：${dndModeLabels[mode]}`);
                            this._showNotificationCenter(anchor);
                        },
                    })),
                { label: '', separator: true },
                {
                    label: `交易市场：${dndMarketLabels[
                        this.notifyDndMarket] || '全部市场'}`,
                    disabled: true,
                },
                ...(['all', 'CN', 'HK', 'US'] as const).map(
                    (market): MenuItem => ({
                        label: `${this.notifyDndMarket === market
                            ? '☑' : '☐'} ${dndMarketLabels[market]}`,
                        run: () => {
                            this.notifyDndMarket = market;
                            this._persistNotifyDnd();
                            this.options.onToast?.('info',
                                `免打扰交易市场：${dndMarketLabels[market]}`);
                            this._showNotificationCenter(anchor);
                        },
                    })),
                { label: '', separator: true },
                ...NOTIFY_DND_START_OPTIONS.map((time): MenuItem => ({
                    label: `${this.notifyDndStart === time ? '☑' : '☐'}`
                        + ` 开始 ${time}`,
                    run: () => {
                        this.notifyDndStart = time;
                        this.notifyDndMode = 'window';
                        this._persistNotifyDnd();
                        this._showNotificationCenter(anchor);
                    },
                })),
                ...NOTIFY_DND_END_OPTIONS.map((time): MenuItem => ({
                    label: `${this.notifyDndEnd === time ? '☑' : '☐'}`
                        + ` 结束 ${time}`,
                    run: () => {
                        this.notifyDndEnd = time;
                        this.notifyDndMode = 'window';
                        this._persistNotifyDnd();
                        this._showNotificationCenter(anchor);
                    },
                })),
                {
                    label: `自定义起止时间（${this.notifyDndStart}`
                        + `–${this.notifyDndEnd}）…`,
                    run: () => this._promptNotifyDndRange(anchor),
                },
                { label: '', separator: true },
                {
                    label: '自定义时段仅在“自定义时段”模式下生效',
                    disabled: true,
                },
            ],
        });
        items.push({
            label: `${this.alertSound ? '☑' : '☐'} 预警提示音`,
            title: '预警触发时播放提示音（与图表侧栏开关同步）',
            run: () => {
                this.alertSound = !this.alertSound;
                this.options.onHeatmapSettingChange?.(
                    'alert_sound', this.alertSound);
                this.options.onToast?.('info',
                    `预警提示音已${this.alertSound ? '开启' : '关闭'}`);
                this._showNotificationCenter(anchor);
            },
        });
        items.push({
            label: `${this.alertDesktop ? '☑' : '☐'} 预警桌面通知`,
            title: '窗口不在前台时弹出预警桌面提醒（与图表侧栏开关同步）',
            run: () => {
                this.alertDesktop = !this.alertDesktop;
                this.options.onHeatmapSettingChange?.(
                    'alert_desktop', this.alertDesktop);
                this.options.onToast?.('info',
                    `预警桌面通知已${this.alertDesktop ? '开启' : '关闭'}`);
                this._showNotificationCenter(anchor);
            },
        });
        items.push({
            label: '发送测试通知',
            title: '立即发送一条桌面通知测试浏览器权限',
            run: () => this._testProbeNotification(),
        });
        items.push({
            label: `节流统计：60 秒内已合并 ${this.probeNotifyMerged} 条`
                + (this.probeNotifyLastAt
                    ? ` · 最近发送 ${new Date(this.probeNotifyLastAt)
                        .toLocaleTimeString('zh-CN', { hour12: false })}`
                    : ' · 尚未发送'),
            title: '60 秒内连续触发会合并为一条，并在下次通知中标注合并数量',
            disabled: true,
        });
        const today = notifyDateStamp();
        const daily = this.notifyDaily.date === today
            ? this.notifyDaily : { date: today, sent: 0, merged: 0 };
        items.push({
            label: `今日摘要（${today}）：发送 ${daily.sent} 条`
                + ` · 合并 ${daily.merged} 条`,
            title: '本地持久化的每日通知发送 / 合并统计',
            disabled: true,
        });
        const trendMax = Math.max(1, ...this.notifyTrend.map(
            (row) => row.sent + row.merged));
        items.push({
            label: `近 7 天摘要（${this.notifyTrend.length} 天）`,
            disabled: !this.notifyTrend.length,
            submenu: this.notifyTrend.length
                ? this.notifyTrend.slice().reverse().map(
                    (row): MenuItem => {
                        const total = row.sent + row.merged;
                        const filled = total > 0
                            ? Math.max(1, Math.round(total / trendMax * 5))
                            : 0;
                        const bar = '▰'.repeat(filled)
                            + '▱'.repeat(5 - filled);
                        const records = this.probeNotifyHistory.filter(
                            (entry) => notifyDateStamp(entry.at) === row.date);
                        return {
                            label: `${row.date} ${bar}`
                                + ` 发送${row.sent}/合并${row.merged}`,
                            title: '点击查看当日发送明细',
                            submenu: records.length
                                ? records.slice().reverse().map(
                                    (entry): MenuItem => ({
                                                        label: (`${new Date(entry.at)
                                                .toLocaleTimeString('zh-CN',
                                                    { hour12: false })} `
                                                + `${entry.title} · ${entry.body}`)
                                                .slice(0, 100),
                                        disabled: true,
                                    }))
                                : [{ label: '暂无明细（仅保留最近 12 条）',
                                    disabled: true }],
                        };
                    })
                : [{ label: '暂无记录', disabled: true }],
        });
        const recent = this._recentNotifications();
        items.push({ label: '', separator: true });
        items.push({
            label: `最近发送记录（${recent.length}）`, disabled: true,
        });
        if (!recent.length) {
            items.push({ label: '暂无通知发送记录', disabled: true });
        } else {
            for (const row of recent) {
                const time = new Date(row.at).toLocaleTimeString('zh-CN',
                    { hour12: false });
                items.push({
                    label: `${time} ${row.title} · ${row.body}`.slice(0, 110),
                    disabled: true,
                });
            }
        }
        if (this.probeNotifyHistory.length) {
            items.push({
                label: '清空本地发送记录',
                run: () => {
                    this.probeNotifyHistory = [];
                    this._persistNotifyHistory();
                    this.notifyDaily = {
                        date: notifyDateStamp(), sent: 0, merged: 0,
                    };
                    this.notifyTrend = [];
                    try {
                        if (typeof localStorage !== 'undefined') {
                            localStorage.setItem(NOTIFY_DAILY_KEY,
                                JSON.stringify(this.notifyDaily));
                            localStorage.setItem(NOTIFY_TREND_KEY, '[]');
                        }
                    } catch { /* ignore */ }
                    this.options.onToast?.('info', '已清空通知发送记录');
                    this._showNotificationCenter(anchor);
                },
            });
        }
        showMenuBelow(anchor, items);
    }

    private _applyHeatmapSources(sources: unknown,
                                 recommended?: string): void {
        if (sources && typeof sources === 'object') {
            this.heatmapSources = sources as Record<
                string, Record<string, unknown>>;
            this.heatmapSourcesAt = Date.now();
            this._maybeToastProbeResult();
            this._syncSourceHealthBadge();
        }
        if (recommended !== undefined) {
            this.heatmapRecommended = String(recommended || '');
        }
    }

    private _stopHeatmapSourceRefresh(): void {
        if (this.heatmapSourcesTimer !== undefined) {
            window.clearInterval(this.heatmapSourcesTimer);
            this.heatmapSourcesTimer = undefined;
        }
    }

    private _heatmapProbeDueSoon(): boolean {
        const em = (this.heatmapSources['eastmoney'] || {}) as Record<string, any>;
        const states = (em.probe_states && typeof em.probe_states === 'object')
            ? em.probe_states as Record<string, unknown> : {};
        const byMarket = (em.cooldown_by_market
            && typeof em.cooldown_by_market === 'object')
            ? em.cooldown_by_market as Record<string, unknown> : {};
        const baseAt = this.heatmapSourcesAt || Date.now();
        const elapsed = Math.max(0, (Date.now() - baseAt) / 1000);
        for (const key of ['CN', 'HK', 'US']) {
            if (String(states[key] || '') === 'due') return true;
            const remain = Number(byMarket[key] || 0);
            if (remain > 0 && remain - elapsed <= 0.5) return true;
        }
        return false;
    }

    private _startHeatmapSourceRefresh(): void {
        this._stopHeatmapSourceRefresh();
        if (typeof window === 'undefined') return;
        let ticks = 0;
        this.heatmapSourcesTimer = window.setInterval(() => {
            if (!menuOpen()) {
                this._stopHeatmapSourceRefresh();
                return;
            }
            ticks += 1;
            if (this._heatmapProbeDueSoon() || ticks % 2 === 0) {
                this._refreshHeatmapSources();
            }
        }, 1000);
    }

    public setHeatmapSources(sources: unknown, recommended?: string): this {
        this._applyHeatmapSources(sources, recommended);
        return this;
    }

    public setAlertLog(log: unknown): this {
        this.alertAuditLog = Array.isArray(log)
            ? log.filter((item) => item && typeof item === 'object')
                .map((item) => item as Record<string, unknown>)
            : [];
        this._syncRuleAuditCounts();
        return this;
    }

    /** 热力图刷新后把最新规则命中数回写到 rule_edit 审计记录 ✓ */
    private _syncRuleAuditCounts(): boolean {
        const rules = Array.isArray(this.heatmapRuleMeta?.rules)
            ? this.heatmapRuleMeta.rules as Array<Record<string, any>> : [];
        if (!rules.length || !this.alertAuditLog.length) return false;
        const counts = new Map<string, number>();
        for (const rule of rules) {
            const scope = String(rule?.scope || '');
            const key = String(rule?.key || '');
            if (!scope || !key) continue;
            counts.set(`${scope}:${key}`, Number(rule?.count || 0) || 0);
        }
        if (!counts.size) return false;
        let changed = false;
        this.alertAuditLog = this.alertAuditLog.map((item) => {
            if (String(item.kind || '') !== 'rule_edit'
                || !Array.isArray(item.rule_items)) return item;
            let itemChanged = false;
            const nextRules = (item.rule_items as Array<
                Record<string, unknown>>).map((entry) => {
                if (!entry || typeof entry !== 'object') return entry;
                const scope = String(entry.scope || '');
                const key = String(entry.key || '');
                const hit = counts.get(`${scope}:${key}`);
                if (hit === undefined
                    || Number(entry.count || 0) === hit) return entry;
                itemChanged = true;
                return { ...entry, count: hit };
            });
            if (!itemChanged) return item;
            changed = true;
            return { ...item, rule_items: nextRules };
        });
        if (changed) this.options.onAlertLogUpdate?.(this.alertAuditLog);
        return changed;
    }

    private _heatmapSourceRowLabel(key: string,
            labels: Record<string, string>): string {
        const info = (this.heatmapSources[key] || {}) as Record<string, any>;
        const status = String(info.status || 'idle');
        const statusText = quotePageT(status === 'ok' ? '正常'
            : status === 'cooldown' ? '冷却中'
                : status === 'error' ? '异常' : '未使用');
        const sourceLabel = quotePageT(labels[key] || key);
        const colon = getAppLanguage() === 'en' ? ': ' : '：';
        const parts = [`${sourceLabel}${colon}${statusText}`];
        if (info.latency_ms !== null && info.latency_ms !== undefined) {
            parts.push(`${Number(info.latency_ms)}ms`);
        }
        if (info.avg_latency_ms !== null
            && info.avg_latency_ms !== undefined) {
            parts.push(quotePageT('平均 {v1}ms', {
                v1: Number(info.avg_latency_ms),
            }));
        }
        if (Number(info.ok_count || 0) > 0) {
            parts.push(quotePageT('成功 {v1}', { v1: Number(info.ok_count) }));
        }
        if (Number(info.fail_count || 0) > 0) {
            parts.push(quotePageT('失败 {v1}', { v1: Number(info.fail_count) }));
        }
        const history = Array.isArray(info.history)
            ? info.history as Array<Record<string, unknown>> : [];
        if (history.length) {
            const recent = history.slice(-12);
            const okCount = recent.filter((row) => row && row.ok).length;
            const spark = this._latencySparkline(recent);
            const sparkText = spark
                ? ` · ${getAppLanguage() === 'en'
                    ? quotePageT('延迟 {v1}', { v1: spark }) : `延迟 ${spark}`}`
                : '';
            parts.push(quotePageT('近{v1}次 {v2}成功', {
                v1: recent.length, v2: okCount,
            }) + sparkText);
        }
        if (info.last_ok) {
            parts.push(quotePageT('最近成功 {v1}', { v1: String(info.last_ok) }));
        }
        const byMarket = info.cooldown_by_market
            && typeof info.cooldown_by_market === 'object'
            ? info.cooldown_by_market as Record<string, unknown> : {};
        const activeMarkets = Object.keys(byMarket)
            .filter((mk) => Number(byMarket[mk] || 0) > 0);
        if (activeMarkets.length) {
            parts.push(quotePageT('分市场冷却 {v1} 个', {
                v1: activeMarkets.length,
            }));
        } else if (status === 'cooldown'
            && Number(info.cooldown || 0) > 0) {
            parts.push(quotePageT('剩 {v1}s', {
                v1: Math.ceil(Number(info.cooldown)),
            }));
        }
        if (status === 'error' && info.msg) {
            parts.push(String(info.msg).slice(0, 40));
        }
        return parts.join(' · ');
    }

    private _showHeatmapSources(anchor: HTMLElement): void {
        const labels: Record<string, string> = {
            eastmoney: '东财', tencent: '腾讯', sina: '新浪',
        };
        const items: MenuItem[] = [];
        const openedAt = Date.now();
        this._refreshHeatmapSources();
        this._startHeatmapSourceRefresh();
        if (this.heatmapRecommended) {
            items.push({
                label: `当前推荐源：${labels[this.heatmapRecommended]
                    || this.heatmapRecommended}`,
                dynamicLabel: () => {
                    const rec = this.heatmapRecommended;
                    return rec ? `当前推荐源：${labels[rec] || rec}` : null;
                },
                disabled: true,
            });
        }
        items.push({
            label: `自动切换推荐源：${this.heatmapSourceAutoSwitch
                ? '已开启' : '已关闭'}`,
            run: () => {
                this.heatmapSourceAutoSwitch = !this.heatmapSourceAutoSwitch;
                this._saveHeatmapState();
                this._emitHeatmap(true);
                this.heatmapStatus.textContent = '热力图：切换自动换源…';
                this.options.onToast?.('info',
                    this.heatmapSourceAutoSwitch
                        ? '已开启自动切换推荐源' : '已关闭自动切换推荐源');
            },
        });
        items.push({
            label: '通知中心（探测 + 预警）…',
            title: '统一管理探测通知、预警提示音 / 桌面通知与浏览器权限',
            run: () => this._showNotificationCenter(anchor),
        });
        items.push(...['eastmoney', 'tencent', 'sina'].map((key): MenuItem => ({
            label: this._heatmapSourceRowLabel(key, labels),
            dynamicLabel: () => this._heatmapSourceRowLabel(key, labels),
            title: String((this.heatmapSources[key] || {}).msg || ''),
            disabled: true,
        })));
        const emInfo = this.heatmapSources['eastmoney'] || {};
        const emByMarket = (emInfo.cooldown_by_market
            && typeof emInfo.cooldown_by_market === 'object')
            ? emInfo.cooldown_by_market as Record<string, unknown> : {};
        const probeStates = (emInfo.probe_states
            && typeof emInfo.probe_states === 'object')
            ? emInfo.probe_states as Record<string, unknown> : {};
        const trackedCool = ['CN', 'HK', 'US'].filter((key) =>
            Number(emByMarket[key] || 0) > 0
            || String(probeStates[key] || '') === 'due');
        if (trackedCool.length) {
            const cooldownLabel = (): string => {
                const em = (this.heatmapSources['eastmoney']
                    || {}) as Record<string, any>;
                const byMarket = (em.cooldown_by_market
                    && typeof em.cooldown_by_market === 'object')
                    ? em.cooldown_by_market as Record<string, unknown> : {};
                const totalNow = Number(em.cooldown_total || 300) || 300;
                const levels = (em.probe_levels
                    && typeof em.probe_levels === 'object')
                    ? em.probe_levels as Record<string, unknown> : {};
                const states = (em.probe_states
                    && typeof em.probe_states === 'object')
                    ? em.probe_states as Record<string, unknown> : {};
                const nextProbeIn = (em.next_probe_in
                    && typeof em.next_probe_in === 'object')
                    ? em.next_probe_in as Record<string, unknown> : {};
                const retryLefts = (em.probe_retry_left
                    && typeof em.probe_retry_left === 'object')
                    ? em.probe_retry_left as Record<string, unknown> : {};
                const liveKeys = ['CN', 'HK', 'US'].filter((key) =>
                    Number(byMarket[key] || 0) > 0
                    || String(states[key] || '') === 'due');
                if (!liveKeys.length) return '东财冷却：无冷却';
                const baseAt = this.heatmapSourcesAt || openedAt;
                const elapsed = Math.max(0, (Date.now() - baseAt) / 1000);
                const bars = liveKeys.map((key) => {
                    const remain = Number(byMarket[key]) || 0;
                    const level = Number(levels[key] || 0);
                    const state = String(states[key]
                        || (remain > 0 ? 'cooldown' : 'idle'));
                    const left = Math.max(0, remain - elapsed);
                    if (state === 'due'
                        || (state === 'cooldown' && left <= 0)) {
                        return `${key} 即将探测`;
                    }
                    const nextIn = Math.max(0,
                        Number(nextProbeIn[key] || remain) - elapsed);
                    const retryLeft = Number(retryLefts[key]
                        ?? Math.max(0, 3 - level));
                    const nextAt = new Date(Date.now() + nextIn * 1000)
                        .toLocaleTimeString('zh-CN', { hour12: false });
                    return `${key} ${this._cooldownBar(left, totalNow)}`
                        + ` 下次探测 ${Math.ceil(nextIn)}s`
                        + `（${nextAt}`
                        + (level > 0 ? ` · 退避 ${level} 次` : '')
                        + (retryLeft > 0 ? ` · 剩 ${retryLeft} 次` : '')
                        + '）';
                });
                return `东财冷却：${bars.join(' · ')}`;
            };
            items.push({
                label: cooldownLabel(),
                dynamicLabel: cooldownLabel,
                title: '按市场独立冷却；倒计时到期后会自动轻量探测一次东财',
                disabled: true,
            });
        }
        const lastProbeLabel = (): string => {
            const info = (this.heatmapSources['eastmoney']
                || {}) as Record<string, any>;
            const history = Array.isArray(info.history)
                ? info.history as Array<Record<string, unknown>> : [];
            const last = history.length
                ? history[history.length - 1] as Record<string, unknown>
                : null;
            if (!last) return '东财最近探测：暂无记录';
            const at = Number(last.at) || 0;
            const timeText = at > 0
                ? new Date(at * 1000).toLocaleTimeString('zh-CN',
                    { hour12: false }) : '--';
            return `东财最近探测：${last.ok ? '成功' : '失败'}`
                + ` · ${Number(last.ms || 0)}ms · ${timeText}`;
        };
        items.push({
            label: lastProbeLabel(),
            dynamicLabel: lastProbeLabel,
            title: String((this.heatmapSources['eastmoney'] || {}).msg || ''),
            disabled: true,
        });
        items.push({
            label: '立即探测东财…',
            title: '忽略冷却立即轻量探测一次东财（pz=1）',
            submenu: [
                { label: 'A股 (CN)', run: () => this._probeEastmoneyNow('CN') },
                { label: '港股 (HK)', run: () => this._probeEastmoneyNow('HK') },
                { label: '美股 (US)', run: () => this._probeEastmoneyNow('US') },
                { label: '', separator: true },
                { label: '全部市场', run: () => this._probeEastmoneyNow('ALL') },
            ],
        });
        items.push({
            label: '全部重置冷却',
            title: '清空 A股 / 港股 / 美股 的东财冷却并重试',
            run: () => this._resetCooldown(),
        });
        const snap = this.heatmapSnapshots || {};
        const snapFiles = Array.isArray(snap.files) ? snap.files : [];
        const snapEntries = (snap.entries && typeof snap.entries === 'object')
            ? snap.entries as Record<string, unknown> : {};
        const entryParts = Object.keys(snapEntries).map(
            (key) => `${key} ${Number(snapEntries[key]) || 0}条`);
        const limitText = String(snap.limit_text
            || `${this.heatmapSnapshotLimitMb}.0MB`);
        const snapParts = [
            `快照存储：${String(snap.total_text || '0B')}`,
            `上限 ${limitText}`,
        ];
        if (snapFiles.length) snapParts.push(`${snapFiles.length} 个文件`);
        if (entryParts.length) snapParts.push(entryParts.join(' / '));
        if (snap.over_limit === true) snapParts.push('超限');
        const cleanup = (snap.last_cleanup
            && typeof snap.last_cleanup === 'object')
            ? snap.last_cleanup as Record<string, any> : null;
        const cleanupAge = cleanup ? Number(cleanup.age) : NaN;
        if (cleanup && Number.isFinite(cleanupAge) && cleanupAge < 300) {
            const markets = Array.isArray(cleanup.markets)
                ? cleanup.markets.map(String).filter(Boolean) : [];
            snapParts.push(markets.length
                ? `已自动清理 ${markets.join('/')}`
                : `已裁剪旧快照 ${Number(cleanup.trimmed || 0)}条`);
        }
        items.push({
            label: snapParts.join(' · '),
            separator: true,
            disabled: true,
        });
        items.push({
            label: '快照策略预设',
            submenu: Object.entries(this._snapshotPresets())
                .map(([key, preset]) => ({
                    label: `${preset.label}（上限 ${preset.limit}MB）`,
                    selected: this._snapshotPresetName() === key,
                    run: () => this._applySnapshotPreset(key),
                })),
        });
        {
            const tplItems: MenuItem[] = this.heatmapSnapshotTemplates
                .map((template): MenuItem => {
                    const tag = this._snapshotTemplateContextTag(template);
                    const hasContext = !!(template.context
                        && typeof template.context === 'object');
                    const submenu: MenuItem[] = [
                        {
                            label: '仅应用快照策略',
                            title: '只应用容量上限与分市场保留策略，不改当前来源 / 配色 / 分组',
                            run: () => this._applySnapshotTemplate(
                                template, false),
                        },
                        {
                            label: '应用策略 + 上下文',
                            title: hasContext
                                ? `同时恢复：${tag || '来源 / 配色 / 分组'}`
                                : '该模板没有记录上下文，仅应用策略',
                            disabled: !hasContext,
                            run: () => this._confirmSnapshotTemplateContext(
                                template),
                        },
                    ];
                    return {
                        label: `${String(template.name || '模板')}`
                            + `（${Number(template.limit_mb || 8)}MB`
                            + (tag ? ` · ${tag}` : '') + '）',
                        title: hasContext
                            ? '选择仅应用策略，或连同来源 / 配色 / 分组上下文一起应用'
                            : '应用该模板的容量 / 保留策略',
                        selected: this._snapshotTemplateMatches(template),
                        submenu,
                        onDelete: () => this._deleteSnapshotTemplate(
                            String(template.id || template.name || '')),
                    };
                });
            if (tplItems.length) tplItems.push({ label: '', separator: true });
            tplItems.push({
                label: '保存当前策略为模板…',
                run: () => this._saveSnapshotTemplate(),
            });
            tplItems.push({
                label: '导出模板 JSON',
                run: () => this._exportSnapshotTemplates(),
            });
            tplItems.push({
                label: '导入模板 JSON…',
                run: () => this._importSnapshotTemplates(),
            });
            tplItems.push({ label: '', separator: true });
            tplItems.push({
                label: `撤销栈容量：${this._templateUndoLimit()} 步`,
                submenu: [3, 5, 10].map((limit): MenuItem => ({
                    label: `${limit} 步`,
                    selected: this._templateUndoLimit() === limit,
                    run: () => this._setTemplateUndoLimit(limit),
                })),
            });
            if (this.heatmapTemplateUndoStack.length) {
                tplItems.push({
                    label: `清空模板撤销栈（${this.heatmapTemplateUndoStack.length}）`,
                    title: '清空可撤销的模板应用历史',
                    run: () => this._clearTemplateUndoStack(),
                });
            }
            items.push({
                label: `自定义策略模板（${this.heatmapSnapshotTemplates.length}）`,
                submenu: tplItems,
            });
        }
        items.push({
            label: '分市场保留策略',
            submenu: [['CN', 'A股'], ['HK', '港股'], ['US', '美股']]
                .map(([key, label]) => {
                    const cur = this.heatmapSnapshotPolicy[key]
                        || { keep_minutes: 60, max_mb: 2 };
                    const keepOptions: Array<[number, string]> = [
                        [15, '15 分钟'], [30, '30 分钟'],
                        [60, '60 分钟'], [120, '120 分钟'],
                    ];
                    const mbOptions: Array<[number, string]> = [
                        [1, '1MB'], [2, '2MB'], [4, '4MB'], [8, '8MB'],
                    ];
                    return {
                        label: `${label}：保留 ${cur.keep_minutes}分 / ${cur.max_mb}MB`,
                        submenu: [
                            ...keepOptions.map(([value, text]) => ({
                                label: `保留 ${text}`,
                                selected: Number(cur.keep_minutes) === value,
                                run: () => this._setSnapshotPolicy(
                                    key, 'keep_minutes', value),
                            })),
                            { label: '', separator: true },
                            ...mbOptions.map(([value, text]) => ({
                                label: `上限 ${text}`,
                                selected: Number(cur.max_mb) === value,
                                run: () => this._setSnapshotPolicy(
                                    key, 'max_mb', value),
                            })),
                        ],
                    };
                }),
        });
        items.push({
            label: '快照容量上限',
            submenu: [4, 8, 16, 32].map((mb) => ({
                label: `${mb}MB`,
                selected: Math.round(this.heatmapSnapshotLimitMb) === mb,
                run: () => {
                    this.heatmapSnapshotLimitMb = mb;
                    this.heatmapSnapshots = {
                        ...this.heatmapSnapshots,
                        limit_mb: mb,
                        limit_text: `${mb}.0MB`,
                        over_limit: Number(this.heatmapSnapshots.total_bytes || 0)
                            > mb * 1024 * 1024,
                    };
                    this.options.onHeatmapSettingChange?.(
                        'quote_heatmap_snapshot_limit_mb', mb);
                    this.options.onToast?.('info', `快照上限已设为 ${mb}MB`);
                },
            })),
        });
        items.push({
            label: '清理 10 分钟前旧快照',
            run: () => {
                this.options.onHeatmapChange?.({
                    enabled: this.view === 'heatmap',
                    snapshot_prune: true,
                    snapshot_keep_minutes: 10,
                });
                this.heatmapStatus.textContent = '热力图：清理旧快照…';
            },
        });
        items.push({
            label: '清空全部热力图快照',
            run: () => {
                this.options.onHeatmapChange?.({
                    enabled: this.view === 'heatmap',
                    snapshot_clear: true,
                });
                this.heatmapStatus.textContent = '热力图：清空快照…';
            },
        });
        items.push({
            label: '重置东财冷却并重试',
            separator: true,
            submenu: [
                { label: '全部市场', run: () => this._resetCooldown() },
                { label: 'A股 (CN)', run: () => this._resetCooldown('CN') },
                { label: '港股 (HK)', run: () => this._resetCooldown('HK') },
                { label: '美股 (US)', run: () => this._resetCooldown('US') },
            ],
        });
        showMenuBelow(anchor, items);
    }

    private _selectHeatmapSymbol(symbol: string, scroll = true,
                                 event?: MouseEvent): void {
        if (!symbol) return;
        if (event && (event.ctrlKey || event.metaKey || event.shiftKey)) {
            this.grid.toggle(symbol);
            return;
        }
        this.grid.select(symbol, scroll);
    }

    /** 后端 `heatmap_alerts` 补丁 → 方块闪烁提醒 ✓ */
    setHeatmapAlerts(items: unknown[]): void {
        if (!Array.isArray(items) || !items.length) return;
        let changed = false;
        for (const item of items) {
            if (!item || typeof item !== 'object') continue;
            const symbol = String((item as { symbol?: unknown }).symbol || '');
            if (symbol && !this.heatmapAlerted.has(symbol)) {
                this.heatmapAlerted.add(symbol);
                changed = true;
            }
        }
        if (!changed) return;
        this.heatmap?.setOptions({ alerted: [...this.heatmapAlerted] });
        if (this.heatmapAlertTimer !== undefined) {
            window.clearTimeout(this.heatmapAlertTimer);
        }
        this.heatmapAlertTimer = window.setTimeout(() => {
            this.heatmapAlertTimer = undefined;
            this.heatmapAlerted.clear();
            this.heatmap?.setOptions({ alerted: [] });
        }, 90000);
    }

    private _ensureHeatmap(): Heatmap {
        if (!this.heatmap) {
            this.heatmap = createLazyQuoteHeatmap({
                colorScheme: this.heatmapScheme,
                maxShock: this._heatmapMaxShock(),
                showGroupLabels: true,
                showLegend: true,
                areaPower: 0.65,
                emptyText: '暂无热力图数据',
                query: this.filter.text,
                marked: this._heatmapMarked(),
                selected: this.selectedSymbol,
                multiSelected: [...this.selectedSymbols],
                alerted: [...this.heatmapAlerted],
                metric: this.heatmapMetric,
                theme: this._heatmapTheme(),
                onItemClick: (symbol, event) =>
                    this._selectHeatmapSymbol(symbol, true, event),
                onItemDoubleClick: (symbol) => {
                    const row = this.rowsByKey.get(symbol) || { symbol };
                    this.options.onRowDoubleClick?.(symbol, row);
                },
                onItemContextMenu: (symbol, event) => {
                    this._heatmapMenu(symbol, event);
                },
                onRuleClick: (symbol, rule, event) =>
                    this._ruleTooltipClick(symbol, rule, event),
                onRuleListClick: (_symbol, rule) =>
                    this._showRuleSymbolsMenu({
                        source: rule.source, key: rule.key,
                        name: rule.name,
                    }),
                onGroupClick: (name) => this._drillHeatmap(name),
                onGroupContextMenu: (name, event) =>
                    this._heatmapGroupMenu(name, event),
            }, this.heatmapHost, () => {
                if (this.heatmapStatus
                    && String(this.heatmapStatus.textContent || '')
                        .includes('加载')) {
                    this.heatmapStatus.textContent = '热力图：已就绪';
                }
            }, () => {
                if (this.heatmapStatus) {
                    this.heatmapStatus.textContent = '热力图：图表模块加载失败';
                }
            });
            if (this.heatmapStatus) {
                this.heatmapStatus.textContent = '热力图：加载图表…';
            }
        }
        return this.heatmap;
    }

    private _renderHeatmapCrumb(): void {
        if (!this.heatmapCrumb) return;
        this.heatmapCrumb.textContent = '';
        const trail = ['全部', ...this.heatmapDrill];
        trail.forEach((label, index) => {
            if (index > 0) {
                const sep = document.createElement('span');
                sep.className = 'desk-muted';
                sep.textContent = '›';
                this.heatmapCrumb.appendChild(sep);
            }
            const button = document.createElement('button');
            button.type = 'button';
            button.className = 'desk-quote-heatmap-crumb-item'
                + (index === trail.length - 1 ? ' on' : '');
            button.textContent = label;
            button.title = index === trail.length - 1
                ? '当前下钻层级' : '回到这一层';
            button.addEventListener('click', () => {
                if (index === trail.length - 1) return;
                this.heatmapDrill = this.heatmapDrill.slice(0, index);
                this._renderHeatmapCrumb();
                this._saveHeatmapState();
                this._emitHeatmap(true);
                this.heatmapStatus.textContent = '热力图：加载中…';
            });
            this.heatmapCrumb.appendChild(button);
        });
        const hint = document.createElement('span');
        hint.className = 'desk-muted desk-quote-heatmap-rule-hint';
        hint.textContent = '规则：Shift+点击 只看'
            + ' · Alt+点击 高亮';
        hint.title = '在热力图提示框里点击规则行也可操作';
        this.heatmapCrumb.appendChild(hint);
    }

    private _drillHeatmap(name: string): void {
        if (!this.heatmapCanDrill) return;
        const next = [...this.heatmapDrill, name];
        this.heatmapDrill = next;
        this._renderHeatmapCrumb();
        this._saveHeatmapState();
        this._emitHeatmap(true);
        this.heatmapStatus.textContent = '热力图：加载中…';
    }

    private _heatmapTimeStamp(): string {
        const now = new Date();
        const pad = (value: number) => String(value).padStart(2, '0');
        return `${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}`
            + `-${pad(now.getHours())}${pad(now.getMinutes())}${pad(now.getSeconds())}`;
    }

    private _exportHeatmapPng(): void {
        const heatmap = this._ensureHeatmap();
        const dataUrl = heatmap.toPngDataUrl({ title: '行情热力图' });
        if (!dataUrl) {
            this.options.onToast?.('warning', '热力图导出失败：没有内容');
            return;
        }
        this.options.onScreenshot?.(
            dataUrl, `heatmap-${this._heatmapTimeStamp()}.png`);
    }

    private _exportHeatmapCsv(): void {
        if (!this.heatmapGroups.length) {
            this.options.onToast?.('warning', '热力图还没有数据可导出');
            return;
        }
        const escape = (value: unknown): string => {
            const text = String(value ?? '');
            return /[",\n]/.test(text)
                ? `"${text.replace(/"/g, '""')}"` : text;
        };
        const lines = [quotePageT('分组,代码,名称,权重,涨跌幅,最新价,标记')];
        for (const group of this.heatmapGroups) {
            for (const item of group.items || []) {
                lines.push([
                    group.name, item.symbol, item.name || '',
                    item.value ?? '', item.chg_pct ?? '',
                    (item as unknown as { last?: number }).last ?? '',
                    (item.flags || []).join('|'),
                ].map(escape).join(','));
            }
        }
        this.options.onExportCsv?.(
            `heatmap-${this._heatmapTimeStamp()}.csv`,
            `\uFEFF${lines.join('\n')}`);
    }

    private _heatmapSummaryText(): string {
        const meta = this.heatmapMeta || {};
        const groups = this.heatmapGroups;
        if (!groups.length) return quotePageT('行情热力图当前没有数据。');
        const en = getAppLanguage() === 'en';
        const lines: string[] = [];
        if (en) {
            lines.push(`Please analyze this market heatmap (${quotePageT(this.heatmapMetric)}, grouped by: ${quotePageT(this.heatmapGroup)}, scope: ${quotePageT(this.heatmapScope)}):`);
        } else {
            lines.push(`请帮我分析下面这张行情热力图（${this.heatmapMetric}，分组：${this.heatmapGroup}，范围：${this.heatmapScope}）：`);
        }
        const trail = this.heatmapDrill.length
            ? ` / ${this.heatmapDrill.join(' / ')}` : '';
        if (trail) lines.push(en ? `Drill path: ${trail.slice(3)}` : `下钻路径：${trail.slice(3)}`);
        const updated = String(meta.updated || '');
        if (updated) lines.push(en ? `Data time: ${updated}` : `数据时间：${updated}`);
        lines.push('');
        lines.push(en ? 'Top groups:' : '主要分组：');
        for (const group of groups.slice(0, 10)) {
            const chg = Number(group.chg_pct ?? 0) || 0;
            lines.push(en
                ? `- ${group.name}: ${chg >= 0 ? '+' : ''}${chg.toFixed(2)}%, ${group.count ?? group.items.length} symbols`
                : `- ${group.name}: ${chg >= 0 ? '+' : ''}${chg.toFixed(2)}%，${group.count ?? group.items.length}只`);
        }
        const items = groups.flatMap((group) => (group.items || [])
            .map((item) => ({ ...item, group: group.name })));
        const sorted = [...items].sort((a, b) => (Number(b.chg_pct ?? 0) || 0)
            - (Number(a.chg_pct ?? 0) || 0));
        if (sorted.length) {
            const format = (item: { symbol: string; name?: string; chg_pct?: number; group?: string }) => {
                const chg = Number(item.chg_pct ?? 0) || 0;
                return `${item.symbol}${item.name ? `(${item.name})` : ''} ${chg >= 0 ? '+' : ''}${chg.toFixed(2)}%${item.group ? ` [${item.group}]` : ''}`;
            };
            const sep = en ? ', ' : '、';
            lines.push('');
            lines.push(en ? 'Top gainers:' : '涨幅居前：');
            lines.push(sorted.slice(0, 8).map(format).join(sep));
            lines.push(en ? 'Top losers:' : '跌幅居前：');
            lines.push(sorted.slice(-8).reverse().map(format).join(sep));
        }
        return lines.join('\n');
    }

    private _sendHeatmapToPi(): void {
        if (!this.heatmapGroups.length) {
            this.options.onToast?.('warning', '热力图还没有数据，无法发给 PI');
            return;
        }
        const text = this._heatmapSummaryText();
        if (this.options.onSendToPi) {
            this.options.onSendToPi(text);
        } else {
            try {
                void navigator.clipboard?.writeText(text);
                this.options.onToast?.('info', '已复制热力图摘要到剪贴板');
            } catch { /* ignore */ }
        }
    }

    private _heatmapMaxShock(): number {
        if (this.heatmapDelta > 0) {
            if (this.heatmapDelta <= 1) return 1;
            if (this.heatmapDelta <= 5) return 2;
            if (this.heatmapDelta <= 15) return 3;
            return 5;
        }
        const market = String(this.filter.market || '').toLowerCase();
        return market === 'stocks' ? 10 : 5;
    }

    private _heatmapMenu(symbol: string, event: MouseEvent): void {
        const row = this.rowsByKey.get(symbol) || { symbol };
        const favorite = this.favorites.has(symbol);
        const item = this.heatmapGroups
            .flatMap((group) => group.items || [])
            .find((entry) => entry.symbol === symbol);
        const last = Number((item as unknown as { last?: number })?.last || 0);
        const items: Array<{ label: string; run?: () => void;
                               separator?: boolean; disabled?: boolean }> = [
            {
                label: '打开图表',
                run: () => this.options.onRowDoubleClick?.(symbol, row),
            },
            {
                label: favorite ? '取消自选' : '加入自选',
                run: () => {
                    const next = this.options.onToggleFavorite?.(symbol);
                    if (Array.isArray(next)) this.setFavorites(next);
                },
            },
        ];
        const ruleInfo = this.heatmapRuleMap[symbol];
        if (ruleInfo && typeof ruleInfo === 'object') {
            const sourceMap: Record<string, string> = {
                market: '市场默认', industry: '行业',
                bucket: '当前分组', group: '自选分组',
            };
            const pct = Number(ruleInfo.pct || 0);
            const ratio = Number(ruleInfo.ratio || 0);
            items.push({
                label: `区间规则：${sourceMap[String(ruleInfo.source || '')]
                    || String(ruleInfo.source || '')}·${String(ruleInfo.key || '')}`
                    + ` · 涨 ${pct > 0 ? `${pct}%` : '关'}`
                    + ` / 放量 ${ratio > 0 ? `${ratio}倍` : '关'}`,
                disabled: true,
            });
        } else if (this.heatmapRuleMeta
            && this.heatmapRuleMeta.counts) {
            items.push({
                label: '区间规则：市场默认阈值',
                disabled: true,
            });
        }
        if (last > 0) {
            const name = String(row.name || item?.name || symbol);
            items.push({
                label: '上破 +5% 加预警',
                run: () => this.options.onAddAlert?.(symbol, {
                    symbol,
                    price: Number((last * 1.05).toFixed(4)),
                    cross: '上穿',
                    action: 'none',
                    message: `热力图：${name} 上破 +5%`,
                }),
            });
            items.push({
                label: '下破 -5% 加预警',
                run: () => this.options.onAddAlert?.(symbol, {
                    symbol,
                    price: Number((last * 0.95).toFixed(4)),
                    cross: '下穿',
                    action: 'none',
                    message: `热力图：${name} 下破 -5%`,
                }),
            });
        }
        items.push({
            label: '复制代码',
            run: () => {
                try {
                    void navigator.clipboard?.writeText(symbol);
                } catch { /* ignore */ }
            },
        });
        items.push({
            label: '在表格中查看',
            separator: true,
            run: () => {
                // ★ 用户 2026-12-25：这里只是「热力图 ↔ 表格」**切视图** ——
                //   保持当前「类型 / 交易所」等筛选条件不变。
                //   以前把搜索框写成这个代码 → 表格被过滤成只剩这一个标的，
                //   同类型 / 交易所的其它标的都看不到了 ✗
                //   现在：切过去 + 把这一行**高亮并滚到可见**（不动筛选）✓
                this.selectedSymbol = symbol;
                this.setView('table');
                try {
                    this.grid.select(symbol, true);
                } catch { /* ignore */ }
            },
        });
        showMenu(event.clientX, event.clientY, items);
    }

    private _heatmapTheme(): Record<string, unknown> {
        const theme = this.currentTheme;
        if (!theme) return {};
        const palette = gridPalette(theme);
        const tv = this.heatmapScheme === 'tv';
        return {
            background: palette.background,
            border: palette.border,
            text: palette.text,
            muted: palette.muted,
            positive: tv ? palette.negative : palette.positive,
            negative: tv ? palette.positive : palette.negative,
            neutral: palette.border,
            legendBackground: palette.headerBackground,
        };
    }

    setView(view: 'table' | 'heatmap'): this {
        const next = view === 'heatmap' ? 'heatmap' : 'table';
        if (next === this.view) return this;
        this.view = next;
        const heatmap = next === 'heatmap';
        this.tableButton?.classList.toggle('on', !heatmap);
        this.heatmapButton?.classList.toggle('on', heatmap);
        this.heatmapRow.style.display = heatmap ? '' : 'none';
        this.heatmapHost.style.display = heatmap ? '' : 'none';
        this.gridHost.style.display = heatmap ? 'none' : '';
        if (heatmap) {
            this._ensureHeatmapScopeAvailable();
            this._ensureHeatmap();
            this._renderHeatmapCrumb();
            this.heatmap?.setOptions({
                maxShock: this._heatmapMaxShock(),
                query: this.filter.text,
                marked: this._heatmapMarked(),
                selected: this.selectedSymbol,
                multiSelected: [...this.selectedSymbols],
                alerted: [...this.heatmapAlerted],
                metric: this.heatmapMetric,
            });
            // 热力图不占股票订阅池（表格可见集合先置空）
            this.options.onVisibleChange?.([]);
            this._emitHeatmap(true);
            this.heatmapStatus.textContent = '热力图：加载中…';
            this._applyHeatmapTheme();
        } else {
            this._emitHeatmap(false);
            this._scheduleVisible();
            if (this.selectedSymbol) {
                this.grid.select(this.selectedSymbol, true);
            }
        }
        return this;
    }

    private _applyHeatmapTheme(): void {
        if (this.heatmap) {
            this.heatmap.setOptions({ theme: this._heatmapTheme() } as never);
        }
    }

    /** 后端 `heatmap` 补丁 → 分组热力图 ✓ */
    setHeatmap(patch: Record<string, unknown>): this {
        const meta = (patch.meta && typeof patch.meta === 'object'
            ? patch.meta : {}) as Record<string, unknown>;
        this.heatmapMeta = meta;
        if (meta.sources && typeof meta.sources === 'object') {
            this._applyHeatmapSources(meta.sources);
        }
        this.heatmapRecommended = String(meta.recommended || '');
        this.heatmapRuleMeta = (meta.delta_rule_meta
            && typeof meta.delta_rule_meta === 'object')
            ? meta.delta_rule_meta as Record<string, any> : {};
        this.heatmapRuleMap = (meta.delta_rule_map
            && typeof meta.delta_rule_map === 'object')
            ? meta.delta_rule_map as Record<string, any> : {};
        this._syncRuleAuditCounts();
        if (meta.snapshots && typeof meta.snapshots === 'object') {
            this.heatmapSnapshots = meta.snapshots as Record<string, any>;
            const limit = Number(this.heatmapSnapshots.limit_mb);
            if (Number.isFinite(limit) && limit > 0) {
                this.heatmapSnapshotLimitMb = limit;
            }
            this._applySnapshotPolicy(this.heatmapSnapshots.policy);
        }
        if (this.view !== 'heatmap') return this;
        const groups = Array.isArray(patch.groups)
            ? patch.groups as HeatGroup[] : [];
        const error = String(meta.error || '');
        if (!groups.length && meta.loading !== true && !error
                && this.heatmapScope !== 'all'
                && this.heatmapScope !== 'favorites'
                && this.heatmapScope !== 'positions') {
            // ★ 非 All 范围无标的（表格 / 筛选结果为空）→ 自动回 All，
            //   避免整个热力图不出（用户 2026-12-27 要求）✓
            const changed = this._ensureHeatmapScopeAvailable();
            if (changed) {
                this._saveHeatmapState();
                this._emitHeatmap(true);
                this.heatmapStatus.textContent = '热力图：加载中…';
                return this;
            }
        }
        const heatmap = this._ensureHeatmap();
        this.heatmapGroups = groups;
        if (this._pruneRuleMarked()) this._saveHeatmapState();
        this.heatmapCanDrill = meta.can_drill === true;
        if (Array.isArray(meta.drill)) {
            this.heatmapDrill = meta.drill.map((item) => String(item))
                .filter(Boolean);
            this._renderHeatmapCrumb();
        }
        heatmap.setGroups(this._visibleHeatmapGroups(groups));
        if (meta.loading === true && !groups.length) {
            this.heatmapStatus.textContent = '热力图：正在拉取行情…';
        } else if (error) {
            this.heatmapStatus.textContent = `热力图：${error}`;
        } else {
            const shown = Number(meta.shown || 0) || 0;
            const total = Number(meta.total || 0) || shown;
            const source = String(meta.source || '');
            const updated = String(meta.updated || '');
            const hint = String(meta.hint || '');
            const rec = String(meta.recommended || '');
            const quiet = String(meta.quiet || '');
            const ruleMeta = (meta.delta_rule_meta
                && typeof meta.delta_rule_meta === 'object')
                ? meta.delta_rule_meta as Record<string, any> : null;
            const ruleCounts = (ruleMeta?.counts
                && typeof ruleMeta.counts === 'object')
                ? ruleMeta.counts as Record<string, unknown> : null;
            const ruleSummary = ruleCounts
                ? `规则 市场${Number(ruleCounts.market || 0)}`
                    + `/行业${Number(ruleCounts.industry || 0)}`
                    + `/分组${Number(ruleCounts.bucket || 0)}`
                    + `/自选${Number(ruleCounts.group || 0)}`
                : '';
            const snapInfo = this.heatmapSnapshots || {};
            const snapOver = snapInfo.over_limit === true;
            const cleanup = (snapInfo.last_cleanup
                && typeof snapInfo.last_cleanup === 'object')
                ? snapInfo.last_cleanup as Record<string, any> : null;
            const cleanupAge = cleanup ? Number(cleanup.age) : NaN;
            const cleanupRecent = !!cleanup
                && Number.isFinite(cleanupAge) && cleanupAge < 120;
            const recLabels: Record<string, string> = {
                eastmoney: '东财', tencent: '腾讯', sina: '新浪',
            };
            const current = source.split('-')[0];
            const showRec = rec && String(meta.source_pref || 'auto') === 'auto'
                && current && rec !== current;
            this.heatmapStatus.textContent = `热力图：${shown} 个标的`
                + (total && total !== shown ? ` / 共 ${total}` : '')
                + (source ? ` · ${source}` : '')
                + (updated ? ` · ${updated}` : '')
                + (meta.stale === true ? ' · 缓存' : '')
                + (meta.session === 'closed' ? ' · 休市' : '')
                + (Number(meta.delta_minutes || 0) > 0
                    ? ` · ${Number(meta.delta_minutes)}分钟变化` : '')
                + (ruleSummary ? ` · ${ruleSummary}` : '')
                + (quiet ? ` · ${quiet}静默` : '')
                + (showRec
                    ? ` · 推荐${recLabels[rec] || rec}` : '')
                + (snapOver ? ' · 快照超限' : '')
                + (cleanupRecent ? ' · 已自动清理旧快照' : '')
                + (hint ? ` · ${hint}` : '');
            const hasRules = !!ruleCounts
                && Object.values(ruleCounts).some(
                    (value) => Number(value || 0) > 0);
            this.heatmapStatus.title = hasRules
                ? '点击按区间规则来源筛选（市场默认 / 行业 / 分组 / 自选）'
                : '';
            this.heatmapStatus.style.cursor = hasRules ? 'pointer' : '';
            this._syncHeatmapStatusSuffixes();
        }
        return this;
    }

    /** 跟随主题：表格 + **底部播放条**都要变色（以前只改表格 ✗） */
    applyTheme(theme: DeskTheme): void {
        this.currentTheme = theme;
        this.grid.setOptions?.({
            colorScheme: 'cn',
            theme: gridPalette(theme),
        } as never);
        this.ticker.setOptions?.({
            colorScheme: 'cn',
            theme: tickerPalette(theme),
        } as never);
        this._applyHeatmapTheme();
    }

    /** 收藏集合（首页 ★ 与这里同一份 localStorage ✓） */
    setFavorites(symbols: string[]): void {
        this.favorites = new Set((symbols || []).map((item) => String(item)));
        this._applyFavoriteColumn();
        this._applyHeatmapMarks();
    }

    private _heatmapMarked(): string[] {
        return [...new Set([...this.favorites,
            ...this.heatmapRuleMarked])];
    }

    private _applyHeatmapMarks(): void {
        this.heatmap?.setOptions({ marked: this._heatmapMarked() });
    }

    /** 把「★ / ☆ + 点击切换」装进末列（每次收藏变化 / 换列都重装 ✓） */
    private _applyFavoriteColumn(): void {
        const favorites = this.favorites;
        const toggle = this.options.onToggleFavorite;
        const column: DataGridColumn = {
            ...FAVORITE_COLUMN,
            action: {
                text: (row) => (favorites.has(String(row.symbol ?? ''))
                    ? '★' : '☆'),
                title: (row) => (favorites.has(String(row.symbol ?? ''))
                    ? '取消收藏' : '加入收藏'),
                className: (row) => (favorites.has(String(row.symbol ?? ''))
                    ? 'on' : ''),
                run: (row) => {
                    const symbol = String(row.symbol ?? '');
                    if (!symbol) return;
                    const next = toggle?.(symbol);
                    if (Array.isArray(next)) this.setFavorites(next);
                },
            },
        };
        const columns = this.columns.map((item) => (
            item.key === FAVORITE_COLUMN.key ? column : item));
        this.columns = columns;
        this.grid.setColumns(columns.map((item) => ({ ...item })));
    }

    /** 加载中（空表显示「正在加载 X 合约…」✓） */
    /** 播放条开关状态（`settings` 补丁 → 这里同步按钮 ✓） */
    setSettings(settings: Record<string, unknown>): void {
        const value = settings?.ticker_only_quoted;
        this.tickerOnlyQuoted = value === true || value === 1
            || value === 'true';
        this._syncTickerButton();
        const raw = settings?.quote_heatmap_state;
        if (raw && typeof raw === 'object') {
            this._applyHeatmapState(raw as Record<string, unknown>);
            // ★ 用户 2026-12-27：热力图「范围」默认 All —— 旧状态可能是
            //   筛选结果 / 表格筛选，空集合时热力图整块空白；启动统一回 All ✓
            this.heatmapScope = 'all';
            if (this.heatmapScopeSelect) {
                this.heatmapScopeSelect.value = 'all';
            }
        }
        const rawViews = settings?.quote_heatmap_views;
        if (Array.isArray(rawViews)) {
            this.heatmapViews = rawViews
                .filter((item) => item && typeof item === 'object')
                .slice(0, 20)
                .map((item) => item as Record<string, any>);
        }
        const limit = Number(settings?.quote_heatmap_snapshot_limit_mb);
        if (Number.isFinite(limit) && limit > 0) {
            this.heatmapSnapshotLimitMb = limit;
        }
        this._applySnapshotPolicy(settings?.quote_heatmap_snapshot_policy);
        const rawTemplates = settings?.quote_heatmap_snapshot_templates;
        if (Array.isArray(rawTemplates)) {
            this.heatmapSnapshotTemplates = this._normalizeSnapshotTemplates(
                rawTemplates);
        }
        const strategy = String(
            settings?.quote_heatmap_import_strategy || '');
        this.heatmapImportStrategy = ['overwrite', 'keep', 'rules'].includes(
            strategy) ? strategy as 'overwrite' | 'keep' | 'rules' : '';
        const rawPrefs = settings?.quote_heatmap_import_prefs;
        if (rawPrefs && typeof rawPrefs === 'object') {
            const src = rawPrefs as Record<string, unknown>;
            this.heatmapImportPrefs = {
                views: src.views !== false,
                templates: src.templates !== false,
                strategy: src.strategy !== false,
            };
        }
        const rawUndoLimit = Number(
            settings?.quote_heatmap_template_undo_limit);
        if ([3, 5, 10].includes(rawUndoLimit)) {
            this.heatmapTemplateUndoLimit = rawUndoLimit;
        }
        if (Array.isArray(settings?.quote_heatmap_template_undo)) {
            this.heatmapTemplateUndoStack = this._normalizeTemplateUndoStack(
                settings?.quote_heatmap_template_undo);
            this._syncHeatmapTemplateUndoButton();
        }
        this.heatmapProbeNotify = settings?.quote_heatmap_probe_notify
            !== false && settings?.quote_heatmap_probe_notify !== 0
            && settings?.quote_heatmap_probe_notify !== 'false';
        const rawProbeMode = String(
            settings?.quote_heatmap_probe_notify_mode || '');
        if (rawProbeMode === 'off' || rawProbeMode === 'fail'
            || rawProbeMode === 'all') {
            this.heatmapProbeNotifyMode = rawProbeMode;
        } else {
            this.heatmapProbeNotifyMode = this.heatmapProbeNotify
                ? 'fail' : 'off';
        }
        this.heatmapProbeNotify = this.heatmapProbeNotifyMode !== 'off';
        const fgOnly = settings?.quote_heatmap_probe_notify_foreground_only;
        this.heatmapProbeNotifyForegroundOnly = fgOnly === true
            || fgOnly === 1 || fgOnly === 'true';
        const soundRaw = settings?.alert_sound;
        this.alertSound = soundRaw !== false && soundRaw !== 0
            && soundRaw !== 'false';
        const desktopRaw = settings?.alert_desktop;
        this.alertDesktop = desktopRaw !== false && desktopRaw !== 0
            && desktopRaw !== 'false';
        const rawDnd = settings?.quote_heatmap_notify_dnd;
        if (rawDnd && typeof rawDnd === 'object') {
            const src = rawDnd as Record<string, unknown>;
            this.notifyDndEnabled = src.enabled === true
                || src.enabled === 1 || src.enabled === 'true';
            this.notifyDndAlertEnabled = src.alertEnabled === true
                || src.alertEnabled === 1
                || src.alertEnabled === 'true';
            const mode = String(src.mode || '');
            if (mode === 'window' || mode === 'trading'
                || mode === 'all') {
                this.notifyDndMode = mode;
            }
            const market = String(src.market || 'all');
            if (['all', 'CN', 'HK', 'US'].includes(market)) {
                this.notifyDndMarket =
                    market as 'all' | 'CN' | 'HK' | 'US';
            }
            const start = String(src.start || '');
            if (/^\d{1,2}:\d{2}$/.test(start)) this.notifyDndStart = start;
            const end = String(src.end || '');
            if (/^\d{1,2}:\d{2}$/.test(end)) this.notifyDndEnd = end;
            this._syncHeatmapStatusSuffixes();
        }
        if (Array.isArray(settings?.quote_heatmap_conflict_presets)) {
            this.heatmapConflictPresets = this._normalizeConflictPresets(
                settings?.quote_heatmap_conflict_presets);
        }
    }

    /** 预警提示音 / 桌面通知开关（app `alert_prefs` 补丁 → 通知中心同步 ✓） */
    public setAlertPrefs(prefs: { sound?: boolean; desktop?: boolean }): this {
        this.alertSound = prefs?.sound !== false;
        this.alertDesktop = prefs?.desktop !== false;
        return this;
    }

    private _normalizeSnapshotTemplates(raw: unknown): Array<Record<string, any>> {
        if (!Array.isArray(raw)) return [];
        const out: Array<Record<string, any>> = [];
        for (const item of raw.slice(0, 20)) {
            if (!item || typeof item !== 'object') continue;
            const src = item as Record<string, any>;
            const name = String(src.name || '').trim().slice(0, 40);
            if (!name) continue;
            const limitMb = Number(src.limit_mb);
            const policySrc = (src.policy && typeof src.policy === 'object')
                ? src.policy as Record<string, any> : {};
            const policy: Record<string, {
                keep_minutes: number; max_mb: number;
            }> = {};
            for (const key of ['CN', 'HK', 'US']) {
                const itemPolicy = (policySrc[key]
                    && typeof policySrc[key] === 'object')
                    ? policySrc[key] as Record<string, any> : {};
                const keep = Number(itemPolicy.keep_minutes);
                const mb = Number(itemPolicy.max_mb);
                policy[key] = {
                    keep_minutes: Number.isFinite(keep) && keep > 0
                        ? Math.min(240, keep) : 60,
                    max_mb: Number.isFinite(mb) && mb > 0
                        ? Math.min(64, mb) : 2,
                };
            }
            const ctxSrc = (src.context && typeof src.context === 'object')
                ? src.context as Record<string, any> : null;
            const context = ctxSrc ? {
                source: ['auto', 'eastmoney', 'tencent', 'sina']
                    .includes(String(ctxSrc.source))
                    ? String(ctxSrc.source) : 'auto',
                scheme: String(ctxSrc.scheme) === 'tv' ? 'tv' : 'cn',
                group: ['auto', 'industry', 'concept', 'region', 'cap',
                    'exchange', 'variety', 'none'].includes(
                        String(ctxSrc.group))
                    ? String(ctxSrc.group) : 'auto',
                metric: ['amount', 'amount_delta', 'volume', 'cap',
                    'equal'].includes(String(ctxSrc.metric))
                    ? String(ctxSrc.metric) : 'amount',
                scope: ['all', 'favorites', 'positions', 'table', 'screener']
                    .includes(String(ctxSrc.scope))
                    ? String(ctxSrc.scope) : 'all',
            } : null;
            out.push({
                id: String(src.id || `t${Date.now()}${out.length}`).slice(0, 64),
                name,
                limit_mb: Number.isFinite(limitMb) && limitMb > 0
                    ? Math.min(512, limitMb) : 8,
                policy,
                ...(context ? { context } : {}),
                created_at: Number(src.created_at) || Date.now(),
            });
        }
        return out;
    }

    private _persistSnapshotTemplates(): void {
        this.options.onHeatmapSettingChange?.(
            'quote_heatmap_snapshot_templates',
            this.heatmapSnapshotTemplates.map((item) => ({
                ...item,
                policy: Object.fromEntries(
                    Object.entries(item.policy || {}).map(
                        ([market, value]) => [market, { ...(value as object) }])),
            })));
    }

    private _snapshotTemplateMatches(template: Record<string, any>): boolean {
        if (Math.round(Number(template.limit_mb || 0))
            !== Math.round(this.heatmapSnapshotLimitMb)) {
            return false;
        }
        const policy = template.policy || {};
        return ['CN', 'HK', 'US'].every((market) => {
            const a = this.heatmapSnapshotPolicy[market];
            const b = policy[market];
            return !!a && !!b
                && Number(a.keep_minutes) === Number(b.keep_minutes)
                && Number(a.max_mb) === Number(b.max_mb);
        });
    }

    private _applySnapshotTemplate(template: Record<string, any>,
                                   withContext = false): void {
        const normalized = this._normalizeSnapshotTemplates([template]);
        if (!normalized.length) return;
        const item = normalized[0];
        const diffs = this._snapshotTemplateContextDiff(template);
        const undoEntry = {
            templateId: String(item.id || template.id || '').slice(0, 64),
            name: item.name,
            appliedTemplate: this.heatmapAppliedTemplate,
            limit_mb: Math.round(Number(this.heatmapSnapshotLimitMb) || 8),
            policy: Object.fromEntries(
                Object.entries(this.heatmapSnapshotPolicy).map(
                    ([market, value]) => [market, { ...value }])),
            context: this._heatmapTemplateContext(),
        };
        this.heatmapTemplateUndoStack = [
            ...this.heatmapTemplateUndoStack, undoEntry]
            .slice(-this._templateUndoLimit());
        this._persistTemplateUndo();
        this.heatmapSnapshotPolicy = Object.fromEntries(
            Object.entries(item.policy).map(
                ([market, value]) => [market,
                    { ...(value as { keep_minutes: number; max_mb: number }) }]));
        this.heatmapSnapshotLimitMb = item.limit_mb;
        this.options.onHeatmapSettingChange?.(
            'quote_heatmap_snapshot_policy',
            Object.fromEntries(Object.entries(this.heatmapSnapshotPolicy)
                .map(([market, value]) => [market, { ...value }])));
        this.options.onHeatmapSettingChange?.(
            'quote_heatmap_snapshot_limit_mb', item.limit_mb);
        if (withContext) {
            this._applySnapshotTemplateContext(item.context);
        }
        this.heatmapAppliedTemplate = withContext
            ? item.name : `${item.name}（仅策略）`;
        this._syncHeatmapStatusSuffixes();
        this.heatmapSnapshots = {
            ...this.heatmapSnapshots,
            limit_mb: item.limit_mb,
            limit_text: `${item.limit_mb}.0MB`,
            over_limit: Number(this.heatmapSnapshots.total_bytes || 0)
                > item.limit_mb * 1024 * 1024,
        };
        this.options.onToast?.('success', withContext
            ? `已应用快照模板（策略 + 上下文）：${item.name}`
            : `已应用快照模板（仅策略）：${item.name}`);
        this.options.onHeatmapAudit?.({
            kind: 'template_apply',
            summary: `${withContext
                ? '应用模板（策略 + 上下文）' : '应用模板（仅策略）'}：${item.name}`,
            changes: withContext
                ? diffs.map((entry) =>
                    `${entry.label} ${entry.from}→${entry.to}`)
                : [`快照上限 ${item.limit_mb}MB`],
        });
    }

    private _undoSnapshotTemplateApply(): void {
        const stack = [...this.heatmapTemplateUndoStack];
        const undo = stack.pop();
        if (!undo) return;
        this.heatmapTemplateUndoStack = stack;
        this._persistTemplateUndo();
        this.heatmapSnapshotPolicy = Object.fromEntries(
            Object.entries(undo.policy).map(
                ([market, value]) => [market, { ...value }]));
        this.heatmapSnapshotLimitMb = undo.limit_mb;
        this.options.onHeatmapSettingChange?.(
            'quote_heatmap_snapshot_policy',
            Object.fromEntries(Object.entries(this.heatmapSnapshotPolicy)
                .map(([market, value]) => [market, { ...value }])));
        this.options.onHeatmapSettingChange?.(
            'quote_heatmap_snapshot_limit_mb', undo.limit_mb);
        this.heatmapSnapshots = {
            ...this.heatmapSnapshots,
            limit_mb: undo.limit_mb,
            limit_text: `${undo.limit_mb}.0MB`,
            over_limit: Number(this.heatmapSnapshots.total_bytes || 0)
                > undo.limit_mb * 1024 * 1024,
        };
        this.heatmapAppliedTemplate = undo.appliedTemplate;
        this._applySnapshotTemplateContext(undo.context);
        this._syncHeatmapStatusSuffixes();
        this.options.onHeatmapAudit?.({
            kind: 'template_undo',
            summary: `撤销模板应用：${undo.name}`
                + (stack.length ? `（剩余 ${stack.length} 步可撤销）` : ''),
            changes: [],
        });
        this.options.onToast?.('info', `已撤销模板应用：${undo.name}`
            + (stack.length ? `（剩余 ${stack.length} 步）` : ''));
    }

    private _applySnapshotTemplateContext(raw: unknown): void {
        if (!raw || typeof raw !== 'object') return;
        const ctx = raw as Record<string, unknown>;
        let dirty = false;
        const metric = String(ctx.metric || '');
        if (['amount', 'amount_delta', 'volume', 'cap', 'equal']
            .includes(metric) && metric !== this.heatmapMetric) {
            this.heatmapMetric = metric;
            dirty = true;
        }
        const group = String(ctx.group || '');
        if (['auto', 'industry', 'concept', 'region', 'cap', 'exchange',
            'variety', 'none'].includes(group)
            && group !== this.heatmapGroup) {
            this.heatmapGroup = group;
            this.heatmapDrill = [];
            dirty = true;
        }
        const scope = String(ctx.scope || '');
        if (['all', 'favorites', 'positions', 'table', 'screener']
            .includes(scope) && scope !== this.heatmapScope) {
            this.heatmapScope = scope;
            this.heatmapDrill = [];
            dirty = true;
        }
        const scheme = String(ctx.scheme || '') === 'tv' ? 'tv' : 'cn';
        if (scheme !== this.heatmapScheme) {
            this.heatmapScheme = scheme;
            this.heatmap?.setOptions({ colorScheme: scheme });
            this._applyHeatmapTheme();
            dirty = true;
        }
        const source = String(ctx.source || '');
        if (['auto', 'eastmoney', 'tencent', 'sina'].includes(source)
            && source !== this.heatmapSource) {
            this.heatmapSource = source;
            dirty = true;
        }
        if (this.heatmapMetricSelect) {
            this.heatmapMetricSelect.value = this.heatmapMetric;
        }
        if (this.heatmapGroupSelect) {
            this.heatmapGroupSelect.value = this.heatmapGroup;
        }
        if (this.heatmapScopeSelect) {
            this.heatmapScopeSelect.value = this.heatmapScope;
        }
        if (this.heatmapSchemeSelect) {
            this.heatmapSchemeSelect.value = this.heatmapScheme;
        }
        if (this.heatmapSourceSelect) {
            this.heatmapSourceSelect.value = this.heatmapSource;
        }
        this.heatmap?.setOptions({ metric: this.heatmapMetric });
        this._renderHeatmapCrumb();
        if (dirty) {
            this._saveHeatmapState();
            this._emitHeatmap(true);
        }
    }

    private _deleteSnapshotTemplate(id: string): void {
        const before = this.heatmapSnapshotTemplates.length;
        const removed = this.heatmapSnapshotTemplates.find(
            (item) => String(item.id || '') === id
                || String(item.name || '') === id);
        this.heatmapSnapshotTemplates = this.heatmapSnapshotTemplates.filter(
            (item) => String(item.id || '') !== id
                && String(item.name || '') !== id);
        if (this.heatmapSnapshotTemplates.length === before) return;
        this._persistSnapshotTemplates();
        const removedName = String(removed?.name || id);
        const remaining = this.heatmapTemplateUndoStack.filter((item) =>
            item.templateId !== id
            && !(item.templateId === '' && item.name === removedName));
        if (remaining.length !== this.heatmapTemplateUndoStack.length) {
            this.heatmapTemplateUndoStack = remaining;
            this._persistTemplateUndo();
            this._syncHeatmapStatusSuffixes();
        }
        this.options.onToast?.('info', '已删除快照模板');
    }

    private _clearTemplateUndoStack(): void {
        if (!this.heatmapTemplateUndoStack.length) return;
        this.heatmapTemplateUndoStack = [];
        this._persistTemplateUndo();
        this._syncHeatmapStatusSuffixes();
        this.options.onToast?.('info', '已清空模板撤销栈');
    }

    private _promptText(title: string, defaultValue: string): Promise<string | null> {
        return new Promise((resolve) => {
            const mask = document.createElement('div');
            mask.style.cssText = 'position:fixed;inset:0;background:rgba(0,0,0,.45);'
                + 'z-index:13000;display:flex;align-items:center;'
                + 'justify-content:center;';
            const box = document.createElement('div');
            box.style.cssText = 'min-width:320px;padding:16px;border-radius:10px;'
                + 'background:var(--desk-panel,#161a20);'
                + 'color:var(--desk-text,#d8d9db);'
                + 'border:1px solid var(--desk-border,#262c36);'
                + 'font-size:12.5px;box-shadow:0 18px 48px rgba(0,0,0,.45);';
            const titleEl = document.createElement('div');
            titleEl.textContent = title;
            titleEl.style.cssText = 'font-weight:600;margin-bottom:8px;';
            const input = document.createElement('input');
            input.type = 'text';
            input.value = defaultValue;
            input.style.cssText = 'width:100%;box-sizing:border-box;height:28px;'
                + 'padding:0 8px;border-radius:6px;'
                + 'border:1px solid var(--desk-border,#262c36);'
                + 'background:var(--desk-panel,#161a20);color:inherit;'
                + 'font-size:12.5px;margin-bottom:10px;';
            const row = document.createElement('div');
            row.style.cssText = 'display:flex;justify-content:flex-end;gap:8px;';
            const cancel = document.createElement('button');
            cancel.textContent = '取消';
            cancel.className = 'desk-tool';
            const ok = document.createElement('button');
            ok.textContent = '保存';
            ok.className = 'desk-tool primary';
            const onKey = (event: KeyboardEvent): void => {
                if (event.key === 'Escape') done(null);
                else if (event.key === 'Enter') {
                    done(input.value.trim() || null);
                }
            };
            const done = (value: string | null): void => {
                mask.remove();
                document.removeEventListener('keydown', onKey);
                resolve(value);
            };
            cancel.addEventListener('click', () => done(null));
            ok.addEventListener('click', () => done(input.value.trim() || null));
            document.addEventListener('keydown', onKey);
            mask.addEventListener('mousedown', (event) => {
                if (event.target === mask) done(null);
            });
            row.append(cancel, ok);
            box.append(titleEl, input, row);
            mask.appendChild(box);
            document.body.appendChild(mask);
            input.focus();
            input.select();
        });
    }

    private _saveSnapshotTemplate(): void {
        const defaultName = `自定义 ${this.heatmapSnapshotLimitMb}MB`;
        void this._promptText('保存快照策略模板', defaultName)
            .then((name) => {
                if (!name) return;
                const template = {
                    id: `t${Date.now()}`,
                    name: name.slice(0, 40),
                    limit_mb: this.heatmapSnapshotLimitMb,
                    policy: Object.fromEntries(
                        Object.entries(this.heatmapSnapshotPolicy).map(
                            ([market, value]) => [market, { ...value }])),
                    context: this._heatmapTemplateContext(),
                    created_at: Date.now(),
                };
                const index = this.heatmapSnapshotTemplates.findIndex(
                    (item) => String(item.name || '') === template.name);
                if (index >= 0) {
                    template.id = String(this.heatmapSnapshotTemplates[index].id
                        || template.id);
                    template.created_at = Number(
                        this.heatmapSnapshotTemplates[index].created_at
                        || template.created_at);
                    this.heatmapSnapshotTemplates =
                        this.heatmapSnapshotTemplates.map((item, idx) =>
                            (idx === index ? template : item));
                } else {
                    this.heatmapSnapshotTemplates = [template,
                        ...this.heatmapSnapshotTemplates].slice(0, 20);
                }
                this._persistSnapshotTemplates();
                this.options.onToast?.('success',
                    `已保存快照模板：${template.name}`);
            });
    }

    private _snapshotTemplatesExportText(): string {
        return JSON.stringify({
            schema: 'minibt.heatmap.snapshot_templates',
            version: 1,
            exported_at: new Date().toISOString(),
            templates: this.heatmapSnapshotTemplates.map((item) => ({
                ...item,
                policy: Object.fromEntries(
                    Object.entries(item.policy || {}).map(
                        ([market, value]) => [market, { ...(value as object) }])),
            })),
            current: {
                limit_mb: this.heatmapSnapshotLimitMb,
                policy: Object.fromEntries(
                    Object.entries(this.heatmapSnapshotPolicy).map(
                        ([market, value]) => [market, { ...value }])),
            },
        }, null, 2);
    }

    private _exportSnapshotTemplates(): void {
        if (!this.heatmapSnapshotTemplates.length) {
            this.options.onToast?.('warning', '还没有自定义快照模板');
            return;
        }
        const text = this._snapshotTemplatesExportText();
        const now = new Date();
        const pad = (value: number) => String(value).padStart(2, '0');
        const stamp = `${now.getFullYear()}${pad(now.getMonth() + 1)}`
            + `${pad(now.getDate())}-${pad(now.getHours())}`
            + `${pad(now.getMinutes())}${pad(now.getSeconds())}`;
        if (this.options.onExportCsv) {
            this.options.onExportCsv(
                `heatmap-snapshot-templates-${stamp}.json`, text);
            this.options.onToast?.('success',
                `已导出 ${this.heatmapSnapshotTemplates.length} 个快照模板`);
        } else {
            try {
                void navigator.clipboard?.writeText(text);
                this.options.onToast?.('info', '快照模板 JSON 已复制到剪贴板');
            } catch { /* ignore */ }
        }
    }

    private _importSnapshotTemplates(): void {
        this._pickJsonFile((text) =>
            this._importSnapshotTemplatesText(text));
    }

    private _importSnapshotTemplatesText(text: string): void {
        let parsed: unknown;
        try {
            parsed = JSON.parse(text);
        } catch {
            this.options.onToast?.('warning', '快照模板 JSON 解析失败');
            return;
        }
        const record = parsed && typeof parsed === 'object'
            ? parsed as Record<string, any> : null;
        const raw = Array.isArray(parsed)
            ? parsed
            : (record && Array.isArray(record.templates)
                ? record.templates : []);
        const incoming = this._normalizeSnapshotTemplates(raw);
        if (!incoming.length) {
            this.options.onToast?.('warning', '文件中没有可用快照模板');
            return;
        }
        const merged = [...this.heatmapSnapshotTemplates];
        for (const template of incoming) {
            const index = merged.findIndex(
                (item) => String(item.name || '') === template.name);
            if (index >= 0) merged[index] = template;
            else merged.unshift(template);
        }
        this.heatmapSnapshotTemplates = merged.slice(0, 20);
        this._persistSnapshotTemplates();
        this.options.onToast?.('success',
            `已导入 ${incoming.length} 个快照模板`);
    }

    private _applySnapshotPolicy(raw: unknown): void {
        if (!raw || typeof raw !== 'object') return;
        const source = raw as Record<string, any>;
        for (const key of ['CN', 'HK', 'US']) {
            const item = source[key];
            if (!item || typeof item !== 'object') continue;
            const keep = Number(item.keep_minutes);
            const mb = Number(item.max_mb);
            this.heatmapSnapshotPolicy[key] = {
                keep_minutes: Number.isFinite(keep) && keep > 0
                    ? Math.min(240, keep) : 60,
                max_mb: Number.isFinite(mb) && mb > 0
                    ? Math.min(64, mb) : 2,
            };
        }
    }

    private _snapshotPresets(): Record<string, {
        label: string; limit: number;
        policy: Record<string, { keep_minutes: number; max_mb: number }>;
    }> {
        return {
            conservative: {
                label: '保守', limit: 4,
                policy: {
                    CN: { keep_minutes: 30, max_mb: 2 },
                    HK: { keep_minutes: 15, max_mb: 1 },
                    US: { keep_minutes: 15, max_mb: 1 },
                },
            },
            balanced: {
                label: '均衡', limit: 8,
                policy: {
                    CN: { keep_minutes: 60, max_mb: 4 },
                    HK: { keep_minutes: 30, max_mb: 2 },
                    US: { keep_minutes: 30, max_mb: 2 },
                },
            },
            long: {
                label: '长时间', limit: 16,
                policy: {
                    CN: { keep_minutes: 120, max_mb: 8 },
                    HK: { keep_minutes: 60, max_mb: 4 },
                    US: { keep_minutes: 60, max_mb: 4 },
                },
            },
        };
    }

    private _snapshotPresetName(): string {
        const presets = this._snapshotPresets();
        for (const [key, preset] of Object.entries(presets)) {
            const match = Object.keys(preset.policy).every((market) => {
                const current = this.heatmapSnapshotPolicy[market];
                const wanted = preset.policy[market];
                return !!current
                    && Number(current.keep_minutes) === wanted.keep_minutes
                    && Number(current.max_mb) === wanted.max_mb;
            });
            if (match
                && Math.round(this.heatmapSnapshotLimitMb) === preset.limit) {
                return key;
            }
        }
        return '';
    }

    private _applySnapshotPreset(key: string): void {
        const preset = this._snapshotPresets()[key];
        if (!preset) return;
        this.heatmapSnapshotPolicy = Object.fromEntries(
            Object.entries(preset.policy).map(
                ([market, item]) => [market, { ...item }]));
        this.heatmapSnapshotLimitMb = preset.limit;
        this.options.onHeatmapSettingChange?.(
            'quote_heatmap_snapshot_policy',
            Object.fromEntries(Object.entries(this.heatmapSnapshotPolicy)
                .map(([market, item]) => [market, { ...item }])));
        this.options.onHeatmapSettingChange?.(
            'quote_heatmap_snapshot_limit_mb', preset.limit);
        this.heatmapSnapshots = {
            ...this.heatmapSnapshots,
            limit_mb: preset.limit,
            limit_text: `${preset.limit}.0MB`,
            over_limit: Number(this.heatmapSnapshots.total_bytes || 0)
                > preset.limit * 1024 * 1024,
        };
        this.options.onToast?.('success',
            `已应用快照策略：${preset.label}`);
    }

    private _setSnapshotPolicy(market: string,
                               field: 'keep_minutes' | 'max_mb',
                               value: number): void {
        const key = String(market || 'CN').toUpperCase();
        const current = this.heatmapSnapshotPolicy[key]
            || { keep_minutes: 60, max_mb: 2 };
        this.heatmapSnapshotPolicy = {
            ...this.heatmapSnapshotPolicy,
            [key]: { ...current, [field]: value },
        };
        this.options.onHeatmapSettingChange?.(
            'quote_heatmap_snapshot_policy',
            Object.fromEntries(Object.entries(this.heatmapSnapshotPolicy)
                .map(([name, item]) => [name, { ...item }])));
        this.options.onToast?.('info',
            `${key} 快照策略：保留 ${this.heatmapSnapshotPolicy[key].keep_minutes} 分钟 / ${this.heatmapSnapshotPolicy[key].max_mb}MB`);
    }

    private _heatmapState(): Record<string, unknown> {
        return {
            metric: this.heatmapMetric,
            group: this.heatmapGroup,
            scope: this.heatmapScope,
            scheme: this.heatmapScheme,
            alertMove: this.heatmapAlertMove,
            alertQuiet: this.heatmapAlertQuiet,
            source: this.heatmapSource,
            delta: this.heatmapDelta,
            deltaAlert: this.heatmapDeltaAlert,
            deltaAmountRatio: this.heatmapDeltaAmountRatio,
            deltaAlerts: {
                CN: { ...this.heatmapDeltaAlerts.CN },
                HK: { ...this.heatmapDeltaAlerts.HK },
                US: { ...this.heatmapDeltaAlerts.US },
            },
            deltaRules: this.heatmapDeltaRules.map(
                (rule) => ({ ...rule })),
            deltaRulesUndo: this.deltaRulesUndoStack.map((entry) => ({
                rules: entry.rules.map((rule) => ({ ...rule })),
                label: entry.label,
                at: entry.at,
            })),
            deltaRuleImportStrategy: this.deltaRuleImportStrategy,
            ruleSort: this.heatmapRuleSort,
            sourceAutoSwitch: this.heatmapSourceAutoSwitch,
            ruleFilter: this.heatmapRuleFilter,
            ruleKeyFilter: this.heatmapRuleKeyFilter
                ? { ...this.heatmapRuleKeyFilter } : null,
            ruleMarked: [...this.heatmapRuleMarked].slice(0, 500),
            screenerSpec: this.heatmapScreenerSpec
                ? { ...this.heatmapScreenerSpec } : null,
            drill: [...this.heatmapDrill],
        };
    }

    private _saveHeatmapState(): void {
        this.options.onHeatmapStateChange?.(this._heatmapState());
    }

    private _applyHeatmapState(state: Record<string, unknown>): void {
        const metrics = ['amount', 'amount_delta', 'volume', 'cap', 'equal'];
        const groups = ['auto', 'industry', 'concept', 'region',
            'cap', 'exchange', 'variety', 'none'];
        const scopes = ['all', 'favorites', 'positions', 'table', 'screener'];
        const metric = String(state.metric || '');
        if (metrics.includes(metric)) this.heatmapMetric = metric;
        const group = String(state.group || '');
        if (groups.includes(group)) this.heatmapGroup = group;
        const scope = String(state.scope || '');
        if (scopes.includes(scope)) this.heatmapScope = scope;
        this.heatmapScheme = String(state.scheme || '') === 'tv' ? 'tv' : 'cn';
        const alertRaw = Number(state.alertMove);
        if (Number.isFinite(alertRaw) && alertRaw >= 0 && alertRaw <= 50) {
            this.heatmapAlertMove = alertRaw;
        }
        const quietRaw = Number(state.alertQuiet);
        if (Number.isFinite(quietRaw) && quietRaw >= 0 && quietRaw <= 60) {
            this.heatmapAlertQuiet = quietRaw;
        }
        const source = String(state.source || '');
        if (['auto', 'eastmoney', 'tencent', 'sina'].includes(source)) {
            this.heatmapSource = source;
        }
        const ruleFilter = String(state.ruleFilter || '');
        this.heatmapRuleFilter = (['market', 'industry', 'bucket', 'group']
            .includes(ruleFilter)
            ? ruleFilter : '') as '' | 'market' | 'industry' | 'bucket' | 'group';
        const rawKeyFilter = state.ruleKeyFilter;
        if (rawKeyFilter && typeof rawKeyFilter === 'object') {
            const src = rawKeyFilter as Record<string, unknown>;
            const scope = String(src.scope || '').toLowerCase();
            const key = String(src.key || '').trim().slice(0, 120);
            const name = String(src.name || key).trim().slice(0, 120);
            this.heatmapRuleKeyFilter = (['industry', 'bucket', 'group']
                .includes(scope) && key)
                ? { scope, key, name: name || key } : null;
        } else {
            this.heatmapRuleKeyFilter = null;
        }
        const rawMarked = state.ruleMarked;
        this.heatmapRuleMarked = new Set(Array.isArray(rawMarked)
            ? rawMarked.map((item) => String(item))
                .filter(Boolean).slice(0, 500)
            : []);
        const delta = Number(state.delta);
        if (Number.isFinite(delta) && delta >= 0) {
            this.heatmapDelta = delta > 0 ? delta : 0;
        }
        const deltaAlert = Number(state.deltaAlert);
        if (Number.isFinite(deltaAlert) && deltaAlert >= 0
            && deltaAlert <= 20) {
            this.heatmapDeltaAlert = deltaAlert;
        }
        const deltaRatio = Number(state.deltaAmountRatio);
        if (Number.isFinite(deltaRatio) && deltaRatio >= 0
            && deltaRatio <= 20) {
            this.heatmapDeltaAmountRatio = deltaRatio;
        }
        const rawDeltaAlerts = state.deltaAlerts;
        if (rawDeltaAlerts && typeof rawDeltaAlerts === 'object') {
            for (const key of ['CN', 'HK', 'US'] as const) {
                const src = (rawDeltaAlerts as Record<string, any>)[key];
                if (!src || typeof src !== 'object') continue;
                const pct = Number(src.pct);
                const ratio = Number(src.ratio);
                this.heatmapDeltaAlerts[key] = {
                    pct: Number.isFinite(pct) && pct >= 0 && pct <= 20
                        ? pct : 0,
                    ratio: Number.isFinite(ratio) && ratio >= 0
                        && ratio <= 20 ? ratio : 0,
                };
            }
        } else if (Number.isFinite(deltaAlert)
            || Number.isFinite(deltaRatio)) {
            const pct = Number.isFinite(deltaAlert)
                && deltaAlert >= 0 && deltaAlert <= 20 ? deltaAlert : 0;
            const ratio = Number.isFinite(deltaRatio)
                && deltaRatio >= 0 && deltaRatio <= 20 ? deltaRatio : 0;
            for (const key of ['CN', 'HK', 'US'] as const) {
                this.heatmapDeltaAlerts[key] = { pct, ratio };
            }
        }
        const rawRules = state.deltaRules;
        if (Array.isArray(rawRules)) {
            this.heatmapDeltaRules = rawRules
                .filter((item) => item && typeof item === 'object')
                .slice(0, 50)
                .map((item) => {
                    const src = item as Record<string, any>;
                    const scope = this._ruleScopeOf(src.scope);
                    const key = String(src.key || '').trim().slice(0, 80);
                    const pct = Number(src.pct);
                    const ratio = Number(src.ratio);
                    return {
                        scope: scope as 'group' | 'industry' | 'bucket',
                        key,
                        pct: Number.isFinite(pct) && pct >= 0 && pct <= 20
                            ? pct : 0,
                        ratio: Number.isFinite(ratio) && ratio >= 0
                            && ratio <= 20 ? ratio : 0,
                    };
                })
                .filter((rule) => rule.key);
        }
        const rawUndo = state.deltaRulesUndo;
        if (Array.isArray(rawUndo)) {
            const stack: Array<{
                rules: Array<{ scope: 'group' | 'industry' | 'bucket';
                    key: string; pct: number; ratio: number }>;
                label: string; at: number;
            }> = [];
            for (const rawEntry of rawUndo.slice(0, 3)) {
                if (!rawEntry || typeof rawEntry !== 'object') continue;
                const entry = rawEntry as Record<string, any>;
                const rules = this._normalizeDeltaRules(entry.rules);
                if (!rules.length) continue;
                stack.push({
                    rules,
                    label: String(entry.label || '批量删除').slice(0, 40),
                    at: Number.isFinite(Number(entry.at))
                        ? Number(entry.at) : 0,
                });
            }
            this.deltaRulesUndoStack = stack;
        } else {
            this.deltaRulesUndoStack = [];
        }
        const importStrategy = String(state.deltaRuleImportStrategy || '');
        if (['overwrite', 'skip', 'rename'].includes(importStrategy)) {
            this.deltaRuleImportStrategy = importStrategy as
                'overwrite' | 'skip' | 'rename';
        }
        this.heatmapRuleSort = state.ruleSort === 'hits' ? 'hits' : 'default';
        this._syncDeltaAlertSelects();
        this.heatmapSourceAutoSwitch = state.sourceAutoSwitch === true;
        if (state.screenerSpec && typeof state.screenerSpec === 'object') {
            this.heatmapScreenerSpec = {
                ...(state.screenerSpec as Record<string, unknown>),
            };
        }
        this._syncRerunButton();
        if (Array.isArray(state.drill)) {
            this.heatmapDrill = state.drill.map((item) => String(item))
                .filter(Boolean);
        }
        if (this.heatmapMetricSelect) {
            this.heatmapMetricSelect.value = this.heatmapMetric;
        }
        if (this.heatmapGroupSelect) {
            this.heatmapGroupSelect.value = this.heatmapGroup;
        }
        if (this.heatmapScopeSelect) {
            this.heatmapScopeSelect.value = this.heatmapScope;
        }
        if (this.heatmapSchemeSelect) {
            this.heatmapSchemeSelect.value = this.heatmapScheme;
        }
        if (this.heatmapAlertSelect) {
            const value = String(this.heatmapAlertMove);
            const allowed = ['0', '3', '5', '7', '10'];
            this.heatmapAlertSelect.value = allowed.includes(value)
                ? value : (this.heatmapAlertMove >= 10 ? '10'
                    : String(this.heatmapAlertMove));
        }
        if (this.heatmapAlertQuietSelect) {
            const value = String(this.heatmapAlertQuiet);
            this.heatmapAlertQuietSelect.value = ['0', '5', '10', '15']
                .includes(value) ? value : '0';
        }
        if (this.heatmapSourceSelect) {
            this.heatmapSourceSelect.value = this.heatmapSource;
        }
        if (this.heatmapDeltaSelect) {
            this.heatmapDeltaSelect.value = ['0', '1', '3', '5', '15', '30']
                .includes(String(this.heatmapDelta))
                ? String(this.heatmapDelta) : '0';
        }
        this._syncDeltaAlertSelects();
        this._renderHeatmapCrumb();
        if (this.heatmap) {
            this.heatmap.setOptions({
                colorScheme: this.heatmapScheme,
                metric: this.heatmapMetric,
            });
            this.heatmap.setGroups(this._visibleHeatmapGroups());
            this._applyHeatmapMarks();
            this._applyHeatmapTheme();
        }
        this._syncHeatmapStatusSuffixes();
    }

    private _syncTickerButton(): void {
        const button = this.tickerButton;
        if (!button) return;
        button.classList.toggle('on', this.tickerOnlyQuoted);
        button.title = this.tickerOnlyQuoted
            ? '播放条：只显示有报价的合约（点一下改回全部）'
            : '播放条：显示全部合约（点一下只显示有报价的）';
    }

    /** 导出历史（后端 `exports` 补丁 → 弹共用菜单 ✓） */
    setExports(items: ExportRow[]): void {
        this.exports = Array.isArray(items) ? items : [];
        if (!this.pendingHistory) return;
        this.pendingHistory = false;
        showExportHistory(this.historyButton, this.exports, {
            onOpen: (path, folder) => this.options.onOpenExport?.(path, folder),
            onDelete: (path) => this.options.onExportRemove?.(path),
            onRemoveMissing: () => this.options.onExportRemoveMissing?.(),
            onClear: () => this.options.onExportClear?.(),
        });
    }

    /** 顶部「刷新」按钮功能（右键空白菜单复用同一动作 ✓） */
    private _refreshContracts(): void {
        this.setLoading(true, '刷新合约中…');
        this.options.onRefresh?.();
    }

    /** 外部（看盘页也有一份）直接弹历史菜单 ✓ */
    openExportHistory(): void {
        this.pendingHistory = true;
        this.options.onExportHistory?.();
        // ★ 等后端真实 `exports` 补丁再弹；不要马上用旧缓存，
        //   否则首次打开会显示“还没有导出过”（后端结果随后被忽略 ✗）
    }

    setLoading(loading: boolean, text = '正在加载合约…'): this {
        this.loading = !!loading;
        this.loadingText = text || '正在加载合约…';
        this._syncEmptyText();
        return this;
    }

    /** 空表文案：加载中 / 真的没有（不会再「永远在加载」✓） */
    private _syncEmptyText(): void {
        const grid = this.grid as unknown as { setOptions?: Function };
        const text = this.loading ? `（${this.loadingText}）`
            : '（暂无合约：换个类型 / 交易所，或点「刷新」重试）';
        grid.setOptions?.({ emptyText: text });
    }

    setRows(rows: RowData[]): this {
        this.loading = false;
        this.rowsByKey = new Map(rows.map((row) => [String(row.symbol ?? ''), row]));
        this.grid.setRows(rows);
        this._updateCount(rows.length);
        this._syncEmptyText();
        this._scheduleVisible();
        this._scheduleTableScopeEmit();
        return this;
    }

    appendRows(rows: RowData[]): this {
        for (const row of rows) this.rowsByKey.set(String(row.symbol ?? ''), row);
        this.grid.appendRows?.(rows);
        this._updateCount(this.rowsByKey.size);
        this._scheduleTableScopeEmit();
        return this;
    }

    updateRows(rows: RowData[]): this {
        // 只更新**当前列表里已有的合约**（拼写差异 / 别的交易所的旧补丁直接丢掉 ✓）
        const merged: RowData[] = [];
        for (const row of rows) {
            const key = String(row.symbol ?? '');
            const known = this.rowsByKey.get(key);
            if (!known) continue;             // ← 防「主力里混进大商所」✗
            const next = { ...known, ...row };
            // 报价行没有 spark（`null`）→ 保留上一次算好的走势 ✓
            if (next.spark == null && known.spark != null) {
                next.spark = known.spark;
            }
            // 名称缺了（报价行常常没有 name）→ 保留清单里的中文名 ✓
            if (!String(next.name ?? '').trim()) next.name = known.name;
            this.rowsByKey.set(key, next);
            merged.push(next);
        }
        if (merged.length) this.grid.updateRows(merged);
        return this;
    }

    setTicker(items: Array<Record<string, unknown>>): this {
        this.ticker.setData(items as never);
        return this;
    }

    /** Filter locally as the user types (over the loaded rows, like miniqt). */
    private _scheduleSearch(): void {
        if (this.searchTimer !== undefined) window.clearTimeout(this.searchTimer);
        this.searchTimer = window.setTimeout(() => {
            this.filter = { ...this.filter, text: this.search.value.trim() };
            this.grid.setFilter(this.filter.text);
            this.heatmap?.setOptions({ query: this.filter.text });
            this._scheduleTableScopeEmit();
            this.options.onFilterChange?.({ ...this.filter });
            this._maybeGlobalSearch(this.filter.text);
        }, 120);
    }

    /**
     * 本地没命中 → 问后端**全市场**索引 ✓
     *
     * miniqt 的报价页搜索是「当前列表过滤」，但用户经常想搜别的市场
     * （比如期货页里搜 `00700`）—— 这里在本地 0 行时补一条「其他市场」列表，
     * 点一下就能开着盘页 ✓
     */
    private _maybeGlobalSearch(text: string): void {
        const query = String(text || '').trim();
        if (this.globalTimer !== undefined) {
            window.clearTimeout(this.globalTimer);
        }
        this.lastQuery = query;
        if (query.length < 2) {
            this.setGlobalResults([]);
            return;
        }
        this.globalTimer = window.setTimeout(() => {
            if (this.lastQuery !== query) return;
            this.options.onGlobalSearch?.(query);
        }, 260);
    }

    /** 后端 `symbol_search` 结果 → 「其他市场」列表（最多 8 条 ✓） */
    setGlobalResults(items: Array<Record<string, unknown>>): void {
        const host = this.globalHost;
        if (!host) return;
        const text = String(this.filter.text || '').trim().toLowerCase();
        const rows = (items || []).filter((item) => {
            const key = String(item.symbol || '');
            // 本地已有的不重复列（本地过滤时已经能看到 ✓）
            if (this.rowsByKey.has(key)) return false;
            const name = String(item.name || '').toLowerCase();
            return !text || key.toLowerCase().includes(text)
                || name.includes(text);
        }).slice(0, 8);
        host.textContent = '';
        if (!rows.length) {
            host.style.display = 'none';
            return;
        }
        const head = document.createElement('div');
        head.className = 'desk-quote-global-head';
        head.textContent = '其他市场（点一下打开看盘）';
        host.appendChild(head);
        for (const item of rows) {
            const row = document.createElement('button');
            row.className = 'desk-quote-global-row';
            const symbol = String(item.symbol || '');
            const name = String(item.name || '');
            row.innerHTML = `<span class="sym">${symbol}</span>`
                + (name ? `<span class="nm">${name}</span>` : '')
                + `<span class="mk">${String(item.exchange || item.market || '')}`
                + ` ${String(item.type_label || item.type || '')}</span>`;
            row.title = `打开 ${symbol} ${name} 的看盘窗口`;
            row.addEventListener('click', () => {
                this.setGlobalResults([]);
                this.options.onOpenSymbol?.(symbol, name);
            });
            host.appendChild(row);
        }
        host.style.display = '';
    }

    private _scheduleVisible(): void {
        if (this.view === 'heatmap') return;
        if (this.visibleTimer !== undefined) return;
        this.visibleTimer = window.setTimeout(() => {
            this.visibleTimer = undefined;
            const keys: string[] = [];
            this.grid.element.querySelectorAll<HTMLElement>('.pylc-dg-row').forEach((node) => {
                const key = node.getAttribute('data-key');
                if (key) keys.push(key);
            });
            // ★ **空列表也要上报**：虚拟列表临时为空（滚到底 / 切市场）时
            //   不上报的话，后端会一直以为那批股票还在可见范围里
            //   → 富途订阅只增不减（用户实测 ✗）
            this.options.onVisibleChange?.(keys);
        }, 60);
    }

    private _updateCount(shown: number): void {
        // 本地已经有结果 → 收起「其他市场」（它只在 0 行时有意义 ✓）
        if (shown > 0 && this.globalHost) this.globalHost.style.display = 'none';
        this.count.textContent = shown ? `${shown} 行` : '暂无数据';
        const gridCount = this.grid.element.querySelector('.pylc-dg-count');
        if (gridCount) gridCount.textContent = shown ? `${shown} 行` : '';
    }

    show(): void {
        this.element.style.display = '';
        if (this.view === 'heatmap') this._emitHeatmap(true);
    }

    hide(): void {
        this.element.style.display = 'none';
        if (this.view === 'heatmap') this._emitHeatmap(false);
    }
}
