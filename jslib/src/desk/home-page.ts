/**
 * HomePage — minibt desk 的初始首页（方案 B：专业工作台）。
 *
 * 设计原则：
 *   - 首页只做「账户 / 市场 / 自选 / 信号 / 最近打开」的聚合，不复制报价表；
 *   - 行情报价按需打开（顶栏「＋ 新建」或首页按钮），不在启动时拉全市场；
 *   - 期货优先（天勤更稳定）；只有股票时自动切到股票数据；
 *   - 最近打开 / 收藏 / 自定义分组存在 localStorage，不依赖后端。
 */
import { themeMode, themeTokens, type DeskTheme } from './theme';
import { WatchGroupManager, type WatchGroupRow } from './watch-groups';

export interface HomeMarkets {
    futures: boolean;
    stocks: boolean;
    /** 加密货币（币安，只读；老后端不返回 → 视为未连接 ✓） */
    crypto?: boolean;
    /** 加密细节：`{ok, mode, error, updated}`（状态卡显示「实时(WS)」✓） */
    crypto_detail?: Record<string, unknown>;
    /** 国内期货柜台（CTP；与天勤同通道，**默认天勤优先** ✓） */
    ctp?: boolean;
    /** 全球市场（Yahoo；免费只读，**延迟 15~30 分钟** ✓） */
    global?: boolean;
    /** 股票柜台交易（XTP；只做交易，行情仍用富途 ✓） */
    xtp?: boolean;
    offline: boolean;
    no_service?: boolean;
}

export interface HomeRow {
    symbol: string;
    name?: string;
    last?: number | null;
    chg?: number | null;
    chg_pct?: number | null;
    volume?: number | null;
    open?: number | null;
    high?: number | null;
    low?: number | null;
    decimals?: number | null;
    spark?: number[] | null;
    quote_time?: string;
}

export interface HomeSignal {
    tone: 'blue' | 'amber' | 'violet' | 'red';
    badge: string;
    symbol: string;
    name?: string;
    text: string;
    meta?: string;
    time?: string;
}

export interface HomeEvent {
    time: string;
    text: string;
    /** ★ 前值（用户要求：行格式「时间 事件 前值」✓） */
    previous?: string;
    forecast?: string;
    actual?: string;
    importance?: number;
    tail?: string;
    tone?: 'amber' | 'blue';
}

export interface HomeAccountChoice {
    /** 统一账户 key：`kq` / `futu` / `real` ✓ */
    key?: string;
    kind: 'futures' | 'stocks' | 'crypto';
    label: string;
    available: boolean;
}

export interface HomeAccount {
    /** 当前账户 key（`kq` / `futu` / `real`）✓ */
    key?: string;
    kind?: string;
    label?: string;
    labels?: string[];
    index?: number;
    choices?: HomeAccountChoice[];
    values?: Record<string, number | null | undefined>;
    empty?: boolean;
}

export interface HomeGlobalGroup {
    name: string;
    /** 英文分组名（desk 支持中英切换 ✓） */
    name_en?: string;
    items?: HomeRow[];
    /** true = **实时**（Swissquote BBO）；不传 = 延迟（Yahoo）✓ */
    live?: boolean;
}

/** 首页「全球市场」（Yahoo：全球指数 / 外汇 / 商品 / 美债 / 加密）✓ */
export interface HomeGlobal {
    available?: boolean;
    groups?: HomeGlobalGroup[];
    source?: string;
    /** ⚠ Yahoo 是**延迟**数据（15~30 分钟）→ 面板上必须标出来 ✓ */
    delayed?: boolean;
    delay_note?: string;
    note?: string;
    note_en?: string;
    updated?: number;
    error?: string;
}

export interface HomePayload {
    markets?: HomeMarkets;
    indices?: HomeRow[];
    watchlist?: HomeRow[];
    rows?: HomeRow[];
    signals?: HomeSignal[];
    events?: HomeEvent[];
    account?: HomeAccount;
    /** 全球市场面板（后端 `global_payload()`）✓ */
    global?: HomeGlobal;
    empty?: boolean;
}

interface HomeGroup {
    id: string;
    label: string;
    kind: 'recent' | 'favorites' | 'all' | 'filter' | 'custom' | 'main';
    /** `kind='main'` 时对应的交易所（`CFFEX` / `SHFE` …） */
    exchange?: string;
    symbols?: string[];
    prefixes?: string[];
}

interface RecentItem {
    symbol: string;
    name?: string;
    kind: 'chart' | 'local' | 'replay';
    /**
     * ★ **来源**（用户 2026-11-22 要求：加入"最近打开"时就区分来源 ——
     *   本地图表来的 → 用本地图表打开；实时图表来的 → 用实时图表打开）
     *
     * 老记录没有这个字段（那时只能靠名字猜）→ 换存储键后重新累积 ✓
     */
    source?: 'local' | 'chart';
    at?: number;
}

/** 「最近打开」的存储键（v2：带 `source`；旧键的数据缺来源 → 不再复用 ✓） */
const RECENT_KEY_V1 = 'minibt.desk.home.recent';

export interface HomePageOptions {
    theme: DeskTheme;
    markets: HomeMarkets;
    onCommand: (cmd: string, payload?: Record<string, unknown>) => void;
    onOpenQuote: () => void;
    onOpenLocal: (name?: string) => void;
    onOpenChart: (symbol: string, name?: string) => void;
    /** 是否为后端识别的本地数据集名（可选；用于修复带点号文件名 ✓） */
    isLocalName?: (name: string) => boolean;
    onNew: () => void;
    /** 点「主力行情」某交易所 → 让后端取该交易所的主力合约 ✓ */
    onMainRows?: (exchange: string) => void;
    /** 左键选中自选行 / 切周期 → 让后端取该合约的 K 线（带周期 ✓）
     *  `local=true` = 本地数据集（只读本地 CSV，**不订阅在线行情** ✓） */
    onPreviewBars?: (symbol: string, cycle: number, local?: boolean) => void;
    /** 左下角「数据源」点一下 → 打开对应登录框（离线也能接入服务 ✓） */
    onLogin?: (kind: 'futures' | 'stocks' | 'crypto' | 'ctp' | 'xtp') => void;
    onToast: (level: string, text: string) => void;
    /** 设置 → 个性化：首页默认自选分组（recent / all / favorites） */
    defaultGroup?: string;
    /** Home 左侧三个真正的工作区页面 ✓ */
    onOpenWorkspace?: () => void;
    onOpenReplayLab?: () => void;
    onOpenAlerts?: () => void;
    /** PI 独立界面（对话 + 编辑代码）✓ */
    onOpenPi?: () => void;
    /** 「指标和策略」（仿 TradingView 指标库 ✓） */
    onOpenTv?: () => void;
    /** 资讯中心（首页事件日历右上角按钮 ✓） */
    onOpenInfo?: () => void;
    /** 首页「布局」面板双击某条布局 → 打开对应的本地 / 实时图表布局 ✓ */
    onOpenLayout?: (local: boolean, row: HomeLayoutRow) => void;
}

/** 首页「布局」面板的一行（后端 `_layout_view` 的口径 ✓） */
export interface HomeLayoutRow {
    key?: string;
    name?: string;
    favorite?: boolean;
    scope?: string;
    cols?: number;
    rows?: number;
    cycle?: number;
    count?: number;
    shape?: string;
    desc?: string;
    cells?: Array<{ symbol?: string }>;
}

import { showMenuBelow } from './menu';
import {
    createGroup as storeCreateGroup, customGroups,
    deleteGroup as storeDeleteGroup,
    favorites as storeFavorites, isLocalFavorite, pinnedSymbols,
    removeFromGroup, repairWatchLocalNames, saveGroupSymbols,
    scanWatchLocalNames, renameGroup as storeRenameGroup,
    toggleFavorite as storeToggleFavorite,
    toggleLocalFavorite, watchSourceOf, WATCH_EVENT,
} from './watch-store';
import { KeyedList } from './keyed-list';
import {
    scheduleFrame, setClass, setHtmlIfChanged, setText,
} from './schedule-frame';
import { homeT } from './i18n/home-dict';
import { getAppLanguage } from './app-language';
import { uiConfirm, uiPrompt } from './ui-dialogs';

// ★ 首页词典已拆到懒加载包 `desk-aux-en.js`（与 workspace 词典合并 ✓）

interface WatchRowCells {
    symCode: HTMLElement | null;
    symName: HTMLElement | null;
    last: HTMLElement | null;
    bidPrice: HTMLElement | null;
    bidVolume: HTMLElement | null;
    askPrice: HTMLElement | null;
    askVolume: HTMLElement | null;
    chg: HTMLElement | null;
    pct: HTMLElement | null;
    volume: HTMLElement | null;
    priceTick: HTMLElement | null;
    spark: HTMLElement | null;
    fav: HTMLButtonElement | null;
    del: HTMLButtonElement | null;
}

let HOME_PAGE_SEQ = 0;

//: 迷你图可选周期（和行情报价右键「周期」一致 ✓）
const PREVIEW_CYCLES: Array<{ cycle: number; label: string }> = [
    { cycle: 60, label: '1分' },
    { cycle: 300, label: '5分' },
    { cycle: 900, label: '15分' },
    { cycle: 1800, label: '30分' },
    { cycle: 3600, label: '1时' },
    { cycle: 86400, label: '1天' },
];

//: 「主力行情」快速入口（4 个交易所 ✓）
const MAIN_EXCHANGES: Array<{ exchange: string; label: string }> = [
    { exchange: 'CFFEX', label: '中金所' },
    { exchange: 'SHFE', label: '上期所' },
    { exchange: 'DCE', label: '大商所' },
    { exchange: 'CZCE', label: '郑商所' },
];

//: 「分组管理」图标（列表 + 齿轮，和布局管理的风格一致 ✓）
const GROUP_MANAGE_ICON = '<svg viewBox="0 0 24 24" fill="none"'
    + ' stroke="currentColor" stroke-width="1.8" stroke-linecap="round">'
    + '<path d="M4 7h10M18 7h2M4 12h4M12 12h8M4 17h12M20 17h0"/>'
    + '<circle cx="16" cy="7" r="1.8"/><circle cx="10" cy="12" r="1.8"/>'
    + '<circle cx="18" cy="17" r="1.8"/></svg>';

const RECENT_KEY = 'minibt.desk.home.recent.v2';
const FAVORITES_KEY = 'minibt.desk.home.favorites';
const GROUPS_KEY = 'minibt.desk.home.groups';
const LAYOUT_TAB_KEY = 'minibt.desk.home.layoutTab';
const MAX_RECENT = 8;

function esc(value: unknown): string {
    return String(value ?? '').replace(/[&<>"']/g, (ch) => ({
        '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    }[ch] || ch));
}

function num(value: unknown): number | null {
    const parsed = Number(value);
    return value === null || value === undefined || value === ''
        || !Number.isFinite(parsed) ? null : parsed;
}

function decimalsOf(row: HomeRow): number {
    const value = Number(row.decimals);
    return Number.isFinite(value) ? Math.max(0, Math.min(6, value)) : 2;
}

function money(value: unknown, digits = 2): string {
    const parsed = num(value);
    if (parsed === null) return '--';
    return parsed.toLocaleString(
        getAppLanguage() === 'en' ? 'en-US' : 'zh-CN', {
            minimumFractionDigits: digits,
            maximumFractionDigits: digits,
        });
}

function compact(value: unknown): string {
    const parsed = num(value);
    if (parsed === null) return '--';
    const abs = Math.abs(parsed);
    const en = getAppLanguage() === 'en';
    if (abs >= 1e8) {
        return en ? `${(parsed / 1e8).toFixed(2)}B` : `${(parsed / 1e8).toFixed(2)}亿`;
    }
    if (abs >= 1e4) {
        return en ? `${(parsed / 1e4).toFixed(2)}K` : `${(parsed / 1e4).toFixed(2)}万`;
    }
    return String(Math.round(parsed));
}

function pct(value: unknown): string {
    const parsed = num(value);
    if (parsed === null) return '--';
    return `${parsed >= 0 ? '+' : ''}${parsed.toFixed(2)}%`;
}

function signClass(value: unknown): string {
    const parsed = num(value);
    if (parsed === null || parsed === 0) return 'muted';
    return parsed > 0 ? 'up' : 'down';
}

/** 行情列的价格（按合约 decimals，缺数据 `--` ✓） */
function cellPrice(row: HomeRow, key: string): string {
    const value = num((row as unknown as Record<string, unknown>)[key]);
    return value === null ? '--' : money(value, decimalsOf(row));
}

/** 行情列的数量（买一量 / 卖一量，整数 ✓） */
function cellQty(row: HomeRow, key: string): string {
    const value = num((row as unknown as Record<string, unknown>)[key]);
    return value === null ? '--' : String(Math.round(value));
}

function price(row: HomeRow): string {
    return money(row.last, decimalsOf(row));
}

function codeOf(symbol: string): string {
    const text = String(symbol || '');
    const bare = text.includes('.') ? text.split('.').pop() || text : text;
    return bare.toUpperCase();
}

function sparkPath(values: number[] | null | undefined, width = 150,
                   height = 24): string {
    const list = (values || []).map(Number).filter(Number.isFinite);
    if (list.length < 2) return '';
    const min = Math.min(...list);
    const max = Math.max(...list);
    const span = max - min || 1;
    const pad = 2;
    return list.map((value, index) => {
        const x = pad + index * (width - pad * 2) / (list.length - 1);
        const y = height - pad - (value - min) / span * (height - pad * 2);
        return `${index ? 'L' : 'M'}${x.toFixed(1)} ${y.toFixed(1)}`;
    }).join(' ');
}

function sparkSvg(values: number[] | null | undefined, color: string,
                  width = 150, height = 24): string {
    const path = sparkPath(values, width, height);
    if (!path) return '<svg class="desk-home-spark" viewBox="0 0 150 24"></svg>';
    return `<svg class="desk-home-spark" viewBox="0 0 ${width} ${height}" preserveAspectRatio="none" aria-hidden="true">
        <path d="${path}" fill="none" stroke="${color}" stroke-width="1.5"
              stroke-linecap="round" stroke-linejoin="round"
              vector-effect="non-scaling-stroke"/></svg>`;
}

export interface PreviewBar {
    time?: number;
    open?: number;
    high?: number;
    low?: number;
    close?: number;
}

/** 迷你 **K 线**（首页下方那张图；用户要求把折线换成蜡烛 ✓） */
function candleSvg(bars: PreviewBar[] | null | undefined,
                   width = 600, height = 130): string {
    const list = (bars || []).filter((bar) => Number.isFinite(Number(bar.close)));
    if (list.length < 2) {
        return `<svg class="desk-home-preview-chart-svg" viewBox="0 0 ${width} ${height}"></svg>`;
    }
    const highs = list.map((bar) => Number(bar.high ?? bar.close));
    const lows = list.map((bar) => Number(bar.low ?? bar.close));
    const max = Math.max(...highs);
    const min = Math.min(...lows);
    const span = max - min || Math.abs(max) * 0.001 || 1;
    const pad = 6;
    const inner = height - pad * 2;
    const step = width / list.length;
    const body = Math.max(1.2, step * 0.62);
    const y = (value: number) => pad + (max - value) / span * inner;
    const parts: string[] = [];
    list.forEach((bar, index) => {
        const open = Number(bar.open ?? bar.close);
        const close = Number(bar.close);
        const high = Number(bar.high ?? Math.max(open, close));
        const low = Number(bar.low ?? Math.min(open, close));
        const up = close >= open;
        const color = up ? 'var(--desk-up)' : 'var(--desk-down)';
        const cx = step * index + step / 2;
        parts.push(`<line x1="${cx.toFixed(1)}" y1="${y(high).toFixed(1)}"
            x2="${cx.toFixed(1)}" y2="${y(low).toFixed(1)}"
            stroke="${color}" stroke-width="1"/>`);
        const top = Math.min(y(open), y(close));
        const bh = Math.max(1, Math.abs(y(open) - y(close)));
        parts.push(`<rect x="${(cx - body / 2).toFixed(1)}"
            y="${top.toFixed(1)}" width="${body.toFixed(1)}"
            height="${bh.toFixed(1)}" fill="${color}"/>`);
    });
    return `<svg class="desk-home-preview-chart-svg"
        viewBox="0 0 ${width} ${height}" preserveAspectRatio="none"
        aria-hidden="true">${parts.join('')}</svg>`;
}

function areaSvg(values: number[] | null | undefined, color: string): string {
    const list = (values || []).map(Number).filter(Number.isFinite);
    if (list.length < 2) {
        return '<svg class="desk-home-account-chart" viewBox="0 0 280 62"></svg>';
    }
    const width = 280;
    const height = 62;
    const min = Math.min(...list);
    const max = Math.max(...list);
    const span = max - min || 1;
    const pad = 4;
    const pts = list.map((value, index) => {
        const x = pad + index * (width - pad * 2) / (list.length - 1);
        const y = height - pad - (value - min) / span * (height - pad * 2);
        return { x, y };
    });
    let line = `M${pts[0].x.toFixed(1)} ${pts[0].y.toFixed(1)}`;
    for (let index = 1; index < pts.length; index += 1) {
        const previous = pts[index - 1];
        const point = pts[index];
        const mid = (previous.x + point.x) / 2;
        line += ` C${mid.toFixed(1)} ${previous.y.toFixed(1)},`
            + `${mid.toFixed(1)} ${point.y.toFixed(1)},`
            + `${point.x.toFixed(1)} ${point.y.toFixed(1)}`;
    }
    const area = `${line} L${pts[pts.length - 1].x.toFixed(1)} ${height}`
        + ` L${pts[0].x.toFixed(1)} ${height} Z`;
    return `<svg class="desk-home-account-chart" viewBox="0 0 ${width} ${height}" preserveAspectRatio="none" aria-hidden="true">
        <defs><linearGradient id="desk-home-acct-grad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stop-color="${color}" stop-opacity=".28"/>
            <stop offset="1" stop-color="${color}" stop-opacity="0"/>
        </linearGradient></defs>
        <path d="${area}" fill="url(#desk-home-acct-grad)" stroke="none"/>
        <path d="${line}" fill="none" stroke="${color}" stroke-width="1.8"
              stroke-linecap="round" stroke-linejoin="round"
              vector-effect="non-scaling-stroke"/>
        <circle cx="${pts[pts.length - 1].x.toFixed(1)}" cy="${pts[pts.length - 1].y.toFixed(1)}"
                r="3" fill="${color}" stroke="var(--desk-panel)" stroke-width="2"/>
    </svg>`;
}

function readJson<T>(key: string, fallback: T): T {
    try {
        const text = window.localStorage.getItem(key);
        return text ? JSON.parse(text) as T : fallback;
    } catch {
        return fallback;
    }
}

function writeJson(key: string, value: unknown): void {
    try {
        window.localStorage.setItem(key, JSON.stringify(value));
    } catch {
        /* 隐私模式忽略 */
    }
}

export class HomePage {
    public readonly element: HTMLDivElement;

    private readonly options: HomePageOptions;
    private markets: HomeMarkets;
    private theme: DeskTheme;
    private rowMap = new Map<string, HomeRow>();
    private indexRows: HomeRow[] = [];
    /** 全球市场面板（Yahoo；延迟 15~30 分钟 ✓） */
    private globalData: HomeGlobal = {};
    private watchRows: HomeRow[] = [];
    /** P0-3：自选表按 key 更新（建一次骨架，不每拍 innerHTML 重建）✓ */
    private readonly frameKey: string;
    private watchRowsList: KeyedList<HomeRow> | null = null;
    private watchListGroupKey = '';
    private watchCells = new WeakMap<HTMLElement, WatchRowCells>();
    private signals: HomeSignal[] = [];
    private events: HomeEvent[] = [];
    private account: HomeAccount | null = null;
    private equity: number[] = [];
    private activeGroup = 'all';
    /** 中间自选表筛选：全部 / 仅在线 / 仅本地 ✓ */
    private watchFilter: 'all' | 'online' | 'local' = 'all';
    private recent: RecentItem[] = [];
    private favorites: string[] = [];
    private groups: HomeGroup[] = [];
    private customGroups: HomeGroup[] = [];
    /** 「布局」面板：本地图表 / 实时图表两份已保存布局（后端 `{type:'layouts'}` ✓） */
    private layoutRows: {
        local: HomeLayoutRow[]; realtime: HomeLayoutRow[];
    } = { local: [], realtime: [] };
    /** 「布局」面板当前页签：本地图表 / 实时图表 ✓ */
    private layoutTab: 'local' | 'realtime' = 'local';

    constructor(options: HomePageOptions) {
        this.frameKey = `home-${++HOME_PAGE_SEQ}`;
        this.options = options;
        this.markets = options.markets;
        this.theme = options.theme;
        // ★ 旧键（v1，没有 `source`）→ 直接清掉：那时只能按名字猜来源，
        //   猜错就一直错（用户 2026-11-22 ✗）；新列表会随打开自动重建 ✓
        try {
            window.localStorage.removeItem(RECENT_KEY_V1);
        } catch {
            /* ignore */
        }
        const recent = readJson<RecentItem[]>(RECENT_KEY, []);
        const favorites = readJson<string[]>(FAVORITES_KEY, []);
        const groups = readJson<HomeGroup[]>(GROUPS_KEY, []);
        this.recent = (Array.isArray(recent) ? recent : [])
            .filter((item) => item && item.symbol && item.source)
            .slice(0, MAX_RECENT);
        this.favorites = Array.isArray(favorites) ? favorites : [];
        this.customGroups = Array.isArray(groups) ? groups : [];
        this.groups = this._buildGroups();
        const preferred = String(options.defaultGroup || '');
        this.activeGroup = this.groups.some((group) => group.id === preferred)
            ? preferred : (this.recent.length ? 'recent' : 'all');
        try {
            // 记住上次的 K 线开关（默认开 ✓）
            this.klineOn = window.localStorage.getItem(
                'minibt.desk.home.kline') !== '0';
            const filter = window.localStorage.getItem(
                'minibt.desk.home.watchFilter') || 'all';
            this.watchFilter = filter === 'online' || filter === 'local'
                ? filter : 'all';
            this.layoutTab = window.localStorage.getItem(LAYOUT_TAB_KEY)
                === 'realtime' ? 'realtime' : 'local';
        } catch {
            this.klineOn = true;
        }

        this.element = document.createElement('div');
        this.element.className = `desk-home theme-${this.theme}`;
        this.element.innerHTML = this._template();
        this._bind();
        // ★ 双击自选行 = 打开合约标的（左键只是气泡 ✓）
        this.element.addEventListener('dblclick', (event) => {
            const target = event.target as HTMLElement;
            const row = target.closest<HTMLElement>('[data-watch-row]');
            if (row) {
                this._openSymbol(row.dataset.openSymbol || '',
                                 row.dataset.openName || '');
                return;
            }
            // ★ 「布局」面板：双击某条布局 → 打开对应的本地 / 实时图表布局 ✓
            const layout = target.closest<HTMLElement>('[data-layout-row]');
            if (layout) {
                this._openLayoutRow(layout.dataset.layoutKey || '');
            }
        });
        // ★ 首页禁用浏览器默认右键菜单（用户要求 ✓）
        this.element.addEventListener('contextmenu', (event) => {
            event.preventDefault();
        });
        // ★ 行情报价改了收藏 / 分组 → 这里重画（同一份 localStorage ✓）
        window.addEventListener(WATCH_EVENT, () => {
            this.refreshWatch();
            // ★ 管理页开着时一起刷新（删除 / 新建后两边同步 ✓）
            this.groupManager?.refresh();
        });
        this.render();
    }

    // ------------------------------------------------------------- lifecycle
    /** 设置变化：切到新的默认自选分组（下一帧生效 ✓） */
    setDefaultGroup(group: string): void {
        const wanted = String(group || '');
        if (!this.groups.some((item) => item.id === wanted)) return;
        this.activeGroup = wanted;
        this.render();
    }

    show(): void { this.element.style.display = 'block'; }

    hide(): void { this.element.style.display = 'none'; }

    applyTheme(theme: DeskTheme): void {
        this.theme = theme;
        const mode = themeMode(theme);
        this.element.classList.toggle('theme-light', mode === 'light');
        this.element.classList.toggle('theme-dark', mode !== 'light');
        this.renderAccount();
    }

    setMarkets(markets: HomeMarkets): void {
        this.markets = { ...this.markets, ...markets };
        this.renderSidebar();
    }

    setPayload(payload: HomePayload): void {
        if (payload.markets) this.setMarkets(payload.markets);
        if (payload.indices) this.indexRows = payload.indices;
        if (payload.watchlist) this.watchRows = payload.watchlist;
        if (payload.global) this.globalData = payload.global;
        this._mergeRows([
            ...(payload.indices || []),
            ...(payload.watchlist || []),
            ...(payload.rows || []),
            ...this._globalRows(),
        ]);
        if (payload.signals) this.signals = payload.signals;
        if (payload.events) this.events = payload.events;
        if (payload.account) this.setAccount(payload.account);
        this.render();
    }

    setUpdate(payload: HomePayload): void {
        if (payload.indices) this.indexRows = payload.indices;
        if (payload.watchlist) this.watchRows = payload.watchlist;
        if (payload.global) this.globalData = payload.global;
        // ★ 指数 / 自选也要进 rowMap：下方迷你图读的是 rowMap（否则不更新 ✗）
        this._mergeRows([
            ...(payload.indices || []),
            ...(payload.watchlist || []),
            ...(payload.rows || []),
            ...this._globalRows(),
        ]);
        let signalsChanged = false;
        if (payload.signals) {
            // ★ 信号没变就不重绘 `renderSignals()`：它里面连着事件日历，
            //   每 2 秒重绘一次会把用户滚动到下面的日历顶回顶部 ✗
            //   （用户 2026-11-24 实测）
            signalsChanged = JSON.stringify(payload.signals)
                !== JSON.stringify(this.signals);
            this.signals = payload.signals;
        }
        if (payload.account) this.setAccount(payload.account);
        if (signalsChanged) this.renderSignals();
        // P0-3：同帧多条 home_update 合并成一次 DOM 写 ✓
        scheduleFrame(this.frameKey, () => {
            this.renderIndices();
            this.renderGlobal();
            this.renderWatch();
            this.renderAccount();
            this.renderSidebar();
            this.renderPreview();
            this.renderQuickStats();
        });
    }

    setAccount(account: HomeAccount): void {
        // ★ 账户摘要补丁（每秒 / 切账户时都会来）**不带 `choices`**：
        //   以前直接整体替换 → 首页「切账户」下拉框变空、点开没有选项 ✗
        //   （用户 2026-11-05：在交易账户页切过账户后，首页就切不了了）
        const merged: HomeAccount = {
            ...(this.account || {}),
            ...(account || {}),
        } as HomeAccount;
        if (!(account as { choices?: unknown })?.choices) {
            merged.choices = this.account?.choices;
        }
        if (!(account as { key?: unknown })?.key) {
            const oldKey = (this.account as unknown as { key?: string })?.key;
            if (oldKey) (merged as unknown as { key?: string }).key = oldKey;
        }
        this.account = merged;
        const balance = num(account.values?.balance);
        if (balance !== null) {
            const history = this.equity;
            if (!history.length || history[history.length - 1] !== balance) {
                history.push(balance);
                if (history.length > 80) history.shift();
            }
        }
        this.renderAccount();
        this.renderSidebar();
    }

    /**
     * 「最近打开」该用哪种页面打开 ✓（用户 2026-11-22）
     *
     * * `local`（本地 CSV）/ `replay`（本地数据回放）→ **本地图表**；
     * * `chart`（实时看盘）→ **实时图表**；
     * * 老记录没有 `kind` → 按合约名兜底：实时的名字一定带交易所前缀
     *   （`SHFE.ad2612` / `KQ.m@SHFE.rb` / `000001.SZ`），本地 CSV 是裸名字
     *   （`l2609_60` / `test`）→ 没有 `.` 也没有 `@` 就当本地 ✓
     */
    /**
     * 是不是**实时合约代码**（`SHFE.rb2601` / `KQ.m@SHFE.rb` / `000001.SZ` ✓）
     *
     * ⚠ 这不是"猜来源"，而是**合法性检查**：实时图表只能打开带交易所前缀的
     * 合约代码；本地 CSV 是裸名字（`test` / `l2609_60`）。用它兜底可以把
     * 历史上被记错来源（`source='chart'` 的本地数据）的条目自动纠正 ✓
     */
    private _isContractCode(symbol: string): boolean {
        const text = String(symbol || '').trim();
        if (!text) return false;
        // 天勤主力：`KQ.m@SHFE.rb`；普通：`SHFE.rb2601` / `000001.SZ`
        return /^KQ\./.test(text) || /^[A-Za-z]{2,8}\.[^\s]+$/.test(text);
    }

    private _recentTarget(item: { symbol?: string; kind?: string;
                                 source?: string }): string {
        const symbol = String(item?.symbol || '');
        const source = String(item?.source || '');
        if (source === 'local') return 'local';
        // 不是合法的实时合约代码 → 只能是本地数据（CSV）✓
        if (symbol && !this._isContractCode(symbol)) return 'local';
        if (source === 'chart') return 'chart';
        // 兜底（同一会话里手动塞进来的老对象）：按 kind 映射 ✓
        const kind = String(item?.kind || '');
        return (kind === 'local' || kind === 'replay') ? 'local' : 'chart';
    }

    /**
     * 首页通用「打开某个名字」✓
     *
     * * 不是合约代码（本地 CSV / 通达信：`pp2609_60`、`test`）→ **本地图表**；
     * * 合约代码（`SHFE.rb2601` / `KQ.m@SHFE.rb`）→ **实时图表**。
     */
    private _openSymbol(symbol: string, name = ''): void {
        const text = String(symbol || '');
        if (!text) return;
        // ★ 最近打开里记录过来源 → 走 `_openRecent`（本地 → 本地图表；实时 → 实时图表，
        //   顺手纠正历史上记错的来源 ✓）
        const known = this.recent.find((row) => row.symbol === text);
        if (known) {
            this._openRecent({ ...known, name: known.name || name });
            return;
        }
        if (this._isLocalRow(text)) {
            this.options.onOpenLocal(text);
            return;
        }
        this.options.onOpenChart(text, name);
    }

    /**
     * 是否本地数据行（本地 CSV / 回放，或来源标记为 local 的最近打开）✓
     *
     * 这些行只用于打开本地图表，不参与在线行情订阅与 K 线 / 迷你图请求。
     */
    private _isLocalRow(symbol: string): boolean {
        const text = String(symbol || '').trim();
        if (!text) return false;
        if (this.options.isLocalName?.(text)) return true;
        if (watchSourceOf(text) === 'local') return true;
        return this.recent.some((item) => item.symbol === text
            && this._recentTarget(item) === 'local');
    }

    /** 打开「最近打开」里的一条（本地 → 本地图表；其它 → 实时图表 ✓） */
    private _openRecent(item: { symbol?: string; kind?: string;
                               source?: string; name?: string }): void {
        const symbol = String(item?.symbol || '');
        if (!symbol) return;
        const target = this._recentTarget(item);
        // ★ 记错来源的历史条目（本地 CSV 被记成 `chart`）→ 顺手纠正 ✓
        const stored = this.recent.find((row) => row.symbol === symbol);
        if (stored && (stored.source || '') !== target) {
            stored.source = target as 'local' | 'chart';
            writeJson(RECENT_KEY, this.recent);
        }
        if (target === 'local') {
            this.options.onOpenLocal(symbol);
            return;
        }
        this.options.onOpenChart(symbol, String(item?.name || ''));
    }

    /**
     * 记一条「最近打开」——**写入时就带上来源** ✓（用户 2026-11-22）
     *
     * * `kind='local'`（本地图表）或 `'replay'`（本地数据回放）→ 来源 `local`；
     * * `kind='chart'`（实时看盘）→ 来源 `chart`；
     *
     * 之后双击 / 单击只用 `source` 决定用哪种页面打开，**不再靠名字猜** ✓
     */
    recordRecent(symbol: string, name = '',
                 kind: 'chart' | 'local' | 'replay' = 'chart'): void {
        if (!symbol) return;
        const source: 'local' | 'chart' =
            (kind === 'local' || kind === 'replay') ? 'local' : 'chart';
        this.recent = [
            { symbol, name, kind, source, at: Date.now() },
            ...this.recent.filter((item) => item.symbol !== symbol
                || (item.source || '') !== source),
        ].slice(0, MAX_RECENT);
        writeJson(RECENT_KEY, this.recent);
        this.renderGroups();
        this.renderWatch();
    }

    // --------------------------------------------------------------- template
    private _template(): string {
        return `
<div class="desk-home-shell">
    <aside class="desk-home-side">
        <div class="desk-home-side-label">工作区</div>
        <nav class="desk-home-nav">
            <button class="desk-home-nav-item on" data-nav="home">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><rect x="3" y="3" width="7" height="7" rx="1.2"/><rect x="14" y="3" width="7" height="7" rx="1.2"/><rect x="3" y="14" width="7" height="7" rx="1.2"/><rect x="14" y="14" width="7" height="7" rx="1.2"/></svg>
                首页
            </button>
            <button class="desk-home-nav-item" data-nav="watch">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M4 5h16M4 12h16M4 19h10"/><circle cx="19" cy="19" r="2.2"/></svg>
                自选行情 <span class="tail" data-count="watch">0</span>
            </button>
            <button class="desk-home-nav-item" data-nav="quote">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><rect x="3" y="4" width="18" height="16" rx="1.6"/><path d="M3 9h18M9 9v11M15 9v11"/></svg>
                行情报价
            </button>
            <button class="desk-home-nav-item" data-nav="workspace">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M4 19V5M4 19h16"/><path d="m7 15 3-4 3 2 4-6"/></svg>
                图表工作台
            </button>
            <button class="desk-home-nav-item" data-nav="replay">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M4 4v16"/><path d="m4 4 7 4-7 4"/><path d="m11 4 7 4-7 4"/></svg>
                回放实验室
            </button>
            <button class="desk-home-nav-item" data-nav="tv">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M4 19V5M4 19h16"/><path d="M7 15l3-4 3 2"/><circle cx="16.5" cy="8.5" r="2"/></svg>
                指标和策略
            </button>
            <button class="desk-home-nav-item" data-nav="alerts">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M18 15V10a6 6 0 1 0-12 0v5l-1.6 2.4h15.2L18 15z"/><path d="M10 19a2 2 0 0 0 4 0"/></svg>
                预警中心
            </button>
            <button class="desk-home-nav-item" data-nav="pi">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M21 11.5a8.4 8.4 0 0 1-9 8.4 9.4 9.4 0 0 1-3.4-.6L3 21l1.7-5.1A8.3 8.3 0 0 1 3.6 11.5 8.4 8.4 0 0 1 12 3.1a8.4 8.4 0 0 1 9 8.4z"/></svg>
                PI 助手
            </button>
        </nav>
        <div class="desk-home-side-gap"></div>
        <div class="desk-home-side-label"><span>自选分组</span>
            <span class="desk-home-side-actions">
                <button class="desk-home-side-manage" data-group-manage
                    title="分组管理（重命名 / 删除 / 新建）">${
    GROUP_MANAGE_ICON}</button>
                <button class="desk-home-side-add" data-group-add
                    title="新建分组">＋</button>
                <button class="desk-home-side-add" data-group-repair
                    title="整理自选数据：把本地 CSV 名移到本地收藏">⌫</button>
            </span>
        </div>
        <div class="desk-home-groups" data-groups></div>
        <div class="desk-home-side-gap"></div>
        <div class="desk-home-side-label">主力行情</div>
        <div class="desk-home-main-list" data-main-list></div>
        <div class="desk-home-side-bottom">
            <button class="desk-home-new-page" data-act="new"><span>＋</span> 新建页面</button>
            <div class="desk-home-source">
                <div class="desk-home-source-title">数据源 <span data-source-count>0</span></div>
                <div data-sources></div>
            </div>
            <div class="desk-home-side-account" data-side-account></div>
        </div>
    </aside>

    <main class="desk-home-center">
        <header class="desk-home-head">
            <div>
                <div class="desk-home-breadcrumb">首页 <b>/ 今日概览</b></div>
                <h2>市场全景</h2>
                <div class="desk-home-date" data-date>--</div>
            </div>
            <div class="desk-home-head-actions">
                <button class="desk-btn desk-btn-ghost" data-act="refresh">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M20 12a8 8 0 1 1-2.3-5.6"/><path d="M20 4v5h-5"/></svg>
                    刷新
                </button>
                <button class="desk-btn desk-btn-primary" data-act="quote"><span class="plus">＋</span> 打开行情报价</button>
            </div>
        </header>
        <div class="desk-home-indices" data-indices></div>
        <section class="desk-home-card desk-home-global" data-global></section>
        <section class="desk-home-card desk-home-watch">
            <div class="desk-home-card-head">
                <div><div class="desk-home-card-title" data-watch-title>自选行情</div><div class="desk-home-card-sub" data-watch-sub>--</div></div>
                <div class="desk-home-card-actions">
                    <span class="desk-home-chip" data-watch-chip>全部</span>
                    <span class="desk-home-watch-filter">
                        <button class="desk-home-filter-btn on" data-watch-filter="all">全部</button>
                        <button class="desk-home-filter-btn" data-watch-filter="online">在线</button>
                        <button class="desk-home-filter-btn" data-watch-filter="local">本地</button>
                    </span>
                    <button class="desk-btn desk-btn-ghost desk-btn-sm" data-act="manage">管理</button>
                </div>
            </div>
            <div class="desk-home-table" data-watch-table></div>
        </section>
        <div class="desk-home-bottom">
            <section class="desk-home-card desk-home-preview" data-preview></section>
            <section class="desk-home-card desk-home-layouts" data-layouts></section>
        </div>
    </main>

    <aside class="desk-home-right">
        <section class="desk-home-card desk-home-account" data-account></section>
        <section class="desk-home-card desk-home-signals" data-signals></section>
        <section class="desk-home-card desk-home-quick">
            <div class="desk-home-quick-title">快捷入口</div>
            <div class="desk-home-quick-grid">
                <button class="desk-home-quick-item primary" data-act="quote"><span class="row"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><rect x="3" y="3" width="7" height="7" rx="1.2"/><rect x="14" y="3" width="7" height="7" rx="1.2"/><rect x="3" y="14" width="7" height="7" rx="1.2"/><rect x="14" y="14" width="7" height="7" rx="1.2"/></svg>行情报价</span><span class="sub">全市场</span></button>
                <button class="desk-home-quick-item" data-act="local"><span class="row"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M12 3 3 8l9 5 9-5-9-5Z"/><path d="m3 12 9 5 9-5"/><path d="m3 16 9 5 9-5"/></svg>本地图表</span><span class="sub">CSV</span></button>
                <button class="desk-home-quick-item" data-act="workspace"><span class="row"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M4 19V5M4 19h16"/><path d="m7 15 3-4 3 2 4-6"/></svg>新建看盘</span><span class="sub">K 线 / 指标</span></button>
                <button class="desk-home-quick-item" data-act="replay"><span class="row"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M4 4v16"/><path d="m4 4 7 4-7 4"/><path d="m11 4 7 4-7 4"/></svg>回放今日</span><span class="sub">30% 起</span></button>
            </div>
            <div class="desk-home-quick-stats" data-quick-stats></div>
            <div class="desk-home-temp" data-temp></div>
            <div class="desk-home-quick-note"><span class="dot"></span><span data-market-note>等待行情连接…</span></div>
        </section>
    </aside>
</div>`;
    }

    private _bind(): void {
        this.element.addEventListener('click', (event) => {
            const target = event.target as HTMLElement;
            const action = target.closest<HTMLElement>('[data-act]');
            if (action) {
                const name = action.dataset.act || '';
                if (name === 'preview-cycle') {
                    showMenuBelow(action, PREVIEW_CYCLES.map((item) => ({
                        label: `${item.label}${item.cycle === this.previewCycle
                            ? '  ✓' : ''}`,
                        run: () => {
                            this.previewCycle = item.cycle;
                            this.previewRetryLeft = 8;
                            this.renderPreview();
                            const row = this._previewRow();
                            if (row) this._requestBars(row, true);
                        },
                    })));
                    return;
                }
                if (name === 'kline-toggle') {
                    this.klineOn = !this.klineOn;
                    try {
                        window.localStorage.setItem(
                            'minibt.desk.home.kline',
                            this.klineOn ? '1' : '0');
                    } catch {
                        /* ignore */
                    }
                    if (this.klineOn) {
                        // 打开 K 线 → 强制重新请求（可能上次是空数据 ✓）
                        this.previewRetryLeft = 8;
                        this._requestBars(undefined, true);
                    }
                    this.renderPreview();
                    return;
                }
                if (name === 'quote') this.options.onOpenQuote();
                else if (name === 'local') this.options.onOpenLocal();
                else if (name === 'new') this.options.onNew();
                else if (name === 'refresh') {
                    this.options.onCommand('home_refresh', {});
                } else if (name === 'manage') {
                    // ★ 中间自选表格右上角「管理」→ 同样打开**分组管理**页
                    //   （以前是"编辑当前分组的合约"，用户 2026-11-21 要求统一 ✓）
                    this.openGroupManager();
                } else if (name === 'group-manage') this.openGroupManager();
                else if (name === 'workspace') this._openFirstChart();
                else if (name === 'replay') this.options.onOpenLocal();
                return;
            }
            const layoutTab = target.closest<HTMLElement>('[data-layout-tab]');
            if (layoutTab) {
                this.setLayoutTab(layoutTab.dataset.layoutTab === 'realtime'
                    ? 'realtime' : 'local');
                return;
            }
            const repairButton = target.closest<HTMLElement>('[data-group-repair]');
            if (repairButton) {
                this._repairWatchLocalNames();
                return;
            }
            const filterButton = target.closest<HTMLElement>('[data-watch-filter]');
            if (filterButton) {
                const value = filterButton.dataset.watchFilter || 'all';
                this.watchFilter = value === 'online' || value === 'local'
                    ? value : 'all';
                try {
                    window.localStorage.setItem(
                        'minibt.desk.home.watchFilter', this.watchFilter);
                } catch {
                    /* ignore */
                }
                this.renderWatch();
                return;
            }
            const loginRow = target.closest<HTMLElement>('[data-login]');
            if (loginRow) {
                const kind = (loginRow.dataset.login === 'stocks'
                    || loginRow.dataset.login === 'crypto'
                    || loginRow.dataset.login === 'ctp'
                    || loginRow.dataset.login === 'xtp')
                    ? loginRow.dataset.login as
                        'stocks' | 'crypto' | 'ctp' | 'xtp'
                    : 'futures';
                if (this.options.onLogin) this.options.onLogin(kind);
                else this.options.onToast('info', '登录入口未就绪');
                return;
            }
            const accountButton = target.closest<HTMLElement>(
                '[data-home-account]');
            if (accountButton) {
                // ★ 统一账户：快期模拟 / 富途模拟 / TqAccount（没登录的置灰 ✓）
                const choices = this.account?.choices || [];
                const active = this._activeKey();
                showMenuBelow(accountButton, choices.map((choice) => ({
                    label: `${choice.label}`
                        + `${choice.key === active ? '  ✓' : ''}`
                        + `${choice.available === false ? '（未登录）' : ''}`,
                    disabled: choice.available === false,
                    run: () => {
                        // ★ 先钉住用户的选择：每秒的 `home_account` 补丁如果
                        //   还带旧 key，账户卡会被顶回去 → 看着就像「切不了实盘」
                        //   （用户实测 2026-11-18 ✗）
                        this.pendingKey = String(choice.key || '');
                        this.pendingAt = Date.now();
                        this.renderAccount();
                        this.options.onCommand('home_account_kind',
                                               { key: choice.key });
                    },
                })));
                return;
            }
            const nav = target.closest<HTMLElement>('[data-nav]');
            if (nav) {
                const name = nav.dataset.nav || '';
                if (name === 'watch') {
                    this.activeGroup = 'all';
                    this.renderGroups();
                    this.renderWatch();
                    this.element.querySelector('.desk-home-watch')
                        ?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
                } else if (name === 'quote') this.options.onOpenQuote();
                else if (name === 'workspace') {
                    if (this.options.onOpenWorkspace) {
                        this.options.onOpenWorkspace();
                    } else this._openFirstChart();
                } else if (name === 'replay') {
                    if (this.options.onOpenReplayLab) {
                        this.options.onOpenReplayLab();
                    } else this.options.onOpenLocal();
                } else if (name === 'tv') {
                    if (this.options.onOpenTv) {
                        this.options.onOpenTv();
                    } else this.options.onToast('info', '指标和策略页不可用');
                } else if (name === 'alerts') {
                    if (this.options.onOpenAlerts) {
                        this.options.onOpenAlerts();
                    } else this.options.onToast('info', '价格预警在图表工具栏里设置');
                } else if (name === 'pi') {
                    // ★ PI 独立界面：对话 + 编辑代码（不用先开图表 ✓）
                    if (this.options.onOpenPi) this.options.onOpenPi();
                    else this.options.onToast('info', 'PI 助手暂不可用');
                }
                return;
            }
            const mainItem = target.closest<HTMLElement>('[data-main-exchange]');
            if (mainItem) {
                const exchange = mainItem.dataset.mainExchange || 'CFFEX';
                this.activeGroup = `main:${exchange}`;
                this.previewSymbol = '';
                this.renderGroups();
                this.renderMainList();
                this.renderWatch();
                this.renderPreview();
                if (!(this.mainRows[exchange] || []).length) {
                    this.options.onMainRows?.(exchange);     // 后端去取 ✓
                }
                return;
            }
            const group = target.closest<HTMLElement>('[data-group]');
            if (group) {
                this.activeGroup = group.dataset.group || 'all';
                this.previewSymbol = '';
                this.renderGroups();
                this.renderMainList();
                this.renderWatch();
                this.renderPreview();
                return;
            }
            if (target.closest('[data-group-add]')) {
                this._createGroup();
                return;
            }
            if (target.closest('[data-group-manage]')) {
                this.openGroupManager();
                return;
            }
            if (target.closest('[data-open-info]')) {
                // ★ 打开资讯中心（已经开着就切过去 ✓）
                this.options.onOpenInfo?.();
                return;
            }
            if (target.closest('[data-calendar-refresh]')) {
                // ★ 用户要求：只有「点刷新」才重新抓日历（其它时候用缓存 ✓）
                this.options.onCommand('home_calendar', { refresh: true });
                this.options.onToast('info', '正在刷新事件日历…');
                return;
            }
            const remove = target.closest<HTMLElement>('[data-watch-remove]');
            if (remove) {
                event.stopPropagation();
                const symbol = remove.dataset.watchRemove || '';
                if (symbol) this._removeFromCurrentGroup(symbol);
                return;
            }
            const fav = target.closest<HTMLElement>('[data-fav]');
            if (fav) {
                event.stopPropagation();
                const symbol = fav.dataset.fav || '';
                if (symbol) this._toggleFavorite(symbol);
                return;
            }
            const open = target.closest<HTMLElement>('[data-open-symbol]');
            if (open) {
                const symbol = open.dataset.openSymbol || '';
                const group = open.dataset.openGroup || 'chart';
                if (group === 'local') {
                    this.options.onOpenLocal(symbol);
                    return;
                }
                // ★ 自选行：左键 → **下面那张迷你图**显示该合约（用户要求 ✓）
                //   双击才是打开合约标的（见下面的 dblclick ✓）
                if (open.dataset.watchRow) {
                    this.previewSymbol = symbol;
                    // ★ 不要 `renderWatch()`：整表重建会让**双击失效**
                    //   （第一下就把节点换掉了 → 浏览器不再派发 dblclick ✗）
                    for (const node of Array.from(this.element
                        .querySelectorAll<HTMLElement>('[data-watch-row]'))) {
                        node.classList.toggle(
                            'on', node === open);
                    }
                    this.previewRetryLeft = 8;              // 新合约 → 允许重试 ✓
                    this.renderPreview();                   // 只重画下面那张图 ✓
                    this._requestBars(undefined, true);     // K 线 / 折线都要数据 ✓
                    return;
                }
                this._openSymbol(symbol, open.dataset.openName || '');
                return;
            }
            const openIndex = target.closest<HTMLElement>('[data-index-symbol]');
            if (openIndex) {
                this.options.onOpenChart(
                    openIndex.dataset.indexSymbol || '',
                    openIndex.dataset.indexName || '');
            }
        });
    }

    // ------------------------------------------------------------------ groups
    private _buildGroups(): HomeGroup[] {
        // ★ 系统分组只剩三个（用户 2026-11-21：黑色系 / 有色金属 / 股指期货 /
        //   能源化工 彻底删除）；**用户新建的分组排在最前面** ✓
        const defaults: HomeGroup[] = [
            { id: 'recent', label: '最近打开', kind: 'recent' },
            { id: 'favorites', label: '收藏', kind: 'favorites' },
            { id: 'all', label: '自选', kind: 'all' },
        ];
        const mains: HomeGroup[] = MAIN_EXCHANGES.map((item) => ({
            id: `main:${item.exchange}`,
            label: `主力 · ${item.label}`,
            kind: 'main' as const,
            exchange: item.exchange,
        }));
        const custom = (this.customGroups || []).map((item) => ({
            ...item,
            kind: 'custom' as const,
            symbols: Array.isArray(item.symbols) ? item.symbols : [],
        }));
        // ★ 用户新建的分组**优先排在前面**（侧栏 / 管理页同一顺序 ✓）
        return (custom as HomeGroup[]).concat(defaults).concat(mains);
    }

    private _currentGroup(): HomeGroup {
        return this.groups.find((item) => item.id === this.activeGroup)
            || this.groups[0];
    }

    private _groupRows(group: HomeGroup): HomeRow[] {
        if (group.kind === 'recent') {
            return this.recent.map((item) => this._rowOf(item.symbol, item.name));
        }
        if (group.kind === 'favorites') {
            return this.favorites.map((symbol) => this._rowOf(symbol));
        }
        if (group.kind === 'all') {
            // ★ 自选**只放用户自己加的**（右键「加入自选」→ pins.all ✓）
            //   后端默认清单不再塞进来（用户要求：除收藏 / 最近打开外都由用户添加 ✓）
            return pinnedSymbols('all').map((symbol) => this._rowOf(symbol));
        }
        if (group.kind === 'main') {
            return (this.mainRows[group.exchange || ''] || [])
                .map((row) => this._rowOf(String(row.symbol),
                                          String(row.name || '')));
        }
        if (group.kind === 'filter') {
            // ★ 黑色系 / 有色金属 / … 同样只放用户主动加进来的合约 ✓
            return pinnedSymbols(group.id).map((symbol) => this._rowOf(symbol));
        }
        return (group.symbols || []).map((symbol) => this._rowOf(symbol));
    }

    private _rowOf(symbol: string, name = ''): HomeRow {
        return this.rowMap.get(symbol) || { symbol, name: name || symbol };
    }

    /** 「分组管理」页面（点侧栏 ⚙ 打开 ✓） */
    private groupManager: WatchGroupManager | null = null;

    private _groupRowsForManager(): WatchGroupRow[] {
        const hints: Record<string, string> = {
            recent: '自动记录最近打开的图表',
            favorites: '行情表 ★ 收藏的合约',
            all: '右键「加入自选」的合约',
            filter: '按代码前缀 / 手动加入自动归类',
            main: '各交易所主力合约（自动）',
        };
        return this.groups.map((group) => ({
            id: group.id,
            label: group.label,
            kind: group.kind,
            count: this._groupRows(group).length,
            // ★ 只有自建分组可重命名 / 删除（最近打开 / 收藏 / 自选 / 分类 / 主力
            //   都是系统分组 ✓ 用户要求）
            system: group.kind !== 'custom',
            hint: group.kind === 'custom'
                ? '自建分组' : (hints[group.kind] || ''),
        }));
    }

    openGroupManager(): void {
        if (!this.groupManager) {
            this.groupManager = new WatchGroupManager({
                rows: () => this._groupRowsForManager(),
                onRename: (id, label) => {
                    const ok = storeRenameGroup(id, label);
                    if (ok) {
                        this.refreshWatch();          // 首页侧栏同步 ✓
                        this.options.onToast('success', `已重命名为「${label}」`);
                    }
                    return ok;
                },
                onDelete: (id) => {
                    const label = (this.customGroups || [])
                        .find((item) => item.id === id)?.label || '分组';
                    storeDeleteGroup(id);
                    if (this.activeGroup === id) this.activeGroup = 'all';
                    this.refreshWatch();              // 首页侧栏同步 ✓
                    this.options.onToast('info', `已删除分组「${label}」`);
                },
                onCreate: () => this._createGroup(),
                onOpen: (id) => {
                    this.activeGroup = id;
                    this.previewSymbol = '';
                    this.renderGroups();
                    this.renderWatch();
                    this.renderPreview();
                },
                onEdit: (id) => this._editGroupSymbols(id),
                onToast: (level, text) => this.options.onToast(level, text),
            });
        }
        this.groupManager.setTheme(themeMode(this.theme));
        this.groupManager.open();
    }

    /** 主题切换 → 管理页也跟着变 ✓ */
    setTheme(theme: DeskTheme): void {
        this.theme = theme;
        this.groupManager?.setTheme(themeMode(theme));
    }

    private async _createGroup(): Promise<void> {
        const label = await uiPrompt('新建分组名称', {
            value: getAppLanguage() === 'en' ? 'My Group' : '我的分组',
        });
        if (!label || !label.trim()) return;
        const text = await uiPrompt(
            '输入分组里的合约代码（逗号分隔，可留空稍后添加）',
            { value: this.watchRows.slice(0, 5).map((row) => row.symbol).join(', ') });
        if (text === null) return;
        const symbols = text.split(/[,，\s]+/).map((item) => item.trim())
            .filter(Boolean);
        const group = storeCreateGroup(label.trim(), symbols);
        if (!group) return;
        this.customGroups = customGroups();
        this.groups = this._buildGroups();
        this.activeGroup = group.id;
        // 只把在线合约代码发给后端订阅；本地 CSV 名跳过 ✓
        const online = symbols.filter((item) => this._isContractCode(item));
        if (online.length) this.options.onCommand('home_symbols', { symbols: online });
        this.renderGroups();
        this.renderWatch();
    }

    /** 自建分组：编辑标的（逗号分隔）✓ */
    private async _editGroupSymbols(id: string): Promise<void> {
        const group = this.groups.find((item) => item.id === id);
        if (!group) return;
        if (group.kind !== 'custom') {
            this.options.onToast('info', '内置分组不能编辑；请用「＋」新建自定义分组');
            return;
        }
        const text = await uiPrompt(
            `编辑「${group.label}」的合约代码（逗号分隔）`,
            { value: (group.symbols || []).join(', ') });
        if (text === null) return;
        saveGroupSymbols(id, text.split(/[,，\s]+/).map((item) => item.trim())
            .filter(Boolean));
        this.refreshWatch();
        const symbols = (this.groups.find((item) => item.id === id)?.symbols)
            || [];
        const online = symbols.filter((item) => this._isContractCode(item));
        if (online.length) {
            this.options.onCommand('home_symbols', { symbols: online });
        }
        this.renderWatch();
    }

    /** 从**当前分组**删除一个标的（最近打开 / 收藏 / 自选 / 自建分组 ✓） */
    private _removeFromCurrentGroup(symbol: string): void {
        const group = this._currentGroup();
        if (group.kind === 'main') return;         // 主力分组不可改 ✓
        if (group.kind === 'recent') {
            this.recent = this.recent.filter(
                (item) => item.symbol !== symbol);
            writeJson(RECENT_KEY, this.recent);
            this.renderGroups();
            this.renderWatch();
            if (this.previewSymbol === symbol) this.previewSymbol = '';
            this.options.onToast('info', `已从「最近打开」移除 ${codeOf(symbol)}`);
            return;
        }
        const ok = removeFromGroup(group.id, symbol);
        if (this.previewSymbol === symbol) this.previewSymbol = '';
        this.refreshWatch();
        this.renderWatch();
        this.renderPreview();
        this.options.onToast(ok ? 'info' : 'warning',
            ok ? `已从「${group.label}」删除 ${codeOf(symbol)}`
                : '这个标的本来就不在这个分组里');
    }

    private _toggleFavorite(symbol: string): void {
        if (!symbol) return;
        // 本地 CSV 行走本地收藏，不污染在线 favorites ✓
        if (this._isLocalRow(symbol)) {
            toggleLocalFavorite(symbol);
            this.renderGroups();
            this.renderWatch();
            return;
        }
        storeToggleFavorite(symbol);
        this.favorites = storeFavorites();
        this.renderGroups();
        this.renderWatch();
    }

    /** 整理历史自选：本地 CSV 名从在线收藏 / 分组移到本地收藏 ✓ */
    private async _repairWatchLocalNames(): Promise<void> {
        const isLocal = (symbol: string) => this._isLocalRow(symbol);
        const scan = scanWatchLocalNames(isLocal);
        if (!scan.total) {
            this.options.onToast('info', '自选数据已干净：没有本地 CSV 名混在在线分组里');
            return;
        }
        const more = scan.names.length > 5
            ? (getAppLanguage() === 'en'
                ? ` and ${scan.names.length} more`
                : ` 等 ${scan.names.length} 个`)
            : '';
        const preview = scan.names.slice(0, 5).join(
            getAppLanguage() === 'en' ? ', ' : '、') + more;
        const message = homeT(
            '发现 {count} 处本地数据名混在在线收藏 / 分组里：{preview} 移动它们到「本地收藏」并从在线分组移除？（不会删除本地文件）',
            { count: scan.total, preview });
        const ok = await uiConfirm(message, { danger: true });
        if (!ok) return;
        const moved = repairWatchLocalNames(isLocal);
        this.refreshWatch();
        this.options.onToast('success',
            homeT('已整理 {count} 处本地数据到「本地收藏」', { count: moved }));
    }

    /** 外部（行情报价 ★ / 右键「加入自选」）改了数据 → 重新读一遍 ✓ */
    refreshWatch(): void {
        this.favorites = storeFavorites();
        this.customGroups = customGroups();
        this.groups = this._buildGroups();
        this.renderGroups();
        this.renderWatch();
        this.groupManager?.refresh();       // 管理页（若开着）同步 ✓
    }

    // ----------------------------------------------------------------- render
    private _mergeRows(rows: HomeRow[]): void {
        for (const row of rows || []) {
            if (!row || !row.symbol) continue;
            const old = this.rowMap.get(row.symbol) || {} as HomeRow;
            this.rowMap.set(row.symbol, { ...old, ...row });
        }
    }

    render(): void {
        this.renderSidebar();
        this.renderIndices();
        this.renderGlobal();
        this.renderGroups();
        this.renderMainList();
        this.renderWatch();
        this.renderAccount();
        this.renderSignals();
        this.renderLayouts();
        this.renderPreview();
        this.renderQuickStats();
        const date = new Date();
        const pad2 = (value: number): string => (
            value < 10 ? `0${value}` : String(value));
        const dayText = `${date.getFullYear()}-${pad2(date.getMonth() + 1)}-${pad2(date.getDate())}`;
        const clock = `${pad2(date.getHours())}:${pad2(date.getMinutes())}:${pad2(date.getSeconds())}`;
        const en = getAppLanguage() === 'en';
        const weekdayZh = ['日', '一', '二', '三', '四', '五', '六'][date.getDay()];
        const weekdayEn = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'][date.getDay()];
        const text = en
            ? `${dayText} ${weekdayEn} · ${clock} · Delay 0.5s`
            : `${dayText} 周${weekdayZh} · ${clock} · 延迟 0.5s`;
        const node = this.element.querySelector('[data-date]');
        if (node) node.textContent = text;
    }

    /** 语言切换后立即重绘首页（`homeT` 预翻译的侧栏 / 提示 / 日期随语言即时切换）✓ */
    refreshForLanguage(): void {
        this.render();
    }

    private renderSidebar(): void {
        const markets = this.markets;
        const cryptoDetail = (markets.crypto_detail || {}) as
            Record<string, unknown>;
        const cryptoMode = String(cryptoDetail.mode || 'rest').toUpperCase();
        const venues = Array.isArray(cryptoDetail.venues)
            ? (cryptoDetail.venues as string[]).join('/') : '币安';
        const en = getAppLanguage() === 'en';
        const venuesShown = en
            ? venues.split('/').map((name) => ({
                '币安': 'Binance', '欧易 OKX': 'OKX', 'Bybit': 'Bybit',
            } as Record<string, string>)[name] || name).join('/')
            : venues;
        const sources = [
            { key: 'futures', label: '期货', value: 'TqSdk',
              on: !!markets.futures, hint: '天勤账号' },
            { key: 'stocks', label: '股票', value: 'Futu',
              on: !!markets.stocks, hint: '富途 OpenD 网关' },
            { key: 'crypto', label: '加密', value: `${venues} · ${cryptoMode}`,
              on: !!markets.crypto, hint: '公开行情（只读）' },
            { key: 'ctp', label: '柜台', value: 'CTP',
              on: !!markets.ctp, hint: '期货公司 / SimNow（只读行情）' },
            { key: 'xtp', label: '股票柜台', value: 'XTP',
              on: !!markets.xtp, hint: '中泰 XTP（只做交易，行情用富途）' },
            // ★ 全球市场（Yahoo）：免费只读，**无需登录** → 不可点 ✓
            { key: 'global', label: '全球', value: 'Yahoo · 延迟',
              on: !!markets.global, hint: 'Yahoo 免费只读（延迟 15~30 分钟）' },
        ];
        const stocksNoTrade = !!markets.stocks && !markets.stocks_trade;
        const sourceHint = (item: { key: string; on: boolean }) => {
            if (!item.on) return '未连接';
            if (item.key === 'stocks' && stocksNoTrade) {
                return '已连接 · 账户未登录';
            }
            return '已连接';
        };
        const active = sources.filter((item) => item.on).length;
        const count = this.element.querySelector('[data-source-count]');
        if (count) count.textContent = String(active);
        const sourceHost = this.element.querySelector('[data-sources]');
        if (sourceHost) {
            // ★ 两行都**可点**：未连接 → 登录；已连接 → 重新登录 / 换网关 ✓
            sourceHost.innerHTML = sources.map((item) => {
                const label = homeT(item.label);
                const hint = homeT(item.hint);
                const state = item.on ? homeT(sourceHint(item))
                    : homeT('未连接 · 点此登录');
                const title = item.on
                    ? homeT('{label}{hint} · 点击可重新登录',
                        { label, hint: homeT(sourceHint(item)) })
                    : homeT('点击登录{label}（{hint}）', { label, hint });
                // 全球（Yahoo）无需登录 → 不做 data-login（点了不会有动作 ✓）
                const tag = item.key === 'global' ? 'div' : 'button';
                const loginAttr = item.key === 'global'
                    ? '' : ` data-login="${item.key}"`;
                return `
                <${tag} class="desk-home-source-row"${loginAttr}
                        title="${title}">
                    <i style="background:${item.on ? 'var(--desk-down)' : 'var(--desk-muted)'}"></i>
                    <b>${label}</b><span>${item.value}</span>
                    <em>${state}</em>
                </${tag}>`;
            }).join('');
        }
        const watchCount = this.element.querySelector('[data-count="watch"]');
        if (watchCount) watchCount.textContent = String(this.watchRows.length);
        const note = this.element.querySelector('[data-market-note]');
        if (note) {
            const names = [
                markets.futures ? '期货' : '',
                markets.ctp ? '柜台' : '',
                markets.stocks ? '股票' : '',
                markets.xtp ? '股票柜台' : '',
                markets.crypto ? '加密' : '',
                markets.global ? '全球' : '',
            ].filter(Boolean);
            if (!names.length) note.textContent = homeT('未连接行情源 · 离线模式');
            else if (names.length === 1) {
                note.textContent = markets.futures
                    ? homeT(markets.ctp
                        ? '期货已连接 · 天勤优先（CTP 备用）'
                        : '期货已连接 · 天勤模拟账户')
                    : (markets.ctp ? homeT('柜台已连接 · CTP 行情（只读）')
                        : (markets.stocks
                            ? homeT(stocksNoTrade
                                ? '股票已连接 · 富途行情（账户未登录）'
                                : '股票已连接 · 富途行情')
                            : homeT('加密已连接 · {venues} {mode}（只读）',
                                { venues: venuesShown, mode: cryptoMode })));
            } else {
                note.textContent = homeT('{sources}已连接 · 多行情源并行', {
                    sources: names.map((name) => homeT(name)).join(' + '),
                });
            }
        }
        const accountHost = this.element.querySelector('[data-side-account]');
        if (accountHost) {
            const values = this.account?.values || {};
            const label = this.account?.label
                || this.account?.labels?.[this.account?.index || 0]
                || (this.account?.kind === 'stock' ? '股票账户' : '天勤模拟账户');
            const balanceValue = num(values.balance) || 0;
            const profitPct = num(values.position_profit) !== null && balanceValue
                ? (Number(values.position_profit) / balanceValue * 100) : null;
            accountHost.innerHTML = `
                <div><div class="k">${esc(label)}</div>
                    <div class="v">${this.account ? `¥${money(values.balance, 2)}` : '--'}</div></div>
                <div class="pct ${signClass(profitPct)}">${profitPct === null ? '--' : pct(profitPct)}</div>`;
        }
    }

    /** 渲染「主力行情」4 个交易所入口（点击 → 中间表格显示该所主力 ✓） */
    private renderMainList(): void {
        const host = this.element.querySelector('[data-main-list]');
        if (!host) return;
        host.innerHTML = MAIN_EXCHANGES.map((item) => {
            const on = this.activeGroup === `main:${item.exchange}`;
            return `<button class="desk-home-main-item${on ? ' on' : ''}"
                data-main-exchange="${item.exchange}"
                title="显示${item.label}的主力合约">${item.label}</button>`;
        }).join('');
    }

    private renderGroups(): void {
        const host = this.element.querySelector('[data-groups]');
        if (!host) return;
        // ★ 主力分类不进「自选分组」列表（用户要求：只留下面的「主力行情」✓）
        host.innerHTML = this.groups.filter((group) => group.kind !== 'main')
            .map((group) => {
            let count = '';
            if (group.kind === 'recent') count = String(this.recent.length);
            else if (group.kind === 'favorites') count = String(this.favorites.length);
            else if (group.kind === 'custom') count = String((group.symbols || []).length);
            return `<button class="desk-home-group${group.id === this.activeGroup ? ' on' : ''}"
                data-group="${esc(group.id)}">
                <span class="dot"></span>${group.kind === 'custom'
        ? `<span data-i18n-skip="1">${esc(group.label)}</span>`
        : esc(group.label)}
                ${count ? `<em>${count}</em>` : ''}
            </button>`;
            }).join('');
    }

    private renderIndices(): void {
        const host = this.element.querySelector('[data-indices]');
        if (!host) return;
        const rows = this.indexRows.length ? this.indexRows : this.watchRows.slice(0, 4);
        host.innerHTML = rows.slice(0, 4).map((row) => {
            const color = num(row.chg_pct) !== null && Number(row.chg_pct) >= 0
                ? 'var(--desk-up)' : 'var(--desk-down)';
            return `<button class="desk-home-index" data-index-symbol="${esc(row.symbol)}"
                data-index-name="${esc(row.name || '')}">
                <div class="desk-home-index-text">
                    <div class="top"><span>${esc(row.name || row.symbol)}</span>
                        <em>${esc(codeOf(row.symbol))}</em></div>
                    <div class="val">${price(row)}</div>
                    <div class="pct ${signClass(row.chg_pct)}">${pct(row.chg_pct)}</div>
                </div>
                <div class="desk-home-index-spark">${sparkSvg(row.spark, color, 96, 44)}</div>
            </button>`;
        }).join('') || '<div class="desk-home-empty">暂无行情数据</div>';
    }

    /** 延迟徽标的悬浮说明（`source · 延迟行情（PT30M）—— 不是实时数据` ✓） */
    private _delayTitle(row: HomeRow): string {
        const delay = String((row as unknown as { delay?: string }).delay || '');
        const source = String((row as unknown as { source?: string }).source || '');
        const prefix = source ? source + ' · ' : '';
        if (getAppLanguage() === 'en') {
            return prefix + `delayed quote (${delay}) — not real-time data`;
        }
        return prefix + `延迟行情（${delay}）—— 不是实时数据`;
    }

    /** 全球面板里所有行情行（要并进 rowMap ✓） */
    private _globalRows(): HomeRow[] {
        const out: HomeRow[] = [];
        for (const group of (this.globalData.groups || [])) {
            for (const row of (group.items || [])) out.push(row);
        }
        return out;
    }

    /**
     * 首页「全球市场」卡片（Yahoo）✓
     *
     * 覆盖全球指数 / 波动率 / 美债收益率 / 外汇 / 商品 / 加密；
     * ⚠ Yahoo 是**延迟**数据（15~30 分钟）→ 标题下面必须标「延迟」✗ 不要写实时。
     */
    private renderGlobal(): void {
        const host = this.element.querySelector('[data-global]');
        if (!host) return;
        const data = (this.globalData || {}) as HomeGlobal;
        const en = getAppLanguage() === 'en';
        const title = en ? 'Global markets' : '全球市场';
        const groups = (data.groups || []).filter(
            (group) => (group.items || []).length > 0);
        if (!data.available || !groups.length) {
            const note = en
                ? String(data.note_en || 'Global markets (Yahoo) unavailable (offline / disabled)')
                : String(data.note || '全球行情未启用（Yahoo 免费源；离线或已关闭）');
            host.innerHTML = `<div class="desk-home-card-head">
                <div class="desk-home-card-title">${title}</div>
                <span class="desk-home-chip">Yahoo</span></div>
                <div class="desk-home-empty">${esc(note)}</div>`;
            return;
        }
        const delayText = en ? 'Delayed ~15-30 min'
            : String(data.delay_note || '延迟约 15~30 分钟');
        // ★ 面板里混了「实时（Swissquote 外汇/贵金属）+ 延迟（Yahoo 其它）」→
        //   标题按组说明，别把实时组也写成延迟 ✗
        const liveCount = groups.filter((group) => group.live).length;
        const subtitle = liveCount === 0 ? `Yahoo Finance · ${delayText}`
            : (liveCount === groups.length
                ? (en ? 'Swissquote · live' : 'Swissquote · 实时')
                : (en ? 'Swissquote live + Yahoo delayed'
                    : 'Swissquote 实时 + Yahoo 延迟'));
        const body = groups.map((group) => {
            const name = en ? String(group.name_en || group.name)
                : String(group.name || '');
            const rows = (group.items || []).map((row) => {
                const color = num(row.chg_pct) !== null
                    && Number(row.chg_pct) >= 0
                    ? 'var(--desk-up)' : 'var(--desk-down)';
                return `<button class="desk-home-global-row"
                    data-open-symbol="${esc(row.symbol)}"
                    data-open-name="${esc(row.name || '')}"
                    title="${esc(row.name || row.symbol)}">
                    <span class="gname">${esc(row.name || codeOf(row.symbol))}</span>
                    <span class="gval">${price(row)}</span>
                    <span class="gpct ${signClass(row.chg_pct)}">${pct(row.chg_pct)}</span>
                    <span class="gspark">${sparkSvg(row.spark, color, 64, 22)}</span>
                </button>`;
            }).join('');
            const liveTag = group.live
                ? `<i class="desk-home-live-tag" title="${en ? 'Live quotes (Swissquote BBO)' : '实时报价（Swissquote BBO）'}">${en ? 'live' : '实时'}</i>`
                : '';
            return `<div class="desk-home-global-group">
                <div class="desk-home-global-title">${esc(name)}${liveTag}</div>
                <div class="desk-home-global-rows">${rows}</div>
            </div>`;
        }).join('');
        host.innerHTML = `<div class="desk-home-card-head">
            <div><div class="desk-home-card-title">${title}</div>
                <div class="desk-home-card-sub">${esc(subtitle)}</div></div>
            <span class="desk-home-chip">${groups.length}</span></div>
            <div class="desk-home-global-grid">${body}</div>`;
    }

    private _watchRowHtml(row: HomeRow, group: HomeGroup): string {
        const local = this._isLocalRow(row.symbol);
        const fav = local ? isLocalFavorite(row.symbol)
            : this.favorites.includes(row.symbol);
        const color = num(row.chg_pct) !== null && Number(row.chg_pct) >= 0
            ? 'var(--desk-up)' : 'var(--desk-down)';
        const picked = row.symbol === this.previewSymbol;
        const quotes = local
            ? `<div class="desk-home-num"><span class="desk-home-local-tag">本地</span></div>
                    <div class="desk-home-num muted"></div>
                    <div class="desk-home-num muted"></div>
                    <div class="desk-home-num muted"></div>
                    <div class="desk-home-num muted"></div>
                    <div class="desk-home-num muted"></div>
                    <div class="desk-home-pct muted"></div>
                    <div class="desk-home-num"></div>
                    <div class="desk-home-num muted"></div>
                    <div class="desk-home-spark-cell"></div>`
            : `<div class="desk-home-num">${price(row)}</div>
                    <div class="desk-home-num muted">${cellPrice(row, 'bid_price1')}</div>
                    <div class="desk-home-num muted">${cellQty(row, 'bid_volume1')}</div>
                    <div class="desk-home-num muted">${cellPrice(row, 'ask_price1')}</div>
                    <div class="desk-home-num muted">${cellQty(row, 'ask_volume1')}</div>
                    <div class="desk-home-num ${signClass(row.chg)}">${cellPrice(row, 'chg')}</div>
                    <div class="desk-home-pct ${signClass(row.chg_pct)}">${pct(row.chg_pct)}</div>
                    <div class="desk-home-num">${compact(row.volume)}</div>
                    <div class="desk-home-num muted">${cellPrice(row, 'price_tick')}</div>
                    <div class="desk-home-spark-cell">${sparkSvg(row.spark, color)}</div>`;
        return `<div class="desk-home-tr desk-home-row${picked ? ' on' : ''}${local ? ' local' : ''}" data-watch-row="1" data-local-row="${local ? '1' : '0'}" data-open-symbol="${esc(row.symbol)}" data-open-name="${esc(row.name || '')}"${local ? ' title="本地数据（单击预览 / 双击打开本地图表）"' : ''}>
                    <div class="desk-home-sym"><b>${esc(codeOf(row.symbol))}${(row as unknown as { delay?: string }).delay
                        ? `<i class="desk-home-delay-tag" title="${esc(this._delayTitle(row))}">延迟</i>` : ''}</b><span>${esc(row.name || '')}</span>${local ? `<button class="desk-home-local-open" data-open-symbol="${esc(row.symbol)}" data-open-group="local" title="打开本地图表">↗</button>` : ''}</div>
                    ${quotes}
                    <button class="desk-home-fav${fav ? ' on' : ''}" data-fav="${esc(row.symbol)}" title="${local ? (fav ? '取消本地收藏' : '加入本地收藏') : (fav ? '取消收藏' : '收藏合约')}">${fav ? '★' : '☆'}</button>
                    ${group.kind === 'main' ? '' : `<button class="desk-home-del"
                        data-watch-remove="${esc(row.symbol)}"
                        title="从「${esc(group.label)}」中删除这个标的">✕</button>`}
                </div>`;
    }

    private _watchCellsOf(row: HTMLElement): WatchRowCells {
        let cells = this.watchCells.get(row);
        if (cells) return cells;
        const children = row.children;
        const sym = children[0] as HTMLElement | undefined;
        cells = {
            symCode: (sym?.children[0] as HTMLElement | undefined) || null,
            symName: (sym?.children[1] as HTMLElement | undefined) || null,
            last: (children[1] as HTMLElement | undefined) || null,
            bidPrice: (children[2] as HTMLElement | undefined) || null,
            bidVolume: (children[3] as HTMLElement | undefined) || null,
            askPrice: (children[4] as HTMLElement | undefined) || null,
            askVolume: (children[5] as HTMLElement | undefined) || null,
            chg: (children[6] as HTMLElement | undefined) || null,
            pct: (children[7] as HTMLElement | undefined) || null,
            volume: (children[8] as HTMLElement | undefined) || null,
            priceTick: (children[9] as HTMLElement | undefined) || null,
            spark: (children[10] as HTMLElement | undefined) || null,
            fav: (children[11] as HTMLButtonElement | undefined) || null,
            del: (children[12] as HTMLButtonElement | undefined) || null,
        };
        this.watchCells.set(row, cells);
        return cells;
    }

    private _updateWatchRow(row: HTMLElement, data: HomeRow,
                            group: HomeGroup): void {
        const cells = this._watchCellsOf(row);
        const local = this._isLocalRow(data.symbol);
        const fav = local ? isLocalFavorite(data.symbol)
            : this.favorites.includes(data.symbol);
        const color = num(data.chg_pct) !== null && Number(data.chg_pct) >= 0
            ? 'var(--desk-up)' : 'var(--desk-down)';
        const picked = data.symbol === this.previewSymbol;
        row.dataset.openSymbol = data.symbol;
        row.dataset.openName = String(data.name || '');
        row.dataset.localRow = local ? '1' : '0';
        setClass(row, 'on', picked);
        setClass(row, 'local', local);
        // ★ 延迟行：代码后面挂「延迟」徽标（实时行没有）✓
        const delayText = String((data as unknown as { delay?: string }).delay
            || '');
        if (delayText) {
            setHtmlIfChanged(cells.symCode,
                `${esc(codeOf(data.symbol))}<i class="desk-home-delay-tag"`
                + ` title="${esc(this._delayTitle(data))}">延迟</i>`);
        } else {
            setText(cells.symCode, codeOf(data.symbol));
        }
        setText(cells.symName, String(data.name || ''));
        if (local) {
            setHtmlIfChanged(cells.last,
                '<span class="desk-home-local-tag">本地</span>');
            setText(cells.bidPrice, '');
            setText(cells.bidVolume, '');
            setText(cells.askPrice, '');
            setText(cells.askVolume, '');
            setText(cells.chg, '');
            setText(cells.pct, '');
            setText(cells.volume, '');
            setText(cells.priceTick, '');
            setHtmlIfChanged(cells.spark, '');
        } else {
            setText(cells.last, price(data));
            setText(cells.bidPrice, cellPrice(data, 'bid_price1'));
            setText(cells.bidVolume, cellQty(data, 'bid_volume1'));
            setText(cells.askPrice, cellPrice(data, 'ask_price1'));
            setText(cells.askVolume, cellQty(data, 'ask_volume1'));
            setText(cells.chg, cellPrice(data, 'chg'));
            setText(cells.pct, pct(data.chg_pct));
            setText(cells.volume, compact(data.volume));
            setText(cells.priceTick, cellPrice(data, 'price_tick'));
            const chgClass = signClass(data.chg);
            const pctClass = signClass(data.chg_pct);
            if (cells.chg) {
                setClass(cells.chg, 'up', chgClass === 'up');
                setClass(cells.chg, 'down', chgClass === 'down');
                setClass(cells.chg, 'muted', chgClass === 'muted');
            }
            if (cells.pct) {
                setClass(cells.pct, 'up', pctClass === 'up');
                setClass(cells.pct, 'down', pctClass === 'down');
                setClass(cells.pct, 'muted', pctClass === 'muted');
            }
            if (cells.spark) {
                setHtmlIfChanged(cells.spark, sparkSvg(data.spark, color));
            }
        }
        if (cells.fav) {
            cells.fav.dataset.fav = data.symbol;
            setClass(cells.fav, 'on', fav);
            setText(cells.fav, fav ? '★' : '☆');
            const favTitle = local
                ? (fav ? '取消本地收藏' : '加入本地收藏')
                : (fav ? '取消收藏' : '收藏合约');
            const displayFavTitle = homeT(favTitle);
            if (cells.fav.title !== displayFavTitle) cells.fav.title = displayFavTitle;
        }
        if (cells.del) {
            cells.del.dataset.watchRemove = data.symbol;
            const title = `从「${group.label}」中删除这个标的`;
            if (cells.del.title !== title) cells.del.title = title;
        }
    }

    private renderWatch(): void {
        const host = this.element.querySelector<HTMLElement>(
            '[data-watch-table]');
        if (!host) return;
        const group = this._currentGroup();
        const allRows = this._groupRows(group);
        const rows = this.watchFilter === 'online'
            ? allRows.filter((row) => !this._isLocalRow(row.symbol))
            : (this.watchFilter === 'local'
                ? allRows.filter((row) => this._isLocalRow(row.symbol))
                : allRows);
        for (const button of Array.from(this.element.querySelectorAll<HTMLElement>(
            '[data-watch-filter]'))) {
            const value = button.dataset.watchFilter || 'all';
            button.classList.toggle('on', value === this.watchFilter);
        }
        const chip = this.element.querySelector('[data-watch-chip]');
        if (chip) chip.textContent = group.label;
        const title = this.element.querySelector('[data-watch-title]');
        if (title) {
            title.textContent = group.kind === 'main' ? '主力'
                : (group.kind === 'all' ? '自选行情' : group.label);
        }
        // ★ 主力行情（4 个交易所）是**系统自动生成**的 → 右上角「管理」不可用 ✓
        const manage = this.element.querySelector<HTMLButtonElement>(
            '[data-act="manage"]');
        if (manage) {
            const fixed = group.kind === 'main';
            manage.disabled = fixed;
            manage.title = fixed
                ? '主力行情由系统自动生成，不需要管理'
                : '管理自选分组（重命名 / 删除 / 新建）';
        }
        const sub = this.element.querySelector('[data-watch-sub]');
        if (sub) {
            const count = this.watchFilter === 'all'
                ? `${rows.length} 个合约`
                : `${rows.length} / ${allRows.length} 个合约`;
            sub.textContent = `${count} · ${group.label}`
                + (this.markets.futures && this.markets.stocks
                    ? ' · 优先天勤' : '');
        }
        if (!rows.length) {
            const hint = allRows.length && this.watchFilter !== 'all'
                ? (this.watchFilter === 'local'
                    ? '这个分组没有本地数据。'
                    : '这个分组没有在线合约。')
                : (group.kind === 'recent'
                    ? '还没有最近打开的记录；打开一个图表后会出现在这里。'
                    : (group.kind === 'favorites'
                        ? '还没有收藏；点自选行右侧的星标即可收藏。'
                        : (group.kind === 'custom'
                            ? '这个分组还是空的；右键行情报价里的合约 →「加入自选」。'
                            : '还没有合约；在「行情报价」里右键合约 →「加入自选」'
                              + '（选「自选」或某个分组）')));
            this.watchRowsList?.clearHost();
            this.watchRowsList = null;
            this.watchListGroupKey = '';
            host.innerHTML = `<div class="desk-home-empty">${hint}</div>`;
            return;
        }
        const groupKey = `${group.id}|${group.kind}`;
        if (!this.watchRowsList || this.watchListGroupKey !== groupKey
                || !host.querySelector('.desk-home-th')) {
            host.textContent = '';
            const header = document.createElement('div');
            header.innerHTML = `<div class="desk-home-tr desk-home-th">
            <span>合约 / 名称</span><span>最新价</span>
            <span>买一价</span><span>买一量</span>
            <span>卖一价</span><span>卖一量</span>
            <span>涨跌</span><span>涨跌幅</span>
            <span>成交量</span><span>最小变动</span>
            <span>日内走势</span><span></span><span></span></div>`;
            host.appendChild(header.firstElementChild || header);
            this.watchCells = new WeakMap<HTMLElement, WatchRowCells>();
            this.watchRowsList = new KeyedList<HomeRow>(host, {
                key: (row) => String(row.symbol || ''),
                create: (row) => {
                    const wrapper = document.createElement('div');
                    wrapper.innerHTML = this._watchRowHtml(row, group);
                    return (wrapper.firstElementChild as HTMLElement)
                        || wrapper;
                },
                update: (node, row) => this._updateWatchRow(
                    node, row, group),
            });
            this.watchListGroupKey = groupKey;
        }
        // KeyedList 的 host 里还有表头节点（非 keyed）→ 它插到 next 之前会
        // 落在表头后面；这里用“只同步行”的包装：先锁住表头位置 ✓
        this.watchRowsList.sync(rows);
    }

    /** 刚切过的账户 key（等后端补丁确认；5 秒后放弃 ✓） */
    private pendingKey = '';
    private pendingAt = 0;

    /** 账户卡当前该显示的 key（刚切过就先显示用户选的 ✓） */
    private _activeKey(): string {
        const real = String(
            (this.account as unknown as { key?: string })?.key
            || this.account?.kind || '');
        if (!this.pendingKey) return real;
        if (Date.now() - this.pendingAt > 5000) {
            this.pendingKey = '';
            return real;
        }
        if (real === this.pendingKey) {
            this.pendingKey = '';              // 后端已确认 ✓
            return real;
        }
        return this.pendingKey;
    }

    private renderAccount(): void {
        const host = this.element.querySelector('[data-account]');
        if (!host) return;
        const values = this.account?.values || {};
        const activeKey = this._activeKey();
        const choices = this.account?.choices || [];
        const chosen = choices.find((item) => item.key === activeKey);
        const label = (chosen?.label)
            || this.account?.label
            || this.account?.labels?.[this.account?.index || 0]
            || (this.account?.kind === 'stock' ? '股票账户' : '天勤模拟账户');
        const balance = num(values.balance);
        const available = values.available;
        const position = values.position_profit;
        const positionPct = position !== null && position !== undefined
            && balance ? Number(position) / balance * 100 : null;
        const risk = values.risk_ratio;
        const equity = this.equity.length > 1
            ? this.equity : (balance !== null ? [balance, balance] : []);
        host.innerHTML = `
            <div class="desk-home-card-head">
                <div class="desk-home-card-title">账户概览</div>
                <button class="desk-home-chip accent" data-home-account
                    title="切换快期模拟 / 富途模拟">${esc(label)} ▾</button>
            </div>
            <div class="desk-home-account-big">${balance === null ? '--' : `¥ ${money(balance, 2)}`}</div>
            <div class="desk-home-account-delta">
                <span class="desk-home-delta-pill ${signClass(position)}">${position === null || position === undefined ? '--' : `${Number(position) >= 0 ? '+' : ''}${money(position, 2)}`}</span>
                <span class="${signClass(positionPct)}">${positionPct === null ? '' : pct(positionPct)}</span>
                <span class="muted">持仓盈亏</span>
            </div>
            ${areaSvg(equity, themeTokens(this.theme).accent)}
            <div class="desk-home-account-chart-label"><span>权益曲线</span><span>本次运行</span></div>
            <div class="desk-home-kpis">
                <div><span>可用资金</span><b>${money(available, 2)}</b></div>
                <div><span>资金使用率</span><b>${risk === null || risk === undefined ? '--' : `${(Number(risk) * 100).toFixed(1)}%`}</b></div>
                <div><span>账户类型</span><b>${esc(label)}</b></div>
                <div><span>连接</span><b>${this.markets.futures || this.markets.stocks || this.markets.crypto || this.markets.ctp || this.markets.xtp ? '实时' : '离线'}</b></div>
            </div>`;
    }

    private renderSignals(): void {
        const host = this.element.querySelector('[data-signals]');
        if (!host) return;
        // ★ 保留事件日历的滚动位置：信号 / 日历补丁重绘后不能跳回顶部
        //   （用户 2026-11-24：滚到下面隔一会又回到表格前面 ✗）
        const oldList = host.querySelector<HTMLElement>(
            '.desk-home-calendar-list');
        const scrollTop = oldList ? oldList.scrollTop : 0;
        host.innerHTML = `
            <div class="desk-home-card-head">
                <div class="desk-home-card-title">今日信号</div>
                <span class="desk-home-chip accent">${this.signals.length} 个</span>
            </div>
            <div class="desk-home-signal-list">
                ${this.signals.length ? this.signals.slice(0, 3).map((item) => `
                    <div class="desk-home-signal ${esc(item.tone)}">
                        <span class="desk-home-signal-bar"></span>
                        <div class="main"><div class="title"><b>${esc(codeOf(item.symbol))}</b> ${esc(item.text)}</div>
                            <div class="meta">${esc(item.meta || '')}</div></div>
                        <span class="time">${esc(item.time || '')}</span>
                    </div>`).join('') : '<div class="desk-home-empty">暂无信号</div>'}
            </div>
            <div class="desk-home-calendar">
                <div class="title">
                    <span>事件日历 <em>${esc(this._calendarTitle())}</em></span>
                    <span class="desk-home-calendar-tools">
                        <button class="desk-home-calendar-info" data-open-info
                            title="打开资讯中心（财经日历）">资讯中心</button>
                        <button class="desk-home-calendar-refresh"
                            data-calendar-refresh
                            title="刷新事件日历（重新抓取）">⟳</button>
                    </span>
                </div>
                <div class="desk-home-calendar-head">
                    <span>时间</span><span class="dot"></span><b>事件</b><em>前值</em>
                </div>
                <div class="desk-home-calendar-list">
                    ${this.events.length ? this.events.map((item) => `
                        <div class="row" title="${esc(item.text)}${item.forecast
                            ? ` · 预期 ${esc(item.forecast)}` : ''}${item.actual
                            ? ` · 公布 ${esc(item.actual)}` : ''}">
                            <span>${esc(item.time)}</span>
                            <i class="${esc(item.tone || '')}"></i>
                            <b>${esc(item.text)}</b>
                            <em>${esc(item.previous || '--')}</em>
                        </div>`).join('')
                        : '<div class="desk-home-empty">没有财经日历数据</div>'}
                </div>
            </div>`;
        const newList = host.querySelector<HTMLElement>(
            '.desk-home-calendar-list');
        if (newList && scrollTop > 0) newList.scrollTop = scrollTop;
    }

    // ------------------------------------------------------------ 布局面板
    /** 后端 `{type:'layouts'}`（本地 / 实时分开放 ✓） */
    setLayouts(payload: { local?: boolean;
        items?: Array<Record<string, unknown>> }): void {
        const scope: 'local' | 'realtime' = payload?.local
            ? 'local' : 'realtime';
        this.layoutRows[scope] = Array.isArray(payload?.items)
            ? payload.items as unknown as HomeLayoutRow[] : [];
        this.renderLayouts();
    }

    /** 「布局」面板：切本地图表 / 实时图表 ✓ */
    setLayoutTab(tab: 'local' | 'realtime'): void {
        const next: 'local' | 'realtime' = tab === 'realtime'
            ? 'realtime' : 'local';
        if (next !== this.layoutTab) {
            this.layoutTab = next;
            try {
                window.localStorage.setItem(LAYOUT_TAB_KEY, next);
            } catch {
                /* ignore */
            }
        }
        // 切页签顺手拉一次最新列表（后端 `layouts` 命令 → `{type:'layouts'}` 补丁 ✓）
        this.options.onCommand('layouts', { local: next === 'local' });
        this.renderLayouts();
    }

    /** 双击某条布局 → 交给 App 打开对应的图表页并应用布局 ✓ */
    private _openLayoutRow(key: string): void {
        const text = String(key || '');
        if (!text) return;
        const rows = this.layoutRows[this.layoutTab] || [];
        const row = rows.find((item) => String(item.key || '') === text)
            || rows.find((item) => String(item.name || '') === text);
        if (!row) return;
        this.options.onOpenLayout?.(this.layoutTab === 'local', row);
    }

    /** 布局形状小图标：按 cols × rows 画小格子 ✓ */
    private _layoutShapeIcon(cols: number, rows: number): string {
        const c = Math.max(1, Math.min(4, Math.round(cols) || 1));
        const r = Math.max(1, Math.min(4, Math.round(rows) || 1));
        const gap = 2;
        const size = 22;
        const w = (size - gap * (c - 1)) / c;
        const h = (size - gap * (r - 1)) / r;
        const rects: string[] = [];
        for (let row = 0; row < r; row += 1) {
            for (let col = 0; col < c; col += 1) {
                rects.push(`<rect x="${(col * (w + gap)).toFixed(1)}" `
                    + `y="${(row * (h + gap)).toFixed(1)}" `
                    + `width="${w.toFixed(1)}" height="${h.toFixed(1)}" rx="1.4"/>`);
            }
        }
        return `<svg viewBox="0 0 ${size} ${size}" fill="currentColor" `
            + `fill-opacity=".16" stroke="currentColor" stroke-width="1.4">`
            + `${rects.join('')}</svg>`;
    }

    private renderLayouts(): void {
        const host = this.element.querySelector('[data-layouts]');
        if (!host) return;
        const en = getAppLanguage() === 'en';
        const local = this.layoutTab === 'local';
        const rows = this.layoutRows[this.layoutTab] || [];
        const scopeLabel = en
            ? (local ? 'local chart layouts' : 'real-time chart layouts')
            : (local ? '本地图表布局' : '实时图表布局');
        const emptyHint = en
            ? (local
                ? 'Click "Layouts → Save current layout…" in a local chart; saved layouts will be listed here'
                : 'Click "Layouts → Save current layout…" in a real-time chart; saved layouts will be listed here')
            : (local
                ? '在本地图表里点「布局 → 保存当前布局…」，保存后会列在这里'
                : '在实时图表里点「布局 → 保存当前布局…」，保存后会列在这里');
        const listHtml = rows.length ? rows.map((item) => {
            const name = String(item.name || item.key || (en ? 'Untitled layout' : '未命名布局'));
            const cols = Math.max(1, Number(item.cols) || 1);
            const rowCount = Math.max(1, Number(item.rows) || 1);
            const count = Number(item.count || cols * rowCount);
            const desc = String(item.desc || '').trim()
                || (en
                    ? `${item.shape || `${cols}×${rowCount}`} · ${count} cells`
                    : `${item.shape || `${cols}×${rowCount}`} · ${count} 格`);
            const openTitle = en
                ? `Double-click to open layout: ${name}\n${desc}`
                : `双击打开布局：${name}\n${desc}`;
            return `<button class="desk-home-layout-row" data-layout-row="1"
                    data-layout-key="${esc(String(item.key || name))}"
                    data-layout-name="${esc(name)}"
                    data-layout-scope="${local ? 'local' : 'realtime'}"
                    title="${esc(openTitle)}">
                    <span class="icon">${this._layoutShapeIcon(cols, rowCount)}</span>
                    <span class="main"><b>${item.favorite
                        ? `<i class="desk-home-layout-star" title="${en ? 'Favorited' : '已收藏'}">★</i>` : ''}<span data-i18n-skip="1">${esc(name)}</span></b>
                        <em data-i18n-skip="1">${esc(desc)}</em></span>
                    <span class="arrow" title="${en ? 'Double-click to open' : '双击打开'}">›</span>
                </button>`;
        }).join('') : `<div class="desk-home-empty desk-home-layouts-empty">
            <b>${en ? `No ${scopeLabel} yet` : `还没有${scopeLabel}`}</b><span>${emptyHint}</span></div>`;
        const html = `<div class="desk-home-card-head desk-home-layouts-head">
                <div class="desk-home-card-title">${en ? 'Layouts' : '布局'}</div>
                <div class="desk-home-layout-tabs" role="tablist" aria-label="${en ? 'Layout type' : '布局类型'}">
                    <button class="desk-home-layout-tab${local ? ' on' : ''}"
                        data-layout-tab="local" role="tab"
                        aria-selected="${local}" title="${en ? 'Saved local chart layouts' : '已保存的本地图表布局'}">${en ? 'Local chart' : '本地图表'}</button>
                    <button class="desk-home-layout-tab${local ? '' : ' on'}"
                        data-layout-tab="realtime" role="tab"
                        aria-selected="${!local}" title="${en ? 'Saved real-time chart layouts' : '已保存的实时图表布局'}">${en ? 'Real-time chart' : '实时图表'}</button>
                </div>
                <span class="desk-home-chip" data-layouts-count
                    title="${en ? `${scopeLabel} count` : `${scopeLabel}数量`}">${rows.length}</span>
            </div>
            <div class="desk-home-layouts-list">${listHtml}</div>`;
        const prev = host.querySelector?.<HTMLElement>('.desk-home-layouts-list');
        const scrollTop = prev?.scrollTop || 0;
        const changed = setHtmlIfChanged(host, html);
        if (changed && scrollTop > 0) {
            const next = host.querySelector?.<HTMLElement>('.desk-home-layouts-list');
            if (next) next.scrollTop = scrollTop;
        }
    }

    /** 左键选中的合约（下面迷你图显示它；空 = 用第一行 ✓） */
    private previewSymbol = '';
    /** 「主力行情」缓存：`{交易所: rows}`（后端 `home_main` 补丁 ✓） */
    private mainRows: Record<string, Array<Record<string, unknown>>> = {};
    /** 迷你K线开关（默认**开**：显示 K 线；关掉 → 迷你折线 ✓） */
    private klineOn = true;
    /** 迷你图的周期（秒；默认 5 分 = 300 ✓） */
    private previewCycle = 300;
    /** 迷你 K 线的数据（后端 `home_preview` 补丁 ✓） */
    private previewBars: PreviewBar[] = [];
    private previewBarsKey = '';
    /** 本地 CSV 预览元信息（行数 / 周期 / 名称）✓ */
    private previewLocalInfo: { symbol?: string; duration?: number;
                                rows?: number; name?: string } = {};
    /** 已经发过的「合约+周期」请求：空 bars 时不要无限重发 ✓ */
    private previewRequestKey = '';
    /** 数据还没到（占位表 / 订阅刚建）→ 自动重试剩余次数 + 定时器 ✓ */
    private previewRetryLeft = 0;
    private previewRetryTimer: number | null = null;

    /** 后端抓完财经日历 → 只换「事件日历」两块（不重绘整页 ✓） */
    setEvents(events: Array<{ time?: string; text?: string;
                              tone?: string; tail?: string;
                              previous?: string }>): void {
        this.events = events as never;
        this.renderSignals();
    }

    /** 首页事件日历（`{type:'home_calendar', items, day}`）✓ */
    setCalendar(payload: { items?: HomeEvent[]; day?: string }): void {
        const items = Array.isArray(payload?.items) ? payload.items : [];
        this.events = items as never;
        this.calendarDay = String(payload?.day || '');
        this.renderSignals();
    }

    /** 事件日历的日期（今天；后端给的 `day` 优先 ✓） */
    private calendarDay = '';

    private _calendarTitle(): string {
        // ★ 用户要求（2026-11-21）：标题**不再显示"今天"**，直接显示资讯中心
        //   ─ 日历里的日期（例如 `2026-11-23`）✓
        return this.calendarDay
            || new Date().toISOString().slice(0, 10);
    }

    /** 后端推来的「主力 · 某交易所」合约（`{type:'home_main'}` ✓） */
    setMainRows(payload: Record<string, unknown>): void {
        const exchange = String(payload.exchange || '');
        if (!exchange) return;
        const rows = (payload.rows || []) as Array<Record<string, unknown>>;
        this.mainRows[exchange] = rows;
        // ★ 主力合约的**报价**要并进 rowMap（否则表格里只有代码没有价格 ✗）
        this._mergeRows(rows as never);
        this.renderMainList();
        if (this.activeGroup === `main:${exchange}`) this.renderWatch();
    }

    /** 后端推来的迷你 K 线（`{type:'home_preview', symbol, bars}` ✓） */
    setPreviewBars(payload: Record<string, unknown>): void {
        const symbol = String(payload.symbol || '');
        const cycle = Number(payload.cycle);
        if (Number.isFinite(cycle) && cycle > 0) this.previewCycle = cycle;
        if (symbol && this.previewSymbol && symbol !== this.previewSymbol) {
            return;                     // 期间又选了别的合约 → 丢掉旧结果 ✓
        }
        const local = !!payload.local || this._isLocalRow(symbol);
        this.previewBars = (payload.bars || []) as PreviewBar[];
        this.previewBarsKey = symbol;
        if (local) {
            this.previewLocalInfo = {
                symbol,
                duration: Number(payload.duration) || 0,
                rows: Number(payload.rows) || 0,
                name: String(payload.name || ''),
            };
        } else if (this.previewLocalInfo.symbol !== symbol) {
            this.previewLocalInfo = {};
        }
        if (this.previewBars.length >= 2 || local) {
            this.previewRetryLeft = 0;         // 数据到了 / 本地静态不重试 ✓
        } else {
            this.previewRetryLeft = Math.max(this.previewRetryLeft, 8);
        }
        this.renderPreview();
        if (!local) this._schedulePreviewRetry(); // 在线空数据 → 1.5 秒后再试 ✓
    }

    private _previewRow(): HomeRow | undefined {
        const symbol = this.previewSymbol;
        if (symbol) {
            const found = this.rowMap.get(symbol)
                || this.watchRows.find((item) => item.symbol === symbol)
                || this.indexRows.find((item) => item.symbol === symbol);
            if (found) return found;
            if (this._isLocalRow(symbol)) {
                const item = this.recent.find((row) => row.symbol === symbol);
                return { symbol, name: String(item?.name || '') };
            }
        }
        return this.watchRows[0] || this.indexRows[0];
    }

    private renderPreview(): void {
        const host = this.element.querySelector('[data-preview]');
        if (!host) return;
        const row = this._previewRow();
        if (!row) {
            host.innerHTML = '<div class="desk-home-empty">暂无行情</div>';
            return;
        }
        const color = num(row.chg_pct) !== null && Number(row.chg_pct) >= 0
            ? 'var(--desk-up)' : 'var(--desk-down)';
        // ★ 本地数据行（`l2609_60` / `test` / 回放）→ 迷你图旁边标「本地」：
        //   一眼看得出**不订阅在线行情**（用户 2026-12-23）✓
        const local = this._isLocalRow(row.symbol);
        host.innerHTML = `<div class="desk-home-card-head">
                <div class="desk-home-preview-title"><b>${esc(codeOf(row.symbol))}</b>
                    <span>${esc(row.name || '')}</span>${local
                    ? `<i class="desk-home-local-tag" data-preview-local="1" title="本地数据（CSV / 回放）：只在本地图表里读，不订阅在线行情">本地</i>` : ''}
                    <em class="${signClass(row.chg_pct)}">${pct(row.chg_pct)}</em></div>
                <div class="desk-home-card-actions">
                    <button class="desk-home-kline-toggle${this.klineOn ? ' on' : ''}"
                        data-act="kline-toggle"
                        title="K线 / 迷你图（默认 K 线）">K线</button>
                    <button class="desk-home-period on" data-act="preview-cycle"
                        title="切换迷你图周期">${PREVIEW_CYCLES.find(
        (item) => item.cycle === this.previewCycle)?.label || '5分'}</button>
                    <button class="desk-btn desk-btn-ghost desk-btn-sm" data-open-symbol="${esc(row.symbol)}"
                        data-open-name="${esc(row.name || '')}"
                        data-open-group="${local ? 'local' : 'chart'}">${local
                        ? '打开本地图表 ↗' : '打开图表 ↗'}</button>
                </div>
            </div>
            <div class="desk-home-preview-chart">${this._previewChart(row, color)}</div>
            <div class="desk-home-preview-meta">${this._previewMeta(row)}</div>`;
    }

    /** 迷你图底部数据行：在线用报价，本地用 CSV 最后 200 根 ✓ */
    private _previewMeta(row: HomeRow): string {
        if (!this._isLocalRow(row.symbol)) {
            return `<span>最新 ${price(row)}</span><span>高 ${money(row.high ?? row.last, decimalsOf(row))}</span><span>低 ${money(row.low ?? row.last, decimalsOf(row))}</span><span>量 ${compact(row.volume)}</span><span>09:00 — 15:00</span>`;
        }
        const symbol = this._previewSymbolOf(row);
        const bars = (this.previewBarsKey && this.previewBarsKey === symbol)
            ? this.previewBars : [];
        const last = bars[bars.length - 1];
        if (!last) return '<span>本地数据</span><span>不订阅在线行情</span>';
        const info = this.previewLocalInfo.symbol === symbol
            ? this.previewLocalInfo : {};
        const source = [
            info.rows ? `${info.rows} 根` : '',
            info.duration ? `周期 ${this._durationLabel(info.duration)}` : '',
        ].filter(Boolean).join(' · ') || '本地静态';
        return `<span>最新 ${money(last.close, decimalsOf(row))}</span><span>高 ${money(last.high, decimalsOf(row))}</span><span>低 ${money(last.low, decimalsOf(row))}</span><span>量 ${compact(last.volume)}</span><span>${source}</span>`;
    }

    private _durationLabel(seconds: number): string {
        const value = Math.max(1, Math.round(Number(seconds) || 0));
        const en = getAppLanguage() === 'en';
        if (value >= 86400) {
            const days = Math.max(1, Math.round(value / 86400));
            return en ? `${days}D` : `${days}天`;
        }
        if (value >= 3600) {
            const hours = Math.max(1, Math.round(value / 3600));
            return en ? `${hours}h` : `${hours}时`;
        }
        if (value >= 60) {
            const mins = Math.max(1, Math.round(value / 60));
            return en ? `${mins}m` : `${mins}分`;
        }
        return en ? `${value}s` : `${value}秒`;
    }

    /** 当前迷你图对应的合约（没手动点选 = 第一行 ✓） */
    private _previewSymbolOf(row: HomeRow): string {
        return String(this.previewSymbol || row.symbol || '');
    }

    /** 请求迷你图数据（K 线 / 折线都靠它；带周期 ✓） */
    private _requestBars(row?: HomeRow, force = false): void {
        const target = row || this._previewRow();
        const symbol = target ? this._previewSymbolOf(target)
            : this.previewSymbol;
        if (!symbol) return;
        // ★ 本地数据行（`l2609_60` / `test` / 回放）：**永不请求在线行情** ✓
        //   只让后端读本地静态 CSV（`home_preview` 带 `local: true` →
        //   `_push_local_home_preview()`）；不进 `home_symbols`、不取报价、
        //   不订阅天勤（用户 2026-12-23：本地名被当天勤合约订阅 →
        //   行情泵每拍 `non-existent instrument` 告警 ✗）
        const local = this._isLocalRow(String(symbol));
        const key = `${symbol}|${this.previewCycle}`;
        if (!force && key === this.previewRequestKey) return;
        this.previewRequestKey = key;
        this.options.onPreviewBars?.(
            String(symbol), this.previewCycle, local);
    }

    /**
     * K 线数据没到（天勤的 `get_kline_serial` 刚订阅时返回**占位表**）→ 自动重试
     *
     * 以前只请求一次 → 首拍拿到空 bars 就永远是迷你折线（用户实测
     * 「默认 K 线但大多时候显示迷你图」✗）。现在空数据会重试几次 ✓
     */
    private _schedulePreviewRetry(): void {
        if (this.previewRetryTimer) return;
        if (this.previewRetryLeft <= 0) return;
        this.previewRetryLeft -= 1;
        this.previewRetryTimer = window.setTimeout(() => {
            this.previewRetryTimer = null;
            if (!this.klineOn) return;        // 已经切回迷你图 → 不重试 ✓
            this._requestBars(undefined, true);
        }, 1500);
    }

    /** 迷你图：K 线 → 蜡烛；关掉 → 用**同一份数据的收盘价**画折线 ✓ */
    private _previewChart(row: HomeRow, color: string): string {
        const symbol = this._previewSymbolOf(row);
        const bars = (this.previewBarsKey && this.previewBarsKey === symbol)
            ? this.previewBars : [];
        if (this._isLocalRow(symbol)) {
            if (bars.length >= 2) {
                return this.klineOn
                    ? candleSvg(bars, 600, 130)
                    : sparkSvg(bars.map((bar) => Number(bar.close))
                        .filter((value) => Number.isFinite(value)), color, 600, 130);
            }
            if (this.previewBarsKey !== symbol) this._requestBars(row);
            return `<div class="desk-home-preview-wait">${this.previewBarsKey === symbol
                ? '本地数据暂无可用 K 线' : '本地数据加载中…'}</div>`;
        }
        if (this.klineOn) {
            if (bars.length >= 2) return candleSvg(bars, 600, 130);
            // ★ K 线模式：数据没到时**不要**用迷你折线顶替（用户实测：
            //   默认 K 线却大多时候显示迷你图 ✗）→ 显示加载中 + 自动重试 ✓
            if (this.previewRetryLeft <= 0) this.previewRetryLeft = 8;
            this._requestBars(row);
            this._schedulePreviewRetry();
            if (this.previewRetryLeft > 0) {
                return '<div class="desk-home-preview-wait">K 线加载中…</div>';
            }
            return '<div class="desk-home-preview-wait">K 线暂不可用'
                + '（可切到迷你图，或「打开图表」↗）</div>';
        }
        // ★ 非 K 线：优先用 K 线数据的**收盘价**画折线（否则没图 ✗）
        const closes = bars.map((bar) => Number(bar.close))
            .filter((value) => Number.isFinite(value));
        if (closes.length >= 2) return sparkSvg(closes, color, 600, 130);
        if (!bars.length) this._requestBars(row);
        return sparkSvg(row.spark, color, 600, 130);
    }

    private renderQuickStats(): void {
        const host = this.element.querySelector('[data-quick-stats]');
        if (!host) return;
        const volume = this.watchRows.reduce(
            (total, row) => total + (num(row.volume) || 0), 0);
        const up = this.watchRows.filter((row) => (num(row.chg_pct) || 0) > 0).length;
        const down = this.watchRows.filter((row) => (num(row.chg_pct) || 0) < 0).length;
        host.innerHTML = `
            <div class="row"><span>自选成交量</span><b>${compact(volume)}</b></div>
            <div class="row"><span>上涨 / 下跌</span><b><em class="up">${up}</em> / <em class="down">${down}</em></b></div>`;
        const temp = this.element.querySelector('[data-temp]');
        if (temp) {
            const total = Math.max(1, up + down);
            const ratio = Math.round(up / total * 100);
            temp.innerHTML = `<div class="temp-label">市场温度</div>
                <div class="temp-row"><span>自选涨跌比</span><div class="bar"><i style="width:${ratio}%"></i></div><b>${ratio}%</b></div>
                <div class="temp-row"><span>活跃合约</span><b>${this.watchRows.length}</b></div>`;
        }
    }

    private _openFirstChart(): void {
        const row = this.watchRows[0] || this.indexRows[0];
        if (row) this.options.onOpenChart(row.symbol, row.name || '');
        else this.options.onToast('info', '当前没有可打开的合约');
    }
}
